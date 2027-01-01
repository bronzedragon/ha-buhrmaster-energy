import logging
from dataclasses import replace
import aiohttp
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import AuthError, PortalError
from .identity import refresh_identity_status, verified_stable_key, STABLE_ACCOUNT_KEY
from .const import CONF_LOCAL_TAX_RATE, DOMAIN, UPDATE_INTERVAL
from .storage import TransactionArchive, DeliveryPriceTracker
from .history import OptionalPages, HistoryResult, PageStatus
from .pricing import (PurchasePrices, latest_purchase_prices, inferred_purchase_prices,
                      parse_local_tax_rate)
from .inference import ReconciliationError

INFERENCE_FALLBACK_STATUSES = (
    "no_verified_purchase", "history_unverified", "missing_verified_price",
    "archive_unavailable", "new_delivery_unpriced",
)


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.account_key = entry.unique_id
        self.entry = entry
        self.archive = TransactionArchive(hass, entry.entry_id)
        self.price_tracker = DeliveryPriceTracker(hass, entry.entry_id)

    def _inferred_prices(self, estimate, status):
        # Configuration is optional; malformed stored options must not block telemetry.
        try:
            rate = parse_local_tax_rate(getattr(self.entry, "options", {}).get(CONF_LOCAL_TAX_RATE))
        except ValueError:
            logging.getLogger(__name__).warning("Invalid local tax rate; using gross inferred purchase price")
            rate = None
        return inferred_purchase_prices(estimate, status, tax_rate_percent=rate)

    async def _async_update_data(self):
        try:
            data = await self.client.snapshot()
        except AuthError:
            raise ConfigEntryAuthFailed('Portal login failed') from None
        except (PortalError, aiohttp.ClientError, TimeoutError):
            raise UpdateFailed('Unable to retrieve Buhrmaster account data') from None
        saved_stable = self.entry.data.get(STABLE_ACCOUNT_KEY)
        identity = refresh_identity_status(self.account_key, saved_stable,
                                           data.account_key, data.stable_account_key)
        if identity != 'matched':
            # Never merge unverifiable data into this entry or its archive.
            if identity == 'stable_identity_unverifiable':
                raise UpdateFailed('Live service account identity unavailable; retrying (stable_identity_unverifiable)')
            raise ConfigEntryAuthFailed(
                f'Saved account identity could not be verified; reauthenticate with the original service account ({identity})')
        stable = verified_stable_key(self.account_key, saved_stable, data.account_key, data.stable_account_key)
        if stable is not None and saved_stable is None:
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, STABLE_ACCOUNT_KEY: stable})
        try:
            optional = await self.client.optional_pages(data.account_key)
        except Exception:
            # Unexpected optional parser failures must not invalidate core data.
            logging.getLogger(__name__).warning('Unable to read optional Buhrmaster pages')
            optional = OptionalPages(HistoryResult(PageStatus.UNAVAILABLE), PageStatus.UNAVAILABLE)
        prices = PurchasePrices(status='history_unverified')
        try:
            records = await self.archive.async_update(optional.history)
            prices = latest_purchase_prices(optional.history.status, records or (), data.delivery.fuel_type)
        except Exception:  # Archive/pricing failures must not interrupt core telemetry.
            prices = PurchasePrices(status='archive_unavailable')
            logging.getLogger(__name__).warning('Unable to update local transaction archive or purchase prices')
        # Account summary is authoritative; if an available billing summary
        # disagrees, do not use that refresh as an inference baseline.
        inference_status = "not_checked"
        estimate = None
        try:
            billing = optional.billing_summary
            if PageStatus.ACCOUNT_MISMATCH in (optional.history.status, optional.billing):
                inference_status = "optional_account_mismatch"
            elif billing is not None and (billing.current_balance != data.account.balance
                    or billing.last_payment_date != data.account.last_payment_date
                    or billing.last_payment_amount != data.account.last_payment_amount):
                inference_status = "billing_inconsistent"
            else:
                tracker = await self.price_tracker.async_update(data)
                inference_status, estimate = tracker.status, tracker.estimate
        except Exception:
            inference_status = "inference_unavailable"
            logging.getLogger(__name__).warning("Unable to update local delivery price inference")
        # A real verified latest-purchase record takes precedence. Never show
        # an archived price older than the currently reported last delivery.
        if (prices.status == "verified" and data.delivery.last_delivery_date is not None
                and prices.posted_on < data.delivery.last_delivery_date):
            prices = PurchasePrices(status="new_delivery_unpriced")
        # Do not override ambiguous transaction evidence with a balance estimate.
        if estimate is not None and prices.status in INFERENCE_FALLBACK_STATUSES:
            prices = self._inferred_prices(estimate, inference_status)
        else:
            prices = replace(prices, inference_status=inference_status)
        return replace(data, optional=optional, prices=prices)

    async def async_reconcile_delivery(self, **values):
        """Backfill a single missing latest-delivery estimate using fresh account data."""
        await self.async_refresh()
        data = self.data
        if not self.last_update_success or data is None:
            raise ReconciliationError("reconciliation_refresh_failed")
        if data.prices.inference_status in (
            "optional_account_mismatch", "billing_inconsistent", "inference_unavailable",
        ):
            raise ReconciliationError("reconciliation_snapshot_changed")
        if data.prices.status not in (*INFERENCE_FALLBACK_STATUSES, "inferred_balance_change"):
            raise ReconciliationError("reconciliation_price_unavailable")
        tracker = await self.price_tracker.async_reconcile(data, **values)
        if self.data is data:
            self.async_set_updated_data(replace(
                data, prices=self._inferred_prices(tracker.estimate, tracker.status)
            ))
        else:
            # A poll completed while saving. Let the latest verified snapshot
            # select the saved estimate rather than publishing an older snapshot.
            await self.async_request_refresh()
