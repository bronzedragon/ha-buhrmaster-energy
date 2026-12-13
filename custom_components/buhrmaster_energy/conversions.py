"""Estimated thermal energy and volume conversions; not consumption telemetry."""
from decimal import Decimal, InvalidOperation
from typing import Literal
from .fuels import classify_fuel

D = Decimal
LITERS_PER_GALLON = D("3.785411784")
# Existing Tank Utility NG / NYSERDA convention, reference conditions unspecified.
PROPANE_VAPOR_FT3_PER_GAL = D("35.97")
# International Table Btu: 1055.05585262 joules (rounded).
KWH_PER_BTU = D("1055.05585262") / D("3600000")
Basis = Literal["HHV", "LHV"]

AFDC = "https://afdc.energy.gov/fuels/properties"
ORNL = "https://info.ornl.gov/sites/publications/Files/Pub132663.pdf"
TANK = "https://github.com/bronzedragon/home-assistant-tank-utility-ng/blob/main/custom_components/tank_utility_ng/const.py"
NYSERDA = "https://github.com/bronzedragon/ha-nyserda-heating-fuels/blob/main/custom_components/nyserda_heating_fuels/sensor.py"

# HHV compatibility defaults from the companion integrations.
# LHV: AFDC for propane/diesel; ORNL TEDB ed.38 Table B.4 for distillate
# and kerosene-type jet fuel (representative proxies for heating products).
# Gasoline uses the midpoint of AFDC gasoline/E10 ranges, not a claimed blend.
def _btu(value):
    return D(value) * KWH_PER_BTU

_DIESEL = (_btu("138490"), _btu("128488"))
_FACTORS = {
    "propane": (D("26.8"), _btu("84250")),
    "heating_oil": (D("40.7"), _btu("131800")),
    "kerosene": (D("39.56"), _btu("128100")),
    "diesel": _DIESEL,
    "on_road_diesel": _DIESEL,
    "off_road_diesel": _DIESEL,
    "gasoline": (_btu("122364"), _btu("114102")),
}
_B100 = (_btu("127960"), _btu("119550"))


def _nonnegative(value):
    """Return a finite Decimal; invalid measurements are rejected."""
    try:
        result = D(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Expected a finite nonnegative number") from exc
    if not result.is_finite() or result < 0:
        raise ValueError("Expected a finite nonnegative number")
    return result


def energy_factor(fuel: str, basis: Basis = "HHV", *, biodiesel_percent=None):
    """Return estimated kWh per US liquid gallon, or None if unknown.

    Bioheat uses a caller-supplied volume percentage of B100 blended with
    conventional heating oil. No blend is inferred from the product name.
    """
    if basis not in ("HHV", "LHV"):
        raise ValueError("Heating value basis must be HHV or LHV")
    i = 0 if basis == "HHV" else 1
    identifier = classify_fuel(fuel).identifier
    if biodiesel_percent is not None:
        percent = _nonnegative(biodiesel_percent)
        if percent > 100:
            raise ValueError("Biodiesel percentage must be between 0 and 100")
        if identifier != "bioheat":
            raise ValueError("Biodiesel blend applies only to Bioheat")
    else:
        percent = None
    if identifier == "bioheat":
        if percent is None:
            return None
        fraction = percent / D(100)
        return _FACTORS["heating_oil"][i] * (1 - fraction) + _B100[i] * fraction
    factors = _FACTORS.get(identifier)
    return None if factors is None else factors[i]


def gallons_to_liters(gallons):
    return None if gallons is None else _nonnegative(gallons) * LITERS_PER_GALLON


def liters_to_gallons(liters):
    return None if liters is None else _nonnegative(liters) / LITERS_PER_GALLON


def gallons_to_kwh(gallons, fuel: str, basis: Basis = "HHV", *, biodiesel_percent=None):
    factor = energy_factor(fuel, basis, biodiesel_percent=biodiesel_percent)
    if gallons is None:
        return None
    quantity = _nonnegative(gallons)
    return None if factor is None else quantity * factor


def gallons_to_vapor_ft3(gallons, fuel: str):
    """Estimated vapor equivalent; not liquid cubic feet or a gas meter reading."""
    if gallons is None:
        return None
    quantity = _nonnegative(gallons)
    return quantity * PROPANE_VAPOR_FT3_PER_GAL if classify_fuel(fuel).identifier == "propane" else None


def price_per_kwh(price_per_gallon, fuel: str, basis: Basis = "HHV", *, biodiesel_percent=None):
    factor = energy_factor(fuel, basis, biodiesel_percent=biodiesel_percent)
    if price_per_gallon is None:
        return None
    price = _nonnegative(price_per_gallon)
    return None if factor is None else price / factor


def price_per_vapor_ft3(price_per_gallon, fuel: str):
    if price_per_gallon is None:
        return None
    price = _nonnegative(price_per_gallon)
    return price / PROPANE_VAPOR_FT3_PER_GAL if classify_fuel(fuel).identifier == "propane" else None


def _display(value):
    return None if value is None else round(float(value), 6)


def conversion_attributes(fuel: str):
    """JSON-safe reference metadata; no assumed blend or measured heat."""
    identifier = classify_fuel(fuel).identifier
    sources = {
        "propane": [TANK, NYSERDA, AFDC],
        "heating_oil": [NYSERDA, ORNL],
        "kerosene": [NYSERDA, ORNL],
        "bioheat": [NYSERDA, ORNL, AFDC],
        "gasoline": [AFDC],
        "diesel": [AFDC],
        "on_road_diesel": [AFDC],
        "off_road_diesel": [AFDC],
    }
    return {
        "liters_per_us_gallon": float(LITERS_PER_GALLON),
        "energy_basis": "HHV",
        "kwh_per_gallon_hhv": _display(energy_factor(fuel)),
        "kwh_per_gallon_lhv": _display(energy_factor(fuel, "LHV")),
        "vapor_ft3_per_gallon": float(PROPANE_VAPOR_FT3_PER_GAL) if identifier == "propane" else None,
        "vapor_reference_conditions": "legacy approximate factor; temperature and pressure unspecified" if identifier == "propane" else None,
        "conversion_estimated": True,
        "conversion_sources": sources.get(identifier, []),
    }


def delivery_conversion_attributes(gallons, fuel: str):
    return {
        "delivered_liters": _display(gallons_to_liters(gallons)),
        "delivered_energy_kwh_hhv": _display(gallons_to_kwh(gallons, fuel)),
        "delivered_energy_kwh_lhv": _display(gallons_to_kwh(gallons, fuel, "LHV")),
        "delivered_vapor_ft3": _display(gallons_to_vapor_ft3(gallons, fuel)),
        "conversion_estimated": True,
        "quantity_kind": "fuel_delivery_not_consumption",
    }
