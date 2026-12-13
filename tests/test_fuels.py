"""Synthetic coverage of advertised fuels, aliases and portal delimiters."""
import pytest

from custom_components.buhrmaster_energy.fuels import classify_fuel, split_fuel_label
from custom_components.buhrmaster_energy.parser import parse_delivery_summary
from test_parser import DELIVERY


@pytest.mark.parametrize(("label", "identifier"), [
    ("Propane", "propane"), (" LPG ", "propane"),
    ("Premium Heating Oil", "heating_oil"), ("Heating Oil", "heating_oil"),
    ("Bioheat® Fuel", "bioheat"), ("Bioheat", "bioheat"),
    ("Kerosene", "kerosene"), ("On-Road Diesel", "on_road_diesel"),
    ("Off-Road Diesel", "off_road_diesel"), ("off road diesel", "off_road_diesel"),
    ("Diesel", "diesel"), ("Gasoline", "gasoline"),
    ("Fuel Ox®", "fuel_ox"), ("Commercial Fuels", "unknown"),
    ("Unknown experimental fuel", "unknown"), ("", "unknown"),
])
def test_classification(label, identifier):
    assert classify_fuel(label).identifier == identifier


@pytest.mark.parametrize(("raw", "fuel", "depot"), [
    ("Propane - Saratoga", "Propane", "Saratoga"),
    ("On-Road Diesel - Scotia", "On-Road Diesel", "Scotia"),
    ("Off-Road Diesel", "Off-Road Diesel", None),
    ("Off-Road Diesel-Scotia", "Off-Road Diesel", "Scotia"),
    ("Propane-Saratoga", "Propane", "Saratoga"),
    ("Propane - North-East", "Propane", "North-East"),
    ("  Propane  -  Saratoga  ", "Propane", "Saratoga"),
    ("Bioheat® Fuel – Scotia", "Bioheat® Fuel", "Scotia"),
    ("Future-Fuel - Scotia", "Future-Fuel", "Scotia"),
    ("Unrecognized Fuel", "Unrecognized Fuel", None),
    ("Propane - N/A", "Propane", None),
    ("Propane - ", "Propane", None),
])
def test_split_and_delivery_parser(raw, fuel, depot):
    assert split_fuel_label(raw) == (fuel, depot)
    data = parse_delivery_summary(DELIVERY.replace("Propane - Example", raw))
    assert (data.fuel_type, data.fuel_depot) == (fuel, depot)


def test_energy_conversion_eligibility():
    assert classify_fuel("Propane").energy_conversion_units == ("kWh", "ft³")
    assert classify_fuel("Heating Oil").energy_conversion_units == ("kWh",)
    assert classify_fuel("Bioheat").requires_blend
    for label in ("Fuel Ox", "Unknown Fuel"):
        assert not classify_fuel(label).energy_conversion_units
