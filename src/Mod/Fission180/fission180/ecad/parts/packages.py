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
from ..units import nm
from .draft import Draft, around, land
from ...i18n import tjoin, tr

LIBRARY = "Fission180"
MOST, NOMINAL, LEAST = "most", "nominal", "least"
DENSITIES = (tr("nominal", about="density of the pads on a board, IPC-7351B"), tr("most", about="density of the pads on a board, IPC-7351B"), tr("least", about="density of the pads on a board, IPC-7351B"))

# IPC-7351B's fillets: {lead: {density: (toe, heel, side, courtyard)}}, mm
FILLETS = {
    "gull": {MOST: (0.55, 0.45, 0.05, 0.5), NOMINAL: (0.35, 0.35, 0.03, 0.25), LEAST: (0.15, 0.25, 0.01, 0.1)},
    "gull_fine": {MOST: (0.55, 0.45, 0.01, 0.5), NOMINAL: (0.35, 0.35, -0.02, 0.25), LEAST: (0.15, 0.25, -0.04, 0.1)},
    "chip": {MOST: (0.55, -0.05, 0.05, 0.5), NOMINAL: (0.35, -0.05, 0.0, 0.25), LEAST: (0.15, -0.05, -0.05, 0.1)},
    "melf": {MOST: (0.6, 0.2, 0.1, 0.5), NOMINAL: (0.4, 0.1, 0.05, 0.25), LEAST: (0.2, 0.02, 0.01, 0.1)},
    # leads bent inwards under the body: here "toe" is the outer end (the bend), "heel" the lead's end under the body
    "inward": {MOST: (0.8, 0.25, 0.01, 0.5), NOMINAL: (0.5, 0.15, -0.05, 0.25), LEAST: (0.2, 0.07, -0.1, 0.1)},
    "flat": {MOST: (0.3, 0.2, 0.05, 0.4), NOMINAL: (0.2, 0.1, 0.0, 0.2), LEAST: (0.1, 0.0, -0.05, 0.1)},  # small flat-lead packages
    "no_lead": {MOST: (0.4, 0.0, -0.04, 0.5), NOMINAL: (0.3, 0.0, -0.04, 0.25), LEAST: (0.2, 0.0, -0.04, 0.1)},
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
                    raise ValueError(tr("{field}: {given} is not one of {choices}", field=one.label, given=value, choices=tjoin(", ", [str(c) for c in one.choices])))
                value = one.choices[one.choices.index(value)]  # (the one that knows its translation)
            elif one.unit == "":
                if float(value) != int(float(value)):
                    raise ValueError(tr("{field}: a whole number is needed, not {given}", field=one.label, given=value))
                value = int(float(value))
                if value % one.step:
                    raise ValueError(tr("{field}: {given} is not a multiple of {step}", field=one.label, given=value, step=one.step))
            elif one.unit == "mm":
                value = float(value)
            if one.low is not None and not one.choices and not one.low <= value <= one.high:
                raise ValueError(tr("{field}: {given} is not between {low} and {high} {unit}", field=one.label, given="%g" % value, low="%g" % one.low, high="%g" % one.high, unit=one.unit))
            out[one.key] = value
        if given:
            raise ValueError(tr("{package} has no value called {names}", package=self.title, names=", ".join(sorted(given))))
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
        raise ValueError(tr("not a shape of Fission 180's: {shape}", shape=text))
    name, _sep, query = text[len("fission:"):].partition("?")
    if name not in FAMILIES:
        raise ValueError(tr("Fission 180 has no package family {family}", family=repr(name)))
    return FAMILIES[name], FAMILIES[name].values(dict(parse_qsl(query)))


def make(name):
    """A new Footprint, one of NAMED."""
    kind, values = NAMED[name]
    return FAMILIES[kind].make(values, name)


def size_text(*sizes):
    return "x".join(_short(float(one)) for one in sizes) + "mm"


_DENSITY = Value("density", tr("Density", about="density of the pads on a board, IPC-7351B"), NOMINAL, unit="text", choices=DENSITIES)


# ================================================================================================ chips
CHIP_KINDS = {
    "resistor": ("R", tr("Resistor"), False), "capacitor": ("C", tr("Capacitor"), False), "inductor": ("L", tr("Inductor"), False),
    "led": ("LED", "LED", True), "diode": ("D", tr("Diode"), True), "fuse": ("Fuse", tr("Fuse"), False),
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
    "chip", tr("Chip (R, C, L, LED)"),
    (
        Value("type", tr("Component Type"), "resistor", unit="text", choices=(tr("resistor"), tr("capacitor"), tr("inductor"), "led", tr("diode"), tr("fuse"))),
        Value("length", tr("Body Length (L)"), 2.0, 0.2, 20), Value("length_tol", tr("L Tolerance"), 0.15, 0, 1),
        Value("width", tr("Body Width (W)"), 1.25, 0.1, 20), Value("width_tol", tr("W Tolerance"), 0.15, 0, 1),
        Value("foot", tr("Terminal Length (T)"), 0.45, 0.05, 5), Value("foot_tol", tr("T Tolerance"), 0.2, 0, 1),
        Value("height", tr("Body Height (H)"), 0.5, 0.1, 10), _DENSITY,
    ),
    tr("Chip sizes of IEC 60115-8 / EIA-481 with the terminals and tolerances usual in the makers' data sheets; IPC-7351B"), _chip_presets(), tr("Passives"),
)
def chip(v, name=""):
    prefix, title, polar = CHIP_KINDS[v["type"]]
    toe, heel, side, excess = FILLETS["chip" if v["length"] >= 1.6 else "chip_small"][v["density"]]
    sums = land(around(v["length"], v["length_tol"]), around(v["foot"], v["foot_tol"]), around(v["width"], v["width_tol"]), toe, heel, side)
    size = size_text(v["length"], v["width"])
    code = name.partition("_")[2]
    if code:
        words = tr("{part}, chip {code}, {size} (IPC-7351B, {density})", part=title, code=code, size=size, density=v["density"])
    else:
        words = tr("{part}, chip, {size} (IPC-7351B, {density})", part=title, size=size, density=v["density"])
    draft = Draft(name or "%s_%s" % (prefix, size), words,
                  "%s chip smd %s" % (title.lower(), code), excess=excess)  # no-tr
    end, half = _two_ends(draft, sums, v["width"])
    long, wide = v["length"] / 2, v["width"] / 2
    draft.body(-long, -wide, long, wide, pin1=polar, silk=not polar)
    if polar:
        _bracket(draft, end, half, long)
    return draft.finish()


# ================================================================================================ LEDs with leads
@family(
    "led_round", tr("LED, round, leads"),
    (
        Value("diameter", tr("Lens Diameter"), 5.0, 1.5, 20), Value("rim", tr("Rim Diameter"), 5.8, 1.5, 25),
        Value("height", tr("Height above the Board"), 8.7, 1, 40), Value("pitch", tr("Lead Pitch"), 2.54, 1, 20),
        Value("lead", tr("Lead Width"), 0.5, 0.2, 2), Value("color", tr("Color"), "red", unit="text", choices=(tr("red"), tr("green"), tr("blue"), tr("yellow"), tr("white"))),
    ),
    tr("The usual makers' drawings of T-1 (3 mm) and T-1 3/4 (5 mm) LEDs: leads 0.5 mm square, 2.54 mm apart; the rim's flat is on the cathode's side"),
    {
        "LED_THT_5mm": {}, "LED_THT_3mm": {"diameter": 3.0, "rim": 3.8, "height": 5.3},
        "LED_THT_10mm": {"diameter": 10.0, "rim": 11.0, "height": 13.5},
    }, tr("Optoelectronics"),
)
def led_round(v, name=""):
    draft = Draft(name or "LED_THT_%s" % size_text(v["diameter"]), tr("LED, {diameter} round, leads {pitch} apart, pad 1 is the cathode", diameter=size_text(v["diameter"]), pitch=size_text(v["pitch"])),
                  "led tht round", kind="through_hole")  # no-tr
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
    "header", tr("Pin Header"),
    (
        Value("rows", tr("Rows", about="rows of pins or pads"), 1, unit="", choices=(1, 2)), Value("pins", tr("Number of Pins"), 2, 1, 160, unit=""),
        Value("pitch", tr("Pitch", about="distance between two pins or pads"), 2.54, 0.8, 10), Value("wide", tr("Body Width across the Rows"), 2.54, 1, 20), Value("thick", tr("Body Height"), 2.54, 0.5, 20),
        Value("tail", tr("Pin Length below the Body"), 3.0, 1, 20), Value("up", tr("Pin Length above the Body"), 6.0, 0, 40),
        Value("square", tr("Pin Width"), 0.64, 0.2, 2), Value("drill", tr("Hole Diameter"), 1.0, 0.3, 4), Value("pad", tr("Pad Diameter"), 1.7, 0.5, 6),
    ),
    tr("Square-post headers on a 2.54 mm (0.1 inch), 2 mm and 1.27 mm grid as in the makers' data sheets: posts 0.64 / 0.5 / 0.4 mm square"), _header_presets(), tr("Connectors"),
)
def header(v, name=""):
    return _post_grid(v, name, "PinHeader", tr("Pin header"))


def _post_grid(v, name, prefix, title):
    rows, pins, pitch = v["rows"], v["pins"], v["pitch"]
    if pins % rows:
        raise ValueError(tr("Number of Pins: {pins} pins do not fill {rows} rows", pins=pins, rows=rows))
    each = pins // rows
    draft = Draft(name or "%s_%dx%02d_%smm" % (prefix, rows, each, _two(pitch)), tr("{part}, {rows} x {each}, {pitch} mm pitch, straight", part=title, rows=rows, each=each, pitch=_two(pitch)),
                  "%s connector %dx%02d tht" % (title.lower(), rows, each), kind="through_hole", excess=0.5)  # no-tr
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


# ================================================================================================ sockets
def _socket_presets():
    out = {}
    for pitch, (thick, tail, square, drill, size) in {2.54: (8.5, 3.0, 0.6, 1.0, 1.7), 2.0: (4.3, 2.8, 0.5, 0.8, 1.35), 1.27: (4.3, 2.3, 0.4, 0.65, 1.0)}.items():
        for rows in (1, 2):
            for pins in range(1 if rows == 1 else 2, 21 if pitch == 2.54 else 11):
                wide = pitch * rows if pitch > 1.5 else (1.8, 3.4)[rows - 1]
                out["PinSocket_%dx%02d_%smm" % (rows, pins, _two(pitch))] = {
                    "rows": rows, "pins": pins * rows, "pitch": pitch, "wide": wide, "thick": thick, "tail": tail, "square": square, "drill": drill, "pad": size,
                }
    return out


@family(
    "socket", tr("Pin Socket"),
    (
        Value("rows", tr("Rows", about="rows of pins or pads"), 1, unit="", choices=(1, 2)), Value("pins", tr("Number of Pins"), 2, 1, 160, unit=""),
        Value("pitch", tr("Pitch", about="distance between two pins or pads"), 2.54, 0.8, 10), Value("wide", tr("Body Width across the Rows"), 2.54, 1, 20), Value("thick", tr("Body Height"), 8.5, 0.5, 40),
        Value("tail", tr("Pin Length below the Body"), 3.0, 1, 20), Value("square", tr("Pin Width"), 0.6, 0.2, 2),
        Value("drill", tr("Hole Diameter"), 1.0, 0.3, 4), Value("pad", tr("Pad Diameter"), 1.7, 0.5, 6),
    ),
    tr("Female headers on a 2.54 mm (0.1 inch), 2 mm and 1.27 mm grid as in the makers' data sheets"), _socket_presets(), tr("Connectors"),
)
def socket(v, name=""):
    return _post_grid(v, name, "PinSocket", tr("Pin socket"))


# ================================================================================================ two-ended SMD
def _two_ended(v, name, prefix, title, kind, polar, words=""):
    """Lands, outline and marks of a part with one lead at each end. v: span, foot, lead (width) with _tol, length, width."""
    toe, heel, side, excess = FILLETS[kind][v["density"]]
    sums = land(around(v["span"], v["span_tol"]), around(v["foot"], v["foot_tol"]), around(v["lead"], v["lead_tol"]), toe, heel, side)
    size = size_text(v["length"], v["width"])
    draft = Draft(name or "%s_%s" % (prefix, size), tr("{part}, body {size}, {span} over the leads (IPC-7351B, {density})", part=title, size=size, span=_short(v["span"]) + "mm", density=v["density"]),
                  "%s smd %s" % (title.lower(), words), excess=excess)  # no-tr
    end, half = _two_ends(draft, sums, 0)
    long, wide = v["length"] / 2, v["width"] / 2
    draft.body(-long, -wide, long, wide, pin1=polar, silk=not polar)
    if polar:
        _bracket(draft, end, max(half, wide - 0.155), long)
    return draft.finish()


def _two_fields(length, width, height, span, foot, lead):
    """The fields of a two-ended part, their defaults (value, +-)."""
    return (
        Value("length", tr("Body Length"), length, 0.3, 50), Value("width", tr("Body Width"), width, 0.3, 50), Value("height", tr("Body Height"), height, 0.2, 30),
        Value("span", tr("Length over the Leads (L)"), span[0], 0.3, 60), Value("span_tol", tr("L Tolerance"), span[1], 0, 2),
        Value("foot", tr("Lead Foot Length (T)"), foot[0], 0.05, 10), Value("foot_tol", tr("T Tolerance"), foot[1], 0, 2),
        Value("lead", tr("Lead Width (W)"), lead[0], 0.05, 30), Value("lead_tol", tr("W Tolerance"), lead[1], 0, 2), _DENSITY,
    )


