# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the cage's surface as few, large cubic B-spline patches (no Qt, no FreeCAD: numpy only).

Where four faces meet at every point the smooth surface IS a bicubic B-spline surface (E. Catmull
and J. Clark, "Recursively generated B-spline surfaces on arbitrary topological meshes", 1978), so
a whole rectangle of the cage's faces becomes one patch. Beside a star point (three, five or more
edges) it is an endless row of smaller and smaller B-spline rings, each half as wide as the one
before (J. Stam, "Exact evaluation of Catmull-Clark subdivision surfaces", SIGGRAPH 1998). Those
rings fit one patch too, when its knots halve towards the star point: ..., 1/4, 1/2, 1. That patch
follows the surface exactly except in the last corner cell, 2^-LEVELS of a face wide, where the
only number left free is the corner's own pole: the star point's place on the surface.

So: no extra patches round star points, no fitting; neighbours share their edge curve number for
number. (Peters' PCCM and Loop and Schaefer's bicubic patches were the two other ways: both leave
the surface by about a hundredth of a face and need a patch for each face of the refined cage.)

Each pole is read off the surface by blossoming (L. Ramshaw, 1987): the pole for the knots a, b, c
is the cubic's polar form at (a, b, c)."""

import numpy as np

from . import form_cage as fc
from . import form_subdiv as fs

LEVELS = 8  # how often the knots halve towards a star point
FLAT = 1e-9  # of the body's size: control points this near one plane make a real plane


class Quads:
    """What touches what in a cage of four-cornered faces, as arrays. A side is 4 * face + number:
    it runs from corner `number` to the next. twin: the side across (-1: a rim); border: the
    surface does not run on smoothly there (a rim or a crease)."""

    def __init__(self, faces, creases, count):
        self.faces = np.array(faces, dtype=np.int64).reshape(-1, 4)
        self.count = count
        a = self.faces.ravel()
        b = self.faces[:, [1, 2, 3, 0]].ravel()
        there, back = a * count + b, b * count + a
        order = np.argsort(there)
        place = np.clip(np.searchsorted(there[order], back), 0, len(a) - 1)
        found = order[place]
        self.twin = np.where(there[found] == back, found, -1)
        keys = np.array([x * count + y for e in creases for x, y in (e, e[::-1])], dtype=np.int64)
        self.border = (self.twin < 0) | np.isin(there, keys)


def _next(side):
    return side - side % 4 + (side + 1) % 4


def _before(side):
    return side - side % 4 + (side + 3) % 4


class Fan:
    """The faces round a point between two borders (or all of them). sides: for each face the side
    that starts at the point, counter-clockwise. kind: "smooth", "crease" (a crease or rim passes
    through), "dart" (a crease ends here), "held" (the point stays), "held round" (held, and no
    border divides the faces). first: the first line out of the point is sharp (a dart)."""

    def __init__(self, point, sides, kind, first=False):
        self.point, self.sides, self.kind, self.first = point, sides, kind, first
        self.round = kind in ("smooth", "dart", "held round")
        k = len(sides)
        self.regular = (kind, k) in (("smooth", 4), ("crease", 2), ("held", 1))

    def key(self):
        return self.kind, len(self.sides), self.first


def fans(quads, held):
    """(every Fan, which fan each side belongs to, its place in it)."""
    twin, border = quads.twin.tolist(), quads.border.tolist()
    start = quads.faces.ravel().tolist()
    ends = [0] * quads.count  # sharp lines at each point
    for side, sharp in enumerate(border):
        if sharp:
            ends[start[side]] += 1
            if twin[side] < 0:
                ends[start[_next(side)]] += 1
    of, place, out = [-1] * len(start), [0] * len(start), []
    for side in range(len(start)):
        if of[side] >= 0:
            continue
        point, first = start[side], side
        while not border[first]:  # back to where the fan begins
            first = _next(twin[first])
            if first == side:
                break
        sides, now = [first], first
        while True:
            across = _before(now)
            if border[across] and not (ends[point] < 2 and twin[across] >= 0):
                break
            now = twin[across]
            if now == first:
                break
            sides.append(now)
        divided = ends[point] >= 2
        if point in held or ends[point] > 2:
            kind = "held" if divided else "held round"
        else:
            kind = "crease" if divided else ("dart" if ends[point] else "smooth")
        fan = Fan(point, sides, kind, ends[point] == 1)
        for i, one in enumerate(sides):
            of[one], place[one] = len(out), i
        out.append(fan)
    return out, np.array(of), np.array(place)


