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

There the patches would meet at a small angle (0.2 degrees at a point of five edges, 0.9 at eight).
`Smoothing` takes it away: the few poles nearest the star point move up or down along its normal,
as little as it takes. Two patches meet smoothly where the line's direction and the two directions
across it lie in one plane; with the places in the star's own plane held still that is a linear
equation in the heights, so one small least-squares sum for each star point does it (0.02 degrees
and less; the poles move by thousandths of a face).

So: no extra patches round star points, no fitting; neighbours share their edge curve number for
number. (Peters' PCCM and Loop and Schaefer's bicubic patches were the two other ways: both leave
the surface by about a hundredth of a face and need a patch for each face of the refined cage.)

Each pole is read off the surface by blossoming (L. Ramshaw, 1987): the pole for the knots a, b, c
is the cubic's polar form at (a, b, c)."""

import numpy as np

from . import form_cage as fc
from . import form_knots
from . import form_subdiv as fs
from .i18n import tr

LEVELS = 6  # how often the knots halve towards a star point (at least 4: Smoothing's rows)
LONGEST = 8  # faces of the cage along a patch at most. The kernel sums volumes and areas over a fixed number
# of places on each face: over 14 bent ones in a row its volume of a mouse was 1.7 % off, over 8 the worst
# of many rough forms is 0.02 % off
FLAT = 1e-9  # of the body's size: control points this near one plane make a real plane


class Quads:
    """What touches what in a cage of four-cornered faces, as arrays. A side is 4 * face + number:
    it runs from corner `number` to the next. twin: the side across (-1: a rim); border: the
    surface does not run on smoothly there (a rim or a crease)."""

    def __init__(self, net):
        self.faces, self.count = net.start.reshape(-1, 4), net.count
        self.twin, self.border, self.knot = net.twin, net.border, net.knot
        self.beyond = net.beyond()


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
            kind = "held" if divided else "held round"  # no-tr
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
        self.kind = kind
        self.step = self.first_step([1.0] * self.lines)
        self.inner = [0] + [self.at(s, a, b, 3) for s, a, b in self.names(2)]
        self.square = self.step[self.inner]
        self.limit = np.linalg.matrix_power(self.square, 256)[0]
        self.nets, self.mirrored = self._nets()

    def first_step(self, after):
        """How the points three steps out follow from the coarser ones two steps out. after: for each line
        how wide the stretch beyond those two is, measured by theirs (1 once the ring has been halved)."""
        kind, sectors = self.kind, self.k
        step = np.zeros((self.size(3), self.size(2)))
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
                for i, w in self._one(a, after[line]):
                    if self.sharp(line):
                        step[row, self.at(s, 0, i, 2) if turned else self.at(s, i, 0, 2)] += w
                    else:
                        for j, x in ((-1, 0.125), (0, 0.75), (1, 0.125)):
                            step[row, self.at(s, i, j, 2)] += w * x
        for s in range(sectors):
            for a in range(1, 4):
                for b in range(1, 4):
                    row = self.at(s, a, b, 3)
                    for i, w in self._one(a, after[s]):
                        for j, x in self._one(b, after[(s + 1) % self.lines]):
                            step[row, self.at(s, i, j, 2)] += w * x
        return step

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
    def _one(a, after):
        h = a // 2
        if a % 2:
            far = 0.5 if a == 1 else fs._middle(1.0, 1.0, after)
            return (h, 1.0 - far), (h + 1, far)
        return tuple(zip((h - 1, h, h + 1), fs._vertex(1.0, 1.0, 1.0, after)))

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