def _two_values(length, width, height, span, foot, lead):
    return {
        "length": length, "width": width, "height": height, "span": span[0], "span_tol": span[1], "foot": foot[0], "foot_tol": foot[1],
        "lead": lead[0], "lead_tol": lead[1],
    }


@family(
    "tantalum", tr("Molded Capacitor (Tantalum)"), _two_fields(3.2, 1.6, 1.6, (3.2, 0.2), (0.8, 0.3), (1.2, 0.1)),
    tr("EIA-535BAAC case sizes A to E: molded body, leads bent under it; IPC-7351B"), {
        "CP_Tantalum_A_3216-18": {},
        "CP_Tantalum_B_3528-21": _two_values(3.5, 2.8, 1.9, (3.5, 0.2), (0.8, 0.3), (2.2, 0.1)),
        "CP_Tantalum_C_6032-28": _two_values(6.0, 3.2, 2.5, (6.0, 0.3), (1.3, 0.3), (2.2, 0.1)),
        "CP_Tantalum_D_7343-31": _two_values(7.3, 4.3, 2.8, (7.3, 0.3), (1.3, 0.3), (2.4, 0.1)),
        "CP_Tantalum_E_7343-43": _two_values(7.3, 4.3, 4.0, (7.3, 0.3), (1.3, 0.3), (2.4, 0.1)),
    }, tr("Passives"),
)
def tantalum(v, name=""):
    return _two_ended(v, name, "CP_Tantalum", tr("Tantalum capacitor, molded, pad 1 is +"), "inward", True, tr("polarised capacitor"))


@family(
    "smx", tr("Diode SMA / SMB / SMC"), _two_fields(4.32, 2.67, 2.2, (5.1, 0.2), (1.14, 0.38), (1.45, 0.2)),
    "JEDEC DO-214 (AC = SMA, AA = SMB, AB = SMC); IPC-7351B", {
        "D_SMA": {},
        "D_SMB": _two_values(4.32, 3.62, 2.3, (5.4, 0.2), (1.14, 0.38), (2.08, 0.13)),
        "D_SMC": _two_values(6.85, 5.9, 2.4, (7.94, 0.2), (1.14, 0.38), (3.05, 0.15)),
    }, tr("Diodes"),
)
def smx(v, name=""):
    return _two_ended(v, name, "D_DO-214", tr("Diode, molded, leads under the body, pad 1 is the cathode"), "inward", True)


@family(
    "sod", tr("Diode SOD-123 / SOD-323"), _two_fields(2.7, 1.6, 1.15, (3.7, 0.15), (0.35, 0.1), (0.55, 0.1)),
    "JEITA SC-109 (SOD-123: JEDEC DO-219 kin), SC-76 (SOD-323), SC-79 (SOD-523); IPC-7351B", {
        "D_SOD-123": {},
        "D_SOD-323": _two_values(1.7, 1.25, 0.95, (2.5, 0.2), (0.3, 0.15), (0.32, 0.07)),
        "D_SOD-523": _two_values(1.2, 0.8, 0.6, (1.6, 0.1), (0.2, 0.05), (0.3, 0.05)),
    }, tr("Diodes"),
)
def sod(v, name=""):
    return _two_ended(v, name, "D_SOD", tr("Diode, small outline, pad 1 is the cathode"), "gull" if v["span"] > 2 else "flat", True)


@family(
    "melf", "MELF",
    (
        Value("type", tr("Component Type"), "resistor", unit="text", choices=(tr("resistor"), tr("diode"))),
        Value("length", tr("Body Length (L)"), 5.8, 1, 20), Value("length_tol", tr("L Tolerance"), 0.2, 0, 1),
        Value("diameter", tr("Diameter"), 2.2, 0.5, 10), Value("diameter_tol", tr("Diameter Tolerance"), 0.1, 0, 1),
        Value("foot", tr("Cap Length (T)"), 1.0, 0.1, 4), Value("foot_tol", tr("T Tolerance"), 0.25, 0, 1), _DENSITY,
    ),
    tr("EN 140401-803 sizes 0102, 0204, 0207 and JEDEC DO-213AA / AB; IPC-7351B"), {
        "R_MELF_0207": {},
        "R_MiniMELF_0204": {"length": 3.6, "length_tol": 0.1, "diameter": 1.4, "foot": 0.75, "foot_tol": 0.15},
        "R_MicroMELF_0102": {"length": 2.2, "length_tol": 0.1, "diameter": 1.1, "foot": 0.5, "foot_tol": 0.1},
        "D_MiniMELF": {"type": "diode", "length": 3.5, "length_tol": 0.2, "diameter": 1.5, "foot": 0.4, "foot_tol": 0.1},
        "D_MELF": {"type": "diode", "length": 5.0, "length_tol": 0.2, "diameter": 2.5, "diameter_tol": 0.15, "foot": 0.5, "foot_tol": 0.1},
    }, tr("Passives"),
)
def melf(v, name=""):
    toe, heel, side, excess = FILLETS["melf"][v["density"]]
    sums = land(around(v["length"], v["length_tol"]), around(v["foot"], v["foot_tol"]), around(v["diameter"], v["diameter_tol"]), toe, heel, side)
    prefix, title = ("R", tr("Resistor")) if v["type"] == "resistor" else ("D", tr("Diode, pad 1 is the cathode"))
    size = size_text(v["length"], v["diameter"])
    draft = Draft(name or "%s_MELF_%s" % (prefix, size), tr("{part}, MELF, {size} (IPC-7351B, {density})", part=title, size=size, density=v["density"]), "melf smd %s" % v["type"], excess=excess)  # no-tr
    end, half = _two_ends(draft, sums, v["diameter"])
    long, wide = v["length"] / 2, v["diameter"] / 2
    draft.body(-long, -wide, long, wide, pin1=prefix == "D", silk=prefix == "R")
    if prefix == "D":
        _bracket(draft, end, half, long)
    return draft.finish()


# ================================================================================================ gull wings
def dual_places(pins, pitch):
    """[(number, side, y)] of a package with two rows: 1 top left, down, then up on the right. side -1 left, 1 right."""
    each = pins // 2
    first = (each - 1) / 2 * pitch
    return [(k + 1, -1, -first + k * pitch) for k in range(each)] + [(each + k + 1, 1, first - k * pitch) for k in range(each)]


def quad_places(pins, pitch):
    """[(number, side, place along it)]: 1 at the top of the left side, counter-clockwise. side: 0 left, 1 bottom, 2 right, 3 top."""
    each = pins // 4
    first = (each - 1) / 2 * pitch
    return [
        (side * each + k + 1, side, (-first + k * pitch) if side < 2 else (first - k * pitch))
        for side in range(4)
        for k in range(each)
    ]


def _lead_sums(v, kind):
    toe, heel, side, excess = FILLETS[kind][v["density"]]
    return (*land(around(v["span"], v["span_tol"]), around(v["foot"], v["foot_tol"]), around(v["lead"], v["lead_tol"]), toe, heel, side), excess)


def _gull(pitch):
    return "gull" if pitch > 0.625 else "gull_fine"


def _exposed(draft, number, wide, long, vias=0, drill=0.2):
    """The thermal pad under a body, its paste as windows (about 60 % of the copper), `vias` x `vias` holes in it."""
    draft.pad(number, 0, 0, wide, long, layers=["F.Cu", "F.Mask"], corner=round(min(0.25, 0.1 / min(wide, long)), 4), zone_connect=2)
    columns, rows = max(1, round(wide / 1.3)), max(1, round(long / 1.3))
    step_x, step_y = wide / columns, long / rows
    for a in range(columns):
        for b in range(rows):
            draft.pad("", (a - (columns - 1) / 2) * step_x, (b - (rows - 1) / 2) * step_y, step_x * 0.775, step_y * 0.775, layers=["F.Paste"])
    for a in range(vias):
        for b in range(vias):
            step_x, step_y = (wide - 0.8) / max(1, vias - 1), (long - 0.8) / max(1, vias - 1)
            draft.thru(number, (a - (vias - 1) / 2) * step_x, (b - (vias - 1) / 2) * step_y, drill + 0.3, drill, zone_connect=2).layers = ["*.Cu"]


def _so_presets():
    out = {}

    def rows(prefix, lengths, width, height, pitch, span, foot, lead, style="%s-%d"):
        for pins, length in lengths.items():
            out[style % (prefix, pins)] = {
                "pins": pins, "pitch": pitch, "length": length, "width": width, "height": height, "span": span[0], "span_tol": span[1],
                "foot": foot[0], "foot_tol": foot[1], "lead": lead[0], "lead_tol": lead[1],
            }

    rows("SOIC", {8: 4.9, 14: 8.65, 16: 9.9}, 3.9, 1.75, 1.27, (6.0, 0.2), (0.835, 0.435), (0.41, 0.1))
    rows("SOIC", {16: 10.3, 18: 11.55, 20: 12.8, 24: 15.4, 28: 17.9}, 7.5, 2.65, 1.27, (10.3, 0.33), (0.835, 0.435), (0.41, 0.1), "%s-%dW")
    rows("SOIC", {8: 5.3}, 5.3, 2.1, 1.27, (7.9, 0.2), (0.65, 0.15), (0.42, 0.08), "%s-%d_5.3x5.3mm")
    rows("SSOP", {8: 3.0, 14: 6.2, 16: 6.2, 20: 7.2, 24: 8.2, 28: 10.2}, 5.3, 2.0, 0.65, (7.8, 0.4), (0.75, 0.2), (0.3, 0.08))
    rows("TSSOP", {8: 3.0, 14: 5.0, 16: 5.0, 20: 6.5, 24: 7.8, 28: 9.7}, 4.4, 1.2, 0.65, (6.4, 0.2), (0.6, 0.15), (0.245, 0.055))
    rows("MSOP", {8: 3.0}, 3.0, 1.1, 0.65, (4.9, 0.15), (0.6, 0.2), (0.3, 0.08))
    rows("MSOP", {10: 3.0}, 3.0, 1.1, 0.5, (4.9, 0.15), (0.6, 0.2), (0.22, 0.05))
    rows("QSOP", {16: 4.9, 20: 8.65, 24: 8.65, 28: 9.9}, 3.9, 1.75, 0.635, (6.0, 0.2), (0.65, 0.24), (0.25, 0.05))
    out["HSOP-8"] = dict(out["SOIC-8"], thermal_width=2.4, thermal_length=3.1)
    return out


def _dual_fields(*, pins=8, pitch=1.27, length=4.9, width=3.9, height=1.75, span=(6.0, 0.2), foot=(0.835, 0.435), lead=(0.41, 0.1)):
    return (
        Value("pins", tr("Number of Pins"), pins, 4, 100, unit="", step=2), Value("pitch", tr("Pitch (e)"), pitch, 0.3, 5),
        Value("length", tr("Body Length (D)"), length, 1, 60), Value("width", tr("Body Width (E1)"), width, 1, 40), Value("height", tr("Height (A)"), height, 0.3, 10),
        Value("span", tr("Width over the Leads (E)"), span[0], 1, 50), Value("span_tol", tr("E Tolerance"), span[1], 0, 2),
        Value("foot", tr("Lead Foot Length (L)"), foot[0], 0.05, 5), Value("foot_tol", tr("L Tolerance"), foot[1], 0, 2),
        Value("lead", tr("Lead Width (b)"), lead[0], 0.05, 5), Value("lead_tol", tr("b Tolerance"), lead[1], 0, 1),
    )


_THERMAL = (
    Value("thermal_width", tr("Thermal Pad Width"), 0.0, 0, 30), Value("thermal_length", tr("Thermal Pad Length"), 0.0, 0, 30),
    Value("thermal_vias", tr("Thermal Vias in a Row"), 0, 0, 10, unit=""),
)


def _keep_apart(wide, pitch, least=0.2):
    """A land never so wide that less than `least` is left to the next one."""
    return min(wide, max(pitch - least, pitch / 2))


@family(
    "soic", "SOIC / SOP / SSOP / TSSOP / MSOP", (*_dual_fields(), *_THERMAL, _DENSITY),
    tr("JEDEC MS-012 (SOIC 3.9 mm), MS-013 (SOIC 7.5 mm), MO-150 (SSOP), MO-153 (TSSOP), MO-187 (MSOP), MO-137 (QSOP); IPC-7351B"), _so_presets(), tr("ICs"),
)
def soic(v, name=""):
    middle, long, wide, excess = _lead_sums(v, _gull(v["pitch"]))
    wide = _keep_apart(wide, v["pitch"])
    size = size_text(v["width"], v["length"])
    draft = Draft(name or "SOP-%d_%s_P%smm" % (v["pins"], size, _short(v["pitch"])),
                  tr("Small outline package, {pins} pins, body {size}, pitch {pitch}mm, {span}mm over the leads (JEDEC outline, IPC-7351B {density})", pins=v["pins"], size=size, pitch=_short(v["pitch"]), span=_short(v["span"]), density=v["density"]),
                  "so soic sop smd gull wing", excess=excess)  # no-tr
    places = dual_places(v["pins"], v["pitch"])
    for number, side, y in places:
        draft.pad(number, side * middle, y, long, wide)
    if v["thermal_width"] and v["thermal_length"]:
        room = 2 * (middle - long / 2 - 0.2)
        _exposed(draft, v["pins"] + 1, min(v["thermal_width"], room), v["thermal_length"], v["thermal_vias"])
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    draft.mark(-middle - long / 4, places[0][2] - wide / 2 - 0.24)
    return draft.finish()


