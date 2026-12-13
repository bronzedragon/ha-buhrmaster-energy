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
    parse_history_page,
)

IDENTITY = '<select name="xchange_account"><option value="synthetic">Example</option></select>'
EMPTY = '<div class="page-content"><h1>Transaction History</h1><p>No transactions found.</p></div>' + IDENTITY
POPULATED = EMPTY.replace('</p>', '</p><table><tr><td>12/01/2026</td><td>Payment</td></tr></table>')


@pytest.mark.parametrize(("html", "status", "count"), [
    (EMPTY, PageStatus.EMPTY, 0),
    (POPULATED, PageStatus.UNVERIFIED, None),
    ('<h1>My Account</h1>', PageStatus.UNVERIFIED, None),
    ('<div class="page-content"><h1>Transaction History</h1></div>', PageStatus.UNVERIFIED, None),
    (EMPTY.replace('No transactions found.', 'Unexpected text'), PageStatus.UNVERIFIED, None),
])
def test_history_page(html, status, count):
    result = parse_history_page(html)
    assert result.status == status
    assert result.visible_count == count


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
        client._page = AsyncMock(return_value=EMPTY.replace('value="synthetic"', 'value="other"'))
        result = await client.optional_pages(account_key(IDENTITY))
        assert result.history.status == PageStatus.ACCOUNT_MISMATCH
        assert result.history.visible_count is None
        assert result.billing == PageStatus.NOT_CHECKED
        assert client._page.await_count == 1
    asyncio.run(run())
