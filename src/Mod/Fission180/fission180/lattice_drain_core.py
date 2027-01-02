# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drain holes of a lattice: resin or powder runs out of the empty spaces that a skin closes in
(lattice_core.make and fill_hollows call it on the finished mesh; numpy alone, no FreeCAD, no Qt).

1. How many empty spaces there are: the separate surfaces of the mesh that enclose nothing but air
   (`shells`). A gyroid with a skin has two, one on each side of its wall.
2. Where a hole can go (`Places`): the mesh as small cubes, each of which knows what it is in: outside,
   material, or which empty space. From places on the picked faces a line goes straight in, from the
   lowest points of a space (nothing picked) straight down; a hole's round is tried round it. It must open
   into the space, leave the outer wall at its side as thick as the skin is, and stay clear of the other holes.
3. The holes are cut by the exact mesh boolean of MESH > Combine (mesh_boolean_core.cut_part), all in one go,
   on the triangles round them alone; the rest of the mesh stays as it is, to the last digit.
4. Afterwards the empty spaces are counted again: `left` is what the finished mesh says."""

import math

import numpy as np

from . import mesh_boolean_core
from .lattice_core import Grid, LatticeError, _spread
from .i18n import tr

LEAST_WALL = 0.4  # mm: what a hole leaves standing at its side, at least (one line of a filament printer)
MOST = 400  # holes
LOOKED = 24  # places for a hole that are looked at to the last hundredth of a millimetre
FINE = 0.3  # mm: its small cubes, at most (unless they get too many): the skin beside a hole is right to about half of one
CUBES = 1.2e7  # of the grid that knows which space is where, at most
AROUND = 24  # corners of a hole's round, at least
SPACE = 2  # the number of the first empty space in the grid (0: outside, 1: material)


class Drain:
    """What is asked: the holes' `diameter` in mm; `faces`: (points, faces) of the picked faces, or None: at
    the lowest points; `at`: a point they should be near (or None); `up`: which way is up. `skin`, `wall`: how
    thick the skin is (None: as it is found) and the lattice's walls: a hole leaves both as thick beside it. `strict`: of pipes side
    by side each keeps its walls, or gets no hole. A gyroid's two spaces lie round each other everywhere: there a hole
    that cuts into the wall between them is made where nothing better is found (THIN)."""

    def __init__(self, diameter, faces=None, at=None, up=(0.0, 0.0, 1.0)):
        self.radius = 0.5 * float(diameter)
        if not 0.0 < self.radius < math.inf:
            raise LatticeError(tr("The drain holes' diameter must be more than 0."))
        self.faces = faces
        self.at = None if at is None else np.asarray(at, dtype=float)
        self.up = np.asarray(up, dtype=float) / np.linalg.norm(up)
        self.skin, self.wall, self.strict = None, LEAST_WALL, False


class Hole:
    """From `start` (outside) along `way`, `length` far; `space`: the empty space it was made for; `mouth`: where it
    goes through the outside."""

    def __init__(self, start, way, length, radius, space, turn=0.0, mouth=None):
        self.mouth, self.what = start if mouth is None else mouth, 0
        self.start, self.way = np.asarray(start, dtype=float), np.asarray(way, dtype=float)
        self.length, self.radius, self.space, self.turn = float(length), float(radius), int(space), turn

    def prism(self, off=0.05):
        """Its closed mesh, facing out: a prism with as many sides as keep it within `off` of round, and with
        the round's area."""
        n = AROUND
        if off < self.radius:
            n = max(n, int(math.ceil(math.pi / math.acos(1.0 - 0.5 * off / self.radius))))
        one, two = across(self.way)
        t = self.turn + 2.0 * math.pi * np.arange(n) / n
        r = self.radius * math.sqrt(2.0 * math.pi / (n * math.sin(2.0 * math.pi / n)))
        ring = r * (np.cos(t)[:, None] * one + np.sin(t)[:, None] * two)
        points = np.concatenate([self.start + ring, self.start + self.length * self.way + ring])
        k, m = np.arange(n), (np.arange(n) + 1) % n
        inner = np.arange(1, n - 1)
        faces = np.concatenate([
            np.stack([k, m, n + m], axis=1), np.stack([k, n + m, n + k], axis=1),
            np.stack([np.zeros(n - 2, dtype=int), inner + 1, inner], axis=1),
            np.stack([np.full(n - 2, n), n + inner, n + inner + 1], axis=1)])
        return points, faces.astype(np.int64), n

    def box(self, more):
        """The (low, high) corners of the box round it, `more` bigger on all sides."""
        side = 1.02 * self.radius * np.sqrt(np.maximum(1.0 - self.way**2, 0.0)) + more
        end = self.start + self.length * self.way
        return np.minimum(self.start, end) - side, np.maximum(self.start, end) + side

    def aside(self, much):
        """Moved a very little, and turned: another try at a clean cut."""
        one, two = across(self.way)
        far, angle = 0.004 * self.radius * much, 4.3 * much
        self.start = self.start + far * (math.cos(angle) * one + math.sin(angle) * two)
        self.length += 0.017 * self.radius
        self.turn += 0.013 + 0.043 * (much - 1)


def across(way):
    """Two directions at right angles to `way` and each other; one x two = way."""
    way = np.asarray(way, dtype=float)
    one = np.cross(way, np.eye(3)[np.abs(way).argmin()])
    one /= np.linalg.norm(one)
    return one, np.cross(way, one)


# ------------------------------------------------------------------ the empty spaces
def shells(points, faces):
    """(of which separate surface each face is, how much each surface encloses: less than 0 for an empty
    space)."""
    from . import mesh_fast_core

    p, f = np.asarray(points), np.asarray(faces, dtype=np.int64)
    of, _many = mesh_fast_core.parts(len(p), f)
    return of, np.bincount(of, weights=mesh_fast_core.six_volumes(p, f, p.mean(axis=0))) / 6.0