# -------------------------------------------------------------------- the rings round a star point
class Rings:
    """For one kind of star point: how the control points round it follow from the coarser ones.
    Points are (sector, a, b): a steps along the sector's first line, b along its second."""

    _made = {}

    @classmethod
    def of(cls, fan):
        key = fan.key()
        if key not in cls._made:
            cls._made[key] = cls(*key)
        return cls._made[key]

    def __init__(self, kind, sectors, first):
        self.k, self.first = sectors, first
        self.round = kind in ("smooth", "dart", "held round")
        self.lines = sectors if self.round else sectors + 1
        finer = self.size(3)
        step = np.zeros((finer, self.size(2)))
        if kind.startswith("held"):
            step[0, 0] = 1.0
        elif kind == "crease":
            step[0, 0] = 0.75
            step[0, self.at(0, 1, 0, 2)] += 0.125
            step[0, self.at(sectors - 1, 0, 1, 2)] += 0.125
        else:
            n = sectors
            step[0, 0] = 1.0 - 2.0 / n + 0.25 / n
            for s in range(n):
                step[0, self.at(s, 1, 0, 2)] += (1.0 + 0.5) / (n * n)
                step[0, self.at(s, 1, 1, 2)] += 0.25 / (n * n)
        for line in range(self.lines):
            s, turned = (line, False) if line < sectors else (sectors - 1, True)
            for a in range(1, 4):
                row = self.at(s, 0, a, 3) if turned else self.at(s, a, 0, 3)
                for i, w in self._one(a):
                    if self.sharp(line):
                        step[row, self.at(s, 0, i, 2) if turned else self.at(s, i, 0, 2)] += w
                    else:
                        for j, x in ((-1, 0.125), (0, 0.75), (1, 0.125)):
                            step[row, self.at(s, i, j, 2)] += w * x
        for s in range(sectors):
            for a in range(1, 4):
                for b in range(1, 4):
                    row = self.at(s, a, b, 3)
                    for i, w in self._one(a):
                        for j, x in self._one(b):
                            step[row, self.at(s, i, j, 2)] += w * x
        self.step = step
        self.inner = [0] + [self.at(s, a, b, 3) for s, a, b in self.names(2)]
        self.square = step[self.inner]
        self.limit = np.linalg.matrix_power(self.square, 256)[0]
        self.nets, self.mirrored = self._nets()

    def size(self, reach):
        return 1 + self.lines * reach + self.k * reach * reach

    def sharp(self, line):
        return (self.first and line == 0) if self.round else line in (0, self.lines - 1)

    def names(self, reach):
        """(sector, a, b) of every point but the star point, in the order at() numbers them."""
        for line in range(self.lines):
            for a in range(1, reach + 1):
                yield (line, a, 0) if line < self.k else (self.k - 1, 0, a)
        for s in range(self.k):
            for a in range(1, reach + 1):
                for b in range(1, reach + 1):
                    yield s, a, b

    def at(self, s, a, b, reach):
        if b < 0:
            return self.at((s - 1) % self.k, -b, a, reach)
        if a < 0:
            return self.at((s + 1) % self.k, b, -a, reach)
        if a == 0 and b == 0:
            return 0
        if b == 0:
            return 1 + s * reach + a - 1
        if a == 0:
            return 1 + (s + 1) % self.lines * reach + b - 1
        return 1 + self.lines * reach + s * reach * reach + (a - 1) * reach + b - 1

    @staticmethod
    def _one(a):
        h = a // 2
        return ((h, 0.5), (h + 1, 0.5)) if a % 2 else ((h - 1, 0.125), (h, 0.75), (h + 1, 0.125))

    def _nets(self):
        """For each sector, the 4 x 4 control points of the three cells of its ring, cells (1, 0),
        (0, 1) and (1, 1); and where a border turns a row into the mirror of its neighbours."""
        nets, mirrored = np.zeros((self.k, 3, 4, 4), dtype=np.int64), []
        for s in range(self.k):
            for c, (ca, cb) in enumerate(((1, 0), (0, 1), (1, 1))):
                for i in range(4):
                    for j in range(4):
                        a, b = ca - 1 + i, cb - 1 + j
                        if b < 0 and self.sharp(s):
                            mirrored.append((s, c, i, 0, i, 1, i, 2))
                        elif a < 0 and self.sharp((s + 1) % self.lines):
                            mirrored.append((s, c, 0, j, 1, j, 2, j))
                        else:
                            nets[s, c, i, j] = self.at(s, a, b, 3)
        return nets, mirrored


