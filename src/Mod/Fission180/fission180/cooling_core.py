# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling: the rules (piece E, docs/fission180/dev/briefs/next-cooling.md). How hot the
parts of a case with a board, chips, fans and vents get, with the air moving around them. No
FreeCAD, no Qt: the kinds of items a study of this type has and their options, the airflow
settings, a circuit board's conductivity from its copper, what the numbers mean in words, and what
simulation_own.py asks a study type. The document side is cooling.py, the solver air_*.py.

Units: mm, W, °C, m³/h for a fan's airflow (as typed; the solver takes m³/s), Pa, m/s."""

import math
import re
from .i18n import tfmt, tjoin, tr, trn

KIND = "electronics_cooling"
FAMILY = "cooling"

# -- units (simulation_setup_core.QUANTITIES takes these) -------------------------------------------
QUANTITIES = {
    "airflow": (
        "m³/h",
        {
            "m³/h": 1.0,
            "m3/h": 1.0,
            "m3/min": 60.0,
            "m3/s": 3600.0,
            "l/s": 3.6,
            "l/min": 0.06,
            "cfm": 1.69901082,
            "ft3/min": 1.69901082,
        },
    ),
    "air pressure": (
        "Pa",
        {
            "pa": 1.0,
            "kpa": 1000.0,
            "mbar": 100.0,
            "hpa": 100.0,
            "mmh2o": 9.80665,
            "mmaq": 9.80665,
            "inh2o": 249.08891,
            "inaq": 249.08891,
        },
    ),
    "air speed": ("m/s", {"m/s": 1.0, "km/h": 1.0 / 3.6, "ft/min": 0.00508, "fpm": 0.00508, "ft/s": 0.3048}),
    "copper": ("um", {"um": 1.0, "µm": 1.0, "mm": 1000.0, "oz": 34.8, "mil": 25.4}),
    "altitude": ("m", {"m": 1.0, "km": 1000.0, "ft": 0.3048}),
}
INCH_UNITS = {"airflow": "CFM", "air pressure": "inH2O", "air speed": "ft/min", "copper": "oz", "altitude": "ft"}
FLOW_SI = 1.0 / 3600.0  # m³/h -> m³/s

# -- the items ---------------------------------------------------------------------------------------
# Entries of simulation_core.LOADS (as the others there; "family" keeps them out of other studies)
KINDS = {
    "part_heat": {
        "title": tr("Heat Source"),
        "family": FAMILY,
        "targets": ("bodies",),
        # power (W) that every picked body makes; limit (°C): the highest temperature it may have
        "options": {"power": 5.0, "limited": False, "limit": 85.0},
        "built": True,
    },
    "fan": {
        "title": tr("Fan"),
        "family": FAMILY,
        "targets": ("faces", "bodies"),
        # given: "flow" (always this much, m³/h) or "curve" (its free flow and the pressure at
        # which it stands still, from the data sheet; Pa). flip: the other way than into the case
        "options": {"given": "flow", "flow": 20.0, "free_flow": 40.0, "stall": 30.0, "flip": False},
        "built": True,
    },
    "vent": {
        "title": tr("Vent"),
        "family": FAMILY,
        "targets": ("faces", "bodies"),
        # free: the open part of its area (%; None: as its holes are drawn, FREE_UNDRAWN where none are); hole: how wide
        # one hole is (mm, 0: as drawn, or not known); filter: Pa it takes for every m/s (a filter mat)
        "options": {"free": None, "hole": 0.0, "filter": 0.0},
        "built": True,
    },
    "circuit_board": {
        "title": tr("Circuit Board"),
        "family": FAMILY,
        "targets": ("bodies",),
        # copper layers, how thick (um) and how much of each is copper (%)
        "options": {"layers": 2, "copper": 35.0, "coverage": 50.0},
        "built": True,
    },
    "temperature_limit": {
        "title": tr("Temperature Limit"),
        "family": FAMILY,
        "targets": ("bodies",),
        "options": {"limit": 60.0},
        "built": True,
    },
    "surface_finish": {
        "title": tr("Surface", about="how a body's surface radiates heat: paint, bare metal"),
        "family": FAMILY,
        "targets": ("bodies",),
        "options": {"emissivity": 0.9},
        "built": True,
    },
}
ICONS = {
    ("load", "part_heat"): "sim_internal_heat",
    ("load", "fan"): "sim_fan",
    ("load", "vent"): "sim_vent",
    ("load", "circuit_board"): "sim_circuit_board",
    ("load", "temperature_limit"): "sim_applied_temperature",
    ("load", "surface_finish"): "sim_radiation",
}
FAMILIES = {
    FAMILY: tr("Fans, vents and chips are for an Electronics Cooling study (New Simulation Study).")
}
# what a dialog says under a kind's values
NOTES = {
    "part_heat": tr("Click the chips, coils or batteries that make heat. Every picked body makes this many watts, "
    "evenly inside. A part's data sheet names the power and the highest temperature it may have."),
    "fan": tr("Click the hole the fan blows through, the flat face it sits on, or a fan drawn as a body. Airflow: always this "
    "much. Data sheet: less when the air has a hard way through the case."),
    "vent": tr("Click the holes of a grille, the flat face it is in, or a grille or filter drawn as a body. A hole that is simply "
    "open needs no Vent: air passes there by itself."),
    "circuit_board": tr("Click the board. Its copper carries heat well along the board and hardly through it. Not known: "
    "2 layers of 35 µm (1 oz), half covered, is a usual board."),
    "temperature_limit": tr("For parts that make no heat but must not get hot: a battery, a plastic clip. The results "
    "compare the hottest place with it."),
    "surface_finish": tr("How much heat the surface radiates. Paint, plastic, boards 0.9; anodised aluminium 0.8; bare metal "
    "0.1; polished 0.05. Without this, the material decides."),
}
# (option, label, QUANTITIES family, tip) of each kind's value boxes, in the dialog's order
VALUES = {
    "part_heat": (
        ("power", tr("Heat"), "power", tr("What every picked body turns into heat")),
        ("limit", tr("Highest Allowed"), "temperature", tr("The highest temperature its data sheet allows")),
    ),
    "fan": (
        ("flow", tr("Airflow"), "airflow", tr("How much air it moves in the case")),
        ("free_flow", tr("Free Airflow"), "airflow", tr("Data sheet: the most air, with nothing in its way")),
        ("stall", tr("Highest Pressure"), "air pressure", tr("Data sheet: the static pressure at no airflow")),  # no-tr
    ),
    "vent": (
        ("free", tr("Open Area"), "percent", tr("How much of it is holes")),
        ("hole", tr("Hole Size"), "length", tr("How wide one hole of the grille is (0: as drawn, or not known). Fine holes let less air through")),
        ("filter", tr("Filter Resistance"), "air pressure", tr("Pressure a filter mat takes at 1 m/s (0: no filter)")),  # no-tr
    ),
    "circuit_board": (
        ("layers", tr("Copper Layers"), "number", "1, 2, 4, 6..."),
        ("copper", tr("Copper Thickness"), "copper", tr("Of each layer: 35 µm is 1 oz")),
        ("coverage", tr("Copper Coverage"), "percent", tr("How much of each layer is copper")),
    ),
    "temperature_limit": (("limit", tr("Highest Allowed"), "temperature", tr("The highest temperature it may have")),),
    "surface_finish": (("emissivity", tr("Emissivity"), "number", tr("0 (radiates nothing) to 1 (all it can)")),),
}


FREE_UNDRAWN = 50.0  # %: how open a Vent is when nobody said it and no holes are drawn


