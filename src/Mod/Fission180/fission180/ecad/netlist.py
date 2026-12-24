# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is connected with what on a schematic, and what each net is called.

build(schematic) -> Netlist. In three steps:

1. Every sheet, once for each place it is used (`uses`): what touches is a Group (wires, labels, pins...).
2. Groups that share a name, and a sheet's pins with the labels inside that sheet, are joined to nets. Buses join
   net by net: D3 of one end with D3 of the other.
3. Every net gets its name from its strongest name giver, as KiCad does it.

The rules are KiCad's, found by asking kicad-cli about small sheets (docs/fission180/dev/tracks/electronics-vs-kicad.md, "Netlist"):

- Things touch at their ends. A wire that ends on the middle of another one, or a pin there, is joined only by a
  junction; a label and a bus entry also count on the middle.
- The same local name on one sheet is one net, on two sheets it is two ("/Amplifier/OUT", "/OUT"). A global name is one
  net everywhere, and takes in the local ones of that name on the sheets where it stands.
"""

import functools
import re
from dataclasses import dataclass, field

from . import model as m
from . import place, textvars

# who names a net: the lowest number wins, then the name's order in the alphabet
# (HIDDEN: the hidden supply pin of an ordinary part)
GLOBAL, GLOBAL_POWER, HIDDEN, LOCAL_POWER, LOCAL, SHEET_LABEL, SHEET_PIN, PIN, NOTHING = range(9)

_VECTOR = re.compile(r"^(.*[^\s{}])?\[(\d+)\.\.(\d+)\](.*)$", re.S)
_STACK = re.compile(r"^\[(.*)\]$")


# ------------------------------------------------------------------------------------------------- the sheets' uses
@dataclass
class Use:
    """A sheet at one place of the hierarchy. `path`: "/<root uid>/<box uid>..." (the key of SheetSymbol.instances);
    `name`: "/Power/Input/" as a person reads it; `box`: the SheetBox it stands in (None: the root)."""

    path: str
    name: str
    file: str
    sheet: m.Sheet
    box: m.SheetBox = None
    parent: "Use" = None
    page: str = ""

    @property
    def prefix(self):
        """`name` as it stands in front of the names of its nets: a / in a sheet's own name is written {slash}."""
        return (self.parent.prefix + _escape(self.box.name) + "/") if self.parent else "/"

    @property
    def short(self):
        """The path without the root's uid, as a board's footprints have it: "/<box uid>"."""
        return "/" + self.path.split("/", 2)[2] if self.path.count("/") > 1 else "/"

    def says(self, one, what):
        """Is a symbol here `what` ("fitted", "in_bom", "on_board", "in_simulation")? A box that is not says it for all that is inside."""
        use = self
        while use is not None and use.box is not None:
            if not getattr(use.box, what):
                return False
            use = use.parent
        return getattr(one, what)


def uses(schematic):
    """Every sheet at every place it is used, the root first. A sheet that holds itself is not gone into again."""
    out = []

    def go(path, name, file, box, parent, above, page):
        sheet = schematic.sheets.get(file)
        if sheet is None or file in above:
            return
        use = Use(path, name, file, sheet, box, parent, page)
        out.append(use)
        for inner in sheet.sheets:
            page = inner.pages.get(path, "")
            go(path + "/" + inner.uid, name + inner.name + "/", inner.file, inner, use, above | {file}, page)

    root = schematic.sheets.get(schematic.root)
    if root is not None:
        go("/" + root.uid, "/", schematic.root, None, None, frozenset(), schematic.page)
    return out


def reference_of(symbol, path):
    """The reference of a placed symbol where its sheet stands at `path` ("R1", "R?": not numbered yet)."""
    found = symbol.instances.get(path)
    return found[0] if found and found[0] else m.field_value(symbol, "Reference")


def unit_of(symbol, path):
    found = symbol.instances.get(path)
    return found[1] if found and len(found) > 1 and found[1] else symbol.unit


