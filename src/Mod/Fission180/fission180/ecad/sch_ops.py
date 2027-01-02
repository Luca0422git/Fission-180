# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person (the schematic editor) or the AI tools do on a schematic: place, move, wire, label, delete, copy.

Every function takes the Design first and the sheet as its file name (a key of Schematic.sheets; None: the root), changes
the design and returns a Did: what was added, changed and removed, and sentences for the person. Lengths in nm, y down.

Wires stay tidy by themselves: straight pieces, joined where nothing is between them, split where a third one meets, with
the dot (junction) there and nowhere else. An end put on the middle of a wire, or a pin that lands there, is joined with a
dot at once (Fusion does it, KiCad does not); two wires that only cross are not joined."""

import bisect
import heapq
from dataclasses import dataclass, field

from . import annotate, netlist, parts, place, units
from . import model as m
from . import shelf as lending
from ..i18n import tr, trn

GRID = 1_270_000  # KiCad's and Fusion's symbols have their pins on it (2.54 mm mostly, 1.27 at least)


class NotPossible(ValueError):
    """The sentence says why; nothing was changed."""


@dataclass
class Did:
    """What a step did. `added`, `changed`, `removed`: the things themselves; `notes`: sentences for the person;
    `board`: sync.Changes, where the board was brought along."""

    sheet: str = ""
    added: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    board: object = None

    @property
    def thing(self):
        """The one that was made (or changed)."""
        many = self.added or self.changed
        return many[0] if many else None

    @property
    def uids(self):
        return [one.uid for one in self.added + self.changed]

    def __bool__(self):
        return bool(self.added or self.changed or self.removed)


# ------------------------------------------------------------------------------------------------------- finding
LISTS = ("symbols", "wires", "entries", "junctions", "no_connects", "labels", "sheets", "graphics")


def sheet_of(design, sheet=None):
    """The Sheet of a file name (None: the root)."""
    name = sheet or design.schematic.root
    try:
        return design.schematic.sheets[name]
    except KeyError:
        raise NotPossible(tr("There is no sheet {name} in this schematic.", name=name)) from None


def paths_of(design, sheet=None):
    """The places in the hierarchy where a sheet is used; the first is where a function without `path` acts."""
    name = sheet or design.schematic.root
    return [use.path for use in netlist.uses(design.schematic) if use.file == name]


def find(design, uid):
    """(sheet file name, the thing, the list it is in) by its uid, or None. Pins of sheet boxes count."""
    for name, sheet in design.schematic.sheets.items():
        for key in LISTS:
            many = getattr(sheet, key)
            for one in many:
                if one.uid == uid:
                    return name, one, many
        for box in sheet.sheets:
            for pin in box.pins:
                if pin.uid == uid:
                    return name, pin, box.pins
    return None


def symbol_called(design, reference):
    """[(sheet file name, sheet path, SheetSymbol)] with that reference (more than one: its units)."""
    low, out = reference.lower(), []
    for use in netlist.uses(design.schematic):
        for symbol in use.sheet.symbols:
            if netlist.reference_of(symbol, use.path).lower() == low:
                out.append((use.file, use.path, symbol))
    return out


def pin_places(design, symbol, unit=None):
    """[(Pin, x, y)] of a placed symbol, on the sheet."""
    drawn = netlist.drawing(design.schematic, symbol)
    return place.pins_of(symbol, drawn) if drawn else []


def pin_place(design, reference, number):
    """(sheet file name, x, y) of a part's pin by its number or, where only one has it, its name; NotPossible else."""
    found = symbol_called(design, reference)
    if not found:
        raise NotPossible(tr("There is no part {reference} in the schematic.", reference=reference))
    number = str(number)
    by_number, by_name = [], []
    for name, _path, symbol in found:
        for pin, x, y in pin_places(design, symbol):
            if number == pin.number or number in netlist.pin_numbers(pin.number):
                by_number.append((name, x, y))
            elif pin.name.lower() == number.lower():
                by_name.append((name, x, y))
    if by_number:
        return by_number[0]
    if len(set(by_name)) == 1:
        return by_name[0]
    if by_name:
        raise NotPossible(trn("{reference} has {n} pin called {name}: give the pin's number.", "{reference} has {n} pins called {name}: give the pin's number.", len(by_name), reference=reference, name=number))
    raise NotPossible(tr("{reference} has no pin {number}.", reference=reference, number=number))


def attached(design, sheet=None):
    """Where something can be joined: {(x, y): [(kind, thing)]}, kind "wire", "pin", "sheet_pin", "label", "junction",
    "no_connect", "entry"; a wire stands at both its ends, a pin as (SheetSymbol, Pin)."""
    here = sheet_of(design, sheet)
    out = {}

    def add(x, y, kind, one):
        out.setdefault((x, y), []).append((kind, one))

    for wire in here.wires:
        for x, y in (wire.points[0], wire.points[-1]):
            add(x, y, "wire", wire)
    for symbol in here.symbols:
        for pin, x, y in pin_places(design, symbol):
            add(x, y, "pin", (symbol, pin))
    for box in here.sheets:
        for pin in box.pins:
            add(pin.x, pin.y, "sheet_pin", pin)
    for label in here.labels:
        add(label.x, label.y, "label", label)
    for one in here.junctions:
        add(one.x, one.y, "junction", one)
    for one in here.no_connects:
        add(one.x, one.y, "no_connect", one)
    for one in here.entries:
        add(one.x, one.y, "entry", one)
        add(one.x + one.dx, one.y + one.dy, "entry", one)
    return out


# --------------------------------------------------------------------------------------------------- tidy wires
def _flat(wire):
    """"h", "v" or "" (slanted)."""
    (x1, y1), (x2, y2) = wire.points
    return "h" if y1 == y2 else "v" if x1 == x2 else ""


def _same_look(one, two):
    return (one.bus, one.width, one.line, one.color) == (two.bus, two.width, two.line, two.color)


class _Tidy:
    """Puts the wires in order round what a step has touched, and leaves the rest of the sheet as it is."""

    def __init__(self, design, sheet, did):
        self.design, self.sheet, self.did = design, sheet, did
        self.here = sheet_of(design, sheet)

    def run(self, wires=(), spots=()):
        """`wires`: new or changed ones; `spots`: further places where something came or went."""
        touched = [one for one in wires if one in self.here.wires]
        self.touched = {one.uid for one in touched}
        spots = set(spots)
        for wire in touched:
            spots.update(tuple(p) for p in wire.points)
        for wire in list(self.here.wires):
            if wire.uid in self.touched and wire.points[0] == wire.points[1]:
                self._drop(wire)
        self._overlaps()
        spots |= self._joints(spots)
        self._dots(spots)
        self._merge(spots)
        return self.did

    def _drop(self, wire):
        self.here.wires.remove(wire)
        if wire in self.did.added:
            self.did.added.remove(wire)
        else:
            if wire in self.did.changed:
                self.did.changed.remove(wire)
            self.did.removed.append(wire)

    def _edit(self, wire, points):
        wire.points = [tuple(p) for p in points]
        self.touched.add(wire.uid)
        if wire not in self.did.added and wire not in self.did.changed:
            self.did.changed.append(wire)

    def _overlaps(self):
        """Wires that lie on one another become one."""
        again = True
        while again:
            again = False
            for wire in [one for one in self.here.wires if one.uid in self.touched]:
                way = _flat(wire)
                if not way:
                    continue
                k = 0 if way == "h" else 1
                low, high = sorted(p[k] for p in wire.points)
                line = wire.points[0][1 - k]
                for other in self.here.wires:
                    if other is wire or other.bus != wire.bus or _flat(other) != way or other.points[0][1 - k] != line:
                        continue
                    a, b = sorted(p[k] for p in other.points)
                    if min(b, high) > max(a, low):
                        ends = [min(a, low), max(b, high)]
                        points = [(e, line) if way == "h" else (line, e) for e in ends]
                        keep, gone = (other, wire) if wire in self.did.added else (wire, other)
                        self._edit(keep, points)
                        self._drop(gone)
                        again = True
                        break
                if again:
                    break

    def _joints(self, spots):
        """Splits wires where an end, a pin or a dot lies on their middle; returns those places."""
        ends = attached(self.design, self.sheet)
        out = set()
        queue = [one for one in self.here.wires]
        rows = None
        if spots:  # (the untouched wires matter only where they run through one of the spots)
            lines = netlist.Lines([(i, w) for i, w in enumerate(queue)])
            rows = {i for x, y in spots for i in lines.at(x, y)}
        for index, wire in enumerate(queue):
            mine = wire.uid in self.touched
            if not mine and (rows is None or index not in rows):
                continue
            (x1, y1), (x2, y2) = wire.points
            cuts = []
            if mine:
                candidates = self._near(ends, wire)
            else:
                candidates = [spot for spot in spots if netlist.on_line(spot[0], spot[1], x1, y1, x2, y2)]
            for x, y in candidates:
                if (x, y) in ((x1, y1), (x2, y2)):
                    continue
                kinds = [k for k, one in ends.get((x, y), ()) if not (k == "wire" and one.bus != wire.bus)]
                if any(k in ("wire", "pin", "sheet_pin", "junction") for k in kinds) and not (
                    wire.bus and all(k in ("pin", "entry", "label", "no_connect") for k in kinds)
                ):
                    cuts.append((x, y))
            if not cuts:
                continue
            out.update(cuts)
            cuts.sort(key=lambda p: (abs(p[0] - x1) + abs(p[1] - y1)))
            chain = [(x1, y1)] + cuts + [(x2, y2)]
            self._edit(wire, chain[:2])
            for one, two in zip(chain[1:], chain[2:]):
                piece = m.Wire([one, two], wire.bus, wire.width, wire.line, wire.color)
                self.here.wires.append(piece)
                self.did.added.append(piece)
                self.touched.add(piece.uid)
        return out

    @staticmethod
    def _near(ends, wire):
        (x1, y1), (x2, y2) = wire.points
        low_x, high_x, low_y, high_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
        return [
            (x, y)
            for x, y in ends
            if low_x <= x <= high_x and low_y <= y <= high_y and netlist.on_line(x, y, x1, y1, x2, y2)
        ]

    def _dots(self, spots):
        """A dot where three or more meet, none where not."""
        ends = attached(self.design, self.sheet)
        lines = netlist.Lines(list(enumerate(self.here.wires)))
        for x, y in spots:
            there = ends.get((x, y), [])
            arms = {True: 0, False: 0}
            for kind, one in there:
                if kind == "wire":
                    arms[one.bus] += 1
                elif kind in ("pin", "sheet_pin"):
                    arms[False] += 1
            wires = sum(1 for kind, _one in there if kind == "wire")
            through = [
                self.here.wires[i] for i in lines.at(x, y) if (x, y) not in map(tuple, self.here.wires[i].points)
            ]
            for one in through:
                arms[one.bus] += 2
            dots = [one for kind, one in there if kind == "junction"]
            want = max(arms.values()) >= 3 and (wires > 0 or (through and arms[False] >= 3 and there))
            if want and not wires and not dots:  # (two that only cross are not joined; a pin on the middle is)
                want = any(kind in ("pin", "sheet_pin") for kind, _one in there)
            if want and not dots:
                dot = m.Junction(x, y)
                self.here.junctions.append(dot)
                self.did.added.append(dot)
            for dot in dots[1:] if want else dots:
                self.here.junctions.remove(dot)
                if dot in self.did.added:
                    self.did.added.remove(dot)
                else:
                    self.did.removed.append(dot)

    def _merge(self, spots):
        """Two straight pieces that meet end to end with nothing else there become one."""
        ends = attached(self.design, self.sheet)
        for spot in spots:
            there = ends.get(spot, [])
            pieces = [one for kind, one in there if kind == "wire"]
            if len(pieces) != 2 or any(kind not in ("wire", "label", "no_connect") for kind, _one in there):
                continue
            one, two = pieces
            if one is two or one not in self.here.wires or two not in self.here.wires or not _same_look(one, two):
                continue
            a = one.points[1] if one.points[0] == spot else one.points[0]
            b = two.points[1] if two.points[0] == spot else two.points[0]
            if a == b or not netlist.on_line(spot[0], spot[1], a[0], a[1], b[0], b[1]):
                continue
            if _flat(one) != _flat(two) or (not _flat(one) and not _straight(a, spot, b)):
                continue
            keep, gone = (two, one) if one in self.did.added else (one, two)
            self._edit(keep, [a, b])
            self._drop(gone)
            for point in (a, b):  # (the list of ends follows)
                ends[point] = [(k, keep if w is gone else w) for k, w in ends.get(point, [])]


def _straight(a, b, c):
    return (b[0] - a[0]) * (c[1] - b[1]) == (b[1] - a[1]) * (c[0] - b[0])