def filled(kind, given, before=None):
    """The values given for an item with what they leave unsaid (AI tools, scripts): a free airflow or a highest pressure
    means the data sheet's curve, a limit means there is one. before: the item's values when it is edited. ValueError with a
    sentence when they contradict each other."""
    out = dict(given)
    for key in ("limited", "flip"):
        if key in out and not isinstance(out[key], bool):
            raise ValueError(tr("{setting} is true or false, not {given}.", setting=key, given="%r" % (out[key],)))
    if kind == "fan":
        curve = [k for k in ("free_flow", "stall") if k in out]
        if "given" not in out and curve:
            if "flow" in out:
                raise ValueError(tr("A fan has either flow (always this much air) or free_flow and stall (from its data sheet)."))
            out["given"] = "curve"
        elif "given" not in out and "flow" in out:
            out["given"] = "flow"
        elif out.get("given") == "flow" and curve:
            raise ValueError(tr("{settings} goes with given curve; given flow takes flow.", settings=tjoin(tr(" and ", about="between the names of a list"), curve)))
        elif out.get("given") == "curve" and "flow" in out:
            raise ValueError(tr("flow goes with given flow; given curve takes free_flow and stall."))
        if out.get("given") == "curve" and (before or {}).get("given") != "curve" and len(curve) == 1:
            raise ValueError(tr("A data sheet's fan needs both: free_flow (m³/h, nothing in its way) and stall (Pa, its highest "
                             "static pressure)."))
    if kind == "part_heat" and "limit" in out:
        if out.get("limited") is False:
            raise ValueError(tr("limited false means there is no highest temperature: leave limit out, or limited."))
        out["limited"] = True
    return out


def shown_values(kind, opts):
    """The value rows of VALUES that count with these options."""
    left_out = set()
    if kind == "fan":
        left_out = {"flow"} if opts.get("given") == "curve" else {"free_flow", "stall"}
    if kind == "part_heat" and not opts.get("limited"):
        left_out = {"limit"}
    return [row for row in VALUES[kind] if row[0] not in left_out]


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def problems(kind, opts, picks=()):
    """What is wrong with an item's values, as sentences (simulation_core.check asks)."""
    title, out = KINDS[kind]["title"], []
    for key in ("limited", "flip"):
        if key in KINDS[kind]["options"] and not isinstance(opts.get(key), bool):
            out.append(tr("{item}: {setting} is true or false.", item=title, setting=key))
    for key, label, _family, _tip in shown_values(kind, opts):
        if key == "free" and opts.get(key) is None:
            continue  # (as drawn)
        if not _number(opts.get(key)):
            out.append(tr("{item} needs a number for {setting}.", item=title, setting=label))
    if out:
        return out
    if kind == "part_heat" and opts["power"] <= 0:
        out.append(tr("A Heat Source needs a heat above 0 W."))
    if kind == "fan":
        if opts.get("given") not in ("flow", "curve"):
            out.append(tr("Fan: given is flow (always this much) or curve (from the data sheet)."))
        elif opts["given"] == "flow" and opts["flow"] <= 0:
            out.append(tr("A Fan needs an airflow above 0; Flip turns it round."))
        elif opts["given"] == "curve" and (opts["free_flow"] <= 0 or opts["stall"] <= 0):
            out.append(tr("A Fan's free airflow and highest pressure are both above 0 (its data sheet has them)."))
    if kind == "vent":
        if opts["free"] is not None and not 0 < opts["free"] <= 100:
            out.append(tr("Vent: the open area is above 0 and at most 100 %."))
        if opts["hole"] < 0:
            out.append(tr("Vent: the hole size is 0 (not known) or more."))
        if opts["filter"] < 0:
            out.append(tr("Vent: a filter's resistance is 0 or more."))
    if kind == "circuit_board":
        if not (1 <= opts["layers"] <= 64 and float(opts["layers"]).is_integer()):
            out.append(tr("Circuit Board: the copper layers are a whole number from 1 to 64."))
        if not 0 < opts["copper"] <= 1000:
            out.append(tr("Circuit Board: the copper is up to 1000 µm thick (35 µm is 1 oz)."))
        if not 0 < opts["coverage"] <= 100:
            out.append(tr("Circuit Board: the copper coverage is above 0 and at most 100 %."))
    if kind == "surface_finish" and not 0 <= opts["emissivity"] <= 1:
        out.append(tr("Surface: the emissivity is a number from 0 to 1 (paint and plastic 0.9, bare metal 0.1)."))
    for key in ("limit",):
        if key in opts and (kind != "part_heat" or opts["limited"]) and opts[key] <= -273.15:
            out.append(tr("{item}: nothing is colder than -273.15 °C.", item=title))
    return out


def asks_hole(opts):
    """Whether a Vent (its open area known) is a grille whose hole size is not given."""
    return opts["free"] < 100.0 and not opts.get("hole")


def undrawn_words(name):
    return tr("{name}: no holes are drawn there and its Open Area is not given, so {share} % of it is taken as open.", name=name, share="%d" % (FREE_UNDRAWN,))


def nearly_shut_words(name, free):
    return (
        tr("{name}: only {share} % of it is open as drawn. If you only want the air through those holes, you need no Vent: air goes "
        "through every hole that is drawn.", name=name, share=_fmt(free, 2))
    )


def hole_doubt(loss_known, loss_fine):
    """The part (0 .. 1) of a rise over the room by which parts may be warmer when nobody said how wide a grille's holes are:
    warm air that rises through it by itself gets warmer by the cube root of the grille's resistance (its lift grows with the
    warmth, its speed with the root of the lift, the heat it takes along with its speed)."""
    return min(1.0, max(0.0, (loss_fine / loss_known) ** (1.0 / 3.0) - 1.0)) if loss_known > 0 else 1.0

def hole_words(name):
    return (
        tr("{name}: how wide are the holes? Fine holes let less air through, so parts may get warmer than shown. Give the Vent a Hole Size.", name=name)
    )


def describe(kind, opts, units=None):
    """An item in a few words, for the browser: "Heat Source 5 W, at most 85 °C"."""
    from .simulation_setup_core import format_quantity

    units = units or {}

    def shown(key, family):
        return format_quantity(opts[key], family, 4, units.get(family))

    title = KINDS[kind]["title"]
    if kind == "part_heat":
        power = shown("power", "power")
        if opts["limited"]:
            return tr("{title} {power}, at most {temperature}", title=title, power=power, temperature=shown("limit", "temperature"))
        text = power
    elif kind == "fan":
        if opts["given"] == "curve":
            text = tr("up to {airflow}, {pressure}", airflow=shown("free_flow", "airflow"), pressure=shown("stall", "air pressure"))  # no-tr
        else:
            text = shown("flow", "airflow")
        text = tjoin(", ", [text, tr("flipped", about="a fan that blows the other way")]) if opts["flip"] else text
    elif kind == "vent":
        said = [tr("open as drawn") if opts["free"] is None else tr("{share} open", about="how much of a vent is holes", share=shown("free", "percent"))]
        if opts.get("hole"):
            said.append(tr("{size} holes", size=shown("hole", "length")))
        if opts["filter"]:
            said.append(tr("with a filter"))
        text = tjoin(", ", said)
    elif kind == "circuit_board":
        layers = int(opts["layers"])
        text = trn("{n} copper layer", "{n} copper layers", layers)
    elif kind == "temperature_limit":
        return tr("{title}: at most {temperature}", title=title, temperature=shown("limit", "temperature"))
    else:
        return tr("{title}: emissivity {number}", title=title, number=_fmt(opts["emissivity"], 3))
    return tfmt("{title} {details}", title=title, details=text)


def area_words(mm2, units=None):
    """An area in the design's units: "12 cm²" or "1.9 in²"."""
    if str((units or {}).get("length", "")) in ("in", "ft"):
        return "%s in²" % _fmt(mm2 / 645.16, 3)
    return "%s mm²" % _fmt(mm2, 3) if mm2 < 1000 else "%s cm²" % _fmt(mm2 / 100.0, 3)