SOT23_ROWS = {3: ((1, -1, -1), (2, -1, 1), (3, 1, 0)), 5: ((1, -1, -1), (2, -1, 0), (3, -1, 1), (4, 1, 1), (5, 1, -1)),
              6: ((1, -1, -1), (2, -1, 0), (3, -1, 1), (4, 1, 1), (5, 1, 0), (6, 1, -1))}


@family(
    "sot23", "SOT-23 / SC-70",
    (Value("pins", tr("Number of Pins"), 3, unit="", choices=(3, 5, 6)), *_dual_fields(pitch=0.95, length=2.9, width=1.3, height=1.1, span=(2.4, 0.2), foot=(0.4, 0.15), lead=(0.42, 0.09))[1:], _DENSITY),
    "JEDEC TO-236 (SOT-23), MO-178 (SOT-23-5, -6), MO-203 / JEITA SC-70, SC-88 (SOT-323, -353, -363); IPC-7351B", {
        "SOT-23": {},
        "SOT-23-5": {"pins": 5, "width": 1.6, "height": 1.45, "span": 2.8, "foot": 0.45, "lead": 0.4, "lead_tol": 0.1},
        "SOT-23-6": {"pins": 6, "width": 1.6, "height": 1.45, "span": 2.8, "foot": 0.45, "lead": 0.4, "lead_tol": 0.1},
        "SOT-323_SC-70": {"pitch": 0.65, "length": 2.0, "width": 1.25, "height": 0.95, "span": 2.1, "foot": 0.33, "foot_tol": 0.13, "lead": 0.3, "lead_tol": 0.1},
        "SOT-353_SC-70-5": {"pins": 5, "pitch": 0.65, "length": 2.0, "width": 1.25, "height": 0.95, "span": 2.1, "foot": 0.33, "foot_tol": 0.13, "lead": 0.23, "lead_tol": 0.07},
        "SOT-363_SC-70-6": {"pins": 6, "pitch": 0.65, "length": 2.0, "width": 1.25, "height": 0.95, "span": 2.1, "foot": 0.33, "foot_tol": 0.13, "lead": 0.23, "lead_tol": 0.07},
    }, tr("Transistors"),
)
def sot23(v, name=""):
    middle, long, wide, excess = _lead_sums(v, "gull")
    pitch = v["pitch"]
    wide = _keep_apart(wide, pitch)
    draft = Draft(name or "SOT-%d_%s" % (v["pins"], size_text(v["width"], v["length"])),
                  tr("Small outline transistor package, {pins} pins, body {size}, pitch {pitch}mm (IPC-7351B {density})", pins=v["pins"], size=size_text(v["width"], v["length"]), pitch=_short(pitch), density=v["density"]),
                  "sot sot-23 smd", excess=excess)  # no-tr
    for number, side, row in SOT23_ROWS[v["pins"]]:
        draft.pad(number, side * middle, row * pitch, long, wide)
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2, bevel=0.3)
    draft.mark(-middle - long / 5, -pitch - wide / 2 - 0.24, size=0.36)
    return draft.finish()


@family(
    "sot223", "SOT-223",
    (*_dual_fields(pitch=2.3, length=6.5, width=3.5, height=1.7, span=(7.0, 0.3), foot=(0.95, 0.2), lead=(0.74, 0.1))[1:],
     Value("tab", tr("Tab Width"), 3.0, 0.5, 20), Value("tab_tol", tr("Tab Width Tolerance"), 0.1, 0, 1), Value("tab_pin", tr("Tab Pad Number"), 2, 1, 9, unit=""), _DENSITY),
    tr("JEDEC TO-261 AA (SOT-223): 3 leads and a tab; the tab's pad has the number of the pin it is joined with (2), or 4; IPC-7351B"),
    {"SOT-223": {}, "SOT-223-4": {"tab_pin": 4}}, tr("Transistors"),
)
def sot223(v, name=""):
    middle, long, wide, excess = _lead_sums(v, "gull")
    toe, heel, side, _yard = FILLETS["gull"][v["density"]]
    tab = land(around(v["span"], v["span_tol"]), around(v["foot"], v["foot_tol"]), around(v["tab"], v["tab_tol"]), toe, heel, side)[2]
    draft = Draft(name or "SOT-223_%s" % size_text(v["width"], v["length"]), tr("SOT-223, 3 leads and a tab (pad {tab}), body {size} (JEDEC TO-261 AA, IPC-7351B {density})", tab=v["tab_pin"], size=size_text(v["width"], v["length"]), density=v["density"]),
                  "sot-223 to-261 smd", excess=excess)  # no-tr
    for number, row in ((1, -1), (2, 0), (3, 1)):
        draft.pad(number, -middle, row * v["pitch"], long, wide)
    draft.pad(v["tab_pin"], middle, 0, long, tab)
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    draft.mark(-middle, -v["pitch"] - wide / 2 - 0.24)
    return draft.finish()


@family(
    "sot89", "SOT-89",
    (
        Value("length", tr("Body Length (D)"), 4.5, 2, 10), Value("width", tr("Body Width (E)"), 2.5, 1, 6), Value("height", tr("Height (A)"), 1.5, 0.5, 4),
        Value("span", tr("Width over the Leads (H)"), 4.1, 2, 10), Value("pitch", tr("Pitch (e)"), 1.5, 0.5, 4), Value("lead", tr("Lead Width (b)"), 0.45, 0.2, 2),
        Value("tab", tr("Tab Width"), 1.7, 0.5, 4), Value("foot", tr("Lead Length (L)"), 1.0, 0.3, 3),
    ),
    tr("JEDEC TO-243 AA (SOT-89): 3 leads on one side, the middle one goes on under the body as the tab"), {"SOT-89-3": {}}, tr("Transistors"),
)
def sot89(v, name=""):
    draft = Draft(name or "SOT-89_%s" % size_text(v["width"], v["length"]), tr("SOT-89, pin 2 is the tab, body {size} (JEDEC TO-243 AA)", size=size_text(v["width"], v["length"])), "sot-89 to-243 smd")  # no-tr
    left, right = -v["span"] / 2 - 0.35, v["span"] / 2 + 0.35
    long, wide = v["foot"] + 0.45, v["lead"] + 0.4
    for number, row in ((1, -1), (2, 0), (3, 1)):
        draft.pad(number, left + long / 2, row * v["pitch"], long, wide)
    start = left + long - 0.3  # (the tab's land joins the one of lead 2)
    draft.pad(2, (start + 0.3 + right) / 2 + 0.2, 0, right - start - 0.7, v["tab"] + 0.2)
    draft.pad(2, (start + right) / 2, 0, right - start, wide)
    top = v["span"] / 2 - v["width"]  # the body lies towards the tab
    draft.body(top, -v["length"] / 2, v["span"] / 2, v["length"] / 2, bevel=0.5)
    draft.mark(left + long / 2, -v["pitch"] - wide / 2 - 0.24)
    return draft.finish()


@family(
    "dpak", "DPAK / D2PAK (TO-252 / TO-263)",
    (
        Value("pins", tr("Leads (the middle one cut off)"), 2, unit="", choices=(2, 3, 5)), Value("pitch", tr("Pitch between the Leads"), 4.57, 0.5, 12),
        Value("width", tr("Body Width (E)"), 6.6, 3, 30), Value("length", tr("Body Length (D)"), 6.1, 3, 30), Value("height", tr("Height (A)"), 2.3, 1, 10),
        Value("span", tr("Length over the Leads (H)"), 9.95, 4, 40), Value("span_tol", tr("H Tolerance"), 0.45, 0, 2), Value("foot", tr("Lead Foot Length (L)"), 1.6, 0.3, 5), Value("foot_tol", tr("L Tolerance"), 0.2, 0, 1),
        Value("lead", tr("Lead Width (b)"), 0.77, 0.2, 3), Value("lead_tol", tr("b Tolerance"), 0.13, 0, 1),
        Value("tab_width", tr("Tab Width"), 5.33, 1, 30), Value("tab_length", tr("Tab Length"), 6.2, 1, 30), _DENSITY,
    ),
    tr("JEDEC TO-252 AA (DPAK) and TO-263 AB / BA (D2PAK): the tab is pin 2 (3 with five leads); IPC-7351B"), {
        "TO-252-2_DPAK": {},
        "TO-263-2_D2PAK": {"pitch": 5.08, "width": 10.2, "length": 9.0, "height": 4.5, "span": 15.24, "span_tol": 0.6, "foot": 2.3, "foot_tol": 0.5, "lead": 0.75, "lead_tol": 0.24, "tab_width": 10.0, "tab_length": 8.5},
        "TO-263-5_D2PAK": {"pins": 5, "pitch": 1.7, "width": 10.2, "length": 9.0, "height": 4.5, "span": 15.24, "span_tol": 0.6, "foot": 2.3, "foot_tol": 0.5, "lead": 0.8, "lead_tol": 0.15, "tab_width": 10.0, "tab_length": 8.5},
    }, tr("Transistors"),
)
def dpak(v, name=""):
    """Leads left, tab right; the middle is the middle of the whole length."""
    middle, long, wide, excess = _lead_sums(v, "gull")
    draft = Draft(name or "TO-%d_%s" % (v["pins"], size_text(v["length"], v["width"])), tr("Power package, {leads} leads and a tab, body {size} (JEDEC TO-252 / TO-263, IPC-7351B {density})", leads=v["pins"], size=size_text(v["length"], v["width"]), density=v["density"]),
                  "dpak d2pak to-252 to-263 smd power", excess=excess)  # no-tr
    for number, y in dpak_places(v):
        draft.pad(number, -middle, y, long, wide)
    end = middle + long / 2
    tab_long, tab_wide = end - v["span"] / 2 + v["tab_length"] + 0.1, v["tab_width"] + 0.5
    draft.pad(dpak_tab(v), end - tab_long / 2, 0, tab_long, tab_wide, layers=["F.Cu", "F.Mask"], corner=0.03, zone_connect=2)
    columns, rows = max(1, round(tab_long / 3)), max(1, round(tab_wide / 3))
    for a in range(columns):
        for b in range(rows):
            draft.pad("", end - tab_long / 2 + (a - (columns - 1) / 2) * tab_long / columns, (b - (rows - 1) / 2) * tab_wide / rows, tab_long / columns * 0.8, tab_wide / rows * 0.8, layers=["F.Paste"])
    right = v["span"] / 2 - dpak_lip(v)
    draft.body(right - v["length"], -v["width"] / 2, right, v["width"] / 2)
    draft.mark(-middle, dpak_places(v)[0][1] - wide / 2 - 0.24)
    return draft.finish()


def dpak_places(v):
    pins, pitch = v["pins"], v["pitch"]
    if pins == 2:
        return [(1, -pitch / 2), (3, pitch / 2)]
    return [(k + 1, (k - (pins - 1) / 2) * pitch) for k in range(pins)]


def dpak_tab(v):
    return 3 if v["pins"] == 5 else 2


def dpak_lip(v):
    """How far the tab stands out of the body."""
    return 1.0 if v["span"] < 12 else 1.4


# ================================================================================================ four sides
def _quad_presets():
    out = {}
    lead = {0.8: (0.37, 0.07), 0.65: (0.3, 0.08), 0.5: (0.22, 0.05), 0.4: (0.18, 0.05)}
    for pins, body, pitch in ((32, 7, 0.8), (32, 5, 0.5), (44, 10, 0.8), (48, 7, 0.5), (52, 10, 0.65), (64, 10, 0.5), (64, 14, 0.8), (80, 12, 0.5), (100, 14, 0.5), (128, 14, 0.4), (144, 20, 0.5), (176, 24, 0.5)):
        for prefix, height in (("LQFP", 1.6), ("TQFP", 1.2)):
            if prefix == "TQFP" and pins > 128:
                continue
            out["%s-%d_%dx%dmm_P%smm" % (prefix, pins, body, body, _short(pitch))] = {
                "pins": pins, "pitch": pitch, "length": float(body), "width": float(body), "height": height, "span": body + 2.0, "lead": lead[pitch][0], "lead_tol": lead[pitch][1],
            }
    return out


def _quad_fields(pins, pitch, body, height, foot, lead):
    return (
        Value("pins", tr("Number of Pins"), pins, 8, 400, unit="", step=4), Value("pitch", tr("Pitch (e)"), pitch, 0.3, 3),
        Value("length", tr("Body Length (D)"), body, 2, 60), Value("width", tr("Body Width (E)"), body, 2, 60), Value("height", tr("Height (A)"), height, 0.2, 10),
        Value("foot", tr("Lead Foot Length (L)"), foot[0], 0.05, 3), Value("foot_tol", tr("L Tolerance"), foot[1], 0, 1),
        Value("lead", tr("Lead Width (b)"), lead[0], 0.05, 2), Value("lead_tol", tr("b Tolerance"), lead[1], 0, 1),
    )


def _quad(draft, v, across, along, long, wide):
    """The lands of a package with leads on four sides; across, along: how far the left / right and the bottom / top ones are out."""
    for number, side, place in quad_places(v["pins"], v["pitch"]):
        x, y = {0: (-across, place), 1: (place, along), 2: (across, place), 3: (place, -along)}[side]
        flat = side in (0, 2)
        draft.pad(number, x, y, long if flat else wide, wide if flat else long)