def unit_letters(unit):
    """1: "A", 26: "Z", 27: "AA"."""
    text = ""
    while unit > 0:
        unit, rest = divmod(unit - 1, 26)
        text = chr(65 + rest) + text
    return text


def drawing(schematic, symbol):
    """The Symbol a placed one is drawn as, None when the design does not have it."""
    return schematic.symbols.get(symbol.drawn_as or symbol.symbol) or schematic.symbols.get(symbol.symbol)


def pin_numbers(number):
    """A pin that stands for several pads: "[1,3-5]" -> 1, 3, 4, 5."""
    match = _STACK.match(number)
    if not match:
        return [number]
    out = []
    for part in match.group(1).split(","):
        part = part.strip()
        ends = re.match(r"^(.*?)(\d+)\s*-\s*(.*?)(\d+)$", part)
        if ends and ends.group(3) in ("", ends.group(1)) and int(ends.group(2)) <= int(ends.group(4)):
            out += ["%s%d" % (ends.group(1), n) for n in range(int(ends.group(2)), int(ends.group(4)) + 1)]
        elif part:
            out.append(part)
    return out or [number]


# ---------------------------------------------------------------------------------------------------------- buses
def members(text, aliases=None):
    """The nets of a bus by its name, [] when the text is no bus: "D[0..2]" -> D0, D1, D2; "USB{DP DM}" -> USB.DP, USB.DM;
    "{A B[0..1]}" -> A, B0, B1. A word in the braces may be an alias (Sheet.bus_aliases)."""
    prefix, inner = _group(text)
    if inner is not None:
        out = []
        for word in inner:
            found = []
            if aliases and word in aliases:
                for one in aliases[word]:
                    found += members(one, None) or [one]
            else:
                found = members(word, aliases if prefix or word != text else None) or [word]
            out += found
        return [prefix + "." + one for one in out] if prefix else out
    match = _VECTOR.match(text)
    if not match:
        return []
    first, last = sorted((int(match.group(2)), int(match.group(3))))  # (D[7..0] is D[0..7])
    if last - first > 4096:
        return []
    return ["%s%d%s" % (match.group(1) or "", n, match.group(4)) for n in range(first, last + 1)]


def same_wires(one, two, aliases=None):
    """[(net of bus `one`, net of bus `two`)] where the two names are of one bus: groups by their members' names (USB1{DP DM} and
    USB2{DM DP}), else in order (D[0..7] and DATA[8..15])."""
    a, b = members(one, aliases), members(two, aliases)
    prefix_a, inner_a = _group(one)
    prefix_b, inner_b = _group(two)
    if inner_a is None or inner_b is None:
        return list(zip(a, b))
    cut_a, cut_b = (len(p) + 1 if p else 0 for p in (prefix_a, prefix_b))
    known = {name[cut_b:]: name for name in b}
    return [(name, known[name[cut_a:]]) for name in a if name[cut_a:] in known]


def _group(text):
    """("USB", ["DP", "DM"]) of "USB{DP DM}"; ("", None) when it is none ("~{RST}" is a bar over the name)."""
    if not text.endswith("}"):
        return "", None
    depth, start = 0, -1
    for index, char in enumerate(text):
        if char == "{":
            if depth == 0:
                if index and text[index - 1] in "~^_":
                    depth += 1
                    start = -2
                    continue
                if start == -1 or start == -2:
                    start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and start >= 0 and index != len(text) - 1:
                return "", None
    if start < 0 or depth:
        return "", None
    prefix, inside = text[:start], text[start + 1 : -1]
    if " " in prefix or "[" in prefix or _ESCAPED.match(inside):
        return "", None
    return prefix, inside.replace(",", " ").split()


# (KiCad writes characters that mean something else as a word in braces: "A{slash}B")
_ESCAPED = re.compile(r"^(slash|backslash|dblquote|quote|space|tab|return|brace|lt|gt|colon|bar|comma)$")