# -------------------------------------------------------------------- control points of plain cells
def plain_nets(quads, points):
    """(faces, 4, 4, 3): the control points under each face whose corners are all ordinary; what
    stands at others is not to be used. x runs from corner 0 to 1, y from corner 0 to 3."""
    f, twin, border = quads.faces, quads.twin, quads.border
    corner = f.ravel()
    net = np.full((len(f), 4, 4, 3), np.nan)
    inner = ((1, 1), (2, 1), (2, 2), (1, 2))
    out = ((0, -1), (1, 0), (0, 1), (-1, 0))  # the way out over each side
    for i, (x, y) in enumerate(inner):
        net[:, x, y] = points[f[:, i]]
    base = 4 * np.arange(len(f))
    for i in range(4):
        across = twin[base + i]
        ok = np.nonzero(~border[base + i])[0]
        g = across[ok]
        (x0, y0), (x1, y1), (dx, dy) = inner[i], inner[(i + 1) % 4], out[i]
        far = _next(_next(g))
        net[ok, x0 + dx, y0 + dy] = points[corner[far]]
        net[ok, x1 + dx, y1 + dy] = points[corner[_next(far)]]
        side = _next(g)  # leaves corner i; across it lies the face beyond the corner
        more = ~border[side]
        h = twin[side[more]]
        px, py = out[(i + 3) % 4]
        net[ok[more], x0 + dx + px, y0 + dy + py] = points[corner[_before(h)]]
    for i, (row, one, two) in ((0, (0, 1, 2)), (2, (3, 2, 1))):
        at = np.nonzero(border[base + i])[0]
        net[at, :, row] = 2.0 * net[at, :, one] - net[at, :, two]
    for i, (row, one, two) in ((3, (0, 1, 2)), (1, (3, 2, 1))):
        at = np.nonzero(border[base + i])[0]
        net[at, row] = 2.0 * net[at, one] - net[at, two]
    return net


def blossom(r):
    """r: (..., 3) three places in a cell's own measure (0 to 1 is the cell). The weights of the four
    control points of a uniform cubic: (..., 4)."""
    a, b, c = r[..., 0], r[..., 1], r[..., 2]
    one = np.zeros(r.shape[:-1] + (3, 4))
    for i in range(3):  # knots i-2 .. i+1
        one[..., i, i] = (i + 1 - a) / 3.0
        one[..., i, i + 1] = (a - i + 2) / 3.0
    two = [((i + 1 - b)[..., None] * one[..., i, :] + (b - i + 1)[..., None] * one[..., i + 1, :]) / 2.0
           for i in range(2)]  # fmt: skip
    return (1.0 - c)[..., None] * two[0] + c[..., None] * two[1]


def _turns():
    """How a cell's control points lie when its own corner is the block cell's corner k."""
    out = np.zeros((4, 16), dtype=np.int64)
    for k in range(4):
        for i in range(4):
            for j in range(4):
                x, y = ((i, j), (j, 3 - i), (3 - i, 3 - j), (3 - j, i))[k]
                out[k, 4 * i + j] = 4 * x + y
    return out


