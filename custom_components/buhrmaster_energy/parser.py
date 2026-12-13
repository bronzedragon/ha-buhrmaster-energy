"""Read-only parsers for observed Buhrmaster account HTML."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import re
from bs4 import BeautifulSoup


class PortalParseError(ValueError):
    """Unexpected portal layout or missing required field."""


@dataclass(frozen=True)
class AccountSummary:
    balance: Decimal
    balance_date: date
    last_payment_amount: Decimal | None
    last_payment_date: date | None
    budget_billing: bool | None


@dataclass(frozen=True)
class DeliverySummary:
    tank_capacity_gal: Decimal
    fuel_type: str
    delivery_type: str
    last_delivery_date: date | None
    last_delivery_volume_gal: Decimal | None
    fuel_depot: str | None = None


def _page(html: str, heading: str):
    soup = BeautifulSoup(html, 'html.parser')
    page = soup.select_one('.page-content')
    h = page.find('h1') if page else None
    if not h or h.get_text(strip=True) != heading:
        raise PortalParseError(f'Expected {heading} page; authentication or layout may have changed')
    return page


def _card(page, title):
    for h in page.select('.card-body > h2'):
        if h.get_text(strip=True) == title:
            return h.parent
    raise PortalParseError(f'Missing {title} card')


def _card_value(card):
    headings = card.find_all('h2', recursive=False)
    if len(headings) < 2:
        raise PortalParseError('Missing card value')
    return headings[1].get_text(strip=True)


def _label_value(card, label):
    for node in card.find_all('label'):
        if node.get_text(strip=True) == label:
            for sibling in node.next_siblings:
                if getattr(sibling, 'name', None) == 'br':
                    break
                if isinstance(sibling, str) and sibling.strip():
                    return sibling.strip()
    raise PortalParseError(f'Missing {label}')


def _optional(value):
    return value.strip().lower() in ('', 'n/a', 'none', 'not available', '—', '-')


def _money(value):
    value = value.strip().replace('$', '').replace(',', '')
    if value.startswith('(') and value.endswith(')'):
        value = '-' + value[1:-1]
    if not re.fullmatch(r'[+-]?\d+(?:\.\d+)?', value):
        raise PortalParseError('Unrecognized monetary value')
    return Decimal(value)


def _date(value):
    try:
        return datetime.strptime(value.strip(), '%m/%d/%Y').date()
    except ValueError as exc:
        raise PortalParseError('Unrecognized date') from exc


def _gallons(value):
    match = re.fullmatch(r'([\d,]+(?:\.\d+)?)\s*(?:gallons?|gal)', value.strip(), re.I)
    if not match:
        raise PortalParseError('Unrecognized gallon quantity')
    return Decimal(match.group(1).replace(',', ''))


def parse_account_summary(html: str) -> AccountSummary:
    page = _page(html, 'Account Summary')
    balance = _card(page, 'Account Balance')
    payment = _card(page, 'Last Payment')
    budget = _card(page, 'Budget Billing').get_text(' ', strip=True).lower()
    amount = _card_value(payment)
    paid = _label_value(payment, 'Paid on:')
    # Only the not-enrolled wording has been verified in a real capture.
    enrolled = False if 'not currently enrolled' in budget else None
    return AccountSummary(_money(_card_value(balance)), _date(_label_value(balance, 'As of:')),
                          None if _optional(amount) else _money(amount),
                          None if _optional(paid) else _date(paid), enrolled)


def parse_delivery_summary(html: str) -> DeliverySummary:
    page = _page(html, 'Delivery')
    fields = {}
    for label in page.select('.row > .col-sm-4.fw-bold'):
        value = label.find_next_sibling('div', class_='col-sm-8')
        if value is not None:
            fields[label.get_text(strip=True).rstrip(':')] = value.get_text(' ', strip=True)
    required = ('Tank Size', 'Fuel Type', 'Delivery Type', 'Last Delivery Date', 'Last Delivery Amount')
    if any(key not in fields for key in required):
        raise PortalParseError('Missing required delivery fields')
    delivered, amount = fields['Last Delivery Date'], fields['Last Delivery Amount']
    fuel_type, _, depot = fields['Fuel Type'].partition('-')
    fuel_type, depot = fuel_type.strip(), depot.strip()
    return DeliverySummary(_gallons(fields['Tank Size']), fuel_type, fields['Delivery Type'],
                           None if _optional(delivered) else _date(delivered),
                           None if _optional(amount) else _gallons(amount),
                           fuel_depot=None if _optional(depot) else depot)


def balance_fields(balance: Decimal):
    """Negative balances are customer credit; do not infer payment due."""
    zero = Decimal('0.00')
    return {
        'credit_balance': max(-balance, zero),
        'outstanding_balance': max(balance, zero),
        'account_status': 'credit' if balance < zero else 'outstanding' if balance > zero else 'settled',
        'account_in_credit': balance < zero,
    }