def tidy(design, sheet=None):
    """The whole sheet's wires put in order (Clean Up). Changes no connection of a drawing made here; a KiCad sheet where a
    pin lies unjoined on the middle of a wire gets joined: so it is never done by itself on an opened file."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    spots = set(attached(design, sheet))
    return _Tidy(design, did.sheet, did).run(list(here.wires), spots)


# -------------------------------------------------------------------------------------------------------- wires
def corners(points, first="h", free=False):
    """The chain with a corner put in wherever two points are neither level nor upright. `first`: "h": across first."""
    out = [tuple(points[0])]
    for x, y in points[1:]:
        px, py = out[-1]
        if not free and x != px and y != py:
            out.append((x, py) if first == "h" else (px, y))
        out.append((x, y))
    return [p for i, p in enumerate(out) if i == 0 or p != out[i - 1]]


def wire(design, points, sheet=None, bus=False, first="h", free=False, width=0, line="", color=""):
    """A wire (or bus) along the points, with right angles unless `free`; joined to what it ends on or runs over the end of."""
    chain = corners(points, first, free)
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    if len(chain) < 2:
        raise NotPossible(tr("A wire needs two different points."))
    if not bus:
        did.notes += _what_it_joins(design, did.sheet, chain, points)
    made = [m.Wire([a, b], bus, width, line, color) for a, b in zip(chain, chain[1:])]
    here.wires += made
    did.added += made
    return _Tidy(design, did.sheet, did).run(made)


def _strangers(design, sheet, wires, chains):
    """The first net other than that of `wires` a wire along one of the chains would be joined to, as words, or ""."""
    use = next((one for one in netlist.uses(design.schematic) if one.file == sheet), None)
    if use is None:
        return ""
    mine = {id(one) for one in wires}
    for group in netlist.groups_on(design.schematic, use):
        if any(id(one) in mine for one in group.wires) or not any(_meets(group, chain) for chain in chains):
            continue
        if group.pins:
            pin = group.pins[0]
            return tr("pin {number} of {reference}", number=pin.pin.number, reference=pin.reference)
        return tr("another net")
    return ""


def split_way(wire, x, y, side="b", free=False):
    """The way of a wire that is split and led over (x, y): its two ends stay. With right angles the part up to the end `side`
    ("a": the first, "b": the second) goes along; `free`: straight to the point and on."""
    a, b = (tuple(p) for p in wire.points)
    way = _flat(wire)
    if free or not way:
        chain = [a, (x, y), b]
    else:
        if side == "a":
            a, b = b, a
        if way == "h":
            low, high = sorted((a[0], b[0]))
            x = min(max(x, low), high)
            chain = [a, (x, a[1]), (x, y), (b[0], y), b]
        else:
            low, high = sorted((a[1], b[1]))
            y = min(max(y, low), high)
            chain = [a, (a[0], y), (x, y), (x, b[1]), b]
        if side == "a":
            chain.reverse()
    return [p for n, p in enumerate(chain) if n == 0 or p != chain[n - 1]]


def split(design, uid, x, y, sheet=None, side="b", free=False):
    """Split: a wire gets a corner and runs over (x, y); see split_way. What it is joined to stays the same."""
    file, wire, _many = find(design, uid) or (None, None, None)
    if not isinstance(wire, m.Wire):
        raise NotPossible(tr("Click a wire."))
    file, did = sheet or file, Did(file)
    here = sheet_of(design, file)
    chain = split_way(wire, x, y, side, free)
    if len(chain) < 3 or all(netlist.on_line(p[0], p[1], *wire.points[0], *wire.points[1]) for p in chain):
        raise NotPossible(tr("Click beside the wire: the corner goes there."))
    old = [tuple(p) for p in wire.points]
    if any(_on_chain([old[0], old[1]], p.x, p.y) and (p.x, p.y) not in old for p in here.entries):
        raise NotPossible(tr("Nets come out of this bus here: take them off first."))
    other = "" if wire.bus else _strangers(design, file, [wire], [chain])
    if other:
        raise NotPossible(tr("There it would be joined to {other}. Choose another place.", other=other))
    for label in here.labels:  # (a name on the wire goes along with it)
        if _on_chain(old, label.x, label.y) and not _on_chain(chain, label.x, label.y):
            spot = (label.x, y) if _flat(wire) == "h" else (x, label.y) if _flat(wire) else (x, y)
            label.x, label.y = spot if _on_chain(chain, *spot) else (x, y)
            did.changed.append(label)
    wire.points = [chain[0], chain[1]]
    did.changed.append(wire)
    made = [m.Wire([p, q], wire.bus, wire.width, wire.line, wire.color) for p, q in zip(chain[1:], chain[2:])]
    here.wires += made
    did.added += made
    return _Tidy(design, file, did).run([wire] + made)


def _corner(design, sheet, x, y):
    """The two wires, level and upright, whose corner is at a place where nothing else ends."""
    there = attached(design, sheet).get((x, y), [])
    pieces = [one for kind, one in there if kind == "wire"]
    if len(pieces) == 2 and {_flat(one) for one in pieces} == {"h", "v"}:
        if len(there) > 2:
            raise NotPossible(tr("Something is joined at this corner: it stays as it is."))
        return pieces
    raise NotPossible(tr("Click a corner of a wire."))


def _far_end(wire, x, y):
    return tuple(wire.points[1] if tuple(wire.points[0]) == (x, y) else wire.points[0])


def miter(design, x, y, size=2_540_000, sheet=None):
    """Miter: the corner at (x, y) is cut off at 45 degrees, `size` from it (less where a wire is shorter)."""
    sheet = sheet or design.schematic.root
    here, did = sheet_of(design, sheet), Did(sheet)
    one, two = _corner(design, sheet, x, y)
    ends = [_far_end(wire, x, y) for wire in (one, two)]
    size = min([size] + [abs(px - x) + abs(py - y) for px, py in ends])
    if size <= 0:
        raise NotPossible(tr("The size must be more than nothing."))
    cut = [(x + (px > x) * size - (px < x) * size, y + (py > y) * size - (py < y) * size) for px, py in ends]
    other = "" if one.bus else _strangers(design, sheet, [one, two], [cut])
    if other:
        raise NotPossible(tr("There it would be joined to {other}.", other=other))
    for wire, end, spot in zip((one, two), ends, cut):
        if end == spot:
            here.wires.remove(wire)
            did.removed.append(wire)
        else:
            wire.points = [end, spot]
            did.changed.append(wire)
    made = m.Wire(cut, one.bus, one.width, one.line, one.color)
    here.wires.append(made)
    did.added.append(made)
    return did


def sharpen(design, uid):
    """The other way round: a slanted piece between a level and an upright wire becomes their corner again."""
    sheet, wire, _many = find(design, uid) or (None, None, None)
    if not isinstance(wire, m.Wire) or _flat(wire):
        raise NotPossible(tr("Click a corner of a wire."))
    here, ends = sheet_of(design, sheet), attached(design, sheet)
    arms = {}
    for spot in map(tuple, wire.points):
        others = [one for kind, one in ends.get(spot, []) if one is not wire]
        if len(others) != 1 or not isinstance(others[0], m.Wire) or not _flat(others[0]):
            raise NotPossible(tr("This piece is not a corner that was cut off."))
        arms[_flat(others[0])] = (others[0], spot)
    if len(arms) != 2:
        raise NotPossible(tr("This piece is not a corner that was cut off."))
    corner = arms["v"][1][0], arms["h"][1][1]
    other = "" if wire.bus else _strangers(design, sheet, [wire], [[arms["h"][1], corner, arms["v"][1]]])
    if other:
        raise NotPossible(tr("There it would be joined to {other}.", other=other))
    did = Did(sheet, removed=[wire])
    here.wires.remove(wire)
    for one, spot in arms.values():
        one.points = [_far_end(one, *spot), corner]
        did.changed.append(one)
    return _Tidy(design, sheet, did).run([one for one, _spot in arms.values()])


def _what_it_joins(design, sheet, chain, given):
    """The sentences for a wire about to be drawn: nets that become one, and pins that merely lie under it."""
    here, notes = sheet_of(design, sheet), []
    use = next((one for one in netlist.uses(design.schematic) if one.file == sheet), None)
    if use is None:
        return []
    met = [g for g in netlist.groups_on(design.schematic, use) if not g.bus and _meets(g, chain)]
    if len(met) < 2:
        return []
    nets = netlist.build(design.schematic)
    names = []
    for group in met:
        name = next((one.net for one in nets.groups if one.use.path == use.path and set(one.uids()) & set(group.uids())), "")
        made_up = name.startswith(("Net-(", "unconnected-("))
        if name and name not in names and len(nets.nets.get(name, ())) >= (2 if made_up else 1):
            names.append(name)
    if len(names) > 1:
        first = names[0]
        for name in names[1:-1]:
            first = tr("{nets}, net {net}", nets=first, net=name)
        notes.append(tr("This joined net {nets} and net {net}.", nets=first, net=names[-1]))
    ends = {tuple(chain[0]), tuple(chain[-1])} | {tuple(p) for p in given}
    under = []
    for placed in here.symbols:
        for pin, x, y in pin_places(design, placed):
            if (x, y) not in ends and _on_chain(chain, x, y):
                under.append("%s.%s" % (netlist.reference_of(placed, use.path), pin.number))
    if under:
        notes.append(tr("The wire runs over {pins} and is joined to it.", pins=m.and_all(under)))
    return notes


def _on_chain(chain, x, y):
    return any(netlist.on_line(x, y, a[0], a[1], b[0], b[1]) for a, b in zip(chain, chain[1:]))


def _spots_of(group):
    out = {(one.x, one.y) for one in group.pins + group.labels + group.junctions + group.no_connects}
    out |= {(pin.x, pin.y) for _box, pin in group.sheet_pins}
    return out | {tuple(p) for one in group.wires for p in one.points}


def _meets(group, chain):
    """Whether a wire along the chain is joined to the group: at an end or pin of it, or by a corner on one of its wires."""
    if any(_on_chain(chain, x, y) for x, y in _spots_of(group)):
        return True
    return any(netlist.on_line(x, y, *w.points[0], *w.points[-1]) for w in group.wires for x, y in chain)


def connect(design, one, two, sheet=None, first="h"):
    """A wire from pin to pin; each a (reference, pin number or name) or a point (x, y). It goes round other pins, wires' ends
    and symbols. Where there is no way, and for pins on two different sheets, both get a global label of one name instead
    (Did.notes says so)."""
    ends = []
    for end in (one, two):
        if isinstance(end[0], str):
            ends.append(pin_place(design, end[0], end[1]))
        else:
            ends.append((sheet or design.schematic.root, end[0], end[1]))
    nets = netlist.build(design.schematic)
    same_sheet = ends[0][0] == ends[1][0]
    if same_sheet:
        if ends[0] == ends[1]:
            raise NotPossible(tr("These two are at the same place: they are joined already."))
        route = way(design, nets, ends[0][0], ends[0][1:], ends[1][1:], first)
        if route:
            return wire(design, route, ends[0][0])
    name = next((n for end in (one, two) if isinstance(end[0], str) and (n := _given_name(nets, *end))), None)
    if name is None:
        base = "%s_%s" % (one[0], one[1]) if isinstance(one[0], str) else "N_%d" % (len(nets.nets) + 1)
        taken = {text.text for here in design.schematic.sheets.values() for text in here.labels} | set(nets.nets)
        name, count = base, 1
        while name in taken:
            count += 1
            name = "%s_%d" % (base, count)
    did = Did(ends[0][0])
    for file, x, y in ends:
        did.added += label(design, name, x, y, file, angle=_outward(design, file, x, y)).added
    if same_sheet:
        did.notes.append(m.Fact(tr("There is no free way for a wire: joined by the net name {name}.", name=name)))
    else:
        did.notes.append(m.Fact(tr("The two are on different sheets: joined by the net name {name}.", name=name)))
    return did


def _outward(design, file, x, y):
    """The angle of a label at a pin that reads away from the symbol."""
    for placed in sheet_of(design, file).symbols:
        for _pin, tip, foot in _leads(design, placed):
            if tip == (x, y) and tip != foot:
                dx, dy = tip[0] - foot[0], tip[1] - foot[1]
                return (0 if dx > 0 else 180) if abs(dx) >= abs(dy) else (270 if dy > 0 else 90)
    return 0


def _leads(design, placed):
    """[(Pin, its open end, where it meets the body)] on the sheet."""
    matrix, out = place.symbol_matrix(placed), []
    for pin, x, y in pin_places(design, placed):
        dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}.get(int(pin.angle) % 360, (0, 0))
        out.append((pin, (x, y), tuple(place.apply(matrix, pin.x + dx * pin.length, pin.y + dy * pin.length))))
    return out


_ROOM = 24 * GRID  # how far round the two ends a way is looked for
_TRIES = 5_000


class _Obstacles:
    """What a new wire between two places of a sheet has to keep off."""

    def __init__(self, design, nets, sheet, start, end):
        here = sheet_of(design, sheet)
        own_spots, own_wires, count = {}, {}, 0
        for use in nets.uses:
            if use.file != sheet:
                continue
            count += 1
            groups = [g for g in nets.groups if g.use.path == use.path and not g.bus]
            mine = {g.net for g in groups if any(_meets(g, [p, p]) for p in (start, end))}
            spots = {spot for g in groups if g.net in mine for spot in _spots_of(g)}
            for spot in spots:
                own_spots[spot] = own_spots.get(spot, 0) + 1
            for uid in {w.uid for g in groups if g.net in mine for w in g.wires}:
                own_wires[uid] = own_wires.get(uid, 0) + 1
        own = {spot for spot, n in own_spots.items() if n == count} | {start, end}
        self.rows, self.columns = {}, {}  # foreign places, by y and by x
        for x, y in attached(design, sheet):
            if (x, y) not in own:
                self.rows.setdefault(y, []).append(x)
                self.columns.setdefault(x, []).append(y)
        for many in list(self.rows.values()) + list(self.columns.values()):
            many.sort()
        self.wires = [w.points for w in here.wires if own_wires.get(w.uid) != count]
        self.boxes, self.leads = [], []
        for placed in here.symbols:
            self.boxes.append(_body(design, placed))
            self.leads += [(tip, foot) for _pin, tip, foot in _leads(design, placed)]
        self.boxes += [(box.x, box.y, box.x + box.width, box.y + box.height) for box in here.sheets]
        inside = [b for b in self.boxes if any(b[0] < x < b[2] and b[1] < y < b[3] for x, y in (start, end))]
        self.boxes = [b for b in self.boxes if b not in inside]  # (a pin that ends inside its drawing has to get out)
        self.texts = [bounds_of(design, one) for one in here.labels]
        self.area = tuple(min(start[k], end[k]) - _ROOM for k in (0, 1)) + tuple(max(start[k], end[k]) + _ROOM for k in (0, 1))
        self.wires = [w for w in self.wires if self._near(_box(w))]
        self.leads = [w for w in self.leads if self._near(_box(w))]
        self.boxes = [box for box in self.boxes if self._near(box)]
        self.texts = [box for box in self.texts if self._near(box)]

    def _near(self, box):
        return box[0] <= self.area[2] and box[2] >= self.area[0] and box[1] <= self.area[3] and box[3] >= self.area[1]

    def lines(self, k, start, end):
        """The x (k = 0) or y (k = 1) where a way may run: the grid's lines round the ends and round whatever is there."""
        middle = (start[k] + end[k]) // 2 // GRID * GRID
        out, low, high = {start[k], end[k]}, self.area[k], self.area[k + 2]
        spots = self.columns if k == 0 else self.rows
        edges = [start[k], end[k], middle] + [v for v in spots if low <= v <= high]
        edges += [v for box in self.boxes + self.texts for v in (box[k], box[k + 2])]
        edges += [p[k] for wire_ in self.wires for p in wire_]
        for edge in edges:
            for step in range(-3, 4):
                line = (edge + step * GRID) // GRID * GRID
                if low <= line <= high:
                    out.add(line)
        return sorted(out)

    def step(self, a, b):
        """The price of the straight piece from a to b beyond its length; None: not possible."""
        k = 0 if a[1] == b[1] else 1
        line, low, high = a[1 - k], min(a[k], b[k]), max(a[k], b[k])
        spots = (self.rows if k == 0 else self.columns).get(line, ())
        at = bisect.bisect_left(spots, low)
        if at < len(spots) and spots[at] <= high:
            return None
        price = 0
        for p, q in self.wires:
            if p[1 - k] == q[1 - k] == line and min(p[k], q[k]) < high and max(p[k], q[k]) > low:
                return None
            if min(p[1 - k], q[1 - k]) <= line <= max(p[1 - k], q[1 - k]) and low < p[k] <= high and p[k] == q[k]:
                price += 3 * GRID  # (crossing is allowed)
        for p, q in self.leads:
            if p[1 - k] == q[1 - k] == line:
                if min(p[k], q[k]) < high and max(p[k], q[k]) > low:
                    return None
            elif p[k] == q[k] and low <= p[k] <= high and min(p[1 - k], q[1 - k]) < line < max(p[1 - k], q[1 - k]):
                return None
        for box in self.boxes:
            if box[k] < high and box[k + 2] > low:
                if box[1 - k] < line < box[3 - k]:
                    return None
                if line in (box[1 - k], box[3 - k]):
                    price += 4 * GRID
        for box in self.texts:
            if box[k] < high and box[k + 2] > low and box[1 - k] < line < box[3 - k]:
                price += 2 * GRID
        return price

    def corner(self, x, y):
        """Whether a corner may stand here: on the middle of a foreign wire it would be joined to it."""
        return not any(netlist.on_line(x, y, *p, *q) for p, q in self.wires)