@family(
    "qfp", "QFP / LQFP / TQFP",
    (*_quad_fields(32, 0.8, 7.0, 1.6, (0.6, 0.15), (0.37, 0.07)), Value("span", tr("Size over the Leads (HD)"), 9.0, 3, 70), Value("span_tol", tr("HD Tolerance"), 0.2, 0, 1), *_THERMAL, _DENSITY),
    "JEDEC MS-026 (LQFP, TQFP); IPC-7351B", _quad_presets(), tr("ICs"),
)
def qfp(v, name=""):
    middle, long, wide, excess = _lead_sums(v, _gull(v["pitch"]))
    wide = _keep_apart(wide, v["pitch"])
    size = size_text(v["width"], v["length"])
    draft = Draft(name or "QFP-%d_%s_P%smm" % (v["pins"], size, _short(v["pitch"])), tr("Quad flat package, {pins} pins, body {size}, pitch {pitch}mm, height {height}mm (JEDEC MS-026, IPC-7351B {density})", pins=v["pins"], size=size, pitch=_short(v["pitch"]), height=_short(v["height"]), density=v["density"]),
                  "qfp lqfp tqfp smd", excess=excess)  # no-tr
    _quad(draft, v, middle, middle + (v["length"] - v["width"]) / 2, long, wide)
    if v["thermal_width"] and v["thermal_length"]:
        room = 2 * (middle - long / 2 - 0.2)
        _exposed(draft, v["pins"] + 1, min(room, v["thermal_width"]), min(room, v["thermal_length"]), v["thermal_vias"])
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    first = quad_places(v["pins"], v["pitch"])[0][2]
    draft.mark(-middle - long / 5, first - wide / 2 - 0.24)
    return draft.finish()


def _qfn_presets():
    out = {}
    lead = {0.8: (0.3, 0.05), 0.65: (0.3, 0.05), 0.5: (0.24, 0.06), 0.4: (0.2, 0.05)}
    for pins, body, pitch, pad in (
        (16, 3, 0.5, 1.7), (16, 4, 0.65, 2.1), (20, 4, 0.5, 2.5), (24, 4, 0.5, 2.6), (28, 5, 0.5, 3.35), (32, 5, 0.5, 3.45), (40, 6, 0.5, 4.6),
        (48, 7, 0.5, 5.45), (48, 6, 0.4, 4.4), (56, 7, 0.4, 3.2), (56, 8, 0.5, 5.6), (64, 9, 0.5, 7.15),
    ):
        out["QFN-%d_%dx%dmm_P%smm" % (pins, body, body, _short(pitch))] = {
            "pins": pins, "pitch": pitch, "length": float(body), "width": float(body), "lead": lead[pitch][0], "lead_tol": lead[pitch][1],
            "thermal_width": pad, "thermal_length": pad, "foot": 0.35 if body == 3 else 0.4, "foot_tol": 0.05 if body == 3 else 0.1,
        }
    return out


@family(
    "qfn", "QFN",
    (*_quad_fields(32, 0.5, 5.0, 0.9, (0.4, 0.1), (0.24, 0.06)), Value("body_tol", tr("Body Tolerance"), 0.1, 0, 0.5), *_THERMAL, _DENSITY),
    tr("JEDEC MO-220 (QFN), the thermal pad as in the usual makers' drawings; IPC-7351B"), _qfn_presets(), tr("ICs"),
)
def qfn(v, name=""):
    toe, heel, side, excess = FILLETS["no_lead"][v["density"]]
    across, long, wide = land(around(v["width"], v["body_tol"]), around(v["foot"], v["foot_tol"]), around(v["lead"], v["lead_tol"]), toe, heel, side)
    along = across + (v["length"] - v["width"]) / 2
    wide = _keep_apart(wide, v["pitch"])
    size = size_text(v["width"], v["length"])
    if v["thermal_width"]:
        words = tr("Quad flat package without leads, {pins} pins, body {size}, pitch {pitch}mm, thermal pad {pad} (JEDEC MO-220, IPC-7351B {density})", pins=v["pins"], size=size, pitch=_short(v["pitch"]), pad=size_text(v["thermal_width"], v["thermal_length"]), density=v["density"])
    else:
        words = tr("Quad flat package without leads, {pins} pins, body {size}, pitch {pitch}mm, thermal pad none (JEDEC MO-220, IPC-7351B {density})", pins=v["pins"], size=size, pitch=_short(v["pitch"]), density=v["density"])
    draft = Draft(name or "QFN-%d_%s_P%smm" % (v["pins"], size, _short(v["pitch"])), words, "qfn smd no lead", excess=excess)  # no-tr
    _quad(draft, v, across, along, long, wide)
    if v["thermal_width"] and v["thermal_length"]:
        _exposed(draft, v["pins"] + 1, min(v["thermal_width"], 2 * (across - long / 2 - 0.2)), min(v["thermal_length"], 2 * (along - long / 2 - 0.2)), v["thermal_vias"])
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    draft.mark(-across - long / 2 - 0.24, quad_places(v["pins"], v["pitch"])[0][2], 90, size=0.4)
    return draft.finish()


@family(
    "dfn", "DFN / SON",
    (
        Value("pins", tr("Number of Pins"), 8, 2, 60, unit="", step=2), Value("pitch", tr("Pitch (e)"), 0.5, 0.3, 3),
        Value("length", tr("Body Length (D)"), 2.0, 1, 30), Value("width", tr("Body Width (E)"), 2.0, 1, 30), Value("height", tr("Height (A)"), 0.75, 0.2, 5),
        Value("foot", tr("Terminal Length (L)"), 0.3, 0.1, 3), Value("foot_tol", tr("L Tolerance"), 0.1, 0, 1), Value("lead", tr("Terminal Width (b)"), 0.25, 0.1, 2), Value("lead_tol", tr("b Tolerance"), 0.05, 0, 1),
        Value("body_tol", tr("Body Tolerance"), 0.1, 0, 0.5), *_THERMAL, _DENSITY,
    ),
    tr("JEDEC MO-229 (DFN), the thermal pad as in the usual makers' drawings; IPC-7351B"), {
        "DFN-8_2x2mm_P0.5mm": {"foot_tol": 0.05, "thermal_width": 0.8, "thermal_length": 1.5},
        "DFN-6_2x2mm_P0.65mm": {"pins": 6, "pitch": 0.65, "lead": 0.3, "foot_tol": 0.05, "thermal_width": 0.9, "thermal_length": 1.5},
        "DFN-8_3x3mm_P0.65mm": {"pitch": 0.65, "length": 3.0, "width": 3.0, "lead": 0.3, "foot": 0.4, "thermal_width": 1.5, "thermal_length": 2.3},
        "DFN-10_3x3mm_P0.5mm": {"pins": 10, "length": 3.0, "width": 3.0, "foot": 0.4, "thermal_width": 1.6, "thermal_length": 2.4},
        "DFN-8_4x4mm_P0.8mm": {"pitch": 0.8, "length": 4.0, "width": 4.0, "lead": 0.3, "foot": 0.4, "thermal_width": 2.3, "thermal_length": 3.0},
        "SON-8_5x6mm_P1.27mm": {"pitch": 1.27, "length": 5.0, "width": 6.0, "lead": 0.42, "lead_tol": 0.08, "foot": 0.6, "foot_tol": 0.1, "thermal_width": 3.4, "thermal_length": 4.0},
    }, tr("ICs"),
)
def dfn(v, name=""):
    toe, heel, side, excess = FILLETS["no_lead"][v["density"]]
    middle, long, wide = land(around(v["width"], v["body_tol"]), around(v["foot"], v["foot_tol"]), around(v["lead"], v["lead_tol"]), toe, heel, side)
    wide = _keep_apart(wide, v["pitch"])
    size = size_text(v["width"], v["length"])
    draft = Draft(name or "DFN-%d_%s_P%smm" % (v["pins"], size, _short(v["pitch"])), tr("Dual flat package without leads, {pins} pins, body {size}, pitch {pitch}mm (JEDEC MO-229, IPC-7351B {density})", pins=v["pins"], size=size, pitch=_short(v["pitch"]), density=v["density"]),
                  "dfn son smd no lead", excess=excess)  # no-tr
    places = dual_places(v["pins"], v["pitch"])
    for number, side, y in places:
        draft.pad(number, side * middle, y, long, wide)
    if v["thermal_width"] and v["thermal_length"]:
        _exposed(draft, v["pins"] + 1, min(v["thermal_width"], 2 * (middle - long / 2 - 0.2)), v["thermal_length"], v["thermal_vias"])
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    draft.mark(-middle - long / 2 - 0.24, places[0][2], 90, size=0.4)
    return draft.finish()


# ================================================================================================ balls
ROW_LETTERS = "ABCDEFGHJKLMNPRTUVWY"  # (JEDEC: without I, O, Q, S, X, Z)
BALL_LANDS = ((0.75, 0.55), (0.6, 0.45), (0.5, 0.4), (0.45, 0.35), (0.4, 0.3), (0.3, 0.25), (0.25, 0.2), (0.2, 0.17), (0.15, 0.13))  # IPC-7351B, table 14-3


def ball_land(ball):
    for size, pad in BALL_LANDS:
        if ball >= size - 0.01:
            return pad if ball < 0.76 else ball * 0.73
    return ball * 0.85


def row_name(index):
    """0 -> A ... 19 -> Y, 20 -> AA."""
    more, letter = divmod(index, len(ROW_LETTERS))
    return (ROW_LETTERS[more - 1] if more else "") + ROW_LETTERS[letter]


def ball_places(v):
    """[(name, x, y)], the rows down, the columns to the right; the inner rows left out."""
    out = []
    columns, rows, pitch, ring = v["columns"], v["rows"], v["pitch"], v["rings"]
    for b in range(rows):
        for a in range(columns):
            if ring and min(a, b, columns - 1 - a, rows - 1 - b) >= ring:
                continue
            out.append(("%s%d" % (row_name(b), a + 1), (a - (columns - 1) / 2) * pitch, (b - (rows - 1) / 2) * pitch))
    return out


@family(
    "bga", "BGA",
    (
        Value("columns", tr("Columns"), 8, 2, 50, unit=""), Value("rows", tr("Rows"), 8, 2, 50, unit=""), Value("pitch", tr("Pitch (e)"), 0.8, 0.3, 2),
        Value("ball", tr("Ball Diameter (b)"), 0.4, 0.1, 1), Value("length", tr("Body Length (D)"), 7.0, 1, 60), Value("width", tr("Body Width (E)"), 7.0, 1, 60),
        Value("height", tr("Height (A)"), 1.2, 0.3, 5), Value("rings", tr("Rows of Balls at the Edge (0: all)"), 0, 0, 20, unit=""),
    ),
    tr("JEDEC MO-216 / MS-034 ball grids; lands after IPC-7351B's table for collapsing balls, solder mask not on them"), {
        "BGA-64_8x8_7x7mm_P0.8mm": {},
        "BGA-100_10x10_11x11mm_P1.0mm": {"columns": 10, "rows": 10, "pitch": 1.0, "ball": 0.5, "length": 11.0, "width": 11.0, "height": 1.4},
        "BGA-144_12x12_7x7mm_P0.5mm": {"columns": 12, "rows": 12, "pitch": 0.5, "ball": 0.3, "height": 1.0},
        "BGA-256_16x16_17x17mm_P1.0mm": {"columns": 16, "rows": 16, "pitch": 1.0, "ball": 0.5, "length": 17.0, "width": 17.0, "height": 1.7},
        "BGA-324_18x18_15x15mm_P0.8mm": {"columns": 18, "rows": 18, "pitch": 0.8, "ball": 0.45, "length": 15.0, "width": 15.0, "height": 1.5},
    }, tr("ICs"),
)
def bga(v, name=""):
    places = ball_places(v)
    size = size_text(v["width"], v["length"])
    draft = Draft(name or "BGA-%d_%dx%d_%s_P%smm" % (len(places), v["columns"], v["rows"], size, _short(v["pitch"])),
                  tr("Ball grid array, {count} balls of {ball}mm, {columns} x {rows}, body {size}, pitch {pitch}mm (IPC-7351B)", count=len(places), ball=_short(v["ball"]), columns=v["columns"], rows=v["rows"], size=size, pitch=_short(v["pitch"])), "bga smd", excess=1.0 if v["pitch"] > 0.65 else 0.5)  # no-tr
    if (v["columns"] - 1) * v["pitch"] + v["ball"] > v["width"] or (v["rows"] - 1) * v["pitch"] + v["ball"] > v["length"]:
        raise ValueError(tr("The balls do not fit under the body: {columns} x {rows} at {pitch} mm", columns=v["columns"], rows=v["rows"], pitch="%g" % v["pitch"]))
    pad = ball_land(v["ball"])
    for number, x, y in places:
        draft.pad(number, x, y, pad, pad, shape="circle")
    draft.body(-v["width"] / 2, -v["length"] / 2, v["width"] / 2, v["length"] / 2)
    draft.mark(-v["width"] / 2 - 0.3, -v["length"] / 2 + 0.5, 90)
    return draft.finish()


