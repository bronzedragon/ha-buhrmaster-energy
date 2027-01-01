"""Exercise the actual options flow with Home Assistant framework doubles."""
import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from custom_components.buhrmaster_energy.const import CONF_LOCAL_TAX_RATE


@pytest.fixture
def options_flow(monkeypatch):
    class ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    class OptionsFlowWithReload:
        @staticmethod
        def add_suggested_values_to_schema(schema, values):
            return schema

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

    class TextSelector:
        def __call__(self, value):
            return str(value)

    for name, attrs in [
        ("homeassistant", {}),
        ("homeassistant.config_entries", {"ConfigFlow": ConfigFlow, "OptionsFlowWithReload": OptionsFlowWithReload}),
        ("homeassistant.core", {"callback": lambda fn: fn}),
        ("homeassistant.const", {"CONF_USERNAME": "username", "CONF_PASSWORD": "password"}),
        ("homeassistant.helpers", {}),
        ("homeassistant.helpers.aiohttp_client", {"async_create_clientsession": None}),
        ("homeassistant.helpers.selector", {"TextSelector": TextSelector,
                                             "TextSelectorConfig": object, "TextSelectorType": object}),
    ]:
        module = ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)

    path = Path(__file__).resolve().parents[1] / "custom_components/buhrmaster_energy/config_flow.py"
    spec = importlib.util.spec_from_file_location("custom_components.buhrmaster_energy._options_regression", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    entry = SimpleNamespace(options={CONF_LOCAL_TAX_RATE: "8", "unrelated": True})
    flow = module.ConfigFlow.async_get_options_flow(entry)
    assert isinstance(flow, OptionsFlowWithReload)
    flow.config_entry = entry
    return flow


def test_options_form_and_save(options_flow):
    form = asyncio.run(options_flow.async_step_init())
    assert form["type"] == "form"
    assert form["step_id"] == "init"
    assert str(next(iter(form["data_schema"].schema))) == CONF_LOCAL_TAX_RATE
    result = asyncio.run(options_flow.async_step_init({CONF_LOCAL_TAX_RATE: "4"}))
    assert result["data"] == {CONF_LOCAL_TAX_RATE: "4", "unrelated": True}


@pytest.mark.parametrize("user_input", [{}, {CONF_LOCAL_TAX_RATE: ""}])
def test_options_clear(options_flow, user_input):
    result = asyncio.run(options_flow.async_step_init(user_input))
    assert result["data"] == {"unrelated": True}


def test_options_invalid(options_flow):
    result = asyncio.run(options_flow.async_step_init({CONF_LOCAL_TAX_RATE: "-4"}))
    assert result["type"] == "form"
    assert result["errors"] == {CONF_LOCAL_TAX_RATE: "invalid_local_tax_rate"}
    assert options_flow.config_entry.options[CONF_LOCAL_TAX_RATE] == "8"
