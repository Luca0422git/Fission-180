# SPDX-License-Identifier: LGPL-2.1-or-later
"""The simple autorouter: finds tracks for what is still open on a board of a few dozen parts.

    done = route(design)                      # every open net; or nets=["GND"], or ends=(pads, pads): one connection
    done.uids, done.left, done.notes          # new tracks and vias; [(net, "R1.1", "D1.2")] with no way; sentences

How: a fine grid on every copper layer. For each net the cheapest way over it (A*: length, corners, vias; tracks through a
poured layer cost more, so that a ground plane stays whole). Where a net finds none, it may cross tracks that this run has
laid, at a price that rises with every fight about a place; those are taken away and find another way. At the end corners
are cut where there is room. Every piece is then measured exactly (route.World, the code of routing by hand), so nothing
that breaks a clearance is laid: what finds no way is told, never forced. Nothing that was there before is changed."""

import heapq
import math
import time
from dataclasses import dataclass, field

from . import board_ops, connect, geom, items, model, place
from .route import World
from .route_field import tidy

MM = 1_000_000
HARD = -1  # nothing of any net may be here
VIA = 5 * MM  # a via costs as much as so long a way
BEND = 0.4 * MM
CROSS = 0.6 * MM  # one cell on another net's track of this run
THIN = 150_000  # what every maker can etch: thinner only where the design's own rules and classes say so
DIRECTIONS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


@dataclass
class Report:
    uids: list = field(default_factory=list)
    left: list = field(default_factory=list)  # [(net, "R1.1", "D1.2")]
    notes: list = field(default_factory=list)
    narrower: list = field(default_factory=list)  # nets that had to go with less than their class's width
    stopped: bool = False  # out of time or cancelled


class NoWay(board_ops.BoardError):
    """Why it cannot begin at all, in words for the person."""


