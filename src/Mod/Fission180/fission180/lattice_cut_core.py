# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice that reaches the body's own faces: with no skin at all, or with some faces left open
(lattice_core.make calls this; numpy alone, no FreeCAD, no Qt).

The surface of a formula on a grid (marching cubes) knows nothing of the body's edges: cut a lattice
off with a formula for the body and every sharp edge comes out chewed. So the body is cut exactly:

1. The body's own triangles are cut along the planes of the grid and along the diagonals of its cubes,
   so that every piece lies in one of the six tetrahedra a cube is made of (Kuhn's: `pieces`).
2. In a tetrahedron the formula, read in between the grid's points, is a plane. So what a piece keeps is
   a piece cut by a straight line (`_kept`), and the lattice's own surface there is a flat triangle or
   quadrilateral; its border inside the body is put together from those same straight lines
   (`_patches`), so the two meet in the same points.
3. Cubes the body's surface does not come through are done as in the closed lattice, by marching cubes.
   Where such a cube touches one cut as above, the diagonal of the side they share gives one more
   point, which the triangle on this side takes in (`_joined`).

The result is closed because each of its points has one name (a number), however many faces use it;
nothing is found by looking which points lie near each other. The body's flat faces stay flat, its
sharp edges sharp.

G: the points in grid steps, in six numbers: x, y, z, x-y, y-z, x-z. A whole number says that the point
is on a plane of the grid (the first three) or on a diagonal one (the last three)."""

import numpy as np

from .lattice_core import LatticeError, Marcher
from .i18n import tr

X, Y, Z, XY, YZ, XZ = range(6)
TRIPLES = ((X, Y, XY), (Y, Z, YZ), (X, Z, XZ))  # first - second = third
PAIR = {XY: (X, Y), YZ: (Y, Z), XZ: (X, Z)}
STILL = 0.03  # the formula's values at the grid's points keep this part of a step away from 0 (or some
# triangles would be too small for the single precision numbers of meshes)
NOT_CLEAN = (tr("The body could not be cut cleanly along the lattice. Move the cells a little (Move or Turn "
             "the Cells), or give it a skin."))


class Unlucky(Exception):
    """A point of the body fell just on a plane of the grid: another place for the grid will do."""


def six(points, start, step):
    p = (np.asarray(points, dtype=float) - start) / step
    x, y, z = p.T
    return np.stack([x, y, z, x - y, y - z, x - z], axis=1)


def place(points, origin, step, luck=0, tries=40):
    """Where the grid's points are best, as a part of a step along x, y and z: where none of the body's
    points is near one of the planes. Always the same for the same body and the same `luck`."""
    p = (np.asarray(points, dtype=float) - origin) / step
    if len(p) > 20000:
        p = p[:: len(p) // 20000 + 1]
    p = np.unique(np.round(p, 9), axis=0)
    draw = np.random.RandomState(180 + luck)
    best = None
    for _ in range(tries):
        part = draw.uniform(0.05, 0.95, 3)
        g = six(p, part, 1.0)
        near = float(np.abs(g - np.round(g)).min())
        if best is None or near > best[0]:
            best = (near, part)
    return best[1]


# ------------------------------------------------------------------ rings of points
# Polygons are kept as one long row: `v` the point numbers of polygon after polygon, `of` the number of
# the polygon each belongs to (0, 0, 0, 1, 1, 1, 1, 2, ...).
def _after(of):
    """For each place in the row the next one round its polygon."""
    after = np.arange(1, len(of) + 1)
    if len(of):
        first = np.flatnonzero(np.r_[True, of[1:] != of[:-1]])
        last = np.r_[first[1:], len(of)] - 1
        after[last] = first
    return after


def _renumber(of):
    if not len(of):
        return of
    return np.cumsum(np.r_[0, of[1:] != of[:-1]])


def _spread(count):
    who = np.repeat(np.arange(len(count)), count)
    return who, np.arange(len(who)) - np.repeat(np.cumsum(count) - count, count)


def _names(a, b, size):
    """The two-point names of edges, whichever way they run."""
    return np.minimum(a, b).astype(np.int64) * size + np.maximum(a, b)


class Pieces:
    """The body's surface in pieces, each in one tetrahedron: rings `v`, `of`; for each piece the body's
    face it is of (`face`) and its six strips (`strip`: the whole numbers under its G). For each point
    G and how free it is (`free`: 0 a corner of the body's mesh, 1 on one of its edges, 2 on a face)."""

    def __init__(self, points, faces, start, step):
        self.G = six(points, start, step)
        if np.any(self.G == np.round(self.G)):
            raise Unlucky()
        faces = np.asarray(faces, dtype=np.int64)
        self.v = faces.reshape(-1).copy()
        self.of = np.repeat(np.arange(len(faces)), 3)
        self.face = np.arange(len(faces))
        self.strip = np.zeros((len(faces), 6), dtype=np.int32)
        self.free = np.zeros(len(points), dtype=np.int8)
        for family in range(6):
            self._cut(family)

    def _cut(self, family):
        g = self.G[:, family]
        u, w = self.v, self.v[_after(self.of)]
        gu, gw = g[u], g[w]
        low, high = np.minimum(gu, gw), np.maximum(gu, gw)
        under = np.floor(low).astype(np.int64)
        many = np.maximum(np.ceil(high).astype(np.int64) - under - 1, 0)
        # the new points, once for each edge, whichever of its two pieces asks
        some = np.flatnonzero(many)
        size = len(self.G)
        names, first, which = np.unique(
            _names(u[some], w[some], size), return_index=True, return_inverse=True)
        which = which.reshape(-1)
        a, b = names // size, names % size
        count = many[some[first]]
        base = np.cumsum(count) - count
        edge, own = _spread(count)
        level = under[some[first]][edge] + 1 + own
        t = (level - g[a][edge]) / (g[b] - g[a])[edge]
        new = self.G[a][edge] + (self.G[b] - self.G[a])[edge] * t[:, None]
        new[:, family] = level
        _on_both(new)
        # (an edge of the body: the two pieces beside it are of two faces)
        face = self.face[self.of[some]]
        lowest, highest = np.full(len(names), 1 << 60), np.full(len(names), -1)
        np.minimum.at(lowest, which, face)
        np.maximum.at(highest, which, face)
        free = np.where(lowest != highest, 1, 2).astype(np.int8)[edge]
        at = np.zeros(len(u), dtype=np.int64)
        at[some] = size + base[which]
        # every edge in parts, from strip to strip
        who, own = _spread(many + 1)
        up = gu[who] <= gw[who]
        top = many[who]
        strip = under[who] + np.where(up, own, top - own)
        flat = low == high
        level_edge = flat & (low == under)  # it lies in a plane of the grid: which side is its piece on?
        if level_edge.any():
            most = np.full(len(self.face), -np.inf)
            np.maximum.at(most, self.of, gu)
            beneath = level_edge & (most[self.of] <= low)
            strip -= beneath[who]
        begin = at[who] + np.where(up, own - 1, top - own)
        end = at[who] + np.where(up, own, top - own - 1)
        begin = np.where(own == 0, u[who], begin)
        end = np.where(own == top, w[who], end)
        # sorted into the new pieces
        base_strip = int(strip.min()) if len(strip) else 0
        wide = int(strip.max()) - base_strip + 1 if len(strip) else 1
        name = self.of[who].astype(np.int64) * wide + (strip - base_strip)
        order = np.argsort(name, kind="stable")
        name, begin, end = name[order], begin[order], end[order]
        of = _renumber(name)
        gap = end != begin[_after(of)]
        put = np.ones((len(begin), 2), dtype=bool)
        put[:, 1] = gap
        v = np.stack([begin, end], axis=1)[put]
        of = np.repeat(of, 1 + gap)
        firsts = np.flatnonzero(np.r_[True, name[1:] != name[:-1]])
        old = name[firsts] // wide
        strips = self.strip[old]
        strips[:, family] = name[firsts] % wide + base_strip
        face = self.face[old]
        good = np.bincount(of, minlength=len(firsts)) >= 3
        if not good.all():
            keep = good[of]
            v, of = v[keep], _renumber(of[keep])
            strips, face = strips[good], face[good]
        self.v, self.of, self.strip, self.face = v, of, strips, face
        self.G = np.concatenate([self.G, new])
        self.free = np.concatenate([self.free, free])


def _on_both(g):
    """A point on two planes that meet in a line of the grid is on the third plane through that line."""
    for _ in range(2):
        for a, b, c in TRIPLES:
            whole = g[:, (a, b, c)] == np.round(g[:, (a, b, c)])
            g[:, c] = np.where(whole[:, 0] & whole[:, 1], g[:, a] - g[:, b], g[:, c])
            g[:, b] = np.where(whole[:, 0] & whole[:, 2], g[:, a] - g[:, c], g[:, b])
            g[:, a] = np.where(whole[:, 1] & whole[:, 2], g[:, b] + g[:, c], g[:, a])
        whole = g[:, (XY, YZ, XZ)] == np.round(g[:, (XY, YZ, XZ)])
        g[:, XZ] = np.where(whole[:, 0] & whole[:, 1], g[:, XY] + g[:, YZ], g[:, XZ])
        g[:, YZ] = np.where(whole[:, 0] & whole[:, 2], g[:, XZ] - g[:, XY], g[:, YZ])
        g[:, XY] = np.where(whole[:, 1] & whole[:, 2], g[:, XZ] - g[:, YZ], g[:, XY])


def _uncut(v, of, body, faces, plain):
    """The faces no empty space comes to (`plain`) as they were, but for the points on the edges they
    share with faces that are cut."""
    u, w = v, v[_after(of)]
    face = body.face[of]
    some = np.flatnonzero((body.free[u] <= 1) & (body.free[w] <= 1))
    order = some[np.argsort(_names(u[some], w[some], len(body.G)), kind="stable")]
    names = _names(u[order], w[order], len(body.G))
    pair = np.flatnonzero(names[1:] == names[:-1])
    one, other = order[pair], order[pair + 1]
    ways = {}
    for mine, theirs in ((one, other), (other, one)):
        keep = plain[face[mine]] & ~plain[face[theirs]]
        for t, a, b in zip(face[mine[keep]].tolist(), u[mine[keep]].tolist(), w[mine[keep]].tolist()):
            ways.setdefault(t, {})[a] = b
    simple = plain.copy()
    simple[list(ways)] = False
    out = [faces[simple]]
    for t, way in ways.items():
        sides = []
        for k in range(3):
            a, b = int(faces[t, k]), int(faces[t, (k + 1) % 3])
            chain = [a]
            if a in way:
                while chain[-1] != b:
                    chain.append(way[chain[-1]])
            else:
                chain.append(b)
            sides.append(chain)
        out.append(np.array(_filled(*sides), dtype=np.int64))
    return np.concatenate(out)


def _filled(ab, bc, ca):
    """Triangles of a triangle with points on its sides, each side a row of points from corner to
    corner: from corner a on between the two sides there; the last one has the side bc."""
    ac = ca[::-1]
    most_i, most_j = len(ab) - 1, len(ac) - 1
    i = j = 1
    out, tip = [], ab[0]
    if most_i > 1 or most_j > 1:
        out.append((ab[0], ab[1], ac[1]))
    while i < most_i or j < most_j:
        if j == most_j or (i < most_i and (i + 1) * most_j <= (j + 1) * most_i):
            tip = ab[i]
            new = (ab[i], ab[i + 1], ac[j])
            i += 1
        else:
            tip = ac[j]
            new = (ab[i], ac[j + 1], ac[j])
            j += 1
        if i < most_i or j < most_j:
            out.append(new)
    return out + [(tip, bc[k], bc[k + 1]) for k in range(len(bc) - 1)]


# ------------------------------------------------------------------ the tetrahedra
# A tetrahedron's kind says which of its cube's x, y, z is ahead: bit 0: x of y, bit 1: y of z, bit 2:
# x of z. Its corners: the cube's lowest, one step along the first, one more along the second, the
# highest. A corner's bits: 1 along x, 2 along y, 4 along z.
KINDS = {}
for _kind in range(8):
    _x, _y, _z = _kind & 1, _kind >> 1 & 1, _kind >> 2 & 1
    _rank = (_x + _z, 1 - _x + _y, 2 - _y - _z)
    if sorted(_rank) == [0, 1, 2]:
        _first, _second = _rank.index(2), _rank.index(1)
        KINDS[_kind] = (0, 1 << _first, (1 << _first) | (1 << _second), 7)
KIND_LIST = sorted(KINDS)
CORNERS = np.zeros((8, 4), dtype=np.int64)
for _kind, _c in KINDS.items():
    CORNERS[_kind] = _c


def _sides():
    """[kind, family, 0 or 1]: the side (named by the corner opposite) through which one gets to a
    neighbour whose strip of this family is less (0) or more (1); -1: through none."""
    out = np.full((8, 6, 2), -1, dtype=np.int64)
    for kind, corners in KINDS.items():
        axes = [int(np.log2(corners[1])), int(np.log2(corners[2] ^ corners[1])),
                int(np.log2(7 ^ corners[2]))]
        out[kind, axes[0], 1] = 0
        out[kind, axes[2], 0] = 3
        for family, pair in PAIR.items():
            for side, (i, j) in ((1, (0, 1)), (2, (1, 2))):
                if {axes[i], axes[j]} == set(pair):
                    out[kind, family, :] = side
    return out


SIDES = _sides()


def _cross_table():
    """For each kind and each way its corners can be more than 0 (bit c: corner c is): the points of
    the flat surface between, in order, seen from where it is more than 0 counter-clockwise: each on the
    line of two corners; and the side each stretch to the next point lies in (the corner opposite)."""
    count = np.zeros((8, 16), dtype=np.int64)
    ends = np.zeros((8, 16, 4, 2), dtype=np.int64)
    side = np.full((8, 16, 4), -1, dtype=np.int64)
    for kind, corners in KINDS.items():
        at = np.array([[c & 1, c >> 1 & 1, c >> 2] for c in corners], dtype=float)
        for code in range(1, 15):
            more = [c for c in range(4) if code >> c & 1]
            less = [c for c in range(4) if not code >> c & 1]
            if len(more) == 1:
                ring = [(more[0], c) for c in less]
            elif len(less) == 1:
                ring = [(c, less[0]) for c in more]
            else:
                ring = [(more[0], less[0]), (more[0], less[1]), (more[1], less[1]), (more[1], less[0])]
            mid = np.array([(at[a] + at[b]) / 2 for a, b in ring])
            normal = np.cross(mid[1] - mid[0], mid[2] - mid[0])
            if np.dot(normal, at[more].mean(axis=0) - at[less].mean(axis=0)) < 0:
                ring = ring[::-1]
            count[kind, code] = len(ring)
            for i, pair in enumerate(ring):
                ends[kind, code, i] = sorted(pair)
                together = set(pair) | set(ring[(i + 1) % len(ring)])
                side[kind, code, i] = ({0, 1, 2, 3} - together).pop()
    return count, ends, side


RING_COUNT, RING_ENDS, RING_SIDE = _cross_table()


class Values:
    """The formula's values on the grid, one kind of empty space: f[k, j, i]."""

    def __init__(self, f):
        self.f = f
        self.nz, self.ny, self.nx = f.shape
        self.flat = f.reshape(-1)
        self.to = np.array([0, 1, self.nx, self.nx + 1])
        self.to = np.concatenate([self.to, self.to + self.nx * self.ny])  # [corner bits]

    def at(self, G):
        """At any points, read in between as in the tetrahedra."""
        most = np.array([self.nx - 2, self.ny - 2, self.nz - 2])
        cell = np.clip(np.floor(G[:, :3]), 0, most).astype(np.int64)
        part = G[:, :3] - cell
        order = np.argsort(-part, axis=1, kind="stable")
        part = np.take_along_axis(part, order, axis=1)
        here = cell[:, 0] + self.nx * (cell[:, 1] + self.ny * cell[:, 2])
        value = self.flat[here].astype(float)
        total = value * (1.0 - part[:, 0])
        bits = np.zeros(len(G), dtype=np.int64)
        for k in range(3):
            bits |= 1 << order[:, k]
            value = self.flat[here + self.to[bits]].astype(float)
            total += value * (part[:, k] - (part[:, k + 1] if k < 2 else 0.0))
        return np.where(np.abs(total) < 1e-9, -1e-9, total)


# ------------------------------------------------------------------ what is kept of the body's faces
def _kept(v, of, F, i, G, tet, strip, kind, face):
    """The pieces where space `i` is not: the rings after the cut, the new points (their two ends and
    how far between, how free), and the lines of the cut: (tetrahedron, from, to, side, side): `from` and `to` as
    the lattice's own surface has them; the sides (or -1: it goes on in the same tetrahedron) through
    which the line comes in and goes out."""
    size = len(G)
    after = _after(of)
    u, w = v, v[after]
    more = F[i] > 0
    mu, mw = more[u], more[w]
    cross = np.flatnonzero(mu != mw)
    names, first, which, many = np.unique(
        _names(u[cross], w[cross], size), return_index=True, return_inverse=True, return_counts=True)
    which = which.reshape(-1)
    if np.any(many != 2):
        raise Unlucky()
    a, b = names // size, names % size
    t = F[i][a] / (F[i][a] - F[i][b])
    # the piece on the other side of each of these edges
    order = np.argsort(which, kind="stable")
    other = np.empty(len(cross), dtype=np.int64)
    other[order[0::2]], other[order[1::2]] = order[1::2], order[0::2]
    mine, theirs = of[cross], of[cross[other]]
    side = np.full(len(cross), -1, dtype=np.int64)
    apart = np.flatnonzero(tet[mine] != tet[theirs])
    step = strip[theirs[apart]] - strip[mine[apart]]
    if np.any(np.abs(step).sum(axis=1) != 1):
        raise Unlucky()
    family = np.abs(step).argmax(axis=1)
    side[apart] = SIDES[kind[mine[apart]], family, (step.sum(axis=1) > 0).astype(np.int64)]
    if np.any(side[apart] < 0):
        raise Unlucky()
    free = np.where(face[mine[first]] != face[theirs[first]], 1, 2).astype(np.int8)
    # each line: where the ring goes into the space, to where it comes out again
    after_cross = _after(mine)
    into = np.flatnonzero(mw[cross])
    out = after_cross[into]
    if np.any(mw[cross[out]]):
        raise Unlucky()
    lines = (tet[mine[into]], size + which[out], size + which[into], side[out], side[into])
    # the rings
    new = np.full(len(v), -1, dtype=np.int64)
    new[cross] = size + which
    put = np.stack([~mu, mu != mw], axis=1)
    rings = np.stack([v, new], axis=1)[put]
    owner = np.repeat(of, put.sum(axis=1))
    return rings, owner, (a, b, t, free), lines


# ------------------------------------------------------------------ the lattice's own surface
def _patches(tets, cut, lines, values, inside, G, F, on_lines, base):
    """The lattice's surface in the tetrahedra `tets` (cube * 8 + kind), as far as it is inside the
    body. `cut`: which of them the body's surface comes through. `lines`: from _kept. `base`: the first
    free point number. Returns (corner numbers of flat rings, their owners), normals, and the new
    points' names (lowest corner * 8 + direction bits) and G."""
    nx, ny = values.nx, values.ny
    cell, kind = tets // 8, tets % 8
    corner = cell[:, None] + values.to[CORNERS[kind]]
    f = values.flat[corner].astype(float)
    code = ((f > 0) * np.array([1, 2, 4, 8])).sum(axis=1)
    has = np.flatnonzero((code > 0) & (code < 15))
    tets, cut, cell, kind, corner, f, code = (x[has] for x in (tets, cut, cell, kind, corner, f, code))
    count = RING_COUNT[kind, code]
    ends = RING_ENDS[kind, code]  # [tetrahedron, place, 2]
    here = np.arange(len(tets))[:, None]
    low, high = corner[here, ends[:, :, 0]], corner[here, ends[:, :, 1]]
    bits = CORNERS[kind][here, ends[:, :, 0]] ^ CORNERS[kind][here, ends[:, :, 1]]
    fl, fh = f[here, ends[:, :, 0]], f[here, ends[:, :, 1]]
    real = np.arange(4)[None, :] < count[:, None]
    name = np.where(real, low * 8 + bits, -1)
    keys, which = np.unique(name[real], return_inverse=True)
    number = np.full(name.shape, -1, dtype=np.int64)
    number[real] = base + which.reshape(-1)
    where_ = np.zeros((len(keys), 6))
    t = np.zeros(len(keys))
    t[which.reshape(-1)] = (fl[real] / (fl[real] - fh[real]))
    foot, way = keys // 8, keys % 8
    for axis, size in ((0, nx), (1, ny), (2, values.nz)):
        at = [foot % nx, foot // nx % ny, foot // (nx * ny)][axis]
        where_[:, axis] = at + t * (way >> axis & 1)
    for a, b, c in TRIPLES:
        where_[:, c] = where_[:, a] - where_[:, b]
    places = np.concatenate([G, where_])  # (base == len(G))
    steep = _slope(f, kind)
    # 1. whole ones
    whole = np.flatnonzero(~cut & inside.reshape(-1)[cell])
    rings = [(number[whole][real[whole]], np.repeat(whole, count[whole]))]
    # 2. the ones the body's surface comes through: a walk round each, from point to point
    walk = np.flatnonzero(cut)
    if len(walk):
        rings += _walked(walk, tets, count, number, real, RING_SIDE[kind, code], lines, places,
                         keys, low, fl, inside, on_lines, F, steep)
    v = np.concatenate([r[0] for r in rings])
    owner = np.concatenate([r[1] for r in rings])
    loop = np.concatenate([r[2] if len(r) > 2 else r[1] for r in rings])
    return v, owner, loop, steep, keys, where_


def _slope(f, kind):
    """The formula's slope in each tetrahedron (it points to where there is empty space)."""
    out = np.zeros((len(f), 3))
    corners = CORNERS[kind]
    for k in range(3):
        axis = np.log2(corners[:, k + 1] ^ corners[:, k]).astype(np.int64)
        out[np.arange(len(f)), axis] = f[:, k + 1] - f[:, k]
    return out


def _walked(walk, tets, count, number, real, side, lines, places, keys, low, fl, inside, on_lines, F,
            steep):
    line_tet, begin, end, come, go = lines
    place = np.full(len(tets), -1, dtype=np.int64)
    place[walk] = walk
    order = np.argsort(tets, kind="stable")
    spot = np.searchsorted(tets[order], line_tet)
    spot = np.minimum(spot, len(order) - 1)
    mine = order[spot] if len(order) else np.zeros(0, dtype=np.int64)
    if len(line_tet) and (np.any(tets[mine] != line_tet) or np.any(place[mine] < 0)):
        raise Unlucky()
    # what lies on the rim of each: its corners, and the points where lines come in (the walk inside the
    # body stops there: -1) or go out (it starts there: +1)
    owner, spot, what, point = [], [], [], []
    mask = real[walk]
    row, col = np.nonzero(mask)
    owner.append(walk[row]), spot.append(col.astype(float)), what.append(np.zeros(len(row), dtype=int))
    point.append(number[walk[row], col])
    for at, through, sign in ((begin, come, -1), (end, go, 1)):
        some = np.flatnonzero(through >= 0)
        who = mine[some]
        hit = side[who] == through[some][:, None]
        if np.any(hit.sum(axis=1) != 1):
            raise Unlucky()
        col = hit.argmax(axis=1)
        a = places[number[who, col], :3]
        b = places[number[who, (col + 1) % count[who]], :3]
        p = places[at[some], :3]
        far = np.einsum("ij,ij->i", p - a, b - a) / np.einsum("ij,ij->i", b - a, b - a)
        if np.any((far <= -1e-7) | (far >= 1 + 1e-7)):
            raise Unlucky()
        owner.append(who), what.append(np.full(len(who), sign)), point.append(at[some])
        spot.append(col + np.clip(far, 1e-12, 1 - 1e-12))
    owner, spot = np.concatenate(owner), np.concatenate(spot)
    what, point = np.concatenate(what), np.concatenate(point)
    order = np.lexsort((spot, owner))
    owner, what, point = owner[order], what[order], point[order]
    after = _after(owner)
    # is the stretch after each of these inside the body? As the last line said; where no line comes
    # to the rim, as the corner itself is
    n = len(owner)
    said = np.where(what != 0, np.arange(n), -1)
    first = np.flatnonzero(np.r_[True, owner[1:] != owner[:-1]])
    group = np.cumsum(np.r_[0, owner[1:] != owner[:-1]])
    final = np.maximum.reduceat(said, first)
    last = np.maximum.accumulate(np.where(said >= 0, said, -1))
    last = np.where(last >= first[group], last, final[group])
    within = np.where(last >= 0, what[np.maximum(last, 0)] > 0, False)
    lone = np.flatnonzero(final < 0)
    if len(lone):
        who = owner[first[lone]]
        within_lone = _corner_inside(name_low=low[who, 0], positive=fl[who, 0] > 0,
                                     key=keys[number[who, 0] - (len(places) - len(keys))],
                                     inside=inside, on_lines=on_lines, F=F)
        flag = np.zeros(len(first), dtype=bool)
        flag[lone] = within_lone
        within = np.where(final[group] < 0, flag[group], within)
    if np.any(within & (what[after] > 0)) or np.any(~within & (what[after] < 0)):
        raise Unlucky()
    keep = np.flatnonzero(within)
    of = np.concatenate([owner[keep], mine])
    a = np.concatenate([point[keep], begin])
    b = np.concatenate([point[after[keep]], end])
    if not len(of):
        return []
    # the stretches in a row: loops
    size = int(max(a.max(), b.max())) + 1
    start, stop = of * size + a, of * size + b
    order = np.argsort(start, kind="stable")
    start, stop, a, of = start[order], stop[order], a[order], of[order]
    nxt = np.searchsorted(start, stop)
    if np.any(np.diff(start) == 0) or np.any(start[np.minimum(nxt, len(start) - 1)] != stop):
        raise Unlucky()
    leader, jump = np.arange(len(a)), nxt.copy()
    for _ in range(40):
        better = np.minimum(leader, leader[jump])
        jump = jump[jump]
        if np.array_equal(better, leader):
            break
        leader = better
    heads = np.flatnonzero(leader == np.arange(len(a)))
    at, ids, rows = heads.copy(), np.arange(len(heads)), []
    turn = 0
    while len(at):
        rows.append((ids, np.full(len(ids), turn), at))
        at = nxt[at]
        going = at != heads[ids]
        at, ids, turn = at[going], ids[going], turn + 1
    ids, turns, at = (np.concatenate([r[k] for r in rows]) for k in range(3))
    order = np.lexsort((turns, ids))
    ids, at = ids[order], at[order]
    return [(a[at], of[at], ids + len(tets))]


def _corner_inside(name_low, positive, key, inside, on_lines, F):
    """Whether points on the grid's lines are inside the body: as the line's lower end is, but for each
    time the body's surface comes through the line before the point (there the formula still has the
    sign it has at that end)."""
    names, sign = on_lines
    within = inside.reshape(-1)[name_low].copy()
    order = np.argsort(names, kind="stable")
    names, sign = names[order], sign[order]
    for want in (True, False):
        some = names[sign == want]
        times = np.searchsorted(some, key, side="right") - np.searchsorted(some, key, side="left")
        within ^= (positive == want) & (times % 2 == 1)
    return within


def lines_of(G):
    """(names, which points): the points of the body's surface on the grid's lines (along x, y, z and
    the diagonals the tetrahedra have)."""
    whole = G == np.round(G)
    move = ~whole[:, :3]
    count = move.sum(axis=1)
    on = (count == 1) | ((count == 3) & whole[:, XY] & whole[:, YZ])
    for family, (a, b) in PAIR.items():
        on |= (count == 2) & move[:, a] & move[:, b] & whole[:, family]
    which = np.flatnonzero(on)
    return which, np.floor(G[which, :3]).astype(np.int64), (move[which] * np.array([1, 2, 4])).sum(axis=1)


# ------------------------------------------------------------------ triangles
def triangles(v, of, places, normal):
    """Triangles of flat rings: `normal` for each ring's number (as `of` has it)."""
    if not len(v):
        return np.zeros((0, 3), dtype=np.int64)
    first = np.flatnonzero(np.r_[True, of[1:] != of[:-1]])
    count = np.diff(np.r_[first, len(v)])
    out = []
    for n in np.unique(count):
        rows = first[count == n]
        ring = v[rows[:, None] + np.arange(n)]
        if n == 3:
            out.append(ring)
            continue
        if n > 12:
            for k, row in enumerate(ring):
                out.append(_ears(row, places, normal[of[rows[k]]]))
            continue
        p = places[ring]
        way = normal[of[rows]]
        way = way / np.maximum(np.linalg.norm(way, axis=1), 1e-300)[:, None]
        best, choice = np.full(len(ring), -np.inf), np.zeros(len(ring), dtype=np.int64)
        for k in range(n):  # (a fan from each corner: the one whose thinnest triangle is the best)
            q = np.roll(p, -k, axis=1)
            area = np.einsum(
                "ijk,ik->ij", np.cross(q[:, 1:-1] - q[:, :1], q[:, 2:] - q[:, :1]), way).min(axis=1)
            better = area > best * (1 + 1e-9)
            best, choice = np.where(better, area, best), np.where(better, k, choice)
        ring = ring[np.arange(len(ring))[:, None], (choice[:, None] + np.arange(n)) % n]
        fan = best > 1e-12
        for k in range(1, n - 1):
            out.append(ring[fan][:, (0, k, k + 1)])
        for k in np.flatnonzero(~fan):
            out.append(_ears(ring[k], places, way[k]))
    return np.concatenate(out)


def _ears(ring, places, way):
    """A flat ring that is not convex, one ear after the other: always the best one."""
    ring = [int(x) for x in ring]
    axis = int(np.abs(way).argmax())  # (seen along the axis it faces most)
    one, two = ((1, 2), (2, 0), (0, 1))[axis] if way[axis] > 0 else ((2, 1), (0, 2), (1, 0))[axis]
    x = {i: float(places[i][one]) for i in ring}
    y = {i: float(places[i][two]) for i in ring}
    out = []

    def twice(a, b, c):
        return (x[b] - x[a]) * (y[c] - y[a]) - (y[b] - y[a]) * (x[c] - x[a])

    def far(a, b):
        return (x[a] - x[b]) ** 2 + (y[a] - y[b]) ** 2

    while len(ring) > 3:
        best = None
        for k in range(len(ring)):
            a, b, c = ring[k - 1], ring[k], ring[(k + 1) % len(ring)]
            area = twice(a, b, c)
            score = area / max(far(a, b), far(b, c), far(c, a), 1e-300)
            if best is not None and score <= best[0]:
                continue
            if any(
                twice(a, b, q) >= 0 and twice(b, c, q) >= 0 and twice(c, a, q) >= 0
                for q in ring if q not in (a, b, c)
            ):
                continue
            best = (score, k)
        if best is None:
            raise Unlucky()
        k = best[1]
        out.append((ring[k - 1], ring[k], ring[(k + 1) % len(ring)]))
        del ring[k]
    out.append(tuple(ring))
    return np.array(out, dtype=np.int64)


def _single(v, owner, loop, places, normal):
    """Several loops in one tetrahedron: loops that run the other way are holes, taken into the ring
    round them by a cut there and back."""
    if not len(v):
        return v, owner, loop
    first = np.flatnonzero(np.r_[True, loop[1:] != loop[:-1]])
    who = owner[first]
    names, many = np.unique(who, return_counts=True)
    several = names[many > 1]
    if not len(several):
        return v, owner, loop
    p = places[v]
    base = p[first][np.cumsum(np.r_[0, loop[1:] != loop[:-1]])]
    after = _after(loop)
    push = np.cross(p - base, p[after] - base)
    area = np.add.reduceat(np.einsum("ij,ij->i", push, normal[owner]), first)
    if np.all(area > 0):
        return v, owner, loop
    rings, stop = {}, np.r_[first[1:], len(v)]
    for k in np.flatnonzero(np.isin(who, several)):
        rings.setdefault(int(who[k]), []).append((float(area[k]), v[first[k] : stop[k]].tolist(), k))
    drop = np.zeros(len(first), dtype=bool)
    more_v, more_loop, more_owner = [], [], []
    name = int(loop.max()) + 1
    for tet, found in rings.items():
        holes = [r for r in found if r[0] <= 0]
        if not holes:
            continue
        solid = [r for r in found if r[0] > 0]
        if len(solid) != 1:
            raise Unlucky()
        ring = _with_holes(solid[0][1], [h[1] for h in holes], places, normal[tet])
        for r in found:
            drop[r[2]] = True
        more_v += ring
        more_loop += [name] * len(ring)
        more_owner += [tet] * len(ring)
        name += 1
    keep = ~np.repeat(drop, stop - first)
    return (np.concatenate([v[keep], np.array(more_v, dtype=np.int64)]),
            np.concatenate([owner[keep], np.array(more_owner, dtype=np.int64)]),
            np.concatenate([loop[keep], np.array(more_loop, dtype=np.int64)]))


def _with_holes(ring, holes, places, way):
    def side(a, b, c):
        return float(np.dot(np.cross(places[b] - places[a], places[c] - places[a]), way))

    def meet(a, b, c, d):
        if len({a, b, c, d}) < 4:
            return False
        return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0

    holes = [list(h) for h in holes]
    while holes:
        best = None
        for n, hole in enumerate(holes):
            for j, q in enumerate(hole):
                for i, p in enumerate(ring):
                    far = float(np.sum((places[p] - places[q]) ** 2))
                    if best is not None and far >= best[0]:
                        continue
                    if any(meet(p, q, r[k - 1], r[k]) for r in [ring] + holes for k in range(len(r))):
                        continue
                    best = (far, i, n, j)
        if best is None:
            raise Unlucky()
        _far, i, n, j = best
        hole = holes.pop(n)
        ring = ring[: i + 1] + hole[j:] + hole[: j + 1] + ring[i:]
    return ring


# ------------------------------------------------------------------ the cubes inside
class _Named(Marcher):
    """Marching cubes in some cubes only, whose points have names (lowest grid point * 8 + direction)."""

    def __init__(self, nx, ny):
        super().__init__(nx, ny)
        self.names = []

    def _new(self, which, at, fraction, axis, k):
        super()._new(which, at, fraction, axis, k)
        self.names.append((at + k * self.nx * self.ny) * 8 + (1 << axis))


def _cubes(values, wanted):
    """The surface in the cubes `wanted` [k, j, i]: (G, names, faces) with the empty space inside."""
    nx, ny, nz = values.nx, values.ny, values.nz
    m = _Named(nx, ny)
    # (only the grid's points these cubes have: elsewhere nothing, so that no points are made there)
    used = np.zeros((nz, ny, nx), dtype=bool)
    for dz in (0, 1):
        for dy in (0, 1):
            for dx in (0, 1):
                used[dz : nz - 1 + dz, dy : ny - 1 + dy, dx : nx - 1 + dx] |= wanted
    for k in range(nz):
        m.wanted = wanted[k - 1] if k else None
        m.layer(np.where(used[k], values.f[k], np.float32(-1.0)))
    points, faces = m.result()
    names = np.concatenate(m.names) if m.names else np.zeros(0, dtype=np.int64)
    keep = np.zeros(len(points), dtype=bool)
    keep[faces] = True
    number = np.cumsum(keep) - 1
    return points[keep], names[keep], number[faces]


def _grown(values, through):
    """The cubes to do by tetrahedra: those the body's surface comes through, their neighbours (so that
    where the two methods meet, none of the points between them is on the body: _straight), and, where a
    side shared with another cube can be read in two ways and the two methods read it differently, that
    cube too (the two empty corners across the diagonal that the tetrahedra have: they join them)."""
    more = values.f > 0
    cut = through.copy()
    for axis in range(3):
        lower, upper = [slice(None)] * 3, [slice(None)] * 3
        lower[axis], upper[axis] = slice(0, -1), slice(1, None)
        cut[tuple(lower)] |= through[tuple(upper)]
        cut[tuple(upper)] |= through[tuple(lower)]
    while True:
        add = np.zeros_like(cut)
        for axis in range(3):
            # the four corners of each cube's lower side across this axis
            a, b = [x for x in (2, 1, 0) if x != axis]  # (array axes: 0 is z)

            def corner(da, db):
                cutout = [slice(None)] * 3
                cutout[a] = slice(da, more.shape[a] - 1 + da)
                cutout[b] = slice(db, more.shape[b] - 1 + db)
                return more[tuple(cutout)]

            twice = corner(0, 0) & corner(1, 1) & ~corner(1, 0) & ~corner(0, 1)
            inner = [slice(None)] * 3
            inner[axis] = slice(1, more.shape[axis] - 1)
            twice = twice[tuple(inner)]  # (the sides between two cubes)
            lower, upper = [slice(None)] * 3, [slice(None)] * 3
            lower[axis], upper[axis] = slice(0, -1), slice(1, None)
            one, other = cut[tuple(lower)], cut[tuple(upper)]
            differ = twice & (one != other)
            add[tuple(lower)] |= differ & other
            add[tuple(upper)] |= differ & one
        if not add.any():
            return cut
        cut |= add


def _joined(faces, sides):
    """The triangles of the cubes, with the points on the diagonals of the sides they share with a cube
    done by tetrahedra taken in. `sides`: (one point, the other, the point between) of each such side."""
    a, b, between = sides
    if not len(a) or not len(faces):
        return faces
    size = int(max(faces.max(), a.max(), b.max(), between.max())) + 1
    names = _names(a, b, size)
    order = np.argsort(names)
    names, between = names[order], between[order]
    seam = np.zeros(size, dtype=bool)
    seam[a] = seam[b] = True
    some = seam[faces].sum(axis=1) >= 2
    done, work = [faces[~some]], faces[some]
    for _ in range(4):
        found = np.zeros((len(work), 3), dtype=bool)
        middle = np.zeros((len(work), 3), dtype=np.int64)
        for k in range(3):
            name = _names(work[:, k], work[:, (k + 1) % 3], size)
            at = np.minimum(np.searchsorted(names, name), len(names) - 1)
            found[:, k] = names[at] == name
            middle[:, k] = between[at]
        hit = found.any(axis=1)
        done.append(work[~hit])
        if not hit.any():
            break
        work, middle, k = work[hit], middle[hit], found[hit].argmax(axis=1)
        row = np.arange(len(work))
        p, q, r, m = work[row, k], work[row, (k + 1) % 3], work[row, (k + 2) % 3], middle[row, k]
        work = np.concatenate([np.stack([p, m, r], axis=1), np.stack([m, q, r], axis=1)])
    else:
        done.append(work)
    return np.concatenate(done)


def _straight(places, one, last, middle):
    """The points on the diagonals of the shared sides, put where the marching cubes' straight line
    between the two others crosses the diagonal: so the triangles on their side stay as they are."""
    a, b, m = places[one, :3], places[last, :3], places[middle, :3]
    foot = np.floor(np.minimum(np.minimum(a, b), m) + 1e-12)
    a, b, d = a - foot, b - foot, m - foot
    d = np.where(d > 1e-9, 1.0, 0.0)  # (the diagonal: 1 along two of x, y, z)
    first, second = d.argmax(axis=1), 2 - d[:, ::-1].argmax(axis=1)
    row = np.arange(len(a))
    # where first = second on the line from a to b
    ga, gb = a[row, first] - a[row, second], b[row, first] - b[row, second]
    t = ga / (ga - gb)
    along = a[row, first] + (b[row, first] - a[row, first]) * t
    places[middle, :3] = foot + d * along[:, None]


def _seams(values, tets, cubes):
    """The sides between a cube done by tetrahedra and one done by marching cubes that the surface comes
    through along their diagonal: names of (one point, the other, the one on the diagonal)."""
    more = values.f > 0
    nx, ny = values.nx, values.ny
    out = []
    for axis in range(3):
        lower, upper = [slice(None)] * 3, [slice(None)] * 3
        lower[axis], upper[axis] = slice(0, -1), slice(1, None)
        seam = (tets[tuple(lower)] & cubes[tuple(upper)]) | (cubes[tuple(lower)] & tets[tuple(upper)])
        k, j, i = np.nonzero(seam)
        at = [k, j, i]
        at[axis] = at[axis] + 1
        foot = at[2] + nx * (at[1] + ny * at[0])
        ways = [w for w, x in ((1, 2), (2, 1), (4, 0)) if x != axis]  # (direction bits in this side)
        to = values.to
        flat = more.reshape(-1)
        c00, c10 = flat[foot], flat[foot + to[ways[0]]]
        c01, c11 = flat[foot + to[ways[1]]], flat[foot + to[ways[0] + ways[1]]]
        some = c00 != c11
        foot, c00, c10, c01, c11 = (x[some] for x in (foot, c00, c10, c01, c11))
        # the four edges of the side, two of which the surface comes through
        edges = [(c00 != c10, foot * 8 + ways[0]), (c00 != c01, foot * 8 + ways[1]),
                 (c10 != c11, (foot + to[ways[0]]) * 8 + ways[1]),
                 (c01 != c11, (foot + to[ways[1]]) * 8 + ways[0])]
        # (two of the four, as c00 and c11 are not the same)
        picks = np.stack([e[0] for e in edges], axis=1)
        names = np.stack([e[1] for e in edges], axis=1)
        order = np.argsort(~picks, axis=1, kind="stable")[:, :2]
        row = np.arange(len(foot))
        one, last = names[row, order[:, 0]], names[row, order[:, 1]]
        out.append((one, last, foot * 8 + ways[0] + ways[1]))
    return tuple(np.concatenate([o[k] for o in out]) for k in range(3))


# ------------------------------------------------------------------ all of it
SHORT = 0.003  # of a grid step: shorter edges go


def cut(points, faces, grid, spaces, inside, progress=None):
    """The body less the empty spaces: a Result. `spaces`: for each kind of empty space its formula on
    the grid's points [k, j, i] in grid steps, more than 0 where it is empty (also outside the body, one
    cube round it at least); `inside`: which of these points are inside the body."""
    def say(part):
        if progress is not None:
            progress(part)

    say(0.2)
    body = Pieces(points, faces, grid.start, grid.step)
    say(0.25)
    nx, ny, nz = grid.n
    low = body.strip[:, :3]
    if np.any(low < 0) or np.any(low >= np.array([nx, ny, nz]) - 1):
        raise ValueError("the grid does not go round the body")  # no-tr
    cell = low[:, 0] + nx * (low[:, 1].astype(np.int64) + ny * low[:, 2].astype(np.int64))
    ahead = [body.strip[:, f] == body.strip[:, a] - body.strip[:, b] for f, (a, b) in
             ((XY, (X, Y)), (YZ, (Y, Z)), (XZ, (X, Z)))]
    kind = ahead[0].astype(np.int64) | ahead[1].astype(np.int64) << 1 | ahead[2].astype(np.int64) << 2
    if np.any(~np.isin(kind, KIND_LIST)):
        raise Unlucky()
    tet = cell * 8 + kind
    through = np.zeros((nz - 1, ny - 1, nx - 1), dtype=bool)
    through[low[:, 2], low[:, 1], low[:, 0]] = True
    values = [Values(f) for f in spaces]
    G, free = body.G, body.free
    F = [x.at(G) for x in values]
    on, foot, way = lines_of(G)
    line_names = (foot[:, 0] + nx * (foot[:, 1] + ny * foot[:, 2])) * 8 + way
    line_signs = [f[on] > 0 for f in F]
    v, of = body.v, body.of
    normals = _normals(points, faces)
    cut_tets = np.unique(tet)
    hit = np.zeros(len(faces), dtype=bool)  # the body's faces an empty space comes to
    for f in F:
        hit[body.face[of[f[v] > 0]]] = True
    whole_faces = _uncut(v, of, body, np.asarray(faces, dtype=np.int64), ~hit)
    empty = []
    for i in range(len(spaces)):
        say(0.3)
        v, of, (a, b, t, new), lines = _kept(v, of, F, i, G, tet, body.strip, kind, body.face)
        G = np.concatenate([G, G[a] + (G[b] - G[a]) * t[:, None]])
        free = np.concatenate([free, new])
        F = [np.concatenate([f, f[a] + (f[b] - f[a]) * t]) for f in F]
        empty.append(lines)
    some = hit[body.face[of]]
    out = [triangles(v[some], of[some], G[:, :3], normals[body.face]), whole_faces]
    whole = []
    where_ = [G]
    total = len(G)
    for i, x in enumerate(values):
        done = 0.35 + 0.35 * i / len(values)
        say(done)
        tets = _grown(x, through)
        k, j, h = np.nonzero(tets)
        cubes = h + nx * (j + ny * k)
        all_tets = (cubes[:, None] * 8 + np.array(KIND_LIST)).reshape(-1)
        is_cut = np.isin(all_tets, cut_tets)
        # (points of this space's surface are numbered after all the others)
        base = total
        seen = G if base == len(G) else np.concatenate(where_)
        ring, owner, loop, slope, names, places = _patches(
            all_tets, is_cut, empty[i], x, inside, seen, F, (line_names, line_signs[i]), base)
        say(done + 0.12 / len(values))
        everywhere = np.concatenate([seen, places])[:, :3]
        order = np.argsort(loop, kind="stable")
        ring, owner, loop = _single(ring[order], owner[order], loop[order], everywhere, slope)
        order = np.argsort(loop, kind="stable")
        ring, owner, loop = ring[order], owner[order], loop[order]
        by_loop = _renumber(loop)
        say(done + 0.2 / len(values))
        first = np.flatnonzero(np.r_[True, loop[1:] != loop[:-1]]) if len(loop) else loop
        # the cubes inside
        rest = ~tets & inside[:-1, :-1, :-1]
        one, last, middle = (_place_of(names, n) for n in _seams(x, tets, rest))
        _straight(places, one, last, middle)
        everywhere[base:] = places[:, :3]
        out.append(triangles(ring, by_loop, everywhere, slope[owner[first]]))
        where_.append(places)
        total += len(places)
        say(done + 0.27 / len(values))
        q, q_names, f = _cubes(x, rest)
        number = total + np.arange(len(q))
        at = np.minimum(np.searchsorted(names, q_names), max(len(names) - 1, 0))
        if len(names) and len(q):
            same = names[at] == q_names
            number[same] = base + at[same]
        f = number[f]
        f = _joined(f, (base + one, base + last, base + middle))
        whole.append(f[:, ::-1])
        far = np.zeros((len(q), 6))
        far[:, :3] = q
        where_.append(far)
        total += len(q)
    everywhere = np.concatenate([w[:, :3] for w in where_])
    result = grid.start + grid.step * everywhere
    result[: len(points)] = points
    liberty = np.full(total, 3, dtype=np.int8)
    liberty[: len(free)] = free
    # (all of the pieces and the tetrahedra; what the marching cubes made)
    faces = np.concatenate(out)
    return Result(result, faces, np.concatenate(whole), liberty, grid.step)


class Result:
    """`points`; `faces`: those where the body was cut; `rest`: those of the marching cubes; `free`: for
    each point 0: a corner of the body, 1: on an edge of it, 2: on a face, 3: inside."""

    def __init__(self, points, faces, rest, free, step):
        self.points, self.faces, self.rest, self.free, self.step = points, faces, rest, free, step

    def tidy(self, progress=None):
        """Without the shortest edges, which are only where the body was cut."""
        locked = np.zeros(len(self.points), dtype=bool)
        locked[self.rest] = True
        least = 16 * 1.2e-7 * float(np.abs(self.points).max())  # (what a file cannot keep apart)
        small = max(SHORT * self.step, least)
        self.faces = tidied(self.points, self.faces, self.free, small, self.step, locked, progress)
        if progress is not None:
            progress(0.95)
        faces, flat = without_flat(self.points, np.concatenate([self.faces, self.rest]), len(self.faces), least)
        self.faces, self.rest = faces[: len(self.faces)], faces[len(self.faces) :]
        self._look_over(small, flat)
        if progress is not None:
            progress(0.98)

    def _look_over(self, small, flat):
        """Raises Unlucky when, as a file keeps the points (with 7 digits), two of them are in one place,
        or triangles cross where short edges had to stay or triangles were `flat` (their points)."""
        kept = self.points.astype(np.float32)
        used = np.zeros(len(kept), dtype=bool)
        used[self.faces] = True
        places, new = kept[used], self.free[used] > 0  # (what the body itself has twice may stay)
        order = np.lexsort(places.T)
        same = (places[order[1:]] == places[order[:-1]]).all(axis=1)
        if np.any(same & (new[order[1:]] | new[order[:-1]])):
            raise Unlucky()
        kept = kept.astype(float)
        a, b = self.faces.reshape(-1), self.faces[:, (1, 2, 0)].reshape(-1)
        gap = kept[a] - kept[b]
        short = np.flatnonzero(np.einsum("ij,ij->i", gap, gap) < small * small)
        look = np.unique(np.concatenate([a[short], flat]))
        if len(look) and len(_crossing(kept, np.concatenate([self.faces, self.rest]), look, self.step)):
            raise Unlucky()

    def mesh(self):
        """(points, faces), without the points no face has."""
        faces = np.concatenate([self.faces, self.rest])
        keep = np.zeros(len(self.points), dtype=bool)
        keep[faces] = True
        number = np.cumsum(keep) - 1
        return self.points[keep], number[faces]


def _place_of(names, wanted):
    if not len(wanted):
        return np.zeros(0, dtype=np.int64)
    at = np.minimum(np.searchsorted(names, wanted), len(names) - 1)
    if np.any(names[at] != wanted):
        raise Unlucky()
    return at


def _normals(points, faces):
    t = np.asarray(points, dtype=float)[np.asarray(faces)]
    return np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])


# ------------------------------------------------------------------ no triangles too small to matter
def tidied(points, faces, free, small, step, locked, progress=None):
    """The same without edges shorter than `small`: one end is moved onto the other, the freer one (a
    corner of the body stays, a point on its edge goes along it), where the surface stays a surface and
    no triangle turns over or comes to cross another one (`step`: about as long as the triangles are).
    `locked`: points that must stay. Small means small: a thousandth of a millimetre or two."""
    kept = np.asarray(points, dtype=np.float32).astype(float)  # (as a mesh keeps them)
    faces = np.asarray(faces, dtype=np.int64)
    refused = np.zeros(0, dtype=np.int64)
    for turn in range(8):
        found, to, merged = _merged(points, faces, free, small, locked, refused, progress)
        if progress is not None:
            progress(0.85 + 0.015 * turn)
        if not len(merged[0]):
            return found
        wrong = _crossing(kept, found, np.unique(to[merged[1]]), step)
        if not len(wrong):
            return found
        # (what was moved into the corners of triangles that cross: not these, then)
        names, ends = merged
        undo = np.isin(to[ends], wrong)
        if not undo.any():
            return found
        refused = np.concatenate([refused, names[undo]])
    return found


def without_flat(points, faces, some, small):
    """(faces, the points of those that were or are flat): triangles with a corner nearly on the side
    across from it (nearer than `small`), which have no short edge, are taken away: that side goes, and the
    corner is joined with the one on its other side. `some`: only the first so many faces are looked at."""
    kept = np.asarray(points, dtype=np.float32).astype(float)
    faces = np.array(faces, dtype=np.int64)
    look, seen = np.arange(some), []
    for _turn in range(8):
        high = _way(*(kept[faces[look, k]] for k in range(3)))[1]
        flat = look[high < small]
        if not len(flat):
            break
        seen.append(faces[flat].reshape(-1))
        mark = np.zeros(len(kept), dtype=bool)
        mark[faces[flat]] = True
        near = np.flatnonzero(mark[faces].any(axis=1))
        look = _turned(kept, faces, flat[np.argsort(high[high < small], kind="stable")], near)
        if not len(look):
            break
    return faces, np.unique(np.concatenate(seen)) if seen else np.zeros(0, dtype=np.int64)


def _turned(points, faces, flat, near):
    """Turns the longest side of each of the `flat` faces, in place, where that makes them higher and
    nothing turns over; the numbers of the faces that changed. `near`: the faces round them."""
    sides = {}
    for number, (a, b, c) in zip(near.tolist(), faces[near].tolist()):
        sides[a, b] = sides[b, c] = sides[c, a] = number
    changed = set()
    for number in flat.tolist():
        three = faces[number]
        long = [float(((points[three[k]] - points[three[(k + 1) % 3]]) ** 2).sum()) for k in range(3)]
        k = long.index(max(long))
        u, v, c = (int(three[(k + i) % 3]) for i in range(3))
        other = sides.get((v, u))
        if other is None or number in changed or other in changed:
            continue
        d = int(faces[other].sum()) - u - v
        if d == c or (c, d) in sides or (d, c) in sides:
            continue
        old, low = _way(*points[np.array([(u, v), (v, u), (c, d)])])
        new, high = _way(*points[np.array([(u, d), (d, v), (c, c)])])
        if high.min() > low.min() and (new @ old[1]).min() > 0.5:
            faces[number], faces[other] = (u, d, c), (d, v, c)
            changed.update((number, other))
            sides[c, d] = sides[d, c] = number  # (none is made twice)
    return np.array(sorted(changed), dtype=np.int64)


NEAR = 8.0  # times `small`: the edges longer than that are not looked at again and again (_merged)


def _merged(points, faces, free, small, locked, refused, progress=None):
    """One round of `tidied`: (faces, where each point went, (names of the edges, their moved ends)). Only
    the triangles at points with a short edge are worked on: they are few, and there are many turns."""
    size = len(points)
    a, b = faces.reshape(-1), faces[:, (1, 2, 0)].reshape(-1)
    gap = points[a] - points[b]
    close = np.einsum("ij,ij->i", gap, gap) < (NEAR * small) ** 2
    mine = np.zeros(size, dtype=bool)
    mine[a[close]] = mine[b[close]] = True
    some = mine[faces].any(axis=1)
    used = np.unique(faces[some])
    number = np.full(size, -1, dtype=np.int64)
    number[used] = np.arange(len(used))
    one, other = number[refused // size], number[refused % size]
    there = (one >= 0) & (other >= 0)
    found, to, (names, ends) = _merged_here(
        points[used], number[faces[some]], free[used], small, locked[used], mine[used],
        _names(one[there], other[there], len(used)), progress)
    final = np.arange(size)
    final[used] = used[to]
    names = _names(used[names // len(used)], used[names % len(used)], size) if len(names) else names
    return np.concatenate([faces[~some], used[found]]), final, (names, used[ends])


def _merged_here(points, faces, free, small, locked, mine, refused, progress=None):
    """`mine`: the points all of whose triangles are here."""
    size = len(points)
    faces = faces.copy()
    final = np.arange(size)
    done, ends = [], []
    now, turn, moved = refused, 0, False
    while True:
        if progress is not None:
            progress(0.75)
        a, b = faces.reshape(-1), faces[:, (1, 2, 0)].reshape(-1)
        gap = points[a] - points[b]
        short = np.flatnonzero((np.einsum("ij,ij->i", gap, gap) < small * small) & (a < b))
        names = np.unique(_names(a[short], b[short], size))
        if len(now):
            names = names[~np.isin(names, now)]
        a, b = names // size, names % size
        ok = ~(locked[a] & locked[b]) & mine[a] & mine[b]
        names, a, b = names[ok], a[ok], b[ok]
        if not len(names):
            # (what could not be done may be possible now, or the other way round)
            if turn == 5 or turn and not moved:
                break
            now, turn, moved = refused, turn + 1, False
            continue
        swap = free[a] > free[b] if turn % 2 else free[a] >= free[b]
        swap = np.where(locked[a], False, np.where(locked[b], True, swap))
        go, stay = np.where(swap, a, b), np.where(swap, b, a)
        gap = points[a] - points[b]
        rank = np.empty(len(names), dtype=np.int64)
        rank[np.argsort(np.einsum("ij,ij->i", gap, gap), kind="stable")] = np.arange(len(names))
        # as many as do not touch each other
        far = len(names)
        best = np.full(size, far, dtype=np.int64)
        np.minimum.at(best, go, rank)
        np.minimum.at(best, stay, rank)
        near = np.flatnonzero((best[faces] < far).any(axis=1))
        star = faces[near]
        least = best[star].min(axis=1)
        around = np.full(size, far, dtype=np.int64)
        for k in range(3):
            np.minimum.at(around, star[:, k], least)
        take = np.flatnonzero((around[go] == rank) & (around[stay] == rank))
        go, stay, names = go[take], stay[take], names[take]
        # no more than the two triangles at the edge may close, and none may turn over
        mark, mark2 = np.full(size, -1, dtype=np.int64), np.full(size, -1, dtype=np.int64)
        mark[go] = mark2[stay] = np.arange(len(go))
        bad = _shared(star, mark, mark2, len(go), size) != 2
        for k in range(3):
            some = np.flatnonzero(mark[star[:, k]] >= 0)
            which = mark[star[some, k]]
            p, q, r = star[some, k], star[some, (k + 1) % 3], star[some, (k + 2) % 3]
            other = (q != stay[which]) & (r != stay[which])
            p, q, r, which = p[other], q[other], r[other], which[other]
            old, high = _way(points[p], points[q], points[r])
            new, higher = _way(points[stay[which]], points[q], points[r])
            turned = np.einsum("ij,ij->i", old, new) <= 0.5
            np.logical_or.at(bad, which, turned | ((higher < 0.1 * small) & (higher < high)))
        now = np.concatenate([now, names[bad]])
        go, stay, names = go[~bad], stay[~bad], names[~bad]
        if len(go):
            to = np.arange(size)
            to[go] = stay
            final = to[final]
            star = to[star]
            gone = (star[:, 0] == star[:, 1]) | (star[:, 1] == star[:, 2]) | (star[:, 2] == star[:, 0])
            faces[near] = star
            keep = np.ones(len(faces), dtype=bool)
            keep[near[gone]] = False
            faces = faces[keep]
            done.append(names), ends.append(go)
            moved = True
    none = np.zeros(0, dtype=np.int64)
    merged = (np.concatenate(done), np.concatenate(ends)) if done else (none, none)
    return _without_doubles(faces, size), final, merged


def crossing_corners(points, faces):
    """The corners of all triangles that cross another one."""
    kept = np.asarray(points, dtype=np.float32).astype(float)
    faces = np.asarray(faces, dtype=np.int64)
    return _crossing(kept, faces, np.unique(faces), float(np.ptp(kept, axis=0).max()) / 60.0)


def _crossing(points, faces, changed, step):
    """The corners of triangles that cross another one, of those round the points `changed`."""
    from .mesh_boolean_core import _box_pairs

    mark = np.zeros(len(points), dtype=bool)
    mark[changed] = True
    mine = np.flatnonzero(mark[faces].any(axis=1))
    # (only what is near them: by the blocks of space they are in)
    low = points[faces[:, 0]].min(axis=0) - 2 * step
    block = 3.0 * step
    size = np.floor((points[faces[:, 0]].max(axis=0) - low) / block).astype(np.int64) + 3
    hot = np.zeros(size + 2, dtype=bool)
    at = np.floor((points[changed] - low) / block).astype(np.int64) + 1
    for shift in np.ndindex(3, 3, 3):
        spot = np.clip(at + np.array(shift) - 1, 0, size + 1)
        hot[tuple(spot.T)] = True
    at = np.clip(np.floor((points[faces[:, 0]] - low) / block).astype(np.int64) + 1, 0, size + 1)
    near = np.flatnonzero(hot[tuple(at.T)])
    look = faces[near]
    t = points[look]
    where_ = np.zeros(len(faces), dtype=np.int64)
    where_[near] = np.arange(len(near))
    one, other = _box_pairs(t.min(axis=1), t.max(axis=1), np.unique(where_[mine]), np.arange(len(near)),
                            False)
    keep = one != other
    one, other = one[keep], other[keep]
    out = [np.zeros(0, dtype=np.int64)]
    for k in range(0, len(one), 1 << 19):
        i, j = one[k : k + (1 << 19)], other[k : k + (1 << 19)]
        bad = _cross(points, look[i], look[j]) | _cross(points, look[j], look[i])
        bad |= _folded(points, look[i], look[j])
        out += [look[i[bad]].reshape(-1), look[j[bad]].reshape(-1)]
    return np.unique(np.concatenate(out))


def _cross(points, f, g):
    """Whether an edge of triangle f goes through triangle g, row by row (edges at a corner both have do
    not count)."""
    a, b, c = (points[g[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    high = [np.einsum("ij,ij->i", points[f[:, k]] - a, n) for k in range(3)]
    held = [(f[:, k][:, None] == g).any(axis=1) for k in range(3)]
    out = np.zeros(len(f), dtype=bool)
    for k in range(3):
        m = (k + 1) % 3
        some = np.flatnonzero(~held[k] & ~held[m] & (high[k] * high[m] < 0))
        if not len(some):
            continue
        p, q = points[f[some, k]], points[f[some, m]]
        t = high[k][some] / (high[k][some] - high[m][some])
        x = p + (q - p) * t[:, None]
        within = np.ones(len(some), dtype=bool)
        for u, w in ((a, b), (b, c), (c, a)):
            within &= np.einsum("ij,ij->i", np.cross(w[some] - u[some], x - u[some]), n[some]) >= 0
        out[some] |= within
    return out


def _folded(points, f, g):
    """Whether triangles f and g have a side in common and lie flat on each other, row by row."""
    out = np.zeros(len(f), dtype=bool)
    some = np.flatnonzero((f[:, :, None] == g[:, None, :]).sum(axis=(1, 2)) == 2)
    f, g = f[some], g[some]
    one = _way(points[f[:, 0]], points[f[:, 1]], points[f[:, 2]])[0]
    other = _way(points[g[:, 0]], points[g[:, 1]], points[g[:, 2]])[0]
    out[some] = np.einsum("ij,ij->i", one, other) < -0.9999
    return out


def _way(a, b, c):
    """The direction triangles face (length 1), and how high they are over their longest side."""
    n = np.cross(b - a, c - a)
    twice = np.linalg.norm(n, axis=1)
    long = np.sqrt(np.maximum(np.maximum(((b - a) ** 2).sum(axis=1), ((c - b) ** 2).sum(axis=1)),
                              ((a - c) ** 2).sum(axis=1)))
    return n / np.maximum(twice, 1e-300)[:, None], twice / np.maximum(long, 1e-300)


def _without_doubles(faces, size):
    """Two triangles on the same three points, back to back, hold nothing: both go."""
    three = np.sort(faces, axis=1)
    order = np.lexsort((three[:, 2], three[:, 1], three[:, 0]))
    three = three[order]
    same = np.flatnonzero((three[1:] == three[:-1]).all(axis=1))
    if not len(same):
        return faces
    keep = np.ones(len(faces), dtype=bool)
    last = -1
    for k in same.tolist():
        if k > last:
            keep[order[k]] = keep[order[k + 1]] = False
            last = k + 1
    return faces[keep]


def _shared(star, mark, mark2, many, size):
    """How many points are neighbours of both ends of each edge."""
    pairs = []
    for m in (mark, mark2):
        rows = []
        for k in range(3):
            some = np.flatnonzero(m[star[:, k]] >= 0)
            which = m[star[some, k]]
            for other in (1, 2):
                rows.append(which * size + star[some, (k + other) % 3])
        pairs.append(np.unique(np.concatenate(rows)))
    both = pairs[0][np.isin(pairs[0], pairs[1], assume_unique=True)]
    return np.bincount(both // size, minlength=many)
