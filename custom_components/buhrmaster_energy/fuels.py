"""Conservative fuel classification; no prices or heating values are inferred."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class FuelProfile:
    identifier: str
    category: str
    energy_conversion_units: tuple[str, ...] = ()
    requires_blend: bool = False


def normalize_label(label: str) -> str:
    label = unicodedata.normalize("NFKC", label.replace("™", "").replace("®", ""))
    label = re.sub(r"[‐‑‒–—−]", "-", label)
    label = re.sub(r"\s*-\s*", "-", label)
    return " ".join(label.casefold().split())


_REGISTRY = (
    (FuelProfile("propane", "liquefied_gas", ("kWh", "ft³")),
     ("propane", "lp gas", "liquid propane", "lpg")),
    (FuelProfile("heating_oil", "liquid_fuel", ("kWh",)),
     ("premium heating oil", "heating oil", "fuel oil", "no. 2 heating oil")),
    (FuelProfile("bioheat", "liquid_fuel", ("kWh",), True),
     ("bioheat", "bioheat fuel")),
    (FuelProfile("kerosene", "liquid_fuel", ("kWh",)), ("kerosene",)),
    (FuelProfile("on_road_diesel", "liquid_fuel", ("kWh",)),
     ("on-road diesel", "on road diesel")),
    (FuelProfile("off_road_diesel", "liquid_fuel", ("kWh",)),
     ("off-road diesel", "off road diesel")),
    (FuelProfile("diesel", "liquid_fuel", ("kWh",)), ("diesel", "diesel fuel")),
    (FuelProfile("gasoline", "liquid_fuel", ("kWh",)), ("gasoline",)),
    (FuelProfile("fuel_ox", "fuel_additive"), ("fuel ox", "fuel ox fuel additive")),
)

_ALIASES = {
    normalize_label(alias): profile
    for profile, aliases in _REGISTRY
    for alias in (*aliases, profile.identifier)
}
_UNKNOWN = FuelProfile("unknown", "unknown")
_DASH = r"[-‐‑‒–—−]"


def classify_fuel(label: str) -> FuelProfile:
    """Match explicit aliases only, without guessing product or blend."""
    return _ALIASES.get(normalize_label(label), _UNKNOWN)


def split_fuel_label(label: str) -> tuple[str, str | None]:
    """Preserve complete known fuel names, including on/off-road diesel."""
    label = label.strip()
    if classify_fuel(label) != _UNKNOWN:
        return label, None
    separators = list(re.finditer(_DASH, label))
    # Try the longest recognized fuel prefix before falling back to a delimiter.
    for sep in reversed(separators):
        fuel = label[:sep.start()].strip()
        if classify_fuel(fuel) != _UNKNOWN:
            depot = label[sep.end():].strip()
            break
    else:
        # Prefer the explicit spaced separator for unfamiliar fuel names.
        sep = re.search(r"\s+" + _DASH + r"\s+", label)
        if sep is None and separators:
            sep = separators[0]
        if sep is None:
            return label, None
        fuel, depot = label[:sep.start()].strip(), label[sep.end():].strip()
    if depot.casefold() in {"", "n/a", "none", "not available", "-", "—"}:
        depot = None
    return fuel, depot