TURNS = _turns()


class Patch:
    """One B-spline patch: poles (nu, nv, 3), distinct knots u and v (cubic, each once, the ends four
    times), and grid: the side of the four-cornered cage's faces that runs along u at the bottom of
    each cell. flat: it lies in one plane."""

    def __init__(self, poles, u, v, grid):
        self.poles, self.u, self.v, self.grid = poles, u, v, grid


class Surface:
    """A cage worked out as patches. quads: its four-cornered faces (the cage's own, or those of one
    refinement when it has others: `source` says which face of the cage each lies on). patches,
    and the lines between them: see form_brep."""

    def __init__(self, cage, levels=LEVELS):
        if not cage.faces:
            raise fc.FormError("The form has no faces.")
        self.cage, self.levels = cage, max(1, int(levels))
        source, base = np.arange(len(cage.faces)), cage
        while any(len(f) != 4 for f in base.faces) or self._folded(base):
            base, _w, below = fs.refine(base)
            source = source[below]
        self.base, self.source = base, source
        self.quads = Quads(base.faces, base.creases, len(base.points))
        ends = {}
        for e in set(base.creases) | set(base.rim()):
            for i in e:
                ends[i] = ends.get(i, 0) + 1
        self.held = set(base.corners) | {i for i, n in ends.items() if n > 2}
        rim = {i for e in base.rim() for i in e}
        around = base.around()
        self.held |= {i for i in rim if len(around[i]) == 1}
        self.fans, self.fan_of, self.sector = fans(self.quads, self.held)
        self.regular = np.array([f.regular for f in self.fans])[self.fan_of]
        self._cells()

    @staticmethod
    def _folded(cage):
        """A face that touches itself along an edge."""
        return any(len(set(f)) != len(f) for f in cage.edges().values())

    # ---------------------------------------------------------------- every cell's control points
    def _cells(self):
        base = self.base
        fine, _w, _source = fs.refine(base)
        self.fine = fine
        quads = Quads(fine.faces, fine.creases, len(fine.points))
        nets = [plain_nets(quads, fine.points)]
        corner = self.quads.faces.ravel()
        f = quads.faces
        self.spot = base.points.copy()  # each point's place on the surface
        self.star_net = np.full(len(corner), -1)  # where a star side's ring cells begin
        self.star_disk = {}
        count = len(corner)
        for number, fan in enumerate(self.fans):
            rings = Rings.of(fan)
            disk = np.zeros((rings.size(2), 3))
            disk[0] = fine.points[fan.point]
            for s, side in enumerate(fan.sides):
                i, whole = side % 4, 4 * (side // 4)
                # the refined cage's points on the face: its middle, the middles of its sides
                middle = f[whole + i, 2]
                sides = [f[whole + (i + j) % 4, 1] for j in range(4)]
                corners = [f[whole + (i + j) % 4, 0] for j in range(4)]
                for (a, b), p in (((1, 0), sides[0]), ((2, 0), corners[1]), ((0, 1), sides[3]),
                                  ((0, 2), corners[3]), ((1, 1), middle), ((2, 1), sides[1]),
                                  ((2, 2), corners[2]), ((1, 2), sides[2])):  # fmt: skip
                    disk[rings.at(s, a, b, 2)] = fine.points[p]
            self.spot[fan.point] = rings.limit @ disk
            if fan.regular:
                continue
            self.star_disk[number] = disk
            if self.levels < 2:
                continue
            every = np.empty((self.levels - 1, rings.size(3), 3))
            for level in range(self.levels - 1):
                every[level] = rings.step @ disk
                disk = every[level][rings.inner]
            made = every[:, rings.nets]  # (level, sector, cell, 4, 4, 3)
            for s, c, i, j, i1, j1, i2, j2 in rings.mirrored:
                made[:, s, c, i, j] = 2.0 * made[:, s, c, i1, j1] - made[:, s, c, i2, j2]
            made = made.transpose(1, 0, 2, 3, 4, 5)  # (sector, level, cell, ...)
            for s, side in enumerate(fan.sides):
                self.star_net[side] = count + s * 3 * (self.levels - 1)
            nets.append(made.reshape(-1, 4, 4, 3))
            count += len(nets[-1])
        self.nets = np.concatenate(nets).reshape(-1, 16, 3)

    # ---------------------------------------------------------------- one rectangle of faces
    def _knots(self, cells, low, high):
        knots = set(range(cells + 1))
        small = [2.0**-n for n in range(1, self.levels + 1)]
        if low:
            knots |= set(small)
        if high:
            knots |= {cells - s for s in small}
        return np.array(sorted(knots), dtype=float)

    def patch(self, grid):
        """The Patch of a rectangle of faces: grid[i, j] is the side along u at the bottom of cell
        (i, j). Star points may only lie at the rectangle's four corners."""
        grid = np.asarray(grid, dtype=np.int64)
        nu, nv = grid.shape
        turned = grid - grid % 4
        r = grid % 4
        star = [not self.regular[turned[i, j] + (r[i, j] + k) % 4]
                for (i, j), k in (((0, 0), 0), ((-1, 0), 1), ((-1, -1), 2), ((0, -1), 3))]  # fmt: skip
        u = self._knots(nu, star[0] or star[3], star[1] or star[2])
        v = self._knots(nv, star[0] or star[1], star[2] or star[3])
        nets, lows, sizes, spans, free = self._look_up(grid, u, v, star)
        tu, tv = (np.concatenate(([t[0]] * 3, t, [t[-1]] * 3)) for t in (u, v))
        au = np.stack([tu[1:-3], tu[2:-2], tu[3:-1]], axis=1)  # the three knots of each pole
        av = np.stack([tv[1:-3], tv[2:-2], tv[3:-1]], axis=1)
        wu = blossom((au[:, None, :] - lows[0][..., None]) / sizes[..., None])
        wv = blossom((av[None, :, :] - lows[1][..., None]) / sizes[..., None])
        net = np.take_along_axis(self.nets[nets], TURNS[spans][..., None], axis=2)
        net = net.reshape(net.shape[:2] + (4, 4, 3))
        poles = np.einsum("ija,ijb,ijabc->ijc", wu, wv, net)
        for k, (i, j) in enumerate(((0, 0), (-1, 0), (-1, -1), (0, -1))):
            if star[k]:
                side = turned[i, j] + (r[i, j] + k) % 4
                poles[i, j] = self.spot[self.fans[self.fan_of[side]].point]
        return Patch(poles, u, v, grid)

    def _look_up(self, grid, u, v, star):
        """For each pole: a cell it can be read from (its control points, low corner, size, turn)."""

        def pick(t):
            n = len(t) - 1  # spans
            at = np.clip(np.arange(n + 3) - 1, 0, n - 1)
            if n > 1:
                at[-3] = max(0, n - 2)
            return at, n

        (su, nu), (sv, nv) = pick(u), pick(v)
        a, b = np.meshgrid(su, sv, indexing="ij")
        a, b = a.copy(), b.copy()
        pi, pj = np.meshgrid(np.arange(nu + 3), np.arange(nv + 3), indexing="ij")
        for k, (ea, eb) in enumerate(((0, 0), (nu - 1, 0), (nu - 1, nv - 1), (0, nv - 1))):
            if not star[k]:
                continue  # (out of the corner cell: any other cell under the pole says the same)
            hit = (a == ea) & (b == eb)
            along = (pi != 0) if ea == 0 else (pi != nu + 2)
            a[hit & along] += 1 if ea == 0 else -1
            up = hit & ~along & ((pj != 0) if eb == 0 else (pj != nv + 2))
            b[up] += 1 if eb == 0 else -1
        mu, mv = 0.5 * (u[a] + u[a + 1]), 0.5 * (v[b] + v[b + 1])
        ci, cj = mu.astype(np.int64), mv.astype(np.int64)
        qu, qv = mu - ci > 0.5, mv - cj > 0.5
        k = np.where(qv, np.where(qu, 2, 3), np.where(qu, 1, 0))
        side = grid[ci, cj]
        side = side - side % 4 + (side % 4 + k) % 4
        # the cell in the measure of its own corner: x along the side, y along the one before
        lu, lv = mu - ci, mv - cj
        x = np.choose(k, (lu, lv, 1 - lu, 1 - lv))
        y = np.choose(k, (lv, 1 - lu, 1 - lv, lu))
        nets, size = side.copy(), np.full(side.shape, 0.5)
        x0, y0 = np.zeros(side.shape), np.zeros(side.shape)
        ring = ~self.regular[side] & (np.maximum(x, y) < 0.5)
        if ring.any():
            level = np.ceil(-np.log2(np.maximum(x[ring], y[ring]))).astype(np.int64)
            level = np.minimum(level, self.levels)  # (the corner cell itself: its pole is set)
            h = 2.0**-level
            cx, cy = (x[ring] > h).astype(np.int64), (y[ring] > h).astype(np.int64)
            cell = np.where(cx == 1, np.where(cy == 1, 2, 0), 1)
            nets[ring] = self.star_net[side[ring]] + 3 * (level - 2) + cell
            size[ring], x0[ring], y0[ring] = h, cx * h, cy * h
        u0 = ci + np.choose(k, (x0, 1 - y0 - size, 1 - x0 - size, y0))
        v0 = cj + np.choose(k, (y0, x0, 1 - y0 - size, 1 - x0 - size))
        return nets, (u0, v0), size, k, star

    def curve(self, chain):
        """(poles, knots) of the line along a row of sides, each beginning where the one before ends.
        Star points may only lie at its two ends."""
        grid = np.asarray(chain, dtype=np.int64).reshape(-1, 1)
        first, last = grid[0, 0], _next(grid[-1, 0])
        star = [not self.regular[first], not self.regular[last], False, False]
        u, v = self._knots(len(grid), star[0], star[1]), np.array([0.0, 2.0**-self.levels, 1.0])
        nets, lows, sizes, turns, _ = self._look_up(grid, u, v, star)
        nets, turns, low, size = nets[:, 0], turns[:, 0], lows[0][:, 0], sizes[:, 0]
        t = np.concatenate(([u[0]] * 3, u, [u[-1]] * 3))
        args = np.stack([t[1:-3], t[2:-2], t[3:-1]], axis=1)
        wu = blossom((args - low[:, None]) / size[:, None])
        wv = blossom(-(lows[1][:, 0] / size)[:, None] * np.ones(3))
        net = np.take_along_axis(self.nets[nets], TURNS[turns][..., None], axis=1)
        poles = np.einsum("ia,ib,iabc->ic", wu, wv, net.reshape(-1, 4, 4, 3))
        for end, side in ((0, first), (-1, last)):
            if not self.regular[side]:
                poles[end] = self.spot[self.fans[self.fan_of[side]].point]
        return poles, u


# -------------------------------------------------------------------- which faces go together
class Layout:
    """The surface divided into regions: rectangles of faces (one patch each) and flat pieces of any
    outline (one plane each), and the lines between them.

    regions: ("patch", grid) or ("plane", [faces], origin, normal). loops: for each region its
    outlines, each a list of (chain number, along: the chain's own way or against it). chains: rows
    of sides. region_of: for each four-cornered face its region."""

    def __init__(self, surface):
        self.s, q = surface, surface.quads
        count = len(q.faces)
        self.region_of = np.full(count, -1)
        self.regions = []
        flat = self._flat_faces()
        self._planes(flat)
        for face in range(count):
            if self.region_of[face] < 0:
                grid = self._rectangle(4 * face)
                self.region_of[(grid // 4).ravel()] = len(self.regions)
                self.regions.append(("patch", grid))
        self._outlines()

    # ---------------------------------------------------------------- flat pieces
    def _flat_faces(self):
        """{face: (a point, normal)} for the faces whose control points all lie in one plane."""
        s = self.s
        size = float(np.ptp(s.base.points, axis=0).max()) or 1.0
        count = len(s.quads.faces)
        net = s.nets[: 4 * count].reshape(count, 4, 16, 3)
        plain = s.regular.reshape(count, 4)
        spot = s.spot[s.quads.faces]
        normal = np.cross(spot[:, 2] - spot[:, 0], spot[:, 3] - spot[:, 1])
        long = np.linalg.norm(normal, axis=1)
        good = long > 1e-12 * size * size
        normal[good] /= long[good][:, None]
        off = np.abs(np.einsum("fkpc,fc->fkp", net - spot[:, None, None, 0], normal)).max(axis=2)
        near = FLAT * size
        good &= np.where(plain, off, 0.0).max(axis=1) <= near
        out = {}
        for face in np.nonzero(good)[0].tolist():
            for k in np.nonzero(~plain[face])[0].tolist():
                disk = s.star_disk[s.fan_of[4 * face + k]]
                if np.abs((disk - spot[face, 0]) @ normal[face]).max() > near:
                    break
            else:
                out[face] = (spot[face, 0], normal[face])
        return out

    def _planes(self, flat):
        q = self.s.quads
        for face in flat:
            if self.region_of[face] >= 0:
                continue
            number, todo, faces = len(self.regions), [face], []
            self.region_of[face] = number
            while todo:
                f = todo.pop()
                faces.append(f)
                for side in range(4 * f, 4 * f + 4):
                    g = q.twin[side] // 4
                    if (not q.border[side] and self.region_of[g] < 0 and g in flat
                            and flat[g][1] @ flat[face][1] > 0.5):  # fmt: skip
                        self.region_of[g] = number
                        todo.append(int(g))
            self.regions.append(("plane", sorted(faces)) + flat[face])

    # ---------------------------------------------------------------- rectangles
    def _rectangle(self, seed):
        best = None
        for order in ("uv", "vu", "both"):
            grid = self._grow(seed, order)
            if best is None or grid.size > best.size:
                best = grid
        return best

    def _grow(self, seed, order):
        rows, self._capped = [[seed]], set()  # rows[j][i]: along u at the bottom of cell (i, j)
        rounds = {"uv": (("u",), ("v",)), "vu": (("v",), ("u",)), "both": (("u", "v"),)}[order]
        for ways in rounds:
            more = True
            while more:
                more = False
                for way in ways:
                    if way not in self._capped:
                        for end in (1, 0):
                            more |= self._widen(rows, way, end, seed)
        return np.array(rows, dtype=np.int64).T

    def _widen(self, rows, way, end, seed):
        """One more row (way "v") or column ("u") at the far end or the near one, when it goes."""
        if way in self._capped:
            return False
        s, q = self.s, self.s.quads
        if way == "v":
            line = rows[-1 if end else 0]
            sides = [_next(_next(g)) for g in line][::-1] if end else list(line)
        else:
            line = [row[-1 if end else 0] for row in rows]
            sides = [_next(g) for g in line] if end else [_before(g) for g in line][::-1]
        if any(q.border[g] for g in sides):
            return False
        if not all(s.regular[g] for g in sides) or not s.regular[_next(sides[-1])]:
            return False
        across = [int(q.twin[g]) for g in sides]
        new = [t // 4 for t in across]
        if any(self.region_of[f] >= 0 for f in new):
            return False
        inside = {g // 4 for row in rows for g in row}
        if len(set(new)) < len(new) or inside.intersection(new):
            return False
        if way == "v":
            fresh = across[::-1] if end else [_next(_next(t)) for t in across]
        else:
            fresh = [_next(t) for t in across] if end else [_before(t) for t in across][::-1]
        # a star point may be a corner of the patch, not stand in the middle of its new side
        if way == "v":
            outer = [_next(_next(g)) for g in fresh][:-1] if end else fresh[1:]
        else:
            outer = [_next(g) for g in fresh][1:] if end else [_before(g) for g in fresh][:-1]
        if not all(s.regular[g] for g in outer):
            return False
        # a patch that meets itself would need a seam: it stops half way round instead
        whole, inner = inside | set(new), set(sides)
        for i, g in enumerate(fresh):
            if way == "v":
                out = [_next(_next(g)) if end else g]
                out += [_before(g)] if i == 0 else []
                out += [_next(g)] if i == len(fresh) - 1 else []
            else:
                out = [_next(g) if end else _before(g)]
                out += [g] if i == 0 else []
                out += [_next(_next(g))] if i == len(fresh) - 1 else []
            if any(q.twin[o] >= 0 and q.twin[o] not in inner and q.twin[o] // 4 in whole for o in out):
                self._halve(rows, way, seed)
                self._capped.add(way)
                return False
        if way == "v":
            rows.insert(len(rows) if end else 0, fresh)
        else:
            for row, g in zip(rows, fresh):
                row.insert(len(row) if end else 0, g)
        return True

    @staticmethod
    def _halve(rows, way, seed):
        """Half of the way round, the seed at its beginning if that goes."""
        j, i = next((j, row.index(seed)) for j, row in enumerate(rows) if seed in row)
        if way == "v":
            keep = (len(rows) + 2) // 2
            low = min(j, len(rows) - keep)
            rows[:] = rows[low : low + keep]
        else:
            keep = (len(rows[0]) + 2) // 2
            low = min(i, len(rows[0]) - keep)
            for row in rows:
                row[:] = row[low : low + keep]

    # ---------------------------------------------------------------- the lines between regions
    @staticmethod
    def around(grid):
        """The four sides of a rectangle, counter-clockwise: rows of sides."""
        return (list(grid[:, 0]), [_next(g) for g in grid[-1]],
                [_next(_next(g)) for g in grid[::-1, -1]], [_before(g) for g in grid[0, ::-1]])  # fmt: skip

    def _outlines(self):
        s, q = self.s, self.s.quads
        faces = np.arange(len(q.twin)) // 4
        other = np.where(q.twin >= 0, self.region_of[q.twin // 4], -1)
        cut = q.border | (other != self.region_of[faces])
        start = q.faces.ravel()
        lines = np.zeros(len(s.base.points), dtype=np.int64)
        np.add.at(lines, start[cut], 1)
        rim = q.twin < 0
        np.add.at(lines, start[_next(np.nonzero(rim)[0])], 1)
        stop = lines != 2
        stop[start[~s.regular]] = True
        for region in self.regions:
            if region[0] == "patch":
                for row in self.around(region[1]):
                    stop[start[row[0]]] = True
        self.stop = stop
        walks = []
        for number, region in enumerate(self.regions):
            if region[0] == "patch":
                walks.append([[int(g) for row in self.around(region[1]) for g in row]])
            else:
                walks.append(self._loops(region[1], cut))
        for loops in walks:  # a round line with no end anywhere gets one
            for loop in loops:
                if not stop[start[loop]].any():
                    stop[start[loop].min()] = True
        self.chains, self.loops, known = [], [], {}
        for loops in walks:
            made = []
            for loop in loops:
                first = next(i for i, g in enumerate(loop) if stop[start[g]])
                loop, pieces = loop[first:] + loop[:first], []
                for g in loop:
                    if stop[start[g]]:
                        pieces.append([])
                    pieces[-1].append(g)
                row = []
                for piece in pieces:
                    back = int(q.twin[piece[-1]])
                    if back in known:
                        row.append((known[back], False))
                    else:
                        known[piece[0]] = len(self.chains)
                        self.chains.append(piece)
                        row.append((known[piece[0]], True))
                made.append(row)
            self.loops.append(made)

    def _loops(self, faces, cut):
        q = self.s.quads
        left = [g for f in faces for g in range(4 * f, 4 * f + 4) if cut[g]]
        seen, out = set(), []
        for g in left:
            loop = []
            while g not in seen:
                seen.add(g)
                loop.append(g)
                g = _next(g)
                while not cut[g]:
                    g = _next(int(q.twin[g]))
            if loop:
                out.append(loop)
        return out
