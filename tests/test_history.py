"""Synthetic optional-page discovery and transaction archive model tests."""
import asyncio
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from custom_components.buhrmaster_energy.api import (
    Client, AuthError, PortalError, HISTORY, BILLING, account_key,
)
from custom_components.buhrmaster_energy.history import (
    HistoryResult, PageStatus, Transaction, TransactionKind, merge_records,
    parse_history_page, parse_billing_page,
)

# Minimal synthetic reconstruction of the observed page structure. All
# account identifiers, dates and monetary values are invented.
IDENTITY = '<select name="xchange_account"><option value="1111-101234-0-propane">101234-0 - Propane - Example</option></select>'
ACCOUNT_ROW = '<div class="row mb-2"><div class="col-auto fw-bold">Account #:</div><div class="col-sm-10">101234</div></div>'
NOTICE = '<div class="mt-2 text-muted"><i>No transactions were found within the past year.</i></div>'

def page(heading, body):
    return (f'<div class="page-content"><h1>{heading}</h1>'
            f'<div class="col-md-9"><div class="content-area amped"><div class="card">'
            f'<div class="card-body">{body}</div></div></div></div></div>' + IDENTITY)

def field(label, value):
    return f'<div class="row mb-2 align-items-center"><div class="col-6 fw-bold">{label}:</div><div class="col-6">{value}</div></div>'

EMPTY = page("Transaction History", ACCOUNT_ROW + NOTICE)
POPULATED = page("Transaction History", ACCOUNT_ROW + NOTICE + '<table><tr><td>01/15/2025</td><td>Payment</td></tr></table>')
BILLING_BODY = (ACCOUNT_ROW + '<div class="row g-4"><div class="col-md-6">' +
                field("Current Balance", "Credit of $123.45") +
                field("Total A/R Due", "Credit of $23.45") +
                '</div><div class="col-md-6">' +
                field("Last Payment Date", "01/15/2025") +
                field("Last Payment Amount", "$67.89") +
                field("Pay Online", '<form method="post"><button>Pay</button></form>') +
                '</div></div>')
BILLING_HTML = page("Billing / Payment Information", BILLING_BODY)



@pytest.mark.parametrize(("html", "status", "count"), [
    (EMPTY, PageStatus.EMPTY, 0),
    (POPULATED, PageStatus.UNVERIFIED, None),
    ('<h1>My Account</h1>', PageStatus.UNVERIFIED, None),
    ('<div class="page-content"><h1>Transaction History</h1></div>', PageStatus.UNVERIFIED, None),
    (EMPTY.replace('No transactions were found within the past year.', 'Unexpected text'), PageStatus.UNVERIFIED, None),
    (EMPTY.replace('No transactions were found within the past year.', 'No transactions found.'), PageStatus.UNVERIFIED, None),
    (EMPTY.replace('>101234</div>', '>999999</div>'), PageStatus.UNVERIFIED, None),
    (EMPTY.replace(NOTICE, NOTICE + '<div>Unknown transaction list</div>'), PageStatus.UNVERIFIED, None),
])
def test_history_page(html, status, count):
    result = parse_history_page(html)
    assert result.status == status
    assert result.visible_count == count
    assert result.reported_period == ("past_year" if status == PageStatus.EMPTY else None)


def test_archive_merge_and_roundtrip():
    first = Transaction("one", date(2026, 1, 1), TransactionKind.PAYMENT, Decimal("-25.00"))
    corrected = Transaction("one", date(2026, 1, 1), TransactionKind.PAYMENT, Decimal("-30.00"))
    second = Transaction("two", date(2026, 1, 2), TransactionKind.DELIVERY, Decimal("50.75"), "propane", Decimal("20"))
    assert Transaction.from_dict(second.to_dict()) == second
    assert merge_records((first,), (first, second)) == (first, second)
    assert merge_records((first, second), ()) == (first, second)
    assert merge_records((first, second), (corrected,)) == (corrected, second)
    with pytest.raises(ValueError):
        Transaction("", date(2026, 1, 1), TransactionKind.PAYMENT, Decimal(0))
    with pytest.raises(ValueError):
        Transaction("three", date(2026, 1, 1), TransactionKind.CHARGE, Decimal("NaN"))


