"""Synthetic pricing cases; no customer invoices or fabricated live data."""
from datetime import date
from decimal import Decimal as D
from dataclasses import replace

import pytest

from custom_components.buhrmaster_energy.history import PageStatus, Transaction, TransactionKind
from custom_components.buhrmaster_energy.pricing import (
    latest_purchase_prices, inferred_purchase_prices, parse_local_tax_rate,
)
from custom_components.buhrmaster_energy.inference import Estimate


def delivery(**kwargs):
    fields = dict(provider_id="synthetic-one", posted_on=date(2026, 1, 1),
                  kind=TransactionKind.DELIVERY, amount=D("300"),
                  fuel_identifier="propane", volume_gal=D("100"),
                  fuel_subtotal=D("268"), currency="USD")
    fields.update(kwargs)
    return Transaction(**fields)


def prices(*records, fuel="Propane", status=PageStatus.AVAILABLE):
    return latest_purchase_prices(status, records, fuel)


def test_propane_purchase():
    record = delivery()
    result = prices(record)
    assert result.status == "verified"
    assert result.per_gal == D("2.68")
    assert result.per_kwh == D(".1")
    assert result.per_ft3 == D("2.68") / D("35.97")
    assert result.attributes("last_purchase_price_per_gal")["posted_on"] == "2026-01-01"
    assert not result.attributes("last_purchase_price_per_gal")["conversion_estimated"]
    assert result.attributes("last_purchase_price_per_kwh")["conversion_estimated"]


@pytest.mark.parametrize("changes", [
    {"fuel_subtotal": None}, {"currency": None}, {"currency": "CAD"},
    {"volume_gal": None}, {"volume_gal": D(0)},
])
def test_missing_verified_price(changes):
    result = prices(delivery(**changes))
    assert result.status == "missing_verified_price"
    assert result.per_gal is None
    assert result.per_kwh is None
    assert result.per_ft3 is None


@pytest.mark.parametrize("status", [PageStatus.UNAVAILABLE, PageStatus.UNVERIFIED,
    PageStatus.AUTH_REQUIRED, PageStatus.ACCOUNT_MISMATCH, PageStatus.NOT_CHECKED])
def test_failed_history_suppresses_rates(status):
    assert prices(delivery(), status=status).per_gal is None


def test_empty_and_payment():
    assert prices(status=PageStatus.EMPTY).status == "no_verified_purchase"
    assert prices(delivery(kind=TransactionKind.PAYMENT)).per_gal is None
    assert prices(delivery(), status=PageStatus.EMPTY).per_gal == D("2.68")


def test_newer_missing_and_same_date_ambiguity():
    older = delivery()
    newer = delivery(provider_id="two", posted_on=date(2026, 1, 2), fuel_subtotal=None)
    assert prices(older, newer).status == "missing_verified_price"
    assert prices(older, replace(older, provider_id="two")).status == "ambiguous_purchase"
    assert prices(older, replace(newer, fuel_identifier=None)).status == "ambiguous_fuel"
    assert prices(older, replace(newer, fuel_identifier="heating_oil")).per_gal == D("2.68")


@pytest.mark.parametrize(("fuel", "identifier", "factor"), [
    ("Heating Oil", "heating_oil", D("40.7")),
    ("Kerosene", "kerosene", D("39.56")),
])
def test_non_propane(fuel, identifier, factor):
    result = prices(delivery(fuel_identifier=identifier), fuel=fuel)
    assert result.per_kwh == D("2.68") / factor
    assert result.per_ft3 is None
    assert result.attributes("last_purchase_price_per_ft3")["pricing_status"] == "conversion_unavailable"


def test_bioheat_and_unsupported():
    record = delivery(fuel_identifier="bioheat")
    result = prices(record, fuel="Bioheat")
    assert result.per_gal == D("2.68")
    assert result.per_kwh is None
    assert prices(replace(record, biodiesel_percent=D(20)), fuel="Bioheat").per_kwh > 0
    assert prices(delivery(fuel_identifier="fuel_ox"), fuel="Fuel Ox").per_gal is None


def test_old_archive_and_roundtrip():
    record = delivery()
    assert Transaction.from_dict(record.to_dict()) == record
    old = {k: v for k, v in record.to_dict().items()
           if k not in ("fuel_subtotal", "currency", "biodiesel_percent")}
    assert prices(Transaction.from_dict(old)).per_gal is None


@pytest.mark.parametrize("changes", [
    {"fuel_subtotal": D("-1")}, {"fuel_subtotal": D("NaN")},
    {"currency": "usd"}, {"biodiesel_percent": D(10)},
    {"fuel_identifier": "bioheat", "biodiesel_percent": D(101)},
])
def test_invalid_record(changes):
    with pytest.raises(ValueError):
        delivery(**changes)


def test_explicit_zero_is_not_missing():
    assert prices(delivery(fuel_subtotal=D(0))).per_gal == 0

@pytest.mark.parametrize(("raw", "expected"), [
    (None, None), ("", None), ("  ", None), ("0", D(0)),
    ("4", D(4)), ("8.125", D("8.125")), (".25", D(".25")),
    ("100", D(100)),
])
def test_tax_rate_valid(raw, expected):
    assert parse_local_tax_rate(raw) == expected


@pytest.mark.parametrize("raw", ["-1", "101", "4%", "NaN", "Infinity", "1e2",
                                  "0.12345", True, [], "4,5"])
def test_tax_rate_invalid(raw):
    with pytest.raises(ValueError, match="invalid_local_tax_rate"):
        parse_local_tax_rate(raw)


@pytest.mark.parametrize("source", ["automatic_balance_change", "user_confirmed_portal_balances"])
@pytest.mark.parametrize("tax", [None, D(0), D(4), D(8)])
def test_inferred_tax_preserves_gross_and_converts_all_units(source, tax):
    # Synthetic 100-gallon delivery, total paid 312 dollars.
    estimate = Estimate(date(2026, 1, 1), D(100), "propane", D(312),
                        date(2026, 1, 2), None, None, source)
    result = inferred_purchase_prices(estimate, "inferred_balance_change", tax_rate_percent=tax)
    expected_charge = D(312) / (1 + tax / 100) if tax is not None else D(312)
    assert result.per_gal == expected_charge / D(100)
    assert result.per_kwh == result.per_gal / D("26.8")
    assert result.per_ft3 == result.per_gal / D("35.97")
    attrs = result.attributes("last_purchase_price_per_gal")
    assert attrs["inferred_charge"] == 312
    assert attrs["gross_price_per_gal"] == 3.12
    assert attrs["gross_price_per_kwh"] == float(D("3.12") / D("26.8"))
    assert attrs["gross_price_per_ft3"] == float(D("3.12") / D("35.97"))
    assert attrs["price_inferred"]
    assert attrs["inference_source"] == source
    assert attrs["tax_rate_percent"] == (float(tax) if tax is not None else None)
    assert attrs["estimated_pretax_charge"] == (float(expected_charge) if tax is not None else None)
    assert attrs["price_basis"] == ("estimated_pretax_from_gross_and_configured_tax"
                                   if tax is not None else "inferred_gross_account_balance_change")
    assert estimate.charge == 312


def test_verified_prices_have_no_inferred_tax_metadata():
    result = prices(delivery())
    assert result.per_gal == D("2.68")
    attrs = result.attributes("last_purchase_price_per_gal")
    assert attrs["tax_rate_percent"] is None
    assert attrs["gross_price_per_gal"] is None
    assert attrs["estimated_pretax_charge"] is None
    assert not attrs["price_inferred"]