class Places:
    """Which empty space is where: `label` [k, j, i] of small cubes: 0 outside, 1 material, SPACE + n in the
    n-th empty space."""

    def __init__(self, points, faces, fine):
        p, f = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
        of, held = shells(p, f)
        self.spaces = np.flatnonzero(held < 0)
        self.held = -held[self.spaces]
        # a point of the mesh on each of them
        self.corner = f[np.unique(of, return_index=True)[1][self.spaces], 0]
        lo, hi = p.min(axis=0), p.max(axis=0)
        self.size = hi - lo
        self.step = max(fine, float(np.prod(self.size + 4 * fine) / CUBES) ** (1.0 / 3.0))
        # (its points on none of the round numbers a part has)
        start = lo - self.step * (2.0 + np.array((0.137, 0.291, 0.413)))
        self.grid = Grid(start, self.step, np.ceil((hi - start) / self.step).astype(int) + 3)
        # crossing a face changes the number by this: into the material 1, from there into space n
        # (whose faces look into it: they count -1 by themselves) SPACE + n - 1
        weight = np.ones(len(held), dtype=np.int32)
        weight[self.spaces] = -(np.arange(len(self.spaces)) + SPACE - 1)
        self.label = _crossed(p, f, self.grid, weight[of])
        self.whole = self  # the places of the body without any drain holes yet

    def at(self, q):
        """The label at any points."""
        n = np.array(self.grid.n)
        i = np.round((np.asarray(q) - self.grid.start) / self.step).astype(np.int64)
        inside = np.all((i >= 0) & (i < n), axis=-1)
        i = np.clip(i, 0, n - 1)
        return np.where(inside, self.label[i[..., 2], i[..., 1], i[..., 0]], 0)


def _crossed(p, f, grid, weight):
    """Like lattice_core.winding, with a weight for each face: [k, j, i]."""
    q = (p - grid.start) / grid.step
    flat = q[:, :2]
    nx, ny, nz = grid.n
    steps = np.zeros((nz + 1) * ny * nx, dtype=np.int32)
    for first in range(0, len(f), 1 << 18):
        g, w = f[first : first + (1 << 18)], weight[first : first + (1 << 18)]
        a, b, c = flat[g[:, 0]], flat[g[:, 1]], flat[g[:, 2]]  # (min(axis=1) of all three takes four times as long)
        lo = np.maximum(np.ceil(np.minimum(np.minimum(a, b), c)), 0).astype(np.int64)
        hi = np.minimum(np.floor(np.maximum(np.maximum(a, b), c)), (nx - 1, ny - 1)).astype(np.int64)
        wide = hi - lo + 1
        some = np.flatnonzero((wide[:, 0] > 0) & (wide[:, 1] > 0))
        t, lo, wide, w = q[g[some]], lo[some], wide[some], w[some]
        count = wide.prod(axis=1)
        ends = np.cumsum(count)
        begin = 0
        while begin < len(t):
            base = ends[begin - 1] if begin else 0
            last = max(begin + 1, int(np.searchsorted(ends, base + (1 << 21), side="right")))
            who, own = _spread(count[begin:last])
            who += begin
            begin = last
            x = lo[who, 0] + own % wide[who, 0]
            y = lo[who, 1] + own // wide[who, 0]
            c = t[who]
            side = [(c[:, (k + 1) % 3, 0] - c[:, k, 0]) * (y - c[:, k, 1])
                    - (c[:, (k + 1) % 3, 1] - c[:, k, 1]) * (x - c[:, k, 0]) for k in range(3)]
            up = (side[0] > 0) & (side[1] > 0) & (side[2] > 0)
            down = (side[0] < 0) & (side[1] < 0) & (side[2] < 0)
            hit = np.flatnonzero(up | down)
            total = side[0][hit] + side[1][hit] + side[2][hit]
            z = (side[1][hit] * c[hit, 0, 2] + side[2][hit] * c[hit, 1, 2] + side[0][hit] * c[hit, 2, 2]) / total
            k = np.clip(np.ceil(z), 0, nz).astype(np.int64)
            np.add.at(steps, k * (nx * ny) + y[hit] * nx + x[hit], np.where(up[hit], -w[who[hit]], w[who[hit]]))
    label = np.cumsum(steps.reshape(nz + 1, ny, nx), axis=0, dtype=np.int32)
    # (a line that ran just through an edge: nothing is known there, so no hole goes there)
    label[:, label[nz] != 0] = 1
    return label[:nz]


KEPT = 0.88  # the part of a wall or of the skin a hole must leave: a lattice's walls are not evener by themselves
WHOLE, THIN, OUT = 0, 1, 2  # what a hole does to what is beside it: nothing, to the walls, to the skin


