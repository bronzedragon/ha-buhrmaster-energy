import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .api import Client, AuthError, UnsupportedPortal, PortalError
from .const import DOMAIN

class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, data):
        session = async_create_clientsession(self.hass, auto_cleanup=False)
        try:
            return await Client(session, data[CONF_USERNAME], data[CONF_PASSWORD]).snapshot()
        finally:
            # Release this temporary cookie session without closing HA's connector.
            session.detach()

    async def _form(self, step_id, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                snapshot = await self._validate(user_input)
            except AuthError:
                errors['base'] = 'invalid_auth'
            except UnsupportedPortal:
                errors['base'] = 'unsupported_portal'
            except (PortalError, aiohttp.ClientError, TimeoutError):
                errors['base'] = 'cannot_connect'
            else:
                await self.async_set_unique_id(snapshot.account_key)
                if step_id == 'reauth_confirm':
                    self._abort_if_unique_id_mismatch(reason='wrong_account')
                    return self.async_update_reload_and_abort(self._get_reauth_entry(),data_updates=user_input)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title='Buhrmaster Energy',data=user_input)
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema({
            vol.Required(CONF_USERNAME): TextSelector(),
            vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}),errors=errors)

    async def async_step_user(self, user_input=None):
        return await self._form('user',user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._form('reauth_confirm',user_input)
