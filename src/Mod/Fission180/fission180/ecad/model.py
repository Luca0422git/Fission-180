# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an electronics design is made of: the schematic, the board, the library and the rules, as plain objects.

Conventions, the same everywhere in this package:

- Lengths: whole nanometres (units.py). Angles: degrees, counter-clockwise as seen on the screen.
- Schematic and board: x to the right, **y DOWN** (as on a screen, and as in KiCad's files). The window shows a
  board's y upwards, Gerber files and the 3D board turn it over: they do that themselves, at their own border.
- **Library symbols alone have y UP** (as in KiCad's symbol files): place.symbol_matrix() brings them on the sheet.
- A footprint's pads and drawings are in the footprint's own frame, before it is turned. On a board, a footprint
  on the back holds them already turned over (mirrored, their layers on the back), as in KiCad's files.
  `Pad.angle` is the pad's turn **against the footprint**, without the footprint's own.
- A net is its name. "" is no net. Layers are KiCad's names: "F.Cu", "In1.Cu", "B.Cu", "F.Mask", "Edge.Cuts"...,
  in pads also the groups "*.Cu", "*.Mask", "F&B.Cu".
- `uid`: KiCad's uuid, unique in the design, never changed by an edit. A board footprint knows its symbol by
  `path` (see BoardFootprint).
- **Nothing is dropped silently**: whatever a reader does not understand stays, as text, in the `extra` of the
  object it was found in (each entry one whole "(...)" of KiCad's notation), and the writer puts it back.

Every class is a Thing: to_dict() leaves out what is at its default, from_dict() keeps what a newer version wrote
(in `more`), copy() is deep. Lists hold Things, points are (x, y) tuples.
"""

import copy as _copy
import dataclasses
import uuid
from dataclasses import dataclass, field
from ..i18n import Text, tjoin, tr



FORMAT = 1  # of the JSON that is saved in a design; from_dict() reads every older one


class Fact(str):
    """Words that tell what was done or how it is, where nothing needs looking at: the line under the picture shows them in the
    colour of all text. Everything else that is told (refused, still open, found) is orange there. "%" and "+" make a plain str of
    one again: put Fact() round the finished words."""

    def __new__(cls, words=""):
        if isinstance(words, Text):  # (a Fact keeps the translation of its words)
            return Text.__new__(_ShownFact, words.english, lambda: words.shown)
        return str.__new__(cls, words)


class _ShownFact(Fact, Text):
    """A Fact that knows how it reads in the language of the window."""


def told(notes):
    """Several remarks as one: a Fact when all of them are."""
    words = tjoin(" ", notes)
    return Fact(words) if all(isinstance(one, Fact) for one in notes) else words


def and_all(names):
    """"a and b and c"."""
    words = ""
    for one in names:
        words = tr("{first} and {second}", first=words, second=one) if words else one
    return words


def some(names, most=6):
    """The first of a list of names, and how many more there are."""
    words = tjoin(", ", names[:most])
    return tr("{names} and {count} more", names=words, count=len(names) - most) if len(names) > most else words


def new_uid():
    return str(uuid.uuid4())


_PLANS = {}



def _all(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _all(sub)


def _plan(cls):
    """How each field is read back: {name: (kind, class)}, kind "thing", "list", "dict", "points", "polys", "point", "plain"."""
    plan = _PLANS.get(cls)
    if plan is None:
        plan = {}
        for f in dataclasses.fields(cls):
            hint = f.metadata.get("of")
            plan[f.name] = hint if hint else ("plain", None)
        _PLANS[cls] = plan
    return plan


_NONE = object()
_FIELDS = {}


def _fields(cls):
    """[(name, default or _NONE, kind)], looked up once for a class: a board of 300 parts is 5,000 objects to write."""
    found = _FIELDS.get(cls)
    if found is None:
        plan = _plan(cls)
        found = _FIELDS[cls] = [(f.name, _NONE if f.default is dataclasses.MISSING else f.default, plan[f.name][0]) for f in dataclasses.fields(cls)]
    return found


def things(cls):
    """A list field of `cls` objects."""
    return field(default_factory=list, metadata={"of": ("list", cls)})


def named(cls):
    """A dict field {text: cls object}."""
    return field(default_factory=dict, metadata={"of": ("dict", cls)})


def thing(cls):
    """A field that holds one `cls` object (made with its defaults)."""
    return field(default_factory=cls, metadata={"of": ("thing", cls)})


def maybe(cls):
    """A field that holds one `cls` object or None."""
    return field(default=None, metadata={"of": ("thing", cls)})


def points():
    """A list of (x, y)."""
    return field(default_factory=list, metadata={"of": ("points", None)})


def polys():
    """A list of polygons, each a list of rings (the outline first, then its holes), each a list of (x, y)."""
    return field(default_factory=list, metadata={"of": ("polys", None)})


def plain(factory):
    return field(default_factory=factory)


class Thing:
    """The base of everything here (see the module's text)."""

    def to_dict(self):
        out = {}
        held = self.__dict__
        for name, default, kind in _fields(type(self)):
            value = held[name]
            if default is not _NONE:
                if value == default and type(value) is type(default):
                    continue
            elif value is None or value == [] or value == {}:
                continue
            if kind == "plain":
                pass
            elif kind == "list":
                value = [one.to_dict() for one in value]
            elif kind == "dict":
                value = {key: one.to_dict() for key, one in value.items()}
            elif kind == "thing" and value is not None:
                value = value.to_dict()
                if not value and default is _NONE:  # (a maybe() that is there, all at its defaults: {})
                    continue
            out[name] = value
        more = held.get("_more")
        if more:
            out.update(more)
        return out

    @classmethod
    def from_dict(cls, data):
        plan, values, more = _plan(cls), {}, {}
        for key, value in data.items():
            if key not in plan:
                more[key] = value
                continue
            kind, of = plan[key]
            if value is None:
                pass
            elif kind == "list":
                value = [of.from_dict(one) for one in value]
            elif kind == "dict":
                value = {k: of.from_dict(one) for k, one in value.items()}
            elif kind == "thing":
                value = of.from_dict(value)
            elif kind == "points":
                value = [tuple(p) for p in value]
            elif kind == "polys":
                value = [[[tuple(p) for p in ring] for ring in poly] for poly in value]
            values[key] = value
        made = cls(**values)
        if more:
            made._more = more
        return made

    def copy(self, fresh=False):
        """A deep copy; `fresh`: with new uids all through (Copy / Paste)."""
        made = _copy.deepcopy(self)
        if fresh:
            renew(made)
        return made


def renew(one):
    """New uids for `one` and everything in it; returns {old: new}."""
    changed = {}
    if isinstance(one, Thing):
        if getattr(one, "uid", None):
            changed[one.uid] = one.uid = new_uid()
        for f in dataclasses.fields(one):
            changed.update(renew(getattr(one, f.name)))
    elif isinstance(one, list):
        for inner in one:
            if isinstance(inner, (Thing, list)):
                changed.update(renew(inner))
    elif isinstance(one, dict):
        for inner in one.values():
            if isinstance(inner, Thing):
                changed.update(renew(inner))
    return changed


def uid_field():
    return field(default_factory=new_uid)


# ---------------------------------------------------------------------------------------------- shared pieces
@dataclass
class TextStyle(Thing):
    """How a text is written (KiCad's "effects")."""

    height: int = 1_270_000
    width: int = 0  # 0: as the height
    thickness: int = 0  # 0: from the height (stroke_font.thickness)
    bold: bool = False
    italic: bool = False
    justify: str = ""  # "", "left", "right" (across)
    vertical: str = ""  # "", "top", "bottom"
    mirror: bool = False
    face: str = ""  # an outline font's name; "": the program's own strokes
    line_spacing: float = 1.0
    color: str = ""
    extra: list = plain(list)


@dataclass
class TextShape(Thing):
    """The areas a text in an outline font covers, as the program that has the font drew them (KiCad's render_cache).
    `polygons`: around the text's place (0, 0), as it lies on the board. True only while the text is still `source`
    turned by `angle` (on the board); after a change it is no longer used, nor written."""

    text: str = ""  # what was drawn: "R1"
    source: str = ""  # what it was drawn from: "${REFERENCE}"
    angle: float = 0
    polygons: list = polys()


@dataclass
class Field(Thing):
    """A named text of a symbol, footprint, label or sheet ("Reference", "Value", "MPN"...). In a footprint and in a
    library symbol its place is in the owner's frame; on a sheet it is the sheet's."""

    name: str = ""
    value: str = ""
    x: int = 0
    y: int = 0
    angle: float = 0
    layer: str = ""  # footprints only
    hidden: bool = False
    show_name: bool = False
    upright: bool = True  # footprints: never upside down
    style: TextStyle = thing(TextStyle)
    uid: str = ""
    extra: list = plain(list)
    knockout: bool = False  # footprints: the text is cut out of a box
    shape: TextShape = maybe(TextShape)


@dataclass
class Graphic(Thing):
    """A drawn thing, on a sheet, a symbol, a footprint or a board. `points` by kind:
    line: its 2 ends; polyline: all; poly: a closed area's corners; rect: 2 opposite corners; circle: the centre and a
    point on it; arc: start, middle, end (on the arc); curve: a Bezier's 4 points; text: its place (`text`, `angle`,
    `style`); textbox: 2 corners (4 where the box is turned); rule_area: a closed area of a sheet (a net class label on its
    border counts for all in it), its corners; image: its middle (`text`: the file's bytes, base64; `scale`); dimension and what else
    has its own notation: kept whole in `extra` with kind "other"."""

    kind: str = "line"
    points: list = points()
    width: int = 0  # the line's; 0: the default of the place
    # "": none, "solid": in the line's colour, "background": the sheet's light yellow, "color"; on boards also the
    # hatchings "hatch", "reverse_hatch", "cross_hatch"
    fill: str = ""
    line: str = ""  # "": as usual there (solid), "solid", "dash", "dot", "dash_dot", "dash_dot_dot"
    color: str = ""  # "#rrggbbaa", "": the layer's
    fill_color: str = ""
    layer: str = ""  # boards and footprints
    net: str = ""  # boards: a drawing on copper that carries a net
    text: str = ""
    angle: float = 0
    style: TextStyle = maybe(TextStyle)
    scale: float = 1.0
    unit: int = 0  # library symbols: the unit it belongs to, 0: all
    body: int = 0  # library symbols: the body style, 0: all
    radius: int = 0  # rect: rounded corners
    locked: bool = False
    hidden: bool = False
    uid: str = ""
    extra: list = plain(list)
    mask: bool = False  # boards: a drawing on outer copper that is free of solder mask too
    upright: bool = True  # texts of footprints: never upside down
    knockout: bool = False  # texts of boards and footprints: cut out of a box
    border: bool = True  # textbox: its edge is drawn
    margins: list = plain(list)  # textbox: [left, top, right, bottom], [] = the default
    shape: TextShape = maybe(TextShape)


@dataclass
class TitleBlock(Thing):
    title: str = ""
    date: str = ""
    revision: str = ""
    company: str = ""
    comments: dict = plain(dict)  # {"1": text}
    extra: list = plain(list)


@dataclass
class Model3D(Thing):
    """A 3D shape of a package. `path`: a file (KiCad's "${KICAD9_3DMODEL_DIR}/..." included), or "fission:<recipe>"
    for a shape made by packages3d.py. mm, the z axis off the board, y up; turned by -rotate as KiCad does it."""

    path: str = ""
    offset: list = field(default_factory=lambda: [0.0, 0.0, 0.0])  # mm
    scale: list = field(default_factory=lambda: [1.0, 1.0, 1.0])
    rotate: list = field(default_factory=lambda: [0.0, 0.0, 0.0])  # degrees
    hidden: bool = False
    opacity: float = 1.0
    extra: list = plain(list)


# ------------------------------------------------------------------------------------------------- the library
# what a pin does (KiCad's words): the ERC's table is over these
PIN_KINDS = (
    "input", "output", "bidirectional", "tri_state", "passive", "free", "unspecified",
    "power_in", "power_out", "open_collector", "open_emitter", "no_connect",
)
PIN_SHAPES = (
    "line", "inverted", "clock", "inverted_clock", "input_low", "clock_low", "output_low", "edge_clock_high", "non_logic",
)


@dataclass
class Pin(Thing):
    """A pin of a library symbol. (x, y): the end where a wire joins; the line goes `length` from there in the
    direction `angle` (0: to the right, 90: up), to the body. Library frame: y UP."""

    number: str = ""
    name: str = ""
    x: int = 0
    y: int = 0
    angle: float = 0
    length: int = 2_540_000
    kind: str = "passive"
    shape: str = "line"
    hidden: bool = False
    unit: int = 0  # 0: every unit has it
    body: int = 0
    name_size: int = 1_270_000
    number_size: int = 1_270_000
    alternates: list = plain(list)  # [[name, kind, shape]]
    extra: list = plain(list)


@dataclass
class Symbol(Thing):
    """A symbol of a library. Its fields "Reference" (the letter: "R") , "Value", "Footprint", "Datasheet",
    "Description" are in `fields` as any other; field_value() reads them."""

    name: str = ""  # without the library: "R"
    library: str = ""  # "Device"
    extends: str = ""  # drawn as this symbol of the same library
    power: str = ""  # "": a part, "global" / "local": a power symbol: its value names the net
    units: int = 1
    unit_names: dict = plain(dict)  # {"1": "A"}
    bodies: int = 1  # body styles (2: a De Morgan one as well)
    units_locked: bool = False  # the units are not interchangeable
    pins: list = things(Pin)
    graphics: list = things(Graphic)
    fields: list = things(Field)
    pin_name_offset: int = 508_000
    pin_names_hidden: bool = False
    pin_numbers_hidden: bool = False
    in_bom: bool = True
    on_board: bool = True
    in_simulation: bool = True
    extra: list = plain(list)
    unit_extra: dict = plain(dict)  # {"<unit>_<body>": [texts]}: what is unknown inside one unit
    # {"license", "source"} as the person (or the file) gave them, {}: not said. Never filled in by a guess
    origin: dict = plain(dict)

    @property
    def id(self):
        return "%s:%s" % (self.library, self.name) if self.library else self.name


# how pads are made
PAD_KINDS = ("smd", "thru", "npth", "edge")  # edge: a connector's finger, on the board's edge
PAD_SHAPES = ("circle", "rect", "oval", "roundrect", "trapezoid", "custom")


@dataclass
class PadLayer(Thing):
    """A pad's (or via's) copper on one layer where it is not the same on all. `layer`: "Inner" is every inner one."""

    layer: str = ""
    shape: str = "circle"
    width: int = 0
    height: int = 0
    offset_x: int = 0
    offset_y: int = 0
    corner: float = 0.25
    chamfer: float = 0
    chamfers: list = plain(list)
    delta_x: int = 0
    delta_y: int = 0
    anchor: str = "circle"
    primitives: list = things(Graphic)
    extra: list = plain(list)


@dataclass
class Pad(Thing):
    """(x, y) and `angle` in the footprint's frame (see the module's text). `offset`: from the hole (= the pad's
    place) to the middle of its copper, turned with the pad."""

    number: str = ""
    kind: str = "smd"
    shape: str = "rect"
    x: int = 0
    y: int = 0
    angle: float = 0
    width: int = 0
    height: int = 0
    drill: int = 0  # the hole's width; 0: none
    drill_height: int = 0  # a slot's other size; 0: round
    offset_x: int = 0
    offset_y: int = 0
    layers: list = plain(list)
    net: str = ""
    corner: float = 0.25  # roundrect: radius / shorter side
    chamfer: float = 0  # roundrect: chamfer / shorter side
    chamfers: list = plain(list)  # which corners: "top_left", "top_right", "bottom_left", "bottom_right"
    delta_x: int = 0  # trapezoid (KiCad's rect_delta, second and first number)
    delta_y: int = 0
    anchor: str = "circle"  # custom: "circle" or "rect" of width x height, joined with
    primitives: list = things(Graphic)  # custom: in the pad's frame
    pin_name: str = ""
    pin_kind: str = ""
    clearance: int = -1  # -1: not given here (0 is a value), as for the next ones
    mask_margin: int = -1  # (may be below zero in a file: then NEGATIVE - 1 ... see `margins`)
    paste_margin: int = -1
    paste_ratio: float = 0
    # {"mask": nm, "paste": nm} where the file's number is below zero; {"paste_ratio": 0} where it is a given 0
    margins: dict = plain(dict)
    zone_connect: int = -1  # -1: the footprint's / zone's, 0 none, 1 thermal, 2 solid
    thermal_width: int = 0
    thermal_gap: int = 0
    thermal_angle: float = -1  # -1: the default (45 for round pads, 90 for others)
    unused_layers: str = ""  # "": copper on every layer, "remove", "keep_ends"
    purpose: str = ""  # "castellated", "heatsink", "fiducial_glob"...
    locked: bool = False
    uid: str = ""
    extra: list = plain(list)
    zone_shape: str = ""  # custom: a pour keeps away from "": its outline, "convexhull": the hull around it
    # copper that differs by layer: "" (the same on all), "front_inner_back", "custom". The pad itself is what is on
    # its first layer; `stack` has the others ("Inner", "B.Cu", or each inner layer's name)
    stack_mode: str = ""
    stack: list = things(PadLayer)


@dataclass
class Zone(Thing):
    """A copper pour (net and fill) or a keep-out area (`keepout` not None). `outline`: rings; the first is the outer
    one."""

    net: str = ""
    layers: list = plain(list)
    name: str = ""
    outline: list = field(default_factory=list, metadata={"of": ("polys", None)})  # [polygon]: usually one
    priority: int = 0  # the higher one is poured first (Fusion's rank, the other way round)
    clearance: int = 500_000
    min_width: int = 250_000
    connect: str = "thermal"  # "thermal", "solid", "none", "thru_thermal" (SMD solid)
    thermal_gap: int = 500_000
    thermal_width: int = 500_000
    islands: str = "remove"  # pieces without a pad: "remove", "keep", "below" (remove those below island_area)
    island_area: float = 0  # square millimetres
    fill: str = "solid"  # or "hatch"
    hatch: dict = plain(dict)  # {"thickness", "gap", "orientation", "smoothing_level", ...}
    corners: str = ""  # "", "chamfer", "fillet": the outline's
    corner_radius: int = 0
    keepout: dict = field(default=None)  # {"tracks", "vias", "pads", "pour", "footprints": True = not allowed}
    filled: dict = plain(dict)  # {layer: [polygon]}: what pour.py (or the file) made; [] = nothing came of it
    fresh: bool = False  # `filled` is of the board as it is now
    hatch_edge: list = plain(list)  # how KiCad draws the border: ["edge", nm]
    locked: bool = False
    uid: str = uid_field()
    extra: list = plain(list)
    island_marks: dict = plain(dict)  # {layer: [numbers of the `filled` polygons without a pad]}


@dataclass
class Group(Thing):
    name: str = ""
    members: list = plain(list)  # uids
    locked: bool = False
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class Footprint(Thing):
    """A package's copper and drawings, in a library."""

    name: str = ""
    library: str = ""
    description: str = ""
    tags: str = ""
    kind: str = "smd"  # "smd", "through_hole", "" (neither)
    in_bom: bool = True
    in_positions: bool = True
    board_only: bool = False
    allow_missing_courtyard: bool = False
    pads: list = things(Pad)
    graphics: list = things(Graphic)
    fields: list = things(Field)
    zones: list = things(Zone)
    models: list = things(Model3D)
    clearance: int = -1
    mask_margin: int = -1
    paste_margin: int = -1
    paste_ratio: float = 0
    margins: dict = plain(dict)  # as Pad.margins
    zone_connect: int = -1
    net_ties: list = plain(list)  # ["1, 2"]
    private_layers: list = plain(list)
    extra: list = plain(list)
    groups: list = things(Group)
    source: dict = plain(dict)  # what the file said of itself: {"version", "generator", "generator_version"}
    # {"license", "source"} as the person (or the file) gave them, {}: not said. Never filled in by a guess
    origin: dict = plain(dict)

    @property
    def id(self):
        return "%s:%s" % (self.library, self.name) if self.library else self.name


@dataclass
class Part(Thing):
    """What a person places (Fusion's library component): a symbol with a package, a value and what is known of the
    real thing. `pads`: {pin number: [pad numbers]} where they are not the same."""

    name: str = ""
    description: str = ""
    category: str = ""
    symbol: str = ""  # Symbol.id
    footprint: str = ""  # Footprint.id
    value: str = ""
    pads: dict = plain(dict)
    fields: dict = plain(dict)  # {"MPN": ..., "Manufacturer": ...}
    datasheet: str = ""
    source: str = ""  # where its numbers and pins are from
    spice: dict = plain(dict)
    extra: list = plain(list)
    # {"license", "source"} as the person (or the file) gave them, {}: not said. Never filled in by a guess
    origin: dict = plain(dict)
    # of a copy from a library on this computer (shelf.py): {"id": "Timer:NE555P", "mark": what it was like there, lib_ops.mark_of}
    came: dict = plain(dict)


@dataclass
class Library(Thing):
    name: str = ""
    description: str = ""
    license: str = ""  # SPDX name or the sentence found with it: never empty for one that Fission 180 brings
    source: str = ""  # where it is from
    symbols: list = things(Symbol)
    footprints: list = things(Footprint)
    parts: list = things(Part)
    version: int = 0  # the notation of the KiCad symbol file it was read from (20241209: KiCad 9), 0: none
    extra: list = plain(list)
    footprints_extra: dict = plain(dict)


# ----------------------------------------------------------------------------------------------- the schematic
@dataclass
class SheetSymbol(Thing):
    """A symbol placed on a sheet. `instances`: {sheet path: [reference, unit]} (a sheet used twice gives its parts two
    references); the path is "/<root uid>/<sheet symbol's uid>/...". `fields` as in Field, places on the sheet."""

    symbol: str = ""  # Symbol.id: the key in Schematic.symbols
    drawn_as: str = ""  # another key in Schematic.symbols, where a file has a changed copy (KiCad's lib_name)
    x: int = 0
    y: int = 0
    angle: float = 0  # 0, 90, 180, 270
    mirror: str = ""  # "x": turned over about the x axis (up <-> down), "y": left <-> right; after the angle
    unit: int = 1
    body: int = 1
    fields: list = things(Field)
    instances: dict = plain(dict)
    in_bom: bool = True
    on_board: bool = True
    in_positions: bool = True
    in_simulation: bool = True
    fitted: bool = True  # not "do not populate"
    alternates: dict = plain(dict)  # {pin number: the alternate's name}
    pin_uids: dict = plain(dict)  # {pin number: uid}
    part: str = ""  # the library's Part it was placed as: what "update from the library" looks for
    uid: str = uid_field()
    locked: bool = False
    extra: list = plain(list)


@dataclass
class Wire(Thing):
    """A wire or a bus: straight, two points (a file's longer one is split)."""

    points: list = points()
    bus: bool = False
    width: int = 0
    line: str = ""
    color: str = ""
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class BusEntry(Thing):
    x: int = 0
    y: int = 0
    dx: int = 2_540_000
    dy: int = 2_540_000
    width: int = 0
    line: str = ""
    color: str = ""
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class Junction(Thing):
    x: int = 0
    y: int = 0
    diameter: int = 0
    color: str = ""
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class NoConnect(Thing):
    x: int = 0
    y: int = 0
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class Label(Thing):
    """A net's name on the sheet. kind: "local" (this sheet), "global" (everywhere), "sheet" (joins the pin of that name on
    the sheet symbol above: KiCad's hierarchical label), "class" (gives the net a net class: KiCad's netclass_flag)."""

    kind: str = "local"
    text: str = ""
    x: int = 0
    y: int = 0
    angle: float = 0
    shape: str = "passive"  # "input", "output", "bidirectional", "tri_state", "passive"; class: "round", "dot"...
    style: TextStyle = thing(TextStyle)
    fields: list = things(Field)
    length: int = 0  # class
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class SheetPin(Thing):
    text: str = ""
    shape: str = "passive"
    x: int = 0
    y: int = 0
    angle: float = 0
    style: TextStyle = thing(TextStyle)
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class SheetBox(Thing):
    """A sheet inside a sheet: the box with its pins. `file` is the key in Schematic.sheets; a project whose file is missing
    has the box but not the key (ask with .get)."""

    name: str = ""
    file: str = ""
    x: int = 0
    y: int = 0
    width: int = 25_400_000
    height: int = 25_400_000
    pins: list = things(SheetPin)
    fields: list = things(Field)  # further ones, and the places of "Sheetname" and "Sheetfile"
    pages: dict = plain(dict)  # {path of the sheet the box stands on: page number text}
    line_width: int = 0
    color: str = ""
    fill_color: str = ""
    in_bom: bool = True
    on_board: bool = True
    in_simulation: bool = True
    fitted: bool = True
    uid: str = uid_field()
    extra: list = plain(list)


@dataclass
class Sheet(Thing):
    """One page's contents (one .kicad_sch file)."""

    uid: str = uid_field()
    paper: str = "A4"  # or "User <w mm> <h mm>"; " portrait" after it
    title: TitleBlock = thing(TitleBlock)
    symbols: list = things(SheetSymbol)
    wires: list = things(Wire)
    entries: list = things(BusEntry)
    junctions: list = things(Junction)
    no_connects: list = things(NoConnect)
    labels: list = things(Label)
    sheets: list = things(SheetBox)
    graphics: list = things(Graphic)
    bus_aliases: dict = plain(dict)  # {name: [members]}
    version: int = 0  # the notation of the KiCad file it was read from (20250114: KiCad 9), 0: none
    extra: list = plain(list)


@dataclass
class Schematic(Thing):
    """All sheets. `sheets`: {file name: Sheet}, `root` is the first one's. `symbols`: the drawings of the symbols that
    are used, kept in the design (the library may change or be gone)."""

    root: str = "schematic.kicad_sch"
    sheets: dict = named(Sheet)
    symbols: dict = named(Symbol)
    page: str = "1"  # the root's page number
    project: str = ""  # the name KiCad's "instances" are filed under
    extra: list = plain(list)

    @property
    def top(self):
        return self.sheets[self.root]


# --------------------------------------------------------------------------------------------------- the board
COPPER_2 = ("F.Cu", "B.Cu")


@dataclass
class Layer(Thing):
    name: str = ""
    kind: str = "signal"  # copper: "signal", "power", "mixed", "jumper"; else "user"
    title: str = ""  # the person's name for it
    number: int = -1  # the file's


@dataclass
class StackLayer(Thing):
    """One layer of the board's build-up, top to bottom."""

    name: str = ""  # a layer's name or "dielectric 1"
    kind: str = ""  # "copper", "core", "prepreg", "Top Solder Mask"...
    thickness: int = 0
    material: str = ""
    epsilon: float = 0
    loss: float = 0
    color: str = ""
    extra: list = plain(list)


@dataclass
class BoardFootprint(Footprint):
    """A package on the board. `path`: the uids of the sheet symbols and of the symbol it stands for,
    "/<sheet box uid>/<symbol uid>" (the root's own uid is not in it), "" for one without a symbol."""

    x: int = 0
    y: int = 0
    angle: float = 0
    side: str = "front"  # or "back"
    path: str = ""
    sheet_name: str = ""
    sheet_file: str = ""
    locked: bool = False
    fitted: bool = True
    uid: str = uid_field()

    @property
    def reference(self):
        return field_value(self, "Reference")

    @property
    def value(self):
        return field_value(self, "Value")


@dataclass
class Track(Thing):
    """A straight track, or an arc when `mid` (a point on it) is given."""

    x1: int = 0
    y1: int = 0
    x2: int = 0
    y2: int = 0
    width: int = 200_000
    layer: str = "F.Cu"
    net: str = ""
    mid: list = field(default=None)  # [x, y]
    locked: bool = False
    uid: str = uid_field()
    extra: list = plain(list)
    mask: bool = False  # free of solder mask too


@dataclass
class Via(Thing):
    x: int = 0
    y: int = 0
    size: int = 600_000
    drill: int = 300_000
    layers: list = field(default_factory=lambda: ["F.Cu", "B.Cu"])  # from, to
    kind: str = "through"  # "blind", "buried", "micro"
    net: str = ""
    unused_layers: str = ""
    locked: bool = False
    free: bool = False
    uid: str = uid_field()
    extra: list = plain(list)
    stack_mode: str = ""  # as Pad.stack_mode: sizes that differ by layer (round: PadLayer.width)
    stack: list = things(PadLayer)
    tented: dict = plain(dict)  # {"front": True, "back": False}: under the solder mask; missing: as Board.tented


@dataclass
class Board(Thing):
    """The outline is what is drawn on "Edge.Cuts" in `graphics` (and in footprints)."""

    layers: list = things(Layer)  # [] = default_layers(2)
    thickness: int = 1_600_000
    stack: list = things(StackLayer)
    finish: str = ""  # the copper's
    nets: list = plain(list)  # names; also of nets with no pad yet
    footprints: list = things(BoardFootprint)
    tracks: list = things(Track)
    vias: list = things(Via)
    zones: list = things(Zone)
    graphics: list = things(Graphic)
    groups: list = things(Group)
    paper: str = "A4"
    title: TitleBlock = thing(TitleBlock)
    origin: list = field(default_factory=lambda: [0, 0])  # the drill / place file origin
    grid_origin: list = field(default_factory=lambda: [0, 0])
    mask_margin: int = 0
    mask_min_width: int = 0
    paste_margin: int = 0
    paste_ratio: float = 0
    setup_extra: list = plain(list)
    fields: dict = plain(dict)  # the file's own variables (KiCad's board "property")
    extra: list = plain(list)
    tented: list = field(default_factory=lambda: ["front", "back"])  # sides on which the solder mask covers the vias
    source: dict = plain(dict)  # what the file said of itself: {"version", "generator", "generator_version"}

    @property
    def copper(self):
        """The copper layers' names, top to bottom."""
        names = [one.name for one in self.layers if one.name.endswith(".Cu")]
        return sorted(names, key=copper_order) if names else list(COPPER_2)


def copper_order(name):
    return 0 if name == "F.Cu" else 10_000 if name == "B.Cu" else int("".join(c for c in name if c.isdigit()) or 0)


# --------------------------------------------------------------------------------------------------- the rules
@dataclass
class NetClass(Thing):
    name: str = "Default"
    clearance: int = 200_000
    track: int = 250_000
    via: int = 600_000
    via_drill: int = 300_000
    micro_via: int = 300_000
    micro_via_drill: int = 100_000
    pair_width: int = 200_000
    pair_gap: int = 250_000
    pair_via_gap: int = 250_000
    color: str = ""
    priority: int = 0  # smaller wins; the Default class comes last
    extra: dict = plain(dict)  # KiCad's further keys of the class
    # its values that a file did not set: a net takes them from its next class, at last from Default (pro.class_of);
    # what stands in this one is Default's
    inherits: list = plain(list)


@dataclass
class Rules(Thing):
    """The limits of the board's maker (KiCad's Constraints), the net classes, and how bad each finding is."""

    classes: list = field(default_factory=lambda: [NetClass()], metadata={"of": ("list", NetClass)})  # the first: Default
    assignments: dict = plain(dict)  # {net: [class names]}
    patterns: list = plain(list)  # [[pattern with * and ?, class name]]
    clearance: int = 0
    track: int = 0
    connection: int = 0
    annular: int = 100_000
    via: int = 500_000
    drill: int = 300_000
    micro_via: int = 200_000
    micro_drill: int = 100_000
    hole_to_hole: int = 250_000
    hole_clearance: int = 250_000
    edge_clearance: int = 500_000
    silk_clearance: int = 0
    text_height: int = 800_000
    text_thickness: int = 80_000
    spokes: int = 2  # a thermal pad needs so many
    max_error: int = 5_000  # an arc drawn as straight pieces is off by at most this
    severities: dict = plain(dict)  # DRC: {rule: "error" | "warning" | "ignore"}, else drc.SEVERITIES
    erc_severities: dict = plain(dict)
    pin_map: list = plain(list)  # the ERC's table where it was changed
    exclusions: list = plain(list)  # findings the person has accepted (drc.key / erc.key)
    measured: dict = plain(dict)  # {drc.key: what was measured when it was accepted (nm)}; none for KiCad's: drc.remember()
    custom: str = ""  # the text of a .kicad_dru file (kept; what we understand of it is in drc.py)
    project: dict = plain(dict)  # everything else of the .kicad_pro file, as it was read


@dataclass
class Link3D(Thing):
    """How the board hangs together with the 3D design (electronics_board3d.py)."""

    outline: str = ""  # the sketch the outline follows: its name in the document
    origin: list = field(default_factory=lambda: [0, 0])  # nm: the board point that lies on the sketch's origin
    component: str = ""  # the board's component
    copper: bool = False  # copper as bodies too
    options: dict = plain(dict)


@dataclass
class Design(Thing):
    """An electronics design: what is saved in the document (store.py)."""

    name: str = "Electronics"
    format: int = FORMAT
    schematic: Schematic = thing(Schematic)
    board: Board = thing(Board)
    rules: Rules = thing(Rules)
    library: Library = thing(Library)  # the design's own parts, and copies of the footprints in use
    link: Link3D = thing(Link3D)
    simulation: dict = plain(dict)
    extra: dict = plain(dict)


# ------------------------------------------------------------------------------------------------ small helpers
def find_field(owner, name):
    """The Field called `name` (upper and lower case the same) of a symbol, footprint, label or sheet, or None."""
    low = name.lower()
    for one in owner.fields:
        if one.name.lower() == low:
            return one
    return None


def field_value(owner, name, default=""):
    one = find_field(owner, name)
    return default if one is None else one.value


def set_field(owner, name, value, **where):
    """Sets the field, made (hidden) when it is not there; returns it."""
    one = find_field(owner, name)
    if one is None:
        one = Field(name=name, hidden=name not in ("Reference", "Value"))
        owner.fields.append(one)
    one.value = value
    for key, val in where.items():
        setattr(one, key, val)
    return one


TECH_LAYERS = (
    ("F.Adhes", 9), ("B.Adhes", 11), ("F.Paste", 13), ("B.Paste", 15), ("F.SilkS", 5), ("B.SilkS", 7),
    ("F.Mask", 1), ("B.Mask", 3), ("Dwgs.User", 17), ("Cmts.User", 19), ("Eco1.User", 21), ("Eco2.User", 23),
    ("Edge.Cuts", 25), ("Margin", 27), ("F.CrtYd", 31), ("B.CrtYd", 29), ("F.Fab", 35), ("B.Fab", 33),
)


def default_layers(copper=2):
    """The layers of a new board with 2, 4, 6... copper layers."""
    if copper < 2 or copper > 32 or copper % 2:
        raise ValueError(tr("a board has 2, 4, 6 ... 32 copper layers"))
    found = [Layer("F.Cu", "signal", "", 0)]
    found += [Layer("In%d.Cu" % n, "signal", "", 2 + 2 * n) for n in range(1, copper - 1)]
    found.append(Layer("B.Cu", "signal", "", 2))
    return found + [Layer(name, "user", "", number) for name, number in TECH_LAYERS]


def default_stack(copper=2, thickness=1_600_000):
    """A build-up for that many layers: 35 um copper, 10 um mask, FR4 between."""
    cu, mask = 35_000, 10_000
    names = ["F.Cu"] + ["In%d.Cu" % n for n in range(1, copper - 1)] + ["B.Cu"]
    left = thickness - copper * cu - 2 * mask
    each, rest = divmod(left, copper - 1)
    stack = [StackLayer("F.Mask", "Top Solder Mask", mask)]  # no-tr (KiCad's own names of the layers)
    for index, name in enumerate(names):
        stack.append(StackLayer(name, "copper", cu))
        if index < copper - 1:
            kind = "core" if copper == 2 or index % 2 else "prepreg"
            deep = each + (rest if index == 0 else 0)
            stack.append(StackLayer("dielectric %d" % (index + 1), kind, deep, "FR4", 4.5, 0.02))  # no-tr
    stack.append(StackLayer("B.Mask", "Bottom Solder Mask", mask))  # no-tr
    return stack


def new_design(name="Electronics", copper=2):
    """An empty design: one empty sheet, a board without an outline."""
    design = Design(name=name)
    root = "%s.kicad_sch" % (name or "schematic")
    design.schematic = Schematic(root=root, sheets={root: Sheet()}, project=name)
    design.board = Board(layers=default_layers(copper), stack=default_stack(copper))
    return design


__all__ = [n for n in dir() if not n.startswith("_")]
