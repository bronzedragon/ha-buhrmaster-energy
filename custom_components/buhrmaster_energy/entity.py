from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from .const import DOMAIN, BASE_URL

class BuhrmasterEntity(CoordinatorEntity):
    _attr_has_entity_name = True
    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self._attr_unique_id = f'{coordinator.account_key}_{key}'
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN,coordinator.account_key)},
            name='Buhrmaster Energy', manufacturer='Buhrmaster Energy Group',
            configuration_url=BASE_URL+'/account-summary/')
