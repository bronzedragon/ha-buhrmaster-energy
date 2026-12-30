"""Verify refresh identity errors without needing a running Home Assistant."""
import asyncio
import importlib.util
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.buhrmaster_energy.identity import STABLE_ACCOUNT_KEY

PACKAGE = "custom_components.buhrmaster_energy"


@pytest.fixture
def coordinator_module(monkeypatch):
    class AuthFailed(Exception):
        pass

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, **kwargs):
            self.hass = hass

    saved = {}
    class Store:
        def __init__(self, hass, version, key, private=False):
            assert private
            self.key = key

        async def async_load(self):
            return saved.get(self.key)

        async def async_save(self, data):
            saved[self.key] = data

        async def async_remove(self):
            saved.pop(self.key, None)

    for name, attrs in [
        ("homeassistant", {}),
        ("homeassistant.helpers", {}),
        ("homeassistant.exceptions", {"ConfigEntryAuthFailed": AuthFailed}),
        ("homeassistant.helpers.update_coordinator", {
            "DataUpdateCoordinator": DataUpdateCoordinator, "UpdateFailed": UpdateFailed,
        }),
        ("homeassistant.helpers.storage", {"Store": Store}),
    ]:
        module = ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)

    from pathlib import Path
    source = Path(__file__).resolve().parents[1] / "custom_components/buhrmaster_energy/coordinator.py"
    # Import the real storage module, substituting only the external HA API.
    storage_spec = importlib.util.spec_from_file_location(PACKAGE + ".storage", source.with_name("storage.py"))
    storage = importlib.util.module_from_spec(storage_spec)
    monkeypatch.setitem(sys.modules, PACKAGE + ".storage", storage)
    storage_spec.loader.exec_module(storage)
    import custom_components.buhrmaster_energy as package
    monkeypatch.setattr(package, "storage", storage, raising=False)
    spec = importlib.util.spec_from_file_location(PACKAGE + "._coordinator_regression", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("observed", "error_name", "reason"), [
    (None, "UpdateFailed", "stable_identity_unverifiable"),
    ("b" * 64, "ConfigEntryAuthFailed", "stable_account_mismatch"),
])
def test_unverified_refresh_keeps_saved_account_and_archive(coordinator_module, observed, error_name, reason):
    m = coordinator_module
    coordinator = m.Coordinator.__new__(m.Coordinator)
    coordinator.account_key = "c" * 64
    coordinator.entry = SimpleNamespace(data={STABLE_ACCOUNT_KEY: "a" * 64})
    coordinator.client = SimpleNamespace(
        snapshot=AsyncMock(return_value=SimpleNamespace(account_key="d" * 64, stable_account_key=observed)),
        optional_pages=AsyncMock(),
    )
    coordinator.archive = SimpleNamespace(async_update=AsyncMock())
    coordinator.price_tracker = SimpleNamespace(async_update=AsyncMock())
    coordinator.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=Mock()))
    with pytest.raises(getattr(m, error_name), match=reason):
        asyncio.run(coordinator._async_update_data())
    coordinator.client.optional_pages.assert_not_awaited()
    coordinator.archive.async_update.assert_not_awaited()
    coordinator.price_tracker.async_update.assert_not_awaited()
    coordinator.hass.config_entries.async_update_entry.assert_not_called()
    assert coordinator.entry.data[STABLE_ACCOUNT_KEY] == "a" * 64


def test_poll_recovers_when_live_identity_returns(coordinator_module):
    from custom_components.buhrmaster_energy.api import Snapshot
    m = coordinator_module
    coordinator = m.Coordinator.__new__(m.Coordinator)
    coordinator.account_key = "c" * 64
    coordinator.entry = SimpleNamespace(data={STABLE_ACCOUNT_KEY: "a" * 64})
    verified = Snapshot("d" * 64, None, SimpleNamespace(fuel_type="Propane", last_delivery_date=None),
                        stable_account_key="a" * 64)
    coordinator.client = SimpleNamespace(
        snapshot=AsyncMock(side_effect=[
            SimpleNamespace(account_key="d" * 64, stable_account_key=None), verified,
        ]),
        optional_pages=AsyncMock(return_value=m.OptionalPages()),
    )
    coordinator.archive = SimpleNamespace(async_update=AsyncMock(return_value=None))
    coordinator.price_tracker = SimpleNamespace(async_update=AsyncMock(return_value=SimpleNamespace(status="baseline_captured", estimate=None)))
    coordinator.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=Mock()))
    async def refresh_twice():
        with pytest.raises(m.UpdateFailed, match="stable_identity_unverifiable"):
            await coordinator._async_update_data()
        coordinator.client.optional_pages.assert_not_awaited()
        result = await coordinator._async_update_data()
        assert result.account_key == verified.account_key
        assert result.stable_account_key == verified.stable_account_key
    asyncio.run(refresh_twice())
    coordinator.client.optional_pages.assert_awaited_once_with(verified.account_key)
    coordinator.archive.async_update.assert_awaited_once()
    coordinator.price_tracker.async_update.assert_awaited_once()
    coordinator.hass.config_entries.async_update_entry.assert_not_called()
