"""Verified fuel rates and separately labeled inferred gross purchase costs."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .conversions import price_per_kwh, price_per_vapor_ft3
from .fuels import classify_fuel
from .history import PageStatus, TransactionKind


@dataclass(frozen=True)
class PurchasePrices:
    status: str = "not_checked"
    posted_on: date | None = None
    fuel_identifier: str | None = None
    per_gal: Decimal | None = None
    per_kwh: Decimal | None = None
    per_ft3: Decimal | None = None
    biodiesel_percent: Decimal | None = None
    price_basis: str = "fuel_only_excluding_tax_and_nonfuel_fees"
    inference_status: str = "not_checked"
    delivery_on: date | None = None
    inferred_charge: Decimal | None = None
    inferred_volume_gal: Decimal | None = None
    inference_source: str | None = None

    def attributes(self, key):
        basis = {
            "last_purchase_price_per_gal": "liquid_gallon",
            "last_purchase_price_per_kwh": "HHV",
            "last_purchase_price_per_ft3": "approximate_propane_vapor",
        }[key]
        rate = {
            "last_purchase_price_per_gal": self.per_gal,
            "last_purchase_price_per_kwh": self.per_kwh,
            "last_purchase_price_per_ft3": self.per_ft3,
        }[key]
        status = self.status
        if status in ("verified", "inferred_balance_change") and rate is None:
            status = "conversion_unavailable"
        return {
            "pricing_status": status,
            "posted_on": self.posted_on.isoformat() if self.posted_on else None,
            "fuel_identifier": self.fuel_identifier,
            "currency": "USD",
            "price_basis": self.price_basis,
            "inference_status": self.inference_status,
            "delivery_on": self.delivery_on.isoformat() if self.delivery_on else None,
            "inferred_charge": float(self.inferred_charge) if self.inferred_charge is not None else None,
            "inferred_volume_gal": float(self.inferred_volume_gal) if self.inferred_volume_gal is not None else None,
            "price_inferred": self.inferred_charge is not None,
            "inference_source": self.inference_source,
            "quantity_basis": basis,
            "conversion_estimated": basis != "liquid_gallon",
            "biodiesel_percent": (
                None if self.biodiesel_percent is None else float(self.biodiesel_percent)
            ),
            "quantity_kind": "historical_purchase_not_consumption",
        }


def latest_purchase_prices(history_status, records, current_fuel):
    """Use only the latest dated matching verified delivery; never guess rates."""
    profile = classify_fuel(current_fuel)
    fuel = profile.identifier
    if history_status not in (PageStatus.EMPTY, PageStatus.AVAILABLE):
        return PurchasePrices("history_unverified", fuel_identifier=fuel)
    if profile.category not in ("liquid_fuel", "liquefied_gas"):
        return PurchasePrices("unsupported_fuel", fuel_identifier=fuel)
    deliveries = [record for record in records if record.kind == TransactionKind.DELIVERY]
    # A delivery without a known fuel could be newer than a candidate.
    matches = [record for record in deliveries if record.fuel_identifier == fuel]
    if not matches:
        return PurchasePrices("no_verified_purchase", fuel_identifier=fuel)
    latest = max(record.posted_on for record in matches)
    meta = {"posted_on": latest, "fuel_identifier": fuel}
    if any(record.posted_on >= latest and classify_fuel(record.fuel_identifier or "").identifier == "unknown"
           for record in deliveries):
        return PurchasePrices("ambiguous_fuel", **meta)
    candidates = [record for record in matches if record.posted_on == latest]
    if len(candidates) != 1:
        return PurchasePrices("ambiguous_purchase", **meta)
    record = candidates[0]
    if (record.fuel_subtotal is None or record.currency != "USD"
            or record.volume_gal is None or record.volume_gal <= 0):
        return PurchasePrices("missing_verified_price", **meta)
    per_gal = record.fuel_subtotal / record.volume_gal
    blend = record.biodiesel_percent
    return PurchasePrices(
        "verified", **meta, per_gal=per_gal,
        per_kwh=price_per_kwh(per_gal, fuel, biodiesel_percent=blend),
        per_ft3=price_per_vapor_ft3(per_gal, fuel),
        biodiesel_percent=blend,
    )



def inferred_purchase_prices(estimate, inference_status):
    """Convert an inferred gross charge, not a verified fuel-only price."""
    per_gal = estimate.charge / estimate.volume_gal
    return PurchasePrices(
        status="inferred_balance_change", posted_on=estimate.balance_date,
        fuel_identifier=estimate.fuel, per_gal=per_gal,
        per_kwh=price_per_kwh(per_gal, estimate.fuel),
        per_ft3=price_per_vapor_ft3(per_gal, estimate.fuel),
        price_basis="inferred_gross_account_balance_change",
        inference_status=inference_status, delivery_on=estimate.delivery_date,
        inferred_charge=estimate.charge, inferred_volume_gal=estimate.volume_gal,
        inference_source=estimate.source,
    )
