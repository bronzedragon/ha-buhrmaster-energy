"""Conservative local inference from consecutive authenticated account snapshots.

A balance delta is an estimated gross cost, never proof of a fuel-only subtotal.
No individual ledger entries are created from this heuristic.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from .fuels import classify_fuel

MAX_GAP = timedelta(hours=48)
POSTING_WINDOW = timedelta(hours=48)


def _decimal(value):
    if value is None:
        return None
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError("Invalid observation amount")
    return result


def _day(value):
    return date.fromisoformat(value) if value is not None else None


@dataclass(frozen=True)
class Observation:
    observed_at: datetime
    balance_date: date
    balance: Decimal
    payment_date: date | None
    payment_amount: Decimal | None
    delivery_date: date | None
    volume_gal: Decimal | None
    fuel: str

    @classmethod
    def from_snapshot(cls, snapshot, observed_at=None):
        a, d = snapshot.account, snapshot.delivery
        return cls(observed_at or datetime.now(timezone.utc), a.balance_date, a.balance,
                   a.last_payment_date, a.last_payment_amount, d.last_delivery_date,
                   d.last_delivery_volume_gal, classify_fuel(d.fuel_type).identifier)

    @property
    def delivery_key(self):
        return self.delivery_date, self.volume_gal, self.fuel

    @property
    def payment_key(self):
        return self.payment_date, self.payment_amount

    def to_dict(self):
        return dict(observed_at=self.observed_at.isoformat(),
                    balance_date=self.balance_date.isoformat(), balance=str(self.balance),
                    payment_date=self.payment_date.isoformat() if self.payment_date else None,
                    payment_amount=str(self.payment_amount) if self.payment_amount is not None else None,
                    delivery_date=self.delivery_date.isoformat() if self.delivery_date else None,
                    volume_gal=str(self.volume_gal) if self.volume_gal is not None else None,
                    fuel=self.fuel)

    @classmethod
    def from_dict(cls, data):
        stamp = datetime.fromisoformat(data["observed_at"])
        if stamp.tzinfo is None:
            raise ValueError("Missing observation time zone")
        balance = _decimal(data["balance"])
        if balance is None:
            raise ValueError("Missing balance")
        return cls(stamp, date.fromisoformat(data["balance_date"]), balance,
                   _day(data["payment_date"]), _decimal(data["payment_amount"]),
                   _day(data["delivery_date"]), _decimal(data["volume_gal"]), data["fuel"])


@dataclass(frozen=True)
class Estimate:
    delivery_date: date
    volume_gal: Decimal
    fuel: str
    charge: Decimal
    balance_date: date
    before_observed_at: datetime | None
    after_observed_at: datetime | None
    source: str = "automatic_balance_change"

    @property
    def delivery_key(self):
        return self.delivery_date, self.volume_gal, self.fuel

    def to_dict(self):
        return dict(delivery_date=self.delivery_date.isoformat(), volume_gal=str(self.volume_gal),
                    fuel=self.fuel, charge=str(self.charge), balance_date=self.balance_date.isoformat(),
                    before_observed_at=self.before_observed_at.isoformat() if self.before_observed_at else None,
                    after_observed_at=self.after_observed_at.isoformat() if self.after_observed_at else None,
                    source=self.source)

    @classmethod
    def from_dict(cls, data):
        volume, charge = _decimal(data["volume_gal"]), _decimal(data["charge"])
        if volume is None or charge is None or volume <= 0 or charge <= 0:
            raise ValueError("Invalid inferred purchase")
        source = data.get("source", "automatic_balance_change")
        before = datetime.fromisoformat(data["before_observed_at"]) if data.get("before_observed_at") else None
        after = datetime.fromisoformat(data["after_observed_at"]) if data.get("after_observed_at") else None
        if source == "automatic_balance_change":
            if before is None or after is None or before.tzinfo is None or after.tzinfo is None or after < before:
                raise ValueError("Invalid comparison timestamps")
        elif source != "user_confirmed_portal_balances" or before is not None or after is not None:
            raise ValueError("Invalid comparison provenance")
        return cls(date.fromisoformat(data["delivery_date"]), volume, data["fuel"], charge,
                   date.fromisoformat(data["balance_date"]), before, after, source)


@dataclass(frozen=True)
class Tracker:
    last: Observation | None = None
    pending_base: Observation | None = None
    pending_since: datetime | None = None
    estimate: Estimate | None = None
    status: str = "baseline_required"

    def to_dict(self):
        return dict(last=self.last.to_dict() if self.last else None,
                    pending_base=self.pending_base.to_dict() if self.pending_base else None,
                    pending_since=self.pending_since.isoformat() if self.pending_since else None,
                    estimate=self.estimate.to_dict() if self.estimate else None,
                    status=self.status)

    @classmethod
    def from_dict(cls, data):
        stamp = datetime.fromisoformat(data["pending_since"]) if data.get("pending_since") else None
        if stamp is not None and stamp.tzinfo is None:
            raise ValueError("Invalid pending time zone")
        return cls(Observation.from_dict(data["last"]) if data.get("last") else None,
                   Observation.from_dict(data["pending_base"]) if data.get("pending_base") else None,
                   stamp, Estimate.from_dict(data["estimate"]) if data.get("estimate") else None,
                   data.get("status", "baseline_required"))


def _candidate(base, current, since):
    """Evaluate a candidate once identity and a new delivery are established."""
    if (base.payment_date is None or base.payment_amount is None
            or current.payment_key != base.payment_key):
        return Tracker(last=current, status="payment_changed_or_unknown")
    if current.balance_date < base.balance_date:
        return Tracker(last=current, status="balance_date_regressed")
    change = current.balance - base.balance
    if change < 0:
        return Tracker(last=current, status="balance_decreased")
    if change == 0:
        if current.observed_at - since >= POSTING_WINDOW:
            return Tracker(last=current, status="posting_window_expired")
        return Tracker(current, base, since, status="awaiting_balance_change")
    if current.balance_date < current.delivery_date:
        return Tracker(last=current, status="balance_predates_delivery")
    if current.observed_at - since > POSTING_WINDOW:
        return Tracker(last=current, status="posting_window_expired")
    estimate = Estimate(current.delivery_date, current.volume_gal, current.fuel, change,
                        current.balance_date, base.observed_at, current.observed_at)
    return Tracker(last=current, estimate=estimate, status="inferred_balance_change")


def observe(state: Tracker, current: Observation) -> Tracker:
    """Save a rolling baseline; infer only for a newly dated, positive-volume delivery."""
    last = state.last
    if last is None:
        return Tracker(last=current, status="baseline_captured")
    same = last.delivery_key == current.delivery_key
    existing = state.estimate if same and state.estimate and state.estimate.delivery_key == current.delivery_key else None
    gap = current.observed_at - last.observed_at
    if gap < timedelta(0) or gap > MAX_GAP:
        return Tracker(last=current, estimate=existing,
                       status="inferred_balance_change" if existing else "observation_gap")
    if same:
        if state.pending_base is not None and state.pending_since is not None:
            return _candidate(state.pending_base, current, state.pending_since)
        # Ordinary balance/payment changes are not a new fuel purchase. Keep an
        # existing estimate for this exact delivery, not an estimate for a prior delivery.
        return Tracker(last=current, estimate=existing,
                       status="inferred_balance_change" if existing else state.status)
    if state.pending_base is not None:
        return Tracker(last=current, status="overlapping_deliveries")
    if (last.delivery_date is None or current.delivery_date is None
            or current.delivery_date <= last.delivery_date or current.fuel != last.fuel
            or current.volume_gal is None or current.volume_gal <= 0
            or classify_fuel(current.fuel).category not in ("liquid_fuel", "liquefied_gas")):
        return Tracker(last=current, status="delivery_change_unverified")
    return _candidate(last, current, current.observed_at)


class ReconciliationError(ValueError):
    """Validation failure; message is a non-sensitive translation key."""


def reconcile(state: Tracker, current: Observation, *, delivery_date, volume_gal,
              balance_before, balance_after, balance_after_date, confirmed) -> Tracker:
    """Backfill the current latest delivery from user-confirmed historic portal values.

    Never construct a provider transaction or invented historical observation.
    The current authenticated snapshot supplies the fuel, delivery date and volume.
    """
    if confirmed is not True:
        raise ReconciliationError("reconciliation_confirmation_required")
    try:
        delivery_on = date.fromisoformat(str(delivery_date))
        posted_on = date.fromisoformat(str(balance_after_date))
        volume = Decimal(str(volume_gal))
        before, after = Decimal(str(balance_before)), Decimal(str(balance_after))
        if not all(v.is_finite() for v in (volume, before, after)) or volume <= 0:
            raise ValueError()
        if any(abs(v) > Decimal("1000000000") or v != v.quantize(Decimal("0.01"))
               for v in (before, after)):
            raise ValueError()
    except (ValueError, TypeError, InvalidOperation):
        raise ReconciliationError("reconciliation_invalid_values") from None

    if (current.delivery_date != delivery_on or current.volume_gal != volume
            or classify_fuel(current.fuel).category not in ("liquid_fuel", "liquefied_gas")):
        raise ReconciliationError("reconciliation_delivery_mismatch")
    if posted_on < delivery_on or posted_on > current.balance_date:
        raise ReconciliationError("reconciliation_invalid_date")
    if posted_on == current.balance_date and after != current.balance:
        raise ReconciliationError("reconciliation_balance_mismatch")
    charge = after - before
    if charge <= 0:
        raise ReconciliationError("reconciliation_nonpositive_charge")
    last = state.last
    if (last is None or last.delivery_key != current.delivery_key
            or last.balance_date != current.balance_date or last.balance != current.balance
            or last.payment_key != current.payment_key):
        raise ReconciliationError("reconciliation_snapshot_changed")
    if state.pending_base is not None:
        raise ReconciliationError("reconciliation_pending_delivery")
    if state.estimate is not None:
        if state.estimate.delivery_key == current.delivery_key and state.estimate.charge == charge:
            return state
        raise ReconciliationError("reconciliation_existing_estimate")

    estimate = Estimate(delivery_on, volume, current.fuel, charge, posted_on, None, None,
                        "user_confirmed_portal_balances")
    return Tracker(last=last, estimate=estimate, status="inferred_balance_change")