def blossom(r, knots=None):
    """r: (..., 3) three places. knots: (..., 6) the knots t-2 .. t3 of a cell from t0 to t1 (None: the
    whole numbers). The weights of the four control points of the cubic there: (..., 4)."""
    a, b, c = r[..., 0], r[..., 1], r[..., 2]
    if knots is None:
        knots = np.arange(-2.0, 4.0)
    t = [knots[..., i] for i in range(6)]
    one = np.zeros(r.shape[:-1] + (3, 4))
    for i in range(3):
        long = t[i + 3] - t[i]
        one[..., i, i] = (t[i + 3] - a) / long
        one[..., i, i + 1] = (a - t[i]) / long
    two = [((t[i + 3] - b)[..., None] * one[..., i, :] + (b - t[i + 1])[..., None] * one[..., i + 1, :])
           / np.asarray(t[i + 3] - t[i + 1])[..., None] for i in range(2)]  # fmt: skip
    long = np.asarray(t[3] - t[2])[..., None]
    return ((t[3] - c)[..., None] * two[0] + (c - t[2])[..., None] * two[1]) / long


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


# -------------------------------------------------------------------- no angle at star points
class Smoothing:
    """The poles beside a star point, moved so that the patches round it meet smoothly. Lengths along
    a line out of the star point are measured in its corner cells: the knots are 0, 1, 2, 4, 8."""

    ROWS = 3  # poles moved along each line, counted from the star point
    SAMPLES = 6  # places looked at in each of the cells 0-1, 1-2, 2-4, 4-8
    DAMPING = 3e-3  # radians a move of one corner cell counts for: what holds the poles back
    NARROW = 1e-3  # the sine of an angle below which two directions count as one line
    MOST = 1.0  # corner cells a pole may move
    _tables = None

    @classmethod
    def tables(cls):
        if cls._tables is None:
            t = np.array([0, 0, 0, 0, 1, 2, 4, 8, 16, 32, 64, 128], dtype=float)
            x = np.arange(cls.SAMPLES) / float(cls.SAMPLES)
            u = np.concatenate([x] + [2.0**r * (1 + x) for r in range(cls.ROWS)])
            value = np.stack([cls._basis(t, i, u, 3) for i in range(cls.ROWS + 1)], axis=1)
            slope = np.zeros_like(value)
            for i in range(cls.ROWS + 1):
                if t[i + 3] > t[i]:
                    slope[:, i] += 3.0 / (t[i + 3] - t[i]) * cls._basis(t, i, u, 2)
                slope[:, i] -= 3.0 / (t[i + 4] - t[i + 1]) * cls._basis(t, i + 1, u, 2)
            b = np.stack([(1 - x) ** 3, 3 * x**3 - 6 * x**2 + 4,
                          -3 * x**3 + 3 * x**2 + 3 * x + 1, x**3], axis=1) / 6.0  # fmt: skip
            d = np.stack([-((1 - x) ** 2), 3 * x**2 - 4 * x, -3 * x**2 + 2 * x + 1, x**2], axis=1) / 2.0
            read = []  # each pole (i, j) of the corner: from which ring and cell, with what weights
            for i in range(4):
                for j in range(4):
                    if i == j == 0:
                        continue
                    a, c = max(0, i - 1), max(0, j - 1)
                    if a == c == 0:
                        a, c = (1, 0) if i else (0, 1)
                    r = max(a, c)
                    size, cx, cy = 2.0 ** (r - 1), int(a == r), int(c == r)
                    read.append((i, j, r, 2 if cx and cy else (0 if cx else 1),
                                 np.outer(blossom(t[i + 1 : i + 4] / size - cx),
                                          blossom(t[j + 1 : j + 4] / size - cy))))  # fmt: skip
            cls._tables = value, slope, b, d, read
        return cls._tables

    @staticmethod
    def _basis(t, i, x, degree):
        if degree == 0:
            return ((t[i] <= x) & (x < t[i + 1])).astype(float)
        out = np.zeros_like(x)
        if t[i + degree] > t[i]:
            out += (x - t[i]) / (t[i + degree] - t[i]) * Smoothing._basis(t, i, x, degree - 1)
        if t[i + degree + 1] > t[i + 1]:
            out += ((t[i + degree + 1] - x) / (t[i + degree + 1] - t[i + 1])
                    * Smoothing._basis(t, i + 1, x, degree - 1))  # fmt: skip
        return out

    @classmethod
    def moves(cls, fan, rings, nets, star):
        """How far each pole near the star point goes: (sectors, 4, 4, 3). nets: (level, sector, cell,
        4, 4, 3), the finest last. star: the star point's place on the surface."""
        k = len(fan.sides)
        out = np.zeros((k, 4, 4, 3))
        lines = [q for q in range(k) if fan.round or q > 0]  # (with a face on both sides)
        if not lines or fan.kind == "held round":
            return out
        value, slope, b, d, read = cls.tables()
        nets = nets - star
        poles = np.zeros((k, 4, 4, 3))
        for i, j, r, cell, weights in read:
            poles[:, i, j] = np.einsum("ab,sabc->sc", weights, nets[-r, :, cell])
        near = np.concatenate([poles[:, 1, 0], poles[:, 0, 1], poles[:, 1, 1]])
        normal = np.linalg.svd(near)[2][2]
        scale = np.linalg.norm(poles[:, 1, 0], axis=1).mean()
        q = np.array(lines)
        before = (q - 1) % k
        n = cls.SAMPLES
        # along the line, and across it to the left (face q) and to the right (the face before)
        along = [np.einsum("xi,qic->qxc", slope[:n], poles[q, :, 0])]
        left = [3 * np.einsum("xi,qic->qxc", value[:n], poles[q, :, 1] - poles[q, :, 0])]
        right = [3 * np.einsum("xi,qic->qxc", value[:n], poles[before, 1] - poles[before, 0])]
        flat, out_ = np.array([1.0, 4.0, 1.0, 0.0]) / 6.0, np.array([-0.5, 0.0, 0.5, 0.0])
        for r in range(1, cls.ROWS + 1):
            size = 2.0 ** (r - 1)
            one, two = nets[-r, q, 0], nets[-r, before, 1]
            along.append(np.einsum("xa,b,qabc->qxc", d, flat, one) / size)
            left.append(np.einsum("xa,b,qabc->qxc", b, out_, one) / size)
            right.append(np.einsum("a,xb,qabc->qxc", out_, b, two) / size)
        along, left, right = (np.concatenate(v, axis=1) for v in (along, left, right))
        tl, tr, lr = np.cross(along, left), np.cross(along, right), np.cross(left, right)
        size = [np.linalg.norm(v, axis=2) for v in (along, left, right, tl, tr)]
        # (where the directions fall into one line, as at a point of two edges, there is no angle to read)
        open_ = (size[3] > cls.NARROW * size[0] * size[1]) & (size[4] > cls.NARROW * size[0] * size[2])
        long = np.where(open_, size[3] * size[4], 1.0)
        weight = np.where(open_, size[0] / long, 0.0)
        if fan.first:  # the crease that ends here stays one, but for the star point itself
            weight[0, 1:] = 0.0
        off = np.einsum("qxc,qxc->qx", tl, right) * weight
        by_line, by_left, by_right = (lr @ normal) * weight, -(tr @ normal) * weight, (tl @ normal) * weight
        # the unknowns: heights of the poles in the two rows beside each line
        number, held = {}, set() if fan.round else {(0, 0, 0)}

        def name(s, i, j):
            s %= k
            if i == 0 and j == 0:
                return 0, 0, 0
            if i == 0:
                s, i, j = (s + 1) % rings.lines, j, 0
            if j == 0:
                return ("line", s, i)
            return s, i, j

        if not fan.round:  # what the neighbours across the borders share stays
            held |= {("line", s, i) for s in (0, rings.lines - 1) for i in range(1, 4)}
        for s in range(k):
            for i in range(4):
                for spot in (name(s, i, 0), name(s, 0, i), name(s, i, 1), name(s, 1, i)):
                    if spot not in held and spot not in number:
                        number[spot] = len(number)
        if not number:
            return out
        table = np.zeros((len(lines), value.shape[0], len(number) + 1))  # (the last: held ones)
        at = lambda *spot: number.get(name(*spot), -1)  # noqa: E731
        for m, (one, two) in enumerate(zip(q.tolist(), before.tolist())):
            for i in range(4):
                table[m, :, at(one, i, 0)] += by_line[m] * slope[:, i] - 3 * by_left[m] * value[:, i]
                table[m, :, at(one, i, 1)] += 3 * by_left[m] * value[:, i]
                table[m, :, at(two, 1, i)] += 3 * by_right[m] * value[:, i]
                table[m, :, at(two, 0, i)] -= 3 * by_right[m] * value[:, i]
        a = table.reshape(-1, len(number) + 1)[:, :-1] * scale
        square = a.T @ a + cls.DAMPING**2 * np.eye(len(number))
        if not np.isfinite(square).all():
            return out
        height = np.append(np.linalg.solve(square, -(a.T @ off.ravel())) * scale, 0.0)
        if not np.abs(height).max() < cls.MOST * scale:  # (a small angle is better than a dent)
            return out
        for s in range(k):
            for i in range(4):
                for j in range(4):
                    if i < 2 or j < 2:
                        out[s, i, j] = height[at(s, i, j)] * normal
        return out