def test_optional_empty_and_billing_unverified():
    async def run():
        client = Client(None, "synthetic", "synthetic")
        client._page = AsyncMock(side_effect=[EMPTY, IDENTITY])
        client._login = AsyncMock()
        result = await client.optional_pages(account_key(IDENTITY))
        assert result.history.visible_count == 0
        assert result.billing == PageStatus.UNVERIFIED
        assert [call.args[0] for call in client._page.await_args_list] == [HISTORY, BILLING]
        client._login.assert_not_awaited()
    asyncio.run(run())


@pytest.mark.parametrize(("error", "status"), [
    (PortalError(), PageStatus.UNAVAILABLE), (TimeoutError(), PageStatus.UNAVAILABLE),
    (AuthError(), PageStatus.AUTH_REQUIRED),
])
def test_optional_failure(error, status):
    async def run():
        client = Client(None, "synthetic", "synthetic")
        client._page = AsyncMock(side_effect=[error, IDENTITY])
        client._login = AsyncMock()
        result = await client.optional_pages(account_key(IDENTITY))
        assert result.history.status == status
        assert result.history.visible_count is None
        if status == PageStatus.AUTH_REQUIRED:
            assert result.billing == PageStatus.NOT_CHECKED
            assert client._page.await_count == 1
        client._login.assert_not_awaited()
    asyncio.run(run())


def test_optional_identity_mismatch():
    async def run():
        client = Client(None, "synthetic", "synthetic")
        client._page = AsyncMock(return_value=EMPTY.replace('1111-101234-0-propane', '1111-987654-0-propane'))
        result = await client.optional_pages(account_key(IDENTITY))
        assert result.history.status == PageStatus.ACCOUNT_MISMATCH
        assert result.history.visible_count is None
        assert result.billing == PageStatus.NOT_CHECKED
        assert client._page.await_count == 1
    asyncio.run(run())

def test_verified_billing_credit():
    result = parse_billing_page(BILLING_HTML)
    assert result.current_balance == Decimal("-123.45")
    assert result.total_ar_due == Decimal("-23.45")
    assert result.amount_due == Decimal("0.00")
    assert result.last_payment_date == date(2025, 1, 15)
    assert result.last_payment_amount == Decimal("67.89")


def test_billing_due_is_not_current_balance():
    result = parse_billing_page(BILLING_HTML.replace("Credit of $23.45", "$23.45"))
    assert result.current_balance == Decimal("-123.45")
    assert result.amount_due == Decimal("23.45")


@pytest.mark.parametrize("html", [
    BILLING_HTML.replace("Billing / Payment Information", "Unknown"),
    BILLING_HTML.replace('>101234</div>', '>999999</div>'),
    BILLING_HTML.replace("Total A/R Due:", "Unknown label:"),
    BILLING_HTML.replace("Credit of $23.45", "estimated $23.45"),
    BILLING_HTML.replace("01/15/2025", "unknown"),
    BILLING_HTML.replace("$67.89", "Credit of $67.89"),
    page("Billing / Payment Information", BILLING_BODY + field("Total A/R Due", "$7.00")),
])
def test_unverified_billing(html):
    assert parse_billing_page(html) is None


def test_optional_verified_billing_get_only():
    async def run():
        client = Client(None, "synthetic", "synthetic")
        client._page = AsyncMock(side_effect=[EMPTY, BILLING_HTML])
        client._login = AsyncMock()
        result = await client.optional_pages(account_key(IDENTITY))
        assert result.history.status == PageStatus.EMPTY
        assert result.billing == PageStatus.AVAILABLE
        assert result.billing_summary.amount_due == Decimal("0.00")
        assert [call.args[0] for call in client._page.await_args_list] == [HISTORY, BILLING]
        client._login.assert_not_awaited()
    asyncio.run(run())
