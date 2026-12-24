# SPDX-License-Identifier: LGPL-2.1-or-later
"""What copper is joined to what, and the airwires: the connections of the netlist that are still to be made.

    wires = Connections(board)            # or Connections(board, state) with an items.Items that is there already
    wires.clusters("GND")                 -> [[uid, ...], ...]: what hangs together, the biggest first
    wires.airwires()                      -> [(net, (x1, y1), (x2, y2), uid1, uid2)], as few and as short as can be
    wires.open_count                      -> how many there are
    wires.update({"uid", ...})            # these footprints, tracks, vias, zones, drawings are new, changed or gone

Two things are joined when they are of one net and their copper overlaps on a layer; a via and a plated pad are one
thing on all their layers. Copper of different nets that touches is a short: that is the rule check's (drc.py) business.
A piece of a pour that reaches nothing but itself asks for no airwire (it is "isolated copper" to the rule check)."""

from . import geom, items
from .index import Grid

_CELL = 2_000_000


class Piece:
    """One thing on copper: a pad, track, via or drawing with all its shapes, or one island of a pour."""

    __slots__ = ("key", "uid", "net", "kind", "items", "owner", "thing")

    def __init__(self, key, uid, net, kind, owner, thing):
        self.key, self.uid, self.net, self.kind, self.owner, self.thing = key, uid, net, kind, owner, thing
        self.items = []

    @property
    def layers(self):
        return {one.layer for one in self.items}

    def anchors(self):
        """The places an airwire may start from."""
        kind, thing = self.kind, self.thing
        if kind in ("track", "arc"):
            return [(thing.x1, thing.y1), (thing.x2, thing.y2)]
        if kind == "via":
            return [(thing.x, thing.y)]
        shape = self.items[0].shape
        if kind == "zone":
            points = shape.points
            return list(points[:: max(1, len(points) // 60)])
        if kind == "pad" or len(shape.points) < 3:  # (a pad through the board: on each layer the same)
            points = shape.points
            if shape.filled or len(points) == 2:
                return [(sum(p[0] for p in points) // len(points), sum(p[1] for p in points) // len(points))]
            return [points[0]]
        return [shape.points[0], shape.points[-1]] if not shape.filled else [shape.points[0]]


def meets(a, b):
    """The copper of the two shapes is one: they overlap, or two straight-edged ones share a border. (A round end that only
    just touches is no connection: the two have one point in common.)"""
    if geom.closer(a, b, 0) is not None:
        return True
    return not a.radius and not b.radius and geom.touches(a, b)


class Connections:
    def __init__(self, board, state=None):
        self.board = board
        self.state = state if state is not None else items.Items(board)
        self.pieces = {}  # key -> Piece
        self.touching = {}  # key -> {key}
        self._of = {}  # uid of the footprint, track... -> [keys]
        self._nets = {}  # net -> {key: True} (in the board's order)
        self._grids = {}  # (layer, net) -> Grid of (key, number of the item)
        self._clusters = {}  # net -> [[key]]
        self._wires = {}  # net -> [airwire]
        self._where = None
        for uid in dict.fromkeys(one.uid for one in self._things()):
            self._put(uid)
        for key in list(self.pieces):
            self._join(key, True)

    def _things(self):
        board = self.board
        for group in (board.footprints, board.tracks, board.vias, board.zones, board.graphics):
            yield from group

    # ------------------------------------------------------------------------------------------- in and out
    def _put(self, uid):
        keys = []
        islands = {}
        for one in self.state.of(uid):
            if not one.net or not one.layer.endswith(".Cu"):
                continue
            if one.kind == "zone":
                number = islands[one.uid] = islands.get(one.uid, 0) + 1
                key = (one.uid, number)
            else:
                key = one.uid
                while key in self.pieces and self.pieces[key].thing is not one.thing:  # (a file with one uid twice)
                    key = (one.uid, "again", key[2] + 1 if isinstance(key, tuple) else 1)
            piece = self.pieces.get(key)
            if piece is None:
                piece = self.pieces[key] = Piece(key, one.uid, one.net, one.kind, one.owner, one.thing)
                self.touching[key] = set()
                self._nets.setdefault(one.net, {})[key] = True
                keys.append(key)
            grid = self._grids.get((one.layer, one.net))
            if grid is None:
                grid = self._grids[one.layer, one.net] = Grid(_CELL)
            grid.add((key, len(piece.items)), one.shape.bounds)
            piece.items.append(one)
        if keys:
            self._of[uid] = keys
            self._jumpers(keys)
        return keys

    def _jumpers(self, keys):
        """Pads of one number that the package itself joins (KiCad's jumper pads)."""
        first = self.pieces[keys[0]]
        if first.owner is None or not any("jumper" in text for text in first.owner.extra):
            return
        words = " ".join(first.owner.extra)
        if "duplicate_pad_numbers_are_jumpers yes" in words:
            same = {}
            for key in keys:
                piece = self.pieces[key]
                if piece.kind == "pad":
                    other = same.setdefault((piece.thing.number, piece.net), key)
                    if other != key:
                        self.touching[key].add(other)
                        self.touching[other].add(key)

    def _drop(self, uid):
        """Takes the thing's pieces out; returns the nets they were on."""
        nets = set()
        for key in self._of.pop(uid, ()):
            piece = self.pieces.pop(key)
            nets.add(piece.net)
            for number, one in enumerate(piece.items):
                self._grids[one.layer, one.net].remove((key, number))
            for other in self.touching.pop(key):
                self.touching[other].discard(key)
            del self._nets[piece.net][key]
            if not self._nets[piece.net]:
                del self._nets[piece.net]
        return nets

    def _join(self, key, first=False):
        """Finds what the piece touches. `first`: everything is being put in, each pair is looked at from one side."""
        piece = self.pieces[key]
        mine = self.touching[key]
        zone = piece.kind == "zone"
        for one in piece.items:
            for other, number in self._grids[one.layer, one.net].near(one.shape.bounds):
                if other == key or other in mine:
                    continue
                there = self.pieces[other]
                if first and zone and there.kind != "zone":
                    continue  # (the small thing asks for the pour, not the pour for every small thing)
                if meets(one.shape, there.items[number].shape):
                    mine.add(other)
                    self.touching[other].add(key)

    def update(self, changed):
        """`changed`: the uids of footprints, tracks, vias, zones, drawings that are new, were changed or are gone.
        Returns the nets that were looked at again."""
        changed = set(changed)
        there = {one.uid: one for one in self._things() if one.uid in changed}
        nets, new = set(), []
        for uid in changed:
            nets |= self._drop(uid)
            if uid in there:
                self.state.update(there[uid])
                new += self._put(uid)
            else:
                self.state.remove(uid)
        for key in new:
            nets.add(self.pieces[key].net)
            self._join(key)
        for net in nets:
            self._clusters.pop(net, None)
            self._wires.pop(net, None)
        return nets

    # --------------------------------------------------------------------------------------------- questions
    def nets(self):
        """The nets with something on copper."""
        return list(self._nets)

    def groups(self, net):
        """What hangs together, as lists of piece keys, the biggest first."""
        found = self._clusters.get(net)
        if found is None:
            found, seen = [], set()
            touching = self.touching
            for start in self._nets.get(net, ()):
                if start in seen:
                    continue
                seen.add(start)
                group, todo = [start], [start]
                while todo:
                    for other in touching[todo.pop()]:
                        if other not in seen:
                            seen.add(other)
                            group.append(other)
                            todo.append(other)
                found.append(group)
            found.sort(key=len, reverse=True)
            self._clusters[net] = found
        return found

    def clusters(self, net):
        """[[uid]]: what hangs together. (A pour of several islands can be in more than one.)"""
        return [list(dict.fromkeys(self.pieces[key].uid for key in group)) for group in self.groups(net)]

    def lone_islands(self, net):
        """The pieces of pours that reach no pad, track or via: [Piece]."""
        pieces = self.pieces
        return [
            pieces[key] for group in self.groups(net) if all(pieces[k].kind == "zone" for k in group) for key in group
        ]

    def joined(self, uid_a, uid_b):
        """Are the two connected by copper?"""
        a = {key for key in self._keys(uid_a)}
        b = {key for key in self._keys(uid_b)}
        nets = {self.pieces[key].net for key in a}
        return any(a & set(group) and b & set(group) for net in nets for group in self.groups(net))

    def _keys(self, uid):
        if uid in self.pieces:
            return [uid]
        return [key for key in self.pieces if key == uid or (isinstance(key, tuple) and key[0] == uid)] or self._of.get(uid, [])

    def airwires(self, net=None):
        """[(net, (x1, y1), (x2, y2), uid1, uid2)] of one net or of all."""
        if net is not None:
            found = self._wires.get(net)
            if found is None:
                found = self._wires[net] = self._airwires(net)
            return found
        return [wire for one in self._nets for wire in self.airwires(one)]

    @property
    def open_count(self):
        return sum(len(self.airwires(net)) for net in self._nets)

    def _airwires(self, net):
        pieces = self.pieces
        groups = [g for g in self.groups(net) if any(pieces[key].kind != "zone" for key in g)]
        if len(groups) < 2:
            return []
        points = {}  # (x, y) -> (group, uid); two groups never have copper in one place on one layer, but on two they may
        spots = []
        for number, group in enumerate(groups):
            for key in group:
                uid = pieces[key].uid
                for x, y in pieces[key].anchors():
                    if (x, y, number) not in points:
                        points[x, y, number] = True
                        spots.append((x, y, number, uid))
        return [
            (net, spots[a][:2], spots[b][:2], spots[a][3], spots[b][3]) for a, b in shortest_tree(spots, len(groups))
        ]


def shortest_tree(spots, groups):
    """The shortest lines that join all groups: `spots` is [(x, y, number of the group, ...)]; returns pairs of places in
    it. (Each round joins every group but the biggest with the one nearest to it.)"""
    joined = list(range(groups))

    def root(n):
        while joined[n] != n:
            joined[n] = joined[joined[n]]
            n = joined[n]
        return n

    if len(spots) <= 40:
        ways = sorted(
            ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2, i, j)
            for i, a in enumerate(spots) for j, b in enumerate(spots[:i]) if a[2] != b[2]
        )
        out = []
        for _far, i, j in ways:
            a, b = root(spots[i][2]), root(spots[j][2])
            if a != b:
                joined[a] = b
                out.append((j, i))
                if len(out) == groups - 1:
                    break
        return out

    xs, ys = [s[0] for s in spots], [s[1] for s in spots]
    x0, y0 = min(xs), min(ys)
    wide, high = max(xs) - x0 + 1, max(ys) - y0 + 1
    size = max(1, int((wide * high / len(spots)) ** 0.5), max(wide, high) // 200)
    cells = {}
    for number, (x, y, *_rest) in enumerate(spots):
        cells.setdefault(((x - x0) // size, (y - y0) // size), []).append(number)
    most = max(wide // size, high // size) + 1
    members = {n: [] for n in range(groups)}
    for number, spot in enumerate(spots):
        members[spot[2]].append(number)
    out = []
    while len(members) > 1:
        biggest = max(members, key=lambda n: len(members[n]))
        found = {}
        for group, mine in members.items():
            if group == biggest:
                continue
            best, way = None, None
            for number in mine:
                x, y = spots[number][0], spots[number][1]
                cx, cy = (x - x0) // size, (y - y0) // size
                for ring in range(most + 1):
                    # nothing in this ring of cells is nearer than this
                    near = min(x - x0 - (cx - ring + 1) * size, (cx + ring) * size - (x - x0),
                               y - y0 - (cy - ring + 1) * size, (cy + ring) * size - (y - y0)) if ring else 0
                    if best is not None and near > 0 and near * near >= best:
                        break
                    for cell in _ring(cx, cy, ring):
                        for other in cells.get(cell, ()):
                            if root(spots[other][2]) != group:
                                far = (spots[other][0] - x) ** 2 + (spots[other][1] - y) ** 2
                                if best is None or far < best:
                                    best, way = far, (number, other)
            found[group] = way
        for group, (a, b) in found.items():
            one, two = root(spots[a][2]), root(spots[b][2])
            if one == two:
                continue
            if len(members[one]) > len(members[two]):
                one, two = two, one
            joined[one] = two
            members[two] += members.pop(one)
            out.append((a, b))
    return out


def _ring(cx, cy, ring):
    if not ring:
        return [(cx, cy)]
    out = [(x, y) for x in range(cx - ring, cx + ring + 1) for y in (cy - ring, cy + ring)]
    return out + [(x, y) for y in range(cy - ring + 1, cy + ring) for x in (cx - ring, cx + ring)]
