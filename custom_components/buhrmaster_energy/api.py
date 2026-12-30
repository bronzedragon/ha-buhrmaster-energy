"""Read-only portal client. Login form discovery is intentionally conservative."""
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urljoin, urlsplit
import asyncio
import aiohttp
from bs4 import BeautifulSoup
from .const import BASE_URL
from .history import HistoryResult, OptionalPages, PageStatus, parse_history_page, parse_billing_page
from .pricing import PurchasePrices
from .identity import stable_selector_key
from .parser import (AccountSummary, DeliverySummary, PortalParseError,
                     parse_account_summary, parse_delivery_summary)

class PortalError(Exception): pass
class AuthError(PortalError): pass
class UnsupportedPortal(PortalError): pass
class AccountChanged(PortalError): pass

LOGIN = '/my-account/'
SUMMARY = '/account-summary/'
DELIVERY = '/account-delivery-information/'
HISTORY = '/account-transaction-history/'
BILLING = '/account-billing-payments/'

def safe_url(url):
    p = urlsplit(url)
    if (p.scheme, p.netloc) != ('https', 'buhrmaster.com'):
        raise UnsupportedPortal('Unexpected portal origin')
    return url

def login_payload(html, username, password):
    soup = BeautifulSoup(html, 'html.parser')
    forms = [f for f in soup.find_all('form') if f.select_one('input[type=password]')]
    if len(forms) != 1:
        raise UnsupportedPortal('Login form missing or ambiguous')
    form = forms[0]
    if form.get('method', '').lower() != 'post':
        raise UnsupportedPortal('Unexpected login method')
    action = safe_url(urljoin(BASE_URL + LOGIN, form.get('action') or LOGIN))
    if urlsplit(action).path != LOGIN or urlsplit(action).query:
        raise UnsupportedPortal('Unverified login endpoint')
    if form.select_one('[data-sitekey], iframe, select, textarea, input[type=file], .g-recaptcha, .h-captcha, .cf-turnstile'):
        raise UnsupportedPortal('Unsupported login challenge or form')
    fields = [i for i in form.find_all('input') if not i.has_attr('disabled')]
    users = [i for i in fields if i.get('type','text').lower() in ('text','email','tel')]
    passwords = [i for i in fields if i.get('type','text').lower() == 'password']
    if len(users) != 1 or len(passwords) != 1 or not all(i.get('name') for i in users+passwords):
        raise UnsupportedPortal('Ambiguous credential fields')
    payload = {}
    def put(name, value):
        if name in payload:
            raise UnsupportedPortal('Duplicate login field')
        payload[name] = value
    for i in fields:
        t, name = i.get('type','text').lower(), i.get('name')
        if t == 'hidden' and name:
            put(name, i.get('value',''))
        elif t in ('checkbox','radio') and i.has_attr('required'):
            raise UnsupportedPortal('Additional required login field')
        elif t not in ('hidden','text','email','tel','password','checkbox','radio','submit','button','reset'):
            raise UnsupportedPortal('Unexpected login field')
    for i,v in [(users[0],username),(passwords[0],password)]:
        put(i['name'],v)
    submits = [i for i in form.select('button, input[type=submit]')
               if i.get('type','submit').lower() == 'submit' and not i.has_attr('disabled')]
    if len(submits) > 1:
        raise UnsupportedPortal('Ambiguous login submit control')
    if submits and submits[0].get('name'):
        put(submits[0]['name'], submits[0].get('value',''))
    return action,payload

def portal_login_payload(html, username, password):
    """Validate the captured portal contract before sending credentials."""
    action, payload = login_payload(html, username, password)
    if (payload.get('xusername') != username or
            payload.get('xpassword') != password or
            payload.get('action') != 'loginuser' or
            payload.get('loginSubmit') != 'Log in'):
        raise UnsupportedPortal('Verified login form contract changed')
    return action, payload


def is_login_page(html):
    """Detect a login form returned with HTTP 200 at an account URL."""
    soup = BeautifulSoup(html, 'html.parser')
    return any(form.select_one('input[name=xusername]') is not None and
               form.select_one('input[name=xpassword][type=password]') is not None
               for form in soup.find_all('form'))


def account_identity(html):
    soup = BeautifulSoup(html, 'html.parser')
    select = soup.select_one('select[name=xchange_account]')
    opts = select.select('option[value]') if select else []
    if len(opts) != 1 or not opts[0]['value']:
        raise UnsupportedPortal('Only single-account portals are supported')
    selector = opts[0]['value']
    return (sha256(selector.encode()).hexdigest(),
            stable_selector_key(selector, opts[0].get_text(' ', strip=True)))


