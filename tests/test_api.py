import pytest
from decimal import Decimal
from custom_components.buhrmaster_energy.api import login_payload, account_key, UnsupportedPortal, safe_url
from custom_components.buhrmaster_energy.parser import balance_fields

LOGIN = '''<form method="post" action="/my-account/"><input name="user" type="email"><input name="pw" type="password"><input name="nonce" type="hidden" value="fake"><button name="submit" value="yes">Login</button></form>'''

def test_login_discovery():
    url,data=login_payload(LOGIN,'test@example.invalid','synthetic')
    assert url == 'https://buhrmaster.com/my-account/'
    assert data == {'user':'test@example.invalid','pw':'synthetic','nonce':'fake','submit':'yes'}

@pytest.mark.parametrize('html',[LOGIN.replace('/my-account/','https://example.invalid/'),LOGIN.replace('post','get'),LOGIN.replace('</form>','<input name="otp" type="text"></form>'),LOGIN.replace('</form>','<div data-sitekey="test"></div></form>'),LOGIN.replace('/my-account/','/pay-online/'),'<form></form>'])
def test_unsafe_or_unsupported_form(html):
    with pytest.raises(UnsupportedPortal): login_payload(html,'test','secret')

def test_account_identity():
    html='<select name="xchange_account"><option value="synthetic" selected>Example</option></select>'
    assert len(account_key(html))==64
    with pytest.raises(UnsupportedPortal): account_key(html.replace('</select>','<option value="another">Other</option></select>'))
    with pytest.raises(UnsupportedPortal): account_key('<html></html>')

@pytest.mark.parametrize('balance,credit,outstanding,status', [('-371.02','371.02','0','credit'),('0','0','0','settled'),('125.50','0','125.50','outstanding')])
def test_balance(balance,credit,outstanding,status):
    actual=balance_fields(Decimal(balance))
    assert actual == {'credit_balance':Decimal(credit),'outstanding_balance':Decimal(outstanding),'account_status':status,'account_in_credit':status=='credit'}


def test_session_expiry_during_delivery():
    import asyncio
    from unittest.mock import AsyncMock
    from custom_components.buhrmaster_energy.api import Client, AuthError, SUMMARY, DELIVERY
    from test_parser import SUMMARY as SUMMARY_HTML, DELIVERY as DELIVERY_HTML
    identity = '<select name="xchange_account"><option value="synthetic">Example</option></select>'
    async def run():
        client = Client(None, 'synthetic', 'synthetic')
        client._page = AsyncMock(side_effect=[SUMMARY_HTML+identity, AuthError(), SUMMARY_HTML+identity, DELIVERY_HTML+identity])
        client._login = AsyncMock()
        snapshot = await client.snapshot()
        assert snapshot.account.balance == Decimal('-120.50')
        assert [x.args[0] for x in client._page.await_args_list] == [SUMMARY, DELIVERY, SUMMARY, DELIVERY]
        client._login.assert_awaited_once()
    asyncio.run(run())


def test_session_expiry_no_retry_loop():
    import asyncio
    from unittest.mock import AsyncMock
    from custom_components.buhrmaster_energy.api import Client, AuthError
    async def run():
        client = Client(None, 'synthetic', 'synthetic')
        client._page = AsyncMock(side_effect=AuthError())
        client._login = AsyncMock()
        with pytest.raises(AuthError):
            await client.snapshot()
        client._login.assert_awaited_once()
    asyncio.run(run())


def test_mismatched_account_pages():
    import asyncio
    from unittest.mock import AsyncMock
    from custom_components.buhrmaster_energy.api import Client, AccountChanged
    from test_parser import SUMMARY as SUMMARY_HTML, DELIVERY as DELIVERY_HTML
    async def run():
        client = Client(None, 'synthetic', 'synthetic')
        client._page = AsyncMock(side_effect=[SUMMARY_HTML+'<select name="xchange_account"><option value="one">One</option></select>', DELIVERY_HTML+'<select name="xchange_account"><option value="two">Two</option></select>'])
        with pytest.raises(AccountChanged):
            await client.snapshot()
    asyncio.run(run())

# Minimal synthetic reproduction of the verified logged-out form structure.
VERIFIED_LOGIN = '''<form method="post" action="/search/"><input name="xsearch" type="text"></form>
<form method="post" action="/my-account/">
<input name="xusername" type="text"><input name="xpassword" type="password">
<input name="loginSubmit" type="submit" value="Log in">
<input name="action" type="hidden" value="loginuser"></form>'''


def test_verified_portal_contract():
    from custom_components.buhrmaster_energy.api import portal_login_payload
    url, payload = portal_login_payload(VERIFIED_LOGIN, 'example-user', 'example-pass')
    assert url == 'https://buhrmaster.com/my-account/'
    assert payload == {'xusername':'example-user','xpassword':'example-pass',
                       'loginSubmit':'Log in','action':'loginuser'}


@pytest.mark.parametrize('html', [VERIFIED_LOGIN.replace('xusername','newname'),
                                  VERIFIED_LOGIN.replace('loginuser','newaction'),
                                  VERIFIED_LOGIN.replace('Log in','Continue'),
                                  VERIFIED_LOGIN.replace('xpassword','newpassword')])
def test_changed_verified_contract(html):
    from custom_components.buhrmaster_energy.api import portal_login_payload
    with pytest.raises(UnsupportedPortal):
        portal_login_payload(html, 'example-user', 'example-pass')


def test_login_at_account_url():
    import asyncio
    from unittest.mock import AsyncMock
    from custom_components.buhrmaster_energy.api import Client, AuthError, SUMMARY
    async def run():
        client = Client(None, 'example-user', 'example-pass')
        client._request = AsyncMock(return_value=('https://buhrmaster.com'+SUMMARY, VERIFIED_LOGIN))
        with pytest.raises(AuthError):
            await client._page(SUMMARY)
    asyncio.run(run())


def test_login_posts_verified_fields():
    import asyncio
    from unittest.mock import AsyncMock
    from custom_components.buhrmaster_energy.api import Client, LOGIN, SUMMARY
    async def run():
        client = Client(None, 'example-user', 'example-pass')
        client._request = AsyncMock(side_effect=[('https://buhrmaster.com'+LOGIN, VERIFIED_LOGIN),
                                                  ('https://buhrmaster.com'+SUMMARY, '<h1>Account Summary</h1>')])
        await client._login()
        assert client._request.await_args.args == ('POST','https://buhrmaster.com'+LOGIN,
            {'xusername':'example-user','xpassword':'example-pass','loginSubmit':'Log in','action':'loginuser'})
    asyncio.run(run())
