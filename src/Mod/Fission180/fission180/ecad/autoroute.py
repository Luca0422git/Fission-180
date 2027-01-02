# SPDX-License-Identifier: LGPL-2.1-or-later
"""A simple autorouter: joins what is still open on a board.

    made = propose(design)                    # works on a copy; or nets=["GND"], or ends=(pads, pads): one connection
    made.words(), made.left                   # what became of it; [(net, "R1.1", "D1.2")]: what it could not join
    uids = made.apply(design)                 # the tracks and vias into the design (inside electronics.edit)
    done = route(design)                      # both, and the pours filled anew: a Report

How: the board becomes a grid. Every connection looks for its cheapest way over it (A*), at first straight over the others;
then those that share a place are taken out and look again, at a price for shared places that rises from round to round, until
each has a way of its own (L. McMurchie and C. Ebeling, "PathFinder: a negotiation-based performance-driven routing algorithm
for FPGAs", 1995). At the end each way is looked at with the router's exact shapes (route.World), drawn tight, and
only what keeps the rules is given back: what does not fit stays open, and is said.

What a person drew stays as it is. A filled pour is copper like any other: its pads get a short way to it. Then the pours
are filled again round the new traces, and what that cut off is joined in a second turn. What found no way with the width
of its net class may be thinner in that turn (said in `narrower`)."""

import heapq
import math
import time
from array import array
from dataclasses import dataclass, field

from . import board_ops, geom, items, model, place, pour
from . import tidy as small
from .connect import Connections
from .geom import Shape
from .route import World
from .route_field import SPARE, Field, grown, length, octagons, tidy
from ..i18n import tjoin, tr, trn

MANY = 900_000  # places of the grid over all layers, at most
STEPS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
ROOT2 = math.sqrt(2)
VIA_COST = 9.0  # as so many steps
AGAINST = 1.35  # a step across the direction of its layer
EAGER = 1.25  # looks towards the goal first: a little longer ways, found much sooner
HARD = -1
THIN = 150_000  # what every maker can etch: thinner only where the design's own rules and classes say so
POURED = 1.6, 4.0  # a step through a poured layer, outside and inside: traces cut it


SPOKE = 4.0  # so much dearer than elsewhere is a place where a pour holds a pad


@dataclass
class Run:
    """One connection of a net: `pieces`: [(layer, [points])], `vias`: [(x, y)]."""

    net: str
    pieces: list = field(default_factory=list)
    vias: list = field(default_factory=list)
    width: int = 0


@dataclass
class Made:
    runs: list = field(default_factory=list)
    left: list = field(default_factory=list)  # [(net, "R1.1", "D1.2")]
    spots: list = field(default_factory=list)  # [((x, y), (x, y))]: where those are
    closed: list = field(default_factory=list)  # ["U3.5"]: pads that no trace gets out of
    tips: list = field(default_factory=list)  # sentences: what may help with what is left
    narrower: list = field(default_factory=list)  # nets that had to go with less than their class's width
    starved: list = field(default_factory=list)  # what the rule check says of pads that a pour now holds by too few spokes
    asked: int = 0  # how many connections were open
    rounds: int = 0
    seconds: float = 0.0
    stopped: bool = False
    grid: int = 0  # nm
    spare: small.Spare = field(default_factory=small.Spare)  # vias of a fanout that these ways do not need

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
        self.spare.apply(design)
        for run in self.runs:
            for layer, points in run.pieces:
                uids += board_ops.add_track(design, points, layer, run.width or None, run.net)
            for x, y in run.vias:
                uids += board_ops.add_via(design, x, y, net=run.net)
        return uids

    def words(self):
        said = [tr("{connections}, {vias}, {length} mm of traces.",
                   connections=trn("{joined} of {n} connection routed", "{joined} of {n} connections routed", self.asked, joined=self.joined),
                   vias=trn("{n} via", "{n} vias", self.via_count), length="%.0f" % (self.length / 1e6))]
        if self.left:
            nets = list(dict.fromkeys(net for net, _a, _b in self.left))
            if len(nets) > 8:
                said.append(trn("Still open: {nets} and {n} more net.", "Still open: {nets} and {n} more nets.", len(nets) - 8, nets=", ".join(nets[:8])))
            else:
                said.append(tr("Still open: {nets}.", nets=", ".join(nets)))
        if self.narrower:
            said.append(tr("Thinner than their net class, to fit between the pads: {nets}.", nets=", ".join(self.narrower[:8])))
        if self.spare.vias:
            count = len(self.spare.vias)
            said.append(trn("{n} via of a fanout led nowhere now and went away.", "{n} vias of a fanout led nowhere now and went away.", count))
        if self.starved:
            said.append(self.cut())
        if self.stopped:
            said.append(tr("Stopped after {seconds} seconds.", seconds="%.0f" % self.seconds))
        text = tjoin(" ", said)
        return text if self.left or self.narrower or self.stopped else model.Fact(text)

    def cut(self):
        """That new traces cut the spokes off by which a pour holds a pad."""
        more = [tr("And {count} more of these.", count="%d" % (len(self.starved) - 1))] if len(self.starved) > 1 else []
        return tjoin(" ", [tr("New traces cut into a copper pour: {problem}", problem=self.starved[0])] + more)


