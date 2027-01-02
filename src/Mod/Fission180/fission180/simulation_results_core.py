# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's RESULTS tab of a Static Stress study, the rules: no FreeCAD, no Qt (unit tested on
their own; the mesh helpers use numpy when it is there, as FreeCAD always has it).

What lives here: the legend's result list (Fusion's result types and their components), units
and conversions, the colour map and its legend, the safety factor targets and the sentence that
says what they mean, the deformation scale and the animation, the outer surface of a tetrahedral
mesh (what is drawn), a ray against that surface (probes), a plane through the mesh (slice
plane), and the report as HTML. The document side is simulation_results.py; the display and
the commands are simulation_results_ui.py. Spec: docs/fission180/parity/simulation.md, section
"Results"; Fusion's behaviour with sources: docs/fission180/dev/research/fusion-simulation.md,
section 5.
"""

import html
import math

from . import simulation_core as sim
from . import simulation_nonlinear_core as nl
from . import simulation_studies_core as rules
from . import typed_number
from .i18n import LANGUAGES, language, pair, right_to_left, tfmt, tjoin, tr
from .saved_words import known_words

# -- the result list -------------------------------------------------------------------------------
# Fusion's legend: a first drop-down picks the result type, a second one its component (research
# 5.3 and 5.5). Each entry: (group key, Fusion's name, ((result key, component name), ...)). The
# result keys are simulation_core.RESULTS's.
LEGEND = (
    ("safety", tr("Safety Factor"), (("safety", tr("Safety Factor")),)),
    (
        "stress",
        tr("Stress"),
        (
            ("von_mises", tr("Von Mises")),
            ("principal_1", tr("1st Principal")),
            ("principal_3", tr("3rd Principal")),
            ("sxx", tr("Normal XX")),
            ("syy", tr("Normal YY")),
            ("szz", tr("Normal ZZ")),
            ("sxy", tr("Shear XY")),
            ("syz", tr("Shear YZ")),
            ("szx", tr("Shear ZX")),
        ),
    ),
    (
        "displacement",
        tr("Displacement"),
        (("displacement", tr("Total")), ("dx", "X"), ("dy", "Y"), ("dz", "Z")),
    ),
    (
        "strain",
        tr("Strain"),
        (
            ("strain", tr("Equivalent")),
            ("strain_1", tr("1st Principal")),
            ("strain_3", tr("3rd Principal")),
            ("exx", tr("Normal XX")),
            ("eyy", tr("Normal YY")),
            ("ezz", tr("Normal ZZ")),
            ("exy", tr("Shear XY")),
            ("eyz", tr("Shear YZ")),
            ("ezx", tr("Shear ZX")),
        ),
    ),
    # Fusion's Contact Pressure (a study with a contact that can open: Separation, Rough)
    ("contact", tr("Contact Pressure"), (("contact_pressure", tr("Pressure")),)),
)
MODE_LEGEND = (
    ("mode", tr("Mode Shape"), (("mode", tr("Total")), ("mode_x", "X"), ("mode_y", "Y"), ("mode_z", "Z"))),
)
HEAT_LEGEND = (
    ("temperature", tr("Temperature"), (("temperature", tr("Temperature")),)),
    (
        "heat_flux",
        tr("Heat Flux"),
        (("heat_flux", tr("Total")), ("heat_flux_x", "X"), ("heat_flux_y", "Y"), ("heat_flux_z", "Z")),
    ),
    ("gradient", tr("Thermal Gradient"), (("gradient", tr("Total")),)),
)
# How a part shakes at a frequency: how far each place swings, and its highest stress in a swing
SHAKE_LEGEND = tuple(
    (key, name, tuple(p for p in parts if p[0] in rules.SHAKE_RESULTS))
    for want in ("displacement", "stress")
    for key, name, parts in LEGEND
    if key == want
)
MOLD_LEGEND = tuple((key, title, ((key, title),)) for key, title, _unit in sim.MOLD_RESULTS)
# A study solved step by step keeps every moment: of the strain only its size, and what stays of it
_STEP_STRAIN = ("strain", tr("Strain"), (("strain", tr("Equivalent")), ("plastic_strain", tr("Equivalent Plastic"))))
STEP_LEGEND = tuple(_STEP_STRAIN if group[0] == "strain" else group for group in LEGEND)
# An Event Simulation: how fast each place moves, and how fast that changes
EVENT_ONLY = (
    ("velocity", tr("Velocity"), (("velocity", tr("Total")),)),
    ("acceleration", tr("Acceleration"), (("acceleration", tr("Total")),)),
)
ALL_LEGENDS = LEGEND + MODE_LEGEND + HEAT_LEGEND + MOLD_LEGEND + (_STEP_STRAIN,) + EVENT_ONLY


def legend_of(kind):
    """The result groups of a study type, in the legend's order."""
    if kind == rules.SHAKE:
        return SHAKE_LEGEND
    own = rules.simulation_own.rules_of(kind)
    if hasattr(own, "legend_of"):
        return own.legend_of()
    if rules.has_modes(kind):
        return MODE_LEGEND
    if kind == "thermal":
        return HEAT_LEGEND
    if kind == rules.MOLDING:
        return MOLD_LEGEND
    if kind == "thermal_stress":
        return LEGEND + HEAT_LEGEND
    if kind == nl.EVENT:
        return STEP_LEGEND + EVENT_ONLY
    if nl.stepped(kind):
        return STEP_LEGEND
    return LEGEND


# results Fission 180 works out itself from the solve's strain tensor at each node (the engine lists
# the equivalent strain): (key, Fusion's name)
EXTRA_RESULTS = (
    ("strain_1", tr("Strain: 1st Principal")),
    ("strain_3", tr("Strain: 3rd Principal")),
    ("exx", tr("Strain: Normal XX")),
    ("eyy", tr("Strain: Normal YY")),
    ("ezz", tr("Strain: Normal ZZ")),
    ("exy", tr("Strain: Shear XY")),
    ("eyz", tr("Strain: Shear YZ")),
    ("ezx", tr("Strain: Shear ZX")),
)
DEFAULT_RESULT = "safety"  # Fusion opens a Static Stress study's results on Safety Factor


def groups(kind=rules.STATIC):
    """[(group key, name)] of a study type in the legend's order."""
    return [(key, name) for key, name, _parts in legend_of(kind)]


def components(group, kind=None):
    """[(result key, component name)] of a result group (kind: those a study type has)."""
    for key, _name, parts in legend_of(kind) if kind else ALL_LEGENDS:
        if key == group:
            return list(parts)
    return []


def group_of(result):
    """The group key a result key belongs to ("von_mises" -> "stress")."""
    for key, _name, parts in ALL_LEGENDS:
        if any(r == result for r, _c in parts):
            return key
    return None


def group_name(group):
    for key, name, _parts in ALL_LEGENDS:
        if key == group:
            return name
    return str(group)


def result_keys(kind=rules.STATIC):
    """The results of a study type, in the legend's order."""
    return [r for _k, _n, parts in legend_of(kind) for r, _c in parts]


def is_result(result):
    """Whether this is a result of any study type."""
    return group_of(result) is not None


def common_results(kinds):
    """The results every one of these study types has, in the legend's order (Compare)."""
    kinds = list(kinds)
    return [k for k in result_keys(kinds[0]) if all(k in result_keys(o) for o in kinds[1:])]


def default_result(kind=rules.STATIC):
    """The result a study's legend opens on."""
    return rules.default_result(kind)


def result_name(result):
    """Fusion's full name of a result: "Stress: Von Mises", "Displacement: X", "Safety Factor"."""
    for key, name in EXTRA_RESULTS:
        if key == result:
            return name
    return sim.result_title(result)


def principal(xx, yy, zz, xy, yz, zx):
    """(largest, smallest) principal value of a symmetric tensor at every node (numpy arrays
    of its components)."""
    np = _np()
    n = len(xx)
    t = np.empty((n, 3, 3))
    t[:, 0, 0], t[:, 1, 1], t[:, 2, 2] = xx, yy, zz
    t[:, 0, 1] = t[:, 1, 0] = xy
    t[:, 1, 2] = t[:, 2, 1] = yz
    t[:, 0, 2] = t[:, 2, 0] = zx
    w = np.linalg.eigvalsh(t)  # ascending
    return w[:, 2], w[:, 0]


# -- units -----------------------------------------------------------------------------------------
# The legend's unit drop-down (research 5.5 and 6): metric or English, switched on the fly, not
# offered for the safety factor or strain (no unit). The first unit of each kind is Fission 180's own
# (simulation_core.UNITS: mm, MPa).
UNIT_CHOICES = {
    "stress": ("MPa", "kPa", "Pa", "psi", "ksi"),
    "displacement": ("mm", "cm", "m", "in"),
    "safety": ("",),
    "strain": ("",),
    "mode": ("",),
    "temperature": ("°C", "K", "°F"),
    "heat_flux": ("kW/m²", "W/m²", "W/mm²", "BTU/(h ft²)"),
    "gradient": ("°C/mm", "K/m", "°F/in"),
    "fill_time": ("s",),
    "eject_time": ("s",),
    "fill_confidence": ("%",),
    "solidified": ("%",),
    "weld_lines": ("°",),
    "air_traps": ("",),
    "velocity": ("mm/s", "m/s", "in/s", "ft/s"),
    "acceleration": ("mm/s²", "m/s²", "g", "ft/s²"),
}
# how many of each unit make one of the base unit (MPa, mm)
_PER_BASE = {
    "MPa": 1.0,
    "kPa": 1000.0,
    "Pa": 1.0e6,
    "psi": 145.0377377302092,
    "ksi": 0.1450377377302092,
    "mm": 1.0,
    "cm": 0.1,
    "m": 0.001,
    "in": 1.0 / 25.4,
    "": 1.0,
    "°C": 1.0,
    "K": 1.0,
    "°F": 1.8,
    "kW/m²": 1.0,
    "W/m²": 1000.0,
    "W/mm²": 0.001,
    "BTU/(h ft²)": 316.998331,
    "°C/mm": 1.0,
    "K/m": 1000.0,
    "°F/in": 45.72,
    "s": 1.0,
    "%": 1.0,
    "°": 1.0,
    "mm/s": 1.0,
    "m/s": 0.001,
    "in/s": 1.0 / 25.4,
    "ft/s": 1.0 / 304.8,
    "mm/s²": 1.0,
    "m/s²": 0.001,
    "g": 1.0 / 9806.65,
    "ft/s²": 1.0 / 304.8,
}
_ZERO_AT = {"K": 273.15, "°F": 32.0}  # what 0 °C is in the other temperature units