class Patch:
    """One B-spline patch: poles (nu, nv, 3), distinct knots u and v (cubic, each once, the ends four
    times), and where the cage's lines stand in them: across (in u) and up (in v)."""

    def __init__(self, poles, u, v, across, up):
        self.poles, self.u, self.v, self.across, self.up = poles, u, v, across, up


class Surface:
    """A cage worked out as patches. quads: its four-cornered faces (the cage's own, or those of one
    refinement when it has others: `source` says which face of the cage each lies on). patches,
    and the lines between them: see form_brep."""

    def __init__(self, cage, levels=LEVELS):
        if not cage.faces:
            raise fc.FormError(tr("The form has no faces."))
        self.cage, self.levels = cage, max(Smoothing.ROWS + 1, int(levels))
        plain = form_knots.plain(cage)
        source, base = plain.source, plain.cage
        while any(len(f) != 4 for f in base.faces) or self._folded(base):
            base, _w, below = fs.refine(base)
            source = source[below]
        self.base, self.source = base, source
        net = fs.Net.of(base)
        self.quads = Quads(net)
        self.held = set(np.nonzero(net.held)[0].tolist())
        self.fans, self.fan_of, self.sector = fans(self.quads, self.held)
        self.regular = np.array([f.regular for f in self.fans])[self.fan_of]
        self._cells(net)

    @staticmethod
    def _folded(cage):
        """A face that touches itself along an edge."""
        return any(len(set(f)) != len(f) for f in cage.edges().values())

    # ---------------------------------------------------------------- every cell's control points
    def _cells(self, net):
        finer, weights, _source = net.step()
        points, quads = weights(self.base.points), Quads(finer)
        nets = [plain_nets(quads, points)]
        corner = self.quads.faces.ravel()
        f = quads.faces
        self.spot = finer.limit()(points)[: net.count]  # each point's place on the surface
        # the knots round each cell, from its own corner: along its first side, and along its last
        one, two = quads.beyond
        first, own = 4 * np.arange(len(f)), quads.knot
        self.along, self.up = (
            np.stack([-one[low] - two[low], -one[low], 0.0 * own[side], own[side], own[side] + one[high],
                      own[side] + one[high] + two[high]], axis=1)
            for side, low, high in ((first, first + 3, first + 1), (first + 1, first, first + 2)))  # fmt: skip
        self.star_net = np.full(len(corner), -1)  # where a star side's ring cells begin
        self.star_disk, self.moves = {}, {}
        count = len(corner)
        k, beyond = self.quads.knot, self.quads.beyond[0]
        for number, fan in enumerate(self.fans):
            if fan.regular:
                continue
            rings = Rings.of(fan)
            disk = np.zeros((rings.size(2), 3))
            disk[0] = points[fan.point]
            for s, side in enumerate(fan.sides):
                i, whole = side % 4, 4 * (side // 4)
                # the refined cage's points on the face: its middle, the middles of its sides
                middle = f[whole + i, 2]
                sides = [f[whole + (i + j) % 4, 1] for j in range(4)]
                corners = [f[whole + (i + j) % 4, 0] for j in range(4)]
                for (a, b), p in (((1, 0), sides[0]), ((2, 0), corners[1]), ((0, 1), sides[3]),
                                  ((0, 2), corners[3]), ((1, 1), middle), ((2, 1), sides[1]),
                                  ((2, 2), corners[2]), ((1, 2), sides[2])):  # fmt: skip
                    disk[rings.at(s, a, b, 2)] = points[p]
            self.spot[fan.point] = rings.limit @ disk
            self.star_disk[number] = disk
            every = np.empty((self.levels - 1, rings.size(3), 3))
            after = [beyond[_next(side)] / k[side] for side in fan.sides]
            if not fan.round:
                last = fan.sides[-1]
                after.append(beyond[_next(_next(last))] / k[_before(last)])
            for level in range(self.levels - 1):
                step = rings.first_step(after) if level == 0 and set(after) != {1.0} else rings.step
                every[level] = step @ disk
                disk = every[level][rings.inner]
            made = every[:, rings.nets]  # (level, sector, cell, 4, 4, 3)
            for s, c, i, j, i1, j1, i2, j2 in rings.mirrored:
                made[:, s, c, i, j] = 2.0 * made[:, s, c, i1, j1] - made[:, s, c, i2, j2]
            moves = Smoothing.moves(fan, rings, made, self.spot[fan.point])
            self.spot[fan.point] += moves[0, 0, 0]
            moves[:, 0, 0] = 0.0
            for s, side in enumerate(fan.sides):
                self.moves[side] = moves[s]
            made = made.transpose(1, 0, 2, 3, 4, 5)  # (sector, level, cell, ...)
            for s, side in enumerate(fan.sides):
                self.star_net[side] = count + s * 3 * (self.levels - 1)
            nets.append(made.reshape(-1, 4, 4, 3))
            count += len(nets[-1])
        self.nets = np.concatenate(nets).reshape(-1, 16, 3)

    # ---------------------------------------------------------------- one rectangle of faces
    def _knots(self, lines, low, high):
        """The knots of a patch between these lines, halving towards a star point at either end."""
        small = 2.0 ** -np.arange(1.0, self.levels + 1)
        out = [lines]
        if low:
            out.append(lines[0] + small * (lines[1] - lines[0]))
        if high:
            out.append(lines[-1] - small * (lines[-1] - lines[-2]))
        t = np.sort(np.concatenate(out))
        # (a halved one may meet another: two stars at the ends of one face)
        return t[np.concatenate(([True], np.diff(t) > 1e-9 * (t[-1] - t[0])))]

    def lines(self, sides):
        """Where the ends of a row of sides stand in knots: 0 at its beginning."""
        return np.concatenate(([0.0], np.cumsum(self.quads.knot[np.asarray(sides, dtype=np.int64)])))

    def patch(self, grid):
        """The Patch of a rectangle of faces: grid[i, j] is the side along u at the bottom of cell
        (i, j). Star points may only lie at the rectangle's four corners."""
        grid = np.asarray(grid, dtype=np.int64)
        nu, nv = grid.shape
        turned = grid - grid % 4
        r = grid % 4
        star = [not self.regular[turned[i, j] + (r[i, j] + k) % 4]
                for (i, j), k in (((0, 0), 0), ((-1, 0), 1), ((-1, -1), 2), ((0, -1), 3))]  # fmt: skip
        across, up = self.lines(grid[:, 0]), self.lines(_next(grid[0]))
        u = self._knots(across, star[0] or star[3], star[1] or star[2])
        v = self._knots(up, star[0] or star[1], star[2] or star[3])
        nets, ku, kv, spans = self._look_up(grid, across, up, u, v, star)
        tu, tv = (np.concatenate(([t[0]] * 3, t, [t[-1]] * 3)) for t in (u, v))
        au = np.stack([tu[1:-3], tu[2:-2], tu[3:-1]], axis=1)  # the three knots of each pole
        av = np.stack([tv[1:-3], tv[2:-2], tv[3:-1]], axis=1)
        wu = blossom(np.broadcast_to(au[:, None, :], ku.shape[:2] + (3,)), ku)
        wv = blossom(np.broadcast_to(av[None, :, :], kv.shape[:2] + (3,)), kv)
        net = np.take_along_axis(self.nets[nets], TURNS[spans][..., None], axis=2)
        net = net.reshape(net.shape[:2] + (4, 4, 3))
        poles = np.einsum("ija,ijb,ijabc->ijc", wu, wv, net)
        for k, (i, j) in enumerate(((0, 0), (-1, 0), (-1, -1), (0, -1))):
            if star[k]:
                side = int(turned[i, j] + (r[i, j] + k) % 4)
                poles[i, j] = self.spot[self.fans[self.fan_of[side]].point]
                move = self.moves[side]
                if k == 0:
                    poles[:4, :4] += move
                elif k == 1:
                    poles[-4:, :4] += move.transpose(1, 0, 2)[::-1]
                elif k == 2:
                    poles[-4:, -4:] += move[::-1, ::-1]
                else:
                    poles[:4, -4:] += move.transpose(1, 0, 2)[:, ::-1]
        return Patch(poles, u, v, across, up)

    def _look_up(self, grid, across, up, u, v, star):
        """For each pole: a cell it can be read from (its control points, the six knots round it in u and in
        v, its turn)."""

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
            aside = (pi != 0) if ea == 0 else (pi != nu + 2)
            a[hit & aside] += 1 if ea == 0 else -1
            other = hit & ~aside & ((pj != 0) if eb == 0 else (pj != nv + 2))
            b[other] += 1 if eb == 0 else -1
        mu, mv = 0.5 * (u[a] + u[a + 1]), 0.5 * (v[b] + v[b + 1])
        ci = np.clip(np.searchsorted(across, mu) - 1, 0, len(across) - 2)
        cj = np.clip(np.searchsorted(up, mv) - 1, 0, len(up) - 2)
        lu = (mu - across[ci]) / (across[ci + 1] - across[ci])
        lv = (mv - up[cj]) / (up[cj + 1] - up[cj])
        qu, qv = lu > 0.5, lv > 0.5
        k = np.where(qv, np.where(qu, 2, 3), np.where(qu, 1, 0))
        side = grid[ci, cj]
        side = side - side % 4 + (side % 4 + k) % 4
        # the cell in the measure of its own corner: x along the side, y along the one before
        x = np.choose(k, (lu, lv, 1 - lu, 1 - lv))
        y = np.choose(k, (lv, 1 - lu, 1 - lv, lu))
        nets = side.copy()
        along, onward = self.along[side], self.up[side]
        ring = ~self.regular[side] & (np.maximum(x, y) < 0.5)
        if ring.any():
            level = np.ceil(-np.log2(np.maximum(x[ring], y[ring]))).astype(np.int64)
            level = np.minimum(level, self.levels)  # (the corner cell itself: its pole is set)
            h = 2.0**-level
            cx, cy = (x[ring] > h).astype(np.int64), (y[ring] > h).astype(np.int64)
            cell = np.where(cx == 1, np.where(cy == 1, 2, 0), 1)
            nets[ring] = self.star_net[side[ring]] + 3 * (level - 2) + cell
            step = np.arange(-2.0, 4.0)
            wide = (h * self.quads.knot[side[ring]])[:, None]
            along[ring], onward[ring] = (cx[:, None] + step) * wide, (cy[:, None] + step) * wide
        # turned into the patch's own directions
        k = k[..., None]
        low, high = across[ci][..., None], across[ci + 1][..., None]
        ku = np.choose(k, (low + along, high - onward[..., ::-1], high - along[..., ::-1], low + onward))
        low, high = up[cj][..., None], up[cj + 1][..., None]
        kv = np.choose(k, (low + onward, low + along, high - onward[..., ::-1], high - along[..., ::-1]))
        return nets, ku, kv, k[..., 0]

    def curve(self, chain):
        """(poles, knots) of the line along a row of sides, each beginning where the one before ends.
        Star points may only lie at its two ends."""
        grid = np.asarray(chain, dtype=np.int64).reshape(-1, 1)
        first, last = grid[0, 0], _next(grid[-1, 0])
        star = [not self.regular[first], not self.regular[last], False, False]
        across, up = self.lines(grid[:, 0]), self.lines(_next(grid[0]))
        u = self._knots(across, star[0], star[1])
        v = np.array([0.0, 2.0**-self.levels, 1.0]) * up[1]
        nets, ku, kv, turns = self._look_up(grid, across, up, u, v, star)
        nets, turns, ku, kv = nets[:, 0], turns[:, 0], ku[:, 0], kv[:, 0]
        t = np.concatenate(([u[0]] * 3, u, [u[-1]] * 3))
        wu = blossom(np.stack([t[1:-3], t[2:-2], t[3:-1]], axis=1), ku)
        wv = blossom(np.zeros((len(kv), 3)), kv)
        net = np.take_along_axis(self.nets[nets], TURNS[turns][..., None], axis=1)
        poles = np.einsum("ia,ib,iabc->ic", wu, wv, net.reshape(-1, 4, 4, 3))
        if star[0]:
            poles[0] = self.spot[self.fans[self.fan_of[first]].point]
            poles[:4] += self.moves[int(first)][:, 0]
        if star[1]:  # (seen from the last corner the line is the side before its own)
            poles[-1] = self.spot[self.fans[self.fan_of[last]].point]
            poles[-4:] += self.moves[int(last)][0, ::-1]
        return poles, u


# -------------------------------------------------------------------- which faces go together
class Layout:
    """The surface divided into regions: rectangles of faces (one patch each) and flat pieces of any
    outline (one plane each), and the lines between them.

    regions: ("patch", grid) or ("plane", [faces], origin, normal). loops: for each region its
    outlines, each a list of (chain number, along: the chain's own way or against it). chains: rows
    of sides. region_of: for each four-cornered face its region."""

    def __init__(self, surface, longest=LONGEST):
        self.s, q, self.longest = surface, surface.quads, longest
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
        """Flat neighbours become one plane, over a crease between them too: it folds nothing there (a box
        with all its lines creased had 24 faces, and its bottom four, instead of 6)."""
        q, spot = self.s.quads, self.s.spot[self.s.quads.faces]
        near = FLAT * (float(np.ptp(self.s.base.points, axis=0).max()) or 1.0)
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
                    if (q.twin[side] >= 0 and self.region_of[g] < 0 and g in flat
                            and flat[g][1] @ flat[face][1] > 0.5
                            and np.abs((spot[g] - flat[face][0]) @ flat[face][1]).max() <= 10 * near):  # fmt: skip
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
        if way in self._capped or (len(rows) if way == "v" else len(rows[0])) >= self.longest:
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
        cut = other != self.region_of[faces]  # (a rim too)
        start = q.faces.ravel()
        lines = np.zeros(len(s.base.points), dtype=np.int64)
        np.add.at(lines, start[cut], 1)
        rim = q.twin < 0
        np.add.at(lines, start[_next(np.nonzero(rim)[0])], 1)
        stop = lines != 2
        stop[start[~s.regular]] = True
        folded = q.border & ~cut  # (a crease in a plane ends the lines it meets: they may turn there)
        stop[start[folded]] = True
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
                g, passed = _next(g), 1
                while not cut[g]:
                    g, passed = _next(int(q.twin[g])), passed + 1
                if passed != 2:  # (two faces on this side: the outline runs straight on)
                    self.stop[q.faces.ravel()[g]] = True
            if loop:
                out.append(loop)
        return out
