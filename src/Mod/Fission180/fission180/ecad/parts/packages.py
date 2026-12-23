# SPDX-License-Identifier: LGPL-2.1-or-later
"""Footprints made from a package's sizes: one generator for each family, and the list of the packages Fission 180 brings.

    FAMILIES["soic"].make({"pins": 8}) -> model.Footprint      any size (the library editor's Package Generator)
    make("SOIC-8") -> model.Footprint                          one of NAMED, by its name

A family has its fields (label, unit, limits), its presets (the standard sizes) and make(). The footprint's origin is the
middle of the part, pin 1 is top left (or left, or top). `models` names the matching 3D shape, "fission:<family>?<values>",
which packages3d.py makes from the same values.

Everything here is Fission 180's own work. The sizes are those of the standards and data sheets named in each family's
`source`; the lands are worked out after IPC-7351B (draft.land), nothing is copied from another library."""

import math
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode

from .. import model as m
from .draft import Draft, around, land

LIBRARY = "Fission180"
MOST, NOMINAL, LEAST = "most", "nominal", "least"
DENSITIES = (NOMINAL, MOST, LEAST)

# IPC-7351B's fillets: {lead: {density: (toe, heel, side, courtyard)}}, mm
FILLETS = {
    "gull": {MOST: (0.55, 0.45, 0.05, 0.5), NOMINAL: (0.35, 0.35, 0.03, 0.25), LEAST: (0.15, 0.25, 0.01, 0.1)},
    "gull_fine": {MOST: (0.55, 0.45, 0.01, 0.5), NOMINAL: (0.35, 0.35, -0.02, 0.25), LEAST: (0.15, 0.25, -0.04, 0.1)},
    "chip": {MOST: (0.55, -0.05, 0.05, 0.5), NOMINAL: (0.35, -0.05, 0.0, 0.25), LEAST: (0.15, -0.05, -0.05, 0.1)},
    "chip_small": {MOST: (0.3, -0.05, 0.05, 0.2), NOMINAL: (0.2, -0.05, 0.0, 0.15), LEAST: (0.1, -0.05, -0.05, 0.1)},
}


@dataclass(frozen=True)
class Value:
    """One field of a family's panel. unit "mm", "" (a count) or "text"; choices: a drop-down."""

    key: str
    label: str
    default: object
    low: float = None
    high: float = None
    unit: str = "mm"
    choices: tuple = ()
    step: int = 1  # counts: a multiple of this


@dataclass
class Family:
    """`make(values, name)` gives the footprint; `presets`: {footprint name: values}."""

    name: str
    title: str
    fields: tuple
    draw: object
    source: str
    presets: dict = field(default_factory=dict)
    category: str = ""

    def values(self, given=None):
        """All values, the given ones checked. ValueError says in words what is wrong."""
        given = dict(given or {})
        out = {}
        for one in self.fields:
            value = given.pop(one.key, one.default)
            if one.choices:
                kind = type(one.default)
                value = kind(value)
                if value not in one.choices:
                    raise ValueError("%s: %s is not one of %s" % (one.label, value, ", ".join(str(c) for c in one.choices)))
            elif one.unit == "":
                if float(value) != int(float(value)):
                    raise ValueError("%s: a whole number is needed, not %s" % (one.label, value))
                value = int(float(value))
                if value % one.step:
                    raise ValueError("%s: %s is not a multiple of %d" % (one.label, value, one.step))
            elif one.unit == "mm":
                value = float(value)
            if one.low is not None and not one.choices and not one.low <= value <= one.high:
                raise ValueError("%s: %g is not between %g and %g %s" % (one.label, value, one.low, one.high, one.unit))
            out[one.key] = value
        if given:
            raise ValueError("%s has no value called %s" % (self.title, ", ".join(sorted(given))))
        return out

    def recipe(self, given=None):
        """The text that names the 3D shape: what differs from the defaults."""
        full = self.values(given)
        rest = {one.key: _short(full[one.key]) for one in self.fields if full[one.key] != one.default}
        return "fission:%s%s" % (self.name, "?" + urlencode(rest) if rest else "")

    def make(self, values=None, name=""):
        full = self.values(values)
        made = self.draw(full, name)
        made.library = LIBRARY
        if self.name in SOLID:
            made.models = [m.Model3D(path=self.recipe(full))]
        return made


FAMILIES = {}
NAMED = {}  # {footprint name: (family, values)}
SOLID = set()  # the families that have a 3D shape (all but marks on the board)


