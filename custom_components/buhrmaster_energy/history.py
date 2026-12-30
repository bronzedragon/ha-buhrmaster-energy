"""Conservative optional-page discovery and normalized transaction records.

No populated provider transaction layout has been verified. Do not infer
records, invoice amounts, or unit prices from unrelated account fields.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
import re

from bs4 import BeautifulSoup, NavigableString
from .identity import stable_selector_key


class PageStatus(StrEnum):
    NOT_CHECKED = "not_checked"
    EMPTY = "empty"
    AVAILABLE = "available"
    UNVERIFIED = "unverified"
    UNAVAILABLE = "unavailable"
    AUTH_REQUIRED = "auth_required"
    ACCOUNT_MISMATCH = "account_mismatch"


class TransactionKind(StrEnum):
    DELIVERY = "delivery"
    PAYMENT = "payment"
    CHARGE = "charge"
    CREDIT = "credit"
    REFUND = "refund"
    ADJUSTMENT = "adjustment"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Transaction:
    """Normalized record; provider ID must be stable before archival."""
    provider_id: str
    posted_on: date
    kind: TransactionKind
    amount: Decimal
    fuel_identifier: str | None = None
    volume_gal: Decimal | None = None
    # Set only from an explicitly verified fuel line subtotal, net of fuel discounts
    # and excluding tax, non-fuel fees and payments. Never copy account amount.
    fuel_subtotal: Decimal | None = None
    currency: str | None = None
    biodiesel_percent: Decimal | None = None

    def __post_init__(self):
        if not isinstance(self.provider_id, str) or not self.provider_id.strip():
            raise ValueError("Missing provider transaction identifier")
        if type(self.posted_on) is not date or not isinstance(self.kind, TransactionKind):
            raise ValueError("Invalid transaction metadata")
        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise ValueError("Invalid transaction amount")
        if self.volume_gal is not None and (
            not isinstance(self.volume_gal, Decimal)
            or not self.volume_gal.is_finite() or self.volume_gal < 0
        ):
            raise ValueError("Invalid delivery volume")
        if self.fuel_identifier is not None and not isinstance(self.fuel_identifier, str):
            raise ValueError("Invalid fuel identifier")

        if self.fuel_subtotal is not None and (
            not isinstance(self.fuel_subtotal, Decimal)
            or not self.fuel_subtotal.is_finite() or self.fuel_subtotal < 0
        ):
            raise ValueError("Invalid fuel subtotal")
        if self.currency is not None and (
            not isinstance(self.currency, str) or len(self.currency) != 3
            or not self.currency.isascii() or not self.currency.isalpha()
            or self.currency != self.currency.upper()
        ):
            raise ValueError("Invalid currency code")
        if self.biodiesel_percent is not None and (
            not isinstance(self.biodiesel_percent, Decimal)
            or not self.biodiesel_percent.is_finite()
            or not 0 <= self.biodiesel_percent <= 100
            or self.fuel_identifier != "bioheat"
        ):
            raise ValueError("Invalid Bioheat blend")

    def to_dict(self):
        return {
            "provider_id": self.provider_id,
            "posted_on": self.posted_on.isoformat(),
            "kind": self.kind.value,
            "amount": str(self.amount),
            "fuel_identifier": self.fuel_identifier,
            "volume_gal": None if self.volume_gal is None else str(self.volume_gal),
            "fuel_subtotal": None if self.fuel_subtotal is None else str(self.fuel_subtotal),
            "currency": self.currency,
            "biodiesel_percent": None if self.biodiesel_percent is None else str(self.biodiesel_percent),
        }

    @classmethod
    def from_dict(cls, raw):
        return cls(raw["provider_id"], date.fromisoformat(raw["posted_on"]),
                   TransactionKind(raw["kind"]), Decimal(raw["amount"]),
                   raw.get("fuel_identifier"),
                   None if raw.get("volume_gal") is None else Decimal(raw["volume_gal"]),
                   None if raw.get("fuel_subtotal") is None else Decimal(raw["fuel_subtotal"]),
                   raw.get("currency"),
                   None if raw.get("biodiesel_percent") is None else Decimal(raw["biodiesel_percent"]))


@dataclass(frozen=True)
class HistoryResult:
    status: PageStatus = PageStatus.NOT_CHECKED
    records: tuple[Transaction, ...] = ()
    reported_period: str | None = None

    @property
    def visible_count(self):
        if self.status in (PageStatus.EMPTY, PageStatus.AVAILABLE):
            return len(self.records)
        return None


@dataclass(frozen=True)
class BillingSummary:
    """Explicit billing-page values, independent of core account balance."""

    current_balance: Decimal
    total_ar_due: Decimal
    last_payment_date: date
    last_payment_amount: Decimal

    @property
    def amount_due(self):
        return max(self.total_ar_due, Decimal("0.00"))


@dataclass(frozen=True)
class OptionalPages:
    history: HistoryResult = HistoryResult()
    billing: PageStatus = PageStatus.NOT_CHECKED
    billing_summary: BillingSummary | None = None


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split())


def _field(body, label):
    """Require one matching label and a single direct value cell."""
    matches = [node for node in body.select(".row > .fw-bold") if _text(node) == label]
    if len(matches) != 1:
        return None
    row = matches[0].parent
    cells = row.find_all("div", recursive=False)
    if len(cells) != 2 or cells[0] is not matches[0]:
        return None
    return _text(cells[1])


def _account_content(html, heading):
    """Validate the captured main card and corroborate its account number."""
    soup = BeautifulSoup(html, "html.parser")
    pages = soup.select(".page-content")
    if len(pages) != 1:
        return None
    page = pages[0]
    headings = page.find_all("h1")
    if len(headings) != 1 or _text(headings[0]) != heading:
        return None
    bodies = page.select(".col-md-9 .content-area .card > .card-body")
    selects = soup.select("select[name=xchange_account]")
    if len(bodies) != 1 or len(selects) != 1:
        return None
    options = selects[0].select("option[value]")
    if len(options) != 1:
        return None
    selector = options[0]["value"]
    if stable_selector_key(selector, _text(options[0])) is None:
        return None
    # The captured selector shape is provider-account-location-product.
    # Do not persist or expose the raw selector or account number.
    if _field(bodies[0], "Account #:") != selector.split("-", 3)[1]:
        return None
    return bodies[0]


def parse_history_page(html: str) -> HistoryResult:
    """Recognize only the observed explicit past-year empty layout."""
    body = _account_content(html, "Transaction History")
    if body is None:
        return HistoryResult(PageStatus.UNVERIFIED)
    children = body.find_all(recursive=False)
    # The verified card contains only the account row and the empty marker.
    # New or populated layouts must not be interpreted as zero transactions.
    if len(children) != 2 or any(node.strip() for node in body.find_all(string=True, recursive=False)
                                 if type(node) is NavigableString):
        return HistoryResult(PageStatus.UNVERIFIED)
    account_row, notice = children
    if (account_row.name != "div"
            or "row" not in account_row.get("class", [])
            or len(account_row.find_all(recursive=False)) != 2
            or notice.name != "div"
            or not {"mt-2", "text-muted"}.issubset(notice.get("class", []))
            or _text(notice) != "No transactions were found within the past year."
            or notice.find("i", recursive=False) is None):
        return HistoryResult(PageStatus.UNVERIFIED)
    return HistoryResult(PageStatus.EMPTY, reported_period="past_year")


def _billing_money(value, *, allow_credit=False):
    if value is None:
        raise ValueError("Missing billing amount")
    credit = value.startswith("Credit of ")
    if credit:
        if not allow_credit:
            raise ValueError("Unexpected credit")
        value = value.removeprefix("Credit of ")
    if not re.fullmatch(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", value):
        raise ValueError("Unrecognized billing amount")
    amount = Decimal(value[1:].replace(",", ""))
    return -amount if credit else amount


def parse_billing_page(html: str) -> BillingSummary | None:
    """Parse verified billing labels; never follow or submit payment forms."""
    body = _account_content(html, "Billing / Payment Information")
    if body is None:
        return None
    try:
        current = _billing_money(_field(body, "Current Balance:"), allow_credit=True)
        due = _billing_money(_field(body, "Total A/R Due:"), allow_credit=True)
        payment = _billing_money(_field(body, "Last Payment Amount:"))
        paid = datetime.strptime(_field(body, "Last Payment Date:") or "", "%m/%d/%Y").date()
    except (ValueError, TypeError):
        return None
    return BillingSummary(current, due, paid, payment)


def merge_records(existing, incoming):
    """Upsert using stable provider IDs; an empty response never deletes records."""
    records = {record.provider_id: record for record in existing}
    for record in incoming:
        records[record.provider_id] = record
    return tuple(sorted(records.values(), key=lambda record: (record.posted_on, record.provider_id)))