def width_words(mm, units=None):
    """The width of a round hole that brakes the air as much, in the design's units: "4 mm" or "0.16 in"."""
    inch = str((units or {}).get("length", "")) in ("in", "ft")
    return "%s in" % _fmt(mm / 25.4, 2) if inch else "%s mm" % _fmt(mm, 2)


def _fmt(value, digits=3):
    from .simulation_core import fmt

    return fmt(value, digits)


# -- the airflow settings ----------------------------------------------------------------------------
# Kept in the study's data as "cooling" (Clone Study, undo and the out-of-date check follow)
AIR = {
    "room": 25.0,  # °C: the air around the case (Fusion's default)
    "natural": True,  # warm air rises (gravity)
    "down": [0.0, 0.0, -1.0],
    "stands": "table",  # "table": on its lowest side, no air under it; "free": air all around
    "radiation": True,
    "altitude": 0.0,  # m above the sea: thinner air cools less
    "grid": "normal",
}
GRIDS = (  # key, words, cells
    ("fast", tr("Fast: a first look"), 60000),
    ("normal", tr("Normal", about="a grid between Fast and Fine"), 200000),
    ("fine", tr("Fine: takes longer"), 500000),
)
STANDS = (("table", tr("On a table")), ("free", tr("Free in the air")))


def air_settings(data=None):
    """The airflow settings: the defaults with `data` on top; what does not fit is left out."""
    out = dict(AIR, down=list(AIR["down"]))
    for key, value in (data or {}).items() if isinstance(data, dict) else ():
        if key not in AIR:
            continue
        if isinstance(AIR[key], bool):
            if isinstance(value, bool):
                out[key] = value
        elif _number(AIR[key]):
            if _number(value):
                out[key] = float(value)
        elif key == "down":
            try:
                size = math.sqrt(sum(float(c) ** 2 for c in value))
                if len(value) == 3 and math.isfinite(size) and size > 1e-9:
                    out[key] = [float(c) / size for c in value]
            except (TypeError, ValueError):
                pass
        elif isinstance(value, str):
            out[key] = value
    if out["grid"] not in [row[0] for row in GRIDS]:
        out["grid"] = AIR["grid"]
    if out["stands"] not in [row[0] for row in STANDS]:
        out["stands"] = AIR["stands"]
    out["room"] = min(max(out["room"], -100.0), 500.0)
    out["altitude"] = min(max(out["altitude"], -500.0), 11000.0)
    return out


def air_problems(new):
    """What is wrong with airflow settings someone gives, as sentences."""
    out = []
    unknown = sorted(set(new) - set(AIR))
    if unknown:
        out.append(tr("Airflow has {settings}; not {unknown}.", settings=", ".join(AIR), unknown=", ".join(unknown)))
    for key, low, high, words in (
        ("room", -100.0, 500.0, tr("The room temperature is between -100 and 500 °C.")),
        ("altitude", -500.0, 11000.0, tr("The height above the sea is between -500 and 11000 m.")),
    ):
        if key in new and not (_number(new[key]) and low <= new[key] <= high):
            out.append(words)
    if "grid" in new and new["grid"] not in [row[0] for row in GRIDS]:
        out.append(tr("The grid is one of {choices}.", choices=", ".join(row[0] for row in GRIDS)))
    if "stands" in new and new["stands"] not in [row[0] for row in STANDS]:
        out.append(tr("The case stands on a table (table) or free in the air (free)."))
    for key in ("natural", "radiation"):
        if key in new and not isinstance(new[key], bool):
            out.append(tr("{setting} is on or off.", setting=key.capitalize()))
    if "down" in new:
        try:
            down = [float(c) for c in new["down"]]
            ok = len(down) == 3 and 1e-9 < sum(c * c for c in down) < 1e18
        except (TypeError, ValueError):
            ok = False
        if not ok:
            out.append(tr("Down is a direction: three numbers that are not all 0."))
    return out


_GAPS = re.compile(r"A gap of .* has only (\d+) cells? across it")
_PLANNED = "room for only"  # no-tr (what was planned before the grid was made: _GAPS measures the finished one)
_NARROW = re.compile(r"^(.*) is only (\d+) cells wide")
GAP_ENOUGH = 6  # cells across a gap; with n fewer about 2 / n^2 too much air goes through it (the solver's own error)


def grid_words(note, grid):
    """What the solver says of its grid, for a person: with what to do in the program. "" for what needs no word."""
    finer = SURER.get(grid) or tr("This is the finest grid: allow for it.")
    gaps, narrow = _GAPS.search(note), _NARROW.search(note)
    if _PLANNED in note:
        return ""
    if note.startswith("The airflow itself was still changing"):
        return tr("The temperatures came to rest, but the airflow was still changing a little when the calculation ended.")
    if gaps:
        cells = max(1, int(gaps.group(1)))
        if cells >= GAP_ENOUGH:
            return ""
        return _and(
            tr("The grid is too coarse for the narrowest gaps (slots, fins, parts close together): up to {share} % too much air can go "
            "through them, so the parts there may really be warmer than shown.", share="%d" % (min(100, round(200.0 / cells**2)),)), finer)
    if _LOST.search(note):
        return lost_wall_words([_LOST.search(note).group(1)], True, grid == "fine")
    if _MANY.search(note):
        return trn(
            "Thin walls and gaps need {n} cell here, more than this grid has by itself: solving takes longer.",
            "Thin walls and gaps need {n} cells here, more than this grid has by itself: solving takes longer.",
            int(_MANY.search(note).group(1)),
        )
    if note.startswith("Parts of ") and _THIN.search(note):
        return thick_part_words(_THIN.search(note).group(1), finer)
    if _THIN.search(note):
        return lost_part_words([_THIN.search(note).group(1)])
    if narrow:
        return _and(tr("{opening} is small for the grid: the air through it is a rough guess.", opening=narrow.group(1)), finer)
    return known_words(note)


SURER = {"fast": tr("Airflow Settings: choose Normal or Fine for a surer result."), "normal": tr("Airflow Settings: choose Fine for a surer result.")}


def _and(sentence, more):
    """A sentence, and one more behind it if there is one."""
    return tjoin(" ", [sentence, more]) if more else sentence


_THIN = re.compile(r"^(?:Parts of )?(.*) (?:is|are) thinner than the cells")
_LOST = re.compile(r"^The walls of (.*) are lost on this grid")
_MANY = re.compile(r"^The many small faces need (\d+) cells")
# (words by which the sentences below are known again)
LOST_GAPS = "as if they touched"  # no-tr
LOST_LAYERS = "too thin for a cell of the grid: the heat is held back as drawn, but"  # no-tr


def _named(labels):
    names = tjoin(", ", labels[:4])
    return tr("{names} and others", names=names) if len(labels) > 4 else names


def lost_wall_words(labels, opened, finest=False):
    """A wall that is drawn and missing on the grid: nothing is solved with it."""
    names = _named(labels)
    if opened:
        said = tr("The walls of {bodies} are too thin for the grid: the air would go straight through them, and the case would be open where it is drawn closed.", bodies=names)
    else:
        said = tr("The walls of {bodies} are too thin for the grid: the air would go straight through them.", bodies=names)
    return tjoin(" ", [said, tr("This is the finest grid: draw them thicker.") if finest else tr("Airflow Settings: choose a finer Grid, or draw them thicker.")])


def lost_part_words(labels):
    return tr("Small or thin parts ({bodies}) are too thin for the grid: their own temperature and the air just beside them are only a rough guess.",
              bodies=_named(labels))