def bus_aliases(schematic, more=None):
    """{name: [members]} of the whole design: an alias counts on every sheet, wherever it was made."""
    out = dict(more or {})
    for sheet in schematic.sheets.values():
        out.update(sheet.bus_aliases)
    return out


def is_bus(text, aliases=None):
    return bool(members(text, aliases))


# ------------------------------------------------------------------------------------------- what touches on a sheet
@dataclass
class PinAt:
    """A pin of a placed symbol, on the sheet."""

    symbol: m.SheetSymbol
    drawn: m.Symbol
    pin: m.Pin
    x: int
    y: int
    reference: str
    unit: int
    use: Use

    @property
    def kind(self):
        return self._other()[1]

    @property
    def name(self):
        return self._other()[0]

    def _other(self):
        want = self.symbol.alternates.get(self.pin.number)
        if want:
            for one in self.pin.alternates:
                if one[0] == want:
                    return one[0], one[1]
        return self.pin.name, self.pin.kind

    @property
    def named(self):
        """The pin has a name of its own (its number again is none). For the names of nets its own name counts, not that of
        the function it was given."""
        return self.pin.name not in ("", self.pin.number)

    @property
    def called(self):
        """The part as it stands in the names of nets: "U3", of several units "U3B"."""
        return self.known_as + unit_letters(self.unit) if self.drawn.units > 1 else self.known_as

    @property
    def known_as(self):
        """ "R?" is many parts: its uid makes the difference."""
        return "%s-%s" % (self.reference, self.symbol.uid[:8]) if self.reference.endswith("?") else self.reference

    @property
    def power_name(self):
        """The net's name this pin brings along: a power symbol's value, an old part's hidden supply pin."""
        if self.drawn.power:
            return m.field_value(self.symbol, "Value") if self.kind == "power_in" else ""
        return self.name if self.pin.hidden and self.kind == "power_in" and self.named else ""

    @property
    def is_part(self):
        """It belongs to a real part (a power symbol or flag has a reference with #)."""
        return not self.drawn.power and not self.reference.startswith("#")


@dataclass
class Group:
    """What hangs together on one sheet by touching. `net`: the net's name; a bus has `nets` ({member: net name})."""

    use: Use
    bus: bool = False
    wires: list = field(default_factory=list)
    entries: list = field(default_factory=list)
    junctions: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    pins: list = field(default_factory=list)  # PinAt
    sheet_pins: list = field(default_factory=list)  # (SheetBox, SheetPin)
    no_connects: list = field(default_factory=list)
    buses: list = field(default_factory=list)  # Groups of buses it leaves by an entry
    net: str = ""
    nets: dict = field(default_factory=dict)
    node: int = -1

    def uids(self):
        lists = (self.wires, self.entries, self.junctions, self.labels, self.no_connects)
        return [one.uid for many in lists for one in many] + [pin.uid for _box, pin in self.sheet_pins]


class Lines:
    """Finds the wires that run through a point. Straight up and across is by far the most: those are found by their row."""

    def __init__(self, wires):
        self.rows, self.columns, self.others = {}, {}, []
        for number, wire in wires:
            (x1, y1), (x2, y2) = wire.points[0], wire.points[-1]
            if y1 == y2:
                self.rows.setdefault(y1, []).append((min(x1, x2), max(x1, x2), number))
            elif x1 == x2:
                self.columns.setdefault(x1, []).append((min(y1, y2), max(y1, y2), number))
            else:
                self.others.append((x1, y1, x2, y2, number))

    def at(self, x, y):
        """The numbers of the wires through (x, y), their ends included."""
        out = [n for low, high, n in self.rows.get(y, ()) if low <= x <= high]
        out += [n for low, high, n in self.columns.get(x, ()) if low <= y <= high]
        out += [n for x1, y1, x2, y2, n in self.others if on_line(x, y, x1, y1, x2, y2)]
        return out


