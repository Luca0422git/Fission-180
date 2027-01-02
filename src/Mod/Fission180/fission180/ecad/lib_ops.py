# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every step of the Library editor, as functions on a Design (no window, no FreeCAD).

What a person makes or changes is in the design's own library (design.library). Fission 180's parts are never changed: a copy is.
A part that was made here has the nickname OWN: "Design:LM317". A step takes the design and the part's name, and gives sch_ops.Did;
`Did.notes` are sentences for the person. NotPossible (a ValueError) says in words why something cannot be.

    new_part(design, "LM317")                      a name without pins and package
    set_pins(design, "LM317", [{"number": "1", "name": "ADJ", "kind": "input"}...])     the box draws itself
    use_family(design, "LM317", "sot223", {...})   its package from our generator; use_footprint(): one that is there
    add_pad / pad_row / set_pad                    or pad by pad
    gaps(design, "LM317")                          what is missing: [(serious, sentence)]
    update_placed(design, ["LM317"])               the placed ones become what the library has now
    take_in(design, library, names, license, source)       from a KiCad library that was read (kicad.project.open_library)

Keys of what is in a drawing: ("pin", n), ("graphic", n), ("field", name), ("pad", n), n being its place in the list.
Symbols: y UP; footprints: y DOWN; whole nm; angles counter-clockwise as seen."""

import json
from dataclasses import dataclass, field

from . import annotate, auto_symbol, netlist, parts, place, sch_ops
from . import model as m
from .board_ops import natural
from .parts import draft
from .sch_ops import Did, NotPossible
from .. import find_words
from ..i18n import tfmt, tjoin, tr, trn

OWN = "Design"
FISSION = parts.LIBRARY
STEP = 2_540_000
SIDES = {0: "left", 180: "right", 270: "top", 90: "bottom"}  # where a pin with that angle stands
ANGLES = {side: angle for angle, side in SIDES.items()}
FIELDS = ("Manufacturer", "MPN")
DEVICES = {"R": 2, "C": 2, "L": 2, "D": 2, "Q": 3, "M": 3, "J": 3, "X": 0}  # SPICE's letters and how many pins at least
STANDARD = ("Reference", "Value", "Footprint", "Datasheet", "Description")


# ----------------------------------------------------------------------------------------------- what there is
@dataclass
class Entry:
    """A row of the list. `kind`: "part", "symbol", "footprint" (the last two: ones that no part uses). `own`: the design's own."""

    kind: str
    name: str
    group: str
    thing: object
    own: bool
    gaps: list = field(default_factory=list)


def shelves(design):
    return [design.library, parts.library()]


def is_own(design, part):
    """The design's own part: made, copied or taken in here, not just Fission 180's own that was placed."""
    if not any(one is part for one in design.library.parts):
        return False
    theirs = _theirs(part.name)
    return theirs is None or theirs.to_dict() != part.to_dict()


def _theirs(name):
    return next((one for one in parts.library().parts if one.name == name), None)


def _said(one):
    texts = [one.name] + [str(v) for v in getattr(one, "origin", {}).values()]
    if isinstance(one, m.Part):
        texts += [one.value, one.category, one.description, one.symbol, one.footprint] + [str(v) for v in one.fields.values()]
    elif isinstance(one, m.Symbol):
        texts += [f.value for f in one.fields]
    else:
        texts += [one.description, one.tags]
    return find_words.hay(*[find_words.known(text) for text in texts])


def entries(design, text="", category=None):
    """[Entry]: the design's own first (group "In this design"), then Fission 180's by category."""
    words, out = find_words.words(text), []

    def fits(one):
        said = _said(one)
        return all(word in said for word in words)

    library = design.library
    if category in (None, "", "In this design"):
        own = [part for part in library.parts if is_own(design, part)]
        out += [Entry("part", one.name, tr("In this design"), one, True, gaps(design, one)) for one in own if fits(one)]
        used = {part.symbol for part in library.parts} | {part.footprint for part in library.parts}
        for kind, many in (("symbol", library.symbols), ("footprint", library.footprints)):
            out += [
                Entry(kind, one.id, tr("In this design"), one, True) for one in many
                if one.id not in used and one.library != FISSION and not getattr(one, "power", "") and fits(one)
            ]
    if category != "In this design":
        found = parts.find(text, category or None) if words or category else parts.library().parts
        out += [Entry("part", one.name, one.category, one, False) for one in found]
    return out


def categories(design):
    return ([tr("In this design")] if any(one.own for one in entries(design, "", tr("In this design"))) else []) + parts.categories()


def find(design, name):
    """The Part of that name: the design's own first; NotPossible."""
    if isinstance(name, m.Part):
        return name
    for same in (lambda one: one == name, lambda one: one.lower() == str(name).lower()):
        for shelf in shelves(design):
            for one in shelf.parts:
                if same(one.name):
                    return one
    raise NotPossible(tr("There is no part {name} in the libraries.", name=name))


def own(design, name):
    """The design's own Part of that name, to change; NotPossible for one of Fission 180's."""
    part = find(design, name)
    if not is_own(design, part):
        raise NotPossible(tr("{part} is one of Fission 180's own parts: they stay as they are. Edit a copy of it.", part=part.name))
    return part


def symbol_of(design, part):
    """The whole drawing of a part (a copy where it is drawn as another), or None."""
    symbol, library = sch_ops.find_symbol(shelves(design), find(design, part).symbol)
    if symbol is None:
        return None
    return sch_ops.flat(symbol, library) if symbol.extends else symbol


def footprint_of(design, part):
    part = find(design, part)
    return sch_ops.find_footprint(shelves(design), part.footprint) if part.footprint else None


def origin_of(design, one):
    """(license, source) in words of a Part, Symbol or Footprint, "" where it is not stated. Fission 180's own say theirs."""
    if isinstance(one, m.Part):
        if not is_own(design, one) and _theirs(one.name) is not None:
            return parts.LICENSE, parts.SOURCE  # (Part.source says what its pins were checked against: not where it is from)
        return one.origin.get("license", ""), one.origin.get("source", "")
    if one.library == FISSION and not one.origin:
        return parts.LICENSE, parts.SOURCE
    return one.origin.get("license", ""), one.origin.get("source", "")


# ----------------------------------------------------------------------------------------------- names
def clean(name):
    """A name as a KiCad library allows it: no colon, slash or quote."""
    return "".join("_" if c in ':/\\"<>|*?' or ord(c) < 32 else c for c in str(name)).strip()


def _free(name, taken):
    """`name`, or with a number when it is taken. Upper and lower case are one name: a footprint is a file of that name, and on
    Windows the second of led and LED was written over the first."""
    taken = {one.lower() for one in taken}
    if name.lower() not in taken:
        return name
    number = 2
    while ("%s_%d" % (name, number)).lower() in taken:
        number += 1
    return "%s_%d" % (name, number)


def _new_name(design, name, but=None):
    name = str(name or "").strip()
    if not name or not clean(name).strip("_"):
        raise NotPossible(tr("A part needs a name."))
    for shelf in shelves(design):
        for one in shelf.parts:
            if one is not but and one.name.lower() == name.lower():
                raise NotPossible(tr("There is a part {name} already: give this one another name.", name=one.name))
    return name


def _symbol_name(design, name):
    return _free(clean(name), {one.name for one in design.library.symbols if one.library == OWN})


def _footprint_name(design, name):
    return _free(clean(name), {one.name for one in design.library.footprints if one.library == OWN})


# ----------------------------------------------------------------------------------------------- whole parts
def new_part(design, name, prefix="U", description="", category=tr("Own parts")):
    """A part with an empty drawing and no package yet."""
    name = _new_name(design, name)
    symbol = m.Symbol(name=_symbol_name(design, name), library=OWN)
    m.set_field(symbol, "Reference", _prefix(prefix), x=-STEP, y=2 * STEP)
    m.set_field(symbol, "Value", name, x=-STEP, y=-2 * STEP)
    for one in STANDARD[2:]:
        m.set_field(symbol, one, "").hidden = True
    part = m.Part(name=name, description=description, category=category, symbol=symbol.id, value=name)
    design.library.symbols.append(symbol)
    design.library.parts.append(part)
    return Did(added=[part])


def _prefix(text):
    text = str(text or "").strip().rstrip("?")
    if not text or text[-1].isdigit() or any(c.isspace() for c in text):
        raise NotPossible(tr("The prefix is the letters before the number: R, U, J..."))
    return text


def _copied(thing_, words):
    """What the copy of a thing says of where it is from."""
    license_, source = thing_.origin.get("license", ""), thing_.origin.get("source", "")
    if getattr(thing_, "library", "") == FISSION:
        license_, source = parts.LICENSE, tr("Fission 180's own {name}", name=thing_.name)
    said = {"license": license_, "source": tr("copy of {source}", source=source) if source and not source.startswith("copy of ") else source or words}
    return {key: value for key, value in said.items() if value}


def copy_part(design, name, new_name=""):
    """A copy with a symbol and a footprint of its own, to edit: Did.thing is the new Part."""
    old = find(design, name)
    new_name = _new_name(design, new_name or _free("%s copy" % old.name, {one.name for shelf in shelves(design) for one in shelf.parts}))  # no-tr
    symbol, footprint = symbol_of(design, old), footprint_of(design, old)
    if symbol is None:
        raise NotPossible(tr("The part {part} has the symbol {symbol}, which is in no library here.", part=old.name, symbol=old.symbol))
    part = old.copy()
    part.name = new_name
    part.category = tr("Own parts") if not is_own(design, old) else old.category
    if not is_own(design, old):
        part.origin = {"license": parts.LICENSE, "source": tr("copy of Fission 180's own {name}", name=old.name)}
    if part.value == old.name:
        part.value = new_name
    made = symbol.copy()
    made.origin = _copied(symbol, "")
    made.name, made.library = _symbol_name(design, new_name), OWN
    design.library.symbols.append(made)
    part.symbol = made.id
    if footprint is not None:
        shape = footprint.copy()
        shape.origin = _copied(footprint, "")
        shape.name, shape.library = _footprint_name(design, new_name), OWN
        design.library.footprints.append(shape)
        part.footprint = shape.id
    design.library.parts.append(part)
    return Did(added=[part])


