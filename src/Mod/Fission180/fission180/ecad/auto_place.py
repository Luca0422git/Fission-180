# SPDX-License-Identifier: LGPL-2.1-or-later
"""A first placement of a board's parts: no courtyards on each other, short airwires that cross little, connectors at
the edge, mounting holes in the corners.

    found = propose(board, uids)            uids: the footprints to place (None: every one that is not locked)
    found.places                            {uid: (x, y, angle)}
    found.outline                           (left, top, right, bottom): a board that fits, where there was none

For some tens of parts; a person, or an AI that looks at the picture, does the rest. The way: parts are moved, turned and
swapped at random, a change for the worse is kept less and less often (annealing), then what still overlaps is moved
to the nearest free place. The random numbers are always the same ones: the same board gives the same answer.
Lengths in nm, y down (model.py)."""

import math
import random
import re
from dataclasses import dataclass, field

from . import place
from .auto_layout import is_ground, is_supply
from .units import MM

STEP = MM // 2  # places stand on this grid
GAP = MM // 2  # between courtyards
RIM = MM  # between a courtyard and the board's edge
CONNECTOR = re.compile(r"^(?:J|P|CN|CON|USB)\d", re.I)
# connectors a plug goes into from the side, and which way they open at 0 degrees (y down; ours and KiCad's)
MOUTHS = ((re.compile(r"USB(?!.*Vertical)|TerminalBlock|HDMI|(JST|Molex).*Horizontal", re.I), (0, 1)),
          (re.compile(r"BarrelJack", re.I), (-1, 0)), (re.compile(r"Pin(Header|Socket).*Horizontal", re.I), (1, 0)))  # fmt: skip
FLUSH = re.compile(r"USB|HDMI|BarrelJack", re.I)  # those stand with their front at the board's edge
INSIDE = MM // 5  # ...so much behind it
HOLE = re.compile(r"^(?:H|MH|MK)\d", re.I)


@dataclass
class Proposal:
    places: dict = field(default_factory=dict)
    outline: tuple = None
    airwires: float = 0  # nm, of the parts as proposed
    crowded: list = field(default_factory=list)  # the uids that found no free place on the board