class Beside:
    """What is beside a hole, by the mesh's own triangles (the small cubes of Places are half a cube off)."""

    def __init__(self, points, faces, places, radius):
        self.points, self.faces = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
        self.places = places
        self.of, held = shells(points, faces)
        self.space = np.zeros(len(held), dtype=np.int64)  # (0: the outside)
        self.space[places.spaces] = np.arange(len(places.spaces)) + SPACE
        self.side = max(2.0 * radius, 1.0)
        t = [self.points[self.faces[:, k]] for k in range(3)]
        low, high = np.minimum(np.minimum(t[0], t[1]), t[2]), np.maximum(np.maximum(t[0], t[1]), t[2])
        self.big = np.flatnonzero((high - low).max(axis=1) > self.side)
        self.start = self.points.min(axis=0)
        self.n = np.floor((self.points.max(axis=0) - self.start) / self.side).astype(np.int64) + 1
        small = np.ones(len(self.faces), dtype=bool)
        small[self.big] = False
        small = np.flatnonzero(small)
        i = np.floor((low[small] - self.start) / self.side).astype(np.int64)
        key = i[:, 0] + self.n[0] * (i[:, 1] + self.n[1] * i[:, 2])
        order = np.argsort(key, kind="stable")
        self.keys, self.small = key[order], small[order]
        self.low, self.high = low[self.big], high[self.big]

    def near(self, lo, hi):
        """(the small triangles that may reach into a box, the big ones)."""
        a = np.maximum(np.floor((lo - self.start) / self.side).astype(np.int64) - 1, 0)
        b = np.minimum(np.floor((hi - self.start) / self.side).astype(np.int64), self.n - 1)
        rows = [self.n[0] * (j + self.n[1] * k) for k in range(a[2], b[2] + 1) for j in range(a[1], b[1] + 1)]
        if a[0] > b[0] or not rows:
            some = self.small[:0]
        else:
            rows = np.array(rows)
            first = np.searchsorted(self.keys, rows + a[0], side="left")
            last = np.searchsorted(self.keys, rows + b[0], side="right")
            some = np.concatenate([self.small[i:j] for i, j in zip(first, last)])
        return some, self.big[np.all((self.low <= hi) & (self.high >= lo), axis=1)]

    def surface(self, at, way, long, radius, more):
        """Points of the mesh round a hole: (how far along it, how far from its axis, which space they face)."""
        from .lattice_core import samples
        from .mesh_distance_core import _closest

        reach = radius + more
        end = at + long * way
        lo, hi = np.minimum(at, end) - reach, np.maximum(at, end) + reach
        small, big = self.near(lo, hi)
        t = self.points[self.faces[small]]
        small = small[np.all((t.min(axis=1) <= hi) & (t.max(axis=1) >= lo), axis=1)]
        q, on = samples(self.points, self.faces[small], min(0.25, 0.1 + 0.1 * radius))
        found, whose = [q, self.points[self.faces[small]].reshape(-1, 3)], [small[on], np.repeat(small, 3)]
        if len(big):  # (the nearest point of each to points on the hole's wall and its axis)
            one, two = across(way)
            turn = 2.0 * math.pi * np.arange(24) / 24
            ring = np.concatenate([[(0.0, 0.0)], np.stack([np.cos(turn), np.sin(turn)], axis=1) * radius])
            z = np.linspace(0.0, long, int(math.ceil(long / 0.3)) + 1)
            wall = (at + z[:, None, None] * way + ring[:, 0][None, :, None] * one
                    + ring[:, 1][None, :, None] * two).reshape(-1, 3)
            t = np.repeat(self.points[self.faces[big]], len(wall), axis=0)
            found.append(_closest(np.tile(wall, (len(big), 1)), t))
            whose.append(np.repeat(big, len(wall)))
        q, whose = np.concatenate(found) - at, np.concatenate(whose)
        along = q @ way
        wide = np.linalg.norm(q - along[:, None] * way, axis=1)
        return along, wide, self.space[self.of[whose]]

    def left(self, at, way, deep, longs, radius, skin, wall):
        """(what the best of a hole's lengths does (WHOLE, THIN, OUT), that length)."""
        along, wide, space = self.surface(at, way, max(longs), radius, 1.05 * max(skin, wall))
        best = OUT, longs[0]
        for long in longs:
            own = self.places.at(at + long * way)
            own = own if own >= SPACE else self.places.at(at + (deep + 0.6 * (long - deep)) * way)
            first = (space != 0) & (wide < 0.4 * radius) & (along > 0)  # (past the skin: in whichever comes first)
            enters = min(float(along[first].min()), deep) if first.any() else deep
            side = np.maximum(wide - radius, 0.0)

            def nearest(some, begin):
                z, d = along[some], side[some]
                far = np.hypot(d, np.maximum(np.maximum(begin - z, z - long), 0.0))
                return float(far.min()) if len(far) else math.inf

            if nearest(space == 0, enters) < KEPT * skin:
                continue
            what = WHOLE if nearest((space != 0) & (space != own), 0.0) >= KEPT * wall else THIN
            if what < best[0]:
                best = what, long
            if what == WHOLE:
                break
        return best

    def outward(self, at):
        """The way out of the body at a point on its outside (None: it is not clear)."""
        from .mesh_distance_core import _closest

        small, big = self.near(at - self.side, at + self.side)
        some = np.concatenate([small, big])
        some = some[self.space[self.of[some]] == 0]
        if not len(some):
            return None
        t = self.points[self.faces[some]]
        q = _closest(np.broadcast_to(at, (len(some), 3)), t)
        t = t[np.linalg.norm(q - at, axis=1).argmin()]
        normal = np.cross(t[1] - t[0], t[2] - t[0])
        size = np.linalg.norm(normal)
        return normal / size if size > 0 else None


# ------------------------------------------------------------------ where the holes go
TRIED = 300  # places looked at closely for one empty space
SPOTS = 4000  # places on the picked faces
NARROW, AWAY, MANY = "narrow", "away", "many"


def plan(places, drain, spaces, holes, progress=None):
    """For each of these empty spaces a Hole, or why not: ({space: Hole}, {space: AWAY (no straight way from the
    picked faces leads into it) or NARROW (no room for the hole's round)}). `holes`: those there are already."""
    ways = _from_faces(places, drain) if drain.faces is not None else None
    found, why = {}, {}
    there = list(holes)
    near = drain.at if drain.at is not None or ways is None else _middle(drain)
    for number, space in enumerate(spaces):
        if progress is not None:
            progress(number / float(len(spaces)))
        if ways is None:
            hole, reason = _lowest(places, drain, space, there)
        else:
            at, way, deep, into = ways
            some = np.flatnonzero(into == space)
            far = np.linalg.norm(at[some] - near, axis=1)
            hole, reason = (None, AWAY) if not len(some) else _best(
                places, drain, space, at[some], way[some], deep[some], far, there)
        if hole is None:
            why[space] = reason
        else:
            found[space] = hole
            there.append(hole)
    return found, why


