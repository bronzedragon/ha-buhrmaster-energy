"""Verify the real sensor classes suggest precision without rounding native values."""
from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

PACKAGE = "custom_components.buhrmaster_energy"


@pytest.fixture
def sensor_module(monkeypatch):
    class SensorEntity:
        _attr_suggested_display_precision = None

    class CoordinatorEntity:
        def __init__(self, coordinator):
            self.coordinator = coordinator

    for name, attrs in [
        ("homeassistant", {}),
        ("homeassistant.components", {}),
        ("homeassistant.components.sensor", {
            "SensorEntity": SensorEntity,
            "SensorDeviceClass": SimpleNamespace(
                MONETARY="monetary", DATE="date", VOLUME="volume",
                VOLUME_STORAGE="volume_storage", ENUM="enum"),
        }),
        ("homeassistant.const", {"UnitOfVolume": SimpleNamespace(GALLONS="gal")}),
        ("homeassistant.helpers", {}),
        ("homeassistant.helpers.entity", {"EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")}),
        ("homeassistant.helpers.update_coordinator", {"CoordinatorEntity": CoordinatorEntity}),
        ("homeassistant.helpers.device_registry", {"DeviceInfo": dict}),
    ]:
        module = ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)

    root = Path(__file__).resolve().parents[1] / "custom_components/buhrmaster_energy"
    import custom_components.buhrmaster_energy as package
    entity_spec = importlib.util.spec_from_file_location(PACKAGE + ".entity", root / "entity.py")
    entity_module = importlib.util.module_from_spec(entity_spec)
    monkeypatch.setitem(sys.modules, PACKAGE + ".entity", entity_module)
    monkeypatch.setattr(package, "entity", entity_module, raising=False)
    entity_spec.loader.exec_module(entity_module)
    spec = importlib.util.spec_from_file_location(PACKAGE + "._sensor_precision_regression", root / "sensor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("key", "attribute", "precision"), [
    ("last_purchase_price_per_gal", "per_gal", 3),
    ("last_purchase_price_per_kwh", "per_kwh", 5),
    ("last_purchase_price_per_ft3", "per_ft3", 5),
])
def test_price_display_precision_preserves_native_value(sensor_module, key, attribute, precision):
    value = Decimal("1.1234567890123456789")
    prices = SimpleNamespace(**{attribute: value})
    coordinator = SimpleNamespace(account_key="synthetic", data=SimpleNamespace(prices=prices))
    spec = next(spec for spec in sensor_module.SPECS if spec[0] == key)
    sensor = sensor_module.BuhrmasterSensor(coordinator, spec)
    assert sensor._attr_suggested_display_precision == precision
    assert sensor.native_value is value
    assert sensor._attr_unique_id == f"synthetic_{key}"
    setattr(prices, attribute, None)
    assert sensor.native_value is None


def test_other_sensors_keep_existing_precision(sensor_module):
    coordinator = SimpleNamespace(account_key="synthetic", data=None)
    for spec in sensor_module.SPECS:
        if spec[0].startswith("last_purchase_price_"):
            continue
        sensor = sensor_module.BuhrmasterSensor(coordinator, spec)
        assert sensor._attr_suggested_display_precision is None