# ================================================================================================ through-hole ICs
def _dip_presets():
    out = {}
    for pins, length in {4: 4.8, 6: 7.1, 8: 9.6, 14: 19.05, 16: 19.3, 18: 22.9, 20: 26.2, 24: 31.8, 28: 34.7}.items():
        out["DIP-%d" % pins] = {"pins": pins, "length": length}
    for pins, length in {24: 31.8, 28: 37.1, 32: 41.9, 40: 52.3}.items():
        out["DIP-%d_W15.24mm" % pins] = {"pins": pins, "length": length, "row": 15.24, "width": 13.8, "height": 4.8}
    return out


@family(
    "dip", "DIP",
    (
        Value("pins", tr("Number of Pins"), 8, 2, 100, unit="", step=2), Value("pitch", tr("Pitch (e)"), 2.54, 1, 5), Value("row", tr("Row Spacing (eA)"), 7.62, 3, 40),
        Value("length", tr("Body Length (D)"), 9.6, 2, 100), Value("width", tr("Body Width (E1)"), 6.35, 2, 40), Value("height", tr("Height (A)"), 4.3, 1, 20),
        Value("lead", tr("Lead Width (b)"), 0.46, 0.2, 2), Value("drill", tr("Hole Diameter"), 0.8, 0.3, 3), Value("pad", tr("Pad Diameter"), 1.6, 0.5, 6),
    ),
    tr("JEDEC MS-001 (row spacing 7.62 mm) and MS-011 (15.24 mm)"), _dip_presets(), tr("ICs"),
)
def dip(v, name=""):
    draft = Draft(name or "DIP-%d_%s_W%smm" % (v["pins"], size_text(v["width"], v["length"]), _short(v["row"])), tr("Dual in-line package, {pins} pins, rows {row}mm apart, pitch {pitch}mm (JEDEC MS-001 / MS-011)", pins=v["pins"], row=_short(v["row"]), pitch=_short(v["pitch"])),
                  "dip dil pdip tht", kind="through_hole", excess=0.5)  # no-tr
    places = dual_places(v["pins"], v["pitch"])
    for number, side, y in places:
        draft.pin(number, side * v["row"] / 2, y, v["pad"], v["drill"], first=number == 1)
    wide, long = v["width"] / 2, v["length"] / 2
    draft.body(-wide, -long, wide, long, silk=False)
    inner = min(wide, v["row"] / 2 - v["pad"] / 2 - SILK_ROOM)
    top = long + 0.11
    draft.silk((-1.0, -top), (-inner, -top), (-inner, top), (inner, top), (inner, -top), (1.0, -top))
    draft.silk_arc(0, -top, 1.0, 180, 360)
    draft.mark(-v["row"] / 2 - v["pad"] / 2 - 0.3, places[0][2], 90)
    return draft.finish()


SILK_ROOM = 0.27  # from a pad to a silk line's middle


# ================================================================================================ through-hole transistors
@family(
    "to92", "TO-92",
    (
        Value("pitch", tr("Lead Pitch on the Board"), 1.27, 1, 6), Value("diameter", tr("Body Diameter"), 4.8, 2, 12), Value("depth", tr("Body Depth (flat to round)"), 3.7, 1, 12),
        Value("height", tr("Body Height"), 4.8, 2, 15), Value("lift", tr("Height above the Board"), 2.0, 0, 20), Value("lead", tr("Lead Width"), 0.46, 0.2, 2), Value("drill", tr("Hole Diameter"), 0.75, 0.3, 3),
    ),
    tr("JEDEC TO-226 AA (TO-92): pin 1 left, seen on the flat side"), {"TO-92_Inline": {}, "TO-92_Inline_Wide": {"pitch": 2.54, "lift": 3.0, "drill": 0.8}}, tr("Transistors"),
)
def to92(v, name=""):
    draft = Draft(name or "TO-92_P%smm" % _short(v["pitch"]), tr("TO-92, three leads in a line, {pitch}mm apart (JEDEC TO-226 AA)", pitch=_short(v["pitch"])), "to-92 to-226 tht transistor", kind="through_hole")  # no-tr
    pitch, radius, flat = v["pitch"], v["diameter"] / 2, v["depth"] - v["diameter"] / 2
    wide = min(pitch - 0.22, 1.6)
    for number in (1, 2, 3):
        draft.pin(number, (number - 2) * pitch, 0, wide, v["drill"], first=number == 1, high=max(wide, 1.5))
    turn = math.degrees(math.asin(flat / radius))
    half = math.sqrt(radius * radius - flat * flat)
    # (seen from above with pin 1 left the flat side is towards the person, y down)
    draft.fab_arc(0, 0, radius, -turn, 180 + turn)
    draft.fab((-half, flat), (half, flat), closed=False)
    draft.silk_arc(0, 0, radius + 0.11, -turn, 180 + turn)
    draft.silk((-half - 0.05, flat + 0.11), (half + 0.05, flat + 0.11))
    draft.reach((-radius, -radius), (radius, flat))
    draft.text_at, draft.text_room = (0, -1.55), (2.5, 1.2)
    return draft.finish()


@family(
    "to220", "TO-220",
    (
        Value("pins", tr("Number of Pins"), 3, unit="", choices=(2, 3, 5)), Value("pitch", tr("Pitch (e)"), 2.54, 1, 6), Value("width", tr("Body Width (E)"), 10.0, 5, 30), Value("depth", tr("Body Depth (A)"), 4.5, 2, 10),
        Value("back", tr("Tab's Back to the Leads"), 2.6, 0, 8), Value("height", tr("Body Height"), 15.2, 5, 40), Value("lift", tr("Height above the Board"), 3.8, 0, 20),
        Value("lead", tr("Lead Width (b)"), 0.8, 0.3, 3), Value("drill", tr("Hole Diameter"), 1.1, 0.5, 4), Value("pad", tr("Pad Width"), 1.9, 0.8, 6),
    ),
    tr("JEDEC TO-220 AB, standing: pin 1 left, seen on the front, the metal tab behind"), {
        "TO-220-3_Vertical": {}, "TO-220-2_Vertical": {"pins": 2, "pitch": 5.08},
    }, tr("Transistors"),
)
def to220(v, name=""):
    draft = Draft(name or "TO-220-%d_P%smm" % (v["pins"], _short(v["pitch"])), tr("TO-220, {leads} leads {pitch}mm apart, standing, the tab behind (JEDEC TO-220 AB)", leads=v["pins"], pitch=_short(v["pitch"])), "to-220 tht power transistor regulator", kind="through_hole")  # no-tr
    first = (v["pins"] - 1) / 2 * v["pitch"]
    for k in range(v["pins"]):
        draft.pin(k + 1, k * v["pitch"] - first, 0, v["pad"], v["drill"], first=not k, high=v["pad"] + 0.1 if v["pitch"] < 2 else 2.0)
    wide, back, front = v["width"] / 2, -v["back"], v["depth"] - v["back"]
    draft.body(-wide, back, wide, front, pin1=False)
    draft.fab((-wide, back + 1.27), (wide, back + 1.27), closed=False)
    draft.silk((-wide - 0.11, back + 1.27), (wide + 0.11, back + 1.27))
    draft.mark(-first, front + 0.75, 180)
    draft.text_at, draft.text_room = (0, back + 0.64), (4, 1.2)
    return draft.finish()


# ================================================================================================ capacitors with leads, axial parts, discs
def round_drill(lead):
    """The hole for a round lead: 0.25 mm (at least) more, up to the next 0.1 mm."""
    return round(math.ceil(round((lead + 0.25) * 10, 3)) / 10, 2)


def _can_presets():
    return {
        "CP_Radial_D%smm_P%smm" % (_short(float(d)), _two(p)): {"diameter": float(d), "pitch": p, "lead": lead, "height": high}
        for d, p, lead, high in ((4, 1.5, 0.45, 7.0), (5, 2.0, 0.5, 11.0), (6.3, 2.5, 0.5, 11.0), (8, 3.5, 0.6, 11.5), (10, 5.0, 0.6, 12.5), (12.5, 5.0, 0.6, 20.0), (16, 7.5, 0.8, 25.0), (18, 7.5, 0.8, 35.5))
    }


@family(
    "can_radial", tr("Electrolytic Capacitor, radial"),
    (
        Value("diameter", tr("Diameter (D)"), 5.0, 2, 60), Value("height", tr("Height (L)"), 11.0, 2, 120), Value("pitch", tr("Lead Pitch (F)"), 2.0, 1, 30), Value("lead", tr("Lead Diameter (d)"), 0.5, 0.3, 3),
    ),
    tr("The usual sizes of radial aluminium electrolytic capacitors (IEC 60384-4; the makers' tables of D, F and d)"), _can_presets(), tr("Passives"),
)
def can_radial(v, name=""):
    size = "D%smm_P%smm" % (_short(v["diameter"]), _two(v["pitch"]))
    draft = Draft(name or "CP_Radial_" + size, tr("Electrolytic capacitor, radial, diameter {diameter}mm, leads {pitch}mm apart, height {height}mm, pad 1 is +", diameter=_short(v["diameter"]), pitch=_short(v["pitch"]), height=_short(v["height"])),
                  "polarised capacitor electrolytic radial tht", kind="through_hole")  # no-tr
    drill = round_drill(v["lead"])
    pad = min(drill * 2, v["pitch"] - 0.3)
    half, radius = v["pitch"] / 2, v["diameter"] / 2
    draft.pin(1, -half, 0, pad, drill, first=True)
    draft.pin(2, half, 0, pad, drill)
    draft.fab_circle(0, 0, radius)
    draft.silk_arc(0, 0, radius + 0.12)
    # the + beside the can, up to the left
    x, y = -(radius + 0.12) * 0.7071 - 0.55, -(radius + 0.12) * 0.7071 - 0.35
    arm = 0.35
    draft.silk((x - arm, y), (x + arm, y))
    draft.silk((x, y - arm), (x, y + arm))
    draft.reach((-half - pad / 2, 0), (half + pad / 2, 0))
    draft.yard_circle(0, 0, max(radius, half + pad / 2) + 0.25)
    draft.text_at, draft.text_room = (0, 0), (v["diameter"] * 0.8, v["diameter"] * 0.3)
    return draft.finish()


@family(
    "can_smd", tr("Electrolytic Capacitor, SMD"),
    (
        Value("diameter", tr("Diameter (D)"), 6.3, 2, 30), Value("height", tr("Height (L)"), 5.8, 2, 40), Value("base", tr("Base Width (A, B)"), 6.6, 2, 32),
        Value("lead", tr("Lead Width (W)"), 0.65, 0.2, 3), Value("gap", tr("Gap between the Pads"), 1.8, 0.3, 20), Value("pad_length", tr("Pad Length"), 3.2, 0.5, 10), Value("pad_width", tr("Pad Width"), 1.6, 0.5, 5),
    ),
    tr("SMD aluminium electrolytic cans; the lands are those the makers' data sheets ask for (gap, length, width by diameter)"), {
        "CP_Elec_4x5.4mm": {"diameter": 4.0, "height": 5.4, "base": 4.3, "gap": 1.0, "pad_length": 2.5},
        "CP_Elec_5x5.4mm": {"diameter": 5.0, "height": 5.4, "base": 5.3, "gap": 1.5, "pad_length": 2.8},
        "CP_Elec_6.3x5.4mm": {"height": 5.4}, "CP_Elec_6.3x7.7mm": {"height": 7.7},
        "CP_Elec_8x10.2mm": {"diameter": 8.0, "height": 10.2, "base": 8.3, "lead": 0.9, "gap": 3.1, "pad_length": 4.0, "pad_width": 2.0},
        "CP_Elec_10x10.2mm": {"diameter": 10.0, "height": 10.2, "base": 10.3, "lead": 0.9, "gap": 4.6, "pad_length": 4.1, "pad_width": 2.0},
    }, tr("Passives"),
)
def can_smd(v, name=""):
    draft = Draft(name or "CP_Elec_%s" % size_text(v["diameter"], v["height"]), tr("Electrolytic capacitor, SMD can, diameter {diameter}mm, height {height}mm, pad 1 is +", diameter=_short(v["diameter"]), height=_short(v["height"])), "polarised capacitor electrolytic smd")  # no-tr
    middle = (v["gap"] + v["pad_length"]) / 2
    draft.pad(1, -middle, 0, v["pad_length"], v["pad_width"])
    draft.pad(2, middle, 0, v["pad_length"], v["pad_width"])
    half = v["base"] / 2
    cut = can_cut(v)
    outline = [(-half + cut, -half), (half, -half), (half, half), (-half + cut, half), (-half, half - cut), (-half, -half + cut)]
    draft.fab(*outline)
    draft.fab_circle(0, 0, v["diameter"] / 2)
    out = 0.11
    wide = [(x + math.copysign(out, x) if abs(x) == half else x - 0.05, y + math.copysign(out, y) if abs(y) == half else y) for x, y in outline]
    draft.silk(*wide, closed=True)
    draft.reach((-half, -half), (half, half))
    x, y, arm = -half - 0.6, -v["pad_width"] / 2 - 0.9, 0.35
    draft.silk((x - arm, y), (x + arm, y))
    draft.silk((x, y - arm), (x, y + arm))
    draft.text_room = (v["diameter"], 1.8)
    return draft.finish()


def can_cut(v):
    """The bevel of an SMD can's base at its + side."""
    return min(1.0, v["base"] / 6)