def kind_of(result):
    """ "stress" | "displacement" | "safety" | "strain" | "mode" | "temperature" | "heat_flux" |
    "gradient" for a result key."""
    group = group_of(result)
    if group == "contact":
        return "stress"  # (a pressure: the stress units)
    if group in ("fill_pressure", "wall_thickness"):
        return "stress" if group == "fill_pressure" else "displacement"
    return group if group in UNIT_CHOICES else "strain"


def units_for(result):
    return list(UNIT_CHOICES.get(kind_of(result), ("",)))


def base_unit(result):
    return units_for(result)[0]


def convert(value, unit):
    """A value in Fission 180's base unit (MPa, mm, °C) given in `unit`. None stays None."""
    if value is None:
        return None
    return float(value) * _PER_BASE.get(unit, 1.0) + _ZERO_AT.get(unit, 0.0)


def to_base(value, unit):
    """convert() the other way: a value in `unit` in Fission 180's base unit."""
    return (float(value) - _ZERO_AT.get(unit, 0.0)) / _PER_BASE.get(unit, 1.0)


_IMPERIAL = {"temperature": "°F", "heat_flux": "BTU/(h ft²)", "gradient": "°F/in"}
# (of an event: m/s and how many times its weight, not a million mm/s2)
_EVENT_UNITS = {"velocity": ("m/s", "ft/s"), "acceleration": ("g", "g")}


def design_unit(result, length):
    """The unit a result is shown in first for a design in `length` units (Document Settings >
    Units: "mm", "cm", "m", "in", "ft"): Fusion's Simulation follows the design's units
    (research 6): displacement in its length unit (inches for feet), stress in psi for inches
    and feet, MPa otherwise."""
    kind = kind_of(result)
    imperial = length in ("in", "ft")
    if kind == "displacement":
        if imperial:
            return "in"
        return length if length in UNIT_CHOICES["displacement"] else "mm"
    if kind == "stress":
        return "psi" if imperial else "MPa"
    if imperial and kind in _IMPERIAL:
        return _IMPERIAL[kind]
    if kind in _EVENT_UNITS:
        return _EVENT_UNITS[kind][imperial]
    return base_unit(result)


def unit_ok(result, unit):
    return unit in units_for(result)


# -- numbers ---------------------------------------------------------------------------------------
def fmt(value, digits=4):
    """A result value as the legend shows it (simulation_core.fmt: 4 significant figures)."""
    if value is None:
        return "-"
    try:
        if value != value:  # NaN
            return "-"
    except TypeError:
        return str(value)
    return sim.fmt(value, digits)


BOLT_COLUMNS = [
    tr("Bolt"),
    tr("Diameter (mm)"),
    tr("Preload (N)"),
    tr("Axial force (N)"),
    tr("Shear force (N)"),
    tr("Bending moment (N mm)"),
    tr("Stress in the bolt (MPa)"),
]


def clean_reactions(found, tol=1e-6):
    """{label: (fx, fy, fz)} with the solver's rounding noise taken away: a part within
    `tol` of the largest part of them all is 0 (a 50 N reaction showed "Y 1.3e-7, Z -5e-6")."""
    largest = max([abs(c) for v in found.values() for c in v] + [0.0])
    limit = tol * largest
    return {
        label: tuple(0.0 if abs(c) <= limit else float(c) for c in vector)
        for label, vector in found.items()
    }


def fmt_plain(value, digits=4):
    """Like fmt() but never with an exponent for everyday sizes (200000, not 2e5): material
    tables."""
    if value is None:
        return "-"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    if value != value or value == 0 or not (1e-4 <= abs(value) < 1e12):
        return fmt(value, digits)
    decimals = max(0, digits - 1 - int(math.floor(math.log10(abs(value)))))
    text = "%.*f" % (decimals, round(value, decimals))
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def fmt_mm(value):
    """A place's coordinate in mm as typed (to the micrometre, no trailing zeros)."""
    if value is None or value != value:
        return "-"
    text = "%.3f" % float(value)
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def quiet(value, most):
    """`value`, or 0 when it is only the rounding left over beside `most`, the largest one of the
    whole run (a part that is back shows 0 mm, not 1.3e-13 mm)."""
    if value is None or not most or abs(value) >= 1e-9 * abs(most):
        return value
    return 0.0


def with_unit(value, unit, digits=4):
    text = fmt(value, digits)
    return "%s %s" % (text, unit) if unit and text != "-" else text


# -- colours ---------------------------------------------------------------------------------------
TEXELS = 256  # colour map texture width
BANDS = 9  # Fusion's legend can show colour bands instead of a smooth blend (research 5.5)
NO_VALUE = (0.55, 0.57, 0.6)  # a node with no value (no strength for the safety factor)
# The safety factor target bands (Fusion's guided results, research 5.4): below the lower target,
# between the targets, above the upper target
BAND_COLOURS = {
    "below": (0.91, 0.22, 0.2),
    "meets": (0.98, 0.78, 0.18),
    "above": (0.22, 0.55, 0.95),
}


def scale(result, lo, hi):
    """(lo, hi, reverse) of the colour scale of a result (simulation_core.scale_for: the safety
    factor from 0 to the cap with red low, everything else min to max with red high)."""
    return sim.scale_for(result, lo, hi)


def position(value, lo, hi, reverse=False):
    """Where `value` sits on the colour map, 0 (blue) .. 1 (red); None for no value."""
    if value is None or value != value:
        return None
    if lo is None or hi is None or hi - lo <= 1e-300:
        t = 0.0
    else:
        t = (float(value) - lo) / (hi - lo)
    t = min(max(t, 0.0), 1.0)
    return 1.0 - t if reverse else t


def map_colour(t, banded=False):
    """(r, g, b) of colour map position t (0 blue .. 1 red); banded: the colour of t's band."""
    if t is None:
        return NO_VALUE
    t = min(max(float(t), 0.0), 1.0)
    if banded:
        band = min(int(t * BANDS), BANDS - 1)
        t = (band + 0.5) / BANDS
    return sim.colour(t, 0.0, 1.0)


def target_band(value, lower, upper):
    """ "below" | "meets" | "above" for a safety factor and the two targets (None: no value)."""
    if value is None or value != value:
        return None
    if value < lower:
        return "below"
    if value > upper:
        return "above"
    return "meets"


def texture_rows(banded=False, targets=None):
    """The colour map texture: two rows of TEXELS RGB bytes, the map (blue left, red right) and
    the colour of "no value". With `targets` (lower, upper) the safety factor target bands
    (the texture position of a safety factor is 1 - value / SAFETY_CAP)."""
    row = bytearray()
    for i in range(TEXELS):
        t = (i + 0.5) / TEXELS
        if targets is not None:
            value = (1.0 - t) * sim.SAFETY_CAP
            colour = BAND_COLOURS[target_band(value, targets[0], targets[1])]
        else:
            colour = map_colour(t, banded)
        row.extend(int(round(255 * min(max(c, 0.0), 1.0))) for c in colour)
    grey = bytearray(int(round(255 * c)) for c in NO_VALUE) * TEXELS
    return bytes(row + grey)


def texture_coordinate(t):
    """(s, t) texture coordinate of a colour map position (None = the "no value" row)."""
    if t is None:
        return (0.5, 0.75)
    return (min(max(float(t), 0.0), 1.0), 0.25)


# -- the legend ------------------------------------------------------------------------------------
def legend(result, stats, unit=None, count=9, banded=False, targets=None, span=None):
    """What the legend shows for a result: {"title", "group", "component", "unit", "ticks":
    [(value in unit, text, position 0..1 from the bottom)], "min", "max" (in unit, texts),
    "reverse", "lo", "hi" (the colour scale, base unit), "bands"}.

    `stats`: {"min", "max"} of the result in Fission 180's base unit (simulation.summary()'s
    stats). The safety factor's scale is 0 .. SAFETY_CAP whatever its values (Fusion shows it
    capped at 15); with `targets` its bar shows the three target bands. `span` (lo, hi in the
    base unit): the colours run over that range instead of the result's own (Legend Min/Max;
    never for the safety factor, as in Fusion)."""
    unit = unit if unit is not None and unit_ok(result, unit) else base_unit(result)
    lo_v = stats.get("min") if stats else None
    hi_v = stats.get("max") if stats else None
    lo, hi, reverse = scale(result, lo_v, hi_v)
    custom = span is not None and result != "safety"
    if custom:
        lo, hi = span_ok(span, lo, hi)
    most = max(abs(lo or 0.0), abs(hi or 0.0)) if custom else None
    if result == "safety":
        count = 11  # 0, 1.5, 3 ... 15: round numbers on the capped scale
    ticks = []
    for value in sim.legend_ticks(lo, hi, count):
        pos = 0.0 if hi is None or lo is None or hi == lo else (value - lo) / (hi - lo)
        shown = convert(value, unit)
        ticks.append((shown, fmt(shown), pos))
    group = group_of(result)
    component = next((c for _g, _n, parts in ALL_LEGENDS for r, c in parts if r == result), "")
    out = {
        "result": result,
        "title": result_name(result),
        "group": group_name(group),
        "component": component,
        "unit": unit,
        "ticks": ticks,
        "min": convert(lo_v, unit),
        "max": convert(hi_v, unit),
        "min_text": with_unit(convert(quiet(lo_v, most), unit), unit),
        "max_text": with_unit(convert(quiet(hi_v, most), unit), unit),
        "lo": lo,
        "hi": hi,
        "reverse": reverse,
        "banded": bool(banded),
        "bands": None,
        "custom": custom,
        "span_text": (
            tr("Colours from {lo} to {hi}", lo=with_unit(convert(lo, unit), unit), hi=with_unit(convert(hi, unit), unit))
            if custom
            else ""
        ),
    }
    if result == "safety" and targets is not None:
        out["bands"] = [
            ("above", tr("Above {target}", target=fmt(targets[1])), BAND_COLOURS["above"]),
            ("meets", tr("{lower} to {upper}", lower=fmt(targets[0]), upper=fmt(targets[1])), BAND_COLOURS["meets"]),
            ("below", tr("Below {target}", target=fmt(targets[0])), BAND_COLOURS["below"]),
        ]
    return out


def dragged_span(lo, hi, end, fraction, least=0.01):
    """The colour range after dragging one end of the legend's bar: `end` "hi" or "lo",
    `fraction` where it was let go (0 = the bottom of the bar, 1 = the top, of the range shown
    now); the two ends stay at least `least` of the range apart."""
    lo, hi = float(lo), float(hi)
    span = hi - lo
    if span <= 0:
        return lo, hi
    fraction = min(max(float(fraction), 0.0), 1.0)
    value = lo + fraction * span
    if end == "hi":
        return lo, max(value, lo + least * span)
    return min(value, hi - least * span), hi


