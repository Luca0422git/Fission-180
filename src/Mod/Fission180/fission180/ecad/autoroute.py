# SPDX-License-Identifier: LGPL-2.1-or-later
"""A simple autorouter: joins what is still open on a board.

    made = propose(design, nets=None)       # works on its own; the design is not changed
    made.left                               # [(net, why)]: what it could not join
    uids = made.apply(design)               # the tracks and vias into the design (inside electronics.edit)

How: the board becomes a grid. Every connection looks for its cheapest way over it (A*), at first straight over the others;
then those that share a place are taken out and look again, at a price for shared places that rises from round to round, until
each has a way of its own (L. McMurchie and C. Ebeling, "PathFinder: a negotiation-based performance-driven routing algorithm
for FPGAs", 1995). At the end each way is looked at with the router's exact shapes (route.World), drawn tight, and
only what keeps the rules is given back: what does not fit stays open, and is said.

What a person drew stays as it is. A net with a pour gets short ways to the pour's layer, no traces beside it."""

import heapq
import math
import time
from array import array
from dataclasses import dataclass, field

from . import board_ops, geom, model, place
from .connect import Connections
from .geom import Shape
from .route import World
from .route_field import SPARE, Field, grown, length, octagons, tidy

MANY = 900_000  # places of the grid over all layers, at most
STEPS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
ROOT2 = math.sqrt(2)
VIA_COST = 9.0  # as so many steps
AGAINST = 1.35  # a step across the direction of its layer
EAGER = 1.25  # looks towards the goal first: a little longer ways, found much sooner
HARD = -1


@dataclass
class Run:
    """One connection of a net: `pieces`: [(layer, [points])], `vias`: [(x, y)]."""

    net: str
    pieces: list = field(default_factory=list)
    vias: list = field(default_factory=list)


@dataclass
class Made:
    runs: list = field(default_factory=list)
    left: list = field(default_factory=list)  # [(net, why)]
    asked: int = 0  # how many connections were open
    rounds: int = 0
    seconds: float = 0.0
    stopped: bool = False
    grid: int = 0  # nm

    @property
    def joined(self):
        return self.asked - len(self.left)

    @property
    def length(self):
        return sum(length(points) for run in self.runs for _layer, points in run.pieces)

    @property
    def via_count(self):
        return sum(len(run.vias) for run in self.runs)

    def apply(self, design):
        uids = []
        for run in self.runs:
            for layer, points in run.pieces:
                uids += board_ops.add_track(design, points, layer, net=run.net)
            for x, y in run.vias:
                uids += board_ops.add_via(design, x, y, net=run.net)
        return uids

    def words(self):
        text = "%d of %d connections routed, %d vias, %.0f mm of traces." % (self.joined, self.asked, self.via_count, self.length / 1e6)
        if self.left:
            nets = list(dict.fromkeys(net for net, _why in self.left))
            text += " Still open: %s%s." % (", ".join(nets[:8]), " and %d more nets" % (len(nets) - 8) if len(nets) > 8 else "")
        return text


class _Kind:
    """The nets that are alike in width, via and clearance, and where these may go. `owner[layer][place]`: 0: free, a
    net's number: only for that net, HARD: for none. `via`: the same for a via, over all layers. `busy`, `busy_via`: how
    many of the routed nets are too near to that place."""

    def __init__(self, net, rules, count, places):
        self.net = net
        one = rules.net_class(net)
        self.width, (self.size, self.drill), self.clearance = rules.width(net), rules.via(net), one.clearance
        self.half = (self.width + 1) // 2
        self.owner = [array("i", bytes(4 * places)) for _ in range(count)]
        self.via = array("i", bytes(4 * places))
        self.busy = [bytearray(places) for _ in range(count)]
        self.busy_via = bytearray(places)