@family(
    "axial", tr("Axial Part (R, D, L)"),
    (
        Value("type", tr("Component Type"), "resistor", unit="text", choices=(tr("resistor"), tr("diode"), tr("inductor"))),
        Value("length", tr("Body Length"), 6.3, 1, 60), Value("diameter", tr("Body Diameter"), 2.5, 0.5, 30), Value("pitch", tr("Lead Pitch on the Board"), 10.16, 2, 80), Value("lead", tr("Lead Diameter"), 0.6, 0.3, 3),
    ),
    tr("IEC 60115 sizes 0204, 0207, 0309, 0414 (DIN 44052) and JEDEC DO-35, DO-41, DO-201 AD"), {
        "R_Axial_0204_P7.62mm": {"length": 3.6, "diameter": 1.6, "pitch": 7.62, "lead": 0.5},
        "R_Axial_0207_P7.62mm": {"pitch": 7.62}, "R_Axial_0207_P10.16mm": {},
        "R_Axial_0309_P12.70mm": {"length": 9.0, "diameter": 3.2, "pitch": 12.7, "lead": 0.6},
        "R_Axial_0414_P15.24mm": {"length": 11.9, "diameter": 4.5, "pitch": 15.24, "lead": 0.8},
        "D_DO-35_P7.62mm": {"type": "diode", "length": 4.0, "diameter": 2.0, "pitch": 7.62, "lead": 0.5},
        "D_DO-41_P10.16mm": {"type": "diode", "length": 5.2, "diameter": 2.7, "pitch": 10.16, "lead": 0.8},
        "D_DO-201AD_P15.24mm": {"type": "diode", "length": 9.5, "diameter": 5.3, "pitch": 15.24, "lead": 1.25},
        "L_Axial_7.0x3.0mm_P10.16mm": {"type": "inductor", "length": 7.0, "diameter": 3.0, "lead": 0.6},
    }, tr("Passives"),
)
def axial(v, name=""):
    prefix, title = {"resistor": ("R", tr("Resistor")), "diode": ("D", tr("Diode, pad 1 is the cathode")), "inductor": ("L", tr("Inductor"))}[v["type"]]
    if v["pitch"] < v["length"] + 0.5:
        raise ValueError(tr("Lead Pitch on the Board: {pitch} mm is too little for a body of {length} mm", pitch="%g" % v["pitch"], length="%g" % v["length"]))
    draft = Draft(name or "%s_Axial_%s_P%smm" % (prefix, size_text(v["length"], v["diameter"]), _two(v["pitch"])), tr("{part}, axial leads, body {size}, holes {pitch}mm apart, lying", part=title, size=size_text(v["length"], v["diameter"]), pitch=_short(v["pitch"])),
                  "%s axial tht" % v["type"], kind="through_hole")  # no-tr
    drill = round_drill(v["lead"])
    half, long, wide = v["pitch"] / 2, v["length"] / 2, v["diameter"] / 2
    polar = v["type"] == "diode"
    draft.pin(1, -half, 0, drill * 2, drill, first=polar)
    draft.pin(2, half, 0, drill * 2, drill)
    draft.body(-long, -wide, long, wide, pin1=False)
    draft.fab((-half, 0), (-long, 0), closed=False)
    draft.fab((long, 0), (half, 0), closed=False)
    draft.silk((-half, 0), (-long - 0.11, 0))
    draft.silk((long + 0.11, 0), (half, 0))
    if polar:
        for place in (0.12, 0.17):
            x = -long + v["length"] * place
            draft.fab((x, -wide), (x, wide), closed=False)
            draft.silk((x, -wide - 0.11), (x, wide + 0.11))
    return draft.finish()


@family(
    "disc", tr("Disc or Box Capacitor, radial"),
    (
        Value("style", tr("Shape"), "disc", unit="text", choices=(tr("disc"), tr("box"))), Value("length", tr("Diameter or Length"), 5.0, 1, 60), Value("width", tr("Thickness"), 2.5, 0.5, 40),
        Value("height", tr("Height"), 5.5, 1, 60), Value("pitch", tr("Lead Pitch"), 5.0, 1, 60), Value("lead", tr("Lead Diameter"), 0.5, 0.3, 2),
    ),
    tr("The usual sizes of radial ceramic discs / multilayer drops and of film capacitors in a box (makers' tables, IEC 60384)"), {
        "C_Disc_D3.0mm_P2.50mm": {"length": 3.0, "width": 2.0, "height": 3.5, "pitch": 2.5}, "C_Disc_D5.0mm_P2.50mm": {"pitch": 2.5}, "C_Disc_D5.0mm_P5.00mm": {},
        "C_Disc_D7.5mm_P5.00mm": {"length": 7.5, "height": 8.0}, "C_Box_7.2x2.5mm_P5.00mm": {"style": "box", "length": 7.2, "height": 6.5},
        "C_Box_13x5mm_P10.00mm": {"style": "box", "length": 13.0, "width": 5.0, "height": 11.0, "pitch": 10.0, "lead": 0.6},
        "C_Box_18x6mm_P15.00mm": {"style": "box", "length": 18.0, "width": 6.0, "height": 12.0, "pitch": 15.0, "lead": 0.8},
    }, tr("Passives"),
)
def disc(v, name=""):
    draft = Draft(name or "C_%s_%s_P%smm" % (v["style"].title(), size_text(v["length"], v["width"]), _two(v["pitch"])), tr("Capacitor, {shape}, {size}, leads {pitch}mm apart", shape=v["style"], size=size_text(v["length"], v["width"]), pitch=_short(v["pitch"])),
                  "capacitor %s radial tht" % v["style"], kind="through_hole")  # no-tr
    drill = round_drill(v["lead"])
    pad = min(drill * 2, v["pitch"] - 0.3)
    draft.pin(1, -v["pitch"] / 2, 0, pad, drill)
    draft.pin(2, v["pitch"] / 2, 0, pad, drill)
    draft.body(-v["length"] / 2, -v["width"] / 2, v["length"] / 2, v["width"] / 2, pin1=False)
    return draft.finish()


# ================================================================================================ crystals
@family(
    "crystal_can", tr("Crystal HC-49"),
    (
        Value("length", tr("Body Length"), 11.05, 3, 30), Value("width", tr("Body Width"), 4.65, 1, 20), Value("height", tr("Height"), 13.46, 1, 30), Value("pitch", tr("Lead Pitch"), 4.88, 1, 20), Value("lead", tr("Lead Diameter"), 0.43, 0.2, 2),
    ),
    tr("IEC 60122-3 / EIA HC-49/U and the low HC-49/US"), {"Crystal_HC-49U_Vertical": {}, "Crystal_HC-49US_Vertical": {"height": 3.5}}, tr("Crystals"),
)
def crystal_can(v, name=""):
    draft = Draft(name or "Crystal_Can_%s" % size_text(v["length"], v["width"]), tr("Crystal, metal can {size}, height {height}mm, leads {pitch}mm apart (HC-49)", size=size_text(v["length"], v["width"]), height=_short(v["height"]), pitch=_short(v["pitch"])), "crystal quartz hc-49 tht", kind="through_hole")  # no-tr
    for number, x in ((1, -v["pitch"] / 2), (2, v["pitch"] / 2)):
        draft.pin(number, x, 0, 1.5, 0.8)
    half, radius = v["length"] / 2 - v["width"] / 2, v["width"] / 2
    draft.fab((-half, -radius), (half, -radius), closed=False)
    draft.fab((half, radius), (-half, radius), closed=False)
    draft.fab_arc(half, 0, radius, -90, 90)
    draft.fab_arc(-half, 0, radius, 90, 270)
    out = radius + 0.11
    draft.silk((-half, -out), (half, -out))
    draft.silk((half, out), (-half, out))
    draft.silk_arc(half, 0, out, -90, 90)
    draft.silk_arc(-half, 0, out, 90, 270)
    draft.reach((-half - radius, -radius), (half + radius, radius))
    draft.text_room = (v["length"] - 2, v["width"])
    return draft.finish()


def crystal_places(v):
    """[(number, x, y)]: two ends, or four corners counter-clockwise from the lower left, as the crystal makers number them."""
    x, y = v["pad_x"], v["pad_y"]
    return [(1, -x, 0), (2, x, 0)] if v["pins"] == 2 else [(1, -x, y), (2, x, y), (3, x, -y), (4, -x, -y)]


@family(
    "crystal_smd", tr("Crystal / Oscillator, SMD"),
    (
        Value("pins", tr("Number of Pads"), 4, unit="", choices=(2, 4)), Value("length", tr("Body Length"), 3.2, 1, 20), Value("width", tr("Body Width"), 2.5, 0.8, 15), Value("height", tr("Height"), 0.8, 0.2, 5),
        Value("pad_length", tr("Pad Length"), 1.4, 0.3, 8), Value("pad_width", tr("Pad Width"), 1.2, 0.3, 8), Value("pad_x", tr("Pads' Middles from the Middle, along"), 1.1, 0.3, 10), Value("pad_y", tr("Pads' Middles from the Middle, across"), 0.85, 0, 8),
    ),
    tr("Ceramic crystal packages 2016, 2520, 3225, 5032; the lands are those the makers' data sheets ask for. Four pads: 1 and 3 are the crystal, 2 and 4 the lid"), {
        "Crystal_SMD_3225-4Pin": {},
        "Crystal_SMD_2520-4Pin": {"length": 2.5, "width": 2.0, "height": 0.6, "pad_length": 1.2, "pad_width": 1.0, "pad_x": 0.875, "pad_y": 0.7},
        "Crystal_SMD_2016-4Pin": {"length": 2.0, "width": 1.6, "height": 0.5, "pad_length": 0.9, "pad_width": 0.8, "pad_x": 0.7, "pad_y": 0.55},
        "Crystal_SMD_5032-4Pin": {"length": 5.0, "width": 3.2, "height": 1.1, "pad_length": 1.6, "pad_width": 1.3, "pad_x": 1.65, "pad_y": 1.0},
        "Crystal_SMD_5032-2Pin": {"pins": 2, "length": 5.0, "width": 3.2, "height": 1.1, "pad_length": 2.0, "pad_width": 2.4, "pad_x": 1.85},
        "Crystal_SMD_3215-2Pin": {"pins": 2, "length": 3.2, "width": 1.5, "height": 0.8, "pad_length": 1.0, "pad_width": 1.8, "pad_x": 1.25},
    }, tr("Crystals"),
)
def crystal_smd(v, name=""):
    size = size_text(v["length"], v["width"])
    draft = Draft(name or "Crystal_SMD_%s_%dPin" % (size, v["pins"]), tr("Crystal, SMD, {size}, {pads} pads", size=size, pads=v["pins"]), "crystal quartz oscillator smd")  # no-tr
    for number, x, y in crystal_places(v):
        draft.pad(number, x, y, v["pad_length"], v["pad_width"])
    long, wide = v["length"] / 2, v["width"] / 2
    draft.body(-long, -wide, long, wide, pin1=False, silk=False)
    end = v["pad_x"] + v["pad_length"] / 2 + SILK_ROOM
    low = (v["pad_y"] if v["pins"] == 4 else 0) + v["pad_width"] / 2 + SILK_ROOM
    low = max(low, wide + 0.11)
    draft.silk((-end, -low), (-end, low), (end, low))  # (an L at pad 1)
    return draft.finish()


# ================================================================================================ marks and holes
@family(
    "test_point", tr("Test Point, SMD"), (Value("diameter", tr("Diameter"), 1.5, 0.3, 10),), tr("A round land; IPC-7351B asks for at least 1.0 mm for a probe"),
    {"TestPoint_D1.0mm": {"diameter": 1.0}, "TestPoint_D1.5mm": {}, "TestPoint_D2.0mm": {"diameter": 2.0}}, tr("Marks"), solid=False,
)
def test_point(v, name=""):
    draft = Draft(name or "TestPoint_D%smm" % _short(v["diameter"]), tr("Test point, SMD, diameter {diameter}mm", diameter=_short(v["diameter"])), "test point probe")  # no-tr
    draft.pad(1, 0, 0, v["diameter"], v["diameter"], shape="circle", layers=["F.Cu", "F.Mask"])
    draft.silk_arc(0, 0, v["diameter"] / 2 + 0.3)
    draft.yard_circle(0, 0, v["diameter"] / 2 + 0.45)
    made = draft.finish()
    made.in_positions = made.in_bom = False
    return made


@family(
    "test_point_hole", tr("Test Point, hole"), (Value("drill", tr("Hole Diameter"), 1.0, 0.2, 5), Value("pad", tr("Pad Diameter"), 2.0, 0.4, 10)), tr("A plated hole for a probe or a wire"),
    {"TestPoint_THT_D2.0mm_Drill1.0mm": {}}, tr("Marks"), solid=False,
)
def test_point_hole(v, name=""):
    draft = Draft(name or "TestPoint_THT_D%smm_Drill%smm" % (_short(v["pad"]), _short(v["drill"])), tr("Test point, plated hole {diameter}mm", diameter=_short(v["drill"])), "test point wire", kind="through_hole")  # no-tr
    _ring(v)
    draft.thru(1, 0, 0, v["pad"], v["drill"])
    draft.silk_arc(0, 0, v["pad"] / 2 + 0.3)
    draft.yard_circle(0, 0, v["pad"] / 2 + 0.45)
    made = draft.finish()
    made.in_positions = made.in_bom = False
    return made


def _ring(v):
    if v["pad"] < v["drill"] + 0.1:
        raise ValueError(tr("Pad Diameter: {pad} mm leaves no copper around a hole of {hole} mm", pad="%g" % v["pad"], hole="%g" % v["drill"]))