def lost_layer_words(labels, finer=True):
    """A thin layer between two parts that the grid does not have: only the heat it holds back is counted. finer: a finer grid
    may have it."""
    names = _named(labels)
    if len(labels) == 1:
        if finer:
            return tr("{body} is too thin for a cell of the grid: the heat is held back as drawn, but its own temperature is not known (Airflow Settings: a finer Grid may have it).", body=names)
        return tr("{body} is too thin for a cell of the grid: the heat is held back as drawn, but its own temperature is not known (on any grid).", body=names)
    if finer:
        return tr("{bodies} are too thin for a cell of the grid: the heat is held back as drawn, but their own temperatures are not known (Airflow Settings: a finer Grid may have it).", bodies=names)
    return tr("{bodies} are too thin for a cell of the grid: the heat is held back as drawn, but their own temperatures are not known (on any grid).", bodies=names)


def thick_part_words(label, finer):
    """A slanted or curved sheet that the grid makes thicker, so that no air passes through it."""
    return _and(tr("Thin slanted or curved walls of {body} are calculated in steps, thicker than drawn: how much heat they spread, and how hot the parts on them get, is a rough guess, too high or too low.",
                   body=label), finer)


def lost_part(note):
    """The body the solver's note calls thinner than its cells all over, or None."""
    found = _THIN.search(note)
    return found.group(1) if found and not note.startswith("Parts of ") else None


def only_time(note):
    """The solver's note is about how long it takes, not about the numbers."""
    return bool(_MANY.search(note))


def lost_gap_words(near, finer=True):
    """near: [(one, other, mm)] of drawn air gaps that the grid does not have. finer: a finer grid may have them."""
    said = [tr("{one} and {other}", one=a, other=b) if a != b else tr("the faces of a slot in {body}", body=a) for a, b, _wide in near]
    what = (tr("Airflow Settings: choose a finer Grid, or draw a wider gap (or none, if they really touch).") if finer
            else tr("No finer grid helps: draw a wider gap (or none, if they really touch)."))
    return tjoin(" ", [tr("The gap between {parts} is too narrow for the grid: heat passes there as if they touched, so the parts may really be much warmer "
                       "than shown.", parts=_named(said)), what])


def across_words(across):
    """across: [(part, the part whose heat's way is lost, mm)] joined only by thin air that the grid does have."""
    said = [tr("{one} and {other} ({wide} mm)", one=a, other=b, wide="%.2g" % wide) for a, b, wide in across]
    return tr("Heat also goes through the thin air between {parts}, so what is lost on one side of it may make the parts on the other "
              "side much warmer too.", parts=_named(said))


def counted_gap_words(near):
    """near: [(one, other, mm)] of parts that touch on the grid and nowhere as drawn: the air between them is counted."""
    said = [tr("{one} and {other} (about {wide} mm)", one=a, other=b, wide="%.2g" % wide) for a, b, wide in near]
    return (tr("{parts} are drawn with a little air between them. It is too narrow for the grid's cells, so it is counted as still air that holds "
            "the heat back. If they really touch, draw them together: the parts are cooler then.", parts=_named(said)))


def thick_sheet_words(names):
    """names: thin slanted or round parts between two others, on the way of the heat: the grid holds back more there than they do."""
    if len(names) == 1:
        return tr("{body} is thin and slanted or round, between two other parts. The grid makes it thicker than it is, so too little heat may get through: "
                  "the parts behind and beside it may really be much warmer than shown. Twice their rise over the room is counted for that.", body=names[0])
    return tr("{bodies} are each thin and slanted or round, between two other parts. The grid makes it thicker than it is, so too little heat may get through: "
              "the parts behind and beside it may really be much warmer than shown. Twice their rise over the room is counted for that.", bodies=_named(names))


def gaps_first(notes):
    """The sentences with a lost gap in front: there the drawing must change, so nobody should try a finer grid first."""
    return sorted(notes, key=lambda note: LOST_GAPS not in note)


def closed_gap(note):
    """The solver's note on two bodies drawn so close that it takes them as touching (its Result.touching has them)."""
    return bool(re.match(r".* and .* are drawn \S+ mm apart\.", note))


def said_by_lost(note, lost):
    """The solver's own note on a thin body, when the sentences of `lost` already name that body."""
    thin = _THIN.search(note)
    return bool(thin) and any(thin.group(1) in text for _level, text in lost)


COARSE_OUTSIDE = (
    tr("The grid is coarse for the thin layer of warm air around the case: how warm the case gets over the room, and the parts in "
    "it with it, may be off by about 15 %, up or down.")
)


def warm_layer(high, viscosity, spreading, room, warmer=10.0):
    """mm of warm air along an upright wall `high` mm high and `warmer` K over the room: twice the conductivity over what the
    wall gives off (Churchill and Chu 1975). viscosity, spreading: m2/s of the air and of heat in it."""
    long = max(float(high), 1.0) * 1e-3
    ra = 9.80665 / (room + warmer / 2.0 + 273.15) * warmer * long**3 / (viscosity * spreading)
    return 2e3 * long / (0.68 + 0.670 * ra**0.25 / (1.0 + (0.492 * spreading / viscosity) ** (9.0 / 16.0)) ** (4.0 / 9.0))


COARSE_OUTSIDE_DOUBT = 0.15


def on_a_gap(note):
    """The solver's note on the narrowest gap."""
    return bool(_GAPS.search(note))


def narrow_opening(note):
    """The fan or vent that the solver's note calls only a few cells wide, or None."""
    found = _NARROW.search(note)
    return found.group(1) if found else None


SPLIT_TOLD = 0.01  # a smaller doubt about how a fan's air divides needs no sentence


def split_words(share, grid):
    """The air through some slots is what the fan moves, but not how much of it goes through which."""
    return _and(tr("How the fan's air divides between the slots is known to about {share} %, so parts may really be warmer than shown.", share="%d" % (max(1, round(100.0 * share)),)), SURER.get(grid))


WIDER_TOLD = 1.1  # a gap that is so many times wider on the grid than drawn is said


def wider_words(doubt, drawn, there, grid):
    return _and(tr("A gap of {drawn} mm is {there} mm wide on this grid: up to {share} % too much air can go through it, so parts may really be "
                   "warmer than shown.", drawn="%.2g" % (drawn,), there="%.2g" % (there,), share="%d" % (max(1, round(100.0 * doubt)),)), SURER.get(grid))


def grid_doubt(notes):
    """How much too much air (0 .. 1) the coarse gaps and openings in the solver's notes may let through."""
    found = [m for note in notes for m in (_GAPS.search(note), _NARROW.search(note)) if m]
    cells = [int([g for g in m.groups() if g and g.isdigit()][-1]) for m in found]
    return max([min(1.0, 2.0 / max(1, n) ** 2) for n in cells if n < GAP_ENOUGH] or [0.0])


_TURBULENT = "Part of the air is turbulent"  # no-tr (how the solver's sentence starts)
# the solver knows the heat taken up by turbulent air to about 20 %, up or down (air_heat_core._judge). Against published numbers
# (parity/electronics-cooling.md) ducts gave off up to 9 % too much, a bar and fins in fast air far too little: only a part that
# looks cooler than it is counts as a doubt, and it gets the solver's whole 20 %.
TURBULENT_DOUBT = 0.20
FAST_AIR = (
    tr("Part of the air is turbulent, which is worked out roughly: parts may really be warmer by up to 20 % of their rise over the room.")
)


def turbulent_doubt(words):
    """The part (0 .. 1) of a rise over the room by which parts in turbulent air may really be warmer."""
    return TURBULENT_DOUBT if _TURBULENT in str(words or "") else 0.0


def cells_of(grid):
    return dict((row[0], row[2]) for row in GRIDS)[grid]


