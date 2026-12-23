import logging
from dataclasses import replace
import aiohttp
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import AuthError, PortalError
from .identity import refresh_identity_status, verified_stable_key, STABLE_ACCOUNT_KEY
from .const import DOMAIN, UPDATE_INTERVAL
from .storage import TransactionArchive
from .history import OptionalPages, HistoryResult, PageStatus
from .pricing import PurchasePrices, latest_purchase_prices

class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.account_key = entry.unique_id
        self.entry = entry
        self.archive = TransactionArchive(hass, entry.entry_id)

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
        return replace(data, optional=optional, prices=prices)