def on_line(x, y, x1, y1, x2, y2):
    """(x, y) lies on the straight piece, its ends included (to 1 nm: a slanted wire's middle is rounded)."""
    if not (min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)):
        return False
    dx, dy = x2 - x1, y2 - y1
    across = abs(dx * (y - y1) - dy * (x - x1))
    return across <= max(abs(dx), abs(dy))


class _Sets:
    """Union-find over whole numbers."""

    def __init__(self):
        self.up = []

    def new(self):
        self.up.append(len(self.up))
        return len(self.up) - 1

    def top(self, one):
        up = self.up
        while up[one] != one:
            up[one] = up[up[one]]
            one = up[one]
        return one

    def join(self, one, two):
        one, two = self.top(one), self.top(two)
        if one != two:
            self.up[max(one, two)] = min(one, two)
            return True
        return False


def pins_on(schematic, use):
    """[PinAt] of every symbol of a sheet at one place of the hierarchy."""
    out = []
    for symbol in use.sheet.symbols:
        drawn = drawing(schematic, symbol)
        if drawn is None:
            continue
        matrix = place.symbol_matrix(symbol)
        reference, unit = reference_of(symbol, use.path), unit_of(symbol, use.path)
        for pin in drawn.pins:
            if pin.unit in (0, unit) and pin.body in (0, symbol.body):
                x, y = place.apply(matrix, pin.x, pin.y)
                out.append(PinAt(symbol, drawn, pin, x, y, reference, unit, use))
    return out


def groups_on(schematic, use, aliases=None):
    """The Groups of one sheet at one place."""
    sheet = use.sheet
    aliases = bus_aliases(schematic) if aliases is None else aliases
    sets = _Sets()
    things = []  # (list name of Group, the thing, is a bus: True, False or None = whatever it touches)
    ends = {}  # {(x, y): [numbers]}

    def add(kind, thing, bus, points):
        number = sets.new()
        things.append((kind, thing, bus))
        for point in points:
            ends.setdefault(point, []).append(number)
        return number

    wires = []
    for wire in sheet.wires:
        if len(wire.points) < 2:
            continue
        number = add("wires", wire, wire.bus, (tuple(wire.points[0]), tuple(wire.points[-1])))
        wires.append((number, wire))
    lines = Lines(wires)
    for pin in pins_on(schematic, use):
        add("pins", pin, False, ((pin.x, pin.y),))
    for box in sheet.sheets:
        for pin in box.pins:
            add("sheet_pins", (box, pin), is_bus(pin.text, aliases), ((pin.x, pin.y),))
    middles = []  # what also counts on the middle of a wire
    for label in sheet.labels:
        spot = (label.x, label.y)
        bus = None
        if label.kind != "class":  # "D[0..3]" is a bus's name on a bus or on nothing, on a wire or a pin just a name
            bus = is_bus(label.text, aliases)
            if bus:
                near = [things[n][2] for n in lines.at(*spot) + ends.get(spot, []) if things[n][0] != "labels"]
                bus = not near or True in near
        middles.append((add("labels", label, bus, (spot,)), label.x, label.y))
    for flag in sheet.no_connects:  # (on the middle of a wire it counts for nothing)
        add("no_connects", flag, None, ((flag.x, flag.y),))
    for joint in sheet.junctions:
        middles.append((add("junctions", joint, None, ((joint.x, joint.y),)), joint.x, joint.y))

    # 1. what shares an end; a bus and a wire do not (that is what a bus entry is for)
    loose = []
    for numbers in ends.values():
        if len(numbers) > 1:
            first = {}
            for number in numbers:
                bus = things[number][2]
                if bus is None:
                    continue
                if bus in first:
                    sets.join(first[bus], number)
                else:
                    first[bus] = number
            for number in numbers:
                if things[number][2] is None:
                    for other in first.values():
                        if things[number][0] == "junctions" or other == next(iter(first.values())):
                            loose.append((number, other))
    # 2. what lies on the middle of a wire
    for number, x, y in middles:
        kind, _thing, bus = things[number]
        under = lines.at(x, y)
        if kind == "junctions":
            by_kind = {}
            for other in under + [n for n in ends.get((x, y), ()) if n != number and things[n][2] is not None]:
                by_kind.setdefault(things[other][2], []).append(other)
            for many in by_kind.values():
                for other in many[1:]:
                    sets.join(many[0], other)
            if by_kind:
                loose.append((number, by_kind.get(False, by_kind.get(True))[0]))
        else:
            for other in under:
                if bus is None or things[other][2] == bus:
                    if bus is None:
                        loose.append((number, other))
                    else:
                        sets.join(number, other)
                    break
    for number, other in loose:
        sets.join(number, other)

    # 3. bus entries: one end on a bus (its middle too), the other on a wire
    links = []
    for entry in sheet.entries:
        number = add("entries", entry, False, ())
        for x, y in ((entry.x, entry.y), (entry.x + entry.dx, entry.y + entry.dy)):
            touched = lines.at(x, y) + [n for n in ends.get((x, y), ()) if things[n][0] != "wires"]
            on_bus = [other for other in touched if things[other][2]]
            links += [(number, other) for other in on_bus]
            for other in touched:
                if things[other][2] is False:
                    sets.join(number, other)
            if not on_bus:  # (two entries may leave a bus at one place: they are not joined there)
                ends.setdefault((x, y), []).append(number)

    found = {}
    for number, (kind, thing, bus) in enumerate(things):
        top = sets.top(number)
        group = found.get(top)
        if group is None:
            group = found[top] = Group(use)
        getattr(group, kind).append(thing)
        if bus:
            group.bus = True
    for entry, bus in links:
        one, other = found[sets.top(entry)], found[sets.top(bus)]
        if not any(b is other for b in one.buses):
            one.buses.append(other)
    return list(found.values())