def air_pressure(altitude):
    """Pa at a height above the sea (m): the ISO 2533 standard atmosphere, below 11 km."""
    return 101325.0 * (1.0 - 2.25577e-5 * float(altitude)) ** 5.25588


# -- materials ---------------------------------------------------------------------------------------
COPPER = 390.0  # W/(m K): copper foil, a little under pure copper
FR4 = 0.3  # W/(m K): glass and epoxy, through the board
FR4_ALONG = 0.8  # W/(m K): along the glass fibres (as the thermal test boards of JESD51 are modelled)


def board_conductivity(opts, thickness, base=None):
    """(along, through) in W/(m K) of a board `thickness` mm thick: its copper layers side by side
    with the laminate along the board, one after the other through it. base: the conductivity
    (along, through) of the board without copper."""
    along, through = base or (FR4_ALONG, FR4)
    thickness = max(float(thickness), 1e-6)
    copper = min(opts["layers"] * opts["copper"] * 1e-3, 0.95 * thickness)  # mm
    share = copper / thickness
    covered = opts["coverage"] / 100.0
    # (a layer half covered carries about half: its copper is planes more than threads)
    k_layer = covered * COPPER + (1.0 - covered) * along
    k_along = share * k_layer + (1.0 - share) * along
    k_cross = covered * COPPER + (1.0 - covered) * through
    k_through = 1.0 / (share / k_cross + (1.0 - share) / through)
    return k_along, k_through


def emissivity_of(name, conductivity):
    """The emissivity of a material no Surface was given for, by its name and how well it
    conducts: metals shine (0.1), what is anodised, painted or not a metal does not."""
    text = str(name or "").lower()
    if "anodi" in text:
        return 0.8
    if any(word in text for word in ("ceramic", "alumina", "graphite", "carbon", "paint", "silicon")):
        return 0.85
    return 0.1 if conductivity is not None and conductivity > 10.0 else 0.9


# -- judging a result --------------------------------------------------------------------------------
MARGIN = 10.0  # K: closer to its limit than this (or than the result's own doubt) is "close"
STATES = {"over": tr("Too hot"), "close": tr("Close to its limit"), "ok": tr("Stays cool enough"), "none": tr("No limit given"),
          "unknown": tr("Not known: it did not settle"), "rough": tr("Not judged: use a finer grid"), "stale": tr("Out of date: solve again")}
TO_BE_SURE = " " + tr("(use a finer grid to be sure)")  # behind "Too hot" when the doubt could take it back
NOT_SURE = " " + tr("(even this finest grid is not sure)")  # the same where there is no finer one
MAYBE = tr("Under its limit, but not surely")  # "close" only because it may really be warmer
# why a part is not judged, whatever its number (part["why"]): (in the table, in a sentence: %s its limit and how hot it gets)
WHY = {
    "gap": (tr("Not judged: a gap in the heat's way is lost on the grid"),
            lambda **at: tr("{part} is not judged against its limit of {limit}: it gets to {temperature} on a grid that lost a gap in the heat's way, and may really be much warmer.", **at)),
    "wall": (tr("Not judged: walls are lost on the grid"),
             lambda **at: tr("{part} is not judged against its limit of {limit}: it gets to {temperature} on a grid that lost walls of the design.", **at)),
    "thin": (tr("Not judged: too thin for the grid"),
             lambda **at: tr("{part} is not judged against its limit of {limit}: it gets to {temperature}, but it is too thin for the grid and that is only a rough guess.", **at)),
    "near thin": (tr("Not judged: a part in the heat's way is too thin for the grid"),
                  lambda **at: tr("{part} is not judged against its limit of {limit}: it gets to {temperature}, but a part in the heat's way is too thin for the grid, and that is only a rough guess.", **at)),
    "opening": (tr("Not judged: it is a fan or a vent"), 
                lambda **at: tr("{part} is not judged against its limit of {limit}: it stands for a fan or a vent and has no temperature of its own.", **at)),
    "small": (tr("Not judged: too small for the grid"), 
              lambda **at: tr("{part} is not judged against its limit of {limit}: it is too small for the grid and has no temperature of its own.", **at)),
}
# the grid's doubt that is too much to judge a part by: this share of its rise over the room (from 2 K on), or its way to the limit
DOUBT_MOST, DOUBT_LEAST = 0.25, 2.0
# more heat than this share missing in the balance: not a result to trust
MISSING_MOST = 0.05


def part_state(highest, limit, unsure=None):
    """"over", "close", "ok" or "none" (no limit) for a part's hottest place."""
    if limit is None or highest is None or highest != highest:
        return "none"
    if highest > limit:
        return "over"
    return "close" if highest > limit - max(MARGIN, float(unsure or 0.0)) else "ok"


def heat_missing(cooling):
    """The share of the heat that is not found again: the solver's own word for it or what its numbers add up to, whichever
    is worse. None: it cannot be told."""
    balance = cooling.get("balance") or {}
    if "missing" not in balance:
        return 0.0  # (nothing was said of the heat)
    parts = [balance[key] for key in ("missing", "made", "by_air", "by_sides", "by_radiation") if key in balance]
    if any(v is None or v != v for v in parts):
        return None
    made, out = balance.get("made", 0.0), [balance.get(key, 0.0) for key in ("by_air", "by_sides", "by_radiation")]
    most = max(abs(v) for v in [made] + out)
    return max(abs(balance["missing"]), abs(made - sum(out)) / most if most > 1e-9 else 0.0)


HEAT_COUNTED = 0.01


def heat_counted(cooling):
    """Whether the calculation had all the heat the study gives its parts (a body that is no part of it, or lies inside
    another, would make none)."""
    balance = cooling.get("balance") or {}
    given, made = balance.get("given"), balance.get("made")
    if given is None:
        return True  # (nothing was said of it)
    return made is not None and made == made and abs(made - given) <= HEAT_COUNTED * max(abs(given), 1e-9)


def trusted(cooling):
    """Whether a solve settled and its heat adds up. The solver's word for it is not enough: its sentence and its numbers
    must say so too."""
    missing = heat_missing(cooling)
    return bool(
        cooling.get("converged")
        and cooling.get("steady") != "moving"
        and "not settled" not in str(cooling.get("words") or "").lower()
        and missing is not None
        and missing <= MISSING_MOST
        and heat_counted(cooling)
    )


def judged(cooling, part):
    """A part's state as it may be said, everywhere (table, 3D view, report, AI tools): "unknown" where the solve is not to
    be trusted, whatever its number, "rough" where the grid leaves too much doubt to call it cool enough. The doubt stands in
    the way of a green, never of a red: a part over its limit is "over" (judged_words says what the doubt is). "stale": the
    design or the study changed after the solve."""
    if part["state"] == "none":
        return "none"
    if cooling.get("stale"):
        return "stale"
    if not trusted(cooling):
        return "unknown"
    return "rough" if part["state"] != "over" and too_rough(cooling, part) else part["state"]


def judged_words(cooling, part):
    """The same in words, for the table and the AI tools."""
    state = judged(cooling, part)
    if state == "over":
        return STATES[state] + _to_be_sure(cooling, part)
    if state == "rough" and part.get("why"):
        return WHY[part["why"]][0]
    if state == "rough" and finest(cooling):
        return tr("Not judged: too much doubt, even on this finest grid")
    return MAYBE if state == "close" and maybe(part) else STATES[state]


def finest(cooling):
    return cooling.get("grid") == "fine"


def maybe(part):
    """Whether a part is "close" only because it may really be warmer than shown."""
    return peak(part) <= part["limit"] - MARGIN


def _to_be_sure(cooling, part):
    """Behind "Too hot": what could take it back. A lost gap could not: the part is really warmer still."""
    if not too_rough(cooling, dict(part, why=None) if part.get("why") in ("gap", "near thin") else part):
        return ""
    return NOT_SURE if finest(cooling) else TO_BE_SURE