def span_ok(span, lo=None, hi=None):
    """A valid colour range (lo < hi) from a set one, else the result's own (lo, hi)."""
    try:
        a, b = float(span[0]), float(span[1])
    except (TypeError, ValueError, IndexError):
        return lo, hi
    if not (math.isfinite(a) and math.isfinite(b)) or a == b:
        return lo, hi
    return (a, b) if a < b else (b, a)


# -- the safety factor target ----------------------------------------------------------------------
# Fusion's Results Details judge the lowest safety factor against a lower and an upper target
# (research 5.4; Autodesk Learn: "set as three with a lower limit and six is the upper limit").
DEFAULT_TARGETS = (3.0, 6.0)


def targets(lower=None, upper=None):
    """Valid (lower, upper) targets: positive, lower <= upper, defaults for what is missing."""
    lo = DEFAULT_TARGETS[0] if lower is None else float(lower)
    hi = DEFAULT_TARGETS[1] if upper is None else float(upper)
    lo = min(max(lo, 0.01), sim.SAFETY_CAP)
    hi = min(max(hi, lo), sim.SAFETY_CAP)
    return lo, hi


def verdict(min_safety, lower, upper, where=None, doubt="", breaks=False, lattice=""):
    """_judged, unless the loads do not add up with the reactions (`doubt`:
    simulation_balance.sentence): then that is the headline ("doubt"), never a green one. The same
    with a lattice in the study (`lattice`: what is not known of it), whose walls nobody judged."""
    found = _judged(min_safety, lower, upper, where, breaks)
    if doubt:
        return "doubt", doubt, [tr("As it was solved: {verdict}", verdict=found[1])] + ([lattice] if lattice else [])
    if not lattice:
        return found
    if min_safety is None or min_safety != min_safety:
        return "doubt", lattice, []
    return "doubt", lattice, [tr("Of the solid parts alone (its skin too): {verdict}", verdict=found[1])]


def _judged(min_safety, lower, upper, where=None, breaks=False):
    """(state, headline, advice) for the lowest safety factor of a study: state "below" /
    "meets" / "above" / "none"; the headline says it in a sentence (Fission 180's words), naming
    the body it is in (`where`) when the study has several; the advice is a list of short
    sentences."""
    if min_safety is None or min_safety != min_safety:
        return (
            "none",
            tr("No safety factor: the study material has no strength to compare the stress with."),
            [tr("Choose a study material with a yield strength (Study Materials).")],
        )
    said = {"value": fmt(min_safety), "body": where, "lower": fmt(lower), "upper": fmt(upper)}
    state = target_band(min_safety, lower, upper)
    if state == "below":
        head = (
            tr("Below the safety factor target: the lowest safety factor is {value}, in {body} (target {lower}).", **said)
            if where
            else tr("Below the safety factor target: the lowest safety factor is {value} (target {lower}).", **said)
        )
        advice = [
            tr("Add material where the stress is high (thicker walls, bigger fillets)."),
            tr("Choose a stronger material in Study Materials."),
            tr("Check that the loads and constraints are what you meant."),
        ]
        if min_safety < 1.0:
            worse = (
                tr("Below 1 the part breaks under these loads.")
                if breaks
                else tr("Below 1 the part bends for good (it yields) under these loads.")
            )
            head = tjoin(" ", [head, worse])
        else:
            advice.insert(
                0,
                tr("Above 1 the part does not break, but it has less margin than the target asks.")
                if breaks
                else tr("Above 1 the part does not yield, but it has less margin than the target asks."),
            )
        return state, head, advice
    if state == "above":
        return (
            state,
            tr("Meets the safety factor target with room to spare: the lowest safety factor is {value}, in {body} "
            "(more than {upper}).", **said)
            if where
            else tr("Meets the safety factor target with room to spare: the lowest safety factor is {value} "
            "(more than {upper}).", **said),
            [
                tr("The part is much stronger than needed: material could be removed to make it "
                "lighter."),
            ],
        )
    return (
        state,
        tr("Meets the safety factor target: the lowest safety factor is {value}, in {body} (target {lower} to {upper}).", **said)
        if where
        else tr("Meets the safety factor target: the lowest safety factor is {value} (target {lower} to {upper}).", **said),
        [tr("Make the mesh finer near the lowest safety factor to confirm the number.")],
    )


def short_verdict(min_safety, lower, upper, doubt="", breaks=False, lattice=""):
    """(state, text) for the legend: the lowest safety factor against the targets in a few
    words (Results Details has the whole sentence)."""
    if doubt:
        return "doubt", tr("Do not trust these results yet: Results Details says why")
    if lattice:
        return "doubt", tr("Not of the lattice itself: Results Details says more")
    if min_safety is None or min_safety != min_safety:
        return "none", tr("No safety factor (no strength)")
    state = target_band(min_safety, lower, upper)
    value = fmt(min_safety)
    if state == "below":
        if min_safety < 1.0:
            return state, (
                tr("Lowest {value}: below 1, the part breaks", value=value)
                if breaks
                else tr("Lowest {value}: below 1, the part yields", value=value)
            )
        return state, tr("Lowest {value}: below the target {lower}", value=value, lower=fmt(lower))
    if state == "above":
        return state, tr("Lowest {value}: above {upper}, very strong", value=value, upper=fmt(upper))
    return state, tr("Lowest {value}: meets the target {lower} to {upper}", value=value, lower=fmt(lower), upper=fmt(upper))


LIMITS = (
    tr("Linear static stress: small deflections, the material stays elastic and the same in every "
    "direction (for a print tick 3D-printed in Study Materials), loads do not change. Results are "
    "a guide, not a guarantee.")
)


def limits(kind=rules.STATIC):
    """What a study type leaves out: the sentence under its results and in its report."""
    return rules.LIMITS_OF.get(kind, LIMITS)


OUT_OF_DATE = (
    tr("These results are out of date: the design or the study changed after the solve. Solve "
    "again to see results for the design as it is now.")
)


def dated(state, head, old):
    """(state, headline) as they are shown: of results out of date the headline itself says so, and
    never in the colour of a good one. A doubt keeps its own colour."""
    if not old or not head:
        return state, head
    return ("doubt" if state == "doubt" else "old"), tr("Out of date, solve again. It said: {verdict}", verdict=head)


NOTHING_IN_COMMON = (
    tr("These studies have no result in common to compare: choose studies of the same type (a "
    "Thermal Stress study also compares with a Static Stress or a Thermal one).")
)
NO_RESULTS = tr("This study has no results yet: solve it (SETUP > Solve).")


# -- the tables of Results Details and the report --------------------------------------------------
def body_table(kind, rows, stress="MPa", length="mm", heat="°C"):
    """(headers, [cell texts], column of the safety factor or None) of the table per body.
    rows: simulation_results.body_rows; the units the numbers are shown in."""
    head, columns, safety = [tr("Body"), tr("Material")], [], None
    if rules.has_modes(kind):
        head.append(tr("Largest movement (% of the shape's largest)"))
        columns.append(lambda r: fmt(100.0 * (r.get("mode_max") or 0.0), 3))
    if rules.has_safety(kind) or kind == rules.SHAKE:
        safety = 4
        head += [
            tr("Strength ({unit})", unit=stress),
            tr("Max von Mises ({unit})", unit=stress),
            tr("Min safety factor"),
            tr("Max displacement ({unit})", unit=length),
        ]
        columns += [
            lambda r: tfmt(
                "{strength} ({basis})",
                strength=fmt(convert(r["strength"], stress)),
                basis=tr("ultimate, lower than yield", about="which strength")
                if r.get("breaks_first")
                else tr("yield", about="which strength")
                if r["basis"] == "yield"
                else tr("ultimate", about="which strength"),
            ),
            lambda r: fmt(convert(r["von_mises_max"], stress)),
            lambda r: fmt(r["safety_min"]),
            lambda r: fmt(convert(r["displacement_max"], length)),
        ]
    if kind == rules.MOLDING:
        head += [tr("Full after (s)"), tr("Thickest wall ({unit})", unit=length)]
        columns += [
            lambda r: fmt(r.get("fill_time_max")),
            lambda r: fmt(convert(r.get("wall_thickness_max"), length)),
        ]
    if nl.stepped(kind):
        head.append(tr("Permanent strain (%)"))
        columns.append(lambda r: fmt(100.0 * (r.get("plastic_max") or 0.0), 3))
    if rules.has_heat(kind):
        head += [
            tr("Lowest temperature ({unit})", unit=heat),
            tr("Highest temperature ({unit})", unit=heat),
            tr("Conductivity (W/(m K))"),
        ]
        columns += [
            lambda r: fmt(convert(r.get("temperature_min"), heat)),
            lambda r: fmt(convert(r.get("temperature_max"), heat)),
            lambda r: fmt_plain(r.get("conductivity")),
        ]
    out = [
        [str(r["body"]), str(r["material"] or "-")] + [column(r) for column in columns]
        for r in rows
    ]
    return head, out, safety


# -- compare ---------------------------------------------------------------------------------------
COMPARE_MOST = 4  # Fusion compares up to 4 studies (research 5.11)


def compare_axis(boxes):
    """The axis (0 = X, 1 = Y) to put the models side by side along: the one they are thinnest
    in (two beams lie side by side, not end to end); Z stays the up direction."""
    if not boxes:
        return 0
    dx = max(b[3] - b[0] for b in boxes)
    dy = max(b[4] - b[1] for b in boxes)
    return 1 if dy < dx else 0


def compare_offsets(boxes, gap=0.25, axis=0):
    """Shifts along `axis` (0 X, 1 Y, 2 Z) that put each model (bounding box (xmin, ymin, zmin,
    xmax, ymax, zmax)) beside the one before it, `gap` x the widest model apart (at least a
    quarter of its size along the axis); the first stays where it is."""
    if not boxes:
        return []
    widest = max(b[3 + axis] - b[axis] for b in boxes) or 1.0
    size = max(max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) for b in boxes) or 1.0
    space = max(gap * widest, 0.1 * size)
    shifts = [0.0]
    end = boxes[0][3 + axis]
    for box in boxes[1:]:
        start = end + space
        shifts.append(start - box[axis])
        end = start + (box[3 + axis] - box[axis])
    return shifts


def combined_stats(stats_list):
    """{"min", "max"} over several studies' stats of one result (the shared colour scale)."""
    lows = [s.get("min") for s in stats_list if s and s.get("min") is not None]
    highs = [s.get("max") for s in stats_list if s and s.get("max") is not None]
    return {"min": min(lows) if lows else None, "max": max(highs) if highs else None}