def account_key(html):
    return account_identity(html)[0]

@dataclass(frozen=True)
class Snapshot:
    account_key: str
    account: AccountSummary
    delivery: DeliverySummary
    optional: OptionalPages = OptionalPages()
    prices: PurchasePrices = PurchasePrices()
    stable_account_key: str | None = None

class Client:
    def __init__(self, session, username, password):
        self.session, self.username, self.password = session, username, password
        self.lock = asyncio.Lock()

    async def _request(self, method, url, data=None):
        url = safe_url(url)
        # Never automatically forward credentials or cookies to redirects.
        for _ in range(5):
            async with self.session.request(method, url, data=data, allow_redirects=False,
                                            timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status in (301,302,303,307,308):
                    if response.status in (307,308) and method == 'POST':
                        raise UnsupportedPortal('Unexpected POST redirect')
                    location = response.headers.get('Location')
                    if not location: raise UnsupportedPortal('Missing redirect location')
                    url = safe_url(urljoin(url,location)); method,data = 'GET',None
                    if urlsplit(url).path not in (LOGIN,SUMMARY,DELIVERY):
                        raise UnsupportedPortal('Unexpected redirect path')
                    continue
                if response.status == 401: raise AuthError('Authentication required')
                if response.status == 403: raise PortalError('Portal denied access')
                if response.status != 200: raise PortalError(f'Portal HTTP {response.status}')
                return url,await response.text()
        raise PortalError('Too many redirects')

    async def _login(self):
        _,html = await self._request('GET', BASE_URL+LOGIN)
        action,payload = await asyncio.to_thread(portal_login_payload,html,self.username,self.password)
        url,body = await self._request('POST',action,payload)
        if urlsplit(url).path == LOGIN or await asyncio.to_thread(is_login_page,body):
            # Credentials may be invalid, or the site may require a challenge.
            raise AuthError('Login did not establish an authenticated session')

    async def _page(self,path):
        url,html = await self._request('GET',BASE_URL+path)
        if urlsplit(url).path == LOGIN or await asyncio.to_thread(is_login_page,html):
            raise AuthError('Session expired')
        if urlsplit(url).path != path: raise UnsupportedPortal('Unexpected page')
        return html

    async def snapshot(self):
        async with self.lock:
            try:
                summary = await self._page(SUMMARY)
                delivery = await self._page(DELIVERY)
            except AuthError:
                # Refresh the entire snapshot after one login, not just the failed page.
                await self._login()
                summary = await self._page(SUMMARY)
                delivery = await self._page(DELIVERY)
            def parse():
                key, stable = account_identity(summary)
                delivery_key, delivery_stable = account_identity(delivery)
                if key != delivery_key or stable != delivery_stable:
                    raise AccountChanged('Account changed during refresh')
                return Snapshot(key,parse_account_summary(summary),parse_delivery_summary(delivery),
                                stable_account_key=stable)
            try:
                return await asyncio.to_thread(parse)
            except PortalParseError as exc:
                raise UnsupportedPortal('Portal page layout changed') from exc

    async def optional_pages(self, expected_account_key):
        """Read optional pages without re-login or changing core snapshot status."""
        async def read(path):
            try:
                html = await self._page(path)
                try:
                    key = await asyncio.to_thread(account_key, html)
                except UnsupportedPortal:
                    return PageStatus.UNVERIFIED, None
                if key != expected_account_key:
                    return PageStatus.ACCOUNT_MISMATCH, None
                return PageStatus.AVAILABLE, html
            except AuthError:
                return PageStatus.AUTH_REQUIRED, None
            except UnsupportedPortal:
                return PageStatus.UNVERIFIED, None
            except (PortalError, aiohttp.ClientError, TimeoutError, UnicodeError):
                return PageStatus.UNAVAILABLE, None

        async with self.lock:
            status, html = await read(HISTORY)
            history = (await asyncio.to_thread(parse_history_page, html)
                       if html is not None else HistoryResult(status))
            if status in (PageStatus.AUTH_REQUIRED, PageStatus.ACCOUNT_MISMATCH):
                return OptionalPages(history, PageStatus.NOT_CHECKED)
            billing_status, billing_html = await read(BILLING)
            billing = (await asyncio.to_thread(parse_billing_page, billing_html)
                       if billing_html is not None else None)
            if billing_status == PageStatus.AVAILABLE and billing is None:
                billing_status = PageStatus.UNVERIFIED
            return OptionalPages(history, billing_status, billing)