def courtyard(footprint):
    """The box a footprint keeps for itself, in its own frame: its courtyard, or its pads and drawings and a bit."""
    side = "F.CrtYd" if getattr(footprint, "side", "front") == "front" else "B.CrtYd"
    boxes = [_box(g) for g in footprint.graphics if g.layer == side and g.points]
    more = 0
    if not boxes:
        more = MM // 4
        boxes = [_box(g) for g in footprint.graphics if g.layer.endswith(".Fab") and g.points and g.kind != "text"]
        for pad in footprint.pads:
            r = max(pad.width, pad.height, pad.drill) // 2 if pad.angle % 90 else 0
            hw, hh = (pad.width // 2, pad.height // 2) if pad.angle % 180 == 0 else (pad.height // 2, pad.width // 2)
            hw, hh = max(hw, r, pad.drill // 2), max(hh, r, pad.drill // 2)
            boxes.append((pad.x - hw, pad.y - hh, pad.x + hw, pad.y + hh))
    if not boxes:
        return -MM, -MM, MM, MM
    return (min(b[0] for b in boxes) - more, min(b[1] for b in boxes) - more,
            max(b[2] for b in boxes) + more, max(b[3] for b in boxes) + more)  # fmt: skip


def _front(footprint, way):
    """How far its body reaches from its middle to where it opens; None when its drawing does not tell."""
    boxes = [_box(g) for g in footprint.graphics if g.layer.endswith(".Fab") and g.points and g.kind not in ("text", "textbox")]
    if not boxes:
        return None
    return max((b[2] * way[0] if way[0] > 0 else -b[0]) if way[0] else (b[3] if way[1] > 0 else -b[1]) for b in boxes)


def _with_print(footprint, box):
    """The courtyard, and what is printed outside it (the mark of pin 1): that must not lie on a neighbour's pads."""
    side = "F.SilkS" if getattr(footprint, "side", "front") == "front" else "B.SilkS"
    boxes = [_box(g) for g in footprint.graphics if g.layer == side and g.points and g.kind not in ("text", "textbox")]
    for a, b, c, d in boxes:
        box = min(box[0], a + GAP // 2), min(box[1], b + GAP // 2), max(box[2], c - GAP // 2), max(box[3], d - GAP // 2)
    return box


def _box(graphic):
    points = graphic.points
    if graphic.kind == "circle" and len(points) > 1:
        (cx, cy), (px, py) = points[:2]
        r = int(math.hypot(px - cx, py - cy))
        points = [(cx - r, cy - r), (cx + r, cy + r)]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


class _Part:
    def __init__(self, footprint, fixed):
        self.uid, self.fixed = footprint.uid, fixed
        self.x, self.y, self.angle = footprint.x, footprint.y, footprint.angle
        self.reference = footprint.reference
        self.through = any(p.kind in ("thru", "npth") for p in footprint.pads)
        self.side = footprint.side
        self.box = _with_print(footprint, courtyard(footprint))
        self.pads = [(p.x, p.y, p.net) for p in footprint.pads if p.net]
        self.edge = bool(CONNECTOR.match(self.reference)) and not fixed
        name = footprint.name.rpartition(":")[2]
        self.mouth = next((way for kind, way in MOUTHS if kind.match(name) or kind.search(name)), None) if self.edge else None
        self.front = _front(footprint, self.mouth) if self.mouth and FLUSH.search(name) else None
        self.hole = bool(HOLE.match(self.reference)) and not self.pads
        self.frames = {}

    @property
    def area(self):
        return (self.box[2] - self.box[0] + 2 * GAP) * (self.box[3] - self.box[1] + 2 * GAP)

    def frame(self, angle):
        """(box, pads) about (0, 0) when it is turned so."""
        got = self.frames.get(angle)
        if got is None:
            matrix = place.turn(angle)
            corners = [place.apply(matrix, x, y) for x in self.box[::2] for y in self.box[1::2]]
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            pads = {}
            for x, y, net in self.pads:
                pads.setdefault(net, []).append(place.apply(matrix, x, y))
            got = self.frames[angle] = ((min(xs), min(ys), max(xs), max(ys)), pads)
        return got

    def opens(self):
        """Where it opens now: (-1, 0) to the left... None: anywhere."""
        if self.mouth is None:
            return None
        x, y = place.apply(place.turn(self.angle), *(v * 1000 for v in self.mouth))
        return round(x / 1000), round(y / 1000)

    def here(self):
        a, b, c, d = self.frame(self.angle)[0]
        return a + self.x, b + self.y, c + self.x, d + self.y


def _inside(x, y, ring):
    hit = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


class _Board:
    def __init__(self, parts, rings, weigh):
        self.parts, self.rings = parts, rings  # rings: [outer, hole, hole...]
        xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
        self.x1, self.y1, self.x2, self.y2 = min(xs), min(ys), max(xs), max(ys)
        self.plain = len(rings) == 1 and len(rings[0]) == 4 and len(set(xs)) == 2 and len(set(ys)) == 2
        self.nets, self.members = {}, {}
        for part in parts:
            for net in {net for _x, _y, net in part.pads}:
                self.nets.setdefault(net, []).append(part)
        self.nets = {n: p for n, p in self.nets.items() if len(p) > 1 or sum(1 for q in p[0].pads if q[2] == n) > 1}
        self.weight = {n: weigh.get(n, 0.35 if is_ground(n) else 0.6 if is_supply(n) else 1.0) for n in self.nets}
        self.of = {id(part): [n for n, those in self.nets.items() if part in those] for part in parts}
        self.edges, self.sums = {}, {}
        self.careful = True  # (count crossings as well)
        for net in self.nets:
            self._run(net)

    def _run(self, net):
        edges = self.edges[net] = self.tree(net)
        self.sums[net] = self.weight[net] * sum(abs(a - c) + abs(b - d) for a, b, c, d in edges) / MM

    def tree(self, net):
        """The airwires of a net: [(x1, y1, x2, y2)], the shortest tree over its pads."""
        spots = []
        for number, part in enumerate(self.nets[net]):
            for x, y in part.frame(part.angle)[1].get(net, ()):
                spots.append((x + part.x, y + part.y, number))
        out, here = [], spots[0]
        rest = [[1 << 62, here, spot] for spot in spots[1:]]  # [how far, from which, the spot]
        while rest:
            hx, hy, who = here
            best = None
            for one in rest:
                x, y, part = one[2]
                far = 0 if part == who else (x - hx if x > hx else hx - x) + (y - hy if y > hy else hy - y)
                if far < one[0]:
                    one[0], one[1] = far, here
                if best is None or one[0] < best[0]:
                    best = one
            rest.remove(best)
            here = best[2]
            if best[0]:
                out.append((best[1][0], best[1][1], here[0], here[1]))
        return out

    def length(self, nets):
        return sum(self.sums[n] for n in nets)

    def crossings(self, nets):
        mine = [(e, n) for n in nets if self.weight[n] >= 1 for e in self.edges[n]]
        count = 0
        for other, edges in self.edges.items():  # (supplies mostly become areas of copper: what they cross counts little)
            if self.weight[other] < 1:
                continue
            for e, n in mine:
                if other == n or (other in nets and other < n):
                    continue
                for f in edges:
                    count += _cross(e, f)
        return count

    def _apart(self, a, b):
        return a.side != b.side and not a.through and not b.through

    def clash(self, part):
        """How much a part lies on others (mm2, and a bit for touching) and off the board (mm)."""
        a = part.here()
        total = 0.0
        for other in self.parts:
            if other is part or self._apart(part, other):
                continue
            b = other.here()
            wide = min(a[2], b[2]) - max(a[0], b[0]) + GAP
            high = min(a[3], b[3]) - max(a[1], b[1]) + GAP
            if wide > 0 and high > 0:
                total += 4 + 3 * (wide / MM) * (high / MM) + min(wide, high) / MM
        return total + self.off(a, part)

    def off(self, a, part):
        rim = RIM if not part.edge else RIM // 2
        if self.plain:
            far = max(0, self.x1 + rim - a[0]) + max(0, self.y1 + rim - a[1])
            far += max(0, a[2] + rim - self.x2) + max(0, a[3] + rim - self.y2)
            return 4 + 6 * far / MM if far else 0.0
        xs = (a[0] - rim, (a[0] + a[2]) // 2, a[2] + rim)
        ys = (a[1] - rim, (a[1] + a[3]) // 2, a[3] + rim)
        total = 0.0
        for x in xs:
            for y in ys:
                if not _inside(x, y, self.rings[0]) or any(_inside(x, y, ring) for ring in self.rings[1:]):
                    total += 8 + 0.2 * (abs(x - (self.x1 + self.x2) // 2) + abs(y - (self.y1 + self.y2) // 2)) / MM
        for ring in self.rings[1:]:  # (a small hole under its middle)
            total += sum(20 for x, y in ring[:: max(1, len(ring) // 8)] if a[0] - rim < x < a[2] + rim and a[1] - rim < y < a[3] + rim)
        return total

    def wish(self, part):
        """A connector wants to be at an edge, its long side along it."""
        if not part.edge:
            return 0.0
        a = part.here()
        sides = (a[0] - self.x1, self.x2 - a[2], a[1] - self.y1, self.y2 - a[3])
        near = min(sides)
        wide, high = a[2] - a[0], a[3] - a[1]
        lies = near in sides[2:]
        across = (high > wide * 1.2) if lies else (wide > high * 1.2)
        mouth = part.opens()
        if mouth is not None:  # (a plug has to get in)
            far = sides[{(-1, 0): 0, (1, 0): 1, (0, -1): 2, (0, 1): 3}[mouth]]
            return 2.0 * abs(far) / MM + (0 if far == near else 12)
        return 2.0 * abs(near) / MM + (6 if across else 0)

    def cost(self, part):
        nets = self.of[id(part)]
        crossed = 2.5 * self.crossings(nets) if self.careful else 0
        return self.length(nets) + crossed + 6 * self.clash(part) + self.wish(part)

    def redo(self, part):
        for net in self.of[id(part)]:
            self._run(net)


def _cross(e, f):
    ax, ay, bx, by = e
    cx, cy, dx, dy = f
    if max(ax, bx) <= min(cx, dx) or max(cx, dx) <= min(ax, bx) or max(ay, by) <= min(cy, dy) or max(cy, dy) <= min(ay, by):
        return False
    one = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    two = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    three = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    four = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    return (one > 0) != (two > 0) and (three > 0) != (four > 0)


def _snap(value):
    return int(round(value / STEP)) * STEP


def fitting(parts):
    """A board (left, top, right, bottom) with room for the parts: 4 : 3, whole mm."""
    need = sum(p.area for p in parts if not p.hole) * 2.4
    long = max([max(p.box[2] - p.box[0], p.box[3] - p.box[1]) for p in parts] or [MM]) + 2 * RIM + MM
    wide = max(math.sqrt(need * 4 / 3), long, 10 * MM)
    high = max(need / wide, 10 * MM, min(p_short(parts), long) + 2 * RIM)
    holes = sum(1 for p in parts if p.hole)
    if holes:
        across = max(p.box[2] - p.box[0] for p in parts if p.hole)
        wide, high = wide + 2 * across, high + across
    return 0, 0, int(math.ceil(wide / MM)) * MM, int(math.ceil(high / MM)) * MM


def p_short(parts):
    return max(min(p.box[2] - p.box[0], p.box[3] - p.box[1]) for p in parts)


def propose(board, uids=None, rings=None, corner=(100 * MM, 100 * MM), work=1.0):
    """See the module's text. rings: the board's outline and its cut-outs, each a list of points; None: one is proposed
    with its upper left corner at `corner`. work: how long to try (1: about a second for ten parts)."""
    chosen = {f.uid for f in board.footprints if not f.locked} if uids is None else set(uids)
    parts = [_Part(f, f.uid not in chosen) for f in board.footprints]
    free = [p for p in parts if not p.fixed]
    if not free:
        return Proposal()
    own = rings is None
    if own:
        x1, y1, x2, y2 = fitting(parts)
        held = [p.here() for p in parts if p.fixed]
        if held:  # (round what stands already)
            corner = (min(b[0] for b in held) - 3 * MM, min(b[1] for b in held) - 3 * MM)
            x2 = max(x2, max(b[2] for b in held) - corner[0] + 3 * MM)
            y2 = max(y2, max(b[3] for b in held) - corner[1] + 3 * MM)
        x1, y1, x2, y2 = corner[0], corner[1], corner[0] + x2, corner[1] + y2
        rings = [[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]]
    rings = [[tuple(p) for p in ring] for ring in rings]
    rings = [ring[:-1] if len(ring) > 3 and ring[0] == ring[-1] else ring for ring in rings]
    field_ = _Board(parts, rings, {})
    _corners(field_, [p for p in free if p.hole])
    free = [p for p in free if not p.fixed]
    rng = random.Random(180)
    _start(field_, free, rng)
    _anneal(field_, free, rng, work)
    crowded = [p.uid for p in free if not _settle(field_, p)]
    if not own and not crowded and all(p.hole for p in parts if p not in free):
        _amid(field_, free)
    for part in free:
        _level(part)
    result = Proposal({p.uid: (p.x, p.y, p.angle) for p in parts if p.uid in chosen}, None, 0, crowded)
    if own:
        boxes = [p.here() for p in parts]
        out = lambda v, way: (math.floor if way < 0 else math.ceil)(v / MM) * MM  # noqa: E731
        result.outline = (
            out(min(b[0] for b in boxes) - RIM, -1), out(min(b[1] for b in boxes) - RIM, -1),
            out(max(b[2] for b in boxes) + RIM, 1), out(max(b[3] for b in boxes) + RIM, 1))  # fmt: skip
    x1, y1, x2, y2 = result.outline or (field_.x1, field_.y1, field_.x2, field_.y2)
    for part in free:
        way = part.opens() if part.front else None
        if way:
            to = {(-1, 0): part.x - x1, (1, 0): x2 - part.x, (0, -1): part.y - y1, (0, 1): y2 - part.y}[way] - part.front - INSIDE
            if abs(to) < 4 * MM and (own or _straight(field_, part, way, to)):  # (it stands at that edge: now with its front in line with it)
                part.x, part.y = part.x + way[0] * to, part.y + way[1] * to
                field_.redo(part)
                result.places[part.uid] = (part.x, part.y, part.angle)
    result.airwires = sum(math.hypot(a - c, b - d) for edges in field_.edges.values() for a, b, c, d in edges)
    return result


def _straight(field_, part, way, to):
    """Is the board's edge a straight line in front of a connector that moves by `to`?"""
    a, b, c, d = part.here()
    along = [(b, d), (a, c)][way[0] == 0]
    front = (part.x if way[0] else part.y) + sum(way) * (to + part.front)
    for spot in (along[0], sum(along) // 2, along[1]):
        for more, wanted in ((-MM // 2, True), (MM // 2, False)):
            deep = front + sum(way) * (INSIDE + more)
            if _inside(*((deep, spot) if way[0] else (spot, deep)), field_.rings[0]) != wanted:
                return False
    return True


def _corners(field_, holes):
    """Mounting holes: one in each corner, as far as they go."""
    for part, (right, low) in zip(holes, ((0, 0), (1, 1), (1, 0), (0, 1))):
        a = part.frame(0)[0]
        part.angle = 0
        part.x = field_.x2 - RIM - a[2] if right else field_.x1 + RIM - a[0]
        part.y = field_.y2 - RIM - a[3] if low else field_.y1 + RIM - a[1]
        if field_.off(part.here(), part) == 0:
            part.fixed = True


def _start(field_, free, rng):
    for part in free:
        part.angle = 0
        a, b, c, d = part.frame(0)[0]
        part.x = _snap((field_.x1 + field_.x2 - a - c) // 2 + rng.uniform(-0.3, 0.3) * (field_.x2 - field_.x1))
        part.y = _snap((field_.y1 + field_.y2 - b - d) // 2 + rng.uniform(-0.3, 0.3) * (field_.y2 - field_.y1))
    for part in free:
        field_.redo(part)


def _anneal(field_, free, rng, work):
    rounds = int(min(12_000, 500 * len(free) + 1_500) * work)
    size = max(field_.x2 - field_.x1, field_.y2 - field_.y1)
    hot, cold = 25.0, 0.05
    for turn in range(rounds):
        share = turn / rounds
        heat = hot * (cold / hot) ** share
        field_.careful = share > 0.55 or len(free) < 12
        part = rng.choice(free)
        was = (part.x, part.y, part.angle)
        what = rng.random()
        other = None
        if what < 0.62:
            reach = size * (0.5 * (1 - share) ** 2 + 0.01)
            part.x = _snap(part.x + rng.gauss(0, reach))
            part.y = _snap(part.y + rng.gauss(0, reach))
        elif what < 0.7 and part.edge:
            _to_edge(field_, part, rng)
        elif what < 0.88 or len(free) < 2:
            part.angle = (part.angle + rng.choice((90, 180, 270))) % 360
        else:
            other = rng.choice(free)
            if other is part:
                continue
        now = (part.x, part.y, part.angle)
        if now == was and other is None:
            continue
        # (the cost before: with the part where it was)
        part.x, part.y, part.angle = was
        if other is not None:
            theirs = (other.x, other.y, other.angle)
            before = field_.cost(part) + field_.cost(other)
            part.x, part.y, other.x, other.y = other.x, other.y, part.x, part.y
            field_.redo(part), field_.redo(other)
            after = field_.cost(part) + field_.cost(other)
        else:
            before = field_.cost(part)
            part.x, part.y, part.angle = now
            field_.redo(part)
            after = field_.cost(part)
        if after > before and rng.random() >= math.exp((before - after) / heat):
            part.x, part.y, part.angle = was
            field_.redo(part)
            if other is not None:
                other.x, other.y, other.angle = theirs
                field_.redo(other)


def _to_edge(field_, part, rng):
    part.angle = rng.choice((0, 90, 180, 270))
    a, b, c, d = part.frame(part.angle)[0]
    side = rng.randrange(4)
    along = rng.random()
    if side < 2:
        part.x = field_.x1 + RIM // 2 - a if side == 0 else field_.x2 - RIM // 2 - c
        part.y = _snap(field_.y1 + along * (field_.y2 - field_.y1))
    else:
        part.y = field_.y1 + RIM // 2 - b if side == 2 else field_.y2 - RIM // 2 - d
        part.x = _snap(field_.x1 + along * (field_.x2 - field_.x1))


def _settle(field_, part):
    """Moves a part that lies on another, or off the board, to the nearest place where it does not."""
    if not field_.clash(part):
        return True
    x, y, angle = part.x, part.y, part.angle
    best = None
    reach = int(max(field_.x2 - field_.x1, field_.y2 - field_.y1) // STEP)
    for ring in range(1, reach + 1):
        for i in range(-ring, ring + 1):
            for dx, dy in ((i, -ring), (i, ring), (-ring, i), (ring, i)):
                for turned in (angle, (angle + 90) % 360):
                    part.x, part.y, part.angle = x + dx * STEP, y + dy * STEP, turned
                    if not field_.clash(part):
                        field_.redo(part)
                        cost = field_.cost(part)
                        if best is None or cost < best[0]:
                            best = (cost, part.x, part.y, part.angle)
        if best is not None:
            break
    if best is None:
        part.x, part.y, part.angle = x, y, angle
        field_.redo(part)
        return False
    _cost, part.x, part.y, part.angle = best
    field_.redo(part)
    return True


def _amid(field_, free):
    """The parts as one group to the middle of a board that has room to spare; connectors stay at their edges."""
    boxes = [p.here() for p in free]
    box = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    dx, dy = (field_.x1 + field_.x2 - box[0] - box[2]) // 2, (field_.y1 + field_.y2 - box[1] - box[3]) // 2
    for part, b in zip(free, boxes):
        if part.edge:
            sides = (b[0] - field_.x1, field_.x2 - b[2], b[1] - field_.y1, field_.y2 - b[3])
            near = min(sides)
            if near < 3 * MM:
                dx, dy = (0, dy) if near in sides[:2] else (dx, 0)
    for share in (1, 0.5):
        shift = _snap(dx * share), _snap(dy * share)
        for part in free:
            part.x, part.y = part.x + shift[0], part.y + shift[1]
        if not any(field_.clash(part) for part in free):
            break
        for part in free:
            part.x, part.y = part.x - shift[0], part.y - shift[1]
    for part in free:
        field_.redo(part)


def _level(part):
    part.x, part.y, part.angle = int(part.x), int(part.y), part.angle % 360