# -- deformation and animation ---------------------------------------------------------------------
DEFORMATION_DEFAULT = "adjusted"  # Fusion draws Static Stress results Adjusted (research 5.6)


def default_deformation(kinds):
    """The deformation scale the results of these study types open with: true size where a study
    follows large movements (an exaggerated one would show a shape that cannot be)."""
    return "actual" if any(nl.stepped(k) for k in kinds) else DEFORMATION_DEFAULT


def deformations():
    """[(key, name)] of Fusion's deformation scale choices, in its order."""
    return [(k, n) for k, n, _m in sim.DEFORMATIONS]


def no_deformation(kind, key=None):
    """Why a study type does not draw its results bent (by scale `key`), "" when it does."""
    if kind == "thermal":
        return tr("A Thermal study finds temperatures, not movements: make a Thermal Stress study.")
    if kind == rules.MOLDING:
        return tr("An Injection Molding study finds how the melt fills the part, not how the part moves.")
    if key == "actual" and rules.has_modes(kind):
        return tr("A mode is a shape without a size: it has no true size to draw.")
    return ""


def deformation_name(key):
    for k, n, _m in sim.DEFORMATIONS:
        if k == key:
            return n
    return str(key)


def deformation_factor(key, max_displacement, diagonal):
    """How many times the true displacement is drawn (simulation_core.deformation_factor)."""
    return sim.deformation_factor(key, max_displacement, diagonal)


ANIMATION_MODES = (("once", tr("Play Once")), ("loop", tr("Loop", about="play an animation again and again")), ("mirror", tr("Mirror Loop")))
ANIMATION_SPEEDS = (0.25, 0.5, 1.0, 1.5, 2.0)  # Fusion: 0.25x to 2x (research 5.7)
ANIMATION_FRAMES = (10, 20, 40, 60, 100)  # Fusion: up to 100 steps
SECONDS_PER_PASS = 1.2  # undeformed to deformed at 1x


def animation_fraction(step, frames, mode, swings=False):
    """How much of the deformation is drawn at animation step `step` (0, 1, 2, ...): "once"
    goes 0 -> 1 and stays; "loop" 0 -> 1 then starts again; "mirror" 0 -> 1 -> 0 ... `swings`
    (a vibration): "mirror" swings to both sides, 0 -> 1 -> 0 -> -1 -> 0 ..., slower at the
    ends, as the part does."""
    frames = max(int(frames), 2)
    last = frames - 1
    if swings and mode == "mirror":
        return math.sin(math.pi / 2.0 * (step % (4 * last)) / last)
    if mode == "once":
        return min(step, last) / float(last)
    if mode == "mirror":
        cycle = 2 * last
        k = step % cycle
        return (k if k <= last else cycle - k) / float(last)
    return (step % frames) / float(last)


def animation_cycle(frames, mode, swings=False):
    """The deformation drawn in each frame of the animation as saved: Play Once and Loop go
    0 -> 1, Mirror Loop 0 -> 1 -> back (the turning points once, so it loops smoothly), and
    to the other side too when it `swings`."""
    frames = max(int(frames), 2)
    if swings and mode == "mirror":
        return [animation_fraction(k, frames, mode, True) for k in range(4 * (frames - 1))]
    up = [k / float(frames - 1) for k in range(frames)]
    if mode == "mirror":
        return up + up[-2:0:-1]
    return up


ANIMATION_FILES = (
    ("gif", tr("Animated GIF (*.gif)")),
    ("mp4", tr("Video (*.mp4)")),
    ("webp", tr("Animated WebP (*.webp)")),
)
VIDEO_ROUNDS = 3  # times a loop is played in a video (a player stops at its end)


def video_plan(count, interval_ms, mode):
    """(frames a second, how often the `count` pictures are written) of a video of an animation."""
    fps = min(max(int(round(1000.0 / max(interval_ms, 1.0))), 1), 60)
    return fps, 1 if mode == "once" else VIDEO_ROUNDS


def animation_file(path):
    """`path` with a .gif, .mp4 or .webp ending (.gif added when it has none of them)."""
    path = str(path).strip()
    if path.lower().endswith((".gif", ".mp4", ".webp")):
        return path
    return path + ".gif"


def animation_done(step, frames, mode):
    return mode == "once" and step >= max(int(frames), 2) - 1


def animation_interval_ms(speed, frames):
    """Milliseconds between two animation steps."""
    speed = min(max(float(speed), 0.05), 10.0)
    return max(15, int(round(1000.0 * SECONDS_PER_PASS / speed / max(int(frames) - 1, 1))))


# -- the mesh: outer surface, edges, probes, slices (numpy) ----------------------------------------
# FreeCAD's tetrahedra (SMDS order): corners 0-3, then the mid-edge nodes of 01, 12, 20, 03, 13,
# 23 (checked on CalculiX results read by FreeCAD 1.1.4).
TET_FACES = ((0, 1, 2, 3), (0, 1, 3, 2), (0, 2, 3, 1), (1, 2, 3, 0))  # 3 corners + the other one
MID = {}
for _i, (_a, _b) in enumerate(((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3))):
    MID[(_a, _b)] = MID[(_b, _a)] = 4 + _i
# a 10-node tetrahedron as 8 straight ones (corner pieces, and the inner octahedron cut along
# its 02-13 diagonal): used to cut the mesh with a plane
SPLIT10 = (
    (0, 4, 6, 7),
    (1, 4, 5, 8),
    (2, 6, 5, 9),
    (3, 7, 8, 9),
    (6, 8, 4, 5),
    (6, 8, 5, 9),
    (6, 8, 9, 7),
    (6, 8, 7, 4),
)
FEATURE_ANGLE = 30.0  # degrees between neighbouring faces that make a drawn edge


def _np():
    import numpy

    return numpy