def way(design, nets, sheet, start, end, first="h"):
    """The points of a right-angled way from start to end that joins nothing else; None when there is none near by."""
    start, end = tuple(start), tuple(end)
    walls = _Obstacles(design, nets, sheet, start, end)

    xs, ys = walls.lines(0, start, end), walls.lines(1, start, end)
    goal = (bisect.bisect_left(xs, end[0]), bisect.bisect_left(ys, end[1]))
    begin = (bisect.bisect_left(xs, start[0]), bisect.bisect_left(ys, start[1]))
    turn_, best, prices, corners_, came = 4 * GRID, {}, {}, {}, {}

    def left(i, j):
        return abs(xs[i] - end[0]) + abs(ys[j] - end[1])

    queue = [(left(*begin), 0, begin, "")]
    best[(begin, "")] = 0
    tries = 0
    while queue and tries < _TRIES:
        _whole, cost, (i, j), heading_ = heapq.heappop(queue)
        if cost > best.get(((i, j), heading_), cost):
            continue
        if (i, j) == goal:
            chain, key = [], ((i, j), heading_)
            while key is not None:
                chain.append((xs[key[0][0]], ys[key[0][1]]))
                key = came.get(key)
            chain.reverse()
            return [p for n, p in enumerate(chain) if n in (0, len(chain) - 1) or not _straight(chain[n - 1], p, chain[n + 1])]
        tries += 1
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            to, heading = (i + di, j + dj), "h" if di else "v"
            if not (0 <= to[0] < len(xs) and 0 <= to[1] < len(ys)):
                continue
            a, b = (xs[i], ys[j]), (xs[to[0]], ys[to[1]])
            more = abs(a[0] - b[0]) + abs(a[1] - b[1])
            if not heading_:
                more += 0 if heading == first else 1
            elif heading != heading_:
                if a not in corners_:
                    corners_[a] = walls.corner(*a)
                if not corners_[a]:
                    continue
                more += turn_
            edge = (min(a, b), max(a, b))
            if edge not in prices:
                prices[edge] = walls.step(*edge)
            if prices[edge] is None:
                continue
            total, key = cost + more + prices[edge], (to, heading)
            if total < best.get(key, 1 << 62):
                best[key], came[key] = total, ((i, j), heading_)
                heapq.heappush(queue, (total + left(*to), total, to, heading))
    return None


def _given_name(nets, reference, number):
    name = nets.pads.get((reference, str(number)), "")
    return name if name and "/" not in name and not name.startswith(("Net-(", "unconnected-(")) else None


def entry(design, x, y, dx=2_540_000, dy=2_540_000, sheet=None):
    """A bus entry: the slanted piece between a bus at (x, y) and a wire at (x + dx, y + dy)."""
    return _add(design, sheet, "entries", m.BusEntry(x, y, dx, dy))


def _add(design, sheet, key, one, spots=()):
    did = Did(sheet or design.schematic.root)
    getattr(sheet_of(design, sheet), key).append(one)
    did.added.append(one)
    if spots:
        _Tidy(design, did.sheet, did).run((), spots)
    return did


def junction(design, x, y, sheet=None):
    """Joins the two wires that cross at (x, y)."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    numbers = netlist.Lines(list(enumerate(here.wires))).at(x, y)
    if len(numbers) < 2:
        raise NotPossible(tr("There are no two wires to join at that place."))
    if any((one.x, one.y) == (x, y) for one in here.junctions):
        return did
    dot = m.Junction(x, y)
    here.junctions.append(dot)
    did.added.append(dot)
    return _Tidy(design, did.sheet, did).run([here.wires[n] for n in numbers], [(x, y)])


def label(design, text, x, y, sheet=None, kind="global", angle=0, shape="passive"):
    """A net's name. kind "global" (as in Fusion: the same name is the same net on every sheet), "local" (this sheet only),
    "sheet" (to the pin of that name on the box above), "class" (`text`: the net class)."""
    text = text.strip()
    if not text:
        raise NotPossible(tr("A net name needs at least one character."))
    if kind not in ("global", "local", "sheet", "class"):
        raise NotPossible(tr("A label is global, local, sheet or class, not {kind}.", kind=kind))
    one = m.Label(kind, text, x, y, units.angle(angle), shape)
    if kind == "class":
        one.text, one.shape, one.length = "", "round", 2_540_000
        # its words beside the flag's head, not on the net
        dx, dy = {90: (-one.length, 0), 180: (0, one.length), 270: (one.length, 0)}.get(one.angle, (0, -one.length))
        field_ = m.Field("Netclass", text, x + dx + 1_016_000, y + dy)
        field_.style.justify = "left"
        one.fields.append(field_)
    elif kind == "local":
        one.style.vertical = "bottom"
    if kind != "class":
        one.style.justify = "right" if one.angle in (180, 270) else "left"
    return _add(design, sheet, "labels", one)


def power_flag(design, x, y, sheet=None):
    """A power flag on the net at (x, y): "power comes in here", for the ERC. Turned so that it covers the least."""
    here = sheet_of(design, sheet)
    walls = [_body(design, one) for one in here.symbols] + [bounds_of(design, one) for one in here.labels] + [_box(one.points) for one in here.wires]
    for one in here.symbols:
        walls += [_box(lead[1:]) for lead in _leads(design, one)] + [box for _text, box in field_boxes(design, one)]
    best = None
    for angle in (0, 180, 90, 270):
        did = place_part(design, "PWR_FLAG", x, y, sheet, angle=angle)
        x1, y1, x2, y2 = _body(design, did.thing)
        for _text, box in field_boxes(design, did.thing):
            x1, y1, x2, y2 = min(x1, box[0]), min(y1, box[1]), max(x2, box[2]), max(y2, box[3])
        here.symbols.remove(did.thing)
        count = sum(max(min(x2, w[2]) - max(x1, w[0]), min(y2, w[3]) - max(y1, w[1]))  # (how far they lie on each other)
                    for w in walls if x1 < w[2] and x2 > w[0] and y1 < w[3] and y2 > w[1])
        if best is None or count < best[0]:
            best = count, angle
    return place_part(design, "PWR_FLAG", x, y, sheet, angle=best[1])


def no_connect(design, x, y, sheet=None):
    """The cross that says: this pin stays open on purpose. A second one at the same place takes it away."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    for one in here.no_connects:
        if (one.x, one.y) == (x, y):
            here.no_connects.remove(one)
            did.removed.append(one)
            return did
    return _add(design, sheet, "no_connects", m.NoConnect(x, y))


def name_net(design, uid, name, scope="sheet", path=None):
    """Fusion's Name on a net. `scope`: "segment" (what hangs together here), "sheet", "all". Its labels get the name; a net
    without one gets a label. Did.notes says so when another net has that name already (the two are one net now)."""
    name = name.strip()
    if not name:
        raise NotPossible(tr("A net name needs at least one character."))
    nets = netlist.build(design.schematic)
    group = nets.group_of(uid, path)
    if group is None:
        raise NotPossible(tr("That is not a net."))
    if group.bus:
        many = [group]
    elif scope == "segment":
        many = [group]
    else:
        many = [g for g in nets.groups if g.net == group.net and not g.bus and (scope == "all" or g.use.file == group.use.file)]
    did, old = Did(group.use.file), group.net
    seen = set()
    for one in many:
        for text in one.labels:
            if text.kind != "class" and text.uid not in seen and text.text != name:
                seen.add(text.uid)
                text.text = name
                did.changed.append(text)
    if not any(text.kind != "class" for text in group.labels):
        x, y, way_ = _label_place(design, group, uid, name) if group.wires else _place_of(group) + (0,)
        did.added += label(design, name, x, y, group.use.file, angle=way_).added
    joined = [n for n in nets.nets if n != old and n.rsplit("/", 1)[-1] == name]
    if joined:
        did.notes.append(tr("{name} was there already: the two are one net now.", name=name))
    return did