HOLES = {"M2": (2.2, 4.0), "M2.5": (2.7, 5.0), "M3": (3.2, 6.0), "M4": (4.3, 8.0)}  # ISO 273 close fit, ISO 7380 / 4762 heads with some room


@family(
    "mounting_hole", tr("Mounting Hole"), (Value("drill", tr("Hole Diameter"), 3.2, 0.5, 20), Value("head", tr("Screw Head Diameter"), 6.0, 0.5, 40), Value("plated", tr("Plated, with a Pad"), "no", unit="text", choices=(tr("no"), tr("yes")))),
    tr("ISO 273 clearance holes (close fit) for M2 to M4; the courtyard holds the screw's head or a washer"), {
        "MountingHole_%s_%smm%s" % (screw, _short(drill), "_Pad" if plated == "yes" else ""): {"drill": drill, "head": head, "plated": plated}
        for screw, (drill, head) in HOLES.items()
        for plated in ("no", "yes")
    }, tr("Marks"), solid=False,
)
def mounting_hole(v, name=""):
    plated = v["plated"] == "yes"
    if v["head"] < v["drill"] + 0.3:
        raise ValueError(tr("Screw Head Diameter: {head} mm is too small for a hole of {hole} mm", head="%g" % v["head"], hole="%g" % v["drill"]))
    words = tr("Mounting hole, {diameter}mm, plated, with a pad", diameter=_short(v["drill"])) if plated else tr("Mounting hole, {diameter}mm, not plated", diameter=_short(v["drill"]))
    draft = Draft(name or "MountingHole_%smm%s" % (_short(v["drill"]), "_Pad" if plated else ""), words, "mounting hole screw", kind="")  # no-tr
    if plated:
        draft.thru(1, 0, 0, v["head"], v["drill"], zone_connect=2)
    else:
        draft.hole(0, 0, v["drill"])
        draft.made.graphics.append(m.Graphic(kind="circle", points=[(0, 0), (nm(v["head"] / 2), 0)], width=nm(0.15), layer="Cmts.User"))
    draft.yard_circle(0, 0, v["head"] / 2 + 0.25)
    made = draft.finish()
    made.in_positions = made.in_bom = False
    return made


@family(
    "fiducial", tr("Fiducial"), (Value("copper", tr("Copper Diameter"), 1.0, 0.3, 5), Value("mask", tr("Mask Opening Diameter"), 2.0, 0.5, 10)), tr("IPC-7351B: 1.0 mm of copper in a free ring of twice that size"),
    {"Fiducial_1.0mm_Mask2.0mm": {}, "Fiducial_0.5mm_Mask1.0mm": {"copper": 0.5, "mask": 1.0}}, tr("Marks"), solid=False,
)
def fiducial(v, name=""):
    if v["mask"] < v["copper"]:
        raise ValueError(tr("Mask Opening Diameter: it is smaller than the copper"))
    draft = Draft(name or "Fiducial_%smm_Mask%smm" % (_short(v["copper"]), _short(v["mask"])), tr("Fiducial mark for the placing machine, copper {copper}mm, mask open {opening}mm", copper=_short(v["copper"]), opening=_short(v["mask"])), "fiducial mark")  # no-tr
    margin = (v["mask"] - v["copper"]) / 2
    draft.pad("", 0, 0, v["copper"], v["copper"], shape="circle", layers=["F.Cu", "F.Mask"], mask_margin=nm(margin), clearance=nm(margin), purpose="fiducial_glob")
    draft.yard_circle(0, 0, v["mask"] / 2 + 0.25)
    made = draft.finish()
    made.in_positions = made.in_bom = False
    return made


# ================================================================================================ connectors
def line_places(pins, pitch):
    """[(number, x)] of a row from left to right."""
    return [(k + 1, (k - (pins - 1) / 2) * pitch) for k in range(pins)]


@family(
    "terminal_block", tr("Screw Terminal"),
    (
        Value("pins", tr("Number of Poles"), 2, 1, 40, unit=""), Value("pitch", tr("Pitch", about="distance between two pins or pads"), 5.08, 2, 20), Value("depth", tr("Body Depth"), 9.8, 3, 40), Value("front", tr("Pins to the Wire Side"), 4.6, 1, 30),
        Value("height", tr("Body Height"), 10.3, 3, 40), Value("lead", tr("Pin Width"), 0.9, 0.3, 3), Value("drill", tr("Hole Diameter"), 1.3, 0.5, 4), Value("pad", tr("Pad Diameter"), 2.6, 1, 8),
    ),
    tr("Screw clamp terminals, 5.08 mm: Phoenix Contact MKDS 1,5 (drawing 1715721: depth 9.8, pins 4.6 from the wire side, holes 1.3); the wires come from below (y+)"), {
        "TerminalBlock_1x%02d_P5.08mm" % pins: {"pins": pins} for pins in range(2, 13)
    }, tr("Connectors"),
)
def terminal_block(v, name=""):
    draft = Draft(name or "TerminalBlock_1x%02d_P%smm" % (v["pins"], _short(v["pitch"])), tr("Screw terminal block, {poles} poles, pitch {pitch}mm, depth {depth}mm", poles=v["pins"], pitch=_short(v["pitch"]), depth=_short(v["depth"])), "screw terminal block connector tht", kind="through_hole", excess=0.5)  # no-tr
    places = line_places(v["pins"], v["pitch"])
    for number, x in places:
        draft.pin(number, x, 0, v["pad"], v["drill"], first=number == 1)
    half, front = v["pins"] * v["pitch"] / 2, v["front"]
    back = front - v["depth"]
    draft.body(-half, back, half, front, pin1=False)
    for _number, x in places:
        draft.fab_circle(x, 0, v["pitch"] * 0.33)
    draft.silk((-half - 0.11, front - 1.0), (half + 0.11, front - 1.0))
    draft.mark(places[0][1], back - 0.4)
    draft.text_at, draft.text_room = (0, back + 1.4), (6, 1.6)
    return draft.finish()


def _jst_presets():
    out = {}
    for pins in range(2, 13):
        out["JST_PH_B%dB-PH-K_1x%02d_P2.00mm_Vertical" % (pins, pins)] = {"pins": pins}
        out["JST_XH_B%dB-XH-A_1x%02d_P2.50mm_Vertical" % (pins, pins)] = {
            "series": "XH", "pins": pins, "pitch": 2.5, "ends": 2.45, "back": 2.35, "depth": 5.75, "height": 7.0, "lead": 0.64, "tail": 3.4,
            "drill": 1.0 if pins == 2 else 0.95, "pad": 1.7, "pad_high": 1.95,
        }
    return out


@family(
    "jst", tr("Wire-to-Board Header (JST PH, XH)"),
    (
        Value("series", tr("Series"), "PH", unit="text", choices=("PH", "XH")), Value("pins", tr("Number of Pins"), 2, 1, 40, unit=""), Value("pitch", tr("Pitch", about="distance between two pins or pads"), 2.0, 0.8, 10),
        Value("ends", tr("Last Pin to the Body's End"), 1.95, 0.5, 10), Value("back", tr("Pins to the Near Long Side"), 1.7, 0.3, 20), Value("depth", tr("Body Depth"), 4.5, 1, 30), Value("height", tr("Body Height"), 6.0, 1, 30),
        Value("lead", tr("Pin Width"), 0.5, 0.2, 2), Value("tail", tr("Pin Length below the Body"), 3.4, 1, 10), Value("drill", tr("Hole Diameter"), 0.75, 0.3, 3), Value("pad", tr("Pad Width"), 1.2, 0.5, 5), Value("pad_high", tr("Pad Height"), 1.75, 0.5, 6),
    ),
    tr("JST's data sheets ePH (B..B-PH-K-S: length A + 3.9, depth 4.5, height 6.0) and eXH (B..B-XH-A: length A + 4.9, depth 5.75, height 7.0, posts 0.64, holes 1.0 for 2 pins, 0.9 +0.1 for more)"), _jst_presets(), tr("Connectors"),
)
def jst(v, name=""):
    draft = Draft(name or "JST_%s_1x%02d_P%smm" % (v["series"], v["pins"], _two(v["pitch"])), tr("JST {series} header, {pins} pins, pitch {pitch}mm, shrouded, standing", series=v["series"], pins=v["pins"], pitch=_short(v["pitch"])), "jst %s connector wire to board tht" % v["series"].lower(), kind="through_hole", excess=0.5)  # no-tr
    places = line_places(v["pins"], v["pitch"])
    for number, x in places:
        draft.pin(number, x, 0, v["pad"], v["drill"], first=number == 1, high=v["pad_high"])
    half = places[-1][1] + v["ends"]
    draft.body(-half, -v["back"], half, v["depth"] - v["back"], bevel=0.8)
    draft.mark(places[0][1], -v["back"] - 0.42)
    draft.text_at, draft.text_room = (0, (v["depth"] - v["back"] + v["pad_high"] / 2) / 2), (4, 1.6)
    return draft.finish()


USB_C_PADS = (  # number, x, width: the 12 lands of a 16-contact receptacle (joined contacts share one)
    ("A1", -3.25, 0.6), ("A4", -2.45, 0.6), ("B8", -1.75, 0.3), ("A5", -1.25, 0.3), ("B7", -0.75, 0.3), ("A6", -0.25, 0.3),
    ("A7", 0.25, 0.3), ("B6", 0.75, 0.3), ("A8", 1.25, 0.3), ("B5", 1.75, 0.3), ("A9", 2.45, 0.6), ("A12", 3.25, 0.6),
)
USB_C_SAME = {"A1": "B12", "A4": "B9", "A9": "B4", "A12": "B1"}
USB_C_LEGS = ((-4.32, -3.13, 2.1), (4.32, -3.13, 2.1), (-4.32, 1.05, 1.6), (4.32, 1.05, 1.6))


@family(
    "usb_c", tr("USB-C Receptacle, 16 contacts, USB 2.0"),
    (Value("length", tr("Body Width"), 8.94, 8, 12), Value("depth", tr("Body Depth"), 7.3, 5, 12), Value("height", tr("Height"), 3.16, 2, 6)),
    tr("The usual 16-contact SMD receptacle with 4 legs (HRO TYPE-C-31-M-12 and its kin): contacts 0.5 mm apart, legs 8.64 x 4.18 mm. The board's edge: 3.65 mm below the middle"), {"USB_C_Receptacle_16Pin": {}}, tr("Connectors"),
)
def usb_c(v, name=""):
    draft = Draft(name or "USB_C_Receptacle_%s" % size_text(v["length"], v["depth"]), tr("USB-C receptacle, USB 2.0 and power, 16 contacts, SMD with 4 legs in the board, opening at y+"), "usb usb-c type-c receptacle connector", excess=0.5)  # no-tr
    back = -v["depth"] / 2
    y, high = back - 0.395, 1.45
    for number, x, wide in USB_C_PADS:
        draft.pad(number, x, y, wide, high)
        if number in USB_C_SAME:
            draft.pad(USB_C_SAME[number], x, y, wide, high)
    for x, leg_y, long in USB_C_LEGS:
        draft.thru("SH", x, leg_y, 1.0, 0.6, "oval", long, long - 0.4)
    for x in (-2.89, 2.89):
        draft.hole(x, -2.6, 0.65)
    half = v["length"] / 2
    draft.body(-half, back, half, -back, pin1=False, silk=False)
    draft.silk((-half - 0.11, -1.9), (-half - 0.11, -back))
    draft.silk((half + 0.11, -1.9), (half + 0.11, -back))
    draft.mark(-3.25, y - high / 2 - 0.24, size=0.4)
    return draft.finish()


@family(
    "barrel_jack", tr("DC Barrel Jack"),
    (Value("length", tr("Body Length"), 14.4, 5, 40), Value("width", tr("Body Width"), 9.0, 4, 30), Value("height", tr("Height"), 11.0, 4, 30), Value("bore", tr("Plug Diameter"), 5.5, 2, 8)),
    tr("The 2.1 x 5.5 mm jack of the PJ-102A kind (CUI / Same Sky's drawing: 14.4 x 9 x 11 mm; slots 1.0 mm wide; 6.0, 3.0 and 4.7 mm between the lugs). 1: the tip, 2: the sleeve, 3: the switch"), {"BarrelJack_2.1x5.5mm_Horizontal": {}}, tr("Connectors"),
)
def barrel_jack(v, name=""):
    draft = Draft(name or "BarrelJack_%s" % size_text(v["length"], v["width"]), tr("DC barrel jack, lying, opening to the left"), "dc power barrel jack connector tht", kind="through_hole", excess=0.5)  # no-tr
    right = v["length"] / 2
    for number, x, y, wide, high in jack_places(v):
        shape = "roundrect" if number == 1 else "oval"
        if wide > high:  # (a slot along x)
            draft.thru(number, x, y, 4.0, 3.0, shape, 2.6, 1.0)
        else:
            draft.thru(number, x, y, 2.6, 1.0, shape, 4.0, 3.0)
    draft.body(-right, -v["width"] / 2, right, v["width"] / 2, pin1=False)
    draft.fab((-right + 3.5, -v["width"] / 2), (-right + 3.5, v["width"] / 2), closed=False)
    draft.text_at, draft.text_room = (-1.5, 0), (4, 1.6)
    return draft.finish()


def jack_places(v):
    """[(number, x, y, lug along x, lug along y)]"""
    x = v["length"] / 2 - 0.7
    return [(1, x, 0, 0.8, 2.6), (2, x - 6.0, 0, 0.8, 2.4), (3, x - 3.0, 4.7, 2.4, 0.8)]