def _short(value):
    return ("%.6f" % value).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)


def family(name, title, fields, source, presets, category="", solid=True):
    """Puts a draw function on the list."""

    def put(draw):
        FAMILIES[name] = Family(name, title, tuple(fields), draw, source, presets, category)
        if solid:
            SOLID.add(name)
        for key, values in presets.items():
            NAMED[key] = (name, values)
        return draw

    return put


def read_recipe(text):
    """"fission:soic?pins=8" -> (Family, all its values)."""
    if not text.startswith("fission:"):
        raise ValueError("not a shape of Fission 180's: %s" % text)
    name, _sep, query = text[len("fission:"):].partition("?")
    if name not in FAMILIES:
        raise ValueError("Fission 180 has no package family %r" % name)
    return FAMILIES[name], FAMILIES[name].values(dict(parse_qsl(query)))


def make(name):
    """A new Footprint, one of NAMED."""
    kind, values = NAMED[name]
    return FAMILIES[kind].make(values, name)


def size_text(*sizes):
    return "x".join(_short(float(one)) for one in sizes) + "mm"


_DENSITY = Value("density", "Density", NOMINAL, unit="text", choices=DENSITIES)


# ================================================================================================ chips
CHIP_KINDS = {
    "resistor": ("R", "Resistor", False), "capacitor": ("C", "Capacitor", False), "inductor": ("L", "Inductor", False),
    "led": ("LED", "LED", True), "diode": ("D", "Diode", True), "fuse": ("Fuse", "Fuse", False),
}


def _chip_presets():
    """Sizes over the ends, wide, high and of the terminals, with tolerances that hold the usual makers' parts."""
    out = {}
    sizes = {  # code: length, +-, width, +-, terminal, +-
        "0201": (0.6, 0.03, 0.3, 0.03, 0.15, 0.05), "0402": (1.0, 0.05, 0.5, 0.05, 0.25, 0.1),
        "0603": (1.6, 0.1, 0.8, 0.1, 0.35, 0.15), "0805": (2.0, 0.15, 1.25, 0.15, 0.45, 0.2),
        "1206": (3.2, 0.2, 1.6, 0.15, 0.5, 0.25), "1210": (3.2, 0.2, 2.5, 0.2, 0.5, 0.25),
        "1812": (4.5, 0.2, 3.2, 0.2, 0.6, 0.25), "2010": (5.0, 0.2, 2.5, 0.2, 0.6, 0.25),
        "2512": (6.35, 0.2, 3.2, 0.2, 0.6, 0.25),
    }
    high = {
        "resistor": (0.23, 0.35, 0.45, 0.5, 0.55, 0.55, 0.55, 0.55, 0.55), "capacitor": (0.3, 0.5, 0.8, 1.25, 1.6, 2.0, 2.0, 2.0, 2.0),
        "inductor": (0.3, 0.5, 0.8, 1.25, 1.6, 2.0, 2.0, 2.0, 2.0), "led": (0.25, 0.4, 0.6, 0.8, 1.1, 1.1, 1.1, 1.1, 1.1),
        "diode": (0.25, 0.5, 0.8, 1.0, 1.0, 1.1, 1.1, 1.1, 1.1), "fuse": (0.3, 0.35, 0.5, 0.6, 0.6, 0.6, 0.6, 0.6, 0.6),
    }
    leave = {"led": ("1812", "2010", "2512"), "diode": ("0201", "1210", "1812", "2010", "2512"), "fuse": ("0201", "1210", "2010", "2512")}
    for kind, (prefix, _title, _polar) in CHIP_KINDS.items():
        for index, (code, (length, dl, width, dw, foot, df)) in enumerate(sizes.items()):
            if code not in leave.get(kind, ()):
                out["%s_%s" % (prefix, code)] = {
                    "type": kind, "length": length, "length_tol": dl, "width": width, "width_tol": dw,
                    "foot": foot, "foot_tol": df, "height": high[kind][index],
                }
    return out


def _two_ends(draft, given, width, name_a="1", name_b="2"):
    """Two lands left and right; gives (middle, long, wide)."""
    middle, long, wide = given
    draft.pad(name_a, -middle, 0, long, wide)
    draft.pad(name_b, middle, 0, long, wide)
    return middle + long / 2, max(wide, width) / 2