@dataclass
class Report:
    uids: list = field(default_factory=list)
    left: list = field(default_factory=list)  # [(net, "R1.1", "D1.2")]
    notes: list = field(default_factory=list)
    tips: list = field(default_factory=list)  # what may help with what is left
    narrower: list = field(default_factory=list)
    stopped: bool = False


class NoWay(board_ops.BoardError):
    """Why it cannot begin at all, in words for the person."""


class _Kind:
    """The nets that are alike in width, via and clearance, and where these may go. `owner[layer][place]`: 0: free, a
    net's number: only for that net, HARD: for none. `via`: the same for a via, over all layers. `busy`, `busy_via`: how
    many of the routed nets are too near to that place."""

    def __init__(self, net, rules, count, places, width):
        self.net = net
        one = rules.net_class(net)
        self.width, (self.size, self.drill), self.clearance = width, rules.via(net), one.clearance
        self.half = (self.width + 1) // 2
        self.owner = [array("i", bytes(4 * places)) for _ in range(count)]
        self.via = array("i", bytes(4 * places))
        self.busy = [bytearray(places) for _ in range(count)]
        self.busy_via = bytearray(places)


class _Board:
    def __init__(self, design, nets, layers, width_of):
        self.design, self.board = design, design.board
        self.world = World(design)
        self.layers = [one for one in self.board.copper if one in layers] if layers else list(self.board.copper)
        self.rules = self.world.rules
        self.numbers = {}
        self._size(nets, width_of)
        poured = {layer for zone in self.board.zones if zone.keepout is None for layer in place.expand_layers(zone.layers, self.board.copper)}
        inside = self.board.copper[1:-1]
        self.weight = [POURED[layer in inside] if layer in poured else 1.0 for layer in self.layers]
        self.kinds, self.kind_of = {}, {}
        for net in nets:
            one = self.rules.net_class(net)
            key = width_of(net), self.rules.via(net), one.clearance
            if key not in self.kinds:
                self.kinds[key] = _Kind(net, self.rules, len(self.layers), self.places, width_of(net))
                self._fill(self.kinds[key])
            self.kind_of[net] = self.kinds[key]
        self.past = [array("f", bytes(4 * self.places)) for _ in self.layers]
        self._spokes()
        self.fields = {}
        self.painted = {}

    def _spokes(self):
        """It costs more to run where a pour holds a pad by its spokes: one that is cut off from all sides is held by nothing."""
        copper, low = self.board.copper, min(kind.half for kind in self.kinds.values())
        for index, layer in enumerate(self.layers):
            spots = set()
            for zone in self.board.zones:
                if zone.keepout is not None or not zone.net or layer not in place.expand_layers(zone.layers, copper):
                    continue
                shapes = [Shape(polygon[0], 0, True) for polygon in zone.outline]
                for item in self.world.items.on(layer):
                    if item.kind != "pad" or item.net != zone.net or pour.connection(zone, item) != "thermal":
                        continue
                    pad = item.thing
                    drawn, matrix = items.on_layer(pad, layer), place.pad_matrix(item.owner, pad)
                    x, y = place.apply(matrix, drawn.offset_x, drawn.offset_y)
                    if not any(geom.touches(Shape(((x, y),), 0), shape) for shape in shapes):
                        continue
                    turn = pad.thermal_angle if pad.thermal_angle >= 0 else 45 if drawn.shape == "circle" else 90
                    room = (pad.thermal_gap or zone.thermal_gap) + zone.min_width
                    for quarter in range(4):
                        angle = math.radians(turn + 90 * quarter)
                        ux, uy = math.cos(angle), -math.sin(angle)
                        half = drawn.width / 2 if abs(ux) > 0.9 else drawn.height / 2 if abs(uy) > 0.9 else min(drawn.width, drawn.height) / 2
                        ex, ey = drawn.offset_x + ux * (half + room), drawn.offset_y + uy * (half + room)
                        wide = (pad.thermal_width or zone.thermal_width) / 2 + max(zone.clearance, self.design.rules.clearance) + low
                        for part in (0.4, 0.7, 1.0):
                            self._disc(spots, *place.apply(matrix, drawn.offset_x + (ex - drawn.offset_x) * part, drawn.offset_y + (ey - drawn.offset_y) * part), wide)
            for spot in spots:
                self.past[index][spot] += SPOKE

    def number(self, net):
        return self.numbers.setdefault(net, len(self.numbers) + 1) if net else HARD

    def _size(self, nets, width_of):
        boxes = [item.bounds for item in self.world.items.on("Edge.Cuts")]
        if not boxes:
            margin = 5_000_000
            boxes = [(a - margin, b - margin, c + margin, d + margin) for layer in self.layers for a, b, c, d in (item.bounds for item in self.world.items.on(layer))]
        x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        pitch = min((width_of(net) + self.rules.net_class(net).clearance) / 2 for net in nets)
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
        for index, layer in enumerate(self.layers):
            for item in world.items.on(world.bared[layer]) if layer in world.bared else ():
                # (what is bared by the solder mask's opening: roughly here, exactly in _keeps_the_rules)
                if item.net or item.kind == "pad":
                    for one in octagons(item.shape):
                        self._area(kind.owner[index], grown(one, item.shape.radius + world.mask_reach + kind.half), self.number(item.net))
                        self._area(kind.via, grown(one, item.shape.radius + world.mask_reach + ring), self.number(item.net))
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
            if keepout.get("vias") or keepout.get("tracks"):
                for zone_ring in self._rings_of(lines):
                    for spot in self.inside(zone_ring):
                        if keepout.get("vias"):
                            kind.via[spot] = HARD
                        if keepout.get("tracks"):  # (a pad or a via may lie in there: no way begins at it)
                            for index, layer in enumerate(self.layers):
                                if layer in there:
                                    kind.owner[index][spot] = HARD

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
    if thing.kind == "zone":
        shape = thing.items[0].shape
        return [(layer * board.places + spot, 0.0, []) for spot in board.inside([shape.points]) for layer in layers if kind.owner[layer][spot] in (0, number)]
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
    """The open pieces of one net. `groups`: [{node: (cost, points)}]; `real`: which of them have a pad or a trace (an island
    of a pour alone need not be joined, but may be used); `nodes`: {node: [(cost, points, group)]}; `boxes`: of each group."""

    def __init__(self, board, net, connections, ends=None):
        self.net = net
        pieces = connections.pieces
        self.groups, self.real, self.nodes, self.boxes = [], [], {}, []
        self.closed = []  # pads that no trace gets out of
        self.pads = []  # of each group, by name
        for keys in connections.groups(net):
            if ends is not None and not any(id(pieces[key].thing) in ends for key in keys):
                continue
            entries, islands = {}, []
            for key in keys:
                found = _entries(board, net, pieces[key])
                if pieces[key].kind == "zone":
                    islands.append(found)
                    continue
                for node, cost, points in found:
                    if node not in entries or cost < entries[node][0]:
                        entries[node] = cost, points
            for found in islands:
                for node, cost, points in found:
                    entries[node] = cost, points
            if not entries:
                self.closed += [_name(pieces[key], (0, 0)) for key in keys if pieces[key].kind == "pad"]
                continue
            number = len(self.groups)
            self.groups.append(entries)
            self.pads.append([_name(pieces[key], (0, 0)) for key in keys if pieces[key].kind == "pad"])
            self.real.append(any(pieces[key].kind != "zone" for key in keys))
            plain = [(0.0, [], number)]
            for node, (cost, points) in entries.items():
                here = [(cost, points, number)] if points else plain
                self.nodes[node] = self.nodes[node] + here if node in self.nodes else here
            spots = [node % board.places for node in entries]
            across = [spot % board.columns for spot in spots]
            self.boxes.append((min(across), max(across), min(spots) // board.columns, max(spots) // board.columns))


class _Search:
    def __init__(self, board):
        self.board = board
        size = len(board.layers) * board.places
        self.mark = array("i", bytes(4 * size))
        self.cost = array("d", bytes(8 * size))
        self.parent = array("i", bytes(4 * size))
        self.turn = 0

    def way(self, net, sources, hits, box, price, strict, stopped=None):
        """(A _Way, group) from one of the sources ({node: (cost, points)}) to what `hits(node)` gives as (cost, points, group),
        all of it inside the box; None when there is none."""
        board = self.board
        kind, number = board.kind_of[net], board.numbers.get(net, 0)
        columns, rows, places = board.columns, board.rows, board.places
        count = len(board.layers)
        self.turn += 1
        turn, mark, cost, parent = self.turn, self.mark, self.cost, self.parent
        left, right, high, low = box
        eager = EAGER * min(board.weight)

        def ahead(spot):
            x, y = spot % columns, spot // columns
            dx = left - x if x < left else x - right if x > right else 0
            dy = high - y if y < high else y - low if y > low else 0
            return eager * (dx + dy - (2 - ROOT2) * min(dx, dy))

        heap = []
        for node, (far, _points) in sources.items():
            mark[node], cost[node], parent[node] = turn, far, -1
            heap.append((far + ahead(node % places), node, 8))
        heapq.heapify(heap)
        owner, busy, past = kind.owner, kind.busy, board.past
        via_owner, via_busy = kind.via, kind.busy_via
        steps = [(dx, dy, dy * columns + dx, ROOT2 if dx and dy else 1.0) for dx, dy in STEPS]
        # odd layers run upright, the others level (with one layer: no matter)
        factors = [[weight * (1.0 if count == 1 or dx and dy or (dx != 0) == (layer % 2 == 0) else AGAINST) for dx, dy in STEPS] for layer, weight in enumerate(board.weight)]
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
            hit = hits(node)
            if hit is not None:
                end = here + hit[0]
                if node not in ends or end < ends[node][0]:
                    ends[node] = end, hit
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
        return _Way(nodes, sources[nodes[0]][1], ends[best][1][1]), ends[best][1][2]


def _route_net(board, search, one, price, strict, stopped):
    """The ways that join a net: piece by piece, each to the nearest of the others."""
    whose = list(range(len(one.groups)))  # group -> the first of those it hangs together with

    def root(number):
        while whose[number] != number:
            number = whose[number]
        return number

    ways, more, dead = [], {}, set()  # `more`: {node: group} of the ways laid here
    held = {number: dict(group) for number, group in enumerate(one.groups)}
    boxes = dict(enumerate(one.boxes))
    real = {number for number, there in enumerate(one.real) if there}
    nodes = one.nodes
    while len(real) > 1:
        mine = min(real, key=lambda number: (len(held[number]), number))

        def hits(node, mine=mine):
            best = None
            for hit in nodes.get(node, ()):
                there = root(hit[2])
                if there != mine and there not in dead and (best is None or hit[0] < best[0]):
                    best = hit
            if best is None and node in more:
                there = root(more[node])
                if there != mine and there not in dead:
                    best = 0.0, [], there
            return best

        around = [box for number, box in boxes.items() if number != mine]
        box = min(b[0] for b in around), max(b[1] for b in around), min(b[2] for b in around), max(b[3] for b in around)
        found = search.way(one.net, held[mine], hits, box, price, strict, stopped)
        real.discard(mine)
        if found is None:
            dead.add(mine)
            boxes.pop(mine)
            continue
        way, other = found
        other = root(other)
        ways.append(way)
        whose[mine] = other
        real.add(other)
        into = held[other]
        for node, value in held.pop(mine).items():
            into.setdefault(node, value)
        a, b = boxes.pop(mine), boxes[other]
        spots = [node % board.places for node in way.nodes]
        across = [spot % board.columns for spot in spots]
        boxes[other] = min(a[0], b[0], *across), max(a[1], b[1], *across), min(a[2], b[2], min(spots) // board.columns), max(a[3], b[3], max(spots) // board.columns)
        for node in way.nodes:
            into.setdefault(node, (0.0, []))
            more[node] = other
    return ways


def _shut_in(board, net, group):
    """From these places only a small part of the board can be reached, whatever is taken out of the way."""
    kind, number, places = board.kind_of[net], board.numbers.get(net, 0), board.places
    count, seen, todo = len(board.layers), set(group), list(group)
    most = count * places // 20
    while todo:
        if len(seen) > most:
            return False
        layer, spot = divmod(todo.pop(), places)
        x, y = spot % board.columns, spot // board.columns
        near = [layer * places + spot + dy * board.columns + dx for dx, dy in STEPS[::2] if 0 <= x + dx < board.columns and 0 <= y + dy < board.rows]
        if kind.via[spot] in (0, number):
            near += [other * places + spot for other in range(count)]
        for node in near:
            if node not in seen and kind.owner[node // places][node % places] in (0, number):
                seen.add(node)
                todo.append(node)
    return True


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
    run = Run(net, width=board.kind_of[net].width)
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
    least = kind.drill + board.design.rules.hole_to_hole
    if any(0 < math.dist(one, two) < least for n, one in enumerate(run.vias) for two in run.vias[:n]):
        return False  # (the others are in the world by now, those of this way are not)
    for keepout, there, _lines, area in board.world.fences:
        if keepout.get("tracks") and any(layer in there and geom.touches(Shape(tuple(chain), (run.width or kind.width) // 2 - 1), area) for layer, chain in run.pieces):
            return False  # (one that lies in there as a whole touches no line of it)
    return not any(_new_field(board, run.net, layer).exact(chain) for layer, chain in run.pieces)


def _new_field(board, net, layer):
    board.fields.pop((net, layer), None)
    return board.field(net, layer)


def _once(design, nets, layers, ends, width_of, rounds, until, stopped, progress):
    """One turn: a Made with its runs, how many rounds, nm of the grid, the pads with no way out."""
    connections = Connections(design.board)
    wanted = [net for net in connections.nets() if net and (nets is None or net in nets) and connections.airwires(net)]
    if not wanted:
        return Made()
    begun = time.monotonic()
    board = _Board(design, wanted, layers, width_of)
    out = Made(grid=board.pitch)
    for net in wanted:
        board.number(net)
    last = until - 0.25 * max(0.0, until - begun)  # (a quarter of the time for the exact look at the end)

    def ended():
        return stopped() or time.monotonic() > until

    def stop():
        return stopped() or time.monotonic() > last

    def tell(part, words):
        if progress:
            progress(part, words)

    tell(0.02, tr("Looking at the board"))
    todo = [_Net(board, net, connections, ends) for net in wanted]
    by_name = {one.net: one for one in todo}

    def size(one):
        return sum(math.dist(wire[1], wire[2]) for wire in connections.airwires(one.net))

    order = [one.net for one in sorted(todo, key=lambda one: (sum(one.real) > 7, size(one)))]
    search = _Search(board)
    ways, price, again = {}, 0.6, list(order)
    best = None
    for number in range(rounds):
        out.rounds = number + 1
        for done, net in enumerate(again):
            if stop():
                break
            board.lift(net)
            ways[net] = _route_net(board, search, by_name[net], price if number else 0.3, False, stop)
            board.paint(net, ways[net])
            tell(0.05 + 0.75 * (number + (done + 1) / len(again)) / (number + 4), tr("Round {number}: {net}", number="%d" % (number + 1), net=net))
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
    tell(0.85, tr("Checking the ways"))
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
    _second_try(board, search, design, failed, out, ended, ends)
    out.closed = [name for one in todo for name in one.closed]
    for one in todo:
        if len(ways.get(one.net, ())) < sum(one.real) - 1 and not ended():
            out.closed += [name for group, pads, real in zip(one.groups, one.pads, one.real) if real and _shut_in(board, one.net, group) for name in pads]
    tell(0.93, tr("Drawing the ways tight"))
    _tighten(board, out, ended)
    return out


def propose(design, nets=None, ends=None, layers=None, width=None, rounds=30, seconds=120.0, stopped=None, progress=None):
    """A Made for the open connections of these nets (None: all). `ends`: two lists of (footprint, pad): only from one to the
    other. `layers`: only on these. `width`: for all of it (default: each net's own). `stopped()`: asked often, True ends it
    with what is there. `progress(part from 0 to 1, words)`."""
    begun = time.monotonic()
    polygons, problems = items.outline(design.board)
    if not polygons:
        if problems:
            raise NoWay(tr("The board has no closed outline yet: draw it first ({problem}).", problem=problems[0].text.rstrip(".")))
        raise NoWay(tr("The board has no closed outline yet: draw it first (none is there)."))
    for layer in layers or ():
        board_ops.need_layer(design.board, layer, copper=True)
    out = Made()
    now = design.copy()
    pads = None
    if ends is not None:
        names = [{(fp.uid, pad.uid) for fp, pad in side} for side in ends]
        pads = [{id(pad) for fp in now.board.footprints for pad in fp.pads if (fp.uid, pad.uid) in side} for side in names]
    _fill(now, stopped)
    held = _starved(now)

    def asked():
        if stopped and stopped():
            out.stopped = True
        return out.stopped

    def open_ones():
        """(Connections, [airwire]) of what was asked for."""
        there = Connections(now.board)
        if pads is not None:
            for net in there.nets():
                groups = [{id(there.pieces[key].thing) for key in keys} for keys in there.groups(net)]
                first, second = ([n for n, group in enumerate(groups) if group & side] for side in pads)
                if first or second:
                    if not first or not second or set(first) & set(second):
                        return there, []
                    return there, [(net, *(next(iter(there.pieces[key] for keys in there.groups(net) for key in keys if id(there.pieces[key].thing) in side)) for side in pads))]
            return there, []
        return there, [wire for net in there.nets() if net and (nets is None or net in nets) for wire in there.airwires(net)]

    there, wires = open_ones()
    out.asked = len(wires)
    rules = World(now).rules
    both = pads[0] | pads[1] if pads is not None else None
    for turn in range(4):
        until = begun + seconds
        if not wires or asked() or time.monotonic() > until - (1 if turn else 0):
            break

        def width_of(net, turn=turn):
            own = rules.width(net)
            return width or (min(own, max(THIN, design.rules.track)) if turn else own)

        def tell(part, words, turn=turn):
            if progress:
                progress(1 - (1 - part) * 0.4**turn if turn else part * 0.6, words)

        only = {wire[0] for wire in wires}
        found = _once(now, only, layers, both, width_of, rounds, until, asked, tell)
        runs = found.runs
        out.rounds += found.rounds
        out.grid = out.grid or found.grid
        out.closed = found.closed
        if not runs:
            if turn:
                break
            continue
        Made(runs=runs).apply(now)
        out.runs += runs
        out.narrower += [run.net for run in runs if width is None and run.width < rules.width(run.net)]
        _fill(now, stopped)
        there, wires = open_ones()
    if out.runs:
        out.spare = small.spare_fanouts(now, {run.net for run in out.runs})
        if out.spare.vias:
            _fill(now, stopped)
        there, wires = open_ones()
    out.narrower = list(dict.fromkeys(out.narrower))
    if out.runs:
        out.starved = [text for text in _starved(now) if text not in held]
    out.stopped = out.stopped or bool(wires) and time.monotonic() > begun + seconds
    if pads is not None:
        out.left = [(net, _name(one, one.anchors()[0]), _name(two, two.anchors()[0])) for net, one, two in wires]
        out.spots = [(one.anchors()[0], two.anchors()[0]) for _net, one, two in wires]
    else:
        out.left = [(net, _spot_name(there, uid_a, a), _spot_name(there, uid_b, b)) for net, a, b, uid_a, uid_b in wires]
        out.spots = [(a, b) for _net, a, b, _uid_a, _uid_b in wires]
    named = {name for _net, *names in out.left for name in names}
    out.closed = [name for name in dict.fromkeys(out.closed) if name in named]
    out.tips = _tips(now, out, layers)
    out.seconds = time.monotonic() - begun
    if progress:
        progress(1.0, out.words())
    return out


def route(design, nets=None, ends=None, layer=None, width=None, seconds=60, progress=None, cancel=None):
    """propose(), laid into the design, with its pours filled round it: a Report. What cannot be done is in .left."""
    made = propose(design, nets, ends, [layer] if layer is not None else None, width, seconds=seconds, stopped=cancel, progress=progress)
    out = Report(made.apply(design), made.left, [], made.tips, made.narrower, made.stopped)
    if out.uids:
        _fill(design, None)
    if made.narrower:
        out.notes.append(tr("Thinner than their net class, to fit between the pads: {nets}.", nets=", ".join(net.rsplit("/", 1)[-1] for net in made.narrower[:8])))
    if made.starved:
        out.notes.append(made.cut())
    if made.stopped:
        out.notes.append(tr("Stopped after {seconds} seconds.", seconds="%.0f" % (made.seconds),))
    return out


def _tips(design, made, layers):
    """What may help with the connections that are left, the likeliest first."""
    if not made.left:
        return []
    copper, tips, closed = design.board.copper, [], made.closed
    if made.stopped:
        tips.append(tr("It ended before it was through: run it again, and it goes on from here."))
    if closed:
        pads = tjoin(", ", closed[:6])
        if len(closed) > 6:
            pads = tr("{names} and {count} more", names=pads, count="%d" % (len(closed) - 6))
        tips.append(trn("No trace gets out of {pads}: a thinner trace or a smaller clearance in the net class gives it a way, or Fanout before the rest is routed.",
                        "No trace gets out of {pads}: a thinner trace or a smaller clearance in the net class gives them a way, or Fanout before the rest is routed.",
                        len(closed), pads=pads))
    poured = {zone.net for zone in design.board.zones if zone.keepout is None}
    apart = list(dict.fromkeys(net for net, one, two in made.left if net in poured and one.startswith("copper") and two.startswith("copper")))
    if apart:
        tips.append(tr("The pour of {nets} is in pieces: a via of that signal, or Via Stitching, joins them over another layer.", nets=", ".join(apart[:4])))
    if len(closed) + len(apart) < len(made.left) and not made.stopped:
        if layers and len(layers) < len(copper):
            tips.append(tr("Let it use every layer."))
        tips.append(tr("Something is in between: turn or move the parts that these join, or take the traces between them back with Ripup and route these first."))
        if len(copper) < 4 and len(made.left) > 3:
            tips.append(tr("Four copper layers (Layer Stack Manager) give much more room."))
    return tips


def _fill(design, stopped):
    if any(zone.keepout is None for zone in design.board.zones):
        pour.fill(design, cancel=stopped)


def _starved(design):
    from . import drc

    if all(zone.keepout is not None or not zone.fresh for zone in design.board.zones):
        return []
    return [one.text for one in drc.check(design, only={"starved_thermal"})]


def _name(piece, spot):
    if piece.kind == "pad" and piece.owner is not None:
        return "%s.%s" % (piece.owner.reference, piece.thing.number)
    return tr("copper at {x}, {y}", x="%.4g" % (spot[0] / 1e6), y="%.4g" % (-spot[1] / 1e6))


def _spot_name(there, uid, spot):
    same = [piece for piece in there.pieces.values() if piece.uid == uid and spot in piece.anchors()]
    return _name(same[0], spot) if same else tr("copper at {x}, {y}", x="%.4g" % (spot[0] / 1e6), y="%.4g" % (-spot[1] / 1e6))


def _copy_with(design, runs):
    copy = design.copy()
    Made(runs=runs).apply(copy)
    return copy


def _same_pads(ends, design, other):
    """The pads of `ends` (ids in the design) in a copy of it."""
    if ends is None:
        return None
    pairs = zip(design.board.footprints, other.board.footprints)
    return {id(q) for fp, twin in pairs for p, q in zip(fp.pads, twin.pads) if id(p) in ends}


def _second_try(board, search, design, failed, out, stop, ends):
    """What the exact look refused: routed again round everything that is there now."""
    for net in failed:
        if stop():
            return
        other = Connections(_copy_with(design, out.runs).board)
        if not other.airwires(net):
            continue
        board.lift(net)
        one = _Net(board, net, other, _same_pads(ends, design, other))
        ways = _route_net(board, search, one, 0.0, True, stop)
        kept = []
        for way in ways:
            run = _run(board, net, way)
            if _keeps_the_rules(board, run):
                kept.append(way)
                out.runs.append(run)
                for thing in _tracks(board, run):
                    board.world.items.update(thing)
        board.paint(net, kept)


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
    for one in _tracks(board, Run(net, [(layer, better)], [], board.kind_of[net].width)):
        board.world.items.update(one)
    return better


def _is_of(track, chain):
    ends = {((track.x1, track.y1), (track.x2, track.y2))}
    return any((p, q) in ends for p, q in zip(chain, chain[1:]))