# ================================================================================================ switches, trimmer, relay, battery
@family(
    "tact", tr("Push Button 6 x 6 mm, leads"),
    (Value("size", tr("Body Size"), 6.0, 3, 20), Value("height", tr("Height with the Button"), 5.0, 3, 30), Value("button", tr("Button Diameter"), 3.5, 1, 15), Value("across", tr("Pins, across"), 6.5, 3, 25), Value("along", tr("Pins, along"), 4.5, 2, 20), Value("drill", tr("Hole Diameter"), 1.0, 0.5, 3)),
    tr("The usual 6 x 6 mm push button with 4 leads (Omron B3F-10xx's data sheet: pins 6.5 x 4.5 mm, holes 1.0). The two leads across are one contact: both 1, both 2"), {"SW_Push_6x6mm": {}, "SW_Push_6x6mm_H9.5mm": {"height": 9.5}}, tr("Switches"),
)
def tact(v, name=""):
    draft = Draft(name or "SW_Push_%s" % size_text(v["size"], v["size"]), tr("Push button, {size}, 4 leads", size=size_text(v["size"], v["size"])), "push button tactile switch tht", kind="through_hole")  # no-tr
    for number, x, y in tact_places(v):
        draft.pin(number, x, y, v["drill"] + 0.8, v["drill"])
    half = v["size"] / 2
    draft.body(-half, -half, half, half, pin1=False)
    draft.fab_circle(0, 0, v["button"] / 2)
    return draft.finish()


def tact_places(v):
    x, y = v["across"] / 2, v["along"] / 2
    return [(1, -x, -y), (1, x, -y), (2, -x, y), (2, x, y)]


@family(
    "tact_smd", tr("Push Button 6 x 6 mm, SMD"),
    (Value("size", tr("Body Size"), 6.0, 2, 20), Value("height", tr("Height with the Button"), 5.0, 1, 30), Value("button", tr("Button Diameter"), 3.5, 1, 15), Value("span", tr("Width over the Leads"), 9.0, 3, 25), Value("foot", tr("Lead Foot Length"), 1.0, 0.2, 5), Value("lead", tr("Lead Width"), 0.7, 0.2, 3), Value("along", tr("Leads, along"), 4.5, 1, 20)),
    tr("The usual 6 x 6 mm push button with 4 gull-wing leads (Omron B3S-1000's data sheet: 9.0 mm over the leads, 4.5 mm apart); IPC-7351B"), {"SW_Push_SMD_6x6mm": {}}, tr("Switches"),
)
def tact_smd(v, name=""):
    middle, long, wide = land(around(v["span"], 0.3), around(v["foot"], 0.2), around(v["lead"], 0.1), 0.35, 0.35, 0.1)
    draft = Draft(name or "SW_Push_SMD_%s" % size_text(v["size"], v["size"]), tr("Push button, {size}, 4 SMD leads", size=size_text(v["size"], v["size"])), "push button tactile switch smd")  # no-tr
    for number, x, y in ((1, -middle, -1), (1, middle, -1), (2, -middle, 1), (2, middle, 1)):
        draft.pad(number, x, y * v["along"] / 2, long, wide)
    half = v["size"] / 2
    draft.body(-half, -half, half, half, pin1=False)
    draft.fab_circle(0, 0, v["button"] / 2)
    return draft.finish()


@family(
    "slide_switch", tr("Slide Switch, SPDT"),
    (
        Value("length", tr("Body Length"), 8.6, 4, 40), Value("width", tr("Body Width"), 4.3, 2, 20), Value("height", tr("Body Height"), 4.7, 1, 20), Value("knob", tr("Knob Height"), 4.0, 0.5, 20), Value("pitch", tr("Pin Pitch"), 2.0, 1, 10),
        Value("legs", tr("Distance of the Fixing Pins (0: none)"), 8.2, 0, 50), Value("drill", tr("Hole Diameter"), 0.8, 0.4, 3), Value("leg_drill", tr("Fixing Hole Diameter"), 1.5, 0.5, 4),
    ),
    tr("C&K OS102011MS2Q's data sheet: 8.6 x 4.3 mm, pins 2.0 mm apart, fixing pins in 1.5 mm holes; 2 is the common contact"), {"SW_Slide_SPDT_P2.00mm": {}, "SW_Slide_SPDT_P2.50mm": {"pitch": 2.5, "legs": 0.0, "length": 8.6, "width": 3.7, "height": 3.5}}, tr("Switches"),
)
def slide_switch(v, name=""):
    draft = Draft(name or "SW_Slide_SPDT_P%smm" % _two(v["pitch"]), tr("Slide switch, SPDT, pins {pitch}mm apart, pin 2 is common", pitch=_short(v["pitch"])), "slide switch spdt tht", kind="through_hole")  # no-tr
    for number, x in line_places(3, v["pitch"]):
        draft.pin(number, x, 0, v["drill"] + 0.65, v["drill"], first=number == 1, high=2.0)
    if v["legs"]:
        for side in (-1, 1):
            draft.thru("MP", side * v["legs"] / 2, 0, v["leg_drill"] + 0.6, v["leg_drill"], "oval", 3.0)
    long, wide = v["length"] / 2, v["width"] / 2
    draft.body(-long, -wide, long, wide, pin1=False)
    draft.fab((-1.5, -0.8), (0.3, -0.8), (0.3, 0.8), (-1.5, 0.8))
    draft.mark(-v["pitch"], -wide - 0.42)
    draft.text_at, draft.text_room = (1.6, -1.5), (3, 1.2)
    return draft.finish()


@family(
    "trimmer", tr("Trimmer Potentiometer, 25 turns"),
    (Value("length", tr("Body Length"), 9.53, 3, 40), Value("width", tr("Body Width"), 4.83, 2, 30), Value("height", tr("Body Height"), 10.03, 2, 40), Value("pitch", tr("Pin Pitch"), 2.54, 1, 10), Value("back", tr("Pins to the Near Long Side"), 2.41, 0.5, 15)),
    tr("Bourns 3296W's data sheet: 9.53 x 4.83 x 10.03 mm, pins 0.51 mm, 2.54 mm apart in a line; 2 is the wiper"), {"Potentiometer_Trimmer_3296W": {}}, tr("Passives"),
)
def trimmer(v, name=""):
    draft = Draft(name or "Potentiometer_Trimmer_%s" % size_text(v["length"], v["width"]), tr("Trimmer, many turns, screw on top, body {size}, pin 2 is the wiper", size=size_text(v["length"], v["width"])), "trimmer potentiometer tht", kind="through_hole")  # no-tr
    for number, x in line_places(3, v["pitch"]):
        draft.pin(number, x, 0, 1.45, 0.8, first=number == 1)
    half = v["length"] / 2
    draft.body(-half, -v["back"], half, v["width"] - v["back"], pin1=False)
    draft.fab_circle(half - 1.3, v["width"] / 2 - v["back"], 1.1)
    draft.mark(-v["pitch"], -v["back"] - 0.42)
    draft.text_at, draft.text_room = (-1, 1.65), (3, 1.1)
    return draft.finish()


RELAY_PLACES = ((1, -7.1, 0.0, 1.3), (2, -5.1, 6.0, 1.0), (3, 7.1, 6.0, 1.3), (4, 7.1, -6.0, 1.3), (5, -5.1, -6.0, 1.0))


@family(
    "relay_srd", tr("Relay, SRD Size"),
    (Value("length", tr("Body Length"), 19.2, 10, 40), Value("width", tr("Body Width"), 15.5, 8, 30), Value("height", tr("Body Height"), 15.3, 5, 40)),
    tr("The SRD relays of Songle / Sanyou (data sheet: 19.2 x 15.5 x 15.3 mm; coil pins 12.0 mm apart, 2.0 mm behind the common contact; the other contacts 12.2 mm further). 1: common, 2 and 5: coil, 3: closes, 4: opens"), {"Relay_SPDT_SRD": {}}, tr("Switches"),
)
def relay_srd(v, name=""):
    draft = Draft(name or "Relay_SPDT_%s" % size_text(v["length"], v["width"]), tr("Relay, SPDT, 5 pins, body {size}", size=size_text(v["length"], v["width"])), "relay spdt songle srd tht", kind="through_hole")  # no-tr
    for number, x, y, drill in RELAY_PLACES:
        draft.pin(number, x, y, 3.0 if drill > 1.1 else 2.5, drill)
    right = 11.1
    draft.body(right - v["length"], -v["width"] / 2, right, v["width"] / 2, pin1=False)
    draft.mark(-9.0, 0, 90)
    return draft.finish()


@family(
    "coin_cell", tr("Coin Cell Retainer, SMD"),
    (Value("cell", tr("Cell Diameter"), 20.0, 5, 30), Value("length", tr("Length over the Tabs"), 21.2, 6, 40), Value("tab", tr("Tab Width"), 4.6, 1, 20), Value("height", tr("Height"), 4.06, 1, 12), Value("contact", tr("Diameter of the - Pad"), 17.0, 2, 30)),
    tr("Keystone 3034's drawing (a retainer for CR2032 and thinner cells, 21.2 mm long, 4.06 mm high); the lands with 0.5 mm fillets. Pad 1 is +, the round pad 2 is - and touches the cell"), {"BatteryHolder_CR2032_SMD": {}}, tr("Power"),
)
def coin_cell(v, name=""):
    draft = Draft(name or "BatteryHolder_D%smm_SMD" % _short(v["cell"]), tr("Coin cell retainer, SMD, cell diameter {diameter}mm, pad 1 is +", diameter=_short(v["cell"])), "battery holder coin cell cr2032 smd")  # no-tr
    middle = v["length"] / 2
    if v["contact"] > v["length"] - 2.4:
        raise ValueError(tr("Diameter of the - Pad: {diameter} mm comes too near to the + pads", diameter="%g" % (v["contact"])))
    for side in (-1, 1):
        draft.pad(1, side * middle, 0, 1.6, v["tab"] + 0.4)
    draft.pad(2, 0, 0, v["contact"], v["contact"], shape="circle", layers=["F.Cu", "F.Mask"], zone_connect=2)
    draft.fab_circle(0, 0, v["cell"] / 2)
    draft.fab((-middle, -v["tab"] / 2), (middle, -v["tab"] / 2), (middle, v["tab"] / 2), (-middle, v["tab"] / 2))
    draft.silk_arc(0, 0, v["cell"] / 2 + 0.15)
    x, y, arm = -middle - 0.2, -v["tab"] / 2 - 1.2, 0.5
    draft.silk((x - arm, y), (x + arm, y))
    draft.silk((x, y - arm), (x, y + arm))
    draft.reach((-middle, -v["cell"] / 2 - 0.15), (middle, v["cell"] / 2 + 0.15))
    draft.text_room = (6, 2)
    return draft.finish()


# ================================================================================================ modules
def esp32_places():
    """[(number, x, y, turned)] of the 38 lands of an ESP32-WROOM-32 (module 18 x 25.5 mm, its middle at 0)."""
    out = [(k + 1, -8.75, -5.26 + k * 1.27, False) for k in range(14)]
    out += [(k + 15, -5.715 + k * 1.27, 12.5, True) for k in range(10)]
    return out + [(k + 25, 8.75, 11.25 - k * 1.27, False) for k in range(14)]


@family(
    "module_esp32", tr("Module ESP32-WROOM-32"), (Value("height", tr("Height"), 3.1, 1, 6), Value("clear", tr("Room Kept Free around the Antenna"), 0.0, 0, 20)),
    tr("Espressif's ESP32-WROOM-32E data sheet: 18.0 x 25.5 x 3.1 mm, lands 1.5 x 0.9 mm every 1.27 mm, thermal land of 9 squares 0.9 mm. Espressif asks for 15 mm without copper around the antenna"), {"ESP32-WROOM-32E": {}}, tr("ICs"),
)
def module_esp32(v, name=""):
    draft = Draft(name or "ESP32-WROOM", tr("Wi-Fi and Bluetooth module ESP32-WROOM-32E, 38 lands and a thermal land (39); the antenna is at the top: no copper under it"), "esp32 wroom wifi bluetooth module")  # no-tr
    for number, x, y, turned in esp32_places():
        draft.pad(number, x, y, 1.5, 0.9, shape="rect", angle=90 if turned else 0)
    middle = (-1.5, 2.46)
    draft.pad(39, *middle, 3.7, 3.7, shape="rect", layers=["F.Cu", "F.Mask"], zone_connect=2)
    for a in (-1.4, 0, 1.4):
        for b in (-1.4, 0, 1.4):
            draft.pad("", middle[0] + a, middle[1] + b, 0.9, 0.9, shape="rect", layers=["F.Paste"])
    draft.body(-9, -12.75, 9, 12.75, pin1=False)
    draft.fab((-9, -6.5), (9, -6.5), closed=False)
    draft.mark(-9.85, -5.26, 90)
    side = v["clear"]
    ring = [(-9 - side, -12.75 - side), (9 + side, -12.75 - side), (9 + side, -6.5), (-9 - side, -6.5)]
    draft.made.zones.append(
        m.Zone(name="Antenna", layers=["F.Cu", "B.Cu"], outline=[[[(nm(x), nm(y)) for x, y in ring]]], keepout={"tracks": True, "vias": True, "pads": False, "pour": True, "footprints": False}, uid="")
    )
    draft.text_at, draft.text_room = (0, -9.6), (8, 2)
    return draft.finish()
