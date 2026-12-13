"""Conservative optional-page discovery and normalized transaction records.

No populated provider transaction layout has been verified. Do not infer
records, invoice amounts, or unit prices from unrelated account fields.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from bs4 import BeautifulSoup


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

    def to_dict(self):
        return {
            "provider_id": self.provider_id,
            "posted_on": self.posted_on.isoformat(),
            "kind": self.kind.value,
            "amount": str(self.amount),
            "fuel_identifier": self.fuel_identifier,
            "volume_gal": None if self.volume_gal is None else str(self.volume_gal),
        }

    @classmethod
    def from_dict(cls, raw):
        return cls(raw["provider_id"], date.fromisoformat(raw["posted_on"]),
                   TransactionKind(raw["kind"]), Decimal(raw["amount"]),
                   raw.get("fuel_identifier"),
                   None if raw.get("volume_gal") is None else Decimal(raw["volume_gal"]))


@dataclass(frozen=True)
class HistoryResult:
    status: PageStatus = PageStatus.NOT_CHECKED
    records: tuple[Transaction, ...] = ()

    @property
    def visible_count(self):
        if self.status in (PageStatus.EMPTY, PageStatus.AVAILABLE):
            return len(self.records)
        return None


@dataclass(frozen=True)
class OptionalPages:
    history: HistoryResult = HistoryResult()
    billing: PageStatus = PageStatus.NOT_CHECKED


# Provisional exact messages for empty pages, not confirmed provider fixtures.
_EMPTY_MESSAGES = {
    "no transactions found", "no transaction history",
    "no transactions available", "no transactions to display",
    "there are no transactions", "no records found",
}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).casefold().split()).rstrip(".")


def parse_history_page(html: str) -> HistoryResult:
    """Recognize explicit empty results; reject unverified populated layouts."""
    soup = BeautifulSoup(html, "html.parser")
    page = soup.select_one(".page-content")
    heading = page.find("h1") if page else None
    if heading is None or _text(heading) != "transaction history":
        return HistoryResult(PageStatus.UNVERIFIED)
    # A real data row overrides an empty marker anywhere else on the page.
    for row in page.select("tr"):
        cells = row.find_all("td", recursive=False)
        if cells and _text(row) not in _EMPTY_MESSAGES:
            return HistoryResult(PageStatus.UNVERIFIED)
    for node in page.select("p, div, td, span, li"):
        if _text(node) in _EMPTY_MESSAGES:
            return HistoryResult(PageStatus.EMPTY)
    return HistoryResult(PageStatus.UNVERIFIED)


def merge_records(existing, incoming):
    """Upsert using stable provider IDs; an empty response never deletes records."""
    records = {record.provider_id: record for record in existing}
    for record in incoming:
        records[record.provider_id] = record
    return tuple(sorted(records.values(), key=lambda record: (record.posted_on, record.provider_id)))
