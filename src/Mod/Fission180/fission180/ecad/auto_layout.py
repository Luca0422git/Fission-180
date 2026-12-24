# SPDX-License-Identifier: LGPL-2.1-or-later
"""A readable schematic when nobody says where things go: places for symbols, and wires at right angles between pins.

    places = arrange(blocks, nets)             {key: (x, y, angle, mirror)}: signals from left to right, supplies up,
                                               grounds down, straight wires where they can be, nothing on each other
    router = Router(sheet_boxes, ...)          knows what is on the sheet
    points = router.route(start, goals)        a wire round everything, or None (then a label at both ends reads better)

It works in steps a person would take too: the part with the most pins first, then always the part with the most wires to
what is there, each at the best of some hundred places (short, straight, not across a symbol), then a second look at
every one. The same input gives the same sheet. Lengths in nm, the sheet's y down (model.py).
"""

import heapq
import re
from dataclasses import dataclass, field

from . import place

G = 1_270_000  # the grid pins and wires stand on (50 mil)
TEXT = 1_270_000  # the height of the texts, and about the width of a letter
DOWN = re.compile(r"^(?:[ADPS]?GND\w*|GND\w*|V?SS\w*|VEE\w*|0V|-\d.*|EARTH|CHASSIS)$", re.I)
UP = re.compile(r"^(?:\+.*|V(?:CC|DD|BAT|BUS|IN|OUT|PP|AA|IO|REF)\w*|A?VCC|A?VDD|\d+V\d*)$", re.I)


def is_ground(net):
    """Whether a net's symbol hangs down (GND, VSS, -12V)."""
    return bool(DOWN.match(net.strip("/")))


def is_supply(net):
    return bool(UP.match(net.strip("/"))) and not is_ground(net)


# ------------------------------------------------------------------------------------------------ what is placed
@dataclass
class Block:
    """One symbol as the layout sees it. `pins`: {number: (x, y, way out)} in the library's frame (y up), the way out as a
    step (dx, dy) away from the body. `box`: the body, (left, bottom, right, top) in the same frame."""

    key: str
    pins: dict
    box: tuple
    at: tuple = None  # (x, y, angle, mirror) when it stands already
    text: int = 4  # letters of the longer one of its two texts
    shapes: dict = field(default_factory=dict)  # (what each way of standing takes up: _Stand)


def body_box(symbol, unit=1, body=1):
    """The box of a symbol's drawing without the pins' lines, in its own frame."""
    xs, ys = [], []
    for one in symbol.graphics:
        if one.kind == "text" or one.unit not in (0, unit) or one.body not in (0, body) or not one.points:
            continue
        points = one.points
        if one.kind == "circle" and len(points) > 1:
            (cx, cy), (px, py) = points[:2]
            r = int(((px - cx) ** 2 + (py - cy) ** 2) ** 0.5)
            points = [(cx - r, cy - r), (cx + r, cy + r)]
        xs += [p[0] for p in points]
        ys += [p[1] for p in points]
    for pin in symbol.pins:
        if pin.unit in (0, unit) and pin.body in (0, body):
            c, s = place.cos_sin(pin.angle)
            xs.append(int(pin.x + c * pin.length))
            ys.append(int(pin.y + s * pin.length))
    if not xs:
        return -G, -G, G, G
    return min(xs), min(ys), max(xs), max(ys)


def block_of(key, symbol, unit=1, body=1, at=None, text=4):
    pins = {}
    for pin in symbol.pins:
        if pin.unit in (0, unit) and pin.body in (0, body):
            c, s = place.cos_sin(pin.angle)
            pins[pin.number] = (pin.x, pin.y, (-int(round(c)), -int(round(s))))
    return Block(key, pins, body_box(symbol, unit, body), at, text)