def _label_place(design, group, uid, name):
    """(x, y, angle) for a net's first label: at an open end of a wire, reading away from it; else beside the wire `uid` (or another one of
    the net), where it covers the least."""
    file, here = group.use.file, sheet_of(design, group.use.file)
    joined = attached(design, file)
    wires = sorted(group.wires, key=lambda w: w.uid != uid)
    turned = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}
    tries = []  # (what the kind of place costs, x, y, angle)
    for n, one in enumerate(wires):
        (x1, y1), (x2, y2) = one.points[0], one.points[-1]
        way_ = ((x2 > x1) - (x2 < x1), (y2 > y1) - (y2 < y1))
        for (x, y), (dx, dy) in (((x1, y1), (-way_[0], -way_[1])), ((x2, y2), way_)):
            if len(joined.get((x, y), ())) < 2 and not any(netlist.on_line(x, y, *w.points[0], *w.points[-1]) for w in here.wires if w is not one):
                tries.append((0 if n == 0 else 1, x, y, turned.get((dx, dy), 0)))
        for k in range(1, 8):
            x, y = (round((a + (b - a) * k / 8) / GRID) * GRID if a != b else a for a, b in ((x1, x2), (y1, y2)))
            if netlist.on_line(x, y, x1, y1, x2, y2) and (x, y) not in ((x1, y1), (x2, y2)) and 0 in way_:
                tries += [(4 + (n > 0) + abs(k - 4) / 4, x, y, angle) for angle in ((90, 270) if way_[0] else (0, 180))]
        if n > 30:
            break
    if not tries:
        return wires[0].points[0] + (0,)
    walls = [_body(design, one) for one in here.symbols] + [bounds_of(design, one) for one in here.labels]
    walls += [(one.x, one.y, one.x + one.width, one.y + one.height) for one in here.sheets]
    for one in here.symbols:
        walls += [_box(lead[1:]) for lead in _leads(design, one)]
        walls += [box for _text, box in field_boxes(design, one)]
    walls += [_box(one.points) for one in here.wires]

    def cost(spot):
        plain, x, y, angle = spot
        box = bounds_of(design, m.Label("global", name, x, y, angle))
        dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[angle]
        box = (box[0] + (dx > 0) * GRID, box[1] + (dy > 0) * GRID, box[2] - (dx < 0) * GRID, box[3] - (dy < 0) * GRID)  # (its foot is on the wire)
        return plain + 10 * sum(1 for w in walls if box[0] < w[2] and box[2] > w[0] and box[1] < w[3] and box[3] > w[1])

    _plain, x, y, angle = min(tries, key=cost)
    return x, y, angle


def net_class(design, uid, name, path=None, spot=None):
    """Puts the whole net of `uid` into the net class `name`: a flag on the sheet says so (KiCad's net class directive), and the board's
    rules take it from there (sync.follow). A class that is not there yet is made like the first one; the first one's name (Default)
    takes the flags away. `spot`: where a new flag stands, on the net."""
    from . import board_ops

    name = name.strip()
    if not name:
        raise NotPossible(tr("A net class needs a name."))
    nets = netlist.build(design.schematic)
    group = nets.group_of(uid, path)
    if group is None or group.bus:
        raise NotPossible(tr("Only a net is in a net class.") if group is None else tr("A bus is in no net class: its nets are."))
    did, rules = Did(group.use.file), design.rules
    flags = {}
    for other in nets.groups:
        if other.net == group.net and not other.bus:
            for one in other.labels:
                if one.kind == "class" and any(f.name.lower() in ("netclass", "net class") for f in one.fields):
                    flags[one.uid] = (other.use.file, one)
    first = rules.classes[0].name if rules.classes else "Default"
    known = next((one.name for one in rules.classes if one.name.lower() == name.lower()), None)
    if known is None:
        board_ops.set_class(design, name)
        did.notes.append(m.Fact(tr("The net class {name} is new: its widths and clearances stand under Net Classes on the board.", name=name)))
    name = known or name
    keep = None
    if name != first:
        keep = next((uid_ for uid_, (file, _one) in flags.items() if file == group.use.file), next(iter(flags), None))
    for uid_, (file, one) in flags.items():
        if uid_ == keep:
            for text in one.fields:
                if text.name.lower() in ("netclass", "net class"):
                    text.value = name
            did.changed.append(one)
        else:
            labels = design.schematic.sheets[file].labels
            labels[:] = [other for other in labels if other.uid != uid_]
            did.removed.append(one)
    rules.assignments.pop(group.net, None)
    if keep is None and name != first:
        if spot is None:
            wire_ = next((w for w in group.wires if w.uid == uid), group.wires[0] if group.wires else None)
            spot = wire_.points[0] if wire_ else _place_of(group)
        did.added += label(design, name, *spot, group.use.file, kind="class").added
    return did


def _place_of(group):
    for one in group.pins:
        return one.x, one.y
    for _box, pin in group.sheet_pins:
        return pin.x, pin.y
    for one in group.junctions + group.no_connects:
        return one.x, one.y
    return 0, 0


# ------------------------------------------------------------------------------------------------------ symbols
def flat(symbol, library=None):
    """A symbol with what it takes over from the one it `extends` put in."""
    if not symbol.extends or library is None:
        return symbol.copy()
    base = next((one for one in library.symbols if one.name == symbol.extends.split(":")[-1]), None)
    if base is None:
        raise NotPossible(tr("The symbol {symbol} is drawn as {extends}, which is not in the library.", symbol=symbol.name, extends=symbol.extends))
    made = flat(base, library)
    made.name, made.library, made.extends = symbol.name, symbol.library, ""
    made.extra = [one for one in symbol.extra] or made.extra
    if symbol.pins or symbol.graphics:
        made.pins, made.graphics = symbol.copy().pins, symbol.copy().graphics
    for one in symbol.fields:
        old = m.find_field(made, one.name)
        if old is None:
            made.fields.append(one.copy())
        else:
            made.fields[made.fields.index(old)] = one.copy()
    return made


def _shelves(design, libraries):
    return [design.library] + ([parts.library()] if libraries is None else list(libraries))


def find_symbol(libraries, name):
    """(Symbol, Library) by "library:name" or a bare name, or (None, None)."""
    for library in libraries:
        for one in library.symbols:
            if one.id == name or one.name == name or "%s:%s" % (library.name, one.name) == name:
                return one, library
    return None, None


def find_footprint(libraries, name):
    for library in libraries:
        for one in library.footprints:
            if one.id == name or one.name == name or "%s:%s" % (library.name, one.name) == name:
                return one
    return None


def _keep_package(design, footprint, name):
    """Puts the footprint a pasted part brings along into the design's library; returns the name it has there (another one of
    that name is left as it is)."""
    have = design.library.footprints
    first, number = footprint.name, 1
    said = footprint.to_dict()
    while True:
        there = next((one for one in have if one.id == footprint.id), None)
        if there is None:
            have.append(footprint)
        elif there.to_dict() != said:
            footprint.name = said["name"] = "%s_%d" % (first, number)
            number += 1
            continue
        return name if footprint.name == first else footprint.id


def _keep_drawing(design, symbol, name=""):
    """Puts the drawing into the design; returns the key it has there (another copy of that name is left as it is)."""
    have = design.schematic.symbols
    first = key = name or symbol.id
    number = 1
    while key in have and have[key].to_dict() != symbol.to_dict():
        key = "%s_%d" % (first, number)
        number += 1
    if key not in have:
        have[key] = symbol
    return key


def _with_pads(symbol, pads, name):
    """The symbol with the package's pad numbers on its pins (a part whose pins and pads are not called the same)."""
    changed = {str(pin): [str(p) for p in many] for pin, many in pads.items() if [str(p) for p in many] != [str(pin)]}
    if not changed:
        return symbol, False
    for pin in symbol.pins:
        many = changed.get(pin.number)
        if many:
            pin.number = many[0] if len(many) == 1 else "[%s]" % ",".join(many)
    symbol.name = "%s_%s" % (symbol.name, "".join(c if c.isalnum() or c in "-._" else "_" for c in name))
    return symbol, True