def new_variant(design, name, new_name, footprint=""):
    """The same drawing in another package."""
    old = own(design, name)
    part = old.copy()
    part.name = _new_name(design, new_name)
    part.footprint, part.pads = "", {}
    design.library.parts.append(part)
    if footprint:
        use_footprint(design, part.name, footprint)
    return Did(added=[part])


def rename(design, name, new_name):
    part = own(design, name)
    new_name = _new_name(design, new_name, but=part)
    old = part.name
    part.name = new_name
    if part.value == old:
        part.value = new_name
    for sheet in design.schematic.sheets.values():
        for one in sheet.symbols:
            if one.part == old:
                one.part = new_name
    return Did(changed=[part])


def delete_part(design, name):
    """Out of the library. What is placed stays: the schematic and the board have copies of their own."""
    part = own(design, name)
    library, did = design.library, Did(removed=[part])
    library.parts[:] = [one for one in library.parts if one is not part]
    _tidy(design, part)
    count = len(_placed(design, part))
    if count:
        did.notes.append(m.Fact(trn("{part} is out of the library. The one in the schematic stays.", "{part} is out of the library. The {n} in the schematic stay.", count, part=part.name)))
    return did


def delete_drawing(design, kind, name):
    """A symbol or footprint that no part uses."""
    many = design.library.symbols if kind == "symbol" else design.library.footprints
    one = next((one for one in many if one.id == name), None)
    if one is None:
        if kind == "symbol":
            raise NotPossible(tr("There is no symbol {name} in this design's library.", name=name))
        raise NotPossible(tr("There is no footprint {name} in this design's library.", name=name))
    user = next((part.name for part in design.library.parts if name in (part.symbol, part.footprint)), None)
    if user:
        raise NotPossible(tr("The part {part} uses it.", part=user))
    many.remove(one)
    return Did(removed=[one])


def _tidy(design, part):
    """The drawing and package of a part that is gone go too, when nothing else has them."""
    library = design.library
    if part.symbol.startswith(OWN + ":") and all(one.symbol != part.symbol for one in library.parts):
        library.symbols[:] = [one for one in library.symbols if one.id != part.symbol]
    _tidy_footprint(design, part.footprint)


def _tidy_footprint(design, name):
    library = design.library
    if not name.startswith(OWN + ":") or any(one.footprint == name for one in library.parts):
        return
    if any(m.field_value(one, "Footprint") == name for sheet in design.schematic.sheets.values() for one in sheet.symbols):
        return  # (the board looks it up here)
    library.footprints[:] = [one for one in library.footprints if one.id != name]


# ----------------------------------------------------------------------------------------------- own drawings to change
def own_symbol(design, name, did=None):
    """The part's Symbol, to change: a copy of its own when it was one of Fission 180's."""
    part = own(design, name)
    symbol, library = sch_ops.find_symbol(shelves(design), part.symbol)
    if symbol is None:
        raise NotPossible(tr("The part {part} has the symbol {symbol}, which is in no library here.", part=part.name, symbol=part.symbol))
    if library is design.library and symbol.library != FISSION:
        if symbol.extends:
            whole = sch_ops.flat(symbol, library)
            library.symbols[library.symbols.index(symbol)] = whole
            symbol = whole
        return symbol
    made = sch_ops.flat(symbol, library)
    made.origin = _copied(symbol, "")
    made.name, made.library = _symbol_name(design, part.name), OWN
    design.library.symbols.append(made)
    part.symbol = made.id
    if did is not None:
        did.notes.append(m.Fact(tr("{part} has a symbol of its own now: Fission 180's {symbol} stays as it is.", part=part.name, symbol=symbol.name)))
    return made


def own_footprint(design, name, did=None):
    """The part's Footprint, to change: a copy of its own when it was one of Fission 180's, an empty one when it had none."""
    part = own(design, name)
    old = footprint_of(design, part)
    if old is not None and old.library != FISSION and any(one is old for one in design.library.footprints):
        return old
    if old is None:
        if part.footprint:
            raise NotPossible(tr("The footprint {footprint} is in no library here: choose another one.", footprint=part.footprint))
        made = m.Footprint(kind="smd")
        style = m.TextStyle(height=1_000_000, width=1_000_000, thickness=150_000)
        made.fields = [
            m.Field("Reference", "REF**", 0, -2_000_000, layer="F.SilkS", style=style),
            m.Field("Value", part.name, 0, 2_000_000, layer="F.Fab", style=style.copy()),
        ]
    else:
        made = old.copy()
        made.origin = _copied(old, "")
        if did is not None:
            did.notes.append(m.Fact(tr("{part} has a footprint of its own now: Fission 180's {footprint} stays as it is.", part=part.name, footprint=old.name)))
    made.name, made.library = _footprint_name(design, part.name), OWN
    design.library.footprints.append(made)
    part.footprint = made.id
    return made


# ----------------------------------------------------------------------------------------------- the symbol
def side_of(pin):
    return SIDES.get(int(round(pin.angle)) % 360, "left")


def pin_rows(symbol):
    """What the pin table shows."""
    return [
        {"number": p.number, "name": "" if p.name == "~" else p.name, "kind": p.kind, "side": side_of(p), "shape": p.shape, "length": p.length, "hidden": p.hidden}
        for p in symbol.pins
    ]


def _boxed(symbol):
    """The Symbol the box draws itself as, with these pins; None when it cannot (no pins, a number twice, units)."""
    if not symbol.pins or symbol.units > 1 or symbol.bodies > 1:
        return None
    try:
        return auto_symbol.box(symbol.name, pin_rows(symbol))
    except ValueError:
        return None


def _is_box(one, box):
    return one.kind == "rect" and [tuple(p) for p in one.points] == [tuple(p) for p in box.points] and one.fill == box.fill


def draws_itself(symbol):
    """The pins are where the box that draws itself has them, and that box is there: a change of the pins draws it anew."""
    if not symbol.pins:
        return not symbol.graphics and symbol.units == 1
    made = _boxed(symbol)
    if made is None or not any(_is_box(one, made.graphics[0]) for one in symbol.graphics):
        return False
    places = {one.number: _outer(one, two.length) + (one.angle,) for one, two in _pairs(made, symbol)}
    return all(places[one.number] == (one.x, one.y, one.angle) for one in symbol.pins)


def _pairs(made, symbol):
    by = {pin.number: pin for pin in symbol.pins}
    return [(one, by[one.number]) for one in made.pins]


def _outer(pin, length):
    """Where the wire's end of a pin is that has another length than the box gave it."""
    dx, dy = {0: (-1, 0), 180: (1, 0), 270: (0, 1), 90: (0, -1)}[int(pin.angle)]
    more = length - pin.length
    return pin.x + dx * more, pin.y + dy * more


def _own_box(symbol):
    """The box these pins are drawn with, as a Graphic, or None."""
    made = _boxed(symbol)
    return made.graphics[0] if made is not None else None


def draw_box(symbol, rows=None, old=None):
    """The box and the pins' places anew; drawings made by hand stay. `rows`: the pins there are to be (see pin_rows). `old`: the
    _own_box() from before, when the pins are changed already."""
    old = old or _own_box(symbol)
    if rows is not None:
        have = {}
        for pin in symbol.pins:
            have.setdefault(pin.number, pin)
        pins = []
        for row in rows:
            number = str(row.get("number", "")).strip()
            pin = have.pop(row.get("was", number), None) or m.Pin()
            _fill(pin, dict(row, number=number))
            pins.append(pin)
    else:
        rows, pins = pin_rows(symbol), list(symbol.pins)
    if not rows:
        symbol.pins = []
        symbol.graphics = [one for one in symbol.graphics if old is None or not _is_box(one, old)]
        return symbol
    try:
        made = auto_symbol.box(symbol.name, [{"number": str(r["number"]).strip(), "name": r.get("name", ""), "kind": r.get("kind") or "passive", "side": r.get("side", "")} for r in rows])
    except ValueError as exc:
        raise NotPossible(str(exc)) from None
    by = {pin.number: pin for pin in pins}
    order = []
    for one in made.pins:
        pin = by[one.number]
        pin.x, pin.y = _outer(one, pin.length)
        pin.angle, pin.unit, pin.body = one.angle, 0, 0
        order.append(pin)
    symbol.pins = order
    box = made.graphics[0]
    symbol.graphics = [box] + [one for one in symbol.graphics if old is None or not _is_box(one, old)]
    for name in ("Reference", "Value"):
        now, new = m.find_field(symbol, name), m.find_field(made, name)
        if now is not None:
            now.x, now.y, now.angle = new.x, new.y, 0
    return symbol


def _fill(pin, values):
    """Values of a row, checked, into a pin."""
    if "number" in values:
        number = str(values["number"]).strip()
        if not number or any(c.isspace() for c in number):
            raise NotPossible(tr("A pin needs a number without spaces: 1, A3..."))
        pin.number = number
    if "name" in values:
        pin.name = str(values["name"] or "").strip() or "~"
    if values.get("kind"):
        if values["kind"] not in m.PIN_KINDS:
            raise NotPossible(tr("A pin cannot be “{kind}”: {kinds}.", kind=values["kind"], kinds=", ".join(m.PIN_KINDS)))
        pin.kind = values["kind"]
    if values.get("shape"):
        if values["shape"] not in m.PIN_SHAPES:
            raise NotPossible(tr("A pin cannot be drawn as “{shape}”: {shapes}.", shape=values["shape"], shapes=", ".join(m.PIN_SHAPES)))
        pin.shape = values["shape"]
    if "length" in values:
        pin.length = _whole(values["length"], tr("The pin's length"), 0, 50_800_000)
    if "hidden" in values:
        pin.hidden = bool(values["hidden"])