def too_rough(cooling, part):
    """Whether finer cells may still change a part's temperature so much that it cannot be held against its limit. A coarse
    grid can settle and still be twice too hot. Not known at all (None) is too much as well."""
    if part.get("vague") or part.get("why"):
        return True  # (the solver says so itself; it is not on the grid as it is drawn)
    if "unsure" not in part:
        return False  # (nothing was said of it)
    doubt = part["unsure"]
    if doubt is None or doubt != doubt:
        return True
    room, limit = cooling.get("room"), part.get("limit")
    if limit is not None and doubt > abs(limit - peak(part)):
        return True
    return room is not None and doubt > max(DOUBT_MOST * (peak(part) - room), DOUBT_LEAST)


def swings(cooling):
    """Whether the air swings evenly (the solver's word: Result.steady): judged on the highest value of the swing."""
    return trusted(cooling) and cooling.get("steady") == "swings"


def peak(part):
    """The hottest a part gets, at the top of a swing. None: it has no temperature."""
    return None if part["highest"] is None else max(part["highest"], part.get("peak") or part["highest"])


def _known(parts):
    return [p for p in parts if p["highest"] is not None]


def _moved(parts):
    return max([float(p.get("swing") or 0.0) for p in parts] or [0.0])


def _hottest(parts):
    return max(_known(parts), key=peak, default=None)


def _closest(parts):
    judged = [p for p in _known(parts) if p.get("limit") is not None]
    return min(judged, key=lambda p: p["limit"] - peak(p)) if judged else None


NO_DOUBT_KNOWN = (
    tr("How far off the temperatures are is not known: no second grid could be compared. Solve again with a finer grid.")
)
HEAT_LOST = tr("The heat that leaves is not the heat the parts make: the calculation did not work out for this design.")
OUT_OF_DATE = tr("Out of date: the design or the study changed after this was solved. Solve again.")
NOT_SETTLED = tr("The airflow did not settle: do not trust these numbers.")
ONLY_AVERAGES = tr("The airflow did not settle, the temperatures keep moving: these numbers are only averages.")


def state_of(cooling):
    """As simulation_results_core.verdict: "below" (red), "meets" (amber), "above" (fine), "none"."""
    if cooling.get("stale"):
        return "none"
    if not trusted(cooling):
        return "below"
    states = {judged(cooling, p) for p in cooling.get("parts") or []}
    for state, said in (("over", "below"), ("rough", "meets"), ("close", "meets"), ("ok", "above")):
        if state in states:
            return said
    return "none"


def _before_change(sentence):
    return tr("Before the change: {sentence}", sentence=sentence)


def sentences(cooling, units=None):
    """What a solve found, for a person: the first sentence is the headline. units: {family: unit}
    of the design."""
    from .simulation_setup_core import format_quantity

    units = units or {}

    def shown(value, family, digits=3):
        return format_quantity(value, family, digits, units.get(family))

    def apart(kelvin):
        inch = str(units.get("temperature", "")).endswith("F")
        return "%s %s" % (_fmt(kelvin * (1.8 if inch else 1.0), 2), "°F" if inch else "°C")

    def hot(part):
        """A part's hottest place, with the top of its swing where the air swings."""
        mean = shown(part["highest"], "temperature")
        return tr("{temperature}, up to {highest} as the air swings", temperature=mean, highest=shown(peak(part), "temperature")) if peak(part) > part["highest"] else mean

    if cooling.get("stale"):
        before = sentences(dict(cooling, stale=False), units)
        return [OUT_OF_DATE] + [_before_change(text) for text in before[:1]] + before[1:]
    parts = cooling.get("parts") or []
    out = []
    if not heat_counted(cooling):
        balance = cooling["balance"]
        out.append(tr("The parts are given {given} of heat, but the calculation had only {had} of it: no temperature here can be trusted.",
                      given=shown(balance["given"], "power"), had=shown(balance["made"] or 0.0, "power")))
    elif not trusted(cooling):
        out.append(ONLY_AVERAGES if _moved(parts) and cooling.get("steady") == "moving" else NOT_SETTLED)
        words, missing = known_words(str(cooling.get("words") or "")), heat_missing(cooling)
        if (missing is None or missing > MISSING_MOST) and "not settled" not in words.lower():
            out.append(HEAT_LOST)  # (the solver called it settled: that is not repeated)
        elif words:
            out.append(words)
    over = sorted((p for p in parts if judged(cooling, p) == "over"), key=lambda p: p["limit"] - peak(p))
    rough = sorted((p for p in parts if judged(cooling, p) == "rough"), key=lambda p: p["limit"] - (peak(p) or 0.0))
    close = [p for p in parts if judged(cooling, p) == "close"]
    unsure_ones = sorted((p for p in close if maybe(p)), key=lambda p: p["limit"] - peak(p) - float(p.get("warmer") or 0.0))
    hottest, closest = (_hottest(parts), _closest(parts)) if trusted(cooling) else (None, None)
    for part in over:
        out.append(
            tr("{part} is too hot: {temperature}, {difference} over its limit of {limit}{doubt}.", part=part["label"], temperature=hot(part), difference=apart(peak(part) - part["limit"]),
               limit=shown(part["limit"], "temperature"), doubt=_to_be_sure(cooling, part))
        )
    for part in rough:
        if part.get("why"):
            out.append(WHY[part["why"]][1](part=part["label"], limit=shown(part["limit"], "temperature"), temperature=hot(part) if part["highest"] is not None else ""))
            continue
        known = part["unsure"] is not None and part["unsure"] == part["unsure"]
        limit = shown(part["limit"], "temperature")
        if known:
            said = tr("{part} is not judged against its limit of {limit}: it gets to {temperature}, but that may be off by {difference} or more because of the grid.",
                      part=part["label"], limit=limit, temperature=hot(part), difference=apart(part["unsure"]))
        else:
            said = tr("{part} is not judged against its limit of {limit}: it gets to {temperature}, but how far off that is because of the grid is not known.",
                      part=part["label"], limit=limit, temperature=hot(part))
        out.append(tjoin(" ", [said, tr("This is the finest grid: measure it.") if finest(cooling) else tr("Airflow Settings: choose a finer Grid.")]))
    really = [p for p in close if not maybe(p)]
    if not over and not rough and closest is not None and (really or not unsure_ones):
        part, limit = closest["label"], shown(closest["limit"], "temperature")
        if peak(closest) > closest["highest"]:
            mean, top = shown(closest["highest"], "temperature"), shown(peak(closest), "temperature")
            out.append(
                tr("Under the limit, but close: {part} gets to {temperature}, up to {highest} as the air swings, and may have {limit}.", part=part, temperature=mean, highest=top, limit=limit) if really
                else tr("Every part with a limit stays cool enough: {part} gets to {temperature}, up to {highest} as the air swings, and may have {limit}.", part=part, temperature=mean, highest=top, limit=limit))
        else:
            out.append(
                tr("Under the limit, but close: {part} gets to {temperature} and may have {limit}.", part=part, temperature=hot(closest), limit=limit) if really
                else tr("Every part with a limit stays cool enough: {part} gets to {temperature} and may have {limit}.", part=part, temperature=hot(closest), limit=limit))
    for part in unsure_ones:
        out.append(
            tr("{part} is under its limit of {limit}, but not surely: it gets to {temperature} and may really get up to {highest}.", part=part["label"], limit=shown(part["limit"], "temperature"), temperature=hot(part),
               highest=shown(peak(part) + float(part.get("unsure") or 0.0) + float(part.get("warmer") or 0.0), "temperature"))
        )
    if hottest is not None and not any(hottest is p for p in (over + rough or [closest]) + unsure_ones):
        out.append(tr("The hottest place is in {part}: {temperature}.", part=hottest["label"], temperature=hot(hottest)))
    if hottest is not None and closest is None:
        out.append(tr("No part has a highest temperature to compare with: give one in its Heat Source or a Temperature Limit."))
    unsure = max([float(p.get("unsure") or 0.0) for p in parts] or [0.0])
    if unsure > 0:
        out.append(tr("The temperatures may be off by about {difference} because of the grid.", difference=apart(unsure)))
    elif _known(parts) and all(p.get("unsure") is None for p in _known(parts)):
        out.append(NO_DOUBT_KNOWN)
    loose = [p["label"] for p in _known(parts) if p["limit"] is None and p.get("unsure") is not None and too_rough(cooling, p)]
    if loose and trusted(cooling):
        helps = not finest(cooling) and any(not p.get("why") for p in parts if p["label"] in loose)
        out.append(tr("Do not rely on the temperature of {parts} yet: choose a finer Grid in Airflow Settings.", parts=", ".join(loose)) if helps
                   else tr("Do not rely on the temperature of {parts}.", parts=", ".join(loose)))
    out += [known_words(text) for text in cooling.get("rough") or [] if text]
    if _moved(parts) and cooling.get("steady") != "settled":
        out.append(tr("The air never comes to rest: the hottest places move by up to {difference} from lowest to highest.", difference=apart(max(_moved(parts), 0.1))))
    for fan in cooling.get("fans") or []:
        flow = shown(fan["flow"] / FLOW_SI, "airflow")
        out.append(
            tr("{fan} moves {airflow} of air, which leaves it at {temperature}.", fan=fan["label"], airflow=flow, temperature=shown(fan["temperature"], "temperature"))
            if fan["temperature"] == fan["temperature"] else tr("{fan} moves {airflow} of air.", fan=fan["label"], airflow=flow)
        )
    balance = cooling.get("balance") or {}
    made = float(balance.get("made") or 0.0)
    if made > 0:
        share = 100.0 / made
        out.append(
            tr("Of the {power} made, moving air takes {air} % and radiation {radiation} %.", power=shown(made, "power"), air="%d" % (round(float(balance.get("by_air") or 0) * share),),
               radiation="%d" % (round(float(balance.get("by_radiation") or 0) * share),))
        )
    if trusted(cooling) and cooling.get("words"):
        out.append(known_words(cooling["words"]))
    return out