def _middle(drain):
    """The middle of the picked faces."""
    p, f = drain.faces
    t = np.asarray(p, dtype=float)[np.asarray(f, dtype=np.int64)]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    return (t.mean(axis=1) * area[:, None]).sum(axis=0) / max(float(area.sum()), 1e-300)


def _from_faces(places, drain):
    """Places on the picked faces: (points, the way straight in, how deep the first empty space is there, which one
    (0: none))."""
    from .lattice_core import samples

    p, f = np.asarray(drain.faces[0], dtype=float), np.asarray(drain.faces[1], dtype=np.int64)
    t = p[f]
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    size = np.linalg.norm(normal, axis=1)
    apart = max(0.4 * drain.radius, math.sqrt(0.5 * float(size.sum()) / SPOTS), 0.5 * places.step)
    at, on = samples(p, f, apart)
    if len(at) > 2 * SPOTS:  # (a round face of very many small triangles)
        keep = np.random.RandomState(180).permutation(len(at))[: 2 * SPOTS]
        at, on = at[keep], on[keep]
    way = -normal[on] / np.maximum(size[on], 1e-300)[:, None]
    # which side is the body on?
    off = 1.6 * places.step
    out, into = places.at(at - off * way), places.at(at + off * way)
    way = np.where((out > 0) & (into == 0), -1.0, 1.0)[:, None] * way
    good = (places.at(at - off * way) == 0) & (places.at(at + off * way) > 0)
    at, way = at[good], way[good]
    deep, first = _first_space(places, at, way)
    return at, way, deep, first


def _first_space(places, at, way):
    """How far from each point along its way the first empty space is, and which (0: none: the way ends outside)."""
    h = 0.7 * places.step
    deep, first = np.zeros(len(at)), np.zeros(len(at), dtype=np.int64)
    left = np.arange(len(at))
    for k in range(2, int(np.linalg.norm(places.size) / h) + 2):
        if not len(left):
            break
        label = places.at(at[left] + k * h * way[left])
        hit = label >= SPACE
        deep[left[hit]], first[left[hit]] = k * h, label[hit]
        left = left[~hit & ((label > 0) | (k * h < 1.8 * places.step))]
    return deep, first