def place_part(
    design, what, x, y, sheet=None, angle=0, mirror="", unit=1, reference=None, value=None, fields=None, footprint=None,
    libraries=None,
):
    """Places a Part or a Symbol (or its name, looked up in the design's own library, then in `libraries`; None: Fission 180's). Its drawing and, where it is
    found, its footprint are copied into the design. Without a `reference` it gets the next free one; with that of a part that
    is there it must be another unit of it. Did.thing is the SheetSymbol."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    shelves = _shelves(design, libraries)
    if isinstance(what, str):
        found = next((p for shelf in shelves for p in shelf.parts if p.name == what), None)
        if found is None:
            found, _library = find_symbol(shelves, what)
        if found is None and what in design.schematic.symbols:
            found = design.schematic.symbols[what]
        if found is None:
            found = _lent(lending.lend, what)
        if found is None:
            raise NotPossible(tr("There is no part or symbol {name} in the libraries.", name=what))
        what = found
    if isinstance(what, lending.Loan):  # (of a library on this computer: a copy comes into the design)
        from . import lib_ops

        did.notes += what.notes
        what = lib_ops.bring(design, what)
        shelves = _shelves(design, libraries)
    part = what if isinstance(what, m.Part) else None
    if part is not None:
        symbol, library = find_symbol(shelves, part.symbol)
        if symbol is None and part.symbol in design.schematic.symbols:
            symbol, library = design.schematic.symbols[part.symbol], None
        if symbol is None:
            raise NotPossible(tr("The part {part} has the symbol {symbol}, which is in no library here.", part=part.name, symbol=part.symbol))
    else:
        symbol = what
        library = next((shelf for shelf in shelves if any(one is symbol for one in shelf.symbols)), None)
    drawn = flat(symbol, library)
    if library is not None and not drawn.library:
        drawn.library = library.name
    name = drawn.id
    if part is not None:
        from . import lib_ops

        why = lib_ops.unfinished(part, drawn, find_footprint(shelves, part.footprint) if part.footprint and not footprint else None)
        if why:
            raise NotPossible(why)
    if part is not None and part.pads:
        drawn, _changed = _with_pads(drawn, part.pads, part.name)
    if unit < 1 or unit > drawn.units:
        raise NotPossible(trn("{name} has {n} unit: there is no unit {unit}.", "{name} has {n} units: there is no unit {unit}.", drawn.units, name=name, unit=unit))
    key = _keep_drawing(design, drawn)
    placed = m.SheetSymbol(
        symbol=name if key != name else key, drawn_as="" if key == name else key, x=x, y=y, angle=units.angle(angle),
        mirror=mirror, unit=unit, in_bom=drawn.in_bom, on_board=drawn.on_board, in_simulation=drawn.in_simulation,
        part=part.name if part is not None else "",
    )
    for one in drawn.fields:
        if one.name.startswith("ki_"):
            continue
        copy = one.copy()
        copy.uid = ""
        copy.x, copy.y = place.apply(place.symbol_matrix(placed), one.x, one.y)
        placed.fields.append(copy)
    if part is not None:
        m.set_field(placed, "Value", part.value or part.name)
        if part.footprint:
            m.set_field(placed, "Footprint", part.footprint, x=x, y=y)
        if part.datasheet:
            m.set_field(placed, "Datasheet", part.datasheet, x=x, y=y)
        if part.description:
            m.set_field(placed, "Description", part.description, x=x, y=y)
        for one, text in part.fields.items():
            m.set_field(placed, one, text, x=x, y=y)
    if footprint is not None:
        m.set_field(placed, "Footprint", footprint, x=x, y=y)
    if value is not None:
        m.set_field(placed, "Value", str(value))
    for one, text in (fields or {}).items():
        if m.find_field(placed, one) is None:
            m.set_field(placed, one, str(text), x=x, y=y)
        else:
            m.set_field(placed, one, str(text))
    for one in placed.fields:
        if one.name.lower() not in ("reference", "value"):
            one.hidden = True
    prefix = annotate.prefix_of(drawn)
    if drawn.power and not prefix.startswith("#"):
        prefix = "#PWR"
    paths = paths_of(design, sheet) or ["/" + here.uid]
    if reference:
        _check_unit(design, reference, placed, unit)
        for path in paths:
            placed.instances[path] = [reference, unit]
    else:
        used = annotate.taken(design)
        for path in paths:
            placed.instances[path] = [annotate.next_reference(design, prefix, used), unit]
    m.set_field(placed, "Reference", placed.instances[paths[0]][0])
    here.symbols.append(placed)
    did.added.append(placed)
    place_fields(design, placed)
    _keep_footprint(design, shelves, m.field_value(placed, "Footprint"))
    if part is not None and all(one.name != part.name for one in design.library.parts):
        design.library.parts.append(part.copy())
    return _Tidy(design, did.sheet, did).run((), [(px, py) for _p, px, py in pin_places(design, placed)])


def _lent(ask, name):
    try:
        return ask(name)
    except lending.ShelfError as exc:
        raise NotPossible(str(exc)) from None


def _keep_footprint(design, shelves, name):
    if name and find_footprint([design.library], name) is None:
        found = find_footprint(shelves[1:], name) or _lent(lending.lend_footprint, name)
        if found is not None:
            copy = found.copy()
            if ":" in name:
                copy.library = name.split(":", 1)[0]
            design.library.footprints.append(copy)


def _check_unit(design, reference, placed, unit):
    if not reference or not reference.strip() or any(c.isspace() for c in reference):
        raise NotPossible(tr("A reference is a name without spaces, like R1."))
    for _file, path, other in symbol_called(design, reference):
        if other is placed:
            continue
        if other.symbol != placed.symbol or other.drawn_as != placed.drawn_as:
            raise NotPossible(tr("{reference} is there already, and it is another part.", reference=reference))
        if netlist.unit_of(other, path) == unit:
            drawn = netlist.drawing(design.schematic, other)
            if drawn is not None and drawn.units > 1:
                raise NotPossible(tr("Unit {unit} of {reference} is there already.", unit=unit, reference=reference))
            raise NotPossible(tr("{reference} is there already.", reference=reference))


def power(design, name, x, y, sheet=None, angle=0, kind="global", libraries=None):
    """A power symbol: GND, +5V... It names the net of what it touches, on every sheet. Drawn by us unless a library has it."""
    name = name.strip()
    if not name:
        raise NotPossible(tr("A power symbol needs the net's name."))
    symbol, library = find_symbol(_shelves(design, libraries), name)
    if symbol is None or not symbol.power:
        symbol, library = power_symbol(name, kind), None
    else:
        symbol = flat(symbol, library)
    return place_part(design, symbol, x, y, sheet, angle, value=name)


def power_symbol(name, kind="global"):
    """Our own drawing: three bars for a ground, else an arrow head upwards."""
    low = name.upper()
    ground = low.endswith(("GND", "GNDA", "GNDD", "VSS", "EARTH", "GNDPWR")) or low.startswith("GND")
    negative = low.startswith("-") or low in ("VEE", "VSS")
    u = 635_000
    line = lambda *pts: m.Graphic("polyline", [(px * u, py * u) for px, py in pts], width=0, unit=0, body=1)  # noqa: E731
    if ground:
        graphics = [line((0, 0), (0, -2)), line((-2, -2), (2, -2)), line((-1.2, -3), (1.2, -3)), line((-0.4, -4), (0.4, -4))]
        for one in graphics:
            one.points = [(int(px), int(py)) for px, py in one.points]
    elif negative:
        graphics = [line((0, 0), (0, -4)), line((-1, -2), (0, -4), (1, -2))]
    else:
        graphics = [line((0, 0), (0, 4)), line((-1, 2), (0, 4), (1, 2))]
    down = ground or negative
    made = m.Symbol(
        name=name.replace(":", "_"), library="power", power=kind, in_bom=False, on_board=True, graphics=graphics,
        pins=[m.Pin("1", name, 0, 0, 270 if down else 90, 0, "power_in")], pin_name_offset=0, pin_names_hidden=True,
        pin_numbers_hidden=True,
    )
    m.set_field(made, "Reference", "#PWR", x=0, y=-3_810_000 if not down else 2_540_000).hidden = True
    m.set_field(made, "Value", name, x=0, y=-3_810_000 if down else 3_810_000)
    for one in ("Footprint", "Datasheet"):
        m.set_field(made, one, "")
    m.set_field(made, "Description", tr("Power symbol: gives its net the name {name}", name=name))
    return made


def _body(design, placed):
    """The box (x1, y1, x2, y2) of a placed symbol's drawing without its texts, on the sheet."""
    drawn = netlist.drawing(design.schematic, placed)
    points = []
    if drawn is not None:
        for one in drawn.graphics:
            if one.unit in (0, placed.unit) and one.body in (0, placed.body) and one.kind != "text":
                points += _reach(one)
        if not points:
            points = [(pin.x, pin.y) for pin, _x, _y in place.pins_of(placed, drawn)]
    matrix = place.symbol_matrix(placed)
    return _box([place.apply(matrix, px, py) for px, py in points] or [(placed.x, placed.y)])


def body_of(design, one):
    """The box of a symbol's drawing without its pins and texts."""
    return _body(design, one)


def _reach(one):
    """Points whose box holds a drawing."""
    if one.kind == "circle" and len(one.points) == 2:
        (cx, cy), (px, py) = one.points
        r = int(((px - cx) ** 2 + (py - cy) ** 2) ** 0.5)
        return [(cx - r, cy - r), (cx + r, cy + r)]
    if one.kind == "other":
        from . import dimension

        box = dimension.box(one)
        return [box[:2], box[2:]] if box else []
    return [tuple(p) for p in one.points]


