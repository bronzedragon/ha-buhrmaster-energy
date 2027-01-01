"""Administrator-only local historical reconciliation; no portal write actions."""
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service

from .const import DOMAIN
from .inference import ReconciliationError

RECONCILE_DELIVERY = "reconcile_delivery"
SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): cv.string,
    vol.Required("delivery_date"): cv.string,
    vol.Required("volume_gal"): vol.Any(str, int, float),
    vol.Required("balance_before"): vol.Any(str, int, float),
    vol.Required("balance_after"): vol.Any(str, int, float),
    vol.Required("balance_after_date"): cv.string,
    vol.Required("confirmed"): cv.boolean,
})


@callback
def async_setup_services(hass):
    async def handle_reconciliation(call):
        entry = hass.config_entries.async_get_entry(call.data["config_entry_id"])
        if entry is None or entry.domain != DOMAIN or entry.state != ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="reconciliation_entry_not_loaded"
            )
        values = {key: value for key, value in call.data.items() if key != "config_entry_id"}
        try:
            await entry.runtime_data.async_reconcile_delivery(**values)
        except ReconciliationError as exc:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=str(exc)
            ) from None
        except Exception:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="reconciliation_storage_failed"
            ) from None

    service.async_register_admin_service(
        hass, DOMAIN, RECONCILE_DELIVERY, handle_reconciliation, schema=SCHEMA
    )