def _whole(value, what, low, high):
    value = int(round(value))
    if not low <= value <= high:
        raise NotPossible(tr("{what} is between {low} and {high} mm.", what=what, low="%g" % (low / 1e6), high="%g" % (high / 1e6)))
    return value


def set_pins(design, name, rows):
    """All pins at once: [{"number", "name", "kind", "side"...}], "was": the number it had. The box draws itself anew."""
    did = Did()
    symbol = own_symbol(design, name, did)
    if symbol.units > 1:
        raise NotPossible(tr("{symbol} has {units} units: change its pins one by one.", symbol=symbol.name, units=symbol.units))
    names = [str(row.get("number", "")).strip() for row in rows]
    twice = next((n for k, n in enumerate(names) if n in names[:k]), None)
    if twice:
        raise NotPossible(tr("Pin {number} is there twice.", number=twice))
    draw_box(symbol, rows)
    _forget_pins(design, name, symbol)
    did.changed.append(symbol)
    return did


def _forget_pins(design, name, symbol):
    """Connections of pins that are no more."""
    numbers = {pin.number for pin in symbol.pins}
    for part in design.library.parts:
        if part.symbol == symbol.id:
            part.pads = {pin: many for pin, many in part.pads.items() if pin in numbers}
            pins = part.spice.get("pins")
            if pins and not set(pins) <= numbers:
                part.spice = dict(part.spice, pins=[one for one in pins if one in numbers])


def next_number(numbers):
    """The number after the last one: 8 -> 9, A9 -> A10; "1" to begin with."""
    numbers = [str(one) for one in numbers if str(one)]
    if not numbers:
        return "1"
    letters, number = annotate.split(max(numbers, key=natural))
    return "%s%d" % (letters, (number or 0) + 1)


def add_pin(design, name, number="", label="", kind="passive", side="", at=None, angle=0, length=STEP, shape="line", unit=0):
    """One pin more. Without `at` the box makes room for it (or, in a drawing by hand, it goes beside the last of its side)."""
    did = Did()
    symbol = own_symbol(design, name, did)
    number = str(number).strip() or next_number(p.number for p in symbol.pins)
    if any(p.number == number for p in symbol.pins):
        raise NotPossible(tr("Pin {number} is there already.", number=number))
    pin = m.Pin()
    _fill(pin, {"number": number, "name": label, "kind": kind, "length": length, "shape": shape})
    pin.unit = unit if symbol.units > 1 else 0
    if at is None and draws_itself(symbol):
        rows = pin_rows(symbol) + [{"number": number, "name": label, "kind": kind, "length": length, "shape": shape, "side": side}]
        draw_box(symbol, rows)
        pin = next(p for p in symbol.pins if p.number == number)
    else:
        if at is None:
            side = side or auto_symbol.side_of({"name": label, "kind": kind}) or "left"
            angle = ANGLES[side]
            at = _beside(symbol, angle)
        pin.x, pin.y, pin.angle = int(at[0]), int(at[1]), angle % 360
        symbol.pins.append(pin)
    did.added.append(pin)
    return did


