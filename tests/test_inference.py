"""Synthetic balance-delta cases; no customer records."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from custom_components.buhrmaster_energy.inference import Observation, Tracker, observe
from custom_components.buhrmaster_energy.pricing import inferred_purchase_prices


START = datetime(2025, 2, 1, 12, tzinfo=timezone.utc)
BEFORE = Observation(START, date(2025, 2, 1), D("-250"), date(2025, 1, 15),
                     D("70"), date(2025, 1, 10), D("40"), "propane")
AFTER = replace(BEFORE, observed_at=START + timedelta(hours=6),
                balance_date=date(2025, 2, 2), balance=D("-110"),
                delivery_date=date(2025, 2, 2), volume_gal=D("35"))


def baseline():
    return observe(Tracker(), BEFORE)


def test_inference_and_restart():
    first = baseline()
    assert first.status == "baseline_captured"
    state = Tracker.from_dict(first.to_dict())
    state = observe(state, AFTER)
    assert state.status == "inferred_balance_change"
    assert state.estimate.charge == D("140")
    price = inferred_purchase_prices(state.estimate, state.status)
    assert price.per_gal == D("4")
    assert price.per_kwh == D("4") / D("26.8")
    assert price.per_ft3 == D("4") / D("35.97")
    attrs = price.attributes("last_purchase_price_per_gal")
    assert attrs["price_inferred"]
    assert attrs["price_basis"] == "inferred_gross_account_balance_change"
    assert attrs["inferred_charge"] == 140.0
    assert attrs["delivery_on"] == "2025-02-02"
    assert Tracker.from_dict(state.to_dict()) == state
    # A later ordinary payment does not change the estimate of the same delivery.
    later = replace(AFTER, observed_at=AFTER.observed_at + timedelta(hours=6),
                    balance=D("-125"), payment_date=date(2025, 2, 2), payment_amount=D("15"))
    assert observe(state, later).estimate == state.estimate


def test_payment_or_same_day_correction_prevents_inference():
    for sample in [
        replace(AFTER, payment_date=date(2025, 2, 2)),
        replace(AFTER, payment_amount=D("12")),
        replace(AFTER, delivery_date=BEFORE.delivery_date),
        replace(AFTER, fuel="heating_oil"),
        replace(AFTER, balance=D("-260")),
        replace(AFTER, balance_date=date(2025, 1, 31)),
        replace(AFTER, volume_gal=D("0")),
        replace(AFTER, observed_at=START + timedelta(hours=49)),
    ]:
        assert observe(baseline(), sample).estimate is None


def test_delayed_balance_posting():
    pending = observe(baseline(), replace(AFTER, balance=BEFORE.balance))
    assert pending.status == "awaiting_balance_change"
    state = Tracker.from_dict(pending.to_dict())
    posted = replace(AFTER, observed_at=AFTER.observed_at + timedelta(hours=12))
    assert observe(state, posted).estimate.charge == D("140")
    assert observe(state, replace(posted, payment_amount=D("20"))).estimate is None
    assert observe(state, replace(posted, delivery_date=date(2025, 2, 3))).estimate is None
    assert observe(state, replace(posted, observed_at=AFTER.observed_at + timedelta(hours=49))).estimate is None


def test_no_prior_sample_or_unchanged_delivery_never_infers():
    assert observe(Tracker(), AFTER).estimate is None
    assert observe(baseline(), replace(BEFORE, balance=D("-110"))).estimate is None


def test_new_delivery_invalidates_old_estimate():
    state = observe(baseline(), AFTER)
    later = replace(AFTER, observed_at=AFTER.observed_at + timedelta(hours=6),
                    delivery_date=date(2025, 2, 3), balance_date=date(2025, 2, 3),
                    payment_amount=D("20"))
    assert observe(state, later).estimate is None


def reconciliation_values(**changes):
    values = dict(delivery_date="2025-02-02", volume_gal="35", balance_before="-250.00",
                  balance_after="-110.00", balance_after_date="2025-02-02", confirmed=True)
    values.update(changes)
    return values


def test_user_confirmed_backfill_and_future_delivery():
    from custom_components.buhrmaster_energy.inference import reconcile
    initial = observe(Tracker(), AFTER)
    backfill = reconcile(initial, AFTER, **reconciliation_values())
    assert backfill.estimate.charge == D("140")
    assert backfill.estimate.before_observed_at is None
    assert backfill.estimate.after_observed_at is None
    assert backfill.estimate.source == "user_confirmed_portal_balances"
    saved = Tracker.from_dict(backfill.to_dict())
    assert saved == backfill
    assert reconcile(saved, AFTER, **reconciliation_values()) == saved
    costs = inferred_purchase_prices(saved.estimate, saved.status)
    assert costs.per_gal == D("4")
    assert costs.attributes("last_purchase_price_per_gal")["inference_source"] == "user_confirmed_portal_balances"
    next_poll = replace(AFTER, observed_at=AFTER.observed_at + timedelta(hours=6))
    assert observe(saved, next_poll).estimate == saved.estimate
    future = replace(next_poll, observed_at=next_poll.observed_at + timedelta(hours=6),
                     balance_date=date(2025, 2, 3), delivery_date=date(2025, 2, 3),
                     balance=D("50"), volume_gal=D("40"))
    automatic = observe(saved, future)
    assert automatic.estimate.charge == D("160")
    assert automatic.estimate.source == "automatic_balance_change"


def test_reconciliation_after_later_payment():
    from custom_components.buhrmaster_energy.inference import reconcile
    later = replace(AFTER, balance_date=date(2025, 2, 5),
                    balance=D("-160"), payment_date=date(2025, 2, 5), payment_amount=D("50"))
    state = observe(Tracker(), later)
    estimate = reconcile(state, later, **reconciliation_values()).estimate
    assert estimate.charge == D("140")


def test_reconciliation_rejects_unconfirmed_or_invalid_comparison():
    import pytest
    from custom_components.buhrmaster_energy.inference import reconcile, ReconciliationError
    initial = observe(Tracker(), AFTER)
    for changes in (
        dict(confirmed=False), dict(volume_gal="36"), dict(delivery_date="2025-02-01"),
        dict(balance_before="-110.00"), dict(balance_after="-100.00"),
        dict(balance_after_date="2025-02-01"), dict(balance_after_date="2025-02-03"),
        dict(balance_before="NaN"), dict(balance_before="1.001"),
    ):
        with pytest.raises(ReconciliationError):
            reconcile(initial, AFTER, **reconciliation_values(**changes))
    successful = reconcile(initial, AFTER, **reconciliation_values())
    with pytest.raises(ReconciliationError, match="reconciliation_existing_estimate"):
        reconcile(successful, AFTER, **reconciliation_values(balance_before="-260.00"))
    with pytest.raises(ReconciliationError, match="reconciliation_snapshot_changed"):
        reconcile(initial, replace(AFTER, balance=D("-100")), **reconciliation_values(balance_after="-100.00"))


def test_old_automatic_estimate_deserializes():
    state = observe(baseline(), AFTER)
    data = state.to_dict()
    data["estimate"].pop("source")
    restored = Tracker.from_dict(data)
    assert restored.estimate == state.estimate