def _box(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def place_fields(design, placed):
    """Puts the reference and the value beside the symbol: on the right, above it when pins are there. The text is level
    whatever the symbol's turn: Field.angle is counted from the symbol, as in KiCad's files."""
    drawn = netlist.drawing(design.schematic, placed)
    x1, y1, x2, y2 = _body(design, placed)
    shown = [one for one in (m.find_field(placed, n) for n in ("Reference", "Value")) if one is not None and not one.hidden]

    def stand(one, across):
        one.angle, one.style.justify, one.style.vertical = place.symbol_text_for(placed, 0, across, "")

    if drawn is not None and drawn.power:
        for one in shown:
            down = all(py <= y1 + (y2 - y1) // 2 for _p, _x, py in place.pins_of(placed, drawn))
            across = placed.angle in (90, 270)
            stand(one, "")
            if across:
                left = any(px >= x2 for _p, px, _y in place.pins_of(placed, drawn))
                one.x, one.y = (x1 - GRID if left else x2 + GRID), placed.y
                stand(one, "right" if left else "left")
            else:
                one.x, one.y = placed.x, (y2 + GRID if down else y1 - GRID)
        return
    pins = place.pins_of(placed, drawn) if drawn is not None else []
    right = any(px >= x2 and y1 <= py <= y2 for _p, px, py in pins)
    above = any(py <= y1 and x1 <= px <= x2 for _p, px, py in pins)
    step = 2_540_000
    if drawn is not None and not drawn.pin_numbers_hidden:  # (a number stands over its pin's line: the texts keep clear of it)
        tops = [py - pin.number_size - 254_000 for pin, px, py in pins if not pin.hidden and pin.angle in (0, 90, 180, 270) and not x1 <= px <= x2]
        if tops and min(tops) < y1:
            y1 -= GRID
    if right and not above:
        x, y, justify = (x1 + x2) // 2, y1 - GRID - step * (len(shown) - 1), ""
    elif right:
        x, y, justify = x2 + GRID, y1 - GRID - step * (len(shown) - 1), "left"
    else:
        x, y, justify = x2 + GRID, (y1 + y2) // 2 - step * (len(shown) - 1) // 2, "left"
    for index, one in enumerate(shown):
        one.x, one.y = x, y + index * step
        stand(one, justify)


def set_value(design, uid, value):
    return set_field(design, uid, "Value", value)


def set_field(design, uid, name, value, hidden=None):
    """A field of a part, label or sheet box. "Reference" checks that the name is free: set_reference(). A part's units
    share value, footprint and the rest."""
    found = find(design, uid)
    if found is None:
        raise NotPossible(tr("It is not in the schematic any more."))
    sheet, one, _many = found
    if name.lower() == "reference" and isinstance(one, m.SheetSymbol):
        return set_reference(design, uid, value)
    did = Did(sheet)
    if isinstance(one, m.SheetBox) and name.lower() in ("sheetname", "name"):
        return rename_sheet(design, uid, str(value))
    if not hasattr(one, "fields"):
        raise NotPossible(tr("That has no fields."))
    group = [one]
    if isinstance(one, m.SheetSymbol):
        path = (paths_of(design, sheet) or [""])[0]
        reference = netlist.reference_of(one, path)
        if annotate.is_numbered(reference):
            group += [s for _f, _p, s in symbol_called(design, reference) if s is not one and s.symbol == one.symbol]
    for each in group:
        old = m.find_field(each, name)
        if old is None:
            m.set_field(each, name, str(value), x=each.x, y=each.y)
        else:
            old.value = str(value)
        if hidden is not None:
            m.find_field(each, name).hidden = hidden
        if each not in did.changed:
            did.changed.append(each)
    return did


def set_reference(design, uid, reference, path=None):
    """Renames a part. A name that another part has is refused (another free unit of the same part is not)."""
    sheet, one, _many = find(design, uid) or (None, None, None)
    if not isinstance(one, m.SheetSymbol):
        raise NotPossible(tr("That is no part."))
    paths = paths_of(design, sheet)
    path = path or paths[0]
    reference = str(reference).strip()
    _check_unit(design, reference, one, netlist.unit_of(one, path))
    old = netlist.reference_of(one, path)
    did = Did(sheet)
    many = [(path, one)]
    if annotate.is_numbered(old):  # all its units go with it
        many += [(p, s) for _f, p, s in symbol_called(design, old) if s is not one and s.symbol == one.symbol]
    for where, symbol in many:
        annotate.set_reference(design.schematic, symbol, where, reference)
        if symbol not in did.changed:
            did.changed.append(symbol)
    return did


def swap_unit(design, uid, unit, path=None):
    """The symbol becomes another unit of its part; where that unit is placed already, the two change places."""
    sheet, one, _many = find(design, uid) or (None, None, None)
    if not isinstance(one, m.SheetSymbol):
        raise NotPossible(tr("That is no part."))
    drawn = netlist.drawing(design.schematic, one)
    if drawn is None or drawn.units < 2:
        raise NotPossible(tr("This part has only one unit."))
    if unit < 1 or unit > drawn.units:
        raise NotPossible(tr("There is no unit {unit}: it has {count}.", unit=unit, count=drawn.units))
    path = path or paths_of(design, sheet)[0]
    old = netlist.unit_of(one, path)
    did = Did(sheet)
    if unit == old:
        return did
    reference = netlist.reference_of(one, path)
    for _file, where, other in symbol_called(design, reference):
        if other is not one and netlist.unit_of(other, where) == unit and other.symbol == one.symbol:
            other.unit = old
            other.instances[where] = [reference, old]
            did.changed.append(other)
    one.unit = unit
    one.instances[path] = [reference, unit]
    did.changed.insert(0, one)
    return did


def swap_pins(design, uid, one, two, path=None):
    """Two pins of one part change places in its drawing: what was joined to the one is joined to the other. Only this part gets
    the new drawing (and all its units: they share it). One kind of pin only; whether the part allows it, its data sheet says."""
    file, placed, _many = find(design, uid) or (None, None, None)
    drawn = netlist.drawing(design.schematic, placed) if isinstance(placed, m.SheetSymbol) else None
    if drawn is None or drawn.power:
        raise NotPossible(tr("That is no part with pins."))
    one, two = str(one), str(two)
    if one == two:
        raise NotPossible(tr("Choose two different pins."))
    path = path or paths_of(design, file)[0]
    reference, unit = netlist.reference_of(placed, path), netlist.unit_of(placed, path)
    seats = {}
    for pin in drawn.pins:
        if pin.number in (one, two) and pin.unit in (0, unit):
            seats.setdefault(pin.body, {})[pin.number] = pin
    for number in (one, two):
        if not any(number in both for both in seats.values()):
            raise NotPossible(tr("{reference} has no pin {number} here.", reference=reference, number=number))
    pairs = [both for both in seats.values() if len(both) == 2]
    if not pairs or len(pairs) != len(seats):
        raise NotPossible(tr("Pins {first} and {second} of {reference} are not of one drawing: they cannot change places.", first=one, second=two, reference=reference))
    if any(both[one].kind != both[two].kind for both in pairs):
        raise NotPossible(tr("Pin {first} and pin {second} of {reference} are of different kinds: only pins that do the same can change places.", first=one, second=two, reference=reference))
    made = drawn.copy()
    for both in pairs:
        a, b = (made.pins[next(n for n, pin in enumerate(drawn.pins) if pin is both[number])] for number in (one, two))
        for name in ("x", "y", "angle", "length"):
            old = getattr(a, name)
            setattr(a, name, getattr(b, name))
            setattr(b, name, old)
    key = _same_drawing(design, placed.symbol, made) or _keep_drawing(design, made)
    did, before = Did(file), placed.drawn_as or placed.symbol
    for sheet in {sheet for sheet, _where, _other in symbol_called(design, reference)} | {file}:
        for other in sheet_of(design, sheet).symbols:
            if (other.drawn_as or other.symbol) == before and (other is placed or reference in [name for name, _unit in other.instances.values()]):
                other.drawn_as = "" if key == other.symbol else key
                did.changed.append(other)
    if not any((other.drawn_as or other.symbol) == before for sheet in design.schematic.sheets.values() for other in sheet.symbols):
        design.schematic.symbols.pop(before, None)
    names = {pin.number: pin.name for pin in made.pins if pin.name not in ("", "~")}
    words = m.and_all(["%s%s" % (number, " (%s)" % names[number] if number in names else "") for number in (one, two)])
    did.notes.append(tr("{reference}: pins {pins} changed places, and so did their nets. Its data sheet says whether the part allows that.", reference=reference, pins=words))
    return did


def _same_drawing(design, symbol, made):
    """The key of a drawing of this symbol in the design that looks like `made` whatever it is called there, or None."""
    for key, one in design.schematic.symbols.items():
        if (key == symbol or one.id == made.id) and one.to_dict() == made.to_dict():
            return key
    return None


def change_footprint(design, uid, name, libraries=None):
    """Another package for a part (all its units)."""
    did = set_field(design, uid, "Footprint", name)
    _keep_footprint(design, _shelves(design, libraries), name)
    return did


def replace_part(design, uid, what, libraries=None):
    """Another part in the place of one (all its units): place, turn, name and the fields that only the old one has stay. The
    value stays when the drawing is the same (a resistor of another size), else the new part brings its own."""
    file, one, _many = find(design, uid) or (None, None, None)
    if not isinstance(one, m.SheetSymbol):
        raise NotPossible(tr("That is no part."))
    path = paths_of(design, file)[0]
    reference = netlist.reference_of(one, path)
    did = Did(file)
    many = [(sheet, other) for sheet, _path, other in symbol_called(design, reference)] or [(file, one)]
    done, before, after = set(), 0, 0
    renamed = {}  # {old reference: the new one, when the new part has another letter}
    for sheet, old in many:
        if id(old) in done:
            continue
        done.add(id(old))
        here = sheet_of(design, sheet)
        ends = attached(design, sheet)
        before += sum(1 for _p, x, y in pin_places(design, old) if len(ends.get((x, y), ())) > 1)
        try:
            made = place_part(design, what, old.x, old.y, sheet, old.angle, old.mirror, old.unit, libraries=libraries).thing
        except NotPossible:
            if len(many) > 1:
                raise NotPossible(trn("{reference} has {n} placed unit: the new part has fewer.", "{reference} has {n} placed units: the new part has fewer.", len(many), reference=reference))
            raise
        here.symbols.remove(made)
        same = made.symbol == old.symbol
        for path_, (name, unit) in old.instances.items():
            prefix = annotate.split(name)[0]
            new = annotate.split(netlist.reference_of(made, next(iter(made.instances))))[0]
            if prefix != new and name not in renamed:
                renamed[name] = annotate.next_reference(design, new)
            made.instances[path_] = [renamed.get(name, name), unit]
        made.uid, made.fitted, made.in_bom, made.on_board = old.uid, old.fitted, old.in_bom, old.on_board
        text = m.find_field(made, "Reference")
        if text is not None:
            text.value = next(iter(made.instances.values()))[0]
        if same:
            m.set_field(made, "Value", m.field_value(old, "Value"))
        for field in old.fields:
            if m.find_field(made, field.name) is None:
                made.fields.append(field)
        here.symbols[next(n for n, thing in enumerate(here.symbols) if thing is old)] = made
        place_fields(design, made)
        ends = attached(design, sheet)
        after += sum(1 for _p, x, y in pin_places(design, made) if len(ends.get((x, y), ())) > 1)
        did.changed.append(made)
    if after < before:
        lost = before - after
        did.notes.append(trn("{reference} has its pins at other places: {n} net no longer ends on it.", "{reference} has its pins at other places: {n} nets no longer end on it.", lost, reference=reference))
    for old, new in renamed.items():
        did.notes.append(m.Fact(tr("{old} is {new} now.", old=old, new=new)))
    return did


def net_breakout(design, uid, sheet=None, length=5_080_000):
    """Every open pin of a part gets a short net with a name: the pin's own for supplies, else <part>_<pin>."""
    file, one, _many = find(design, uid) or (None, None, None)
    if not isinstance(one, m.SheetSymbol):
        raise NotPossible(tr("That is no part."))
    did = Did(file)
    reference = netlist.reference_of(one, paths_of(design, file)[0])
    ends, matrix, seen = attached(design, file), place.symbol_matrix(one), set()
    for pin, x, y in pin_places(design, one):
        if (x, y) in seen or pin.hidden or len(ends.get((x, y), ())) > 1:
            continue
        seen.add((x, y))
        c, s = place.cos_sin(pin.angle)
        dx, dy = round(-(matrix[0] * c + matrix[2] * s)), round(-(matrix[1] * c + matrix[3] * s))
        plain = "" if pin.name in ("", "~") else pin.name
        name = plain if pin.kind == "power_in" and plain else "%s_%s" % (reference, plain or pin.number)
        end = (x + dx * length, y + dy * length)
        did.added += wire(design, [(x, y), end], file).added
        angle = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}.get((dx, dy), 0)
        did.added += label(design, name, *end, file, "global", angle).added
    if not did.added:
        raise NotPossible(tr("{reference} has no open pin.", reference=reference))
    return did


def bus_breakout(design, uid, x, y, path=None, length=5_080_000):
    """The nets of a bus come out of it, each with its name, one below the other from (x, y) on."""
    file, one, _many = find(design, uid) or (None, None, None)
    if not isinstance(one, m.Wire) or not one.bus:
        raise NotPossible(tr("That is no bus."))
    group = netlist.build(design.schematic).group_of(uid, path or paths_of(design, file)[0])
    names = list(group.nets) if group is not None else []
    if not names:
        raise NotPossible(tr("The bus has no name yet: Name it like D[0..7] first."))
    (x1, y1), (x2, y2) = one.points[0], one.points[-1]
    kind = "global" if any(one.kind == "global" for one in group.labels) else "local"
    did, step = Did(file), 2 * GRID
    names = [name.rsplit("/", 1)[-1] for name in names]
    upright = x1 == x2
    room = abs(y2 - y1) if upright else abs(x2 - x1)
    if room < step * len(names):
        raise NotPossible(trn("This piece of the bus is too short for its {n} net: it needs {length} mm.", "This piece of the bus is too short for its {n} nets: it needs {length} mm.", len(names), length="%.4g" % (step * len(names) / 1e6)))
    low, start = (min(y1, y2), y) if upright else (min(x1, x2), x)
    start = low + max(0, min(round((start - low) / step) * step, room - step * len(names)))
    for n, name in enumerate(names):
        at = (x1, start + n * step) if upright else (start + n * step, y1)
        d = GRID * 2
        did.added += entry(design, *at, d, d, file).added
        a = (at[0] + d, at[1] + d)
        end = (a[0] + length, a[1]) if upright else (a[0], a[1] + length)
        did.added += wire(design, [a, end], file).added
        did.added += label(design, name, *end, file, kind, 0 if upright else 270).added
    return did


# ------------------------------------------------------------------------------------------------------- sheets
def add_sheet(design, name, x, y, width=25_400_000, height=25_400_000, file=None, sheet=None, pins=()):
    """A sheet in a sheet: the box, and a new empty page behind it (or a page that is there: `file`; then its parts get
    references for this use too). `pins`: [(name, shape)]: they are set along the left edge."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    schematic = design.schematic
    name = name.strip()
    if not name or "/" in name:
        raise NotPossible(tr("A sheet needs a name without /."))
    if any(one.name.lower() == name.lower() for one in here.sheets):
        raise NotPossible(tr("There is a sheet {name} here already.", name=name))
    if file is None:
        base = "".join(c if c.isalnum() or c in "-_ " else "_" for c in name).strip() or "sheet"
        file, number = base + ".kicad_sch", 2
        while file in schematic.sheets:
            file, number = "%s_%d.kicad_sch" % (base, number), number + 1
        schematic.sheets[file] = m.Sheet()
    elif file not in schematic.sheets:
        raise NotPossible(tr("There is no sheet file {file} in this design.", file=file))
    elif file == did.sheet or did.sheet in _files_below(schematic, file):
        raise NotPossible(tr("A sheet cannot hold itself."))
    box = m.SheetBox(name, file, x, y, width, height)
    box.fields = [m.Field("Sheetname", name, x, y - 711_200), m.Field("Sheetfile", file, x, y + height + 584_600)]
    for one, way in zip(box.fields, ("bottom", "top")):
        one.style.justify, one.style.vertical = "left", way
    before = {use.path for use in netlist.uses(schematic)}
    here.sheets.append(box)
    did.added.append(box)
    pages = {b.pages[p] for s in schematic.sheets.values() for b in s.sheets for p in b.pages} | {schematic.page}
    used = annotate.taken(design)
    for use in netlist.uses(schematic):
        if use.path in before:
            continue
        number = 2
        while str(number) in pages:
            number += 1
        pages.add(str(number))
        use.box.pages[use.parent.path] = str(number)
        for symbol in use.sheet.symbols:  # (a page used once more: its parts are new ones)
            if use.path not in symbol.instances:
                old = netlist.reference_of(symbol, "")
                symbol.instances[use.path] = [
                    annotate.next_reference(design, annotate.split(old)[0] or "U", used), symbol.unit]
    for pin_name, shape in pins:
        add_sheet_pin(design, box.uid, pin_name, shape)
    return did


def rename_sheet(design, uid, name):
    """Another name for a sheet box; no two on one page have the same."""
    sheet, box, many = find(design, uid) or (None, None, None)
    if not isinstance(box, m.SheetBox):
        raise NotPossible(tr("That is no sheet box."))
    name = name.strip()
    if not name or "/" in name:
        raise NotPossible(tr("A sheet needs a name without /."))
    if any(one is not box and one.name.lower() == name.lower() for one in many):
        raise NotPossible(tr("There is a sheet {name} here already.", name=name))
    box.name = name
    for one in box.fields:
        if one.name.lower() in ("sheetname", "sheet name"):
            one.value = name
    return Did(sheet, changed=[box])


def _files_below(schematic, file, seen=None):
    seen = set() if seen is None else seen
    for box in schematic.sheets[file].sheets if file in schematic.sheets else ():
        if box.file not in seen:
            seen.add(box.file)
            _files_below(schematic, box.file, seen)
    return seen


def add_sheet_pin(design, uid, name, shape="passive", side="left", offset=None):
    """A pin on a sheet's box, and (unless it is there) the label of that name on the page behind it."""
    sheet, box, _many = find(design, uid) or (None, None, None)
    if not isinstance(box, m.SheetBox):
        raise NotPossible(tr("That is no sheet box."))
    if any(one.text == name for one in box.pins):
        raise NotPossible(tr("The sheet has a pin {name} already.", name=name))
    down = side in ("left", "right")
    if offset is None:
        taken = {(one.y - box.y) if down else (one.x - box.x) for one in box.pins if _side(box, one) == side}
        offset = 2_540_000
        while offset in taken:
            offset += 2_540_000
        if down:
            box.height = max(box.height, offset + 2_540_000)
        else:
            box.width = max(box.width, offset + 2_540_000)
    x = box.x if side == "left" else box.x + box.width if side == "right" else box.x + offset
    y = box.y if side == "top" else box.y + box.height if side == "bottom" else box.y + offset
    pin = m.SheetPin(name, shape, x, y, {"left": 180, "right": 0, "top": 90, "bottom": 270}[side])
    pin.style.justify = "left" if side in ("left", "bottom") else "right"
    box.pins.append(pin)
    did = Did(sheet, [pin], [box])
    page = design.schematic.sheets.get(box.file)
    if page is not None and not any(one.kind == "sheet" and one.text == name for one in page.labels):
        row = sum(1 for one in page.labels if one.kind == "sheet")
        did.added += label(design, name, 25_400_000, 25_400_000 + row * 5_080_000, box.file, "sheet", 180, shape).added
        did.notes.append(tr("The page {page} got the label {name}: join it to its nets there.", page=box.name, name=name))
    return did


def _side(box, pin):
    return "left" if pin.x == box.x else "right" if pin.x == box.x + box.width else "top" if pin.y == box.y else "bottom"


# ----------------------------------------------------------------------------------------- moving, turning, mirroring
def _anchors(design, one):
    """The points of a thing where a wire can hang."""
    if isinstance(one, m.SheetSymbol):
        return [(x, y) for _pin, x, y in pin_places(design, one)]
    if isinstance(one, m.SheetBox):
        return [(pin.x, pin.y) for pin in one.pins]
    if isinstance(one, m.Wire):
        return [tuple(p) for p in one.points]
    if isinstance(one, m.BusEntry):
        return [(one.x, one.y), (one.x + one.dx, one.y + one.dy)]
    if isinstance(one, m.Graphic):
        return []
    return [(one.x, one.y)]


def _shift(one, dx, dy):
    if getattr(one, "kind", "") == "other":  # (a table, kept in KiCad's own words)
        from .kicad import mod

        mod.move_other(one, place.turn(0, dx, dy))
    elif hasattr(one, "points"):
        one.points = [(x + dx, y + dy) for x, y in one.points]
    else:
        one.x, one.y = one.x + dx, one.y + dy
    for inner in list(getattr(one, "fields", ())) + list(getattr(one, "pins", ())):
        inner.x, inner.y = inner.x + dx, inner.y + dy


def _chosen(design, uids, sheet):
    here, want = sheet_of(design, sheet), set(uids)
    return here, [one for key in LISTS for one in getattr(here, key) if one.uid in want]


def _sheet_for(design, uids, sheet):
    if sheet is not None:
        return sheet
    for uid in uids:
        found = find(design, uid)
        if found:
            return found[0]
    raise NotPossible(tr("Nothing is chosen."))


def move(design, uids, dx, dy, sheet=None, drag=True):
    """Moves things. `drag`: the wires that hang on them follow at right angles; without it they stay where they are."""
    return _change(design, uids, sheet, drag, lambda one, _middle: _shift(one, dx, dy))


def move_field(design, uid, name, dx, dy, turns=0, sheet=None):
    """Moves one text of a part, label or sheet box; `turns`: and turns it to the left by so many quarters."""
    file, one, _many = find(design, uid) or (None, None, None)
    text = m.find_field(one, name) if hasattr(one, "fields") else None
    if text is None:
        raise NotPossible(tr("It is not in the schematic any more."))
    text.x, text.y = text.x + dx, text.y + dy
    if turns % 2:
        text.angle = 0 if text.angle in (90, 270) else 90
    return Did(file, changed=[one])


def turn(design, uids, degrees=90, sheet=None, drag=True):
    """Turns things to the left by quarter turns: one about its own point, several about the middle of all."""
    degrees = units.angle(degrees)
    if degrees % 90:
        raise NotPossible(tr("Things on a schematic turn by 90 degrees."))

    def one_turn(one, middle):
        _turned(design, one, middle, degrees)

    return _change(design, uids, sheet, drag, one_turn, texts=True)


def mirror(design, uids, axis="y", sheet=None, drag=True):
    """Turns things over: axis "y": left and right change places, "x": up and down."""

    def over(one, middle):
        _mirrored(design, one, middle, axis)

    return _change(design, uids, sheet, drag, over, texts=True)


def _middle(design, things):
    if len(things) == 1 and hasattr(things[0], "x") and not isinstance(things[0], m.SheetBox):
        return things[0].x, things[0].y
    boxes = [bounds_of(design, one) for one in things]
    x1, y1, x2, y2 = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    return round((x1 + x2) / 2 / GRID) * GRID, round((y1 + y2) / 2 / GRID) * GRID


def _turned(design, one, middle, degrees):
    matrix = place.turn(degrees)
    about = lambda x, y: tuple(a + b for a, b in zip(place.apply(matrix, x - middle[0], y - middle[1]), middle))  # noqa: E731
    _apply(design, one, about, lambda a: units.angle(a + degrees), degrees % 180 == 90)
    if isinstance(one, m.SheetSymbol):
        one.angle = units.angle(one.angle + (-degrees if one.mirror else degrees))


def _mirrored(design, one, middle, axis):
    mx, my = middle
    about = (lambda x, y: (2 * mx - x, y)) if axis == "y" else (lambda x, y: (x, 2 * my - y))
    angle = (lambda a: units.angle(180 - a)) if axis == "y" else (lambda a: units.angle(-a))
    _apply(design, one, about, angle, False)
    if isinstance(one, m.SheetSymbol):
        if not one.mirror:
            one.mirror = axis
        else:
            if one.mirror != axis:
                one.angle = units.angle(one.angle + 180)
            one.mirror = ""


def _apply(design, one, about, angle, across):
    if getattr(one, "kind", "") == "other":
        raise NotPossible(tr("A table can be moved here, but not turned."))
    if hasattr(one, "points"):
        one.points = [about(x, y) for x, y in one.points]
        return
    if isinstance(one, m.SheetBox):
        corners_ = [about(one.x, one.y), about(one.x + one.width, one.y + one.height)]
        x1, y1, x2, y2 = _box(corners_)
        for pin in one.pins:
            pin.x, pin.y = about(pin.x, pin.y)
            pin.angle = angle(pin.angle)
            pin.style.justify = "right" if pin.angle in (0, 90) else "left"
        dx, dy = x1 - one.x, (y1 - one.y)
        bottom = (y2 - y1) - one.height
        one.x, one.y, one.width, one.height = x1, y1, x2 - x1, y2 - y1
        for f in one.fields:
            f.x, f.y = f.x + dx, f.y + dy + (bottom if f.name.lower() == "sheetfile" else 0)
        return
    if isinstance(one, m.BusEntry):
        x1, y1 = about(one.x, one.y)
        x2, y2 = about(one.x + one.dx, one.y + one.dy)
        one.x, one.y, one.dx, one.dy = x1, y1, x2 - x1, y2 - y1
        return
    one.x, one.y = about(one.x, one.y)
    for f in getattr(one, "fields", ()):
        f.x, f.y = about(f.x, f.y)
    if isinstance(one, m.Label):
        one.angle = angle(one.angle)
        if one.kind != "class":
            one.style.justify = "right" if one.angle in (180, 270) else "left"


def _change(design, uids, sheet, drag, function, texts=False):
    """Moves, turns or mirrors things and lets the wires on them follow."""
    uids = list(uids)
    sheet = _sheet_for(design, uids, sheet)
    here, things = _chosen(design, uids, sheet)
    did = Did(sheet)
    if not things:
        raise NotPossible(tr("Nothing is chosen."))
    chosen = {one.uid for one in things}
    ends = attached(design, sheet)
    if drag:  # what sits right on a moving pin goes along: a name, a cross
        for one in list(things):
            if isinstance(one, (m.SheetSymbol, m.SheetBox)):
                for spot in _anchors(design, one):
                    there = ends.get(spot, ())
                    if not any(kind == "wire" for kind, _x in there):
                        for kind, other in there:
                            if kind in ("label", "no_connect") and other.uid not in chosen:
                                chosen.add(other.uid)
                                things.append(other)
    before = {one.uid: _anchors(design, one) for one in things}
    middle = _middle(design, things)
    for one in things:
        function(one, middle)
        did.changed.append(one)
        if texts and isinstance(one, m.SheetSymbol):
            place_fields(design, one)
    moved, spots = {}, set()
    for one in things:
        for old, new in zip(before[one.uid], _anchors(design, one)):
            spots.update((old, new))
            if old != new and old not in moved:
                moved[old] = new
    touched = [one for one in things if isinstance(one, m.Wire)]
    if drag and moved:
        follow = _follow(design, here, did, ends, moved, chosen)
        touched += _round_pins(design, here, sheet, did, follow)
        for wire_ in touched:
            spots.update(tuple(p) for p in wire_.points)
    did = _Tidy(design, sheet, did).run(touched, spots)
    return did


def _follow(design, here, did, ends, moved, chosen):
    """The wires with an end where something went away go after it. Returns the wires that are new or changed."""
    touched = []

    def edit(wire_, points):
        wire_.points = points
        if wire_ not in touched:
            touched.append(wire_)
        if wire_ not in did.changed and wire_ not in did.added:
            did.changed.append(wire_)

    def new(points, like=None):
        made = m.Wire(points, bus=like.bus, width=like.width, line=like.line, color=like.color) if like else m.Wire(points)
        here.wires.append(made)
        did.added.append(made)
        touched.append(made)

    still = {}  # {old spot: does something that stays need it}
    for spot in moved:
        there = ends.get(spot, ())
        still[spot] = any(
            kind in ("pin", "sheet_pin", "label", "entry") and _owner(kind, one).uid not in chosen for kind, one in there
        )
        dots = [one for kind, one in there if kind == "junction" and one.uid not in chosen]
        for dot in dots:
            if dot in here.junctions:
                here.junctions.remove(dot)
                did.removed.append(dot)
    done = set()
    for spot, goal in moved.items():
        there = ends.get(spot, ())
        wires = [one for kind, one in there if kind == "wire" and one.uid not in chosen]
        if still[spot]:  # a pin, name or bus that stays where the moving thing was: a wire between the two
            chain = corners([spot, goal])
            for a, b in zip(chain, chain[1:]):
                new([a, b])
            continue
        for wire_ in wires:
            if wire_.uid in done:
                continue
            a, b = (tuple(p) for p in wire_.points)
            near, far = (a, b) if a == spot else (b, a)
            if far in moved and not still[far]:
                far_goal = moved[far]
                done.add(wire_.uid)
                if far_goal[0] - far[0] == goal[0] - near[0] and far_goal[1] - far[1] == goal[1] - near[1]:
                    edit(wire_, [goal, far_goal])
                else:
                    chain = corners([goal, far_goal], "h" if _flat(wire_) != "v" else "v")
                    edit(wire_, chain[:2] if len(chain) > 1 else [goal, goal])
                    for one, two in zip(chain[1:], chain[2:]):
                        new([one, two], wire_)
                continue
            way = _flat(wire_)
            if not way or (way == "h" and goal[1] == far[1]) or (way == "v" and goal[0] == far[0]):
                edit(wire_, [goal, far])
                continue
            # not in line any more: slide the next corner along its wire, or put a new corner in
            slide = (far[0], goal[1]) if way == "h" else (goal[0], far[1])
            next_ = [one for kind, one in ends.get(far, ()) if kind == "wire" and one is not wire_]
            alone = len(next_) == 1 and all(kind in ("wire",) for kind, _one in ends.get(far, ()))
            if alone and next_[0].uid not in chosen and next_[0].uid not in done:
                other = next_[0]
                p, q = (tuple(r) for r in other.points)
                end = q if p == far else p
                if _flat(other) == ("v" if way == "h" else "h") and end not in moved and slide != end:
                    edit(other, [slide, end])
                    edit(wire_, [goal, slide])
                    done.add(other.uid)
                    done.add(wire_.uid)
                    continue
            corner = (goal[0], far[1]) if way == "h" else (far[0], goal[1])
            edit(wire_, [corner, far])
            new([goal, corner], wire_)
    return touched


def _round_pins(design, here, sheet, did, followed):
    """A wire that went after a part must not run over another pin: that would join it. It goes round (a U of three pieces)."""
    pins = {spot for spot, there in attached(design, sheet).items() if any(kind in ("pin", "sheet_pin") for kind, _x in there)}
    out = list(followed)

    def hits(chain):
        ends = (chain[0], chain[-1])
        return any(
            spot not in ends and netlist.on_line(spot[0], spot[1], a[0], a[1], b[0], b[1])
            for a, b in zip(chain, chain[1:])
            for spot in pins
            if min(a[0], b[0]) <= spot[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= spot[1] <= max(a[1], b[1])
        )

    for wire_ in followed:
        a, b = (tuple(p) for p in wire_.points)
        way = _flat(wire_)
        if not way or a == b or not hits([a, b]):
            continue
        for step in (2, -2, 4, -4, 6, -6, 8, -8, 12, -12, 16, -16):
            k = step * GRID
            chain = [a, (a[0], a[1] + k), (b[0], b[1] + k), b] if way == "h" else [a, (a[0] + k, a[1]), (b[0] + k, b[1]), b]
            if not hits(chain):
                wire_.points = chain[:2]
                for one, two in zip(chain[1:], chain[2:]):
                    made = m.Wire([one, two], wire_.bus, wire_.width, wire_.line, wire_.color)
                    here.wires.append(made)
                    did.added.append(made)
                    out.append(made)
                break
        else:
            did.notes.append(tr("A wire now runs over a pin and is joined to it: look at it."))
    return out


def _owner(kind, one):
    return one[0] if kind == "pin" else one


# ------------------------------------------------------------------------------------------ delete, copy and paste
def delete(design, uids, sheet=None, board=True):
    """Takes things away; wires that hung on them stay, open. Dots that are no longer needed go, straight pieces join again.
    `board`: the footprints of the parts that went, and the copper of the nets that are no more, go with them, and
    Did.notes says so ("C3 and 4 traces removed from the board")."""
    uids = list(uids)
    did = Did(_sheet_for(design, uids, sheet))
    here = sheet_of(design, did.sheet)
    want = set(uids)
    spots = set()
    joins = False
    for key in LISTS:
        many = getattr(here, key)
        for one in [one for one in many if one.uid in want]:
            many.remove(one)
            did.removed.append(one)
            spots.update(_anchors(design, one))
            joins = joins or isinstance(one, (m.SheetSymbol, m.SheetBox, m.Wire, m.Label, m.Junction, m.BusEntry))
    for box in here.sheets:
        for pin in [one for one in box.pins if one.uid in want]:
            box.pins.remove(pin)
            did.removed.append(pin)
            spots.add((pin.x, pin.y))
    if not did.removed:
        raise NotPossible(tr("It is not in the schematic any more."))
    _drop_pages(design)
    _Tidy(design, did.sheet, did).run((), spots)
    if board and joins and design.board.footprints:
        from . import sync

        did.board = sync.follow(design)
        did.notes += did.board.notes
    return did


def _drop_pages(design):
    """Pages that no box shows any more go with the last box."""
    reached = {use.file for use in netlist.uses(design.schematic)}
    for name in [one for one in design.schematic.sheets if one not in reached]:
        del design.schematic.sheets[name]


def copy(design, uids, sheet=None):
    """What Paste needs, as a plain dict (it can go through the clipboard as JSON): the things and their drawings."""
    sheet = _sheet_for(design, uids, sheet)
    here, things = _chosen(design, uids, sheet)
    out = {"fission180": "schematic", "drawings": {}, "references": {}, "footprints": {}}
    for key in LISTS:
        out[key] = [one.to_dict() for one in getattr(here, key) if any(one is x for x in things)]
    path = (paths_of(design, sheet) or [""])[0]
    for one in things:
        if isinstance(one, m.SheetSymbol):
            out["references"][one.uid] = [netlist.reference_of(one, path), netlist.unit_of(one, path)]
            for name in (one.symbol, one.drawn_as):
                if name in design.schematic.symbols:
                    out["drawings"][name] = design.schematic.symbols[name].to_dict()
            name = m.field_value(one, "Footprint")
            package = find_footprint([design.library], name) if name else None
            if package is not None:
                out["footprints"][name] = package.to_dict()
    return out


_CLASSES = {
    "symbols": m.SheetSymbol, "wires": m.Wire, "entries": m.BusEntry, "junctions": m.Junction, "no_connects": m.NoConnect,
    "labels": m.Label, "sheets": m.SheetBox, "graphics": m.Graphic,
}


def paste(design, clip, dx=0, dy=0, sheet=None, keep_references=False):
    """Puts a copy() on a sheet, moved by (dx, dy), with new uids and new references (units of one part stay together).
    A sheet box shows the same page once more; a design that has not got the page refuses it."""
    did = Did(sheet or design.schematic.root)
    here = sheet_of(design, sheet)
    if clip.get("fission180") != "schematic":
        raise NotPossible(tr("That is nothing from a schematic."))
    drawn = {name: _keep_drawing(design, m.Symbol.from_dict(data), name) for name, data in clip.get("drawings", {}).items()}
    packages = {name: _keep_package(design, m.Footprint.from_dict(data), name) for name, data in clip.get("footprints", {}).items()}
    paths = paths_of(design, sheet) or ["/" + here.uid]
    used = annotate.taken(design)
    old_new = [{} for _ in paths]
    for key, cls in _CLASSES.items():
        for data in clip.get(key, ()):
            one = cls.from_dict(data)
            old_uid = one.uid
            if isinstance(one, m.SheetBox):
                if one.file not in design.schematic.sheets:
                    raise NotPossible(tr("The sheet {name} is not in this design.", name=one.name))
                names = {b.name.lower() for b in here.sheets}
                base, number = one.name, 2
                while one.name.lower() in names:
                    one.name, number = "%s %d" % (base, number), number + 1
                one.pages = {}
            one = one.copy(fresh=True)
            if isinstance(one, m.Graphic) and not one.uid:
                one.uid = m.new_uid()
            if isinstance(one, m.Graphic) and one.kind == "other":
                from . import dimension

                dimension.renamed(one)
            _shift(one, dx, dy)
            if isinstance(one, m.SheetSymbol):
                one.symbol, one.drawn_as = drawn.get(one.symbol, one.symbol), drawn.get(one.drawn_as, one.drawn_as)
                package = m.field_value(one, "Footprint")
                if packages.get(package, package) != package:
                    m.set_field(one, "Footprint", packages[package])
                reference, unit = clip.get("references", {}).get(old_uid) or [m.field_value(one, "Reference"), one.unit]
                one.instances = {}
                for index, path in enumerate(paths):
                    if keep_references:
                        new = reference
                    else:
                        prefix = annotate.split(reference)[0] or "U"
                        numbered = annotate.is_numbered(reference)
                        key2 = reference if numbered else old_uid
                        new = old_new[index].get(key2) or annotate.next_reference(design, prefix, used)
                        old_new[index][key2] = new
                    one.instances[path] = [new, unit]
                m.set_field(one, "Reference", one.instances[paths[0]][0])
            getattr(here, key).append(one)
            did.added.append(one)
    if not did.added:
        raise NotPossible(tr("There is nothing to paste."))
    spots = {spot for one in did.added for spot in _anchors(design, one)}
    return _Tidy(design, did.sheet, did).run([one for one in did.added if isinstance(one, m.Wire)], spots)


def set_pin(design, uid, number, alternate=""):
    """Another function of a pin that has several (Pin.alternates); "" for its own."""
    sheet, one, _many = find(design, uid) or (None, None, None)
    drawn = netlist.drawing(design.schematic, one) if isinstance(one, m.SheetSymbol) else None
    pin = next((p for p in drawn.pins if p.number == str(number)), None) if drawn else None
    if pin is None:
        raise NotPossible(tr("The part has no pin {number}.", number=number))
    if alternate and alternate not in [a[0] for a in pin.alternates]:
        raise NotPossible(tr("Pin {number} cannot be {alternate}.", number=number, alternate=alternate))
    if alternate:
        one.alternates[str(number)] = alternate
    else:
        one.alternates.pop(str(number), None)
    return Did(sheet, changed=[one])


# ------------------------------------------------------------------------------------------------ bounds and picking
def _text_box(text, x, y, style, angle=0, justify=None):
    """About where a text is (the canvas draws it; this is for picking): a letter is 0.9 of its height wide."""
    lines = text.split("\n") if text else [""]
    high = int(style.height * (1 + 1.6 * (len(lines) - 1)))
    wide = int(max(len(one) for one in lines) * 0.9 * (style.width or style.height))
    justify = style.justify if justify is None else justify
    x1 = 0 if justify == "left" else -wide if justify == "right" else -wide // 2
    y1 = 0 if style.vertical == "top" else -high if style.vertical == "bottom" else -high // 2
    matrix = place.turn(angle, x, y)
    return _box([place.apply(matrix, px, py) for px in (x1, x1 + wide) for py in (y1, y1 + high)])


def field_boxes(design, one, path=None):
    """[(Field, box)] of the texts that are seen of a symbol, label or sheet box."""
    out = []
    for text in getattr(one, "fields", ()):
        if text.hidden or not text.value:
            continue
        angle, style = units.angle(text.angle) % 180, text.style
        if isinstance(one, m.SheetSymbol):
            style = style.copy()
            angle, style.justify, style.vertical = place.symbol_text(one, text.angle, style.justify, style.vertical)
        value = text.value
        if path and text.name == "Reference" and isinstance(one, m.SheetSymbol):
            value = netlist.reference_of(one, path)
        out.append((text, _text_box(value, text.x, text.y, style, angle)))
    return out


def bounds_of(design, one):
    """The box (x1, y1, x2, y2) of a thing on a sheet, without its fields."""
    if isinstance(one, m.SheetSymbol):
        x1, y1, x2, y2 = _body(design, one)
        return _box([(x1, y1), (x2, y2)] + _anchors(design, one))
    if isinstance(one, m.SheetBox):
        return one.x, one.y, one.x + one.width, one.y + one.height
    if isinstance(one, m.Label):
        if one.kind == "class":
            return one.x - GRID, one.y - GRID, one.x + GRID, one.y + GRID
        style = m.TextStyle(height=one.style.height, vertical="bottom" if one.kind == "local" else "")
        turn_ = {0: ("left", 0), 90: ("left", 90), 180: ("right", 0), 270: ("right", 90)}.get(one.angle, ("left", one.angle))
        x1, y1, x2, y2 = _text_box(one.text, one.x, one.y, style, turn_[1], turn_[0])
        grow = 0 if one.kind == "local" else one.style.height
        return min(x1, one.x) - grow // 2, min(y1, one.y) - grow // 2, max(x2, one.x) + grow // 2, max(y2, one.y) + grow // 2
    if isinstance(one, m.SheetPin):
        return _text_box(one.text, one.x, one.y, one.style, one.angle % 180)
    if isinstance(one, m.Junction):
        r = (one.diameter or 914_400) // 2
        return one.x - r, one.y - r, one.x + r, one.y + r
    if isinstance(one, m.NoConnect):
        return one.x - 635_000, one.y - 635_000, one.x + 635_000, one.y + 635_000
    if isinstance(one, m.Graphic) and one.kind == "text":
        x, y = one.points[0] if one.points else (0, 0)
        return _text_box(one.text, x, y, one.style or m.TextStyle(), one.angle % 180)
    if isinstance(one, m.Graphic) and one.kind == "image":
        x, y = one.points[0] if one.points else (0, 0)
        half = int(12_700_000 * one.scale)
        return x - half, y - half, x + half, y + half
    points = _reach(one) if isinstance(one, m.Graphic) else _anchors(design, one)
    return _box(points) if points else (0, 0, 0, 0)


def everything(design, sheet=None):
    """All things of a sheet, those on top (small ones) last."""
    here = sheet_of(design, sheet)
    out = list(here.graphics) + list(here.sheets) + list(here.symbols) + list(here.wires) + list(here.entries)
    return out + list(here.labels) + list(here.no_connects) + list(here.junctions)


def bounds(design, sheet=None):
    """{uid: (x1, y1, x2, y2)} of all things of a sheet."""
    return {one.uid: bounds_of(design, one) for one in everything(design, sheet)}


def pick(design, x, y, sheet=None, reach=GRID // 2, kinds=None):
    """The things at a point, the best one first: what is small before what is big, wires by their distance."""
    out = []
    for one in everything(design, sheet):
        if kinds is not None and type(one).__name__ not in kinds:
            continue
        x1, y1, x2, y2 = bounds_of(design, one)
        if not (x1 - reach <= x <= x2 + reach and y1 - reach <= y <= y2 + reach):
            continue
        if isinstance(one, m.Wire) or (isinstance(one, m.Graphic) and one.kind in ("line", "polyline")):
            if min(_far(x, y, a, b) for a, b in zip(one.points, one.points[1:])) > reach:
                continue
        inside = x1 <= x <= x2 and y1 <= y <= y2
        out.append((not inside, max(x2 - x1, 1) * max(y2 - y1, 1) if not isinstance(one, m.Wire) else GRID * GRID, len(out), one))
    return [found[-1] for found in sorted(out, key=lambda f: f[:3])]


def _far(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / long)) if long else 0.0
    return ((x - a[0] - t * dx) ** 2 + (y - a[1] - t * dy) ** 2) ** 0.5


def in_box(design, x1, y1, x2, y2, sheet=None, touching=None):
    """The uids of a selection box. As in Fusion: drawn to the right it takes what is wholly inside, to the left (`touching`)
    also what it only touches."""
    if touching is None:
        touching = x2 < x1
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    out = []
    for one in everything(design, sheet):
        a1, b1, a2, b2 = bounds_of(design, one)
        if x1 <= a1 and a2 <= x2 and y1 <= b1 and b2 <= y2:
            out.append(one.uid)
        elif touching and a1 <= x2 and a2 >= x1 and b1 <= y2 and b2 >= y1:
            if isinstance(one, m.Wire) and not _crosses(one.points, x1, y1, x2, y2):
                continue
            out.append(one.uid)
    return out


def _crosses(points, x1, y1, x2, y2):
    """A straight piece runs through the box."""
    (ax, ay), (bx, by) = points[0], points[-1]
    if ax == bx or ay == by:
        return True  # (its own box was checked)
    sides = [(bx - ax) * (py - ay) - (by - ay) * (px - ax) for px, py in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
    return min(sides) <= 0 <= max(sides)