# -- the Cooling Results window (cooling_ui.py) and the AI tools say the same ----------------------------
PART_HEADERS = (tr("Part", about="a mechanical part: a screw, a piece of a design"), tr("Hottest"), tr("May have", about="the highest temperature a part is allowed"), tr("Heat"), "")
OPENING_HEADERS = (tr("Fan or vent"), tr("Air"), tr("Pressure"), tr("Air leaves at"))


def table_rows(cooling, units=None):
    """{"parts": [(state, cells)], "openings": [cells]} of a solve, in the design's units."""
    from .simulation_setup_core import format_quantity

    units = units or {}

    def shown(value, family, digits=3):
        if value is None or value != value:
            return "-"
        return format_quantity(value, family, digits, units.get(family))

    parts = [
        (
            judged(cooling, part),
            (
                part["label"],
                tr("{temperature}, up to {highest}", temperature=shown(part["highest"], "temperature"), highest=shown(peak(part), "temperature"))
                if part["highest"] is not None and peak(part) > part["highest"] and trusted(cooling) else shown(part["highest"], "temperature"),
                shown(part["limit"], "temperature"),
                shown(part["power"], "power") if part.get("power") else "-",
                judged_words(cooling, part) if part["state"] != "none" else "",
            ),
        )
        for part in cooling.get("parts") or []
    ]
    openings = [
        (fan["label"], shown((fan["flow"] or 0.0) / FLOW_SI, "airflow"), shown(fan["pressure"], "air pressure", 2),  # no-tr
         shown(fan["temperature"], "temperature"))
        for fan in cooling.get("fans") or []
    ]
    for vent in cooling.get("vents") or []:
        into, out = float(vent["flow_in"] or 0.0), float(vent["flow_out"] or 0.0)
        # (air can go in below and out above in one vent)
        both = min(into, out) > 0.1 * max(into, out)
        there = [tr("{airflow} in", about="air that goes into the case", airflow=shown(into / FLOW_SI, "airflow"))] if both or into == max(into, out) else []
        there += [tr("{airflow} out", about="air that goes out of the case", airflow=shown(out / FLOW_SI, "airflow"))] if both or out == max(into, out) else []
        words = tjoin(" + ", there) if max(into, out) > 0 else tr("no air")
        leaves = vent["temperature"] if out > 0 and (both or out >= into) else None
        openings.append((vent["label"], words, shown(vent["pressure"], "air pressure", 2), shown(leaves, "temperature")))  # no-tr
    return {"parts": parts, "openings": openings}


def middle_words(cooling, units=None):
    """The sentences of `sentences` that neither the headline, the tables nor sure_words say."""
    said = sentences(cooling, units)
    skip = set(said[:1]) | set(sure_words(cooling, units))
    names = tuple("%s moves " % fan["label"] for fan in cooling.get("fans") or [])  # no-tr
    return [text for text in said if text not in skip and not (names and text.startswith(names))]


def sure_words(cooling, units=None):
    """How sure a solve is: the grid comparison, the solver's own words, and what is left out."""
    said = [text for text in sentences(cooling, units) if text.startswith(_DOUBTS) or text in (cooling.get("rough") or [])]
    words = known_words(str(cooling.get("words") or ""))
    return ([words] if words else []) + said + [LIMITS_SHORT]


_DOUBTS = ("The temperatures may be off by", "Do not rely on the temperature of ", "The air never comes to rest", NO_DOUBT_KNOWN)  # no-tr


def solver_words(words):
    """The solver's own words without its numbers in degrees: `sentences` says those, in the design's unit."""
    said = [text for text in re.split(r"(?<=[.])\s+(?=[A-Z])", str(words or "").strip()) if text]  # (kept with the result: English)
    said = [text for text in said if not _DEGREES.search(text)]
    ours = {_TURBULENT: FAST_AIR, "Settled: the air still moves a little": HARDLY_MOVES}
    return tjoin(" ", [next((new for old, new in ours.items() if text.startswith(old)), text) for text in said])


HARDLY_MOVES = tr("Settled: the air still moves a little, but the temperatures hardly change with it.")


_DEGREES = re.compile(r"^Finer cells could|^That is too much to judge | is at \S+ degrees on average | went up and down between ")


LIMITS_SHORT = tr("Steady air and heat on a grid of small boxes: a good guide, not a measurement. Check a critical part on the real thing.")


# -- what simulation_own.py asks a study type --------------------------------------------------------
NOT_HERE = (
    tr("Nothing moves or bends in an Electronics Cooling study: use COOLING for its heat sources, fans and vents.")
)
_REFUSED = {
    "Constraints": NOT_HERE,
    "BoltConnector": NOT_HERE,
    "RigidConnector": NOT_HERE,
    "Loads": NOT_HERE,
    "LinearLoad": NOT_HERE,
    "AngularLoad": NOT_HERE,
    "PointMassAuto": NOT_HERE,
    "PointMassManual": NOT_HERE,
    "DOFView": NOT_HERE,
    "ThermalLoads": tr("An Electronics Cooling study works out how the air cools the parts: use COOLING for its heat "
    "sources, fans and vents."),
    "Gravity": tr("Which way is down is in COOLING > Airflow Settings."),
    "AutoContacts": tr("Parts that touch pass heat freely in an Electronics Cooling study: there are no contacts to set."),
    "GenerateMesh": tr("An Electronics Cooling study makes its own grid when it solves (Airflow Settings: how fine)."),
    "Simplify": tr("Not for an Electronics Cooling study: it is solved as it is drawn. Leave small bodies out in Study Materials."),
    "SolveConfigurations": tr("Not for an Electronics Cooling study yet: solve one configuration at a time."),
}
for _one, _other in (("ManualContacts", "AutoContacts"), ("ContactManager", "AutoContacts"),
                     ("LocalMesh", "GenerateMesh"), ("ShowMesh", "GenerateMesh"),
                     ("ReplacePrimitives", "Simplify")):
    _REFUSED[_one] = _REFUSED[_other]