def _beside(symbol, angle):
    same = [p for p in symbol.pins if p.angle == angle]
    if same:
        last = min(same, key=lambda p: p.y) if angle in (0, 180) else max(same, key=lambda p: p.x)
        return (last.x, last.y - STEP) if angle in (0, 180) else (last.x + STEP, last.y)
    box = symbol_box(symbol) or (-STEP, -STEP, STEP, STEP)
    x1, y1, x2, y2 = (int(v // STEP) * STEP for v in box)
    return {0: (x1 - STEP, y2), 180: (x2 + 2 * STEP, y2), 270: (x1 + STEP, y2 + 2 * STEP), 90: (x1 + STEP, y1 - STEP)}[int(angle)]


def symbol_box(symbol, unit=None):
    """(x1, y1, x2, y2), y up, of the pins and drawings; None when there is nothing."""
    points_ = [(p.x, p.y) for p in symbol.pins if unit is None or p.unit in (0, unit)]
    points_ += [p for g in symbol.graphics if unit is None or g.unit in (0, unit) for p in g.points]
    if not points_:
        return None
    xs, ys = [p[0] for p in points_], [p[1] for p in points_]
    return min(xs), min(ys), max(xs), max(ys)


def set_pin(design, name, index, /, **values):
    """Values of one pin (or of several: a list of places): number, name, kind, shape, length, hidden, side, x, y, angle."""
    did = Did()
    symbol = own_symbol(design, name, did)
    many = [index] if isinstance(index, int) else list(index)
    itself = draws_itself(symbol) and not {"x", "y", "angle"} & set(values)
    old = _own_box(symbol)
    renamed = {}
    for n in many:
        pin = symbol.pins[n]
        if "number" in values:
            new = str(values["number"]).strip()
            if any(one.number == new for k, one in enumerate(symbol.pins) if k != n):
                raise NotPossible(tr("Pin {number} is there already.", number=new))
            renamed[pin.number] = new
        inner = _inner(pin)
        _fill(pin, values)
        if "length" in values:  # (the end at the body stays)
            dx, dy = _way(pin.angle)
            pin.x, pin.y = inner[0] - dx * pin.length, inner[1] - dy * pin.length
        for key in ("x", "y"):
            if key in values:
                setattr(pin, key, int(values[key]))
        if "angle" in values:
            pin.angle = values["angle"] % 360
        did.changed.append(pin)
    if itself:
        rows = pin_rows(symbol)
        if values.get("side"):
            for n in many:
                rows[n]["side"] = values["side"]
        draw_box(symbol, rows, old)
    elif values.get("side"):
        for n in many:
            pin = symbol.pins[n]
            if side_of(pin) != values["side"]:
                angle = ANGLES[values["side"]]
                pin.x, pin.y = _beside(symbol, angle)
                pin.angle = angle
    for part in design.library.parts:
        if part.symbol == symbol.id and renamed:
            part.pads = {renamed.get(pin, pin): pads for pin, pads in part.pads.items()}
            if part.spice.get("pins"):
                part.spice = dict(part.spice, pins=[renamed.get(one, one) for one in part.spice["pins"]])
    return did


def _way(angle):
    """From the wire's end to the body, y up."""
    c, s = place.cos_sin(angle)
    return c, s


def _inner(pin):
    dx, dy = _way(pin.angle)
    return int(round(pin.x + dx * pin.length)), int(round(pin.y + dy * pin.length))


_KIND_WORDS = {
    "in": "input", "i": "input", "input": "input", "out": "output", "o": "output", "output": "output", "io": "bidirectional", "i/o": "bidirectional",
    "bidi": "bidirectional", "bidirectional": "bidirectional", "power": "power_in", "pwr": "power_in", "supply": "power_in", "p": "power_in",
    "power_in": "power_in", "power_out": "power_out", "passive": "passive", "pas": "passive", "nc": "no_connect", "n/c": "no_connect",
    "no_connect": "no_connect", "oc": "open_collector", "od": "open_collector", "open_collector": "open_collector", "open_emitter": "open_emitter",
    "tri_state": "tri_state", "hiz": "tri_state", "free": "free", "unspecified": "unspecified",
}


def read_pins(text):
    """Rows for set_pins from pasted lines: number, name, kind, side; between them tabs, commas, semicolons or spaces. ValueError."""
    rows = []
    for count, line in enumerate(str(text).splitlines(), 1):
        if not line.strip():
            continue
        for mark in ("\t", ";", ","):
            if mark in line:
                cells = [cell.strip() for cell in line.split(mark)]
                break
        else:
            cells = line.split()
        if rows == [] and cells[0].lower().strip("#") in ("pin", "number", "no", "no.", "nr"):
            continue  # (a heading)
        row = {"number": cells[0], "name": cells[1] if len(cells) > 1 else ""}
        for cell in cells[2:]:
            low = cell.lower()
            if low in _KIND_WORDS:
                row["kind"] = _KIND_WORDS[low]
            elif low in auto_symbol.SIDES:
                row["side"] = low
            elif low:
                raise NotPossible(tr("Line {line}: “{word}” is no kind of pin (input, output, power_in, passive...) and no side.", line=count, word=cell))
        if not row["number"]:
            raise NotPossible(tr("Line {line} has no pin number.", line=count))
        rows.append(row)
    if not rows:
        raise NotPossible(tr("There are no pins in that text."))
    return rows


def redraw_box(design, name):
    """Draw Box Again: every pin back to its place round the box; drawings by hand stay."""
    did = Did()
    symbol = own_symbol(design, name, did)
    if symbol.units > 1:
        raise NotPossible(tr("{symbol} has {units} units: only a symbol of one unit draws itself.", symbol=symbol.name, units=symbol.units))
    if not symbol.pins:
        raise NotPossible(tr("There are no pins yet."))
    box = next((one for one in symbol.graphics if one.kind == "rect"), None)
    symbol.graphics = [one for one in symbol.graphics if one is not box]
    draw_box(symbol)
    did.changed.append(symbol)
    return did


# ----------------------------------------------------------------------------------------------- the footprint
def footprint_names(design, text=""):
    """[(id, description)] of all footprints that fit the words."""
    words = find_words.words(text)
    seen, out = set(), []
    for shelf in shelves(design):
        for one in shelf.footprints:
            if one.id not in seen and all(word in _said(one) for word in words):
                seen.add(one.id)
                out.append((one.id, one.description))
    return out


def use_footprint(design, name, footprint):
    """An existing footprint (its id or name; "": none)."""
    part = own(design, name)
    old = part.footprint
    if footprint:
        found = sch_ops.find_footprint(shelves(design), footprint)
        if found is None:
            raise NotPossible(tr("There is no footprint {footprint} in the libraries.", footprint=footprint))
        footprint = found.id
    did = Did(changed=[part])
    part.footprint = footprint
    if old != footprint:
        part.pads = {}
        _tidy_footprint(design, old)
        if footprint:
            did.notes += connect_by_name(design, name).notes
    return did


def use_family(design, name, family, values=None):
    """A footprint with its 3D shape from the package generator, in the place of the one there is."""
    maker = parts_family(family)
    part = own(design, name)
    try:
        made = maker.make(values, "")
        said = maker.values(values)
    except (ValueError, TypeError) as exc:
        raise NotPossible("%s." % str(exc).rstrip(".")) from None
    old, part.footprint = part.footprint, ""
    _tidy_footprint(design, old)
    made.library, made.name = OWN, _footprint_name(design, made.name or part.name)
    words = tjoin(", ", [tfmt("{label} {value}", label=one.label.lower(), value=said[one.key]) for one in maker.fields])
    made.origin = {"source": tr("made in this design by Fission 180's package generator: {package} ({sizes})", package=maker.title, sizes=words)}
    design.library.footprints.append(made)
    part.footprint, part.pads = made.id, {}
    did = Did(changed=[part], added=[made])
    did.notes += connect_by_name(design, name).notes
    return did


def parts_family(name):
    from .parts import packages

    found = packages.FAMILIES.get(name) or next((one for one in packages.FAMILIES.values() if one.title.lower() == str(name).lower()), None)
    if found is None:
        raise NotPossible(tr("There is no package family {family}.", family=name))
    return found


def _kind(footprint):
    footprint.kind = "through_hole" if any(p.kind == "thru" for p in footprint.pads) else "smd" if footprint.pads else footprint.kind


def _pad(kind, number, x, y, width, height, drill, shape, slot, angle, back=False):
    if kind not in ("smd", "thru", "npth"):
        raise NotPossible(tr("A pad is smd, thru or npth (a hole without copper)."))
    drill = _whole(drill or 0, tr("The hole"), 0, 100_000_000)
    slot = _whole(slot or 0, tr("The slot"), 0, 100_000_000)
    if kind == "npth":
        width = height = 0
        if not drill:
            raise NotPossible(tr("A hole needs its diameter."))
        width, height, shape, number = drill, slot or drill, "oval" if slot and slot != drill else "circle", ""
    width = _whole(width, tr("The pad's width"), 10_000, 200_000_000)
    height = _whole(height or width, tr("The pad's height"), 10_000, 200_000_000)
    if kind == "thru":
        if not drill:
            raise NotPossible(tr("A PTH pad needs a hole."))
        if drill >= width or (slot or drill) >= height:
            raise NotPossible(tr("The hole is as wide as the pad: no copper would be left."))
    if shape not in ("circle", "rect", "oval", "roundrect"):
        raise NotPossible(tr("A pad is a circle, rect, oval or roundrect."))
    layers = draft.THRU if kind != "smd" else [one.replace("F.", "B.") for one in draft.FRONT] if back else draft.FRONT
    if shape == "circle":
        height = width
    made = m.Pad(number=str(number).strip(), kind=kind, shape=shape, x=int(x), y=int(y), width=width, height=height, angle=angle % 360, layers=list(layers))
    if kind != "smd":
        made.drill, made.drill_height = drill, slot if slot and slot != drill else 0
    if shape == "roundrect":
        made.corner = round(min(0.25, 250_000 / min(width, height)), 4)
    return made


def add_pad(design, name, x, y, width=1_500_000, height=0, kind="smd", number="", drill=0, shape="", slot=0, angle=0, back=False):
    """One pad (nm, y DOWN). Without a shape: rounded corners for SMD; for a PTH pad round, the first one square."""
    did = Did()
    footprint = own_footprint(design, name, did)
    number = str(number).strip() or ("" if kind == "npth" else next_number(p.number for p in footprint.pads))
    shape = shape or ("roundrect" if kind == "smd" or not any(p.kind == "thru" for p in footprint.pads) else "circle" if height in (0, width) else "oval")
    made = _pad(kind, number, x, y, width, height, drill, shape, slot, angle, back)
    footprint.pads.append(made)
    _kind(footprint)
    did.added.append(made)
    return did


ORDERS = ("round", "zigzag")


def pad_row(design, name, count, pitch, x=0, y=0, rows=1, row_gap=0, order="round", down=True, number="", **pad):
    """Pads in one or two rows, numbered in order; (x, y): the middle of them all. `down`: the rows run downwards. Two rows:
    "round" goes down the first and up the second (an IC), "zigzag" goes from row to row (a header)."""
    count, rows = int(count), int(rows)
    if not 1 <= count <= 500:
        raise NotPossible(tr("A row has between 1 and 500 pads."))
    if rows not in (1, 2):
        raise NotPossible(tr("One or two rows."))
    if order not in ORDERS:
        raise NotPossible(tr("The order is round or zigzag."))
    pitch = _whole(pitch, tr("The pitch"), 50_000, 100_000_000) if count > 1 else 0
    row_gap = _whole(row_gap, tr("The distance of the rows"), 50_000, 300_000_000) if rows == 2 else 0
    along = [-(count - 1) * pitch // 2 + n * pitch for n in range(count)]
    places = [(-row_gap // 2, a) for a in along]
    if rows == 2 and order == "round":
        places += [(row_gap - row_gap // 2, a) for a in reversed(along)]
    elif rows == 2:
        places = [spot for a in along for spot in ((-row_gap // 2, a), (row_gap - row_gap // 2, a))]
    did = Did()
    footprint = own_footprint(design, name, did)
    now = str(number).strip() or next_number(p.number for p in footprint.pads)
    have = {p.number for p in footprint.pads}
    letters, first = annotate.split(now)
    if first is None:
        letters, first = now, 1
    for n, (across, a) in enumerate(places):
        dx, dy = (across, a) if down else (a, -across)
        label = "%s%d" % (letters, first + n)
        if label in have:
            raise NotPossible(tr("Pad {number} is there already.", number=label))
        did.added += add_pad(design, name, x + dx, y + dy, number=label, **pad).added
    return did


def set_pad(design, name, index, /, **values):
    """Values of one pad or several: number, x, y, width, height, drill, slot, shape, angle, kind, corner, back."""
    did = Did()
    footprint = own_footprint(design, name, did)
    for n in [index] if isinstance(index, int) else list(index):
        old = footprint.pads[n]
        if old.shape in ("custom", "trapezoid") and {"width", "height", "shape", "kind", "drill"} & set(values):
            raise NotPossible(tr("Pad {number} has a shape of its own: it can be moved, turned and numbered, not resized.", number=old.number))
        now = {
            "kind": old.kind if old.kind in ("smd", "thru", "npth") else "smd", "number": old.number, "x": old.x, "y": old.y, "width": old.width,
            "height": old.height, "drill": old.drill, "shape": old.shape, "slot": old.drill_height, "angle": old.angle, "back": "B.Cu" in old.layers and "F.Cu" not in old.layers,
        }
        for key, value in values.items():
            if key in now:
                now[key] = value
        if {"kind", "back"} & set(values) or {"width", "height", "drill", "shape", "slot"} & set(values):
            if now["kind"] == "thru" and not now["drill"]:
                now["drill"] = min(now["width"], now["height"]) // 2
            if "width" in values and "height" not in values and old.shape == "circle":
                now["height"] = now["width"]
            if old.shape == "circle" and "height" in values and values["height"] != now["width"] and "shape" not in values:
                now["shape"] = "oval"
            made = _pad(**now)
            old.width, old.height, old.shape, old.drill, old.drill_height = made.width, made.height, made.shape, made.drill, made.drill_height
            if "kind" in values or "back" in values:
                old.kind, old.layers = made.kind, made.layers
            old.corner = made.corner
        if "corner" in values:
            old.corner = max(0.0, min(0.5, float(values["corner"])))
        if "number" in values:
            new = "" if old.kind == "npth" else str(values["number"]).strip()
            for part in design.library.parts:  # (what was connected to it stays connected)
                if part.footprint == footprint.id and old.number and sum(p.number == old.number for p in footprint.pads) == 1:
                    symbol = symbol_of(design, part)
                    for pin, pads in connections(part, symbol, footprint).items() if symbol is not None else ():
                        if old.number in pads:
                            _join(part, pin, [new if p == old.number else p for p in pads])
            old.number = new
        old.x, old.y, old.angle = int(now["x"]), int(now["y"]), now["angle"] % 360
        did.changed.append(old)
    _kind(footprint)
    return did


def pads_box(footprint):
    """(x1, y1, x2, y2) nm of the pads, y down; None without any."""
    boxes = [draft._pad_box(p) for p in footprint.pads]
    if not boxes:
        return None
    return tuple(int(round(v * 1e6)) for v in (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)))


def draw_outline(design, name, width, length, yard=250_000, silk=True):
    """The part's body (nm) round the middle of the pads: on the document layer, on the silkscreen (with a mark at pad 1, nothing
    on a pad), and the courtyard round all of it. In place of what those three layers had."""
    did = Did()
    footprint = own_footprint(design, name, did)
    box = pads_box(footprint)
    if box is None:
        raise NotPossible(tr("There are no pads yet: put them first."))
    width, length = _whole(width, tr("The body's width"), 100_000, 300_000_000), _whole(length, tr("The body's length"), 100_000, 300_000_000)
    drawn = draft.Draft(footprint.name, excess=_whole(yard, tr("The courtyard's distance"), 0, 20_000_000) / 1e6)
    drawn.made.pads = footprint.pads
    x, y, w, h = (box[0] + box[2]) / 2e6, (box[1] + box[3]) / 2e6, width / 2e6, length / 2e6
    drawn.body(x - w, y - h, x + w, y + h, silk=silk)
    first = next((p for p in footprint.pads if p.number in ("1", "A1", "K")), None)
    if first is not None and silk and len(footprint.pads) > 1:
        a, b, c, d = draft._pad_box(first)
        left = (a + c) / 2 <= x
        if abs((a + c) / 2 - x) * h >= abs((b + d) / 2 - y) * w:
            tip = (min(a, x - w) - 0.3, (b + d) / 2, 90) if left else (max(c, x + w) + 0.3, (b + d) / 2, 270)
        else:
            tip = ((a + c) / 2, min(b, y - h) - 0.3, 0) if (b + d) / 2 <= y else ((a + c) / 2, max(d, y + h) + 0.3, 180)
        drawn.mark(*tip)
    made = drawn.finish()
    layers = {"F.Fab", "F.CrtYd"} | ({"F.SilkS"} if silk else set())
    gone = sum(1 for one in footprint.graphics if one.layer in layers)
    footprint.graphics = [one for one in footprint.graphics if one.layer not in layers] + [one for one in made.graphics if one.layer in layers]
    for new in made.fields:
        old = m.find_field(footprint, new.name)
        if old is None:
            footprint.fields.append(new)
        else:
            old.x, old.y, old.layer = new.x, new.y, old.layer or new.layer
    did.changed.append(footprint)
    if gone:
        did.notes.append(m.Fact(tr("The outline, silkscreen and courtyard that were there are replaced.")))
    return did


def draw_courtyard(design, name, away=250_000):
    """The courtyard alone: round the pads, the document layer and the silkscreen."""
    did = Did()
    footprint = own_footprint(design, name, did)
    from . import board_ops

    boxes = [pads_box(footprint)] + [board_ops.graphic_box(one, texts=False) for one in footprint.graphics if one.layer in ("F.Fab", "F.SilkS") and one.kind not in ("text", "textbox")]
    boxes = [box for box in boxes if box]
    if not boxes:
        raise NotPossible(tr("There are no pads and no outline yet."))
    step, away = 10_000, _whole(away, tr("The courtyard's distance"), 0, 20_000_000)
    low = [(min(box[k] for box in boxes) - away) // step * step for k in (0, 1)]
    high = [-((-max(box[k] for box in boxes) - away) // step * step) for k in (2, 3)]
    footprint.graphics = [one for one in footprint.graphics if one.layer != "F.CrtYd"]
    made = m.Graphic(kind="rect", points=[(int(low[0]), int(low[1])), (int(high[0]), int(high[1]))], width=50_000, layer="F.CrtYd")
    footprint.graphics.append(made)
    did.added.append(made)
    return did


# ----------------------------------------------------------------------------------------------- drawings, moving, deleting
def _side(design, name, side, did):
    if side not in ("symbol", "footprint"):
        raise NotPossible(tr("There is nothing to draw on here."))
    return own_symbol(design, name, did) if side == "symbol" else own_footprint(design, name, did)


def add_graphic(design, name, side, one):
    """A line, circle... by hand (m.Graphic, in the drawing's own frame)."""
    did = Did()
    owner = _side(design, name, side, did)
    one = one.copy()
    one.uid = ""
    if side == "symbol":
        one.layer = ""
    owner.graphics.append(one)
    did.added.append(one)
    return did


def set_graphic(design, name, side, index, **values):
    did = Did()
    owner = _side(design, name, side, did)
    for n in [index] if isinstance(index, int) else list(index):
        for key, value in values.items():
            if key not in ("points", "width", "fill", "layer", "text", "angle", "style"):
                raise NotPossible(tr("A drawing has no {key}.", key=key))
            setattr(owner.graphics[n], key, value)
        did.changed.append(owner.graphics[n])
    return did


def thing(owner, key):
    """The thing of a key in a Symbol or Footprint, or None."""
    kind, which = key
    if kind == "field":
        return m.find_field(owner, which)
    many = getattr(owner, {"pin": "pins", "pad": "pads", "graphic": "graphics"}.get(kind, ""), None)
    return many[which] if many is not None and 0 <= which < len(many) else None


def move(design, name, side, keys, dx=0, dy=0, turns=0, flip=False, about=None):
    """Moves things (nm, in the drawing's own frame), first turned by `turns` x 90 degrees counter-clockwise as seen, and turned
    over left to right, about `about`."""
    did = Did()
    did.changed += move_things(_side(design, name, side, did), keys, dx, dy, turns, flip, about)
    return did


def move_things(owner, keys, dx=0, dy=0, turns=0, flip=False, about=None):
    """move() of a Symbol or Footprint itself: the things that were moved."""
    many = [one for one in (thing(owner, key) for key in keys) if one is not None]
    down = isinstance(owner, m.Footprint)
    ax, ay = about or (0, 0)
    turns %= 4

    def put(x, y):
        x, y = x - ax, y - ay
        if flip:
            x = -x
        for _n in range(turns):
            x, y = (y, -x) if down else (-y, x)
        return int(x + ax + dx), int(y + ay + dy)

    for one in many:
        if isinstance(one, m.Graphic):
            one.points = [put(*p) for p in one.points]
            if one.kind == "rect" and len(one.points) == 2:
                (x1, y1), (x2, y2) = one.points
                one.points = [(min(x1, x2), max(y1, y2) if not down else min(y1, y2)), (max(x1, x2), min(y1, y2) if not down else max(y1, y2))]
            if one.kind in ("text", "textbox"):
                one.angle = (one.angle + 90 * turns) % 360
            continue
        if isinstance(one, m.Pad) and flip and (one.shape in ("custom", "trapezoid") or one.chamfers):
            raise NotPossible(tr("Pad {number} has a shape of its own: it cannot be turned over here.", number=one.number))
        one.x, one.y = put(one.x, one.y)
        if isinstance(one, m.Pin):
            one.angle = ((180 - one.angle if flip else one.angle) + 90 * turns) % 360
        elif isinstance(one, m.Pad):
            one.angle = ((-one.angle if flip else one.angle) + 90 * turns) % 360
            if flip:
                one.offset_x = -one.offset_x
        else:
            one.angle = (one.angle + 90 * turns) % 360
    return many


def delete(design, name, side, keys):
    did = Did()
    owner = _side(design, name, side, did)
    itself = side == "symbol" and draws_itself(owner)
    gone = [one for one in (thing(owner, key) for key in keys if key[0] != "field") if one is not None]
    if not gone and any(key[0] == "field" for key in keys):
        raise NotPossible(tr("The name and the value belong to every part: they can be moved, not deleted."))
    marks = {id(one) for one in gone}
    kept = [one for one in owner.graphics if id(one) not in marks]
    if side == "symbol":
        pins = [one for one in owner.pins if id(one) not in marks]
        if itself and len(pins) != len(owner.pins) and len(kept) == len(owner.graphics):
            draw_box(owner, [dict(row) for row, pin in zip(pin_rows(owner), owner.pins) if id(pin) not in marks])
        else:
            owner.pins, owner.graphics = pins, kept
        _forget_pins(design, name, owner)
    else:
        owner.pads, owner.graphics = [one for one in owner.pads if id(one) not in marks], kept
        _kind(owner)
    did.removed += gone
    return did


# ----------------------------------------------------------------------------------------------- pins and pads
def connections(part, symbol, footprint):
    """{pin number: [pad numbers]}: a pin that nobody connected otherwise has the pad of its own number, where there is one."""
    pads = {p.number for p in footprint.pads if p.number} if footprint is not None else set()
    out = {}
    for pin in symbol.pins:
        said = part.pads.get(pin.number)
        out[pin.number] = [str(p) for p in said] if said is not None else [n for n in netlist.pin_numbers(pin.number) if n in pads]
    return out


def _join(part, pin, pads):
    if pads == [pin]:
        part.pads.pop(pin, None)
    else:
        part.pads[pin] = pads


def gaps(design, name):
    """What is missing or odd: [(serious, sentence)]. Serious: it cannot be placed like this."""
    part = find(design, name)
    try:
        symbol = symbol_of(design, part)
    except NotPossible as exc:
        return [(True, str(exc))]
    if symbol is None:
        return [(True, tr("The symbol {symbol} is in no library here.", symbol=part.symbol))]
    out = []
    if not symbol.pins:
        out.append((not symbol.graphics, tr("The symbol has no pins.") if symbol.graphics else tr("The symbol has no pins yet.")))
    numbers = [pin.number for pin in symbol.pins]
    for number in sorted({n for k, n in enumerate(numbers) if n in numbers[:k] and symbol.units == 1 and symbol.bodies == 1}, key=natural):
        out.append((True, tr("Two pins have the number {number}.", number=number)))
    if not part.footprint:
        return out + [(False, tr("It has no footprint: it can stand in the schematic, not on the board."))]
    footprint = footprint_of(design, part)
    if footprint is None:
        return out + [(True, tr("The footprint {footprint} is in no library here.", footprint=part.footprint))]
    return out + _pad_gaps(part, symbol, footprint)


def _pad_gaps(part, symbol, footprint):
    out = []
    pads = {p.number for p in footprint.pads if p.number}
    if not pads:
        return [(True, tr("The footprint has no pads yet."))] if symbol.pins else []
    joined, open_, lost = {}, [], []
    kinds = {}
    for pin in symbol.pins:
        kinds.setdefault(pin.number, pin)
    for pin, many in connections(part, symbol, footprint).items():
        words = pin if kinds[pin].name in ("~", "", pin) else "%s (%s)" % (pin, kinds[pin].name)
        there = [p for p in many if p in pads]
        lost += [tr("{pin} to pad {pad}", pin=words, pad=p) for p in many if p not in pads]
        if not there:
            open_.append((words, kinds[pin].kind == "no_connect"))
        for pad in there:
            joined.setdefault(pad, []).append(words)
    must = [words for words, free in open_ if not free]
    if must:
        out.append((True, trn("Pin {pins} has no pad.", "Pins {pins} have no pad.", len(must), pins=m.some(must, 8))))
    free = [words for words, free in open_ if free]
    if free:
        out.append((False, trn("Pin {pins} without a pad, and not to be connected.", "Pins {pins} without a pad, and not to be connected.", len(free), pins=m.some(free, 8))))
    if lost:
        out.append((True, tr("Connected with pads that are not there: {pads}.", pads=tjoin(", ", lost[:6]))))
    for pad, pins in sorted(joined.items(), key=lambda one: natural(one[0])):
        if len(pins) > 1:
            out.append((True, tr("Pad {pad} is connected with the pins {pins}.", pad=pad, pins=m.and_all(pins))))
    alone = sorted(pads - set(joined), key=natural)
    if alone:
        out.append((False, trn("Pad {pads} has no pin: no net will reach it.", "Pads {pads} have no pin: no net will reach them.", len(alone), pads=m.some(alone, 8))))
    return out


def why_not(design, name):
    """Why a part cannot be placed, "" when it can."""
    serious = [text for bad, text in gaps(design, name) if bad]
    return "" if not serious else tr("{part} is not finished: {problems}", part=find(design, name).name, problems=tjoin(" ", serious))


def unfinished(part, symbol, footprint):
    """Why sch_ops may not place a part ("" when it may); Fission 180's own are finished (the tests see to it)."""
    theirs = _theirs(part.name)
    if theirs is not None and theirs.to_dict() == part.to_dict():
        return ""
    serious = [] if symbol.pins or symbol.graphics else [tr("The symbol has no pins yet.")]
    if footprint is not None:
        serious += [text for bad, text in _pad_gaps(part, symbol, footprint) if bad]
    return "" if not serious else tr("{part} is not finished: {problems}", part=part.name, problems=tjoin(" ", serious))


def connect(design, name, pin, pads):
    """`pin` goes to these pads ([]: to none). A pad has one pin: it is taken from the one that had it."""
    part = own(design, name)
    symbol, footprint = symbol_of(design, part), footprint_of(design, part)
    if footprint is None:
        raise NotPossible(tr("{part} has no footprint yet.", part=part.name))
    pin, pads = str(pin), [str(p) for p in ([pads] if isinstance(pads, str) else pads)]
    now = connections(part, symbol, footprint)
    if pin not in now:
        raise NotPossible(tr("There is no pin {pin}.", pin=pin))
    there = {p.number for p in footprint.pads if p.number}
    missing = [p for p in pads if p not in there]
    if missing:
        raise NotPossible(tr("There is no pad {pads}.", pads=", ".join(missing)))
    did = Did(changed=[part])
    for other, many in now.items():
        taken = [p for p in many if p in pads]
        if other != pin and taken:
            _join(part, other, [p for p in many if p not in pads])
            did.notes.append(tr("Pad {pad} was connected with pin {pin}.", pad=", ".join(taken), pin=other))
    _join(part, pin, list(dict.fromkeys(pads)))
    return did


def connect_by_name(design, name):
    """Every pin to the pad that is called as its number, else to the pads that are called as its name (A, K, G...)."""
    part = own(design, name)
    symbol, footprint = symbol_of(design, part), footprint_of(design, part)
    if footprint is None:
        raise NotPossible(tr("{part} has no footprint yet.", part=part.name))
    pads = {p.number for p in footprint.pads if p.number}
    part.pads = {}
    taken = set()
    for pin in symbol.pins:
        taken |= {n for n in netlist.pin_numbers(pin.number) if n in pads}
    for pin in symbol.pins:
        numbers = [n for n in netlist.pin_numbers(pin.number) if n in pads]
        if not numbers:
            low = pin.name.lower()
            found = [p for p in sorted(pads - taken, key=natural) if p.lower() == low]
            if found:
                taken |= set(found)
                part.pads[pin.number] = found
    did = Did(changed=[part])
    did.notes += [text for _bad, text in _pad_gaps(part, symbol, footprint)]
    return did


# ----------------------------------------------------------------------------------------------- what is known of it
def set_info(design, name, key, value):
    """description, category, value, datasheet, facts (where its sizes and pins are from), license, source, prefix, Manufacturer, MPN or
    any field of your own ("": the field goes)."""
    did = Did()
    part = own(design, name)
    value = str(value or "").strip()
    if key in ("description", "category", "value", "datasheet"):
        setattr(part, key, value)
    elif key == "facts":
        part.source = value
    elif key in ("license", "source"):
        part.origin = {k: v for k, v in dict(part.origin, **{key: value}).items() if v}
    elif key == "prefix":
        m.set_field(own_symbol(design, name, did), "Reference", _prefix(value))
    elif key.strip() and key.lower() not in [one.lower() for one in STANDARD]:
        part.fields = {k: v for k, v in dict(part.fields, **{key.strip(): value}).items() if v}
    else:
        raise NotPossible(tr("There is no field {field}.", field=key))
    did.changed.append(part)
    return did


def set_spice(design, name, device, pins=(), model="", card=""):
    """What the simulation takes the part for. `pins`: symbol pin numbers in the order of SPICE's nodes. device "": nothing."""
    part = own(design, name)
    if not device:
        part.spice = {}
        return Did(changed=[part])
    if device not in DEVICES:
        raise NotPossible(tr("SPICE's letter is one of {letters}.", letters=", ".join(DEVICES)))
    symbol = symbol_of(design, part)
    there = {pin.number for pin in symbol.pins}
    pins = [str(p).strip() for p in (pins.replace(",", " ").split() if isinstance(pins, str) else pins)] or sorted(there, key=natural)
    lost = [p for p in pins if p not in there]
    if lost:
        raise NotPossible(tr("There is no pin {pins}.", pins=", ".join(lost)))
    if len(set(pins)) != len(pins):
        raise NotPossible(tr("A pin is there twice."))
    if len(pins) < (DEVICES[device] or 1) or DEVICES[device] == 2 and len(pins) != 2:
        raise NotPossible(trn("A {device} has {n} node: name that many pins, in their order.", "A {device} has {n} nodes: name that many pins, in their order.", DEVICES[device] or 1, device=device))
    said = {"device": device, "pins": pins}
    if device not in "RCL":
        model, card = str(model).strip(), str(card).strip()
        if not model:
            raise NotPossible(tr("The model's name is missing."))
        if card and model.lower() not in [w.lower() for line in card.splitlines() for w in line.replace("(", " ").split()[1:2]]:
            raise NotPossible(tr("The model text does not define {model}: it needs a line .model {model} ... or .subckt {model} ...", model=model))
        said["model"] = model
        if card:
            said["card"] = card
    part.spice = said
    return Did(changed=[part])


# ----------------------------------------------------------------------------------------------- the 3D model
def set_model(design, name, path=None, offset=None, rotate=None, scale=None, index=0):
    """The footprint's 3D model: a recipe of our generator, a file, or "design:<key>" (a shape kept in the design). None: stays."""
    did = Did()
    footprint = own_footprint(design, name, did)
    if path is not None and index >= len(footprint.models):
        footprint.models.append(m.Model3D())
        index = len(footprint.models) - 1
    if index >= len(footprint.models):
        raise NotPossible(tr("It has no 3D model yet."))
    one = footprint.models[index]
    if path is not None:
        one.path = path
    for key, value in (("offset", offset), ("rotate", rotate), ("scale", scale)):
        if value is not None:
            if len(value) != 3 or any(abs(float(v)) > 1e4 for v in value) or key == "scale" and any(float(v) <= 0 for v in value):
                raise NotPossible(tr("The {key} is three numbers: x, y, z.", key=key))
            setattr(one, key, [round(float(v), 6) for v in value])
    did.changed.append(footprint)
    return did


def remove_model(design, name, index=0):
    did = Did()
    footprint = own_footprint(design, name, did)
    if index >= len(footprint.models):
        raise NotPossible(tr("It has no 3D model."))
    did.removed.append(footprint.models.pop(index))
    return did


def first_offset(box, footprint):
    """Where a model with the box (x1, y1, z1, x2, y2, z2) mm goes to begin with: over the middle of the pads, on the board."""
    pads = pads_box(footprint) or (0, 0, 0, 0)
    x, y = (pads[0] + pads[2]) / 2e6, -(pads[1] + pads[3]) / 2e6
    return [round(x - (box[0] + box[3]) / 2, 4), round(y - (box[1] + box[4]) / 2, 4), round(-box[2], 4)]


def models_used(design):
    """Every Model3D.path in the library and on the board."""
    many = list(design.library.footprints) + list(design.board.footprints)
    return {one.path for footprint in many for one in footprint.models}


# ----------------------------------------------------------------------------------------------- the placed ones
def _placed(design, part):
    """[(sheet file, SheetSymbol)] that were placed as this part."""
    out = []
    same = [one for one in design.library.parts if one.symbol == part.symbol]
    for file, sheet in design.schematic.sheets.items():
        for one in sheet.symbols:
            if one.part == part.name:
                out.append((file, one))
            elif not one.part and one.symbol == part.symbol and part.symbol.split(":")[0] != FISSION:  # (from before it was noted, or KiCad)
                if len(same) == 1 or m.field_value(one, "Footprint") == part.footprint and m.field_value(one, "Value") == part.value:
                    out.append((file, one))
    return out


def _plain(footprint):
    """What a footprint looks like, without what belongs to its place on the board."""
    pads = [{k: v for k, v in p.to_dict().items() if k not in ("uid", "net", "pin_name", "pin_kind", "locked")} for p in footprint.pads]
    drawn = [{k: v for k, v in g.to_dict().items() if k not in ("uid", "locked")} for g in footprint.graphics]
    zones = [{k: v for k, v in z.to_dict().items() if k not in ("uid", "locked")} for z in footprint.zones]
    return {"pads": pads, "graphics": drawn, "zones": zones, "models": [one.to_dict() for one in footprint.models]}


def update_placed(design, names=None):
    """Update Design from the Library: the placed parts (`names`; None: all) get the drawing, package and data the library has
    now. Place, turn, name and value of each stay; traces stay where they are."""
    from . import sync

    did = Did()
    if names is None:
        names = _fresh_copies(design) + [part.name for part in design.library.parts if is_own(design, part)]
    references, moved = set(), []
    for name in names:
        part = find(design, name)
        placed = _placed(design, part)
        if not placed:
            continue
        why = why_not(design, part)
        if why:
            raise NotPossible(why)
        many = {id(one) for _file, one in placed}
        symbol = symbol_of(design, part)
        drawn, _changed = sch_ops._with_pads(symbol.copy(), part.pads, part.name)
        before = _joined(design, placed)
        untouched = [one for _file, one in placed if _texts(one) == _texts_laid(design, one)]
        paths = [one for one in netlist.uses(design.schematic)]
        for _file, one in placed:
            old = one.drawn_as or one.symbol
            users = [two for sheet in design.schematic.sheets.values() for two in sheet.symbols if (two.drawn_as or two.symbol) == old]
            if old in design.schematic.symbols and all(id(two) in many for two in users) and design.schematic.symbols[old].to_dict() != drawn.to_dict():
                del design.schematic.symbols[old]
        for _file, one in placed:
            key = sch_ops._keep_drawing(design, drawn)
            same = key == symbol.id
            one.symbol, one.drawn_as, one.part = symbol.id if not same else key, "" if same else key, part.name
            for label, text in (("Footprint", part.footprint), ("Datasheet", part.datasheet), ("Description", part.description), *part.fields.items()):
                if text or m.find_field(one, label) is not None and label in STANDARD:
                    where = {} if m.find_field(one, label) is not None else {"x": one.x, "y": one.y}
                    m.set_field(one, label, text, **where)
            numbers = {pin.number for pin in drawn.pins}
            one.pin_uids = {pin: uid for pin, uid in one.pin_uids.items() if pin in numbers}
            for use in paths:
                if any(two is one for two in use.sheet.symbols):
                    references.add(netlist.reference_of(one, use.path))
            did.changed.append(one)
            if any(two is one for two in untouched):  # (a hand put none of its texts elsewhere: they go with the new drawing)
                sch_ops.place_fields(design, one)
        now = {(id(one), pin.number): (x, y) for _file, one in placed for pin, x, y in sch_ops.pin_places(design, one)}
        moved += [tr("{part} pin {number}", part=m.field_value(one, "Reference"), number=number) for (one, number, spot) in before if now.get((id(one), number)) != spot]  # no-tr
    count = _update_board(design, references, did, sync)
    if design.board.footprints and references:
        did.board = sync.follow(design)
        did.notes += did.board.notes
    if not did.changed:
        did.notes.append(m.Fact(tr("None of them is placed.")))
        return did
    if not count:
        words = trn("{n} placed part brought up to date.", "{n} placed parts brought up to date.", len(references))
    elif count == 1:
        words = trn("{n} placed part brought up to date, 1 package on the board changed.", "{n} placed parts brought up to date, 1 package on the board changed.", len(references))
    else:
        words = trn("{n} placed part brought up to date, {count} packages on the board changed.", "{n} placed parts brought up to date, {count} packages on the board changed.", len(references), count=count)
    did.notes.insert(0, m.Fact(words))
    if moved:
        did.notes.append(tr("{pins}: at another place now, the net did not follow. Draw it anew, then run the ERC.", pins=m.some(moved)))
    if count:
        did.notes.append(tr("Traces stay where they are: look at them, or run the DRC."))
    return did


def _texts(placed):
    """Where the name and the value stand."""
    return [(one.x, one.y) for one in placed.fields if one.name in ("Reference", "Value") and not one.hidden]


def _texts_laid(design, placed):
    """Where they would stand had nobody moved them."""
    trial = placed.copy()
    sch_ops.place_fields(design, trial)
    return _texts(trial)


def _joined(design, placed):
    """[(SheetSymbol, pin number, its place)] of the pins that something ends on."""
    ends = {file: sch_ops.attached(design, file) for file in {file for file, _one in placed}}
    return [(one, pin.number, (x, y)) for file, one in placed for pin, x, y in sch_ops.pin_places(design, one) if len(ends[file].get((x, y), ())) > 1]


def _fresh_copies(design):
    """Fission 180's parts and packages that this design has copies of, as they are in this version: the parts' names."""
    library, names = design.library, []
    theirs = {one.id: one for one in parts.library().footprints}
    for n, one in enumerate(library.footprints):
        new = theirs.get(one.id)
        if new is not None and new.to_dict() != one.to_dict():
            library.footprints[n] = new.copy()
    used = {one.part for sheet in design.schematic.sheets.values() for one in sheet.symbols if one.part}
    for name in sorted(used):
        if _theirs(name) is not None and not any(one.name == name and is_own(design, one) for one in library.parts):
            names.append(name)
    return names


def _update_board(design, references, did, sync):
    count = 0
    board = design.board
    nets = netlist.build(design.schematic) if board.footprints and references else None
    for n, old in enumerate(list(board.footprints)):
        if old.reference not in references or nets is None or old.reference not in nets.parts:
            continue
        part = nets.parts[old.reference]
        found = sch_ops.find_footprint(shelves(design), part.footprint) if part.footprint else None
        if found is None:
            continue
        new = sync._swapped(found, part, old, board.copper)
        if _plain(new) == _plain(old):
            continue
        keep = {pad.number: (pad.pin_name, pad.pin_kind) for pad in old.pads}
        for pad in new.pads:
            pad.pin_name, pad.pin_kind = keep.get(pad.number, ("", ""))
        new.sheet_name, new.sheet_file, new.in_bom, new.in_positions = old.sheet_name, old.sheet_file, old.in_bom, old.in_positions
        board.footprints[n] = new
        did.changed.append(new)
        count += 1
    return count


# ----------------------------------------------------------------------------------------------- KiCad's files
def _states(library, field):
    """What the symbols and footprints of an opened library state in that field: a set, "" for those that state nothing."""
    return {m.field_value(one, field) for one in list(library.symbols) + list(library.footprints)}


def said_origin(library):
    """What an opened library says itself of its license and source: (license, source), "" where it says nothing or its things differ."""
    out = []
    for field, whole in (("License", library.license), ("Source", library.source)):
        stated = _states(library, field)
        out.append((stated.pop() if len(stated) == 1 else "") or (whole if not any(stated) else ""))
    return tuple(out)


def stated(library):
    """{license: how many symbols and footprints state it} ("": none), {} when no one states any."""
    many = [m.field_value(one, "License") for one in list(library.symbols) + list(library.footprints)]
    return {one: many.count(one) for one in sorted(set(many))} if any(many) else {}


def says_different(library):
    """Whether its symbols and footprints state different licenses or sources: each keeps what it states."""
    return any(len(_states(library, field)) > 1 for field in ("License", "Source"))


def take_in(design, library, names=None, license="", source="", replace=False):
    """Symbols and footprints of an opened library into the design's own. Every symbol that is no power symbol becomes a part.
    `names`: ids to take (None: all). `license`, `source`: what the person said; nothing is made up: left empty they stay so."""
    did, own_ = Did(), design.library
    license, source = str(license or "").strip(), str(source or "").strip()
    chosen = lambda one: names is None or one.id in names  # noqa: E731
    symbols, footprints = [one for one in library.symbols if chosen(one)], [one for one in library.footprints if chosen(one)]
    if not symbols and not footprints:
        raise NotPossible(tr("Nothing was chosen."))
    clash, same, drawn_as = [], 0, 0

    mixed = {field: len(_states(library, field)) > 1 for field in ("License", "Source")}

    def origin(one):  # (where they differ, what the person said is for those that state nothing)
        given = {}
        for key, field, said in (("license", "License", license), ("source", "Source", source)):
            stated = m.field_value(one, field)
            given[key] = stated or said if mixed[field] else said or stated
        return {key: value for key, value in given.items() if value}

    def nick(one):
        return one.library + "-taken-in" if one.library in (FISSION, OWN) else one.library or library.name or "Imported"

    def put(one, many):
        nonlocal same
        one.origin = one.origin or origin(one)
        old = next((n for n, two in enumerate(many) if two.id == one.id), None)
        if old is None:
            many.append(one)
        elif many[old].to_dict() == one.to_dict():
            same += 1
            return False
        elif replace:
            many[old] = one
        else:
            clash.append(one.id)
            return False
        did.added.append(one)
        return True

    for one in footprints:
        made = one.copy()
        made.library = nick(one)
        put(made, own_.footprints)
    for one in symbols:
        if one.extends:
            drawn_as += 1
        made = sch_ops.flat(one, library)
        made.library = nick(one)
        if not put(made, own_.symbols) or made.power:
            continue
        name = made.name
        old = next((p for p in own_.parts if p.symbol == made.id), None)
        if old is None and any(p.name.lower() == name.lower() for shelf in shelves(design) for p in shelf.parts):
            name = _free("%s (%s)" % (name, made.library), {p.name for shelf in shelves(design) for p in shelf.parts})
        said = [p for p in library.parts if p.symbol == one.id]
        if said:  # (EAGLE's devices: which pin goes to which pad, several values of one drawing)
            for given in said:
                part = given.copy()
                part.symbol, part.origin, part.source = made.id, dict(made.origin), ""
                part.category = part.category or made.library
                part.footprint = next((f.id for f in own_.footprints if f.name == given.footprint.split(":")[-1] and f.library in (given.footprint.split(":")[0], made.library)), "")
                here = next((n for n, p in enumerate(own_.parts) if p.symbol == made.id and p.name == part.name), None)
                if here is not None:
                    own_.parts[here] = part
                else:
                    if any(p.name.lower() == part.name.lower() for shelf in shelves(design) for p in shelf.parts):
                        part.name = _free("%s (%s)" % (part.name, made.library), {p.name for shelf in shelves(design) for p in shelf.parts})
                    own_.parts.append(part)
                did.added.append(part)
                if given.footprint and not part.footprint:
                    did.notes.append(tr("{part}: its footprint {footprint} is in no library here: choose one.", part=part.name, footprint=given.footprint))
            continue
        part = part_of(made)
        part.name, part.footprint = old.name if old else name, _there(design, part.footprint)
        if old is not None:
            own_.parts[own_.parts.index(old)] = part
        else:
            own_.parts.append(part)
        did.added.append(part)
        wanted = m.field_value(made, "Footprint")
        if wanted and not part.footprint:
            did.notes.append(tr("{part}: its footprint {footprint} is in no library here: choose one.", part=part.name, footprint=wanted))
    if len(did.notes) > 6:
        did.notes[5:] = [trn("{n} more part has a footprint that is in no library here.", "{n} more parts have a footprint that is in no library here.", len(did.notes) - 5)]
    count = [sum(isinstance(one, kind) for one in did.added) for kind in (m.Symbol, m.Footprint)]
    did.notes.insert(0, m.Fact(tr("Taken in: {symbols}, {footprints}.", symbols=trn("{n} symbol", "{n} symbols", count[0]), footprints=trn("{n} footprint", "{n} footprints", count[1]))))
    if drawn_as:
        did.notes.append(m.Fact(trn("{n} symbol drawn as another one has a drawing of its own now.", "{n} symbols drawn as another one have a drawing of their own now.", drawn_as)))
    if same:
        did.notes.append(m.Fact(tr("{count} were here already, just the same.", count=same)))
    if clash:
        did.notes.append(trn("Here already and different, left as it is: {names}.", "Here already and different, left as they are: {names}.", len(clash), names=m.some(clash)))
    if not license:
        did.notes.append(tr("Their license is not stated: the parts show that."))
    return did


def part_of(symbol):
    """The Part that a symbol of KiCad's is by itself: its fields say what it is and which footprint it has."""
    fields = {f.name: f.value for f in symbol.fields if f.value and not f.name.startswith("ki_") and f.name not in STANDARD and f.name not in ("License", "Source", "Category", SPICE)}
    sheet = m.field_value(symbol, "Datasheet")
    return m.Part(
        name=symbol.name, description=m.field_value(symbol, "Description"), category=m.field_value(symbol, "Category") or symbol.library, symbol=symbol.id, value=m.field_value(symbol, "Value") or symbol.name,
        footprint=m.field_value(symbol, "Footprint"), fields=fields, origin=dict(symbol.origin), datasheet="" if sheet == "~" else sheet,
        spice=_spice_of(symbol),
    )


SPICE = "Fission180.Simulation"  # the field a part's simulation model travels in: a KiCad file has no other place for all of it


def _spice_of(symbol):
    try:
        said = json.loads(m.field_value(symbol, SPICE) or "{}")
        pins = {pin.number for pin in symbol.pins}
        good = isinstance(said, dict) and said.get("device") in DEVICES and set(said.get("pins", ())) <= pins
        return {key: said[key] for key in ("device", "pins", "model", "card") if key in said} if good else {}
    except (ValueError, TypeError):
        return {}


def state_origin(one):
    """A Symbol or Footprint out of a file: its own fields License and Source, where it has them, are its origin."""
    if not one.origin:
        said = {"license": m.field_value(one, "License"), "source": m.field_value(one, "Source")}
        one.origin = {key: value for key, value in said.items() if value}
    return one


# ----------------------------------------------------------------------------------------------- libraries on this computer (shelf.py)
def _bare(value):
    """A to_dict() without what no two copies share: uids."""
    if isinstance(value, dict):
        return {key: _bare(one) for key, one in value.items() if key not in ("uid", "origin", "came")}
    return [_bare(one) for one in value] if isinstance(value, (list, tuple)) else value


def _drawing(symbol):
    return {key: value for key, value in _bare(symbol.to_dict()).items() if key not in ("name", "library")}


def _package(footprint):
    """What a footprint is, without the place its 3D model's file has here."""
    said = _bare(_plain(footprint))
    said["models"] = [{key: value for key, value in one.items() if key != "path"} for one in said["models"]]
    return said


def mark_of(part, symbol, footprint):
    """A short text that is another one when the part is another one: its drawing, package and data."""
    import hashlib

    data = [part.description, part.value, part.pads, part.fields, part.datasheet, part.spice]
    said = [data, _drawing(symbol) if symbol is not None else None, _package(footprint) if footprint is not None else None]
    return hashlib.sha1(json.dumps(said, sort_keys=True).encode()).hexdigest()[:12]


def _mark(design, part):
    return mark_of(part, symbol_of(design, part), footprint_of(design, part))


def bring(design, loan):
    """A part of a library on this computer (shelf.Loan) becomes a part of the design, if it is not one yet; returns the Part (a
    power symbol: the Symbol). What is placed afterwards needs that library no more."""
    if not isinstance(loan.thing, m.Part):
        return loan.thing
    library = design.library
    here = next((one for one in library.parts if one.came.get("id") == loan.id), None)
    if here is not None:
        return here
    symbol, footprint = loan.library.symbols[0].copy(), next((one.copy() for one in loan.library.footprints), None)

    def put(one, many, like):
        _from(one, loan)
        old = next((two for two in many if two.id == one.id), None)
        if old is not None and like(old) == like(one):
            return old
        if old is not None:
            one.name = _free(one.name, {two.name for two in many if two.library == one.library})
        many.append(one)
        return one

    part = loan.thing.copy()
    part.symbol = put(symbol, library.symbols, _drawing).id
    part.footprint = put(footprint, library.footprints, _package).id if footprint is not None else ""
    taken = {one.name for shelf in shelves(design) for one in shelf.parts}
    if part.name.lower() in {one.lower() for one in taken}:
        part.name = _free("%s (%s)" % (part.name, symbol.library), taken)
    part.origin = dict(symbol.origin)
    library.parts.append(part)
    part.came = _came(design, part, loan)
    return part


def _came(design, part, loan):
    return {"id": loan.id, "mark": _mark(design, part), "solid": loan.solid}


def models_of(design, part):
    """The paths of a part's 3D models."""
    footprint = footprint_of(design, part)
    return [one.path for one in footprint.models] if footprint is not None else []


def _from(one, loan):
    if not one.origin.get("source"):
        one.origin = dict(one.origin, source=tr("{source}, library {library}", source=loan.title, library=loan.id.split(":")[0]))


def came_ids(design):
    """The ids of the libraries' parts that this design has copies of."""
    return list(dict.fromkeys(one.came["id"] for one in design.library.parts if one.came.get("id")))


def renew(design, loans):
    """The copies of the libraries' parts become what the libraries have now ({id: Loan}); one that was changed in this design stays
    as it is. Did.changed: the Parts; the placed ones follow with update_placed()."""
    did, library, kept = Did(), design.library, []
    for part in library.parts:
        loan = loans.get(part.came.get("id"))
        if loan is None or not isinstance(loan.thing, m.Part):
            continue
        new = loan.library.symbols[0], next(iter(loan.library.footprints), None)
        if mark_of(loan.thing, *new) == part.came["mark"] and part.came.get("solid", loan.solid) == loan.solid:
            continue
        if _mark(design, part) != part.came["mark"] or part.came.get("models", now := models_of(design, part)) != now:
            kept.append(part.name)
            continue
        for many, one, key in ((library.symbols, new[0], "symbol"), (library.footprints, new[1], "footprint")):
            if one is None:
                continue
            made, old = _from_loan(one, loan), next((n for n, two in enumerate(many) if two.id == getattr(part, key)), None)
            if old is None or any(getattr(two, key) == getattr(part, key) for two in library.parts if two is not part):
                made.name = _free(made.name, {two.name for two in many if two.library == made.library})
                many.append(made)
            else:
                made.name, made.library = many[old].name, many[old].library
                many[old] = made
            setattr(part, key, made.id)
        fresh = loan.thing.copy()
        for key in ("description", "value", "datasheet", "pads", "fields", "spice"):
            setattr(part, key, getattr(fresh, key))
        part.came = _came(design, part, loan)
        did.changed.append(part)
    if did.changed:
        did.notes.append(m.Fact(tr("New from the libraries: {parts}.", parts=m.some([one.name for one in did.changed]))))
    if kept:
        did.notes.append(trn("Changed in this design, left as it is: {names}.", "Changed in this design, left as they are: {names}.", len(kept), names=m.some(kept)))
    return did


def _from_loan(one, loan):
    made = one.copy()
    _from(made, loan)
    return made


def _there(design, name):
    """The footprint's id when it is in a library here, "" when not (a name of KiCad's is kept in the symbol's own field)."""
    if not name:
        return ""
    found = sch_ops.find_footprint(shelves(design), name) if ":" in name else None
    return found.id if found is not None else ""


def to_write(design, names, nickname=""):
    """A Library with copies of these parts' symbols and footprints, for the KiCad writers: license and source go along as fields, the
    part's own data into its symbol."""
    out = m.Library(name=nickname or OWN)
    prints, seen = {}, set()
    for name in names:
        part = find(design, name)
        symbol, footprint = symbol_of(design, part), footprint_of(design, part)
        if symbol is None:
            raise NotPossible(tr("The part {part} has the symbol {symbol}, which is in no library here.", part=part.name, symbol=part.symbol))
        made, _changed = sch_ops._with_pads(symbol.copy(), part.pads, part.name)
        made.library, made.name = out.name, _free(clean(part.name), seen)
        seen.add(made.name)
        license_, source = origin_of(design, part)
        texts = dict(part.fields, License=license_ or origin_of(design, symbol)[0], Source=source or origin_of(design, symbol)[1])
        m.set_field(made, "Value", part.value or part.name)
        m.set_field(made, "Datasheet", part.datasheet)
        m.set_field(made, "Description", part.description)
        if part.category and part.category != symbol.library:
            texts["Category"] = part.category
        if part.spice:
            texts[SPICE] = json.dumps(part.spice, sort_keys=True)
        for label, text in texts.items():
            if text:
                m.set_field(made, label, text)
        if footprint is not None:
            shape = prints.get(footprint.id)
            if shape is None:
                shape = prints[footprint.id] = footprint.copy()
                shape.library, shape.name = out.name, _free(clean(footprint.name), {one.name for one in out.footprints})
                for label, text in zip(("License", "Source"), origin_of(design, footprint)):
                    if text:
                        m.set_field(shape, label, text, layer="F.Fab")
                out.footprints.append(shape)
            m.set_field(made, "Footprint", shape.id)
        elif part.footprint:
            m.set_field(made, "Footprint", part.footprint)
        out.symbols.append(made)
    return out
