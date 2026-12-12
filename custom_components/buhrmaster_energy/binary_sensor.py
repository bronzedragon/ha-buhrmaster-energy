from homeassistant.components.binary_sensor import BinarySensorEntity
from .entity import BuhrmasterEntity

def automatic_delivery(value):
    mode = value.strip().lower()
    if mode == "automatic":
        return True
    if mode in {"will call", "will-call", "on demand", "on-demand", "manual"}:
        return False
    return None

SPECS = [
 ('account_in_credit','Account in Credit',lambda s:s.account.balance < 0),
 ('automatic_delivery','Automatic Delivery',lambda s: automatic_delivery(s.delivery.delivery_type)),
 ('budget_billing','Budget Billing',lambda s:s.account.budget_billing),
]

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities(BuhrmasterBinary(entry.runtime_data,spec) for spec in SPECS)

class BuhrmasterBinary(BuhrmasterEntity,BinarySensorEntity):
    def __init__(self,coordinator,spec):
        key,name,self.accessor = spec
        super().__init__(coordinator,key)
        self._attr_name = name
    @property
    def is_on(self):
        return self.accessor(self.coordinator.data)