class _Board:
    def __init__(self, design, nets, layers):
        self.design, self.board = design, design.board
        self.world = World(design)
        self.layers = [one for one in self.board.copper if one in layers] if layers else list(self.board.copper)
        self.rules = self.world.rules
        self.numbers = {}
        self._size(nets)
        self.kinds, self.kind_of = {}, {}
        for net in nets:
            one = self.rules.net_class(net)
            key = self.rules.width(net), self.rules.via(net), one.clearance
            if key not in self.kinds:
                self.kinds[key] = _Kind(net, self.rules, len(self.layers), self.places)
                self._fill(self.kinds[key])
            self.kind_of[net] = self.kinds[key]
        self.past = [array("f", bytes(4 * self.places)) for _ in self.layers]
        self.fields = {}
        self.painted = {}

    def number(self, net):
        return self.numbers.setdefault(net, len(self.numbers) + 1) if net else HARD

    def _size(self, nets):
        boxes = [item.bounds for item in self.world.items.on("Edge.Cuts")]
        if not boxes:
            margin = 5_000_000
            boxes = [(a - margin, b - margin, c + margin, d + margin) for layer in self.layers for a, b, c, d in (item.bounds for item in self.world.items.on(layer))]
        x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        pitch = min((self.rules.width(net) + self.rules.net_class(net).clearance) / 2 for net in nets)
        least = math.sqrt((x2 - x1) * (y2 - y1) * len(self.layers) / MANY)
        pitch = max(50_000, least, min(pitch, 250_000))
        self.pitch = pitch = int(math.ceil(pitch / 12_700) * 12_700)
        self.x0, self.y0 = int(x1 // pitch * pitch), int(y1 // pitch * pitch)
        self.columns = int((x2 - self.x0) // pitch) + 2
        self.rows = int((y2 - self.y0) // pitch) + 2
        self.places = self.columns * self.rows

    def at(self, spot):
        return self.x0 + spot % self.columns * self.pitch, self.y0 + spot // self.columns * self.pitch

    # ---- what is in the way
    def _area(self, values, area, number):
        """Gives all places inside an eight-sided area to a net."""
        x1, x2, y1, y2, s1, s2, d1, d2 = area[:8]
        pitch, x0, y0, columns = self.pitch, self.x0, self.y0, self.columns
        first, last = max(0, int((y1 - y0) // pitch)), min(self.rows - 1, int((y2 - y0) // pitch) + 1)
        for row in range(first, last + 1):
            y = y0 + row * pitch
            if not y1 < y < y2:
                continue
            left, right = max(x1, s1 - y, d1 + y), min(x2, s2 - y, d2 + y)
            a = max(0, int((left - x0) // pitch) + 1)
            b = min(columns - 1, -int(-(right - x0) // pitch) - 1)
            base = row * columns
            for spot in range(base + a, base + b + 1):
                before = values[spot]
                if before != number:
                    values[spot] = number if before == 0 else HARD

    def _fill(self, kind):
        world, limits, net = self.world, self.design.rules, kind.net
        ring = kind.size / 2
        for index, layer in enumerate(self.layers):
            for item in world.items.on(layer):
                if item.kind == "zone":
                    continue
                number, gap = self.number(item.net), world.gap(item, net)
                for one in octagons(item.shape):
                    self._area(kind.owner[index], grown(one, item.shape.radius + gap + kind.half), number)
        copper = {}
        for layer in self.board.copper:  # (a via goes through all of them)
            for item in world.items.on(layer):
                if item.kind != "zone":
                    copper[id(item)] = item
        for item in copper.values():
            smd = item.kind == "pad" and not item.thing.drill
            for one in octagons(item.shape):
                self._area(kind.via, grown(one, item.shape.radius + world.gap(item, net) + ring), self.number(item.net))
                if smd:  # (no via in or half on a pad that gets solder paste: it would draw the solder away)
                    self._area(kind.via, grown(one, item.shape.radius + ring), HARD)
        for item in world.items.on("holes"):
            number = HARD if item.kind == "npth" else self.number(item.net)
            for one in octagons(item.shape):
                for values in kind.owner:
                    self._area(values, grown(one, item.shape.radius + limits.hole_clearance + kind.half), number)
                self._area(kind.via, grown(one, item.shape.radius + limits.hole_clearance + ring), number)
                self._area(kind.via, grown(one, item.shape.radius + limits.hole_to_hole + kind.drill / 2), HARD)
        for item in world.items.on("Edge.Cuts"):
            for one in octagons(item.shape):
                for values in kind.owner:
                    self._area(values, grown(one, item.shape.radius + limits.edge_clearance + kind.half), HARD)
                self._area(kind.via, grown(one, item.shape.radius + limits.edge_clearance + ring), HARD)
        for keepout, there, lines, _area in world.fences:
            for item in lines:
                for one in octagons(item.shape):
                    if keepout.get("tracks"):
                        for index, layer in enumerate(self.layers):
                            if layer in there:
                                self._area(kind.owner[index], grown(one, kind.half), HARD)
                    if keepout.get("vias"):
                        self._area(kind.via, grown(one, ring), HARD)
            if keepout.get("vias"):
                for zone_ring in self._rings_of(lines):
                    for spot in self.inside(zone_ring):
                        kind.via[spot] = HARD

    @staticmethod
    def _rings_of(lines):
        return [[[line.shape.points[0] for line in lines]]]

    def inside(self, rings):
        """The places inside a polygon ([outer ring, holes...])."""
        out = []
        for row in range(self.rows):
            y = self.y0 + row * self.pitch + 0.5
            cuts = []
            for ring in rings:
                for (ax, ay), (bx, by) in zip(ring, list(ring[1:]) + list(ring[:1])):
                    if (ay > y) != (by > y):
                        cuts.append(ax + (y - ay) * (bx - ax) / (by - ay))
            cuts.sort()
            for a, b in zip(cuts[::2], cuts[1::2]):
                first, last = max(0, int((a - self.x0) // self.pitch) + 1), min(self.columns - 1, int((b - self.x0) // self.pitch))
                out.extend(range(row * self.columns + first, row * self.columns + last + 1))
        return out

    # ---- what the routed ones take
    def _around(self, radius, off=0.0):
        """[(dx, dy, how much further in the grid)] of the places nearer than `radius` to one; `off`: to the middle of four."""
        reach, columns = int(radius // self.pitch) + 1, self.columns
        limit = ((radius - 1) / self.pitch) ** 2
        near = range(-reach, reach + 2)
        return [(dx, dy, dy * columns + dx) for dx in near for dy in near if (dx - off) ** 2 + (dy - off) ** 2 < limit]

    def _disc(self, into, x, y, radius):
        """The places nearer than `radius` to any point of the board."""
        pitch, x0, y0 = self.pitch, self.x0, self.y0
        for row in range(max(0, int((y - radius - y0) // pitch)), min(self.rows - 1, int((y + radius - y0) // pitch) + 1) + 1):
            high = radius * radius - (y0 + row * pitch - y) ** 2
            if high <= 0:
                continue
            wide = math.sqrt(high) - 1
            first, last = max(0, math.ceil((x - wide - x0) / pitch)), min(self.columns - 1, math.floor((x + wide - x0) / pitch))
            into.update(range(row * self.columns + first, row * self.columns + last + 1))

    def paint(self, net, ways):
        """A net's ways: the places around them are taken for the others."""
        mine = self.kind_of[net]
        marks = []
        limits = self.design.rules
        columns, rows = self.columns, self.rows
        for kind in self.kinds.values():
            gap = max(mine.clearance, kind.clearance, limits.clearance)
            layers = [set() for _ in self.layers]
            holes = set()
            near = mine.half + kind.half + gap
            by_track, by_slant = self._around(near), self._around(near, 0.5)
            by_via = self._around(mine.size / 2 + kind.half + gap)
            via_by_track = self._around(mine.half + kind.size / 2 + gap)
            via_by_via = self._around(max((mine.size + kind.size) / 2 + gap, (mine.drill + kind.drill) / 2 + limits.hole_to_hole))

            def spread(into, spot, around):
                x, y = spot % columns, spot // columns
                for dx, dy, by in around:
                    if 0 <= x + dx < columns and 0 <= y + dy < rows:
                        into.add(spot + by)

            for way in ways:
                before = None
                for node, link in ((way.nodes[0], way.start), (way.nodes[-1], way.end)):
                    into = layers[node // self.places]
                    for p, q in zip(link, link[1:]):
                        parts = int(math.dist(p, q) / self.pitch * 2) + 1
                        for n in range(parts):
                            x, y = p[0] + (q[0] - p[0]) * n / parts, p[1] + (q[1] - p[1]) * n / parts
                            self._disc(into, x, y, near)
                            self._disc(holes, x, y, mine.half + kind.size / 2 + gap)
                for node in way.nodes:
                    layer, spot = divmod(node, self.places)
                    spread(layers[layer], spot, by_track)
                    if before is not None and before[0] == layer:
                        dx, dy = spot % columns - before[1] % columns, spot // columns - before[1] // columns
                        if dx and dy:  # (the middle of a slanted step is nearer to what lies beside it than its ends)
                            spread(layers[layer], before[1] + min(dx, 0) + min(dy, 0) * columns, by_slant)
                    spread(holes, spot, via_by_track)
                    if before is not None and before[0] != layer:
                        for one in layers:
                            spread(one, spot, by_via)
                        spread(holes, spot, via_by_via)
                    before = layer, spot
            for values, places in zip([*kind.busy, kind.busy_via], [*layers, holes]):
                for spot in places:
                    if values[spot] < 255:
                        values[spot] += 1
                marks.append((values, places))
        self.painted[net] = marks

    def lift(self, net):
        for values, places in self.painted.pop(net, ()):
            for spot in places:
                values[spot] -= 1

    # ---- exact looks
    def field(self, net, layer):
        key = net, layer
        found = self.fields.get(key)
        if found is None:
            world, half = self.world, self.kind_of[net].half
            found = self.fields[key] = Field(lambda box: world.blocks(layer, net, box), half, world.reach + half + SPARE)
        return found


class _Way:
    __slots__ = ("nodes", "start", "end")

    def __init__(self, nodes, start, end):
        self.nodes, self.start, self.end = nodes, start, end  # the last two: points between the copper and the grid


def _entries(board, net, thing):
    """Where a piece of copper can be left: [(node, cost, [points from the copper to the grid's place])]."""
    kind, number, pitch = board.kind_of[net], board.numbers.get(net, 0), board.pitch
    layers = [index for index, layer in enumerate(board.layers) if layer in thing.layers]
    out, seen = [], set()

    def offer(points, layer, far, sure):
        x, y = points[-1]
        column, row = (x - board.x0) / pitch, (y - board.y0) / pitch
        for c in {math.floor(column), math.ceil(column)}:
            for r in {math.floor(row), math.ceil(row)}:
                if not (0 <= c < board.columns and 0 <= r < board.rows):
                    continue
                spot = r * board.columns + c
                node = layer * board.places + spot
                if node in seen or kind.owner[layer][spot] not in (0, number):
                    continue
                end = board.at(spot)
                way = tidy([*points, end])
                if sure and sure(end) or not board.field(net, board.layers[layer]).exact(way):
                    seen.add(node)
                    out.append((node, (far + math.dist((x, y), end)) / pitch, way))

    owner = thing.thing
    if isinstance(owner, model.Track):
        for x, y in _along(owner, 2 * pitch):
            for layer in layers:
                offer([(x, y)], layer, 0.0, None)
        return out
    for x, y in thing.anchors():
        for layer in layers:
            items = [item for item in board.world.items.at(board.layers[layer], x, y, 0) if item.uid == thing.uid or item.thing is owner]

            def on_copper(end, items=items):
                return any(geom.closer(Shape((end,), 0), item.shape, 1) is not None for item in items)

            offer([(x, y)], layer, 0.0, on_copper if items else None)
            if not items:
                continue
            a, b, c, d = items[0].bounds
            for dx, dy in STEPS[::2]:  # (straight out of the pad, along its middle: the only way out between fine pins)
                room = (c - x if dx > 0 else x - a) if dx else (d - y if dy > 0 else y - b)
                far = pitch
                while far < room + 1_300_000:
                    offer([(x, y), (int(x + dx * far), int(y + dy * far))], layer, far, None if far > room else on_copper)
                    far += pitch
    return out


def _along(track, step):
    if track.mid:
        return [(track.x1, track.y1), tuple(track.mid), (track.x2, track.y2)]
    far = math.dist((track.x1, track.y1), (track.x2, track.y2))
    count = max(1, min(200, int(far // step)))
    return [(round(track.x1 + (track.x2 - track.x1) * n / count), round(track.y1 + (track.y2 - track.y1) * n / count)) for n in range(count + 1)]


class _Net:
    """The open pieces of one net: `groups`: [{node: (cost, points)}]."""

    def __init__(self, board, net, connections):
        self.net = net
        pieces = connections.pieces
        self.groups, self.lost = [], 0
        pours = [one for one in board.board.zones if one.net == net and one.keepout is None]
        poured = {}
        for zone in pours:
            layers = [index for index, layer in enumerate(board.layers) if layer in place.expand_layers(zone.layers, board.board.copper)]
            for rings in zone.outline:
                for spot in board.inside(rings):
                    for layer in layers:
                        poured[layer * board.places + spot] = (0.0, [])
        for keys in connections.groups(net):
            real = [key for key in keys if pieces[key].kind != "zone"]
            if not real:
                continue
            entries = {}
            on_pour = False
            for key in real:
                piece = pieces[key]
                if poured and not on_pour:
                    on_pour = self._reaches(board, piece, pours)
                for node, cost, points in _entries(board, net, piece):
                    if node not in entries or cost < entries[node][0]:
                        entries[node] = cost, points
            if on_pour:
                continue  # (the pour joins it)
            if entries:
                self.groups.append(entries)
            else:
                self.lost += 1
        self.pour = poured
        if poured:
            self.pour = {node: value for node, value in poured.items() if board.kind_of[net].owner[node // board.places][node % board.places] in (0, board.numbers.get(net, 0))}

    @staticmethod
    def _reaches(board, piece, pours):
        layers = set(piece.layers)
        for zone in pours:
            if layers & set(place.expand_layers(zone.layers, board.board.copper)):
                for x, y in piece.anchors():
                    if any(_holds(rings, x, y) for rings in zone.outline):
                        return True
        return False

    @property
    def wanted(self):
        return len(self.groups) if self.pour else max(0, len(self.groups) - 1)


def _holds(rings, x, y):
    inside = False
    for ring in rings:
        for (ax, ay), (bx, by) in zip(ring, list(ring[1:]) + list(ring[:1])):
            if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                inside = not inside
    return inside


class _Search:
    def __init__(self, board):
        self.board = board
        size = len(board.layers) * board.places
        self.mark = array("i", bytes(4 * size))
        self.cost = array("d", bytes(8 * size))
        self.parent = array("i", bytes(4 * size))
        self.turn = 0

    def way(self, net, sources, targets, price, strict, stopped=None):
        """A _Way from one of the sources to one of the targets ({node: (cost, points)}); None when there is none."""
        board = self.board
        kind, number = board.kind_of[net], board.numbers.get(net, 0)
        columns, rows, places = board.columns, board.rows, board.places
        count = len(board.layers)
        self.turn += 1
        turn, mark, cost, parent = self.turn, self.mark, self.cost, self.parent
        spots = [node % places for node in targets]
        left, right = min(s % columns for s in spots), max(s % columns for s in spots)
        high, low = min(s // columns for s in spots), max(s // columns for s in spots)

        def ahead(spot):
            x, y = spot % columns, spot // columns
            dx = left - x if x < left else x - right if x > right else 0
            dy = high - y if y < high else y - low if y > low else 0
            return EAGER * (dx + dy - (2 - ROOT2) * min(dx, dy))

        heap = []
        for node, (far, _points) in sources.items():
            mark[node], cost[node], parent[node] = turn, far, -1
            heap.append((far + ahead(node % places), node, 8))
        heapq.heapify(heap)
        owner, busy, past = kind.owner, kind.busy, board.past
        via_owner, via_busy = kind.via, kind.busy_via
        steps = [(dx, dy, dy * columns + dx, ROOT2 if dx and dy else 1.0) for dx, dy in STEPS]
        # odd layers run upright, the others level (with one layer: no matter)
        factors = [[1.0 if count == 1 or dx and dy or (dx != 0) == (layer % 2 == 0) else AGAINST for dx, dy in STEPS] for layer in range(count)]
        ends, best, looked = {}, None, 0
        closed = set()
        while heap:
            total, node, came = heapq.heappop(heap)
            if node < 0:
                best = -node - 1
                break
            if node in closed:
                continue
            closed.add(node)
            looked += 1
            if stopped and looked % 4096 == 0 and stopped():
                return None
            here = cost[node]
            if node in targets:
                end = here + targets[node][0]
                if node not in ends or end < ends[node]:
                    ends[node] = end
                    heapq.heappush(heap, (end, -node - 1, 8))
            layer, spot = divmod(node, places)
            x, y = spot % columns, spot // columns
            values, taken, old, factor = owner[layer], busy[layer], past[layer], factors[layer]
            for direction in range(8):
                turned = (direction - came) % 8 if came < 8 else 0
                if 3 <= turned <= 5:
                    continue  # (never back, never sharper than a right angle)
                dx, dy, by, far = steps[direction]
                if not (0 <= x + dx < columns and 0 <= y + dy < rows):
                    continue
                there = spot + by
                if values[there] != 0 and values[there] != number:
                    continue
                if dx and dy and values[spot + dx] not in (0, number) and values[spot + dy * columns] not in (0, number):
                    continue
                shared = taken[there]
                if shared and strict:
                    continue
                now = here + far * factor[direction] * (1 + old[there]) * (1 + price * shared)
                if turned in (1, 7):
                    now += 0.4
                elif turned in (2, 6):
                    now += 1.5
                other = node + by
                if mark[other] != turn or now < cost[other] - 1e-9:
                    mark[other], cost[other], parent[other] = turn, now, node
                    closed.discard(other)
                    heapq.heappush(heap, (now + ahead(there), other, direction))
            if count > 1 and (via_owner[spot] == 0 or via_owner[spot] == number):
                shared = via_busy[spot]
                if shared and strict:
                    continue
                now = here + VIA_COST * (1 + price * shared)
                for other_layer in range(count):
                    if other_layer != layer:
                        other = other_layer * places + spot
                        if owner[other_layer][spot] not in (0, number):
                            continue
                        if mark[other] != turn or now < cost[other] - 1e-9:
                            mark[other], cost[other], parent[other] = turn, now, node
                            closed.discard(other)
                            heapq.heappush(heap, (now + ahead(spot), other, 8))
        if best is None:
            return None
        nodes = [best]
        while parent[nodes[-1]] >= 0:
            nodes.append(parent[nodes[-1]])
        nodes.reverse()
        return _Way(nodes, sources[nodes[0]][1], targets[best][1])


def _route_net(board, search, one, price, strict, stopped):
    """(ways, how many could not be joined) of a net: piece by piece, each to the nearest of what hangs together."""
    groups = [dict(group) for group in sorted(one.groups, key=len)]
    ways, missing = [], 0
    if one.pour:
        for group in groups:
            way = search.way(one.net, group, one.pour, price, strict, stopped)
            if way is None:
                missing += 1
            else:
                ways.append(way)
        return ways, missing
    while len(groups) > 1:
        group = groups.pop(0)
        others, whose = {}, {}
        for index, other in enumerate(groups):
            for node, value in other.items():
                if node not in others or value[0] < others[node][0]:
                    others[node], whose[node] = value, index
        way = search.way(one.net, group, others, price, strict, stopped)
        if way is None:
            missing += 1
            continue
        ways.append(way)
        joined = groups[whose[way.nodes[-1]]]
        joined.update({node: value for node, value in group.items() if node not in joined})
        for node in way.nodes:
            if node not in joined:
                joined[node] = 0.0, []
        groups.sort(key=len)
    return ways, missing


def _shared(board, net, ways):
    """The nodes of a net's ways that lie too near to another net's."""
    kind, places = board.kind_of[net], board.places
    out = []
    for way in ways:
        before = None
        for node in way.nodes:
            layer, spot = divmod(node, places)
            if kind.busy[layer][spot] > 1 or before is not None and before != layer and kind.busy_via[spot] > 1:
                out.append(node)
            before = layer
    return out


def _run(board, net, way):
    """A _Way as a Run: points, layers, vias."""
    run = Run(net)
    points, layer = [tuple(p) for p in way.start], None
    for node in way.nodes:
        index, spot = divmod(node, board.places)
        here = board.at(spot)
        if layer is not None and index != layer:
            run.pieces.append((board.layers[layer], points))
            run.vias.append(here)
            points = [here]
        elif not points or points[-1] != here:
            points.append(here)
        layer = index
    points += [tuple(p) for p in reversed(way.end)]
    run.pieces.append((board.layers[layer], points))
    run.pieces = [(name, tidy(chain)) for name, chain in run.pieces]
    run.pieces = [(name, chain) for name, chain in run.pieces if len(chain) > 1]
    return run


def _tracks(board, run):
    width = board.kind_of[run.net].width
    kind = board.kind_of[run.net]
    ends = (board.board.copper[0], board.board.copper[-1])
    out = [model.Track(*p, *q, width, layer, run.net) for layer, chain in run.pieces for p, q in zip(chain, chain[1:])]
    return out + [model.Via(x, y, kind.size, kind.drill, list(ends), "through", run.net) for x, y in run.vias]


def _keeps_the_rules(board, run):
    kind = board.kind_of[run.net]
    if any(board.world.via_blocks(x, y, kind.size, kind.drill, run.net) for x, y in run.vias):
        return False
    return not any(_new_field(board, run.net, layer).exact(chain) for layer, chain in run.pieces)


def _new_field(board, net, layer):
    board.fields.pop((net, layer), None)
    return board.field(net, layer)


def propose(design, nets=None, layers=None, rounds=30, seconds=120.0, stopped=None, progress=None):
    """A Made for the open connections of these nets (None: all). `layers`: only on these. `stopped()`: asked often, True ends it with what is
    there. `progress(part from 0 to 1, words)`."""
    begun = time.monotonic()
    out = Made()
    connections = Connections(design.board)
    wanted = [net for net in connections.nets() if net and (nets is None or net in nets) and connections.airwires(net)]
    out.asked = sum(len(connections.airwires(net)) for net in wanted)
    if not wanted:
        return out
    board = _Board(design, wanted, layers)
    out.grid = board.pitch
    for net in wanted:
        board.number(net)

    def stop():
        if stopped and stopped():
            out.stopped = True
        return out.stopped or time.monotonic() - begun > seconds

    def tell(part, words):
        if progress:
            progress(part, words)

    tell(0.02, "Looking at the board")
    todo = [_Net(board, net, connections) for net in wanted]
    by_name = {one.net: one for one in todo}

    def size(one):
        return sum(math.dist(wire[1], wire[2]) for wire in connections.airwires(one.net))

    order = [one.net for one in sorted(todo, key=lambda one: (one.wanted > 6, size(one)))]
    search = _Search(board)
    ways, price, again = {}, 0.6, list(order)
    best = None
    for number in range(rounds):
        out.rounds = number + 1
        for done, net in enumerate(again):
            if stop():
                break
            board.lift(net)
            ways[net], _missing = _route_net(board, search, by_name[net], price if number else 0.3, False, stop)
            board.paint(net, ways[net])
            tell(0.05 + 0.75 * (number + (done + 1) / len(again)) / (number + 4), "Round %d: %s" % (number + 1, net))
        clashes = {net: _shared(board, net, ways[net]) for net in order if net in ways}
        clashes = {net: nodes for net, nodes in clashes.items() if nodes}
        if best is None or len(clashes) <= best:
            best = len(clashes)
        if not clashes or stop():
            break
        for nodes in clashes.values():
            for node in nodes:
                board.past[node // board.places][node % board.places] += 0.6
        again = [net for net in order if net in clashes]
        if number % 2:
            again.reverse()  # (so that the same two do not swap places for ever)
        price *= 1.6

    # exact: the ways without a clash first; what does not fit looks once more round what is there
    tell(0.85, "Checking the ways")
    clash = {net: len(_shared(board, net, ways[net])) for net in ways}
    failed = {}
    for net in sorted(ways, key=lambda net: (clash[net], order.index(net))):
        good = []
        for way in ways[net]:
            run = _run(board, net, way)
            if _keeps_the_rules(board, run):
                good.append((way, run))
                for one in _tracks(board, run):
                    board.world.items.update(one)
            else:
                failed[net] = True
        if len(good) < len(ways[net]):
            board.lift(net)
            board.paint(net, [way for way, _run_ in good])
        out.runs += [run for _way, run in good]
    _second_try(board, search, design, failed, out, stop)
    tell(0.93, "Drawing the ways tight")
    _tighten(board, out, stop)
    _what_is_left(design, wanted, by_name, out)
    out.seconds = time.monotonic() - begun
    tell(1.0, out.words())
    return out


def _copy_with(design, runs):
    copy = design.copy()
    Made(runs=runs).apply(copy)
    return copy


def _second_try(board, search, design, failed, out, stop):
    """What the exact look refused: routed again round everything that is there now."""
    for net in failed:
        if stop():
            return
        other = Connections(_copy_with(design, out.runs).board)
        if not other.airwires(net):
            continue
        board.lift(net)
        one = _Net(board, net, other)
        ways, _missing = _route_net(board, search, one, 0.0, True, stop)
        mine = [run for run in out.runs if run.net == net]
        kept = []
        for way in ways:
            run = _run(board, net, way)
            if _keeps_the_rules(board, run):
                kept.append(way)
                out.runs.append(run)
                for thing in _tracks(board, run):
                    board.world.items.update(thing)
        board.paint(net, kept)
        del mine


def _tighten(board, out, stop):
    """Each way drawn tight, one after the other, with exact shapes. Where another way begins on it, it stays."""
    ends = {}
    for run in out.runs:
        for _layer, chain in run.pieces:
            ends.setdefault(run.net, set()).update((chain[0], chain[-1]))
    for run in out.runs:
        if stop():
            return
        for index, (layer, chain) in enumerate(run.pieces):
            whole = []
            for part in _split(chain, ends[run.net]):
                better = _drawn_tight(board, run.net, layer, part) if len(part) > 2 and part[0] != part[-1] else part
                whole += better[1:] if whole else better
            run.pieces[index] = (layer, whole)


def _split(chain, spots):
    """The chain in pieces that begin and end at the spots that lie on it."""
    parts, now = [], [chain[0]]
    for p, q in zip(chain, chain[1:]):
        on = [s for s in spots if s != p and s != q and _between(p, q, s)]
        for spot in sorted(on, key=lambda s: math.dist(p, s)):
            now.append(spot)
            parts.append(now)
            now = [spot]
        now.append(q)
        if q in spots and q != chain[-1]:
            parts.append(now)
            now = [q]
    if len(now) > 1:
        parts.append(now)
    return parts


def _between(p, q, s):
    if not (min(p[0], q[0]) <= s[0] <= max(p[0], q[0]) and min(p[1], q[1]) <= s[1] <= max(p[1], q[1])):
        return False
    far = math.dist(p, q)
    return far > 0 and abs((q[0] - p[0]) * (s[1] - p[1]) - (q[1] - p[1]) * (s[0] - p[0])) <= far


def _drawn_tight(board, net, layer, chain):
    field_ = _new_field(board, net, layer)
    field_.soften(chain[0], chain[-1])
    better = field_.pull(chain)
    if better == chain or field_.exact(better):
        return chain
    # (its own old tracks are of its net and never in its way; the others see the new ones)
    for uid in [item.uid for item in board.world.items.on(layer) if item.net == net and item.kind == "track" and _is_of(item.thing, chain)]:
        board.world.items.remove(uid)
    for one in _tracks(board, Run(net, [(layer, better)])):
        board.world.items.update(one)
    return better


def _is_of(track, chain):
    ends = {((track.x1, track.y1), (track.x2, track.y2))}
    return any((p, q) in ends for p, q in zip(chain, chain[1:]))


def _what_is_left(design, wanted, by_name, out):
    after = Connections(_copy_with(design, out.runs).board)
    for net in wanted:
        one = by_name[net]
        count = len(after.airwires(net))
        if one.pour:
            count = one.lost + max(0, one.wanted - sum(1 for run in out.runs if run.net == net))
        why = "a pad of it has no way out" if one.lost else "no way was found that keeps the rules"
        out.left += [(net, why)] * count
