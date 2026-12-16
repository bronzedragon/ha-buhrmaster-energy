"""Exercise integration lifecycle with a fake HA-managed session."""
import asyncio
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.buhrmaster_energy import async_setup_entry, async_unload_entry

PREFIX = "custom_components.buhrmaster_energy"


@pytest.fixture
def lifecycle(monkeypatch):
    session = SimpleNamespace(detach=Mock(), close=AsyncMock())
    client = SimpleNamespace(session=session)
    coordinator = SimpleNamespace(client=client, async_config_entry_first_refresh=AsyncMock())
    create_session = Mock(return_value=session)
    for name, attrs in [
        ("homeassistant", {}),
        ("homeassistant.helpers", {}),
        ("homeassistant.helpers.aiohttp_client", {"async_create_clientsession": create_session}),
        (PREFIX + ".api", {"Client": Mock(return_value=client)}),
        (PREFIX + ".coordinator", {"Coordinator": Mock(return_value=coordinator)}),
    ]:
        module = ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)
    # Relative imports use sys.modules; also replace cached package attributes.
    import custom_components.buhrmaster_energy as package
    for name in ("api", "coordinator"):
        monkeypatch.setattr(package, name, sys.modules[PREFIX + "." + name], raising=False)
    hass = SimpleNamespace(config_entries=SimpleNamespace(
        async_forward_entry_setups=AsyncMock(),
        async_unload_platforms=AsyncMock(return_value=True),
    ))
    entry = SimpleNamespace(data={"username": "example", "password": "synthetic"})
    return session, coordinator, create_session, hass, entry


def test_setup_and_unload(lifecycle):
    session, coordinator, create_session, hass, entry = lifecycle
    assert asyncio.run(async_setup_entry(hass, entry))
    create_session.assert_called_once_with(hass, auto_cleanup=False)
    assert entry.runtime_data is coordinator
    session.detach.assert_not_called()
    assert asyncio.run(async_unload_entry(hass, entry))
    session.detach.assert_called_once()
    session.close.assert_not_awaited()


@pytest.mark.parametrize("stage", ["refresh", "platforms"])
def test_setup_failure_detaches(lifecycle, stage):
    session, coordinator, _, hass, entry = lifecycle
    operation = (coordinator.async_config_entry_first_refresh if stage == "refresh"
                 else hass.config_entries.async_forward_entry_setups)
    operation.side_effect = RuntimeError("synthetic failure")
    with pytest.raises(RuntimeError):
        asyncio.run(async_setup_entry(hass, entry))
    session.detach.assert_called_once()
    session.close.assert_not_awaited()


def test_failed_unload_retains_session(lifecycle):
    session, coordinator, _, hass, entry = lifecycle
    entry.runtime_data = coordinator
    hass.config_entries.async_unload_platforms.return_value = False
    assert not asyncio.run(async_unload_entry(hass, entry))
    session.detach.assert_not_called()
    session.close.assert_not_awaited()
