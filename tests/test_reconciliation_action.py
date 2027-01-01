"""Exercise actual action registration and dispatch with external HA doubles only."""
import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.buhrmaster_energy import async_setup

PREFIX = "custom_components.buhrmaster_energy"


def test_admin_action_registration_and_dispatch(monkeypatch):
    class ServiceValidationError(Exception):
        def __init__(self, *, translation_domain, translation_key):
            super().__init__(translation_key)

    registered = Mock()
    loaded = object()
    target = SimpleNamespace(domain="buhrmaster_energy", state=loaded,
                             runtime_data=SimpleNamespace(async_reconcile_delivery=AsyncMock()))
    hass = SimpleNamespace(config_entries=SimpleNamespace(
        async_get_entry=Mock(side_effect=lambda key: target if key == "synthetic" else None)
    ))
    for name, attrs in [
        ("homeassistant", {}),
        ("homeassistant.config_entries", {"ConfigEntryState": SimpleNamespace(LOADED=loaded)}),
        ("homeassistant.core", {"callback": lambda fn: fn}),
        ("homeassistant.exceptions", {"HomeAssistantError": ServiceValidationError,
                                      "ServiceValidationError": ServiceValidationError}),
        ("homeassistant.helpers", {}),
        ("homeassistant.helpers.config_validation", {"string": str, "boolean": bool}),
        ("homeassistant.helpers.service", {"async_register_admin_service": registered}),
    ]:
        module = ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)

    path = Path(__file__).resolve().parents[1] / "custom_components/buhrmaster_energy/services.py"
    spec = importlib.util.spec_from_file_location(PREFIX + ".services", path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, PREFIX + ".services", module)
    spec.loader.exec_module(module)
    import custom_components.buhrmaster_energy as package
    monkeypatch.setattr(package, "services", module, raising=False)
    assert asyncio.run(async_setup(hass, {}))
    args, kwargs = registered.call_args
    assert args[:3] == (hass, "buhrmaster_energy", "reconcile_delivery")
    handler, schema = args[3], kwargs["schema"]
    values = dict(delivery_date="2025-02-02", volume_gal="35", balance_before="-250",
                  balance_after="-110", balance_after_date="2025-02-05", confirmed=True)
    asyncio.run(handler(SimpleNamespace(data=schema({"config_entry_id": "synthetic", **values}))))
    target.runtime_data.async_reconcile_delivery.assert_awaited_once_with(**values)
    with pytest.raises(ServiceValidationError, match="reconciliation_entry_not_loaded"):
        asyncio.run(handler(SimpleNamespace(data=schema({"config_entry_id": "other", **values}))))
