"""Suggest what a tag means from its description or name. The engineer confirms every suggestion."""

import re

from app.engine.meanings import COMPOSITION, MASS_FLOW, MEANINGS, PRESSURE, PRESSURE_DROP, TEMPERATURE

from .types import Suggestion

NOT_A_MEASUREMENT = re.compile(r"\b(?:set ?point|sp|valve|output|op|alarm|level|position|ratio)\b")

# The first tier that matches decides: "reboiler steam flow" is about steam, not about the reboiler.
SUBJECTS = (
    {
        "feed": r"\bfeed\b",
        "distillate": r"\bdistillate\b|\b(?:overhead|top) product\b",
        "bottoms": r"\bbottoms\b|\bbottom product\b|\bresidue\b",
        "reflux": r"\breflux\b",
        "steam": r"\bsteam\b(?! (?:condensate|trap)\b)",
        "condensate": r"\bcondensate\b",
    },
    {"top": r"\b(?:top|head|overhead)\b", "bottom": r"\b(?:bottom|base|sump|reboiler)\b"},
    {"column": r"\b(?:column|tower)\b"},
)
QUANTITIES = {
    "flow": (r"\bflow(?: ?rate)?\b", MASS_FLOW),
    "temperature": (r"\btemp(?:erature)?\b", TEMPERATURE),
    "pressure_drop": (r"\bpressure drop\b|\bdifferential pressure\b|\bdelta p\b|\bdp\b", PRESSURE_DROP),
    "pressure": (r"(?<!differential )\bpress(?:ure)?\b(?! drop)", PRESSURE),
    "composition": (r"\b(?:purity|assay|composition|concentration|content)\b", COMPOSITION),
}
MEANING_OF = {
    ("feed", "flow"): "feed_flow",
    ("feed", "temperature"): "feed_temperature",
    ("feed", "composition"): "feed_composition",
    ("distillate", "flow"): "distillate_flow",
    ("distillate", "composition"): "distillate_purity",
    ("bottoms", "flow"): "bottoms_flow",
    ("bottoms", "temperature"): "bottom_temperature",
    ("reflux", "flow"): "reflux_flow",
    ("steam", "flow"): "steam_flow",
    ("steam", "pressure"): "steam_pressure",
    ("steam", "temperature"): "steam_temperature",
    ("condensate", "temperature"): "condensate_temperature",
    ("top", "pressure"): "column_pressure",
    ("top", "temperature"): "top_temperature",
    ("bottom", "temperature"): "bottom_temperature",
    ("column", "pressure"): "column_pressure",
    ("column", "pressure_drop"): "column_dp",
}
IMPURITY = re.compile(r"\b(?:water|moisture|impurit\w+)\b")

SPELLINGS = {
    "t/h": "t/h te/h tonne/h tonnes/h",
    "kg/h": "kg/h",
    "kg/min": "kg/min",
    "kg/s": "kg/s",
    "lb/h": "lb/h pph",
    "klb/h": "klb/h kpph",
    "degC": "c celsius",
    "degF": "f fahrenheit",
    "K": "k kelvin",
    "bar": "bar bara bar(a)",
    "bar(g)": "barg bar(g)",
    "mbar": "mbar mbara mbar(a) hpa",
    "kPa": "kpa kpaa kpa(a)",
    "kPa(g)": "kpag kpa(g)",
    "MPa": "mpa mpaa mpa(a)",
    "psi": "psi psia psi(a)",
    "psi(g)": "psig psi(g)",
    "mmHg": "mmhg torr",
    "inH2O": "inh2o inwc",
    "wt%": "wt% wt-% %wt %w/w %(w/w) %(m/m) w% mass%",
    "kg/kg": "kg/kg g/g",
    "ppm(w)": "ppm(w) ppmw mg/kg",
}
UNIT_OF = {spelling: unit for unit, spellings in SPELLINGS.items() for spelling in spellings.split()}
NO_REFERENCE = {"bar", "mbar", "hpa", "kpa", "mpa", "psi", "mmhg"}


def suggest(name: str, description: str, file_unit: str, source: str) -> Suggestion | None:
    text = description or name
    words = _words(text)
    if NOT_A_MEASUREMENT.search(words):
        return None
    spelling = _plain_unit(file_unit)
    unit = UNIT_OF.get(spelling)
    quantity = _quantity(words, unit)
    if quantity == "composition" and IMPURITY.search(words):
        return None
    meanings = {MEANING_OF.get((subject, quantity)) for subject in _subjects(words)} - {None}
    if len(meanings) != 1:
        return None
    meaning = MEANINGS[meanings.pop()]
    if meaning.source != source:
        return None

    reason = f"'{text}' matches {meaning.label}."
    if unit not in meaning.units:
        unit = None
        reason += (
            f" The unit '{file_unit}' is not exact or not supported."
            if file_unit
            else " The file has no unit."
        )
        reason += " Choose the unit."
    elif quantity == "pressure" and spelling in NO_REFERENCE:
        reason += f" The unit '{file_unit}' does not say gauge or absolute. Absolute is assumed, so check it."
    return Suggestion(meaning.id, unit, reason)


def known_units(text: str) -> list[str]:
    """The app's units that a unit text can mean. "bar" can be absolute or gauge: it does not say which."""
    spelling = _plain_unit(text)
    unit = UNIT_OF.get(spelling)
    if unit is None:
        return []
    gauge = f"{unit}(g)"
    return [unit, gauge] if spelling in NO_REFERENCE and gauge in SPELLINGS else [unit]


def _words(text: str) -> str:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower())


def _plain_unit(text: str) -> str:
    plain = re.sub(r"[\s°._]|deg(?:rees?)?", "", text.lower())
    return plain.replace("hour", "h").replace("hr", "h").replace("lbs", "lb").replace("lbm", "lb")


def _quantity(words: str, unit: str | None) -> str | None:
    """Words come first. The unit fills in for missing words, and must not contradict them."""
    named = {quantity for quantity, (pattern, _) in QUANTITIES.items() if re.search(pattern, words)}
    measured = {quantity for quantity, (_, units) in QUANTITIES.items() if unit in units}
    possible = named & measured if named and measured else named or measured
    return possible.pop() if len(possible) == 1 else None


def _subjects(words: str) -> set[str]:
    for tier in SUBJECTS:
        found = {subject for subject, pattern in tier.items() if re.search(pattern, words)}
        if found:
            return found
    return set()
