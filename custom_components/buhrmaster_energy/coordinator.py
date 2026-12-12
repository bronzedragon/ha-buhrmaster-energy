import logging
import aiohttp
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import AuthError, PortalError
from .const import DOMAIN, UPDATE_INTERVAL

class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.account_key = entry.unique_id

    async def _async_update_data(self):
        try:
            data = await self.client.snapshot()
        except AuthError:
            raise ConfigEntryAuthFailed('Portal login failed') from None
        except (PortalError, aiohttp.ClientError, TimeoutError):
            raise UpdateFailed('Unable to retrieve Buhrmaster account data') from None
        if data.account_key != self.account_key:
            raise UpdateFailed('Unexpected account identity')
        return data