# ----------------------------------------------------------------------------------------------------- the netlist
@dataclass
class PartInfo:
    """A part of the design: all its placed units together."""

    reference: str
    value: str = ""
    footprint: str = ""
    path: str = ""  # as BoardFootprint.path
    paths: list = field(default_factory=list)  # of all its units
    sheet_name: str = "/"
    sheet_file: str = ""
    symbol: str = ""
    description: str = ""
    datasheet: str = ""
    fields: dict = field(default_factory=dict)  # the further ones
    fitted: bool = True
    in_bom: bool = True
    on_board: bool = True
    in_positions: bool = True
    pins: list = field(default_factory=list)  # [(number, name, kind)], all units
    placed: list = field(default_factory=list)  # [(Use, SheetSymbol, unit)]


@dataclass
class Netlist:
    """`nets`: {name: [(reference, pin number, pin kind, pin name)]}, in order, of the parts that go on the board (`pads` has all). `parts`: {reference: PartInfo}.
    `no_connects`: {(reference, pin number)} that carry the flag. `classes`: {net: [net class names from the sheet]}.
    `pads`: {(reference, pin number): net}. `groups`: what touches, sheet by sheet (the ERC and the editor use them)."""

    nets: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)
    no_connects: set = field(default_factory=set)
    classes: dict = field(default_factory=dict)
    pads: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)
    uses: list = field(default_factory=list)
    buses: dict = field(default_factory=dict)  # {bus name: [net names]}

    def group_of(self, uid, path=None):
        """The Group a wire, label, junction, no-connect flag or sheet pin is in; `path`: at which use of the sheet."""
        index = self.__dict__.get("_index")
        if index is None:
            index = self._index = {}
            for group in self.groups:
                for one in group.uids():
                    index.setdefault(one, {})[group.use.path] = group
        found = index.get(uid)
        if not found:
            return None
        return found.get(path) if path else next(iter(found.values()))

    def net_of(self, uid, path=None):
        """The name of the net a wire, label... belongs to, "" for a bus or what is not there."""
        group = self.group_of(uid, path)
        return group.net if group else ""

    def uids(self, net, path=None):
        """The uids of all wires, junctions, labels of a net (to light it up)."""
        return [
            uid
            for group in self.groups
            if group.net == net and not group.bus and path in (None, group.use.path)
            for uid in group.uids()
        ]