def _lowest(places, drain, space, holes):
    """A hole from below into the lowest place of an empty space where it fits."""
    k, j, i = np.nonzero(places.label == space)
    if not len(k):
        return None, NARROW
    grid = places.grid
    at = grid.start + grid.step * np.stack([i, j, k], axis=1)
    high = at @ drain.up
    order = np.argsort(high, kind="stable")
    middle = grid.start + 0.5 * places.size if drain.at is None else drain.at
    reason, kept = NARROW, None
    for much in (0.35, 1.0, 3.0, math.inf):
        some = order[: np.searchsorted(high[order], high[order[0]] + max(1.5 * grid.step, much * drain.radius))]
        far = at[some] - middle
        far = np.linalg.norm(far - (far @ drain.up)[:, None] * drain.up, axis=1)
        some = some[np.argsort(far, kind="stable")]
        if len(some) > 4 * TRIED:  # (the nearest, and some of all the others)
            some = np.concatenate([some[: 2 * TRIED], some[2 * TRIED :: max(1, len(some) // (2 * TRIED))]])
        # down to the outside
        q, h = at[some], 0.7 * grid.step
        down, left = np.zeros(len(some)), np.arange(len(some))
        clear = np.ones(len(some), dtype=bool)
        for n in range(1, int(np.linalg.norm(places.size) / h) + 4):
            label = places.at(q[left] - n * h * drain.up)
            down[left] = n * h
            clear[left[(label >= SPACE) & (label != space)]] = False
            left = left[label > 0]
            if not len(left):
                break
        q, down = q[clear], down[clear]
        if not len(q):
            reason = AWAY
            continue
        start = q - (down - 0.5 * h)[:, None] * drain.up
        way = np.tile(drain.up, (len(q), 1))
        deep, first = _first_space(places, start, way)
        good = first == space
        far = np.linalg.norm(start - middle, axis=1)
        hole, reason = _best(places, drain, space, start[good], way[good], deep[good], far[good], holes)
        if hole is None or hole.what != WHOLE:
            # straight in through the skin where that lies askew: a slanting hole leaves a sharp thin edge of it
            some = np.linspace(0, len(start) - 1, min(len(start), 60)).astype(int)
            out = [(n, places.beside.outward(start[n])) for n in some.tolist()]
            out = [(n, -w) for n, w in out if w is not None and 0.3 < -(w @ drain.up) < 0.9995]
            if out:
                rows, ways = np.array([n for n, _w in out]), np.array([w for _n, w in out])
                begin = start[rows] - 0.3 * grid.step * ways
                deep, first = _first_space(places, begin, ways)
                good = first == space
                other, _why = _best(places, drain, space, begin[good], ways[good], deep[good], far[rows][good], holes)
                if other is not None and (hole is None or other.what < hole.what):
                    hole = other
        if hole is not None and hole.what == WHOLE:
            return hole, None
        kept = kept or hole
    if kept is not None:
        return kept, None
    return None, reason


def _best(places, drain, space, at, way, deep, far, holes):
    """The best place of these for a hole into this space: where its whole round opens into it and into no other,
    then not deeper than need be, then the nearest (`far`)."""
    if not len(at):
        return None, AWAY
    r, h = drain.radius, 0.75 * places.step
    wall = max(LEAST_WALL, 0.7 * places.step)
    skin = max(wall, deep.min() - 0.5 * places.step)  # (as thick as where it is thinnest in front of a hole)
    level = np.round((deep - deep.min()) / r)
    some = np.lexsort((far, level))
    if len(some) > TRIED:
        some = np.concatenate([some[: TRIED // 2], some[TRIED // 2 :: max(1, 2 * len(some) // TRIED)]])
    at, way, deep, far = at[some], way[some], deep[some], far[some]
    ways, which = np.unique(way, axis=0, return_inverse=True)  # (from below they are all the same)
    one, two = (np.stack(x)[which.reshape(-1)] for x in zip(*(across(w) for w in ways)))
    turn = 2.0 * math.pi * np.arange(12) / 12
    disc = np.concatenate([[(0.0, 0.0)], *(part * r * np.stack([np.cos(turn), np.sin(turn)], axis=1)
                                           for part in (0.5, 0.95))])
    rim = (r + wall) * np.stack([np.cos(turn), np.sin(turn)], axis=1)
    ring = np.concatenate([disc, rim])
    round_ = ring[:, 0][None, :, None] * one[:, None, :] + ring[:, 1][None, :, None] * two[:, None, :]
    # [place, point of the round, depth]
    down = h * np.arange(1, int((deep.max() + 2.5 * r) / h) + 2)
    label = places.at(at[:, None, None] + round_[:, :, None] + down[None, None, :, None] * way[:, None, None])
    open_ = (label[:, : len(disc)] == space).mean(axis=1)  # [place, depth]
    open_ = np.where(down[None] >= deep[:, None] - 1e-9, open_, 0.0)
    open_ = np.where(down[None] <= deep[:, None] + 2.0 * r + h, open_, 0.0)
    most = open_.max(axis=1)
    enough = np.minimum(0.95, 0.98 * most)
    last = (open_ >= enough[:, None]).argmax(axis=1)
    long = down[last]
    upto = down[None] <= long[:, None]
    lower = upto & (down[None] >= 0.5 * deep[:, None])
    out = ((label == 0) & lower[:, None]).any(axis=(1, 2))  # (it would break out at its side)
    # past the skin it goes through, the skin at its side stays whole too
    turn = 2.0 * math.pi * np.arange(24) / 24  # (so far out that the round between two points is looked at too)
    rim = (r + skin) / math.cos(math.pi / 24) * np.stack([np.cos(turn), np.sin(turn)], axis=1)
    beside = (at[:, None] + rim[:, 0][None, :, None] * one[:, None] + rim[:, 1][None, :, None] * two[:, None])
    beside = beside[:, :, None] + down[None, None, :, None] * way[:, None, None]
    past = upto & (down[None] >= deep[:, None] - 1e-9)
    out |= ((places.whole.at(beside) == 0) & past[:, None]).any(axis=(1, 2))
    others = ((label[:, : len(disc)] >= SPACE) & (label[:, : len(disc)] != space) & upto[:, None]).any(axis=(1, 2))
    # where it can begin: all of its round outside
    up = h * np.arange(0, int(3.0 * r / h) + 3)
    above = places.at(at[:, None, None] + round_[:, :, None] - up[None, None, :, None] * way[:, None, None])
    free = (above == 0).all(axis=1)
    free = free & np.concatenate([free[:, 1:], free[:, -1:]], axis=1)
    begin = free.argmax(axis=1)
    good = ~out & (most >= 0.3) & free.any(axis=1)
    if drain.strict:
        good &= ~others  # (it would break into the pipe beside it)
    along = at[:, None] + np.linspace(0.0, 1.0, 9)[None, :, None] * (long[:, None] * way)[:, None]
    for hole in holes:  # (how far from its axis)
        off = along - hole.start
        off = off - (off @ hole.way)[..., None] * hole.way
        good &= np.einsum("ijk,ijk->ij", off, off).min(axis=1) >= (r + hole.radius + wall) ** 2
    some = np.flatnonzero(good)
    if not len(some):
        return None, NARROW
    rank = np.where(others | (most < 0.7), 2, np.where(most < 0.95, 1, 0))
    order = some[np.lexsort((far[some], np.round((long[some] - long[some].min()) / r), rank[some]))]
    # the best of them that leaves the walls and the skin beside it as they are
    thin = None
    if len(order) > LOOKED:  # (the first ones, and some of all the others)
        order = np.concatenate([order[: LOOKED // 2], order[LOOKED // 2 :: 1 + 2 * len(order) // LOOKED]])
    for k in order.tolist():
        end = 0.5 * h
        longs = sorted({float(down[(open_[k] >= part * most[k]).argmax()]) + end for part in (0.4, 0.7)}
                       | {float(long[k]) + end}, reverse=True)
        what, best = places.beside.left(at[k], way[k], float(deep[k]), longs, r, drain.skin or skin, drain.wall)
        if what == OUT or what == THIN and (thin is not None or drain.strict):
            continue
        back = up[begin[k]] + max(1.5 * places.step, 0.2 * r)
        hole = Hole(at[k] - back * way[k], way[k], back + best, r, space, mouth=at[k])
        hole.what = what
        if what == WHOLE:
            return hole, None
        thin = hole
    return (thin, None) if thin is not None else (None, NARROW)


# ------------------------------------------------------------------ the cut
class Unclean(Exception):
    """The cut came out with triangles too small or crossing at some of the holes (`which`)."""

    def __init__(self, which):
        super().__init__(which)
        self.which = which


AT_ONCE = 3  # holes: a triangle with very many corners in it is slow to cut
BIG = 5.0  # hole radii: a triangle with a longer side is cut up first


def _parted(points, faces, holes):
    """The big triangles of flat faces with points round each hole in them, and cut into triangles there: then
    each hole meets a few small triangles of its own, however many holes a face gets."""
    t = points[faces]
    long = np.sqrt(((t - t[:, (1, 2, 0)]) ** 2).sum(axis=2).max(axis=1))
    big = np.flatnonzero(long > BIG * holes[0].radius)
    corners = {}
    for hole in holes:
        lo, hi = hole.box(0.0)
        for n in big[np.all((t[big].min(axis=1) <= hi) & (t[big].max(axis=1) >= lo), axis=1)].tolist():
            a, b, c = t[n]
            normal = np.cross(b - a, c - a)
            normal /= max(np.linalg.norm(normal), 1e-300)
            lean = hole.way @ normal
            if abs(lean) < 0.3:
                continue
            turn = hole.turn + 0.1 + 2.0 * math.pi * np.arange(6) / 6
            one, two = across(hole.way)
            ring = hole.start + 1.8 * hole.radius * (np.cos(turn)[:, None] * one + np.sin(turn)[:, None] * two)
            ring = ring + (((a - ring) @ normal) / lean)[:, None] * hole.way
            inside = np.min([np.cross(v - u, ring - u) @ normal / np.linalg.norm(v - u)
                             for u, v in ((a, b), (b, c), (c, a))], axis=0) > 0.05 * hole.radius
            corners.setdefault(n, []).append(ring[inside])
    new, out, gone, count = [], [], [], len(points)
    # (whole numbers, for the exact tests of the triangulation)
    scale = 2.0 ** (40 - math.ceil(math.log2(np.abs(points).max() + 1e-300)))
    for n, rings in corners.items():
        own = np.concatenate(rings).astype(np.float32).astype(float)
        if not len(own):
            continue
        some = np.concatenate([points[faces[n]], own])
        whole = [tuple(int(round(v * scale)) for v in q) + (1,) for q in some.tolist()]
        normal = np.cross(some[1] - some[0], some[2] - some[0])
        axis = int(np.abs(normal).argmax())  # (seen along the way it is widest)
        frame = mesh_boolean_core._Plane2D(whole, axis, 1 if normal[axis] > 0 else -1)
        found = mesh_boolean_core._Triangulation(frame, (0, 1, 2))
        try:
            for k in range(3, len(some)):
                found.insert(k)
            found.improve((), some)
        except mesh_boolean_core.BooleanError:
            continue
        names = np.concatenate([faces[n], count + np.arange(len(own))])
        out.append(names[np.array(found.triangles(), dtype=np.int64)])
        new.append(own)
        gone.append(n)
        count += len(own)
    if not gone:
        return points, faces
    stay = np.ones(len(faces), dtype=bool)
    stay[gone] = False
    return np.concatenate([points, *new]), np.concatenate([faces[stay], *out])


def _near(points, faces, lo, hi):
    """Which triangles have a box round them that meets this one: those whose corners do not all lie beyond the
    same one of its sides."""
    beyond = np.zeros(len(points), dtype=np.uint8)
    for k in range(3):
        beyond |= (points[:, k] > hi[k]).astype(np.uint8) << (2 * k)
        beyond |= (points[:, k] < lo[k]).astype(np.uint8) << (2 * k + 1)
    return np.flatnonzero((beyond[faces[:, 0]] & beyond[faces[:, 1]] & beyond[faces[:, 2]]) == 0)


def bored(points, faces, holes, step, off=0.05, progress=None):
    """The mesh with the holes cut into it: (points, faces). The points and faces away from them stay. A hole that
    cannot be cut cleanly is not made: it is taken out of `holes`."""
    faces = np.asarray(faces, dtype=np.int64)
    # (only what is near the holes, and what has a corner with it)
    kept = np.asarray(points, dtype=np.float32).astype(float)
    mark = np.zeros(len(points), dtype=bool)
    for hole in holes:
        mark[faces[_near(kept, faces, *hole.box(0.2 * hole.radius + 0.1 * step))]] = True
    part = mark[faces[:, 0]] | mark[faces[:, 1]] | mark[faces[:, 2]]
    own = np.unique(faces[part])
    number = np.zeros(len(points), dtype=np.int64)
    number[own] = np.arange(len(own))
    q, g = _parted(kept[own], number[faces[part]], holes)
    missed = []
    for first in range(0, len(holes), AT_ONCE):
        if progress is not None:
            progress(first / float(len(holes)))
        some = holes[first : first + AT_ONCE]
        done = _together(q, g, some, step, off)
        if done is None and len(some) > 1:  # (one after the other, then)
            for hole in some:
                q, g = _together(q, g, [hole], step, off) or _missed(q, g, hole, missed)
        elif done is None:
            _missed(q, g, some[0], missed)
        else:
            q, g = done
    holes[:] = [hole for hole in holes if hole not in missed]
    names = np.concatenate([own, len(points) + np.arange(len(q) - len(own))])
    return (np.concatenate([np.asarray(points, dtype=float), q[len(own) :]]),
            np.concatenate([faces[~part], names[g]]))


def _together(q, g, holes, step, off):
    """The mesh with these holes, all in one go; None: not cleanly."""
    for again in range(8):
        try:
            return _bored(q, g, holes, step, off, 0.1 * off * 0.5**again)
        except Unclean as found:  # (a point of the mesh just on a hole's wall or end: a little aside, then)
            for k in found.which:
                holes[k].aside(again + 1)
    return None


def _missed(q, g, hole, missed):
    missed.append(hole)
    return q, g


def _bored(kept, faces, holes, step, off, short):
    """`kept`: the points with the digits a file and FreeCAD's meshes keep; the new ones come after them."""
    tools, corners, near = [], [], []
    low, high = kept[faces].min(axis=1), kept[faces].max(axis=1)
    count = 0
    for hole in holes:
        p, f, _n = hole.prism(off)
        p = p.astype(np.float32).astype(float)
        tools.append(p)
        corners.append(f + count)
        count += len(p)
        lo, hi = hole.box(0.05 * step)
        near.append(np.flatnonzero(np.all((low <= hi) & (high >= lo), axis=1)))
    mark = np.zeros(len(kept), dtype=bool)
    mark[faces[np.concatenate(near)]] = True
    part = np.flatnonzero(mark[faces].any(axis=1))
    own = np.unique(faces[part])
    number = np.zeros(len(kept), dtype=np.int64)
    number[own] = np.arange(len(own))
    sides = [kept[faces[some]] for some in near]

    def winding(q):
        return _outward(q, holes, sides)

    try:
        q, g = mesh_boolean_core.cut_part(
            kept[own], number[faces[part]], np.concatenate(tools), np.concatenate(corners), winding)
    except mesh_boolean_core.BooleanError:
        raise Unclean(range(len(holes)))
    # the points it knows get their numbers back (each is still there to the last digit)
    known = {row.tobytes(): n for row, n in zip(kept[own] + 0.0, own.tolist())}
    if len(known) != len(own):
        raise Unclean(range(len(holes)))
    names = np.empty(len(q), dtype=np.int64)
    new = []
    for k, row in enumerate(q + 0.0):
        n = known.get(row.tobytes())
        if n is None:
            n = len(kept) + len(new)
            new.append(k)
        names[k] = n
    fresh = q[new].astype(np.float32).astype(float).reshape(-1, 3)
    local = np.concatenate([kept[own], fresh])
    to = np.zeros(len(kept) + len(new), dtype=np.int64)
    to[own] = np.arange(len(own))
    to[len(kept) :] = len(own) + np.arange(len(new))
    rest = np.ones(len(faces), dtype=bool)
    rest[part] = False
    rim = np.zeros(len(kept), dtype=bool)
    rim[faces[rest]] = True
    result = _tidied(local, to[names[g]], len(own), short, set(np.flatnonzero(rim[own]).tolist()))
    _look_over(local, result, len(own), holes, step)
    used = np.zeros(len(local), dtype=bool)
    used[result] = True
    fresh = fresh[used[len(own) :]]
    result = np.concatenate([own, len(kept) + np.cumsum(used[len(own) :]) - 1])[result]
    return np.concatenate([kept, fresh]), np.concatenate([faces[rest], result])


def _outward(q, holes, sides):
    """How often the body goes round points on the holes' walls: counted along the hole, out to its beginning, which
    is outside; and whether that is sure."""
    wind, sure = np.zeros(len(q)), np.zeros(len(q), dtype=bool)
    where = np.full(len(q), -1)
    best = np.full(len(q), np.inf)
    for k, hole in enumerate(holes):
        off = q - hole.start
        along = off @ hole.way
        wide = np.linalg.norm(off - along[:, None] * hole.way, axis=1)
        out = np.maximum(np.maximum(-along, along - hole.length), wide - 1.05 * hole.radius)
        where = np.where(out < best, k, where)
        best = np.minimum(best, out)
    for k, hole in enumerate(holes):
        some = np.flatnonzero(where == k)
        if not len(some):
            continue
        one, two = across(hole.way)
        t = sides[k] - hole.start
        u, v, w = t @ one, t @ two, t @ hole.way
        for i in some:
            x, y, z = ((q[i] - hole.start) @ d for d in (one, two, hole.way))
            side = [(u[:, (m + 1) % 3] - u[:, m]) * (y - v[:, m]) - (v[:, (m + 1) % 3] - v[:, m]) * (x - u[:, m])
                    for m in range(3)]
            total = side[0] + side[1] + side[2]
            up, down = np.all(np.stack(side) > 0, axis=0), np.all(np.stack(side) < 0, axis=0)
            hit = up | down
            with np.errstate(all="ignore"):
                height = (side[1] * w[:, 0] + side[2] * w[:, 1] + side[0] * w[:, 2]) / total
            before = hit & (height > 0) & (height < z)
            # (one line comes too near a triangle's side, or the point itself lies on a triangle)
            size = np.abs(total) + 1e-300
            edge = np.min(np.abs(np.stack(side)), axis=0) / np.sqrt(size)
            spread = np.all(np.stack(side) > -1e-7 * np.sqrt(size), axis=0) | np.all(
                np.stack(side) < 1e-7 * np.sqrt(size), axis=0)
            sure[i] = not np.any(spread & ((edge < 1e-7) | (np.abs(height - z) < 1e-7)))
            # going in along the way: a face that looks back (against it) lets in
            wind[i] = float(down[before].sum() - up[before].sum())
    return wind, sure


def _tidied(points, faces, old, short, rim):
    """The faces without the slivers a cut leaves: an edge shorter than `short` with a new end (they come after the
    `old` ones) is drawn together to its other end, and a triangle that is a line loses its long side. The next hole
    is cut into triangles that have a shape, and a file's digits tell all points apart. `rim`: the points that have
    faces besides these."""
    least = _least(points)
    xyz = points.tolist()
    tris = {n: tuple(t) for n, t in enumerate(faces.tolist())}
    round_ = {}
    for n, t in tris.items():
        for v in t:
            round_.setdefault(v, set()).add(n)

    def shape(t):
        """(normal, the height over the longest side)"""
        a, b, c = (xyz[v] for v in t)
        u, w = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        size = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        side = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
        return tuple(x / (size or 1.0) for x in n), size / (side or 1.0)

    def agree(m, n):
        return m[0] * n[0] + m[1] * n[1] + m[2] * n[2] > 0.7

    def put(n, t):
        for v in tris.pop(n, ()):
            round_[v].discard(n)
        if t is not None:
            tris[n] = t
            for v in t:
                round_[v].add(n)

    def drawn(u, v):
        """The point u drawn into v, if that leaves every triangle with a shape and facing as it did."""
        both = round_[u] & round_[v]
        if len(both) != 2 or v in rim:
            return False
        ends = {w for n in both for w in tris[n]} - {u, v}
        if {w for n in round_[u] for w in tris[n]} & {w for n in round_[v] for w in tris[n]} - {u, v} != ends:
            return False
        after = {n: tuple(v if w == u else w for w in tris[n]) for n in round_[u] - both}
        for n, t in after.items():
            (was, high), (now, higher) = shape(tris[n]), shape(t)
            if higher < 2 * least or (high > least and not agree(was, now)):
                return False
        for n in both:
            put(n, None)
        for n, t in after.items():
            put(n, t)
        return True

    def turned(n):
        """A triangle that is a line, gone with the triangle on its long side: two others cover both."""
        t = tris[n]
        k = max(range(3), key=lambda i: math.dist(xyz[t[i]], xyz[t[(i + 1) % 3]]))
        a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
        other = [m for m in round_[a] & round_[b] if m != n]
        if len(other) != 1:
            return False
        d = next(v for v in tris[other[0]] if v not in (a, b))
        if d == c or round_[c] & round_[d] or (c in rim and d in rim):
            return False
        new = (a, d, c), (d, b, c)
        was = shape(tris[other[0]])[0]
        if any(high < 2 * least or not agree(was, now) for now, high in map(shape, new)):
            return False
        for m, one in zip((n, other[0]), new):
            put(m, one)
        return True

    for _again in range(4):
        edges = {(min(u, v), max(u, v)) for t in tris.values() for u, v in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))
                 if max(u, v) >= old}
        close = sorted((math.dist(xyz[u], xyz[v]), u, v) for u, v in edges)
        done = 0
        for far, u, v in close:
            if far > short:
                break
            if round_[u] & round_[v]:  # (the edge is still there; the newer end goes)
                done += drawn(v, u) or (u >= old and drawn(u, v))
        for n in list(tris):
            if n in tris and max(tris[n]) >= old and shape(tris[n])[1] < least:
                done += turned(n)
        if not done:
            break
    return np.array(list(tris.values()), dtype=np.int64)


def _least(points):
    """Lengths under this are lost in the digits of a file."""
    return 16 * 1.2e-7 * float(np.abs(points).max())


def _look_over(points, faces, old, holes, step):
    """Raises Unclean where, with the digits a file keeps, two points are in one place, a triangle is a line, or
    two cross, near the holes."""
    from . import lattice_cut_core as cutting

    least = _least(points)
    look = np.arange(old, len(points))
    changed = np.zeros(len(points), dtype=bool)
    changed[old:] = True
    mine = faces[changed[faces].any(axis=1)]
    bad = [np.zeros(0, dtype=np.int64)]
    for k in range(3):
        a, b = mine[:, k], mine[:, (k + 1) % 3]
        short = np.einsum("ij,ij->i", points[a] - points[b], points[a] - points[b]) < least * least
        bad.append(a[short])
    high = cutting._way(*(points[mine[:, k]] for k in range(3)))[1]
    bad.append(mine[high < 0.5 * least, 0])
    bad.append(cutting._crossing(points, faces, look, step))
    bad = np.unique(np.concatenate(bad))
    if len(bad):
        off = np.stack([np.linalg.norm(_beside(points[bad], hole), axis=1) for hole in holes])
        raise Unclean(sorted(set(off.argmin(axis=0).tolist())))


def _beside(q, hole):
    off = q - hole.start
    along = np.clip(off @ hole.way, 0.0, hole.length)
    return off - along[:, None] * hole.way


# ------------------------------------------------------------------ all of it
def drained(points, faces, drain, cell, step, off=0.05, look=False, progress=None):
    """The mesh with a drain hole into each closed empty space: (points, faces, holes, facts): `spaces`: how many
    there were, `left`: how many are closed still, `why`: {reason: how many of these}. `look`: only where the holes
    would go; the mesh stays. `thin`: how many holes cut into a wall between two empty spaces."""
    start, holes, whole = (points, faces), [], None
    facts = {"spaces": 0, "left": 0, "why": {}, "holes": 0}
    fine = min(drain.radius / 3.0, cell / 10.0, FINE)
    for again in range(3):
        places = Places(points, faces, fine)
        if whole is None:
            whole = places
            beside = Beside(points, faces, places, drain.radius)
        places.beside = beside
        places.whole = whole
        if not again:
            facts["spaces"] = facts["left"] = len(places.spaces)
        order = np.argsort(-places.held, kind="stable")
        wanted = (order[: MOST - len(holes)] + SPACE).tolist()
        found, why = plan(places, drain, wanted, holes, progress)
        why.update({int(n): MANY for n in order[len(wanted) :] + SPACE})
        holes += found.values()
        facts["left"] = len(why)
        if found and not look:
            points, faces = bored(*start, holes, step, off, progress)
            # (a hole may have opened one that got none itself; or have missed its own)
            shut = _still_shut(points, faces, [places.corner[n - SPACE] for n in range(SPACE, SPACE + len(order))])
            why = {n: reason for n, reason in why.items() if shut[n - SPACE]}
            facts["left"] = int(shut.sum())
        facts["why"] = {reason: list(why.values()).count(reason) for reason in sorted(set(why.values()))}
        if look or not found or facts["left"] <= len(why):
            break
    facts["thin"] = sum(hole.what == THIN for hole in holes)
    facts["holes"], facts["holes_at"] = len(holes), [tuple(float(v) for v in hole.mouth) for hole in holes]
    return points, faces, holes, facts


def _still_shut(points, faces, corners):
    """Which of these points of the mesh are on the surface of a space that nothing leads out of."""
    of, held = shells(points, faces)
    shut = np.zeros(len(points), dtype=bool)
    shut[faces[(held < 0)[of]]] = True
    return shut[np.asarray(corners, dtype=np.int64)]


def tubes(holes, off=0.05):
    """The holes' round walls alone, to be shown: (points, faces). They stand out of the body, to be seen."""
    points, faces, count = [np.zeros((0, 3))], [np.zeros((0, 3), dtype=np.int64)], 0
    for hole in holes:
        p, f, n = hole.prism(off)
        p[:n] -= 2.0 * hole.radius * hole.way
        points.append(p)
        faces.append(f[: 2 * n] + count)
        count += len(p)
    return np.concatenate(points), np.concatenate(faces)
