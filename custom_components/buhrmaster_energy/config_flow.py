import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .api import Client, AuthError, UnsupportedPortal, PortalError
from .const import CONF_LOCAL_TAX_RATE, DOMAIN
from .pricing import parse_local_tax_rate
from .identity import STABLE_ACCOUNT_KEY, verified_stable_key, identity_status, refresh_identity_status

ORIGINAL_SELECTOR = 'original_account_selector'

class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return BuhrmasterOptionsFlow()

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
                credentials = {CONF_USERNAME: user_input[CONF_USERNAME], CONF_PASSWORD: user_input[CONF_PASSWORD]}
                if step_id == 'reauth_confirm':
                    entry = self._get_reauth_entry()
                    saved_stable = entry.data.get(STABLE_ACCOUNT_KEY)
                    stable = verified_stable_key(entry.unique_id, saved_stable,
                                                 snapshot.account_key, snapshot.stable_account_key,
                                                 user_input.get(ORIGINAL_SELECTOR))
                    exact = identity_status(entry.unique_id, snapshot.account_key) == 'matched'
                    if stable is None and (saved_stable is not None or not exact):
                        status = refresh_identity_status(entry.unique_id, saved_stable,
                                                         snapshot.account_key, snapshot.stable_account_key)
                        if status == 'stable_identity_unverifiable':
                            errors['base'] = 'unsupported_portal'
                        else:
                            errors['base'] = 'identity_proof_required' if saved_stable is None else 'wrong_service_account'
                    else:
                        if stable is not None:
                            credentials[STABLE_ACCOUNT_KEY] = stable
                        # Keep the existing entry unique ID and registry associations.
                        return self.async_update_reload_and_abort(entry,data_updates=credentials)
                else:
                    await self.async_set_unique_id(snapshot.account_key)
                    self._abort_if_unique_id_configured()
                    if snapshot.stable_account_key is not None:
                        if any(e.data.get(STABLE_ACCOUNT_KEY) == snapshot.stable_account_key
                               for e in self._async_current_entries()):
                            return self.async_abort(reason='already_configured')
                        credentials[STABLE_ACCOUNT_KEY] = snapshot.stable_account_key
                    return self.async_create_entry(title='Buhrmaster Energy',data=credentials)
        schema = {
            vol.Required(CONF_USERNAME): TextSelector(),
            vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        }
        if step_id == 'reauth_confirm':
            schema[vol.Optional(ORIGINAL_SELECTOR)] = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema(schema), errors=errors)

    async def async_step_user(self, user_input=None):
        return await self._form('user',user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._form('reauth_confirm',user_input)


class BuhrmasterOptionsFlow(config_entries.OptionsFlowWithReload):
    """Configure an optional effective fuel sales-tax percentage per account."""

    async def async_step_init(self, user_input=None):
        errors = {}
        options = dict(self.config_entry.options)
        if user_input is not None:
            try:
                rate = parse_local_tax_rate(user_input.get(CONF_LOCAL_TAX_RATE))
            except ValueError:
                errors[CONF_LOCAL_TAX_RATE] = "invalid_local_tax_rate"
            else:
                if rate is None:
                    options.pop(CONF_LOCAL_TAX_RATE, None)
                else:
                    options[CONF_LOCAL_TAX_RATE] = format(rate, "f")
                return self.async_create_entry(title="", data=options)
        schema = vol.Schema({vol.Optional(CONF_LOCAL_TAX_RATE): TextSelector()})
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input if user_input is not None else options
            ),
            errors=errors,
        )