class _Stand:
    """A block in one way of standing, about (0, 0): pins {number: (x, y, dx, dy)} on the sheet, `hard` boxes that must
    not lie on others' boxes, `soft` ones (the first bit of a wire) that must not lie on hard ones."""

    def __init__(self, block, angle, mirror, nets_of, labels):
        matrix = _matrix(angle, mirror)
        self.angle, self.mirror = angle, mirror
        self.pins = {}
        for number, (x, y, (ox, oy)) in block.pins.items():
            px, py = place.apply(matrix, x, y)
            qx, qy = place.apply(matrix, x + ox * G, y + oy * G)
            self.pins[number] = (px, py, _sign(qx - px), _sign(qy - py))
        corners = [place.apply(matrix, x, y) for x in block.box[::2] for y in block.box[1::2]]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        body = (min(xs), min(ys), max(xs), max(ys))
        self.body = body
        self.hard, self.soft = [body], []
        self.text = text_box(body, self.pins.values(), block.text)
        self.hard.append(self.text)
        for number, (x, y, dx, dy) in self.pins.items():
            self.hard.append(_span(x, y, body[0] if dx < 0 else body[2] if dx > 0 else x,
                                   body[1] if dy < 0 else body[3] if dy > 0 else y))  # fmt: skip
            net = nets_of.get((block.key, number))
            if net is None:
                continue
            if is_ground(net) or is_supply(net):
                self.hard += power_boxes(net, (x, y, dx, dy))
            elif net in labels:
                self.hard.append(label_box(net, (x, y, dx, dy)))
            else:
                self.soft.append(_span(x, y, x + 2 * G * dx, y + 2 * G * dy))
        everything = self.hard + self.soft
        self.outer = (min(b[0] for b in everything), min(b[1] for b in everything),
                      max(b[2] for b in everything), max(b[3] for b in everything))  # fmt: skip


def _matrix(angle, mirror):
    class At:
        x = y = 0

    At.angle, At.mirror = angle, mirror
    return place.symbol_matrix(At)


def _sign(value):
    return (value > 0) - (value < 0)


def _span(x1, y1, x2, y2):
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def text_box(body, pins, letters):
    """Where the reference and the value stand (sch_ops.place_fields puts them there): over a symbol with a pin at its
    right, beside one that has none there or has one up as well."""
    x1, y1, x2, y2 = body
    wide, pins = max(3, letters) * TEXT, list(pins)
    right, above = any(p[2] > 0 for p in pins), any(p[3] < 0 for p in pins)
    if right and above:
        return x2 + G // 2, y1 - 4 * G, x2 + G + wide, y1
    if right or not pins:
        middle = (x1 + x2) // 2
        return middle - wide // 2, y1 - 4 * G, middle + wide // 2, y1
    middle = (y1 + y2) // 2
    return x2 + G // 2, middle - 2 * G, x2 + G + wide, middle + 2 * G


def power_route(net, pin):
    """From a pin to where its supply symbol joins: [(x, y), ...]; the symbol stands up (or hangs down) from the end."""
    x, y, dx, dy = pin
    want = 1 if is_ground(net) else -1
    if dy == want:
        return [(x, y), (x, y + 2 * G * dy)]
    if dy:  # (it goes the other way: round the corner)
        return [(x, y), (x, y + G * dy), (x + 3 * G, y + G * dy), (x + 3 * G, y + G * dy + 2 * G * want)]
    return [(x, y), (x + 2 * G * dx, y)]


def power_boxes(net, pin):
    route = power_route(net, pin)
    x, y = route[-1]
    want = 1 if is_ground(net) else -1
    wide = max(2, len(net)) * TEXT // 2
    boxes = [_span(ax, ay, bx, by) for (ax, ay), (bx, by) in zip(route, route[1:])]
    return boxes + [_span(x - wide, y, x + wide, y + want * 4 * G)]


def label_box(net, pin):
    x, y, dx, dy = pin
    far = (len(net) + 2) * TEXT
    if dx:
        return _span(x, y - TEXT, x + dx * far, y)
    return _span(x - TEXT, y, x, y + dy * far)


def _ways(block):
    """The ways of standing worth trying: two pins: every quarter turn; pins on one side: also turned over, left to
    right; the rest as the library draws them."""
    outs = [way for _x, _y, way in block.pins.values()]
    if len(outs) == 2 and outs[0][0] == -outs[1][0] and outs[0][1] == -outs[1][1]:
        return [(0, ""), (90, ""), (180, ""), (270, "")]
    if len(outs) == 1 and outs[0][0] == 0:  # (a flag, a test point: up or down)
        return [(0, ""), (180, "")]
    if len(outs) <= 3 or len(set(outs)) == 1:
        return [(0, ""), (0, "y")]
    return [(0, "")]


