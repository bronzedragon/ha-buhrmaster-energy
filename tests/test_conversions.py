"""Fuel conversions are tested independently of Home Assistant and the portal."""
from decimal import Decimal as D
import pytest
from custom_components.buhrmaster_energy.conversions import (
    energy_factor, gallons_to_kwh, gallons_to_liters, liters_to_gallons,
    gallons_to_vapor_ft3, price_per_kwh, price_per_vapor_ft3,
    conversion_attributes, delivery_conversion_attributes,
)


def test_compatibility():
    assert energy_factor("Propane") == D("26.8")
    assert energy_factor("Heating Oil") == D("40.7")
    assert energy_factor("Kerosene") == D("39.56")
    assert gallons_to_vapor_ft3(1, "LPG") == D("35.97")
    assert gallons_to_liters(1) == D("3.785411784")
    assert liters_to_gallons(gallons_to_liters(21)) == D(21)
    assert gallons_to_kwh(21, "Propane") == D("562.8")
    assert gallons_to_vapor_ft3(21, "Propane") == D("755.37")
    assert price_per_kwh(D("2.68"), "Propane") == D("0.1")
    assert price_per_vapor_ft3(D("3.597"), "Propane") == D("0.1")


@pytest.mark.parametrize("fuel", ["Propane", "Heating Oil", "Kerosene",
    "Diesel", "On-Road Diesel", "Off-Road Diesel", "Gasoline"])
def test_heating_value_basis(fuel):
    assert energy_factor(fuel) > energy_factor(fuel, "LHV") > 0
    assert gallons_to_kwh(0, fuel) == 0
    if fuel != "Propane":
        assert gallons_to_vapor_ft3(10, fuel) is None
        assert price_per_vapor_ft3(3, fuel) is None


@pytest.mark.parametrize("basis", ["HHV", "LHV"])
def test_blend(basis):
    assert energy_factor("Bioheat", basis) is None
    zero = energy_factor("Bioheat", basis, biodiesel_percent=0)
    full = energy_factor("Bioheat", basis, biodiesel_percent=100)
    assert zero == energy_factor("Heating Oil", basis)
    assert full < zero
    assert energy_factor("Bioheat", basis, biodiesel_percent=20) == zero * D(".8") + full * D(".2")


@pytest.mark.parametrize("fuel", ["Future Fuel", "Fuel Ox", "Bioheat"])
def test_missing_energy(fuel):
    assert gallons_to_kwh(12, fuel) is None
    assert price_per_kwh(3, fuel) is None
    assert gallons_to_vapor_ft3(12, fuel) is None


@pytest.mark.parametrize("bad", [-1, "NaN", "Infinity", "not a number", True])
def test_invalid_quantity(bad):
    with pytest.raises(ValueError):
        gallons_to_liters(bad)
    with pytest.raises(ValueError):
        gallons_to_kwh(bad, "Propane")


@pytest.mark.parametrize("bad", [-1, 101, "NaN"])
def test_invalid_blend(bad):
    with pytest.raises(ValueError):
        energy_factor("Bioheat", biodiesel_percent=bad)


def test_missing_values_and_attributes():
    assert gallons_to_liters(None) is None
    assert gallons_to_kwh(None, "Propane") is None
    assert price_per_kwh(None, "Propane") is None
    assert price_per_vapor_ft3(None, "Propane") is None
    assert gallons_to_liters(0) == 0
    with pytest.raises(ValueError):
        energy_factor("Propane", "invalid")
    with pytest.raises(ValueError):
        energy_factor("Propane", biodiesel_percent=10)
    assert conversion_attributes("Propane")["kwh_per_gallon_hhv"] == 26.8
    assert conversion_attributes("Bioheat")["kwh_per_gallon_hhv"] is None
    assert delivery_conversion_attributes(21, "Propane")["delivered_energy_kwh_hhv"] == 562.8
    assert delivery_conversion_attributes(None, "Propane")["delivered_liters"] is None
