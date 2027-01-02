# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draws connections on a schematic that somebody gave as a netlist does: which pins are on which net.

    pen = Pen(design, file)                 one sheet, as it is now
    pen.join(pins, "LED_A")                 pins [(symbol uid, pin number)] get one net: power symbols for GND, +5V and the
                                            like, wires at right angles, a label at each pin where a wire would be long
    pen.lay_out(uids, nets)                 places for these symbols (auto_layout.arrange), nothing drawn yet

What the lines say is checked by the caller (script_sch.py) with the netlist: a drawing that joins more or less than was
asked for is not kept. Lengths in nm, y down."""

from . import auto_layout as layout
from . import model as m
from . import netlist, place, sch_ops
from ..i18n import tr

G = layout.G
FAR = 70 * G  # a wire that is longer reads worse than two labels
TANGLED = 2  # a wire that crosses more others than this, too
MANY = 5  # pins of one signal on a sheet: more get labels


def names_nets(drawn):
    """A power symbol (GND, +5V): it is a name, no part. A PWR_FLAG is not one."""
    return bool(drawn is not None and drawn.power and any(pin.kind == "power_in" for pin in drawn.pins))


def looks_power(name):
    return bool(name) and (layout.is_ground(name) or layout.is_supply(name))


class Pen:
    def __init__(self, design, file):
        self.design, self.file = design, file
        self.sheet = sch_ops.sheet_of(design, file)
        self.drawn = {one.uid: netlist.drawing(design.schematic, one) for one in self.sheet.symbols}
        self.symbols = {one.uid: one for one in self.sheet.symbols}
        self.notes = []
        self._read()

    # -- what is there
    def _read(self):
        nets = netlist.build(self.design.schematic)
        path = next((use.path for use in nets.uses if use.file == self.file), None)
        self.of, self.at, self.named = {}, {}, {}  # (uid, number) -> group; -> (x, y, dx, dy); group -> {(kind, name)}
        boxes, soft, pins, wires, walls = [], [], {}, [], []
        for number, group in enumerate(g for g in nets.groups if g.use.path == path):
            names = self.named[number] = set()
            for one in group.pins:
                if names_nets(one.drawn):
                    names.add(("power", one.power_name))
                    continue
                for each in netlist.pin_numbers(one.pin.number):
                    self.of[(one.symbol.uid, each)] = number
                    self.at[(one.symbol.uid, each)] = (one.x, one.y) + self._way(one.symbol, one.pin)
                dx, dy = self._way(one.symbol, one.pin)
                pins[(one.x, one.y)] = (dx, dy, number)
                ends = (one.x - dx * G // 4, one.y - dy * G // 4), (one.x - dx * one.pin.length, one.y - dy * one.pin.length)
                walls.append((min(e[0] for e in ends) - G // 10, min(e[1] for e in ends) - G // 10,
                              max(e[0] for e in ends) + G // 10, max(e[1] for e in ends) + G // 10))  # fmt: skip
            for label in group.labels:
                names.add((label.kind, label.text))
            for _box, pin in group.sheet_pins:
                pins[(pin.x, pin.y)] = (0, 0, number)
            for wire in group.wires:
                wires.append((tuple(wire.points[0]), tuple(wire.points[-1]), number))
        for uid, symbol in self.symbols.items():
            body = sch_ops._body(self.design, symbol)
            if names_nets(self.drawn[uid]):
                soft.append(body)
                continue
            boxes.append(body)
            soft += [box for _text, box in sch_ops.field_boxes(self.design, symbol)]
        for box in self.sheet.sheets:
            boxes.append((box.x, box.y, box.x + box.width, box.y + box.height))
        for label in self.sheet.labels:
            soft.append(sch_ops.bounds_of(self.design, label))
        self.boxes, self.soft = boxes, soft
        self.router = layout.Router(boxes, pins, wires, soft, walls)
        self.router.names = [((label.x, label.y), number) for number, group in enumerate(g for g in nets.groups if g.use.path == path) for label in group.labels]

    @staticmethod
    def _way(symbol, pin):
        c, s = place.cos_sin(pin.angle)
        matrix = place.symbol_matrix(symbol)
        x, y = place.apply(matrix, pin.x, pin.y)
        qx, qy = place.apply(matrix, int(pin.x - c * G), int(pin.y - s * G))
        return layout._sign(qx - x), layout._sign(qy - y)

    # -- joining
    def join(self, pins, name=None, how="auto", kind=None):
        """`how`: "auto", "power", "wire", "label". `kind`: the label's (local, global, sheet)."""
        pins = list(dict.fromkeys(tuple(pin) for pin in pins))
        groups = list(dict.fromkeys(self.of[pin] for pin in pins))
        if how == "auto" and looks_power(name) and kind is None:
            how = "power"
        if how == "power":
            for number in groups:
                self._power(next(pin for pin in pins if self.of[pin] == number), number, name)
            return
        if how == "label" or (how == "auto" and len(groups) > MANY):
            self._labels(pins, groups, name or self._some_name(pins), kind)
            return
        first, rest = groups[0], groups[1:]
        while rest:
            spots = self._spots(first)
            best = min(((self._apart(self._spots(one), spots), one) for one in rest))[1]
            rest.remove(best)
            path = self._path(best, first, None if how == "wire" else FAR)
            if path is None:
                if how == "wire":
                    if name:
                        self.notes.append(tr("There was no way for a wire between two pins of {net}: they got labels.", net=name))
                    else:
                        self.notes.append(tr("There was no way for a wire between two pins of a net: they got labels."))
                name = name or self._some_name(pins)
                self._labels(pins, [first, best] + rest, name, kind)
                return
            self._wire(path, first)
            self._merge(best, first)
        if name and not any(text == name for _kind, text in self.named[first]):
            self._label_on(first, name, kind or "local")

    def _merge(self, old, new):
        self.router.rename(old, new)
        self.named[new] |= self.named.pop(old)
        for pin, number in self.of.items():
            if number == old:
                self.of[pin] = new

    def _spots(self, number):
        spots = [at for at, (_dx, _dy, g) in self.router.pins.items() if g == number]
        return spots + [p for a, b, g in self.router.wires if g == number for p in (a, b)]

    @staticmethod
    def _apart(ones, others):
        return min((abs(x - a) + abs(y - b) for x, y in ones for a, b in others), default=0)

    def _path(self, number, goal, far):
        """The best wire between two groups, from one of the pins (or wire ends) of the first."""
        there = self._spots(goal)
        starts = sorted(set(self._spots(number)), key=lambda p: self._apart([p], there))[:3]
        best, cost = None, None
        for start in starts:
            path = self.router.route(start, number, goal)
            if path is None:
                continue
            long = sum(abs(ax - bx) + abs(ay - by) for (ax, ay), (bx, by) in zip(path, path[1:]))
            if far is not None and (long > far or self.router.crossed(path, (number, goal)) > TANGLED):
                continue
            if cost is None or long + 4 * G * len(path) < cost:
                best, cost = path, long + 4 * G * len(path)
        return best

    def _wire(self, points, number):
        sch_ops.wire(self.design, points, self.file)
        self.router.add(points, number)

    # -- names
    def _some_name(self, pins):
        """A name for a net that needs one: of the pin that has one of its own, "U1_OUT"."""
        path = sch_ops.paths_of(self.design, self.file)[0]
        found = []
        for uid, number in pins:
            pin = next((p for p in self.drawn[uid].pins if number in netlist.pin_numbers(p.number)), None)
            reference = netlist.reference_of(self.symbols[uid], path)
            own = pin is not None and pin.name not in ("", "~") and not pin.name.isdigit()
            found.append((not own, len(self.drawn[uid].pins) * -1, "%s_%s" % (reference, pin.name if own else number)))
        return min(found)[2].replace(" ", "_").replace("/", "_").replace("~", "").replace("{", "").replace("}", "")

    def _labels(self, pins, groups, name, kind):
        for number in groups:
            if any(text == name and (kind is None or k == kind) for k, text in self.named[number]):
                continue
            mine = [pin for pin in pins if self.of.get(pin) == number]
            self._label_at(mine[0], name, kind or "local", number)

    def _label_at(self, pin, name, kind, number):
        x, y, dx, dy = self.at[pin]
        wires = [w for w in self.router.wires if w[2] == number and (x, y) in w[:2]]
        if wires:  # (a wire goes out there: the label lies on it)
            self._label_on(number, name, kind)
            return
        angle = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}.get((dx, dy), 0)
        self._put_label(x, y, name, kind, angle, number)

    def _put_label(self, x, y, name, kind, angle, number):
        did = sch_ops.label(self.design, name, x, y, self.file, kind, angle)
        self.named[number].add((kind, name))
        self.router.soft.append(sch_ops.bounds_of(self.design, did.added[0]))
        self.router.names.append(((x, y), number))

    def _label_on(self, number, name, kind):
        """A label on one of the group's wires, where its text lies on nothing."""
        best = None
        wide = (len(name) + 1) * layout.TEXT
        busy = self.boxes + self.router.soft
        lines = [(a, b) for a, b, g in self.router.wires if g == number]
        if not lines:
            pin = next(p for p, g in self.of.items() if g == number)
            x, y, dx, dy = self.at[pin]
            angle = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}.get((dx, dy), 0)
            self._put_label(x, y, name, kind, angle, number)
            return
        for (ax, ay), (bx, by) in lines:
            level = ay == by
            if not level and ax != bx:
                continue
            x1, y1, x2, y2 = min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)
            for step in range(0, int((x2 - x1 + y2 - y1) // G) + 1):
                if level:
                    x, y = x1 + step * G, y1
                    box = (x, y - 3 * G // 2, x + wide, y - G // 10)
                    over = max(0, x + wide - x2)
                else:
                    x, y = x1, y2 - step * G
                    box = (x - 3 * G // 2, y - wide, x - G // 10, y)
                    over = max(0, y1 - (y - wide)) + 4 * G
                if any(g != number and netlist.on_line(x, y, *a, *b) for a, b, g in self.router.wires):
                    continue  # (where another net crosses, the name would be that one's too)
                bad = sum(3 for other in busy if layout._meet(box, other))  # (a text over a text: worse than on a wire)
                bad += sum(1 for a, b, _g in self.router.wires if layout._meet(box, layout._span(*a, *b)))
                cost = (bad, over, 0 if step else 1, step)
                if best is None or cost < best[0]:
                    best = (cost, x, y, 0 if level else 90)
        if best is None:
            x, y = next((p for line in lines for p in line if not any(
                g != number and netlist.on_line(*p, *a, *b) for a, b, g in self.router.wires)), lines[0][0])
            best = (None, x, y, 0)
        self._put_label(best[1], best[2], name, kind, best[3], number)

    # -- supplies
    def _power(self, pin, number, name):
        if any(text == name for _kind, text in self.named[number]):
            return
        want = 1 if layout.is_ground(name) else -1
        chosen = None
        for x, y, dx, dy in self._power_starts(pin, number):
            for points in self._power_ways(x, y, dx, dy, want):
                if self._clear(points, number, want, name):
                    chosen = points
                    break
            if chosen:
                break
        if chosen is None:  # (no room: its name does the same)
            self._label_at(pin, name, "global", number)
            return
        if len(chosen) > 1:
            self._wire(chosen, number)
        x, y = chosen[-1]
        did = sch_ops.power(self.design, name, x, y, self.file)
        self.named[number].add(("power", name))
        placed = did.thing
        self.symbols[placed.uid], self.drawn[placed.uid] = placed, netlist.drawing(self.design.schematic, placed)
        self.router.soft.append(self._power_box(x, y, want, name))
        self.router.soft.append(sch_ops._body(self.design, placed))

    def _power_starts(self, pin, number):
        """The pin first, then the free ends and corners of its wires."""
        x, y, dx, dy = self.at[pin]
        wires = [(a, b) for a, b, g in self.router.wires if g == number]
        if not any((x, y) in one for one in wires):
            yield x, y, dx, dy
            return
        for a, b in wires:
            for p, q in ((a, b), (b, a)):
                yield p[0], p[1], 0, 0
                if p[1] == q[1] and abs(p[0] - q[0]) > 2 * G:
                    yield (p[0] + q[0]) // 2 // G * G + p[0] % G, p[1], 0, 0

    @staticmethod
    def _power_ways(x, y, dx, dy, want):
        if (dx, dy) == (0, 0):
            for far in (2, 1, 3, 4):
                yield [(x, y), (x, y + want * far * G)]
            return
        if dy == want:
            for far in (2, 1, 3, 4, 6, 0):
                yield [(x, y), (x, y + want * far * G)] if far else [(x, y)]
            return
        if dy:
            for side in (3, -3, 2, -2, 5, -5):
                yield [(x, y), (x, y + G * dy), (x + side * G, y + G * dy), (x + side * G, y + G * dy + 2 * G * want)]
            return
        for far in (2, 1, 3, 4, 6, 8):
            yield [(x, y), (x + dx * far * G, y)]
            yield [(x, y), (x + dx * far * G, y), (x + dx * far * G, y + 2 * G * want)]
        yield [(x, y)]

    @staticmethod
    def _power_box(x, y, want, name):
        wide = max(2, len(name)) * layout.TEXT // 2
        return layout._span(x - wide, y, x + wide, y + want * 4 * G)

    def _clear(self, points, number, want, name):
        """No piece on another net's wire, end or pin, none through a body, and room for the symbol."""
        x, y = points[-1]
        room = self._power_box(x, y, want, name)
        for box in self.boxes + self.router.soft:
            if layout._meet(room, box):
                return False
        for a, b, _g in self.router.wires:
            if layout._meet((room[0], min(room[1], room[3]) + 1, room[2], max(room[1], room[3])), layout._span(*a, *b), 1):
                if (x, y) not in (a, b):
                    return False
        for (px, py) in self.router.pins:
            if room[0] <= px <= room[2] and room[1] <= py <= room[3] and (px, py) != points[0]:
                return False
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            for px, py in self.router.pins:
                if (px, py) != points[0] and netlist.on_line(px, py, ax, ay, bx, by):
                    return False
            for box in self.boxes:
                if layout._meet(layout._span(ax, ay, bx, by), box):
                    return False
            for (cx, cy), (dx, dy), g in self.router.wires:
                if g == number and points[0] in ((cx, cy), (dx, dy)):
                    continue
                if any(netlist.on_line(px, py, ax, ay, bx, by) for px, py in ((cx, cy), (dx, dy))):
                    return False
                if any(netlist.on_line(px, py, cx, cy, dx, dy) for px, py in ((ax, ay), (bx, by)) if (px, py) != points[0]):
                    return False
        return True

    # -- places
    def lay_out(self, uids, nets, labels=()):
        """Puts the symbols `uids` (they stand anywhere, nothing hangs on them) where they read well. `nets`:
        {name: [(uid, pin number)]} of the whole sheet."""
        uids, blocks = set(uids), []
        for uid, symbol in self.symbols.items():
            drawn = self.drawn[uid]
            if drawn is None:
                continue
            at = None if uid in uids else (symbol.x, symbol.y, symbol.angle, symbol.mirror)
            if at is not None and names_nets(drawn):
                x1, y1, x2, y2 = sch_ops._body(self.design, symbol)
                blocks.append(layout.Block("~" + uid, {}, (x1, -y2, x2, -y1), (0, 0, 0, ""), 1))
                continue
            texts = [m.field_value(symbol, n) for n in ("Reference", "Value")]
            block = layout.block_of(uid, drawn, symbol.unit, symbol.body, at, max(len(t) for t in texts))
            block.pins = {each: spot for number, spot in block.pins.items() for each in netlist.pin_numbers(number)}
            blocks.append(block)
        for n, box in enumerate(self.sheet.sheets):
            blocks.append(layout.Block("~sheet%d" % n, {}, (box.x, -box.y - box.height, box.x + box.width, -box.y), (0, 0, 0, ""), 1))
        for n, wire in enumerate(self.sheet.wires[:400]):
            (ax, ay), (bx, by) = wire.points[0], wire.points[-1]
            x1, y1, x2, y2 = layout._span(ax, ay, bx, by)
            blocks.append(layout.Block("~wire%d" % n, {}, (x1, -y2, x2, -y1), (0, 0, 0, ""), 0))
        places = layout.arrange(blocks, nets, labels)
        for uid, (x, y, angle, mirror) in places.items():
            symbol = self.symbols[uid]
            symbol.angle, symbol.mirror = angle, mirror
            sch_ops._shift(symbol, x - symbol.x, y - symbol.y)
            sch_ops.place_fields(self.design, symbol)
        self._read()
        return places
