from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.const import UnitOfVolume
from .entity import BuhrmasterEntity
from .parser import balance_fields
from .fuels import classify_fuel
from .history import PageStatus
from homeassistant.helpers.entity import EntityCategory
from .conversions import conversion_attributes, delivery_conversion_attributes

# key, name, device class, unit, state class, accessor, enum options, default enabled
M = SensorDeviceClass.MONETARY
D = SensorDeviceClass.DATE
V = SensorDeviceClass.VOLUME
S = SensorDeviceClass.VOLUME_STORAGE
E = SensorDeviceClass.ENUM
SPECS = [
 ('account_balance','Account Balance',M,'USD',None,lambda s:s.account.balance,None,True),
 ('account_balance_date','Account Balance Date',D,None,None,lambda s:s.account.balance_date,None,True),
 ('credit_balance','Credit Balance',M,'USD',None,lambda s:balance_fields(s.account.balance)['credit_balance'],None,True),
 ('outstanding_balance','Outstanding Balance',M,'USD',None,lambda s:balance_fields(s.account.balance)['outstanding_balance'],None,True),
 ('account_status','Account Status',E,None,None,lambda s:balance_fields(s.account.balance)['account_status'],['credit','outstanding','settled'],True),
 ('last_payment_amount','Last Payment Amount',M,'USD',None,lambda s:s.account.last_payment_amount,None,True),
 ('last_payment_date','Last Payment Date',D,None,None,lambda s:s.account.last_payment_date,None,True),
 ('tank_capacity','Tank Capacity',S,UnitOfVolume.GALLONS,None,lambda s:s.delivery.tank_capacity_gal,None,False),
 ('fuel_type','Fuel Type',None,None,None,lambda s:s.delivery.fuel_type,None,True),
 ('fuel_depot','Fuel Depot',None,None,None,lambda s:s.delivery.fuel_depot,None,True),
 ('delivery_type','Delivery Type',None,None,None,lambda s:s.delivery.delivery_type,None,True),
 ('last_delivery_date','Last Delivery Date',D,None,None,lambda s:s.delivery.last_delivery_date,None,True),
 ('last_delivery_volume','Last Delivery Volume',V,UnitOfVolume.GALLONS,None,lambda s:s.delivery.last_delivery_volume_gal,None,True),
 ('transaction_history_status','Transaction History Status',E,None,None,lambda s:s.optional.history.status.value,[v.value for v in PageStatus],True),
 ('billing_status','Billing Status',E,None,None,lambda s:s.optional.billing.value,[v.value for v in PageStatus],True),
 ('last_purchase_price_per_gal','Last Purchase Price USD/gal',None,'USD/gal',None,lambda s:s.prices.per_gal,None,True),
 ('last_purchase_price_per_kwh','Last Purchase Price USD/kWh',None,'USD/kWh',None,lambda s:s.prices.per_kwh,None,True),
 ('last_purchase_price_per_ft3','Last Purchase Price USD/ft³',None,'USD/ft³',None,lambda s:s.prices.per_ft3,None,False),
]

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(BuhrmasterSensor(entry.runtime_data,spec) for spec in SPECS)

class BuhrmasterSensor(BuhrmasterEntity,SensorEntity):
    def __init__(self,coordinator,spec):
        key,name,device,unit,state,accessor,options,enabled = spec
        super().__init__(coordinator,key)
        self._history_metadata = key == 'transaction_history_status'
        self._price_metadata = key.startswith('last_purchase_price_')
        self._price_key = key
        if key in ('transaction_history_status', 'billing_status'):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._fuel_metadata = key == 'fuel_type'
        self._delivery_metadata = key == 'last_delivery_volume'
        self._attr_name = name
        self._attr_device_class = device
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state
        self._attr_options = options
        self._attr_entity_registry_enabled_default = enabled
        self.accessor = accessor
    @property
    def extra_state_attributes(self):
        if self._price_metadata:
            return self.coordinator.data.prices.attributes(self._price_key)
        if self._history_metadata:
            return {'visible_transaction_count': self.coordinator.data.optional.history.visible_count}
        if self._delivery_metadata:
            delivery = self.coordinator.data.delivery
            return delivery_conversion_attributes(delivery.last_delivery_volume_gal, delivery.fuel_type)
        if not self._fuel_metadata:
            return None
        profile = classify_fuel(self.coordinator.data.delivery.fuel_type)
        return {
            'fuel_identifier': profile.identifier,
            'fuel_category': profile.category,
            'energy_conversion_units': list(profile.energy_conversion_units),
            'requires_blend_information': profile.requires_blend,
            **conversion_attributes(self.coordinator.data.delivery.fuel_type),
        }

    @property
    def native_value(self):
        return self.accessor(self.coordinator.data)