# which toolbar groups and browser rows these studies have (simulation_own.py)
GROUPS = ("sim_cooling", "simr_cooling")
NO_GROUPS = ("sim_constraints", "sim_loads", "sim_contacts", "simr_deformation")
NO_ROWS = ("sim_contacts", "sim_mesh")
COMMANDS = {name: FAMILIES[FAMILY] for name in ("Fission180_SimCooling", "Fission180_SimAirflow")}


def refuses(command):
    return _REFUSED.get(str(command).replace("Fission180_Sim", "", 1), "")


def refused_item(category, family, item=""):
    if category in ("constraint", "load") and family != FAMILY:
        return NOT_HERE if family != "thermal" else _REFUSED["ThermalLoads"]
    if category in ("mesh", "simplify"):
        return _REFUSED["GenerateMesh" if category == "mesh" else "Simplify"]
    return ""


def next_step(held=None, pushed=None, heated=None):
    if not pushed:
        return tr("Next: COOLING > Cooling, to click the chips that make heat.")
    return (
        tr("Go on with COOLING: a Fan or a Vent if the case has them, and Airflow Settings for the room. Then SOLVE finds the "
        "temperatures.")
    )


def no_rigid():
    return tr("Nothing moves in an Electronics Cooling study.")


def contact_note():
    return _REFUSED["AutoContacts"]


def no_adaptive(over_time=False):
    return tr("An Electronics Cooling study compares two grids by itself and says how sure it is.")


def uses_loads(opts):
    return False


def needs_holding(opts):
    return False


def has_heat():
    return True


def known_words(text):
    from .saved_words import known_words as known

    return known(text)


def material_problems(name, props):
    value = props.get("conductivity")
    if _number(value) and value > 0:
        return []
    from .simulation_studies_core import TYPE_IT

    return [tr("{material} has no thermal conductivity: {advice}", material=name, advice=TYPE_IT)]


def results_of():
    from .simulation_core import HEAT_RESULTS

    return tuple(row for row in HEAT_RESULTS if row[0] == "temperature")


def legend_of():
    return (("temperature", tr("Temperature"), (("temperature", tr("Temperature")),)),)


def default_result():
    return "temperature"


def headline(done):
    words = [str(w) for w in done.get("words") or []]
    if done.get("stale") and words and words[0] != OUT_OF_DATE:
        words = [OUT_OF_DATE, _before_change(words[0])] + words[1:]
    return state_of(dict(done.get("cooling") or {}, stale=done.get("stale"))), (words[0] if words else ""), words[1:]


def status_changed(session):
    """The results shown went out of date, or fresh again (undo): the legend's words and the results' window follow."""
    if session.kind != KIND:
        return
    from . import cooling_ui, simulation_results

    if (session.legend_info or {}).get("verdict"):
        session.legend_info["verdict"] = simulation_results.short_verdict(session.study, *session.targets, case=session.data.case)
    cooling_ui.follow(session)


def short_headline(done):
    cooling = done.get("cooling") or {}
    if done.get("stale") or cooling.get("stale"):
        return "none", STATES["stale"]
    state, parts = state_of(cooling), cooling.get("parts") or []
    if not heat_counted(cooling):
        return state, tr("Heat is missing: not to be trusted")
    if not trusted(cooling):
        return state, tr("Did not settle: only averages") if _moved(parts) and cooling.get("steady") == "moving" else tr("Did not settle: not to be trusted")
    over, closest = [p for p in parts if judged(cooling, p) == "over"], _closest(parts)
    rough = [p for p in parts if judged(cooling, p) == "rough"]
    if over:
        worst = min(over, key=lambda p: p["limit"] - peak(p))
        said = tr("{part} is too hot", part=worst["label"]) if len(over) == 1 else trn("{n} part is too hot", "{n} parts are too hot", len(over))
        said += min((_to_be_sure(cooling, p) for p in over), key=len)
    elif rough:
        said = tr("Not judged: use a finer grid") if not finest(cooling) and not any(p.get("why") for p in rough) else (
            tr("{part} is not judged", part=rough[0]["label"]) if len(rough) == 1 else trn("{n} part is not judged", "{n} parts are not judged", len(rough)))
    elif closest is None:
        said = tr("No limits given")
    else:
        near = [p for p in parts if judged(cooling, p) == "close"]
        if near and all(maybe(p) for p in near):
            said = tr("{part} may be over its limit", part=near[0]["label"]) if len(near) == 1 else trn("{n} part may be over its limit", "{n} parts may be over their limit", len(near))
        else:
            said = tr("{part} is close to its limit", part=closest["label"]) if state == "meets" else tr("All cool enough")
    return state, (tr("{verdict} (the air swings)", verdict=said) if swings(cooling) else said)


LIMITS = (
    tr("Steady airflow and heat: the state after a long time. Parts that touch pass heat freely (no paste, no gaps); a board "
    "is one even plate; a fan blows straight, without its swirl, and is taken as half open to heat radiation. The Fast grid is only a "
    "first look: use Normal for numbers. Parts beside narrow slots may really be warmer than shown, a part alone in a fan's air "
    "cooler, and fins in a fan's air with fewer than 4 cells between them can read 30 % too hot. When the air swings evenly, "
    "parts are judged by their highest value: that does not promise that it is right. "
    "\"May be off by\" counts what another grid changes; the real error can be larger. "
    "Results are a guide, not a guarantee: measure a real case before you rely on it.")
)


# -- the commands: classes only (this file is read when Fission 180 starts, the dialogs are not) ------------
def setup_commands(base):
    """{name: class} of this study's SETUP commands; `base` is simulation_ui._SetupCommand."""

    class CoolingCommand(base):
        TEXT = tr("Cooling")
        TIP = tr("Chips that make heat, fans, vents and the parts that must stay cool (Electronics Cooling study)")
        ICON = "sim_cooling"

        def run(self):
            from . import cooling_ui, simulation_ui

            study = simulation_ui.require_study()
            if study is not None:
                cooling_ui.open_cooling(study)

    class AirflowCommand(base):
        TEXT = tr("Airflow Settings")
        TIP = tr("The room temperature, which way is down, what the case stands on, how fine the grid is")
        ICON = "sim_airflow"

        def run(self):
            from . import cooling_ui, simulation_ui

            study = simulation_ui.require_study()
            if study is not None:
                cooling_ui.open_airflow(study)

    return {"Fission180_SimCooling": CoolingCommand, "Fission180_SimAirflow": AirflowCommand}


def results_commands(base):
    """{name: class} for the RESULTS tab; `base` is simulation_results_ui._ResultsCommand."""

    class CoolingResultsCommand(base):
        menu = tr("Cooling Results")
        tip = tr("Is every part cool enough, what fans and vents move, and the air on a cut or as lines")
        icon = "simr_cooling"

        def IsActive(self):
            from . import simulation_results_ui as shown

            session = shown.current()
            return session is not None and session.kind == KIND

        def run(self, session):
            if session.kind != KIND:
                from . import commands

                commands.tell(tr("Cooling Results: only for an Electronics Cooling study."))
                return
            from . import cooling_ui

            cooling_ui.open_results(session)

    return {"Fission180_SimResultsCooling": CoolingResultsCommand}