def _drivers(group):
    """What gives a group its name: [(strength, text, is_global)] of all its labels, power symbols and sheet pins."""
    out = []
    for label in group.labels:
        if label.kind == "global":
            out.append((GLOBAL, label.text, True))
        elif label.kind == "local":
            out.append((LOCAL, label.text, False))
        elif label.kind == "sheet":
            out.append((SHEET_LABEL, label.text, False))
    for pin in group.pins:
        text = pin.power_name
        if text:
            local = pin.drawn.power == "local"
            out.append((LOCAL_POWER if local else GLOBAL_POWER if pin.drawn.power else HIDDEN, text, not local))
    return out


def by_page(uses):
    """In the order of their page numbers, where every one has a number of its own; else as they come."""
    pages = [use.page for use in uses]
    return sorted(uses, key=lambda use: natural(use.page)) if all(pages) and len(set(pages)) == len(pages) else list(uses)


@functools.lru_cache(maxsize=20_000)
def natural(text):
    """The order of people: R2 before R10."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", text) if p]


def _escape(text):
    """A name as it stands in a net name, where / parts the sheets."""
    return text.replace("/", "{slash}") if "/" in text else text


def _pin_net(pin, twice, lonely):
    """("unconnected-(U1-NC-Pad3)", or "Net-(U1-OUT)")."""
    number = pin_numbers(pin.pin.number)[0]
    if pin.named:
        text = pin.called + "-" + _escape(pin.pin.name) + ("-Pad" + number if lonely or twice else "")
    else:
        text = pin.known_as + "-Pad" + number
    return ("unconnected-(%s)" if lonely else "Net-(%s)") % text


def build(schematic, aliases=None):
    """The Netlist of a schematic. `aliases`: further bus aliases, of the project."""
    result = Netlist(uses=uses(schematic))
    aliases = bus_aliases(schematic, aliases)
    sets, names, by_use = _Sets(), {}, {}

    def named(*key):
        node = names.get(key)
        if node is None:
            node = names[key] = sets.new()
        return node

    for use in result.uses:
        found = by_use[use.path] = groups_on(schematic, use, aliases)
        result.groups += found
        for group in found:
            group.node = sets.new()

    # the names
    drivers = {}  # {id of Group: _drivers()}
    global_names, local_names = set(), {}
    for group in result.groups:
        path = group.use.path
        drivers[id(group)] = found = _drivers(group)
        for _strength, text, everywhere in found:
            texts = members(text, aliases) if group.bus else [text]
            for one in texts:
                key = ("g", one) if everywhere else ("l", path, one)
                if everywhere:
                    global_names.add((path, one))
                else:
                    local_names[(path, one)] = True
                sets.join(named("b", id(group), text, one) if group.bus else group.node, named(*key))
    for path, one in local_names:  # (a local name takes a global one's net when that stands on the same sheet)
        if (path, one) in global_names:
            sets.join(named("l", path, one), named("g", one))

    # buses: every name of one bus counts its nets through; a wire that leaves by an entry is the bus's net of that name
    for group in result.groups:
        if group.bus:
            texts = [text for _s, text, _g in drivers[id(group)]] + [pin.text for _box, pin in group.sheet_pins]
            texts = [one for one in dict.fromkeys(texts) if members(one, aliases)]
            group.nets = {one: "" for text in texts for one in members(text, aliases)}
            for text in texts[1:]:
                for one, two in same_wires(texts[0], text, aliases):
                    sets.join(named("b", id(group), texts[0], one), named("b", id(group), text, two))
    for group in result.groups:
        for bus in group.buses:
            of_bus = [text for _s, text, _g in drivers[id(bus)]] + [pin.text for _box, pin in bus.sheet_pins]
            for _strength, one, _everywhere in drivers[id(group)]:
                text = next((text for text in of_bus if one in members(text, aliases)), None)
                if text is not None:
                    sets.join(group.node, named("b", id(bus), text, one))

    # sheets: the pins of a box with the labels inside
    for group in result.groups:
        for box, pin in group.sheet_pins:
            for inner in by_use.get(group.use.path + "/" + box.uid, ()):
                if not any(label.kind == "sheet" and label.text == pin.text for label in inner.labels):
                    continue
                if group.bus and inner.bus:
                    for one in members(pin.text, aliases):
                        sets.join(named("b", id(group), pin.text, one), named("b", id(inner), pin.text, one))
                elif not group.bus and not inner.bus:
                    sets.join(group.node, inner.node)

    _name_nets(result, sets, names, drivers, aliases)
    _collect(result, schematic)
    return result


def _name_nets(result, sets, names, drivers, aliases):
    """Gives every net its name (and every bus the names of its nets)."""
    nets = {}  # {node: [Groups]}
    for group in result.groups:
        if not group.bus:
            nets.setdefault(sets.top(group.node), []).append(group)
    best = {}  # {node: ((rank, strength, depth, full name), full name)}

    def offer(node, rank, strength, depth, full):
        top = sets.top(node)
        key = (rank, strength, depth, full)
        if top not in best or key < best[top][0]:
            best[top] = (key, full)

    # (a net of a bus is called as the bus is; the labels on its wires count only where no bus has a name)
    for group in result.groups:
        use = group.use
        depth = use.path.count("/")
        for strength, text, everywhere in drivers[id(group)] + [(SHEET_PIN, pin.text, False) for _box, pin in group.sheet_pins]:
            if group.bus:
                for one in members(text, aliases):
                    node = names.get(("b", id(group), text, one))
                    if node is not None:
                        offer(node, 0 if everywhere else 1, strength, depth, one if everywhere else use.prefix + _escape(one))
            else:
                offer(group.node, 0 if everywhere else 2, strength, depth, text if everywhere else use.prefix + _escape(text))

    counts = {}  # how often a part has a pin of that name
    for group in result.groups:
        for pin in group.pins:
            if pin.named:
                key = (pin.called, pin.pin.name)
                counts.setdefault(key, set()).add(pin.pin.number)
    made_up = {}
    for node, groups in nets.items():
        if node in best:
            continue
        pins = [pin for group in groups for pin in group.pins if pin.is_part]
        flagged = any(group.no_connects for group in groups)
        lonely = flagged or len({(pin.reference, pin.pin.number, pin.symbol.uid) for pin in pins}) == 1
        offers = [_pin_net(pin, len(counts.get((pin.called, pin.pin.name), ())) > 1, lonely) for pin in pins]
        if offers:
            text = min(offers, key=lambda text: ("-Pad" in text, text))
            made_up[text] = made_up.get(text, -1) + 1
            best[node] = (None, "%s_%d" % (text, made_up[text]) if made_up[text] else text)  # (two parts with one name)
    for node, groups in nets.items():
        name = best[node][1] if node in best else ""
        for group in groups:
            group.net = name
    for group in result.groups:
        if group.bus:
            for text in [text for _s, text, _g in drivers[id(group)]] + [pin.text for _box, pin in group.sheet_pins]:
                for one in members(text, aliases):
                    node = names.get(("b", id(group), text, one))
                    found = best.get(sets.top(node)) if node is not None else None
                    group.nets[one] = group.nets.get(one) or (found[1] if found else group.use.prefix + _escape(one))


def _collect(result, schematic):
    """The parts, and the pins of every net."""
    nodes, seen = {}, set()
    count, crossed = {}, set()
    for group in result.groups:
        count.setdefault(group.net, set()).update((group.use.path, pin.symbol.uid, pin.x, pin.y) for pin in group.pins)
        if group.no_connects:
            crossed.add(group.net)
    for group in result.groups:
        flagged = bool(group.no_connects)
        open_ = group.net in crossed and len(count[group.net]) == 1  # (wherever the cross is on the net)
        if group.bus:
            for label in group.labels:
                if label.kind != "class":
                    result.buses[label.text if label.kind == "global" else group.use.prefix + label.text] = list(group.nets.values())
            continue
        for label in group.labels:
            if label.kind == "class":
                many = result.classes.setdefault(group.net, [])
                for one in label.fields:
                    if one.name.lower() in ("netclass", "net class") and one.value and one.value not in many:
                        many.append(one.value)
        for pin in group.pins:
            if not pin.is_part:
                continue
            for number in pin_numbers(pin.pin.number):
                if flagged:
                    result.no_connects.add((pin.reference, number))
                if (group.net, pin.reference, number) not in seen:
                    seen.add((group.net, pin.reference, number))
                    result.pads.setdefault((pin.reference, number), group.net)
                    if not group.use.says(pin.symbol, "on_board"):
                        continue
                    kind = pin.kind + ("+no_connect" if open_ else "")
                    nodes.setdefault(group.net, []).append((pin.reference, number, kind, pin.name))
    result.classes = {net: many for net, many in result.classes.items() if many and net}
    for name in sorted(nodes, key=natural):
        result.nets[name] = sorted(nodes[name], key=lambda n: (natural(n[0]), natural(n[1])))
    _parts(result, schematic)


_KNOWN = ("reference", "value", "footprint", "datasheet", "description")


def _parts(result, schematic):
    placed = {}
    for use in result.uses:
        for symbol in use.sheet.symbols:
            drawn = drawing(schematic, symbol)
            reference = reference_of(symbol, use.path)
            if reference.startswith("#") or (drawn is not None and drawn.power):
                continue
            placed.setdefault(reference, []).append((use, symbol, unit_of(symbol, use.path), drawn))
    for reference in sorted(placed, key=natural):
        many = sorted(placed[reference], key=lambda one: one[2])
        # (units on several sheets: the one on the lowest page stands for the part, as in KiCad)
        use, symbol, _unit, _drawn = min(many, key=lambda one: (natural(one[0].page), one[2]))
        base = use.short.rstrip("/")
        part = PartInfo(
            reference,
            path=base + "/" + symbol.uid,
            paths=[one[0].short.rstrip("/") + "/" + one[1].uid for one in many],
            sheet_name=use.name,
            sheet_file=use.file,
            symbol=symbol.symbol,
            placed=[one[:3] for one in many],
            fitted=all(one[0].says(one[1], "fitted") for one in many),
            in_bom=all(one[0].says(one[1], "in_bom") for one in many),
            on_board=all(one[0].says(one[1], "on_board") for one in many),
            in_positions=all(one[1].in_positions for one in many),
        )
        for _use, one, _unit, _drawn in many:
            part.value = part.value or textvars.expand(m.field_value(one, "Value"), None, one).strip()
            part.footprint = part.footprint or m.field_value(one, "Footprint")
            part.datasheet = part.datasheet or m.field_value(one, "Datasheet")
            part.description = part.description or m.field_value(one, "Description")
            for each in one.fields:
                if each.name.lower() not in _KNOWN:
                    part.fields.setdefault(each.name, each.value)
        drawn = many[0][3]
        if drawn is not None:
            seen = set()
            for pin in drawn.pins:
                for number in pin_numbers(pin.number):
                    if number not in seen and pin.body in (0, symbol.body):
                        seen.add(number)
                        part.pins.append((number, pin.name, pin.kind))
        result.parts[reference] = part