def _bracket(draft, end, half, to):
    """The polarity mark of a two-ended part: silk around land 1, open to the right."""
    out = 0.265
    draft.silk((to, -half - out), (-end - out, -half - out), (-end - out, half + out), (to, half + out))


@family(
    "chip", "Chip (R, C, L, LED)",
    (
        Value("type", "Component Type", "resistor", unit="text", choices=tuple(CHIP_KINDS)),
        Value("length", "Body Length (L)", 2.0, 0.2, 20), Value("length_tol", "L Tolerance", 0.15, 0, 1),
        Value("width", "Body Width (W)", 1.25, 0.1, 20), Value("width_tol", "W Tolerance", 0.15, 0, 1),
        Value("foot", "Terminal Length (T)", 0.45, 0.05, 5), Value("foot_tol", "T Tolerance", 0.2, 0, 1),
        Value("height", "Body Height (H)", 0.5, 0.1, 10), _DENSITY,
    ),
    "Chip sizes of IEC 60115-8 / EIA-481 with the terminals and tolerances usual in the makers' data sheets; IPC-7351B", _chip_presets(), "Passives",
)
def chip(v, name=""):
    prefix, title, polar = CHIP_KINDS[v["type"]]
    toe, heel, side, excess = FILLETS["chip" if v["length"] >= 1.6 else "chip_small"][v["density"]]
    sums = land(around(v["length"], v["length_tol"]), around(v["foot"], v["foot_tol"]), around(v["width"], v["width_tol"]), toe, heel, side)
    size = size_text(v["length"], v["width"])
    code = name.partition("_")[2]
    draft = Draft(name or "%s_%s" % (prefix, size), "%s, chip%s, %s (IPC-7351B, %s)" % (title, " " + code if code else "", size, v["density"]),
                  "%s chip smd %s" % (title.lower(), code), excess=excess)
    end, half = _two_ends(draft, sums, v["width"])
    long, wide = v["length"] / 2, v["width"] / 2
    draft.body(-long, -wide, long, wide, pin1=polar, silk=not polar)
    if polar:
        _bracket(draft, end, half, long)
    return draft.finish()


# ================================================================================================ LEDs with leads
@family(
    "led_round", "LED, round, leads",
    (
        Value("diameter", "Lens Diameter", 5.0, 1.5, 20), Value("rim", "Rim Diameter", 5.8, 1.5, 25),
        Value("height", "Height above the Board", 8.7, 1, 40), Value("pitch", "Lead Pitch", 2.54, 1, 20),
        Value("lead", "Lead Width", 0.5, 0.2, 2), Value("color", "Color", "red", unit="text", choices=("red", "green", "blue", "yellow", "white")),
    ),
    "The usual makers' drawings of T-1 (3 mm) and T-1 3/4 (5 mm) LEDs: leads 0.5 mm square, 2.54 mm apart; the rim's flat is on the cathode's side",
    {
        "LED_THT_5mm": {}, "LED_THT_3mm": {"diameter": 3.0, "rim": 3.8, "height": 5.3},
        "LED_THT_10mm": {"diameter": 10.0, "rim": 11.0, "height": 13.5},
    }, "Optoelectronics",
)
def led_round(v, name=""):
    draft = Draft(name or "LED_THT_%s" % size_text(v["diameter"]), "LED, %s round, leads %s apart, pad 1 is the cathode" % (size_text(v["diameter"]), size_text(v["pitch"])),
                  "led tht round", kind="through_hole")
    drill = tidy_drill(v["lead"] * 1.4142)
    half = v["pitch"] / 2
    size = min(drill + 0.9, v["pitch"] - 0.3)
    draft.pin(1, -half, 0, size, drill, first=True)
    draft.pin(2, half, 0, size, drill)
    rim, flat = v["rim"] / 2, v["diameter"] / 2  # the flat is as far out as the lens
    turn = math.degrees(math.acos(min(1.0, flat / rim)))
    draft.fab_arc(0, 0, rim, -180 + turn, 180 - turn)
    draft.fab((-flat, -rim * math.sin(math.radians(turn))), (-flat, rim * math.sin(math.radians(turn))), closed=False)
    draft.fab_circle(0, 0, v["diameter"] / 2)
    out = rim + 0.11
    turn = math.degrees(math.acos(min(1.0, (flat + 0.11) / out)))
    draft.silk_arc(0, 0, out, -180 + turn, 180 - turn)
    high = out * math.sin(math.radians(turn))
    draft.silk((-flat - 0.11, -high), (-flat - 0.11, high))
    draft.reach((-rim, -rim), (rim, rim), (half + size / 2, 0), (-half - size / 2, 0))
    draft.text_room = (v["diameter"], v["diameter"] / 2)
    draft.text_at = (0, -v["diameter"] / 4 - 0.3) if v["diameter"] >= 5 else (0, 0)
    return draft.finish()