# ------------------------------------------------------------------------------------------------ the arrangement
def _meet(a, b, gap=0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def _moved(box, x, y):
    return box[0] + x, box[1] + y, box[2] + x, box[3] + y


class _Layout:
    def __init__(self, blocks, nets, labels):
        self.blocks = {b.key: b for b in blocks}
        self.nets_of = {tuple(pin): net for net, pins in nets.items() for pin in pins}
        self.labels = set(labels)
        self.signals = {
            net: [tuple(p) for p in pins if p[0] in self.blocks]
            for net, pins in nets.items()
            if not is_ground(net) and not is_supply(net) and net not in self.labels
        }
        self.of = {key: [] for key in self.blocks}  # key -> its signal nets
        for net, pins in self.signals.items():
            for key in {p[0] for p in pins}:
                self.of[key].append(net)
        self.stands = {}  # key -> (x, y, _Stand)
        self.rough = False  # (the cost without the look at what a wire would cross: never above the full one)

    def stand(self, key, angle, mirror):
        block = self.blocks[key]
        found = block.shapes.get((angle, mirror))
        if found is None:
            found = block.shapes[(angle, mirror)] = _Stand(block, angle, mirror, self.nets_of, self.labels)
        return found

    def pin(self, key, number):
        x, y, stand = self.stands[key]
        px, py, dx, dy = stand.pins[number]
        return px + x, py + y, dx, dy

    def free(self, key, x, y, stand):
        outer = _moved(stand.outer, x, y)
        for other, (ox, oy, there) in self.stands.items():
            if other == key or not _meet(outer, _moved(there.outer, ox, oy), G):
                continue
            dx, dy = x - ox, y - oy
            for mine in stand.hard:
                box = _moved(mine, dx, dy)
                if any(_meet(box, b, G) for b in there.hard) or any(_meet(box, b, G // 2) for b in there.soft):
                    return False
            for mine in stand.soft:
                box = _moved(mine, dx, dy)
                if any(_meet(box, b, G // 2) for b in there.hard):
                    return False
        return True

    def net_cost(self, net, spans=None):
        """How badly the wires of a net would run: length, corners, starting the wrong way, over a symbol. `spans`: a list
        that gets where they would run."""
        pins = [self.pin(k, n) for k, n in self.signals[net] if k in self.stands]
        if len(pins) < 2:
            return 0.0
        total, joined, rest = 0.0, [pins[0]], pins[1:]
        while rest:
            best = min(((self._edge(a, b), i, a) for a in joined for i, b in enumerate(rest)), key=lambda c: c)
            total += best[0]
            if spans is not None:
                keep = []
                self._edge(best[2], rest[best[1]], keep)
                spans += min(keep)[2]
            joined.append(rest.pop(best[1]))
        return total

    def _edge(self, a, b, keep=None):
        ax, ay = a[0] + 2 * G * a[2], a[1] + 2 * G * a[3]
        bx, by = b[0] + 2 * G * b[2], b[1] + 2 * G * b[3]
        dx, dy = bx - ax, by - ay
        cost = (abs(dx) + abs(dy)) / G
        if dx and dy:
            cost += 3
        if a[0] == b[0] and a[1] == b[1]:
            return cost + 12
        if (b[0] - a[0]) * a[2] + (b[1] - a[1]) * a[3] <= 0:  # (it must turn round first)
            cost += 7
        if (a[0] - b[0]) * b[2] + (a[1] - b[1]) * b[3] <= 0:
            cost += 7
        if self.rough:
            return cost
        ways = [((ax, ay, bx, ay), (bx, ay, bx, by)), ((ax, ay, ax, by), (ax, by, bx, by))]
        hits = []
        for n, way in enumerate(ways if dx and dy else ways[:1]):
            spans = [_span(*leg) for leg in way]
            hits.append(sum(
                1 for x, y, stand in self.stands.values()
                if any(_meet(span, _moved(stand.body, x, y)) for span in spans)))  # fmt: skip
            if keep is not None:
                keep.append((hits[-1], n, spans))
        return cost + 8 * min(hits)

    def way_cost(self, key, stand):
        """How well a way of standing reads: supplies up, grounds down, else lying with the signal from left to right."""
        cost, two = 0.0, len(stand.pins) == 2
        if stand.mirror:
            cost += 1
        for number, (_x, _y, dx, dy) in stand.pins.items():
            net = self.nets_of.get((key, number))
            if net is None:
                continue
            if is_ground(net) or is_supply(net):
                want = 1 if is_ground(net) else -1
                cost += 0 if dy == want else (12 if two else 1) if dy == 0 else 30
        if two and stand.angle:
            cost += 0.5 if stand.angle in (90, 270) else 0.3
        return cost

    def others(self, key):
        """Where the wires of the nets that do not reach this block would run."""
        spans = []
        for net in self.signals:
            if net not in self.of[key]:
                self.net_cost(net, spans)
        return spans

    def cost(self, key, x, y, stand, spans=()):
        before = self.stands.get(key)
        self.stands[key] = (x, y, stand)
        try:
            total = self.way_cost(key, stand) + sum(self.net_cost(net) for net in self.of[key])
            for box in (stand.body, stand.text) if spans else ():
                box = _moved(box, x, y)
                total += 8 * sum(1 for span in spans if _meet(span, box))
        finally:
            if before is None:
                del self.stands[key]
            else:
                self.stands[key] = before
        return total

    def candidates(self, key, stand):
        """Places worth trying: each pin in line with a pin it is wired to, at several distances, and round about."""
        found = set()
        for net in self.of[key]:
            theirs = [self.pin(k, n) for k, n in self.signals[net] if k != key and k in self.stands]
            mine = [stand.pins[n] for k, n in self.signals[net] if k == key]
            for tx, ty, dx, dy in theirs[:12]:
                for px, py, _ox, _oy in mine:
                    for along in (2, 4, 6, 8, 10, 14, 18, 24, 32):
                        for across in (0, 4, -4, 8, -8, 12, -12, 18, -18, 26, -26):
                            if dx:
                                ways = [(dx * along, across), (across, along), (across, -along)]
                            else:
                                ways = [(across, dy * along), (along, across), (-along, across)]
                            for ax, ay in ways:
                                found.add((tx + ax * G - px, ty + ay * G - py))
        return found

    def settle(self, key):
        """Puts a block at its best free place."""
        rows, spans = [], self.others(key)
        self.rough = True
        for angle, mirror in _ways(self.blocks[key]):
            stand = self.stand(key, angle, mirror)
            places = {(_snap(x), _snap(y)) for x, y in self.candidates(key, stand)}
            for x, y in places:
                rows.append((round(self.cost(key, x, y, stand), 6), abs(x) + abs(y), x, y, angle, mirror))
        self.rough = False
        rows.sort()
        best = None
        for row in rows:
            if best is not None and row[0] >= best[0]:
                break
            _least, far, x, y, angle, mirror = row
            stand = self.stand(key, angle, mirror)
            if self.free(key, x, y, stand):
                cost = (round(self.cost(key, x, y, stand, spans), 6), far, x, y, angle, mirror)
                best = cost if best is None or cost < best else best
        if best is not None:
            _cost, _far, x, y, angle, mirror = best
            self.stands[key] = (x, y, self.stand(key, angle, mirror))
        return best is not None

    def bounds(self):
        boxes = [_moved(s.outer, x, y) for x, y, s in self.stands.values()]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))

    def best_way(self, key):
        """How the first one of a group stands: as it reads best, its pins looking right (what comes after goes there)."""
        def cost(stand):
            left = sum(1 for _x, _y, dx, _dy in stand.pins.values() if dx < 0)
            return self.way_cost(key, stand) + (3 if left == len(stand.pins) else 0)

        return min((self.stand(key, a, m) for a, m in _ways(self.blocks[key])), key=cost)


def _snap(value, step=G):
    return int(round(value / step)) * step


PAPERS = (("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841))


def arrange(blocks, nets, labels=()):
    """Places for the blocks that have none (`at` is None): {key: (x, y, angle, mirror)}. nets: {name: [(key, pin number)]};
    labels: the nets that get a label at each pin instead of wires. What stands already stays where it is."""
    layout = _Layout(blocks, nets, labels)
    new = [b.key for b in blocks if b.at is None]
    if not new:
        return {}
    for b in blocks:
        if b.at is not None:
            x, y, angle, mirror = b.at
            layout.stands[b.key] = (x, y, layout.stand(b.key, angle, mirror))
    order = {key: n for n, key in enumerate(layout.blocks)}
    held = bool(layout.stands)
    loose = [k for k in new if not layout.of[k]]  # (only on supplies: decoupling; a row of their own)
    left = [k for k in new if layout.of[k]]
    while left:
        reach = {}
        for net, pins in layout.signals.items():
            there = sum(1 for k, _n in pins if k in layout.stands)
            if there:
                for k in {p[0] for p in pins if p[0] in left}:
                    reach[k] = reach.get(k, 0) + 1.0 / max(1, len(pins) - 1)
        if reach:
            key = min(reach, key=lambda k: (-round(reach[k], 6), -len(layout.blocks[k].pins), order[k]))
            if layout.settle(key):
                left.remove(key)
                continue
        else:
            key = min(left, key=lambda k: (-len(layout.blocks[k].pins), order[k]))
        _beside_all(layout, key)
        left.remove(key)
    for _again in range(2):
        moved = False
        for key in new:
            if key in loose or not layout.of[key]:
                continue
            x, y, stand = layout.stands[key]
            spans = layout.others(key)
            now = layout.cost(key, x, y, stand, spans)
            if not layout.settle(key):
                continue
            nx, ny, there = layout.stands[key]
            if layout.cost(key, nx, ny, there, spans) > now - 0.01:
                layout.stands[key] = (x, y, stand)
            else:
                moved = True
        if not moved:
            break
    _row(layout, loose)
    if not held:
        _to_the_middle(layout, new)
    return {k: (layout.stands[k][0], layout.stands[k][1], layout.stands[k][2].angle, layout.stands[k][2].mirror)
            for k in new}  # fmt: skip


def _beside_all(layout, key):
    """The first block of a group: right of everything there is, or under it when that gets too wide."""
    stand = layout.best_way(key)
    if not layout.stands:
        layout.stands[key] = (0, 0, stand)
        return
    x1, y1, x2, y2 = layout.bounds()
    if x2 - x1 > 200 * G:
        x, y = x1 - stand.outer[0], y2 + 6 * G - stand.outer[1]
    else:
        x, y = x2 + 10 * G - stand.outer[0], y1 - stand.outer[1]
    layout.stands[key] = (_snap(x, 2 * G), _snap(y, 2 * G), stand)


def _row(layout, keys):
    """What is only on supplies stands in a row under the rest."""
    if not keys:
        return
    x1, _y1, x2, y2 = layout.bounds() if layout.stands else (0, 0, 0, -6 * G)
    x, top, deep = x1, y2 + 6 * G, 0
    width = max(x2 - x1, 120 * G)
    for key in keys:
        stand = layout.best_way(key)
        wide, high = stand.outer[2] - stand.outer[0], stand.outer[3] - stand.outer[1]
        if x > x1 and x + wide - x1 > width:
            x, top, deep = x1, top + deep + 4 * G, 0
        layout.stands[key] = (_up(x - stand.outer[0]), _up(top - stand.outer[1]), stand)
        x += wide + 5 * G
        deep = max(deep, high)


def _up(value, step=2 * G):
    return -(-value // step) * step


def _to_the_middle(layout, keys):
    x1, y1, x2, y2 = layout.bounds()
    _name, wide, high = paper_for((x2 - x1), (y2 - y1))
    dx = _snap((wide * 1_000_000 - (x1 + x2)) // 2, 2 * G)
    dy = _snap((high * 1_000_000 - (y1 + y2)) // 2 - 5 * G, 2 * G)
    for key in keys:
        x, y, stand = layout.stands[key]
        layout.stands[key] = (x + dx, y + dy, stand)


def paper_for(width, height):
    """The smallest sheet (name, mm, mm) that holds so much, its frame and title block left free."""
    for name, wide, high in PAPERS:
        if width <= (wide - 30) * 1_000_000 and height <= (high - 60) * 1_000_000:
            return name, wide, high
    return PAPERS[-1]


# ------------------------------------------------------------------------------------------------------- the wires
class Router:
    """Wires at right angles on a sheet. `boxes`: what no wire may cross. `pins`: {(x, y): (dx, dy, group)}: the ends of
    the pins. `wires`: [((x1, y1), (x2, y2), group)]. `walls`: as boxes, but a wire may go close by (the pins' lines). A group is what hangs together (any value)."""

    BEND, CROSS, NEAR = 4, 6, 5

    def __init__(self, boxes=(), pins=None, wires=(), soft=(), walls=()):
        self.boxes, self.soft, self.walls = list(boxes), list(soft), list(walls)
        self.pins = dict(pins or {})
        self.wires = list(wires)
        self.names = []  # [((x, y), group)]: where a label holds its net; a crossing there would name both

    def add(self, points, group):
        self.wires += [(a, b, group) for a, b in zip(points, points[1:])]

    def crossed(self, points, groups):
        """How many wires of other groups a way crosses."""
        count = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            for (cx, cy), (dx, dy), group in self.wires:
                if group in groups or (ay == by) == (cy == dy):
                    continue
                x, y, u, v = (cx, ay, (ax, bx), (cy, dy)) if ay == by else (ax, cy, (cx, dx), (ay, by))
                count += min(u) < x < max(u) and min(v) < y < max(v)
        return count

    def rename(self, old, new):
        """Two groups are one now."""
        self.wires = [(a, b, new if g == old else g) for a, b, g in self.wires]
        self.pins = {at: (dx, dy, new if g == old else g) for at, (dx, dy, g) in self.pins.items()}
        self.names = [(at, new if g == old else g) for at, g in self.names]

    def _lines(self, start, goals):
        """The x's and y's a wire may use: the grid the start is on, and the goals' own."""
        points = [start] + list(goals)
        for box in self.boxes:
            points += [(box[0], box[1]), (box[2], box[3])]
        near = [start] + list(goals)
        x1, x2 = min(p[0] for p in near) - 40 * G, max(p[0] for p in near) + 40 * G
        y1, y2 = min(p[1] for p in near) - 40 * G, max(p[1] for p in near) + 40 * G
        xs = {start[0] + G * n for n in range((x1 - start[0]) // G, (x2 - start[0]) // G + 1)}
        ys = {start[1] + G * n for n in range((y1 - start[1]) // G, (y2 - start[1]) // G + 1)}
        return sorted(xs | {g[0] for g in goals}), sorted(ys | {g[1] for g in goals})

    def route(self, start, group, goal, limit=60_000):
        """The points of a wire from `start` to anything of the group `goal` (a pin's end, or anywhere on its wires), or
        None. It leaves and enters pins the way they point, crosses other wires only straight, and touches none."""
        pins, wires = self.pins, self.wires
        targets = {}
        for at, (dx, dy, g) in pins.items():
            if g == goal:
                targets[at] = (dx, dy)
        own = [(a, b) for a, b, g in wires if g == goal]
        mine = [(a, b) for a, b, g in wires if g == group]
        others = [(a, b) for a, b, g in wires if g not in (goal, group)]
        ends = [p for wire in own for p in wire]
        if not targets and not own:
            return None
        xs, ys = self._lines(start, list(targets) + ends)
        xi, yi = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
        blocked_pins = {at for at, (_x, _y, g) in pins.items() if g not in (goal,) and at != start}
        stops = {p for wire in others for p in wire} | {at for at, g in self.names if g not in (goal, group)}
        across, up = {}, {}  # the other wires, by the line they lie on
        for (ax, ay), (bx, by) in others:
            if ay == by:
                across.setdefault(ay, []).append((min(ax, bx), max(ax, bx)))
            elif ax == bx:
                up.setdefault(ax, []).append((min(ay, by), max(ay, by)))
        for (ax, ay), (bx, by) in mine:  # (its own wires: not along them)
            if ay == by:
                across.setdefault(ay, []).append((min(ax, bx), max(ax, bx)))
            elif ax == bx:
                up.setdefault(ax, []).append((min(ay, by), max(ay, by)))
        lying, standing = {}, {}  # the goal's wires
        for (ax, ay), (bx, by) in own:
            if ay == by:
                lying.setdefault(ay, []).append((min(ax, bx), max(ax, bx)))
            elif ax == bx:
                standing.setdefault(ax, []).append((min(ay, by), max(ay, by)))

        def goal_wire(x, y):
            return any(a <= x <= b for a, b in lying.get(y, ())) or any(a <= y <= b for a, b in standing.get(x, ()))

        def over(x, y, dx):
            """Whether the point lies on another wire: None no, True crossed at a right angle, False along it."""
            hit = None
            for a, b in across.get(y, ()):
                if a <= x <= b:
                    if dx or not a < x < b:
                        return False
                    hit = True
            for a, b in up.get(x, ()):
                if a <= y <= b:
                    if not dx or not a < y < b:
                        return False
                    hit = True
            return hit

        rim = G * 9 // 10  # (no wire along a body's edge)
        boxes = [(a - rim, b - rim, c + rim, d + rim) for a, b, c, d in self.boxes] + self.walls
        rough = [p for p in targets] + ends

        def guess(x, y):
            return min(abs(x - tx) + abs(y - ty) for tx, ty in rough) / G if not own else 0

        columns, texts = {}, {}  # x -> [(from, to)]: what lies over or under each other there

        def inside(x, y):
            if x not in columns:
                columns[x] = [(b, d) for a, b, c, d in boxes if a < x < c]
            for b, d in columns[x]:
                if b < y < d:
                    return True
            return False

        def near(x, y):
            if x not in texts:
                texts[x] = [(b, d) for a, b, c, d in self.soft if a < x < c]
            for b, d in texts[x]:
                if b < y < d:
                    return True
            return False

        leave = pins.get(start)
        queue = [(guess(*start), 0, start[0], start[1], 0, 0, None)]
        best, came, count = {}, {}, 0
        while queue:
            _all, cost, x, y, dx, dy, before = heapq.heappop(queue)
            state = (x, y, dx, dy)
            if state in came:
                continue
            came[state] = before
            count += 1
            if count > limit:
                return None
            if (x, y) != start:
                way = targets.get((x, y))
                if (way is not None and (dx, dy) != way) or (way is None and goal_wire(x, y)):
                    return _points(came, state)
                if way is not None:
                    continue
            i, j = xi[x], yi[y]
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (nx, ny) == (-dx, -dy) and (dx or dy):
                    continue
                if (x, y) == start and leave is not None and leave[:2] != (nx, ny) and leave[:2] != (0, 0):
                    continue
                turned = bool(dx or dy) and (nx, ny) != (dx, dy)
                if turned and over(x, y, nx) is not None and (x, y) != start:
                    continue  # (no corner on another wire)
                ni, nj = i + nx, j + ny
                if not (0 <= ni < len(xs) and 0 <= nj < len(ys)):
                    continue
                qx, qy = xs[ni], ys[nj]
                if (qx, qy) in blocked_pins or (qx, qy) in stops or inside(qx, qy):
                    continue
                if inside((x + qx) // 2, (y + qy) // 2):
                    continue
                crossing = over(qx, qy, nx)
                if crossing is False and not ((qx, qy) in targets or goal_wire(qx, qy)):
                    continue
                middle = over((x + qx) // 2, (y + qy) // 2, nx)
                if middle is False:
                    continue
                more = (abs(qx - x) + abs(qy - y)) / G + (self.BEND if turned else 0) + (self.CROSS if crossing else 0)
                way = targets.get((qx, qy))
                if way is not None and (nx, ny) != (-way[0], -way[1]):
                    more += self.BEND - 1  # (into the pin's end from the side)
                if near(qx, qy):
                    more += self.NEAR
                state = (qx, qy, nx, ny)
                total = cost + more
                if state not in came and total < best.get(state, 1e18):
                    best[state] = total
                    heapq.heappush(queue, (total + guess(qx, qy), total, qx, qy, nx, ny, (x, y, dx, dy)))
        return None


def _points(came, state):
    path = []
    while state is not None:
        path.append((state[0], state[1]))
        state = came[state]
    path.reverse()
    out = path[:1]
    for before, here, after in zip(path, path[1:], path[2:]):
        if not (before[0] == here[0] == after[0] or before[1] == here[1] == after[1]):
            out.append(here)
    return out + path[-1:]
