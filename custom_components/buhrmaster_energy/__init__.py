"""Buhrmaster Energy integration."""
# Lazy imports allow standalone parser tests without Home Assistant installed.
async def async_setup_entry(hass, entry):
    from homeassistant.helpers.aiohttp_client import async_create_clientsession
    from .api import Client
    from .const import PLATFORMS
    from .coordinator import Coordinator
    # Separate cookies per account; HA owns the shared connector.
    session = async_create_clientsession(hass, auto_cleanup=False)
    try:
        client = Client(session, entry.data['username'], entry.data['password'])
        coordinator = Coordinator(hass, entry, client)
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        session.detach()
        raise
    return True

async def async_unload_entry(hass, entry):
    from .const import PLATFORMS
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data.client.session.detach()
        return True
    return False

async def async_remove_entry(hass, entry):
    from .storage import history_store, inference_store
    await history_store(hass, entry.entry_id).async_remove()
    await inference_store(hass, entry.entry_id).async_remove()