def surface(points, tets):
    """The outer surface of a tetrahedral mesh, ready to draw.

    points: (n, 3) node coordinates; tets: (m, 4) or (m, 10) node indices (SMDS order).
    Returns {"nodes": (k,) indices into points of the surface nodes, "triangles": (t, 3) into
    "nodes" (quadratic faces split in 4, all facing out), "faces": (f, 3) corner triangles into
    "nodes" (facing out), "lines": (e, 2 or 3) polylines into "nodes" along every surface
    element edge (Show Mesh), "features": the same along the sharp edges of the surface (the
    model's outline)}."""
    np = _np()
    points = np.asarray(points, dtype=float)
    tets = np.asarray(tets, dtype=np.int64)
    if tets.ndim != 2 or len(tets) == 0:
        empty = np.zeros((0, 3), dtype=np.int64)
        return {
            "nodes": np.zeros(0, dtype=np.int64),
            "triangles": empty,
            "faces": empty,
            "lines": np.zeros((0, 2), dtype=np.int64),
            "features": np.zeros((0, 2), dtype=np.int64),
        }
    quadratic = tets.shape[1] >= 10
    m = len(tets)
    rows = []
    for a, b, c, d in TET_FACES:
        rows.append(tets[:, [a, b, c, d]])
    faces = np.concatenate(rows)  # (4m, 4): corners a, b, c and the other corner d
    which = np.repeat(np.arange(4), m)  # the TET_FACES entry of each row
    owner = np.tile(np.arange(m), 4)  # the tetrahedron of each row
    key = np.sort(faces[:, :3], axis=1)
    n = np.int64(max(int(points.shape[0]), int(tets.max()) + 1))
    if n < 2000000:  # one number per face (n cubed stays inside 64 bits)
        code = (key[:, 0] * n + key[:, 1]) * n + key[:, 2]
        _uniq, first, counts = np.unique(code, return_index=True, return_counts=True)
    else:
        _uniq, first, counts = np.unique(key, axis=0, return_index=True, return_counts=True)
    keep = first[counts == 1]
    keep.sort()
    abc = faces[keep, :3].copy()
    d = faces[keep, 3]
    pa, pb, pc, pd = points[abc[:, 0]], points[abc[:, 1]], points[abc[:, 2]], points[d]
    normal = np.cross(pb - pa, pc - pa)
    flip = np.einsum("ij,ij->i", normal, pd - pa) > 0  # pointing into the element: turn it
    abc[flip, 1], abc[flip, 2] = abc[flip, 2].copy(), abc[flip, 1].copy()
    if quadratic:
        # the mid nodes of each face's edges ab, bc, ca (corners b and c swapped: ca, bc, ab)
        cols = np.array([[MID[(a, b)], MID[(b, c)], MID[(c, a)]] for a, b, c, _d in TET_FACES])
        rowcols = cols[which[keep]]
        rowcols[flip] = rowcols[flip][:, ::-1]
        mids = tets[owner[keep][:, None], rowcols]
        A, B, C = abc[:, 0], abc[:, 1], abc[:, 2]
        AB, BC, CA = mids[:, 0], mids[:, 1], mids[:, 2]
        tris = np.concatenate(
            [
                np.stack([A, AB, CA], axis=1),
                np.stack([AB, B, BC], axis=1),
                np.stack([CA, BC, C], axis=1),
                np.stack([AB, BC, CA], axis=1),
            ]
        )
    else:
        mids = None
        tris = abc
    used = np.unique(tris)
    remap = np.full(int(n), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    out_tris = remap[tris]
    out_faces = remap[abc]
    out_mids = remap[mids] if mids is not None else None
    lines, features = _edges(points[used], out_faces, out_mids)
    return {
        "nodes": used,
        "triangles": out_tris,
        "faces": out_faces,
        "faces6": np.column_stack([out_faces, out_mids]) if out_mids is not None else None,
        "lines": lines,
        "features": features,
    }


QUAD_STEPS = 4  # a 6-node face is drawn as 4 x 4 = 16 triangles (its quadratic field, smoothly)


def _quadratic_template(n):
    """A 6-node triangle cut n x n (n even): (the grid points' weights (p, 6) for the nodes A,
    B, C, AB, BC, CA - the quadratic shape functions -, which node each grid point is (0..5) or
    -1 for a new point, the triangles (n * n, 3) over the grid points, wound like A, B, C)."""
    np = _np()
    weights, node_at, index = [], [], {}
    nodes = {(0, 0): 0, (n, 0): 1, (0, n): 2, (n // 2, 0): 3, (n // 2, n // 2): 4, (0, n // 2): 5}
    for i in range(n + 1):
        for j in range(n + 1 - i):
            b, c = i / float(n), j / float(n)
            a = 1.0 - b - c
            index[(i, j)] = len(weights)
            weights.append(
                [a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a]
            )
            node_at.append(nodes.get((i, j), -1))
    tris = []
    for i in range(n):
        for j in range(n - i):
            tris.append((index[(i, j)], index[(i + 1, j)], index[(i, j + 1)]))
            if i + j < n - 1:
                tris.append((index[(i + 1, j)], index[(i + 1, j + 1)], index[(i, j + 1)]))
    return np.array(weights), np.array(node_at), np.array(tris, dtype=np.int64)


def refine_quadratic(faces6, count, n=QUAD_STEPS):
    """A smooth drawing of 6-node faces (a coarse quadratic mesh otherwise shows its nodes'
    pattern): each face cut n x n with its quadratic shape functions. faces6: (f, 6) node
    indices (corners A, B, C, then the mid nodes of AB, BC, CA) of a surface of `count` nodes.
    Returns (triangles (f * n * n, 3) into [the count nodes, then the new points], the new
    points' nodes (v, 6) and weights (v, 6))."""
    np = _np()
    faces6 = np.asarray(faces6, dtype=np.int64).reshape((-1, 6))
    weights, node_at, template = _quadratic_template(n)
    extra = np.flatnonzero(node_at < 0)
    real = np.flatnonzero(node_at >= 0)
    per = len(extra)
    f = len(faces6)
    index = np.empty((f, len(node_at)), dtype=np.int64)
    index[:, real] = faces6[:, node_at[real]]
    index[:, extra] = int(count) + np.arange(f * per, dtype=np.int64).reshape((f, per))
    triangles = index[:, template].reshape((-1, 3))
    return triangles, np.repeat(faces6, per, axis=0), np.tile(weights[extra], (f, 1))


def _edges(points, faces, mids):
    """(k, 2 or 3) polylines (node indices, the mid node in the middle when there is one) of
    every edge of the corner triangles, and of the edges whose two faces meet at more than
    FEATURE_ANGLE (or that do not have exactly two faces)."""
    np = _np()
    width = 3 if mids is not None else 2
    if len(faces) == 0:
        empty = np.zeros((0, width), dtype=np.int64)
        return empty, empty
    a, b, c = faces[:, 0], faces[:, 1], faces[:, 2]
    normal = np.cross(points[b] - points[a], points[c] - points[a])
    length = np.linalg.norm(normal, axis=1)
    normal = normal / np.where(length > 0, length, 1.0)[:, None]
    pairs = np.concatenate([np.stack([a, b], 1), np.stack([b, c], 1), np.stack([c, a], 1)])
    face_of = np.tile(np.arange(len(faces)), 3)
    key = np.sort(pairs, axis=1)
    n = np.int64(len(points) + 1)
    code = key[:, 0] * n + key[:, 1]
    order = np.argsort(code, kind="stable")
    code_sorted = code[order]
    starts = np.flatnonzero(np.r_[True, code_sorted[1:] != code_sorted[:-1]])
    counts = np.diff(np.r_[starts, len(code_sorted)])
    rows = order[starts]
    if mids is not None:
        middle = np.concatenate([mids[:, 0], mids[:, 1], mids[:, 2]])
        lines = np.stack([key[rows, 0], middle[rows], key[rows, 1]], axis=1)
    else:
        lines = key[rows]
    sharp = counts != 2
    two = np.flatnonzero(counts == 2)
    if len(two):
        f1 = face_of[order[starts[two]]]
        f2 = face_of[order[starts[two] + 1]]
        dots = np.einsum("ij,ij->i", normal[f1], normal[f2])
        sharp[two] = dots < math.cos(math.radians(FEATURE_ANGLE))
    return lines, lines[sharp]


def ray_parts(vertices, triangles):
    """(v0, e1, e2): each triangle's first corner and its two edges from it, what ray_hit works
    out from the mesh on every call. A caller that casts many rays at the same triangles keeps
    them (the probes' hover: about 7-11 ms of each update on 80,000 triangles, efficiency sweep
    S12-09). None when there are no triangles."""
    np = _np()
    vertices = np.asarray(vertices, dtype=float)
    triangles = np.asarray(triangles, dtype=np.int64)
    if len(triangles) == 0:
        return None
    v0 = vertices[triangles[:, 0]]
    e1 = vertices[triangles[:, 1]] - v0
    e2 = vertices[triangles[:, 2]] - v0
    return v0, e1, e2


def ray_hit(origin, direction, vertices, triangles, parts=None):
    """The nearest triangle a ray meets: (distance along the ray, triangle index, (w0, w1, w2)
    barycentric weights) or None. Both sides of a triangle count. `parts`: ray_parts(vertices,
    triangles) made before (then vertices and triangles are not read)."""
    np = _np()
    if parts is None:
        parts = ray_parts(vertices, triangles)
        if parts is None:
            return None
    v0, e1, e2 = parts
    o = np.asarray(origin, dtype=float)
    dvec = np.asarray(direction, dtype=float)
    p = np.cross(dvec, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-14
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    s = o - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ dvec) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    eps = 1e-9
    hit = ok & (u >= -eps) & (v >= -eps) & (u + v <= 1.0 + eps) & (t > 0)
    if not hit.any():
        return None
    distance = np.where(hit, t, np.inf)
    i = int(np.argmin(distance))
    return float(t[i]), i, (float(1.0 - u[i] - v[i]), float(u[i]), float(v[i]))


def nearest(points, point, candidates=None):
    """Index (into points) of the point nearest to `point`, among `candidates` if given."""
    np = _np()
    points = np.asarray(points, dtype=float)
    idx = np.arange(len(points)) if candidates is None else np.asarray(candidates, dtype=np.int64)
    if len(idx) == 0:
        return None
    dist = np.linalg.norm(points[idx] - np.asarray(point, dtype=float), axis=1)
    return int(idx[int(np.argmin(dist))])


def straight_tets(tets):
    """(m', 4) straight tetrahedra of a mesh: 10-node ones split in 8."""
    np = _np()
    tets = np.asarray(tets, dtype=np.int64)
    if tets.ndim != 2 or len(tets) == 0:
        return np.zeros((0, 4), dtype=np.int64)
    if tets.shape[1] < 10:
        return tets[:, :4]
    return np.concatenate([tets[:, list(piece)] for piece in SPLIT10])


# -- arrows on a cut (the slice style Vectors) -----------------------------------------------------
def vector_arrows(points, vectors, normal, length, spacing):
    """Arrows for vectors at points of a cut (Fusion's slice style Vectors): one point kept per
    `spacing` square of the plane (evenly spread), each arrow as long as `length` for the
    largest vector there and shorter for smaller ones, with a two-stroke head in the plane.
    Returns (the points kept: indices (a,) into `points`, segments (s, 2, 3), the arrow of each
    segment (s,) as an index into the points kept)."""
    np = _np()
    pts = np.asarray(points, dtype=float).reshape((-1, 3))
    vec = np.asarray(vectors, dtype=float).reshape((-1, 3))
    empty = (np.zeros(0, dtype=np.int64), np.zeros((0, 2, 3)), np.zeros(0, dtype=np.int64))
    if not len(pts) or spacing <= 0 or length <= 0:
        return empty
    n = np.asarray(normal, dtype=float)
    n = n / (np.linalg.norm(n) or 1.0)
    helper = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(n, helper)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    cells = np.floor(np.column_stack([pts @ u, pts @ v]) / float(spacing)).astype(np.int64)
    _cells, first = np.unique(cells, axis=0, return_index=True)
    first.sort()
    pts, vec = pts[first], vec[first]
    size = np.linalg.norm(vec, axis=1)
    biggest = float(size.max()) if len(size) else 0.0
    keep = size > 1e-12 * max(biggest, 1e-300)
    chosen = first[keep]
    pts, vec, size = pts[keep], vec[keep], size[keep]
    if not len(pts) or biggest <= 0:
        return empty
    direction = vec / size[:, None]
    shaft = direction * (length * size / biggest)[:, None]
    tips = pts + shaft
    # the head: two strokes back from the tip, in the plane of the arrow and the cut's normal
    side = np.cross(direction, n)
    flat = np.linalg.norm(side, axis=1) < 1e-9  # (an arrow along the normal: any side)
    side[flat] = u
    side /= np.linalg.norm(side, axis=1)[:, None]
    head = 0.3 * np.linalg.norm(shaft, axis=1)[:, None]
    back = tips - direction * head
    segments = np.concatenate(
        [
            np.stack([pts, tips], axis=1),
            np.stack([tips, back + side * head * 0.5], axis=1),
            np.stack([tips, back - side * head * 0.5], axis=1),
        ]
    )
    arrow = np.tile(np.arange(len(pts)), 3)
    return chosen, segments, arrow


# -- the slice plane's place ----------------------------------------------------------------------
SLICE_AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


def slice_normal(spec):
    """The unit normal of a slice before Flip: its axis's, or the face's it was made from
    ({"axis": "face", "normal": (x, y, z)})."""
    spec = spec or {}
    axis = spec.get("axis", "x")
    if axis == "face":
        n = [float(c) for c in (spec.get("normal") or SLICE_AXES["x"])]
        length = math.sqrt(sum(c * c for c in n))
        if length > 1e-12:
            return tuple(c / length for c in n)
        return SLICE_AXES["x"]
    return SLICE_AXES.get(axis, SLICE_AXES["x"])


def slice_plane(spec):
    """(origin, normal) of a slice spec: the plane is where a point's distance along the
    normal (before Flip) is the spec's offset; the normal points to the half kept."""
    spec = spec or {}
    normal = slice_normal(spec)
    offset = float(spec.get("offset", 0.0))
    origin = tuple(c * offset for c in normal)
    if spec.get("flip"):
        normal = tuple(-c for c in normal)
    return origin, normal


def slice_range(spec, points):
    """(lowest, highest) distance of the points along the slice's normal (before Flip): where
    its offset can go."""
    np = _np()
    points = np.asarray(points, dtype=float).reshape((-1, 3))
    if not len(points):
        return 0.0, 1.0
    along = points @ np.asarray(slice_normal(spec), dtype=float)
    return float(along.min()), float(along.max())


def plane_slice(normal, point, style="clip"):
    """The slice on a construction plane (its normal and a point of it): an axis-aligned one
    gives the X / Y / Z entry at its place."""
    n = [float(c) for c in normal]
    length = math.sqrt(sum(c * c for c in n))
    if length < 1e-12:
        return None
    n = [c / length for c in n]
    for axis, e in SLICE_AXES.items():
        dot = sum(a * b for a, b in zip(n, e))
        if abs(abs(dot) - 1.0) < 1e-6:
            i = "xyz".index(axis)
            return {"axis": axis, "offset": float(point[i]), "flip": False, "style": style}
    offset = sum(a * float(b) for a, b in zip(n, point))
    return {"axis": "face", "normal": tuple(n), "offset": offset, "flip": False, "style": style}


def face_slice(outward, points, style="clip"):
    """The slice made by a click on a flat face whose outward normal is `outward`: parallel to
    the face, half way across the part, keeping the half away from the face (its cut face looks
    at whoever clicked). An axis-aligned face gives an X / Y / Z slice."""
    np = _np()
    n = np.asarray(outward, dtype=float)
    length = float(np.linalg.norm(n))
    if length < 1e-12:
        return None
    keep = -n / length
    for axis, e in SLICE_AXES.items():
        dot = float(keep @ np.asarray(e))
        if abs(abs(dot) - 1.0) < 1e-6:
            spec = {"axis": axis, "flip": dot < 0, "style": style}
            break
    else:
        spec = {"axis": "face", "normal": tuple(float(c) for c in keep), "flip": False}
        spec["style"] = style
    lo, hi = slice_range(spec, points)
    spec["offset"] = (lo + hi) / 2.0
    return spec


def level_set(points, field, values, tets, carry=None, owners=False):
    """Where `field` (one number per point) crosses zero inside a mesh of straight tetrahedra
    (straight_tets): (triangles (k, 3, 3), their values (k, 3), carried (k, 3, c) or None).
    The values, and the columns of `carry` ((n, c), one row per point), are interpolated along
    the cut edges; each triangle is wound to face the field's negative side. A tetrahedron
    with a NaN field is left out. The slice plane (field = distance to the plane) and the
    iso-surface (field = value - level) are both this. With `owners` a fourth item: the row of
    `tets` each triangle comes from."""
    np = _np()
    points = np.asarray(points, dtype=float)
    field = np.asarray(field, dtype=float)
    values = np.asarray(values, dtype=float)
    tets = np.asarray(tets, dtype=np.int64)
    extra = None if carry is None else np.asarray(carry, dtype=float)
    if extra is not None and extra.ndim == 1:
        extra = extra[:, None]

    def empty():
        out = (
            np.zeros((0, 3, 3)),
            np.zeros((0, 3)),
            None if extra is None else np.zeros((0, 3, extra.shape[1])),
        )
        return out + (np.zeros(0, dtype=np.int64),) if owners else out

    if tets.ndim != 2 or len(tets) == 0:
        return empty()
    d = field[tets]
    # a corner exactly at zero counts as above it: a face lying on the level (a slice through a
    # layer of nodes) comes once, from the tetrahedron below it
    with np.errstate(invalid="ignore"):
        crossing = (d.min(axis=1) < 0) & (d.max(axis=1) >= 0)
    if not crossing.any():
        return empty()
    crossing_rows = np.flatnonzero(crossing)
    tets, d = tets[crossing], d[crossing]
    pos = d >= 0
    npos = pos.sum(axis=1)
    order = np.argsort(~pos, axis=1, kind="stable")  # the corners above zero first
    idx = np.take_along_axis(tets, order, axis=1)
    dd = np.take_along_axis(d, order, axis=1)

    def at(rows, i, j):
        """Where edge (i, j) (sorted corner numbers) of the rows crosses zero."""
        a, b = idx[rows, i], idx[rows, j]
        t = (dd[rows, i] / (dd[rows, i] - dd[rows, j]))[:, None]
        out = [points[a] + t * (points[b] - points[a])]
        out.append(values[a] + t[:, 0] * (values[b] - values[a]))
        if extra is not None:
            out.append(extra[a] + t * (extra[b] - extra[a]))
        return out

    pieces = []  # (rows, (edge, edge, edge)) per triangle kind
    one = np.flatnonzero(npos == 1)  # one corner above: the triangle around it
    pieces.append((one, ((0, 1), (0, 2), (0, 3))))
    three = np.flatnonzero(npos == 3)  # one corner below
    pieces.append((three, ((3, 0), (3, 1), (3, 2))))
    two = np.flatnonzero(npos == 2)  # a quadrilateral, two triangles
    pieces.append((two, ((0, 2), (0, 3), (1, 3))))
    pieces.append((two, ((0, 2), (1, 3), (1, 2))))
    tris, vals, carried, owner = [], [], [], []
    for rows, edges in pieces:
        if not len(rows):
            continue
        corners = [at(rows, i, j) for i, j in edges]
        tris.append(np.stack([c[0] for c in corners], axis=1))
        vals.append(np.stack([c[1] for c in corners], axis=1))
        if extra is not None:
            carried.append(np.stack([c[2] for c in corners], axis=1))
        owner.append(rows)
    tris = np.concatenate(tris)
    vals = np.concatenate(vals)
    carried = np.concatenate(carried) if extra is not None else None
    owner = np.concatenate(owner)
    # each triangle faces the negative side: against the way from the corners below zero to
    # the ones above (all the triangles then take the light the same way)
    corner_points = points[idx[owner]]  # (k, 4, 3)
    above = np.take_along_axis(pos[owner], order[owner], axis=1)[:, :, None]
    n_above = above.sum(axis=1)
    up = (corner_points * above).sum(axis=1) / np.maximum(n_above, 1) - (
        corner_points * ~above
    ).sum(axis=1) / np.maximum(4 - n_above, 1)
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(cross, axis=1)
    keep = size > 1e-12 * max(float(size.max()), 1e-300)  # (no slivers of nothing)
    facing = np.einsum("ij,ij->i", cross, up)
    turn = facing > 0
    tris[turn] = tris[turn][:, [0, 2, 1]]
    vals[turn] = vals[turn][:, [0, 2, 1]]
    if carried is not None:
        carried[turn] = carried[turn][:, [0, 2, 1]]
        carried = carried[keep]
    if owners:
        return tris[keep], vals[keep], carried, crossing_rows[owner[keep]]
    return tris[keep], vals[keep], carried


def cut(points, values, tets, origin, normal, carry=None, owners=False):
    """Where the plane (origin, normal) cuts a mesh of straight tetrahedra (straight_tets):
    level_set's (triangles (k, 3, 3), values (k, 3), carried) with each triangle facing against
    the normal. values: one per point (NaN allowed)."""
    np = _np()
    points = np.asarray(points, dtype=float)
    n = np.asarray(normal, dtype=float)
    length = float(np.linalg.norm(n))
    if length < 1e-12:
        return level_set(points, np.zeros(len(points)), values, [], carry, owners)
    distance = (points - np.asarray(origin, dtype=float)) @ (n / length)
    return level_set(points, distance, values, tets, carry, owners)


def cut_lines(triangles, owners, elements):
    """The mesh lines of a cut (Fusion's slice style Mesh Lines): where the plane crosses the
    faces of the elements. triangles (k, 3, 3) and their owners from cut(owners=True) through
    straight_tets(), whose row r is a piece of element r % elements; the edges that two
    triangles of one element share (inside it: a quadrilateral's diagonal, the pieces of a
    10-node element) are left out. Returns (s, 2, 3) segments."""
    np = _np()
    tris = np.asarray(triangles, dtype=float).reshape((-1, 3, 3))
    if not len(tris) or elements <= 0:
        return np.zeros((0, 2, 3))
    group = np.asarray(owners, dtype=np.int64) % int(elements)
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    groups = np.tile(group, 3)
    size = float(np.ptp(tris.reshape((-1, 3)), axis=0).max()) or 1.0
    grid = np.round(edges / (size * 1e-7)).astype(np.int64)  # the same point from both sides
    a, b = grid[:, 0], grid[:, 1]
    swap = (a[:, 0] > b[:, 0]) | (
        (a[:, 0] == b[:, 0]) & ((a[:, 1] > b[:, 1]) | ((a[:, 1] == b[:, 1]) & (a[:, 2] > b[:, 2])))
    )
    first = np.where(swap[:, None], b, a)
    second = np.where(swap[:, None], a, b)
    real = np.any(first != second, axis=1)
    key = np.column_stack([groups, first, second])[real]
    edges = edges[real]
    _uniq, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    return edges[counts[inverse.ravel()] == 1]


def iso_surface(points, values, tets, level, carry=None):
    """The surface inside a mesh of straight tetrahedra where `values` equal `level`
    (level_set of values - level, facing the lower values)."""
    np = _np()
    values = np.asarray(values, dtype=float)
    return level_set(points, values - float(level), values, tets, carry)


def iso_default(lo, hi):
    """The value an iso-surface starts at: half way between the lowest and the highest."""
    if lo is None or hi is None:
        return 0.0
    return (float(lo) + float(hi)) / 2.0


def tet_boxes(points, tets, chunk=200000):
    """(lows (m, 3), highs (m, 3)): each straight tetrahedron's bounding box (worked out a
    chunk of tetrahedra at a time: a big mesh's corners at once would take a lot of memory)."""
    np = _np()
    points = np.asarray(points, dtype=float)
    tets = np.asarray(tets, dtype=np.int64)
    lows = np.empty((len(tets), 3))
    highs = np.empty((len(tets), 3))
    for start in range(0, len(tets), chunk):
        corners = points[tets[start : start + chunk]]
        lows[start : start + chunk] = corners.min(axis=1)
        highs[start : start + chunk] = corners.max(axis=1)
    return lows, highs


def locate(points, tets, point, boxes=None):
    """The straight tetrahedron (straight_tets) a point lies in, with its 4 barycentric weights:
    (row, weights) or None when the point is outside the mesh. A point on a shared face goes
    to the tetrahedron it is the most inside of."""
    np = _np()
    points = np.asarray(points, dtype=float)
    tets = np.asarray(tets, dtype=np.int64)
    if len(tets) == 0:
        return None
    lows, highs = boxes if boxes is not None else tet_boxes(points, tets)
    p = np.asarray(point, dtype=float)
    size = float(np.max(highs.max(axis=0) - lows.min(axis=0))) or 1.0
    tol = 1e-7 * size
    near = np.flatnonzero(np.all(lows <= p + tol, axis=1) & np.all(highs >= p - tol, axis=1))
    if not len(near):
        return None
    corners = points[tets[near]]  # (c, 4, 3)
    frame = np.stack(
        [
            corners[:, 1] - corners[:, 0],
            corners[:, 2] - corners[:, 0],
            corners[:, 3] - corners[:, 0],
        ],
        axis=2,
    )
    det = np.linalg.det(frame)
    good = np.abs(det) > 1e-12 * size**3
    if not good.any():
        return None
    near, frame, corners = near[good], frame[good], corners[good]
    local = np.linalg.solve(frame, (p - corners[:, 0])[:, :, None])[:, :, 0]
    weights = np.column_stack([1.0 - local.sum(axis=1), local])
    worst = weights.min(axis=1)
    best = int(np.argmax(worst))
    if worst[best] < -1e-6:
        return None
    return int(near[best]), weights[best]


def at_point(values, tets, where):
    """A value per point (values (n,) or (n, c)) interpolated at locate()'s (row, weights)."""
    np = _np()
    row, weights = where
    corner_values = np.asarray(values, dtype=float)[np.asarray(tets[row], dtype=np.int64)]
    return np.tensordot(weights, corner_values, axes=(0, 0))


# -- Solver Data -----------------------------------------------------------------------------------
STAGE_NAMES = (
    ("model", tr("Preparing the model")),
    ("mesh", tr("Meshing")),
    ("mesh_read", tr("Reading the mesh")),
    ("mesh_stats", tr("Measuring the mesh")),
    ("refine", tr("Refining the mesh (adaptive)")),
    ("input", tr("Writing the solver input")),
    ("solve", tr("Solving (CalculiX)")),
    ("solve_read", tr("Reading the solver's output")),
    ("results_read", tr("Reading the results")),
    ("results", tr("Results into the design")),
)


def _seconds(value):
    return "%s s" % fmt(value, 3) if value is not None else "-"


def solver_rows(summary, mesh=None):
    """Solver Data: [(section, [(name, value text), ...]), ...] from a study's result summary
    (simulation.summary) and, when there is one, its mesh statistics (mesh_summary)."""
    summary = summary or {}
    rows = []
    solve = []
    if summary.get("solved"):
        solve.append((tr("Solved"), str(summary["solved"])))
    if summary.get("seconds") is not None:
        solve.append((tr("Time taken"), _seconds(summary["seconds"])))
    known = dict(STAGE_NAMES)
    timings = summary.get("timings") or {}
    for key, _name in STAGE_NAMES:
        if key in timings:
            solve.append((" " * 4 + known[key], _seconds(timings[key])))
    for key in sorted(k for k in timings if k not in known):
        solve.append((" " * 4 + key.replace("_", " ").capitalize(), _seconds(timings[key])))
    basis = summary.get("safety_basis")
    if basis:
        solve.append(
            (
                tr("Safety factor from"),
                sim.basis_title(
                    basis, any(b.get("breaks_first") for b in (summary.get("bodies") or {}).values())
                ),
            )
        )
    if solve:
        rows.append((tr("Solve", about="noun: one run of the solver"), solve))
    info = dict(mesh or {})
    info.update({k: v for k, v in (summary.get("mesh") or {}).items() if v is not None})
    meshed = []
    if info.get("nodes") is not None:
        meshed.append((tr("Nodes"), typed_number.counted(int(info["nodes"]))))
        per_node = 1 if summary.get("type") in ("thermal", rules.MOLDING) else 3
        meshed.append((tr("Degrees of freedom"), typed_number.counted(per_node * int(info["nodes"]))))
    if info.get("elements") is not None:
        meshed.append((tr("Elements"), typed_number.counted(int(info["elements"]))))
    order = info.get("order")
    if order:
        meshed.append(
            (
                tr("Element order"),
                (
                    tr("Parabolic (10-node tetrahedra)")
                    if order == "parabolic"
                    else tr("Linear (4-node tetrahedra)")
                ),
            )
        )
    for key, name in (
        ("size", tr("Element size")),
        ("smallest", tr("Smallest element edge")),
        ("largest", tr("Largest element edge")),
    ):
        if info.get(key) is not None:
            meshed.append((name, "%s mm" % fmt(info[key])))
    if info.get("worst_aspect") is not None:
        meshed.append((tr("Worst aspect ratio"), fmt(info["worst_aspect"], 3)))
    if info.get("over_limit") is not None:
        meshed.append((tr("Elements over the aspect ratio limit"), str(int(info["over_limit"]))))
    if info.get("mesher"):
        meshed.append((tr("Mesher"), str(info["mesher"]).capitalize()))
    if meshed:
        rows.append((tr("Mesh"), meshed))
    adaptive = summary.get("adaptive") or {}
    passes = adaptive.get("passes") or []
    if passes:
        key = adaptive.get("result")
        title = result_name(key) if key else tr("Result")
        unit = base_unit(key) if is_result(key) else ""
        steps = []
        for number, step in enumerate(passes, 1):
            steps.append(
                (
                    tr("Solve {number}", number=number),
                    tr("{nodes} nodes, {elements} elements; {result} {value}",
                        nodes=typed_number.counted(int(step.get("nodes", 0))),
                        elements=typed_number.counted(int(step.get("elements", 0))),
                        result=title,
                        value=with_unit(step.get("value"), unit) if unit else fmt(step.get("value")),
                    ),
                )
            )
        rows.append((tr("Adaptive mesh refinement"), steps))
    notes = [known_words(str(n)) for n in summary.get("notes") or []]
    if notes:
        rows.append((tr("Messages"), [("", n) for n in notes]))
    return rows


def solver_text(rows):
    """Solver Data as plain text (its Copy button)."""
    out = []
    for section, items in rows:
        out.append(section)
        for name, value in items:
            out.append(tfmt("  {name}: {value}", name=name, value=value) if name else "  %s" % value)
    return tjoin("\n", out)


# -- the convergence plot (adaptive mesh refinement) -----------------------------------------------
def nice_ticks(lo, hi, count=5):
    """Round values about `count` steps apart (1, 2, 2.5 or 5 x 10^k) covering lo .. hi: the
    convergence plot's value axis. [first, ..., last] with first <= lo and last >= hi."""
    lo, hi = float(lo), float(hi)
    if hi < lo:
        lo, hi = hi, lo
    if hi - lo <= max(abs(lo), abs(hi)) * 1e-9 or hi - lo < 1e-300:
        pad = abs(hi) * 0.1 or 1.0
        lo, hi = lo - pad, hi + pad
    raw = (hi - lo) / max(int(count), 1)
    power = 10.0 ** math.floor(math.log10(raw))
    step = 10.0 * power
    for factor in (1.0, 2.0, 2.5, 5.0, 10.0):
        if factor * power >= raw * (1.0 - 1e-9):
            step = factor * power
            break
    first = math.floor(lo / step + 1e-9) * step
    last = math.ceil(hi / step - 1e-9) * step
    count = int(round((last - first) / step))
    return [float("%.12g" % (first + k * step)) for k in range(count + 1)]


def change_pct(previous, current):
    """How much `current` differs from `previous`, in % of the larger of the two (the rule the
    engine's adaptive refinement stops by: simulation_core.converged)."""
    if previous is None or current is None:
        return None
    scale = max(abs(previous), abs(current))
    if scale <= 1e-300:
        return 0.0
    return abs(current - previous) / scale * 100.0


def convergence(adaptive, tolerance=None, unit=None):
    """Adaptive mesh refinement's convergence plot (Fusion: the 2D convergence plots of a study
    solved with adaptive refinement, research 5.3) from a summary's "adaptive"
    ({"result": key, "passes": [{"nodes", "elements", "value"}, ...]}) and the tolerance (%) of
    the study's settings; values in `unit` (the result's base unit when None).

    {"result", "title" ("Stress: Von Mises"), "extreme" ("highest" / "lowest"), "unit",
    "solves": [{"solve", "nodes", "elements", "value", "change" (% to the solve before)}],
    "tolerance", "converged" (None for one solve or no tolerance), "sentence"}; None when the
    study was not solved with adaptive refinement."""
    adaptive = adaptive or {}
    passes = [p for p in adaptive.get("passes") or [] if isinstance(p, dict)]
    if not passes:
        return None
    key = adaptive.get("result") or "von_mises"
    is_known = is_result(key)
    if unit is None or not is_known or not unit_ok(key, unit):
        unit = base_unit(key) if is_known else ""
    shown = (lambda v: convert(v, unit)) if unit else (lambda v: v)  # noqa: E731
    title = result_name(key) if is_known else str(key)
    low = key == "principal_3"
    extreme = tr("lowest") if low else tr("highest")
    said = tr("the lowest value in the part") if low else tr("the highest value in the part")
    if key == "temperature":  # (a difference: hottest less coldest)
        extreme, said = tr("range", about="highest less lowest"), tr("the hottest less the coldest place of the part")
        shown = lambda v: None if v is None else v * _PER_BASE.get(unit, 1.0)  # noqa: E731
    elif key == "frequency":
        title, extreme, unit = tr("Frequency", about="how fast the part shakes by itself"), tr("lowest"), "Hz"
        said = tr("the lowest vibration of the part")
        shown = lambda v: v  # noqa: E731
    solves = []
    previous = None
    for number, step in enumerate(passes, 1):
        value = step.get("value")
        value = None if value is None else float(value)
        solves.append(
            {
                "solve": number,
                "nodes": int(step.get("nodes") or 0),
                "elements": int(step.get("elements") or 0),
                "value": shown(value),
                "change": change_pct(previous, value),
            }
        )
        previous = value
    last = solves[-1]["change"]
    converged = None
    if last is not None and tolerance is not None:
        converged = last <= float(tolerance) + 1e-9
    if len(solves) == 1:
        sentence = tr("One solve only: there is no second solve to compare it with.")
    elif converged is None:
        sentence = tr("The result changed by {percent} % between the last two solves.", percent=fmt(last, 3))
    elif converged:
        sentence = (
            tr("Converged: the result changed by {percent} % between the last two solves, within the "
            "{tolerance} % tolerance. A finer mesh would change it little.", percent=fmt(last, 3), tolerance=fmt(tolerance))
        )
    else:
        sentence = (
            tr("Not converged: the result still changed by {percent} % between the last two solves, more "
            "than the {tolerance} % tolerance. Allow more refinements (Settings > Adaptive Mesh "
            "Refinement) for a more accurate result.", percent=fmt(last, 3), tolerance=fmt(tolerance))
        )
    return {
        "result": key,
        "title": title,
        "extreme": extreme,
        "said": said,
        "unit": unit,
        "solves": solves,
        "tolerance": None if tolerance is None else float(tolerance),
        "converged": converged,
        "sentence": sentence,
    }


# -- the report ------------------------------------------------------------------------------------
def _cell(value):
    return "<td>%s</td>" % html.escape(str(value))


def _table(headers, rows, cls=""):
    out = ['<table class="%s">' % cls if cls else "<table>"]
    out.append("<tr>%s</tr>" % tjoin("", ["<th>%s</th>" % html.escape(h) for h in headers]))
    for row in rows:
        out.append("<tr>%s</tr>" % tjoin("", [_cell(c) for c in row]))
    out.append("</table>")
    return tjoin("\n", out)


REPORT_STYLE = """
body { font-family: Segoe UI, Helvetica, Arial, sans-serif; margin: 32px auto; max-width: 980px;
       color: #1f2329; }
h1 { font-size: 26px; margin-bottom: 4px; }
h2 { font-size: 19px; border-bottom: 2px solid #3fa9f5; padding-bottom: 4px; margin-top: 32px; }
h3 { font-size: 15px; margin-bottom: 6px; }
.meta { color: #5b6573; }
table { border-collapse: collapse; margin: 8px 0 16px 0; }
th, td { border: 1px solid #c9ced6; padding: 4px 10px; text-align: left; font-size: 13px; }
th { background: #eef1f5; }
.verdict { padding: 10px 14px; border-radius: 6px; margin: 12px 0; }
.below, .doubt { background: #fde2e1; } .meets { background: #fff3cd; } .above { background: #dbeafe; }
.none { background: #eef1f5; }
.warning { background: #fff3cd; padding: 8px 12px; border-left: 4px solid #e8a400; }
.limits { color: #5b6573; font-size: 12px; }
figure { display: inline-block; margin: 8px 12px 16px 0; vertical-align: top; }
figure img { border: 1px solid #c9ced6; max-width: 460px; }
figcaption { font-size: 13px; color: #3b4453; }
.logo { float: right; max-height: 64px; max-width: 220px; }
.cover { display: block; max-width: 100%; max-height: 420px; margin: 12px 0; }
.summary { font-size: 14px; line-height: 1.45; }
h1.study { font-size: 22px; margin-top: 48px; border-top: 3px solid #3fa9f5; padding-top: 12px; }
"""


def _page_language():
    """The <html> tag's attributes."""
    if language() == "en" or language() not in LANGUAGES:
        return 'lang="en"'
    return pair('lang="en"', 'lang="%s"%s' % (language(), ' dir="rtl"' if right_to_left() else ""))


def report_html(data):
    """The report (Fusion's RESULTS > Report, research 5.12) as one HTML page.

    data: the cover {"title", "author", "date", "version", "design", "logo" and "picture" (an
    image's src), "summary", "project", "approver", "revision"} and "studies": [one dict per
    study: {"study",
    "study_type", "settings": [(name, value)], "materials": [row], "constraints": [row],
    "loads": [row], "contacts": text, "mesh": [(name, value)], "results": [(result, min, max,
    unit)], "bodies": [row], "verdict": (state, headline, advice), "out_of_date": bool,
    "images": [(caption, src)], "notes": [text]}]. Without "studies" the data is one study's
    (its keys beside the cover's). Any key may be missing."""
    esc = html.escape
    title = data.get("title") or tr("Static Stress report")
    studies = data.get("studies") or [data]
    parts = [
        "<!DOCTYPE html>",
        '<html %s><head><meta charset="utf-8">' % _page_language(),
        "<title>%s</title>" % esc(title),
        "<style>%s</style></head><body>" % REPORT_STYLE,
    ]
    if data.get("logo"):
        parts.append('<img class="logo" src="%s" alt="Logo">' % esc(data["logo"], quote=True))
    parts.append("<h1>%s</h1>" % esc(title))
    names = [s.get("study") for s in studies if s.get("study")]
    meta = [
        data.get("design") and tr("Design: {design}", design=data["design"]),
        names
        and (
            tr("Study: {study}", study=names[0])
            if len(names) == 1
            else tr("Studies: {studies}", studies=tjoin(", ", names))
        ),
        data.get("author") and tr("Author: {author}", author=data["author"]),
        data.get("date") and tr("Date: {date}", date=data["date"]),
        data.get("version") and tr("Made with Fission 180 {version}", version=data["version"]),
    ]
    parts.append('<p class="meta">%s</p>' % esc(tjoin(" | ", [m for m in meta if m])))
    if data.get("picture"):
        parts.append(
            tfmt(
                '<img class="cover" src="{source}" alt="{words}">',
                source=esc(data["picture"], quote=True),
                words=esc(tr("Cover picture"), quote=True),
            )
        )
    properties = [
        (name, data[key])
        for name, key in (
            (tr("Project", about="in a report: the project a study belongs to"), "project"),
            (tr("Approved by"), "approver"),
            (tr("Revision"), "revision"),
        )
        if data.get(key)
    ]
    if properties:
        parts.append(_table([tr("Property"), tr("Value")], properties, "properties"))
    summary = (data.get("summary") or "").strip()
    if summary:
        for paragraph in [p.strip() for p in summary.split("\n\n") if p.strip()]:
            parts.append('<p class="summary">%s</p>' % esc(paragraph).replace("\n", "<br>"))
    for study in studies:
        if len(studies) > 1:
            parts.append('<h1 class="study">%s</h1>' % esc(study.get("study") or tr("Study")))
        parts.extend(_study_html(study))
    parts.append("</body></html>")
    return tjoin("\n", parts) + "\n"


MATERIAL_COLUMNS = [
    tr("Body"),
    tr("Study material"),
    tr("Young's modulus (MPa)"),
    tr("Poisson's ratio"),
    tr("Density (kg/m3)"),
    tr("Yield strength (MPa)"),
    tr("Ultimate strength (MPa)"),
    tr("Safety factor based on"),
]


def _study_html(data):
    """One study's part of the report."""
    esc = html.escape
    parts = []
    if data.get("out_of_date"):
        parts.append('<p class="warning">%s</p>' % esc(OUT_OF_DATE))
    verdict_data = data.get("verdict")
    if verdict_data:
        state, head, advice = verdict_data
        state, head = dated(state, head, data.get("out_of_date"))
        state = "meets" if state == "old" else state  # (its amber)
        parts.append(tfmt('<div class="verdict {state}"><b>{verdict}</b>', state=esc(state), verdict=esc(head)))
        if advice:
            parts.append("<ul>%s</ul>" % tjoin("", ["<li>%s</li>" % esc(a) for a in advice]))
        parts.append("</div>")
    parts.append('<p class="limits">%s</p>' % esc(data.get("limits") or LIMITS))

    parts.append("<h2>%s</h2>" % tr("Study"))
    rows = [(tr("Study type"), data.get("study_type") or tr("Static Stress"))]
    rows += list(data.get("settings") or [])
    parts.append(_table([tr("Setting"), tr("Value")], rows))

    parts.append("<h2>%s</h2>" % tr("Materials"))
    parts.append(
        _table(data.get("material_columns") or MATERIAL_COLUMNS, data.get("materials") or [])
    )
    parts.append("<h2>%s</h2>" % tr("Constraints and loads"))
    parts.append("<h3>%s</h3>" % tr("Constraints"))
    if data.get("constraints"):
        parts.append(_table([tr("Name"), tr("Type"), tr("On", about="what it is on: faces, bodies"), tr("Details")], data["constraints"]))
    else:
        parts.append("<p>%s</p>" % tr("None."))
    parts.append("<h3>%s</h3>" % tr("Loads"))
    if data.get("loads"):
        parts.append(_table([tr("Name"), tr("Type"), tr("On", about="what it is on: faces, bodies"), tr("Details")], data["loads"]))
    else:
        parts.append("<p>%s</p>" % tr("None."))
    if data.get("contacts"):
        parts.append(tfmt("<h3>{title}</h3><p>{contacts}</p>", title=tr("Contacts"), contacts=esc(data["contacts"])))

    parts.append("<h2>%s</h2>" % tr("Mesh"))
    parts.append(_table(["", tr("Value")], data.get("mesh") or []))
    convergence = data.get("convergence")
    if convergence:
        unit = convergence.get("unit") or ""
        parts.append("<h3>%s</h3>" % tr("Adaptive mesh refinement"))
        parts.append(
            _table(
                [
                    tr("Solve", about="noun: one run of the solver"),
                    tr("Nodes"),
                    tr("Elements"),
                    tfmt(
                        "{result}, {extreme}{unit}",
                        result=convergence["title"],
                        extreme=convergence["extreme"],
                        unit=" (%s)" % unit if unit else "",
                    ),
                    tr("Change", about="noun: how much a result changed"),
                ],
                [
                    (
                        step["solve"],
                        typed_number.counted(step["nodes"]),
                        typed_number.counted(step["elements"]),
                        fmt(step["value"]),
                        "-" if step["change"] is None else "%s %%" % fmt(step["change"], 3),
                    )
                    for step in convergence["solves"]
                ],
            )
        )
        parts.append("<p>%s</p>" % esc(convergence["sentence"]))

    parts.append("<h2>%s</h2>" % tr("Results"))
    if data.get("modes"):
        parts.append(_table(data["modes"][0], data["modes"][1:]))
    result_rows = [
        (result_name(key), fmt(lo), fmt(hi), unit or "-")
        for key, lo, hi, unit in data.get("results") or []
    ]
    if result_rows or not data.get("modes"):
        parts.append(_table([tr("Result"), tr("Min"), tr("Max"), tr("Unit")], result_rows))
    if data.get("bodies"):
        parts.append("<h3>%s</h3>" % tr("Per body"))
        columns = (
            data.get("body_columns")
            or body_table(rules.STATIC, [], *(data.get("body_units") or ()))[0]
        )
        parts.append(_table(columns, data["bodies"]))
    if data.get("molding"):
        parts.append("<h2>%s</h2>" % tr("Fill Estimate"))
        parts.append(_table(data["molding"][0], data["molding"][1:]))
    if data.get("heat"):
        parts.append("<h3>%s</h3>" % tr("Heat"))
        parts.append(_table(data["heat"][0], data["heat"][1:]))
    if data.get("reactions"):
        parts.append("<h3>%s</h3>" % tr("Reaction force"))
        parts.append(
            _table(
                [tr("Constraint")]
                + [
                    tfmt("{axis} ({unit})", axis=c, unit=data.get("reaction_unit") or "N")
                    for c in ("X", "Y", "Z", tr("Total"))
                ],
                data["reactions"],
            )
        )
    if data.get("bolts"):
        parts.append("<h3>%s</h3>" % tr("Bolts"))
        parts.append(_table(BOLT_COLUMNS, data["bolts"]))
    images = data.get("images") or []
    if images:
        parts.append("<h2>%s</h2>" % tr("Pictures"))
        for caption, src in images:
            parts.append(
                tfmt(
                    '<figure><img src="{source}" alt="{words}"><figcaption>{caption}</figcaption></figure>',
                    source=esc(src, quote=True),
                    words=esc(caption, quote=True),
                    caption=esc(caption),
                )
            )
    for note in data.get("notes") or []:
        parts.append('<p class="limits">%s</p>' % esc(note))
    return parts