def tidy_drill(lead_diagonal):
    """The hole for a lead (IPC-2222, level B: the lead's most + 0.2 mm), on a 0.05 mm step."""
    return round(math.ceil(round((lead_diagonal + 0.15) / 0.05, 3)) * 0.05, 3)


# ================================================================================================ pin headers
def _header_presets():
    out = {}
    for pitch, (thick, tail, up, square, drill, size) in {
        2.54: (2.54, 3.0, 6.0, 0.64, 1.0, 1.7), 2.0: (2.0, 2.8, 4.0, 0.5, 0.8, 1.35), 1.27: (2.0, 2.3, 3.0, 0.4, 0.65, 1.0),
    }.items():
        for rows in (1, 2):
            for pins in range(1 if rows == 1 else 2, 21 if pitch == 2.54 else 11):
                out["PinHeader_%dx%02d_%smm" % (rows, pins, _two(pitch))] = {
                    "rows": rows, "pins": pins * rows, "pitch": pitch, "wide": thick if rows == 1 or pitch > 1.5 else 3.4, "thick": thick if pitch > 1.5 else 1.5,
                    "tail": tail, "up": up, "square": square, "drill": drill, "pad": size,
                }
    for values in out.values():
        if values["rows"] == 2 and values["pitch"] > 1.5:
            values["wide"] = values["pitch"] * 2
    return out


def _two(value):
    return "%.2f" % value


@family(
    "header", "Pin Header",
    (
        Value("rows", "Rows", 1, unit="", choices=(1, 2)), Value("pins", "Number of Pins", 2, 1, 160, unit=""),
        Value("pitch", "Pitch", 2.54, 0.8, 10), Value("wide", "Body Width across the Rows", 2.54, 1, 20), Value("thick", "Body Height", 2.54, 0.5, 20),
        Value("tail", "Pin Length below the Body", 3.0, 1, 20), Value("up", "Pin Length above the Body", 6.0, 0, 40),
        Value("square", "Pin Width", 0.64, 0.2, 2), Value("drill", "Hole Diameter", 1.0, 0.3, 4), Value("pad", "Pad Diameter", 1.7, 0.5, 6),
    ),
    "Square-post headers on a 2.54 mm (0.1 inch), 2 mm and 1.27 mm grid as in the makers' data sheets: posts 0.64 / 0.5 / 0.4 mm square", _header_presets(), "Connectors",
)
def header(v, name=""):
    return _post_grid(v, name, "PinHeader", "Pin header")


def _post_grid(v, name, prefix, title):
    rows, pins, pitch = v["rows"], v["pins"], v["pitch"]
    if pins % rows:
        raise ValueError("Number of Pins: %d pins do not fill %d rows" % (pins, rows))
    each = pins // rows
    draft = Draft(name or "%s_%dx%02d_%smm" % (prefix, rows, each, _two(pitch)), "%s, %d x %d, %s mm pitch, straight" % (title, rows, each, _two(pitch)),
                  "%s connector %dx%02d tht" % (title.lower(), rows, each), kind="through_hole", excess=0.5)
    for number, x, y in post_places(rows, pins, pitch):
        draft.pin(number, x, y, v["pad"], v["drill"], first=number == 1)
    wide, long = v["wide"] / 2, each * pitch / 2
    draft.body(-wide, -long, wide, long)
    corner_x, corner_y = -max(wide, (rows - 1) * pitch / 2 + v["pad"] / 2), -max(long, (each - 1) * pitch / 2 + v["pad"] / 2)
    draft.mark(corner_x - 0.32, -(each - 1) * pitch / 2, 90)
    draft.reach((corner_x, corner_y))
    return draft.finish()


def post_places(rows, pins, pitch):
    """[(number, x, y)]: down the column; two rows: 1 left, 2 right, 3 left..."""
    each = pins // rows
    return [
        (row * rows + col + 1, (col - (rows - 1) / 2) * pitch, (row - (each - 1) / 2) * pitch)
        for row in range(each)
        for col in range(rows)
    ]