# ------------------------------------------------------------------------------------------------------ the grid
class Grid:
    """Cells in rows, `step` apart; the border row and column are never used."""

    def __init__(self, box, copper):
        x1, y1, x2, y2 = box
        room = max(1, (x2 - x1) * (y2 - y1))
        step = max(100_000, int(math.sqrt(room / 150_000)))
        self.step = min(250_000, -(-step // 25_000) * 25_000)
        self.x0, self.y0 = x1 - self.step, y1 - self.step
        self.wide = (x2 - x1) // self.step + 4
        self.high = (y2 - y1) // self.step + 4
        self.count = self.wide * self.high
        self.copper = copper

    def at(self, x, y):
        """The cell nearest to a place, or None outside."""
        c, r = round((x - self.x0) / self.step), round((y - self.y0) / self.step)
        return r * self.wide + c if 0 < c < self.wide - 1 and 0 < r < self.high - 1 else None

    def middle(self, cell):
        r, c = divmod(cell, self.wide)
        return self.x0 + c * self.step, self.y0 + r * self.step

    def _capsule(self, a, b, radius, rows):
        """The cells within `radius` of a line, as {row: [(from, to)]}."""
        (ax, ay), (bx, by), step = a, b, self.step
        first = max(1, math.ceil((min(ay, by) - radius - self.y0) / step))
        last = min(self.high - 2, math.floor((max(ay, by) + radius - self.y0) / step))
        long = math.hypot(bx - ax, by - ay)
        band = ()
        if long:
            nx, ny = -(by - ay) * radius / long, (bx - ax) * radius / long
            ring = ((ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny))
            band = tuple(zip(ring, ring[1:] + ring[:1]))
        for r in range(first, last + 1):
            y = self.y0 + r * step
            low, up = math.inf, -math.inf
            for px, py in ((ax, ay), (bx, by)):
                d = radius * radius - (y - py) ** 2
                if d >= 0:
                    d = math.sqrt(d)
                    low, up = min(low, px - d), max(up, px + d)
            for (px, py), (qx, qy) in band:
                if py != qy and min(py, qy) <= y <= max(py, qy):
                    x = px + (y - py) * (qx - px) / (qy - py)
                    low, up = min(low, x), max(up, x)
            if low <= up:
                self._row(rows, r, low, up)

    def _row(self, rows, r, low, up):
        c1 = max(1, math.ceil((low - self.x0) / self.step))
        c2 = min(self.wide - 2, math.floor((up - self.x0) / self.step))
        if c1 <= c2:
            rows.setdefault(r, []).append((c1, c2))

    def _area(self, rings, rows):
        """The cells inside closed rings (a hole's ring takes away)."""
        edges = [(p, q) for ring in rings for p, q in zip(ring, list(ring[1:]) + [ring[0]]) if p[1] != q[1]]
        if not edges:
            return
        low, up = min(min(p[1], q[1]) for p, q in edges), max(max(p[1], q[1]) for p, q in edges)
        first = max(1, math.ceil((low - self.y0) / self.step))
        last = min(self.high - 2, math.floor((up - self.y0) / self.step))
        crossed = {}
        for (px, py), (qx, qy) in edges:
            if py > qy:
                px, py, qx, qy = qx, qy, px, py
            for r in range(max(first, math.ceil((py - self.y0) / self.step)), last + 1):
                y = self.y0 + r * self.step
                if y >= qy:
                    break
                crossed.setdefault(r, []).append(px + (y - py) * (qx - px) / (qy - py))
        for r, xs in crossed.items():
            xs.sort()
            for low, up in zip(xs[::2], xs[1::2]):
                self._row(rows, r, low, up)

    def cells(self, shape, more=0):
        """The cells whose middle is within `more` of a geom.Shape."""
        rows, radius, points = {}, shape.radius + more, shape.points
        if radius >= 0:
            if len(points) == 1:
                self._capsule(points[0], points[0], radius, rows)
            rings = [points] + list(shape.holes) if shape.filled else []
            for p, q in zip(points, points[1:]):
                self._capsule(p, q, radius, rows)
            for ring in rings:
                self._capsule(ring[-1], ring[0], radius, rows)
            for ring in shape.holes:
                for p, q in zip(ring, ring[1:]):
                    self._capsule(p, q, radius, rows)
        if shape.filled:
            self._area([points] + list(shape.holes), rows)
        out = set()
        for r, runs in rows.items():
            base = r * self.wide
            for c1, c2 in runs:
                out.update(range(base + c1, base + c2 + 1))
        return out


# -------------------------------------------------------------------------------------------- what is in the way
class Kind:
    """The board as the nets of one width and one clearance see it."""

    def __init__(self, job, net, width):
        world, grid = job.world, job.grid
        self.job, self.net, self.width, self.half = job, net, width, width // 2
        self.size, self.drill = world.rules.via(net)
        self.vias = [0] * grid.count
        self.ways = {}
        # what the tracks of this run take: {place in the row of all cells: {number of a path}}, and the same as bytes (2)
        self.taken, self.no_via = {}, {}
        self.marks, self.via_marks = bytearray(grid.count * len(job.layers)), bytearray(grid.count)
        slack = grid.step * grid.step // (4 * max(self.half, 50_000)) // 2 + 1  # (a straight piece between two free cells)
        self.slack = slack
        for layer in job.board.copper:
            way = [0] * grid.count
            for item in world.items.on(layer):
                if item.kind == "zone":
                    continue
                who, gap = job.number(item.net), world.gap(item, net)
                if layer in job.layers:
                    self._mark(way, grid.cells(item.shape, gap + self.half + slack), who)
                self._mark(self.vias, grid.cells(item.shape, gap + self.size // 2), who)
                if item.kind == "pad" and not item.thing.drill:  # (no via in a pad: the solder would run into it)
                    self._mark(self.vias, grid.cells(item.shape, self.size // 2), HARD)
            if layer in job.layers:
                for cell in job.outside:
                    way[cell] = HARD
                self._mark(way, job.near_edge(world.design.rules.edge_clearance + self.half + slack), HARD)
                self.ways[layer] = way
        rules = world.design.rules
        for item in world.items.on("holes"):
            hard = item.kind == "npth"
            for layer in self.ways:
                self._mark(self.ways[layer], grid.cells(item.shape, rules.hole_clearance + self.half + slack),
                           HARD if hard else job.number(item.net))
            self._mark(self.vias, grid.cells(item.shape, rules.hole_to_hole + self.drill // 2), HARD)
        for cell in job.outside:
            self.vias[cell] = HARD
        self._mark(self.vias, job.near_edge(rules.edge_clearance + self.size // 2), HARD)
        for keepout, layers, _lines, area in world.fences:
            for layer in self.ways:
                if keepout.get("tracks") and layer in layers:
                    self._mark(self.ways[layer], grid.cells(area, self.half + slack), HARD)
            if keepout.get("vias"):
                self._mark(self.vias, grid.cells(area, self.size // 2), HARD)
        for path in job.paths.values():
            self.add(path)

    @staticmethod
    def _mark(cells, which, who):
        for cell in which:
            there = cells[cell]
            if there == 0:
                cells[cell] = who
            elif there != who:
                cells[cell] = HARD

    def _around(self, path):
        """What a path of this run takes from the nets of this kind: (cells of tracks, cells of vias)."""
        grid, rules, layers = self.job.grid, self.job.world.rules, self.job.layers
        gap = rules.clearance(self.net, path.net)
        ways, vias = set(), set()
        for layer, points in path.runs:
            for p, q in zip(points, points[1:]):
                line = geom.Shape((p, q), path.kind.half)
                if layer in layers:
                    base = layers.index(layer) * grid.count
                    ways.update(base + cell for cell in grid.cells(line, gap + self.half + self.slack))
                vias |= grid.cells(line, gap + self.size // 2)
        apart = self.job.world.design.rules.hole_to_hole
        for x, y in path.vias:
            ring = geom.Shape(((x, y),), path.kind.size // 2)
            cells = grid.cells(ring, gap + self.half + self.slack)
            for n in range(len(layers)):
                ways.update(n * grid.count + cell for cell in cells)
            vias |= grid.cells(ring, gap + self.size // 2)
            vias |= grid.cells(geom.Shape(((x, y),), path.kind.drill // 2), apart + self.drill // 2)
        return ways, vias

    def add(self, path):
        path.takes[id(self)] = made = self._around(path)
        for where, marks, cells in ((self.taken, self.marks, made[0]), (self.no_via, self.via_marks, made[1])):
            for cell in cells:
                there = where.get(cell)
                if there is None:
                    where[cell] = {path.number}
                    marks[cell] = 2
                else:
                    there.add(path.number)

    def remove(self, path):
        made = path.takes.pop(id(self), ((), ()))
        for where, marks, cells in ((self.taken, self.marks, made[0]), (self.no_via, self.via_marks, made[1])):
            for cell in cells:
                there = where[cell]
                there.discard(path.number)
                if not there:
                    del where[cell]
                    marks[cell] = 0


@dataclass
class Path:
    """One connection of this run: `runs` [(layer, [points])], `vias` [(x, y)], `cells` {(layer, cell)}, `touches`: the
    other paths and groups that it ends on."""

    number: int
    net: str
    kind: Kind
    runs: list
    vias: list
    cells: dict
    touches: set
    takes: dict = field(default_factory=dict)  # what each Kind has marked for it


# --------------------------------------------------------------------------------------------------- the search
class Job:
    def __init__(self, design, layer=None, width=None, seconds=60, progress=None, cancel=None, pours=True):
        self.design, self.board = design, design.board
        self.world = World(design)
        self.width, self.progress, self.cancel = width, progress, cancel
        self.until = time.monotonic() + seconds
        self.layers = [layer] if layer else list(self.board.copper)
        polygons, problems = items.outline(self.board)
        if not polygons:
            raise NoWay("The board has no closed outline yet: draw it first (%s)." % (problems[0].text.rstrip(".") if problems else ""))
        points = [p for polygon in polygons for p in polygon[0]]
        self.grid = Grid((min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points),
                          max(p[1] for p in points)), self.board.copper)
        inside = set()
        for polygon in polygons:
            inside |= self.grid.cells(geom.area(polygon))
        self.outside = [cell for cell in range(self.grid.count) if cell not in inside]
        self._edges = {}
        self.wires = connect.Connections(self.board, self.world.items)
        self.numbers, self.kinds, self.paths, self.next = {}, {}, {}, 1
        self.views = {}
        self.fights = {}  # layer number * cells + cell -> how often nets fought about it
        self.groups, self.again, self.stopped = {}, [], False  # again: nets whose tracks had to go
        self.planes = {}  # net -> {layer: cells of its pour's area}
        if pours:
            for zone in self.board.zones:
                if zone.keepout is None and zone.net:
                    for one in place.expand_layers(zone.layers, self.board.copper):
                        cells = set()
                        for polygon in zone.outline:
                            if polygon and len(polygon[0]) > 2:
                                cells |= self.grid.cells(geom.area(polygon))
                        self.planes.setdefault(zone.net, {}).setdefault(one, set()).update(cells)
        poured = {one for layers in self.planes.values() for one in layers}
        inner = set(self.board.copper[1:-1])
        self.price = {one: (4.0 if one in inner else 1.6) if one in poured else 1.0 for one in self.board.copper}

    def number(self, net):
        """A net as a small number; copper without a net is in everybody's way."""
        if not net:
            return HARD
        return self.numbers.setdefault(net, len(self.numbers) + 1)

    def near_edge(self, far):
        if far not in self._edges:
            cells = set()
            for item in self.world.items.on("Edge.Cuts"):
                cells |= self.grid.cells(item.shape, far)
            self._edges[far] = cells
        return self._edges[far]

    def over(self):
        if not self.stopped and (time.monotonic() > self.until or (self.cancel is not None and self.cancel())):
            self.stopped = True
        return self.stopped

    def kind(self, net, width):
        rules = self.world.rules
        key = (tuple(rules.classes(net)), width)
        if key not in self.kinds:
            self.kinds[key] = Kind(self, net, width)
        return self.kinds[key]

    # -- what a net has already
    def hold(self, net):
        """The copper of the net as it was before this run: [{(layer, cell): the place a track should end}]."""
        if net in self.groups:
            return self.groups[net]
        pieces, out, grid = self.wires.pieces, [], self.grid
        for group in self.wires.groups(net):
            if all(pieces[key].kind == "zone" for key in group):
                continue
            cells, names = {}, []
            for key in group:
                piece = pieces[key]
                names.append(piece)
                for item in piece.items:
                    if item.layer not in self.layers or not item.shape:
                        continue
                    thing = item.thing
                    if item.kind == "zone":
                        cells.update(((item.layer, cell), None) for cell in grid.cells(item.shape, -1))
                    elif item.kind == "track":
                        line = geom.Shape(item.shape.points)
                        for cell in grid.cells(line, grid.step * 3 // 4):
                            cells.setdefault((item.layer, cell), tuple(board_ops.nearest_on_track(thing, *grid.middle(cell))))
                    else:
                        x, y = piece.anchors()[0]
                        if item.kind == "pad":
                            x, y = place.pad_position(item.owner, thing)
                        for cell in list(grid.cells(item.shape)) + [grid.at(x, y)]:
                            if cell is not None:
                                cells[item.layer, cell] = (x, y)
            plane = self.planes.get(net, {})
            on_plane = any(item.layer in plane and grid.at(*_middle(item)) in plane[item.layer] for p in names for item in p.items
                           if item.kind in ("pad", "via"))
            out.append((cells, names, on_plane))
        self.groups[net] = out
        return out

    def parts(self, net, only=None):
        """The net's pieces that are not joined yet: [{(layer, cell): end place}], with what makes up each."""
        held = self.hold(net)
        root = {("g", n): ("g", n) for n in range(len(held))}

        def find(one):
            while root[one] != one:
                one = root[one]
            return one

        planes = [("g", n) for n, (_c, _p, on_plane) in enumerate(held) if on_plane]
        for one in planes[1:]:
            root[find(one)] = find(planes[0])
        mine = [path for path in self.paths.values() if path.net == net]
        for path in mine:
            root[path.number] = path.number
        for path in mine:
            for other in path.touches:
                if other == "plane":
                    if "plane" not in root:
                        root["plane"] = "plane"
                        for one in planes[:1]:
                            root[find(one)] = "plane"
                if other in root:
                    root[find(path.number)] = find(other)
        out = {}
        for one in root:
            out.setdefault(find(one), []).append(one)
        return list(out.values())

    def cells_of(self, net, members):
        held, out = self.hold(net), {}
        for one in members:
            if isinstance(one, tuple):
                for node, end in held[one[1]][0].items():
                    out[node] = (one, end)
            elif one != "plane":
                for node in self.paths[one].cells:
                    out[node] = (one, None)
        return out

    def spots(self, net, members):
        held, out = self.hold(net), []
        for one in members:
            if isinstance(one, tuple):
                for piece in held[one[1]][1]:
                    if piece.kind != "zone":
                        out += piece.anchors()
        return out

    def nearest(self, net):
        """(the pieces that a new track joins): the two that are nearest to each other; None when all is one."""
        parts = self.parts(net)
        if len(parts) < 2:
            return None
        spots = [self.spots(net, members) for members in parts]
        best = None
        for a in range(len(parts)):
            for b in range(a + 1, len(parts)):
                far = min((abs(p[0] - q[0]) + abs(p[1] - q[1]) for p in spots[a][:60] for q in spots[b][:60]), default=0)
                if best is None or far < best[0]:
                    best = far, a, b
        far, a, b = best
        if len(parts[a]) > len(parts[b]):
            a, b = b, a
        return far, parts, a, b

    def widths(self, net, members):
        wish = self.width or self.world.rules.width(net)
        least = max(self.design.rules.track, min(wish, THIN))
        pads = [min(piece.thing.width, piece.thing.height) for one in members if isinstance(one, tuple)
                for piece in self.hold(net)[one[1]][1] if piece.kind == "pad"]
        out = [wish]
        if self.width is None:
            for one in ([max(least, min(pads))] if pads else []) + [least]:
                if one < out[-1]:
                    out.append(one)
        return out

    def connect(self, net, soft=False, pair=None):
        """One more connection of the net: True, None (there is nothing open), False (no way). `soft`: over others' tracks."""
        found = self.nearest(net)
        if found is None:
            return None
        _far, parts, a, b = found
        if pair is not None:
            a = next(n for n, one in enumerate(parts) if pair[0] in one)
            b = next(n for n, one in enumerate(parts) if pair[1] in one)
            if a == b:
                return None
        plane = {}
        begin = self.cells_of(net, parts[a])
        goal, aim = {}, self.cells_of(net, parts[b])
        for n, members in enumerate(parts):
            if n != a and (pair is None or n == b):
                goal.update(self.cells_of(net, members))
        if net in self.planes and pair is None:
            with_plane = [n for n, one in enumerate(parts) if self._has_plane(net, one)]
            if a not in with_plane:
                plane = self.planes[net]
            elif len(with_plane) == 1 and self._has_plane(net, parts[a]):  # (from the other side: the pad goes to the plane)
                return self._to_plane(net, parts, a, b, soft)
        for width in self.widths(net, parts[a] + parts[b]):
            kind = self.kind(net, width)
            way = self.search(kind, net, begin, goal, aim, plane, soft)
            if way is not None:
                self.lay(kind, net, way, begin, goal, soft)
                return True
            if self.over():
                return False
        return False

    def _has_plane(self, net, members):
        held = self.hold(net)
        return "plane" in members or any(isinstance(one, tuple) and held[one[1]][2] for one in members)

    def _to_plane(self, net, parts, a, b, soft):
        begin, goal = self.cells_of(net, parts[b]), self.cells_of(net, parts[a])
        for width in self.widths(net, parts[a] + parts[b]):
            kind = self.kind(net, width)
            way = self.search(kind, net, begin, goal, {}, self.planes[net], soft)
            if way is not None:
                self.lay(kind, net, way, begin, goal, soft)
                return True
        return False

    def view(self, kind, net):
        """The board as this net sees it, all layers in one row of cells: 0 free, odd: closed, 2 taken by another net's
        track of this run; and the same for vias."""
        me = self.number(net)
        key = id(kind), net
        if key not in self.views:
            if len(self.views) > 60:
                self.views.clear()
            closed = bytearray()
            for one in self.layers:
                closed += bytes(0 if v == 0 or v == me else 1 for v in kind.ways[one])
            self.views[key] = closed, bytes(0 if v == 0 or v == me else 1 for v in kind.vias)
        out = []
        mine = [path for path in self.paths.values() if path.net == net]
        numbers = {path.number for path in mine}
        for n, (closed, marks, taken) in enumerate(zip(self.views[key], (kind.marks, kind.via_marks), (kind.taken, kind.no_via))):
            both = bytearray((int.from_bytes(closed, "little") | int.from_bytes(marks, "little")).to_bytes(len(marks), "little"))
            for path in mine:
                for cell in path.takes[id(kind)][n]:
                    if both[cell] == 2 and taken[cell] <= numbers:
                        both[cell] = 0
            out.append(both)
        return out

    def walled_in(self, ways, vias, starts, goals):
        """Is there no way out for a net of this width, whatever the other tracks do? (A look at the next few cells.)"""
        count, wide = self.grid.count, self.grid.wide
        seen = {one for one in starts if not ways[one] & 1}
        todo = list(seen)
        while todo and len(seen) < 1500:
            node = todo.pop()
            if node in goals:
                return False
            around = [node + 1, node - 1, node + wide, node - wide]
            if not vias[node % count] & 1:
                around += [m * count + node % count for m in range(len(self.layers))]
            for other in around:
                if other not in seen and not ways[other] & 1:
                    seen.add(other)
                    todo.append(other)
        return not todo

    def search(self, kind, net, begin, goal, aim, plane, soft):
        """The cheapest way from `begin` to `goal` (or onto the net's plane): [(layer number, cell)], or None. `soft`: it may
        cross the tracks of this run, at a price."""
        grid = self.grid
        layers, count, wide, step = self.layers, grid.count, grid.wide, grid.step
        where = {one: n * count for n, one in enumerate(layers)}
        starts = [where[layer] + cell for layer, cell in begin if layer in where]
        goals = {where[layer] + cell for layer, cell in goal if layer in where}
        ways, vias = self.view(kind, net)
        planes = [plane.get(one) for one in layers]
        if self.walled_in(ways, vias, starts, goals) or (goals and not any(planes) and self.walled_in(ways, vias, goals, set(starts))):
            return None
        fights, price = self.fights, [self.price[one] for one in layers]
        many = len(layers)
        steps = []  # for each direction one came from: [(offset, length, corner, direction)]
        for came in range(-1, 8):
            row = []
            for d, (dx, dy) in enumerate(DIRECTIONS):
                turn = 0 if came < 0 else min((d - came) % 8, (came - d) % 8)
                if turn < 3:
                    row.append((dx + dy * wide, step * math.hypot(dx, dy), (0, BEND, 6 * BEND)[turn], d))
            steps.append(row)
        box = None
        if aim and not any(planes):
            rows, cols = [cell // wide for _l, cell in aim], [cell % wide for _l, cell in aim]
            box = min(cols), min(rows), max(cols), max(rows)
        diagonal, pull = math.sqrt(2) - 2, step * 1.15

        def ahead(cell):
            if box is None:
                return 0
            r, c = divmod(cell, wide)
            dx = box[0] - c if c < box[0] else c - box[2] if c > box[2] else 0
            dy = box[1] - r if r < box[1] else r - box[3] if r > box[3] else 0
            return (dx + dy + diagonal * (dx if dx < dy else dy)) * pull

        best, before, heap = [math.inf] * (many * count), {}, []
        for node in starts:
            if ways[node] == 0 or soft and ways[node] == 2:
                best[node] = 0
                before[node] = -1, -1
                heap.append((ahead(node % count), node))
        heapq.heapify(heap)
        push, pop, done, looked = heapq.heappush, heapq.heappop, bytearray(many * count), 0
        while heap:
            _f, node = pop(heap)
            if done[node]:
                continue
            done[node] = 1
            looked += 1
            if not looked & 4095 and self.over():
                return None
            n, cell = divmod(node, count)
            came, direction = before[node]
            if node in goals or (planes[n] is not None and cell in planes[n] and came != -1 and came // count != n):
                out = [node]
                while before[out[-1]][0] != -1:
                    out.append(before[out[-1]][0])
                return [divmod(one, count) for one in reversed(out)]
            cost, dear = best[node], price[n]
            for by, long, corner, d in steps[direction + 1]:
                other = node + by
                state = ways[other]
                if state:
                    if state & 1 or not soft:
                        continue
                    total = cost + long * dear + corner + CROSS * (1 + fights.get(other, 0))
                else:
                    total = cost + long * dear + corner
                if total < best[other]:
                    best[other] = total
                    before[other] = node, d
                    push(heap, (total + ahead(cell + by), other))
            if many > 1:
                state = vias[cell]
                if state & 1 or state and not soft:
                    continue
                total = cost + VIA + (CROSS * 4 * (1 + fights.get(node, 0)) if state else 0)
                for other in range(cell, many * count, count):
                    if other != node and total < best[other] and (ways[other] == 0 or soft and ways[other] == 2):
                        best[other] = total
                        before[other] = node, -1
                        push(heap, (total + ahead(cell), other))
        return None

    def lay(self, kind, net, way, begin, goal, soft):
        """The way becomes a path; what it crosses goes back to the queue."""
        grid, layers = self.grid, self.layers
        runs, vias, cells = [], [], {}
        for n, cell in way:
            spot = grid.middle(cell)
            if runs and runs[-1][0] == layers[n]:
                runs[-1][1].append(spot)
            else:
                if runs:
                    vias.append(spot)
                runs.append((layers[n], [spot]))
            cells[layers[n], cell] = True
        first, last = (layers[way[0][0]], way[0][1]), (layers[way[-1][0]], way[-1][1])
        touches = set()
        who, end = begin[first]
        touches.add(who)
        if end is not None and end != runs[0][1][0]:
            runs[0][1].insert(0, end)
        if last in goal:
            who, end = goal[last]
            touches.add(who)
            if end is not None and end != runs[-1][1][-1]:
                runs[-1][1].append(end)
        else:
            touches.add("plane")
        runs = [(layer, tidy(points)) for layer, points in runs]
        path = Path(self.next, net, kind, runs, vias, cells, touches)
        self.next += 1
        if soft:
            hit = set()
            for n, cell in way:
                node = n * grid.count + cell
                found = {one for one in kind.taken.get(node, ()) if self.paths[one].net != net}
                if found:
                    self.fights[node] = self.fights.get(node, 0) + 1
                    hit |= found
            for x, y in vias:
                hit |= {one for one in kind.no_via.get(grid.at(x, y), ()) if self.paths[one].net != net}
            for number in hit:
                if number in self.paths:
                    self.again.append(self.paths[number].net)
                    self.rip(number)
        self.paths[path.number] = path
        for one in self.kinds.values():
            one.add(path)

    def rip(self, number):
        path = self.paths.pop(number)
        for one in self.kinds.values():
            one.remove(path)
        for other in [p.number for p in self.paths.values() if number in p.touches]:
            if other in self.paths:
                self.rip(other)

    def open(self, nets):
        return sum(len(self.parts(net)) - 1 for net in nets)

    def run(self, nets):
        """Connects what it can. The best state it came through is what stays."""
        def order(net):
            found = self.nearest(net)
            return (net not in self.planes, found[0] if found else 0, net)

        queue = sorted((net for net in nets if self.nearest(net) is not None), key=order)
        total, stuck, rips, most = max(1, self.open(queue)), {}, 0, 60 + 12 * len(queue)
        everything = list(queue)
        best = None
        while queue and not self.over():
            net = queue.pop(0)
            self.again = []
            fighting = rips < most and stuck.get(net, 0) < 20
            done = self.connect(net, soft=fighting)
            if done is None:
                continue
            if done:
                queue.insert(0, net)
                if self.again:
                    rips += 1
                    stuck[net] = stuck.get(net, 0) + 1
                    queue += [one for one in dict.fromkeys(self.again) if one not in queue]
            elif self.stopped:
                break
            now = self.open(everything)
            if best is None or now < best[0]:
                best = now, dict(self.paths)
            if self.progress is not None:
                self.progress(min(1.0, 1 - self.open(everything) / total))
        if best is not None and self.open(everything) > best[0]:
            self.paths = best[1]

    # -- the end: exact, straight, onto the board
    def free(self, path, layer, points):
        world = self.world
        for p, q in zip(points, points[1:]):
            if world.near_shape(geom.Shape((p, q), path.kind.half), layer, path.net):
                return False
        return True

    def finish(self):
        """The paths as tracks and vias of the board: (uids, [Path] that turned out too tight)."""
        board, world, uids, bad = self.board, self.world, [], []
        laid = {}
        for path in self.paths.values():
            for number, (layer, points) in enumerate(path.runs):
                for x, y in ((path.vias[number],) if number < len(path.vias) else ()):
                    via = model.Via(x=x, y=y, size=path.kind.size, drill=path.kind.drill, net=path.net,
                                    layers=[board.copper[0], board.copper[-1]])
                    laid.setdefault(path.number, []).append(via)
                laid.setdefault(path.number, []).extend(self._tracks(path, layer, points))
        for made in laid.values():
            for one in made:
                (board.vias if isinstance(one, model.Via) else board.tracks).append(one)
                world.items.update(one)
        for path in list(self.paths.values()):
            keep = [one for one in laid[path.number] if isinstance(one, model.Via)]
            for one in laid[path.number]:
                if not isinstance(one, model.Via):
                    self._drop(one)
            fixed = self._joints(path)
            tracks, good = [], True
            for layer, points in path.runs:
                better = self.shorter(path, layer, points, fixed)
                good = good and self.free(path, layer, better)
                tracks += self._tracks(path, layer, better)
            good = good and not any(world.via_blocks(v.x, v.y, v.size, v.drill, v.net) for v in keep
                                    if not self._only_own(v))
            if not good:
                for one in keep:
                    self._drop(one)
                bad.append(path)
                continue
            for one in tracks:
                board.tracks.append(one)
                world.items.update(one)
            uids += [one.uid for one in tracks + keep]
        return uids, bad

    def _only_own(self, via):
        """Its only trouble is itself (its own hole is on the board already)."""
        blocks = self.world.via_blocks(via.x, via.y, via.size, via.drill, via.net)
        return all(block.item.uid == via.uid for block in blocks)

    def _drop(self, thing):
        group = self.board.vias if isinstance(thing, model.Via) else self.board.tracks
        group[:] = [one for one in group if one is not thing]
        self.world.items.remove(thing.uid)

    def _tracks(self, path, layer, points):
        return [model.Track(x1=p[0], y1=p[1], x2=q[0], y2=q[1], width=path.kind.width, layer=layer, net=path.net)
                for p, q in zip(points, points[1:]) if p != q]

    def _joints(self, path):
        """Places on this path where other paths of its net end: they stay."""
        out = set()
        for other in self.paths.values():
            if other is not path and path.number in other.touches:
                for layer, points in (other.runs[0], other.runs[-1]):
                    out |= {(layer, points[0]), (layer, points[-1])}
        return out

    def shorter(self, path, layer, points, fixed):
        """Corners cut where there is room: level, upright or at 45 degrees."""
        points = _with_joints(points, {spot for one, spot in fixed if one == layer})
        stay = {spot for one, spot in fixed if one == layer}
        for _again in range(3):
            changed, a = False, 0
            while a < len(points) - 2:
                for b in range(len(points) - 1, a + 1, -1):
                    if any(p in stay for p in points[a + 1:b]):
                        continue
                    old = points[a:b + 1]
                    better = None
                    for way in _legs(points[a], points[b]):
                        if _worth(way, points, a, b) < _worth(old, points, a, b) - 1 and self.free(path, layer, way):
                            if better is None or _worth(way, points, a, b) < _worth(better, points, a, b):
                                better = way
                    if better is not None:
                        points[a:b + 1] = better
                        changed = True
                        break
                a += 1
            if not changed:
                break
        return tidy(points)


def _middle(item):
    if item.kind == "via":
        return item.thing.x, item.thing.y
    return place.pad_position(item.owner, item.thing)


def _with_joints(points, spots):
    """The points with those of `spots` that lie on it put in."""
    out = [points[0]]
    for p, q in zip(points, points[1:]):
        on = [s for s in spots if s not in (p, q) and _between(p, s, q)]
        out += sorted(on, key=lambda s: math.dist(p, s)) + [q]
    return out


def _between(p, s, q):
    long = math.dist(p, q)
    if not long or math.dist(p, s) > long or math.dist(q, s) > long:
        return False
    return abs((q[0] - p[0]) * (s[1] - p[1]) - (q[1] - p[1]) * (s[0] - p[0])) / long < 2


def _legs(p, q):
    """The ways from p to q in at most two pieces."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    ax, ay = abs(dx), abs(dy)
    if not dx or not dy or ax == ay:
        return [[p, q]]
    small = min(ax, ay)
    sx, sy = small if dx > 0 else -small, small if dy > 0 else -small
    out = [[p, (p[0] + sx, p[1] + sy), q], [p, (q[0] - sx, q[1] - sy), q]]
    if min(ax, ay) < 60_000:  # (a hair's breadth aside: straight there)
        out.append([p, q])
    return out


def _worth(way, points, a, b):
    """Length and corners of a piece, with the corners where it joins the rest."""
    whole = points[max(0, a - 1):a] + list(way) + points[b + 1:b + 2]
    total = sum(math.dist(p, q) for p, q in zip(way, way[1:]))
    for p, q, r in zip(whole, whole[1:], whole[2:]):
        ux, uy, vx, vy = q[0] - p[0], q[1] - p[1], r[0] - q[0], r[1] - q[1]
        long = math.hypot(ux, uy) * math.hypot(vx, vy)
        if long:
            turn = math.degrees(math.acos(max(-1.0, min(1.0, (ux * vx + uy * vy) / long))))
            total += 0 if turn < 0.5 else BEND if turn <= 46 else BEND * 5 if turn <= 91 else BEND * 30
    return total


# ----------------------------------------------------------------------------------------------------- from outside
def _fill(design):
    """The pours as they are now (without pour.py they stay empty)."""
    try:
        from . import pour
    except ImportError:
        return
    if any(zone.keepout is None for zone in design.board.zones):
        pour.fill(design)


def _named(job, pieces):
    for piece in pieces:
        if piece.kind == "pad" and piece.owner is not None:
            return "%s.%s" % (piece.owner.reference, piece.thing.number)
    return "copper at %.4g, %.4g" % tuple(v / MM * s for v, s in zip(pieces[0].anchors()[0], (1, -1))) if pieces else "?"


def route(design, nets=None, ends=None, layer=None, width=None, seconds=60, progress=None, cancel=None):
    """See the module's text. `ends`: two lists of (footprint, pad): only from one to the other. `layer`: only on this one.
    `width`: for all of it (default: each net's own). Report; what cannot be done is in .left."""
    if layer is not None:
        board_ops.need_layer(design.board, layer, copper=True)
    report, started = Report(), time.monotonic()
    for turn in range(3):  # (after the pours are filled: does every piece of a plane hang together?)
        spare = seconds - (time.monotonic() - started)
        if turn and spare <= 1:
            break
        job = Job(design, layer, width, max(1, spare), progress, cancel, pours=turn == 0)
        wanted = list(nets) if nets is not None else list(dict.fromkeys(wire[0] for wire in job.wires.airwires()))
        if ends is not None:
            net, pair = wanted[0], []
            for side in ends:
                uids = {id(pad) for _fp, pad in side}
                pair.append(next(("g", n) for n, (_c, pieces, _p) in enumerate(job.hold(net)) if any(id(p.thing) in uids for p in pieces)))
            if pair[0] == pair[1]:
                break
            for soft in (False,):
                job.connect(net, soft, pair)
        else:
            job.run(wanted)
        uids, _bad = job.finish()
        report.uids += uids
        report.stopped = report.stopped or job.stopped
        report.narrower += [path.net for path in job.paths.values() if width is None and path.kind.width < job.world.rules.width(path.net)]
        planes = bool(job.planes)
        _fill(design)
        if ends is not None or not uids or not planes and not _bad:
            break
    wires = connect.Connections(design.board)
    if ends is not None:
        if not report.uids and pair[0] != pair[1]:
            report.left.append((net, _named(None, job.hold(net)[pair[0][1]][1]), _named(None, job.hold(net)[pair[1][1]][1])))
    else:
        for net in wanted if nets is None else nets:
            by_uid = {piece.uid: piece for piece in wires.pieces.values()}
            for one, a, b, uid_a, uid_b in wires.airwires(net):
                report.left.append((one, _spot_name(wires, uid_a, a), _spot_name(wires, uid_b, b)))
            del by_uid
    report.narrower = list(dict.fromkeys(report.narrower))
    if report.narrower:
        report.notes.append("Thinner than their net class, to fit between the pads: %s." % ", ".join(n.rsplit("/", 1)[-1] for n in report.narrower[:8]))
    if report.stopped:
        report.notes.append("Stopped after %d seconds." % round(time.monotonic() - started))
    return report


def _spot_name(wires, uid, spot):
    for piece in wires.pieces.values():
        if piece.uid == uid and piece.kind == "pad" and spot in piece.anchors() and piece.owner is not None:
            return "%s.%s" % (piece.owner.reference, piece.thing.number)
    return "copper at %.4g, %.4g" % (spot[0] / MM, -spot[1] / MM)
