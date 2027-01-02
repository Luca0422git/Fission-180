# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the smooth surface of a cage (no Qt, no FreeCAD: numpy only).

A Catmull-Clark surface: cubic B-splines wherever four faces meet at every point, smooth at star
points, sharp along creases, rims followed as cubic B-spline curves, corners of a rim and points
where three or more creases meet held in place. The lines of a cage may stand at uneven knots
(`Cage.knots`, what a line put in Exact or one that ends in a T point needs): away from star points the
surface is then the non-uniform B-spline surface (T. Sederberg, J. Zheng, D. Sewell, M. Sabin,
"Non-uniform recursive subdivision surfaces", SIGGRAPH 1998, for four faces a point); round star
points the lines are first made even (form_knots).

Each new point is a weighted sum of the cage's points, and the weights only depend on what is joined to
what: a Refined keeps them, so moving a point draws again without working out the rest (`places`)."""

import numpy as np

from . import form_cage as fc
from .i18n import tr


class Weights:
    """Sums of (point, weight): new places = the sum over each row."""

    def __init__(self, row, col, val, count):
        order = np.argsort(row, kind="stable")
        self.count = count
        self.row, self.col, self.val = row[order], col[order], val[order]

    @classmethod
    def of_rows(cls, rows):
        return cls(np.array([r for r, row in enumerate(rows) for _ in row], dtype=np.int64),
                   np.array([p for row in rows for p in row], dtype=np.int64),
                   np.array([w for row in rows for w in row.values()], dtype=float), len(rows))  # fmt: skip

    def __call__(self, points):
        points = np.asarray(points, dtype=float)
        out = np.empty((self.count, points.shape[1]))
        for d in range(points.shape[1]):
            out[:, d] = np.bincount(self.row, self.val * points[self.col, d], minlength=self.count)
        return out


# -------------------------------------------------------------------- cubic B-splines on uneven knots
def _vertex(a2, a1, b1, b2):
    """A line of points P-, P, P+ whose knots lie a1 before and b1 after P's, and a2 and b2 beyond those:
    the weights of P's new place when every stretch is halved (even ones: 1/8, 6/8, 1/8)."""
    return _blend(-0.5 * a1, 0.5 * b1, a2, a1, b1, b2)


def _on_curve(a2, a1, b1, b2):
    """The same for the place on the curve itself (even ones: 1/6, 4/6, 1/6)."""
    return _blend(0.0, 0.0, a2, a1, b1, b2)


def _blend(a, b, a2, a1, b1, b2):
    """The polar form f(0, a, b) as weights of f(-a1-a2, -a1, 0), f(-a1, 0, b1), f(0, b1, b1+b2)."""
    left = (b1 - a) / (b1 + a1 + a2)
    right = (a + a1) / (b1 + b2 + a1)
    low, high = (b1 - b) / (b1 + a1), (b + a1) / (b1 + a1)
    return low * left, low * (1.0 - left) + high * (1.0 - right), high * right


def _middle(before, own, after):
    """How much of the far end goes into the new point in the middle of a stretch (even: 1/2)."""
    return (before + 0.5 * own) / (before + own + after)


# -------------------------------------------------------------------- what touches what
class Net:
    """A cage as arrays. A side is a place in the row of all faces' corners: it runs from its corner
    (start) to the face's next one. next, before: the sides of the same face; twin: the side across,
    -1 on a rim; border: a rim or a crease; knot: its stretch of knots; quad: its face has four
    corners. held: the points that stay."""

    def __init__(self, start, face, next_, before, twin, border, knot, held, count):
        self.start, self.face, self.next, self.before = start, face, next_, before
        self.twin, self.border, self.knot, self.held, self.count = twin, border, knot, held, count
        self.faces = int(face[-1]) + 1 if len(face) else 0
        self.size = np.bincount(face, minlength=self.faces)
        self.quad = self.size[face] == 4
        sides = np.arange(len(start))
        first = (twin < 0) | (sides < twin)  # (each edge once, in the order Cage.edges() finds them)
        number = np.cumsum(first) - 1
        self.edge_side = sides[first]
        self.edge = np.where(first, number, number[np.where(twin < 0, 0, twin)])
        self.edges = len(self.edge_side)

    @classmethod
    def of(cls, cage):
        size = np.array([len(f) for f in cage.faces], dtype=np.int64)
        face = np.repeat(np.arange(len(size)), size)
        start = np.array([p for f in cage.faces for p in f], dtype=np.int64)
        sides, end = np.arange(len(start)), np.cumsum(size)
        first = (end - size)[face]
        next_ = np.where(sides + 1 == end[face], first, sides + 1)
        before = np.where(sides == first, end[face] - 1, sides - 1)
        n = len(cage.points)
        there, back = start * n + start[next_], start[next_] * n + start
        order = np.argsort(there, kind="stable")
        found = order[np.clip(np.searchsorted(there[order], back), 0, len(there) - 1)]
        twin = np.where(there[found] == back, found, -1)
        sharp = np.array([k for a, b in cage.creases for k in (a * n + b, b * n + a)], dtype=np.int64)
        border = (twin < 0) | np.isin(there, sharp)
        knot = np.ones(len(start))
        if cage.knots:
            names = np.array([k for a, b in cage.knots for k in (a * n + b, b * n + a)], dtype=np.int64)
            values = np.repeat(np.array(list(cage.knots.values()), dtype=float), 2)
            order = np.argsort(names)
            at = order[np.clip(np.searchsorted(names[order], there), 0, len(names) - 1)]
            knot = np.where(names[at] == there, values[at], 1.0)
        net = cls(start, face, next_, before, twin, border, knot, np.zeros(n, dtype=bool), n)
        net.held = net._held(cage.corners)
        return net

    def ends(self):
        """How many sharp lines run out of each point."""
        side = np.nonzero(self.border)[0]
        rim = side[self.twin[side] < 0]
        return (np.bincount(self.start[side], minlength=self.count)
                + np.bincount(self.start[self.next[rim]], minlength=self.count))  # fmt: skip

    def _held(self, corners):
        """The points that stay where they are: marked corners, ends and crossings of creases, and the
        corners of a rim (one face only)."""
        held = self.ends() > 2
        held[list(corners)] = True
        rim = np.zeros(self.count, dtype=bool)
        out = np.nonzero(self.twin < 0)[0]
        rim[self.start[out]] = rim[self.start[self.next[out]]] = True
        return held | (rim & (np.bincount(self.start, minlength=self.count) == 1))

    # ---------------------------------------------------------------- stretches of knots
    def beyond(self):
        """(b1, b2) for each side: the stretch of knots across it, in the face on its other side, and
        the one after that. A border mirrors what lies before it."""
        if not hasattr(self, "_beyond"):
            k, next_ = self.knot, self.next
            own = k[next_]
            twin = np.where(self.twin < 0, 0, self.twin)
            over = ~self.border & self.quad[twin] & self.quad
            one = np.where(over, k[next_[twin]], own)
            far, facing = next_[next_[twin]], next_[next_]
            two = np.where(over, one[far], np.where(self.quad, one[facing], own))
            self._beyond = one, two
        return self._beyond

    def even(self):
        return bool((self.knot == self.knot[0]).all()) if len(self.knot) else True

    # ---------------------------------------------------------------- one step
    def step(self):
        """(finer Net, Weights, the face each new face lies on): the new points are the old ones in their
        order, then one for each edge, then one for each face."""
        sides = np.arange(len(self.start))
        start, next_, before, twin = self.start, self.next, self.before, self.twin
        k, one = self.knot, self.beyond()[0]
        row, col, val = [], [], []

        def add(r, c, v):
            row.append(r)
            col.append(c)
            val.append(np.broadcast_to(v, r.shape))

        mean = 1.0 / self.size[self.face]
        # the middle of each face: corner by corner, how near it is in the two directions
        ahead = np.where(self.quad, 1.0 - _middle(one[before], k, one[next_]), 0.0)
        back = np.where(self.quad, _middle(one[next_[next_]], k[before], one), 0.0)
        middle = np.where(self.quad, ahead * back, mean)
        add(self.count + self.edges + self.face, start, middle)
        # the edges
        h = self.edge_side
        t = np.where(twin[h] < 0, 0, twin[h])
        sharp = self.border[h]
        far = _middle(one[before[h]], k[h], one[next_[h]])
        other = _middle(one[before[t]], k[t], one[next_[t]])
        both = (twin[h] >= 0) & self.quad[h] & self.quad[t]
        far = np.where(both, 0.5 * (far + 1.0 - other), np.where(self.quad[h], far, 0.5))
        at = self.count + np.arange(self.edges)
        e = np.nonzero(sharp)[0]
        add(at[e], start[h[e]], 1.0 - far[e])
        add(at[e], start[next_[h[e]]], far[e])
        e = np.nonzero(~sharp & both)[0]
        s, o, w = h[e], t[e], far[e]
        low, own, high = _vertex(one[next_[next_[o]]], k[next_[o]], k[next_[s]], one[next_[next_[s]]])
        add(at[e], start[s], own * (1.0 - w))
        add(at[e], start[next_[s]], own * w)
        add(at[e], start[before[s]], high * (1.0 - w))
        add(at[e], start[next_[next_[s]]], high * w)
        add(at[e], start[next_[next_[o]]], low * (1.0 - w))
        add(at[e], start[before[o]], low * w)
        e = np.nonzero(~sharp & ~both)[0]
        if len(e):  # (beside a face of three, five or more corners: the even rule)
            add(at[e], start[h[e]], 0.25)
            add(at[e], start[next_[h[e]]], 0.25)
            for side in (h[e], t[e]):
                go, size = side, self.size[self.face[side]]
                for turn in range(int(self.size.max())):
                    use = turn < size
                    add(at[e][use], start[go[use]], 0.25 * mean[side[use]])
                    go = next_[go]
        self._points(add, _vertex, False)
        weights = Weights(np.concatenate(row), np.concatenate(col), np.concatenate(val),
                          self.count + self.edges + self.faces)  # fmt: skip
        # the finer net: at each corner one face: corner, middle of its side, middle, side before
        new = np.empty((len(start), 4), dtype=np.int64)
        new[:, 0], new[:, 1] = start, self.count + self.edge
        new[:, 2], new[:, 3] = self.count + self.edges + self.face, self.count + self.edge[before]
        four = 4 * sides
        across = np.empty((len(start), 4), dtype=np.int64)
        across[:, 0] = np.where(twin < 0, -1, 4 * next_[twin] + 3)
        across[:, 1], across[:, 2] = 4 * next_ + 2, 4 * before + 1
        across[:, 3] = np.where(twin[before] < 0, -1, 4 * twin[before])
        border = np.zeros((len(start), 4), dtype=bool)
        border[:, 0], border[:, 3] = self.border, self.border[before]
        knot = np.empty((len(start), 4))
        knot[:, 0] = knot[:, 2] = 0.5 * k
        knot[:, 1] = knot[:, 3] = 0.5 * k[before]
        whole = (four[:, None] + np.arange(4)).ravel()
        held = np.zeros(weights.count, dtype=bool)
        held[: self.count] = self.held
        finer = Net(new.ravel(), np.repeat(sides, 4), whole - whole % 4 + (whole + 1) % 4,
                    whole - whole % 4 + (whole + 3) % 4, across.ravel(), border.ravel(), knot.ravel(),
                    held, weights.count)  # fmt: skip
        return finer, weights, self.face

    def _points(self, add, rule, limit):
        """The rows of the points themselves: their new places, or (limit) their places on the surface."""
        start, next_, before, k = self.start, self.next, self.before, self.knot
        one, two = self.beyond()
        ends = self.ends()
        valence = np.bincount(start, minlength=self.count)
        p = np.nonzero(self.held)[0]
        add(p, p, 1.0)
        # on a crease or a rim: along it
        creased = ~self.held & (ends == 2)
        side = np.nonzero(self.border)[0]
        rim = side[self.twin[side] < 0]
        point = np.concatenate([start[side], start[next_[rim]]])
        away = np.concatenate([start[next_[side]], start[rim]])
        near = np.concatenate([k[side], k[rim]])
        after = np.concatenate([one[next_[side]], one[before[rim]]])
        use = creased[point]
        point, away, near, after = point[use], away[use], near[use], after[use]
        order = np.argsort(point, kind="stable")
        point, away, near, after = (v[order].reshape(-1, 2) for v in (point, away, near, after))
        low, own, high = rule(after[:, 0], near[:, 0], near[:, 1], after[:, 1])
        add(point[:, 0], away[:, 0], low)
        add(point[:, 0], point[:, 0], own)
        add(point[:, 0], away[:, 1], high)
        # inside, four faces: the two directions one after the other
        smooth = ~self.held & (ends < 2)
        plain = smooth & (ends == 0) & (valence == 4)
        plain &= np.bincount(start, self.quad, minlength=self.count) == 4
        use = np.nonzero(plain[start])[0]
        # each of the four faces gives its corner across, half of its two sides, a quarter of the point
        x = rule(two[before[use]], one[before[use]], k[use], one[next_[use]])
        y = rule(two[use], one[use], k[before[use]], one[next_[next_[use]]])
        at = start[use]
        add(at, start[next_[next_[use]]], x[2] * y[2])
        add(at, start[next_[use]], x[2] * y[1])  # (along its own side; the other three do theirs)
        add(at, at, 0.25 * x[1] * y[1])
        # the others: Catmull and Clark's rule for n faces
        use = np.nonzero((smooth & ~plain)[start])[0]
        if not len(use):
            return
        at, n = start[use], valence[start[use]].astype(float)
        if limit:
            tail = ends[at] == 1
            whole = n * (n + 5.0)
            own, line, across = n * n / whole, 4.0 / whole, 1.0 / whole
            for count in np.unique(valence[at[tail]]).tolist():
                self._dart(add, use[tail & (n == count)], count)
            some = ~tail
            self._star(add, use[some], own[some] / n[some], line[some], across[some])
            return
        four = (np.bincount(start, ~self.quad, minlength=self.count) == 0)[at]
        whole = n * n
        self._star(add, use[four], ((1.0 - 1.75 / n) / n)[four], (1.5 / whole)[four], (0.25 / whole)[four])
        use, at, n = use[~four], at[~four], n[~four]
        add(at, at, (1.0 - 2.0 / n) / n)
        add(at, start[next_[use]], 1.0 / (n * n))
        go, size = use, self.size[self.face[use]]
        for turn in range(int(size.max()) if len(size) else 0):
            some = turn < size
            add(at[some], start[go[some]], 1.0 / (size * n * n)[some])
            go = next_[go]

    def _star(self, add, use, own, line, across):
        """A star point's row, face by face: `own` of itself, `line` of each point next to it, `across` of
        each across a face. Those weights are for even lines; the next lines out may stand elsewhere, and
        the points are then first turned into the even ones (form_knots explains it)."""
        start, next_, k, one = self.start, self.next, self.knot, self.beyond()[0]
        at = start[use]
        x = (2.0 * k[use] + one[next_[use]]) / (3.0 * k[use])
        up = k[self.before[use]]
        y = (2.0 * up + one[next_[next_[use]]]) / (3.0 * up)
        f = across / (x * y)
        half = 0.5 * line
        add(at, at, own - half * ((1 - x) / x + (1 - y) / y) + f * (1 - x) * (1 - y))
        add(at, start[next_[use]], half / x - f * (1 - y))
        add(at, start[self.before[use]], half / y - f * (1 - x))
        add(at, start[next_[next_[use]]], f)

    def _dart(self, add, use, n):
        """The place on the surface of points where a crease ends, n faces round each."""
        start, next_ = self.start, self.next
        own, lines, across = dart_limit(n)
        first = use[self.border[use]]  # the side along the crease
        go = first
        for i in range(n):
            at = start[go]
            add(at, at, np.full(len(at), own / n))
            add(at, start[next_[go]], np.full(len(at), lines[i]))
            add(at, start[next_[next_[go]]], np.full(len(at), across[i]))
            go = self.twin[self.before[go]]

    def limit(self):
        """Weights of the points' places on the surface itself (four-cornered faces only)."""
        row, col, val = [], [], []

        def add(r, c, v):
            row.append(r)
            col.append(c)
            val.append(np.broadcast_to(v, r.shape))

        self._points(add, _on_curve, True)
        return Weights(np.concatenate(row), np.concatenate(col), np.concatenate(val), self.count)


_DARTS = {}


def dart_limit(n):
    """Where the end of a crease lies on the surface: (its own weight, those of its n lines, the
    crease first, those of the n corners across): the row the step round it settles to."""
    if n not in _DARTS:
        step = np.zeros((2 * n + 1, 2 * n + 1))
        step[0, 0] = 1.0 - 1.75 / n
        step[0, 1 : n + 1], step[0, n + 1 :] = 1.5 / (n * n), 0.25 / (n * n)
        for i in range(n):
            line, corner = step[1 + i], step[n + 1 + i]
            if i == 0:
                line[0] = line[1] = 0.5
            else:
                line[0] = line[1 + i] = 3 / 8.0
                line[1 + (i + 1) % n] += 1 / 16.0
                line[1 + (i - 1) % n] += 1 / 16.0
                line[n + 1 + i] = line[n + 1 + (i - 1) % n] = 1 / 16.0
            corner[0] = corner[n + 1 + i] = 0.25
            corner[1 + i] += 0.25
            corner[1 + (i + 1) % n] += 0.25
        row = np.linalg.matrix_power(step, 256)[0]
        _DARTS[n] = float(row[0]), row[1 : n + 1], row[n + 1 :]
    return _DARTS[n]


# -------------------------------------------------------------------- for cages
def refine(cage):
    """(finer cage, Weights, the face of `cage` each new face lies on): one step. The new points are
    the cage's own points in their order, then one for each edge (in cage.edges() order), then one
    for each face. A cage with T points: of the cage form_knots.plain() makes of it."""
    if cage.tees:
        raise fc.FormError("A form with T points is made plain first (form_knots.plain).")  # no-tr
    net = Net.of(cage)
    finer, weights, source = net.step()
    names, count = list(cage.edges()), len(cage.points)
    creases = []
    for i, e in enumerate(names):
        if e in cage.creases:
            creases += [(e[0], count + i), (e[1], count + i)]
    knots = {}
    if cage.knots:
        a, b = finer.start, finer.start[finer.next]
        knots = {(x, y): k for x, y, k in zip(a.tolist(), b.tolist(), finer.knot.tolist()) if x < y}
        knots.update({(y, x): k for x, y, k in zip(a.tolist(), b.tolist(), finer.knot.tolist()) if x > y})
    corners = set(np.nonzero(net.held)[0].tolist()) & cage.corners
    out = fc.Cage(weights(cage.points), finer.start.reshape(-1, 4).tolist(), creases, corners, knots=knots)
    return out, weights, source


def insert(cage, edges, at=0.5):
    """Insert Edge, Exact: see form_knots.insert."""
    from . import form_knots

    return form_knots.insert(cage, edges, at)


def limit(cage):
    """Weights of the cage's points' places on the surface itself: for a cage of four-cornered faces
    only (after one refine() every cage is)."""
    return Net.of(cage).limit()


class Refined:
    """The surface of a cage as small four-sided faces, `levels` steps finer, every point on the
    surface itself. quads: (m, 4) point numbers. source: the cage's face under each. lines: the
    cage's own edges as rows of points along the surface. places(points): the same surface for
    other places of the cage's points, quickly (what a drag calls)."""

    def __init__(self, cage, levels=2):
        from . import form_knots

        if not cage.faces:
            raise fc.FormError(tr("The form has no faces."))
        plain = form_knots.plain(cage)
        self.levels, self._steps = max(1, int(levels)), list(plain.weights)
        net, source, chains = Net.of(plain.cage), plain.source, plain.lines
        numbers = {e: i for i, e in enumerate(plain.cage.edges())}
        rows, order = [], list(chains)
        for e in order:  # each line as its edges and which way they run
            line = chains[e]
            rows.append([(numbers[fc.edge(a, b)], a < b) for a, b in zip(line, line[1:])])
        ends = list(plain.cage.edges())
        lines = {}
        # the edges' own points, step by step: the halves of a side are the finer net's sides 4 h
        # (from its corner to its middle) and 4 next + 3 (from its middle to the next corner)
        first = net.edge_side
        flip = np.array([net.start[s] != e[0] for s, e in zip(first.tolist(), ends)])
        along = np.stack([net.start[first], net.start[net.next[first]]], axis=1)
        side = first
        for _ in range(self.levels):
            half = net.count + net.edge[side.reshape(len(first), -1)]
            longer = np.empty((len(first), 2 * along.shape[1] - 1), dtype=np.int64)
            longer[:, ::2], longer[:, 1::2] = along, half
            s = side.reshape(len(first), -1)
            two = np.stack([4 * s, 4 * net.next[s] + 3], axis=2).reshape(-1)
            net, weights, below = net.step()
            two = two.reshape(len(first), -1)
            along, side = longer, two
            self._steps.append(weights)
            source = source[below]
        for e, row in zip(order, rows):
            line = []
            for number, up in row:
                points = along[number]
                if bool(flip[number]) == up:
                    points = points[::-1]
                line += points[1:].tolist() if line else points.tolist()
            lines[e] = line
        self._steps.append(net.limit())
        self.quads = net.start.reshape(-1, 4)
        self.source, self.lines = source, lines
        self.points = self.places(cage.points)

    def places(self, points):
        for weights in self._steps:
            points = weights(points)
        return points

    def sums(self, rows):
        """What the points `rows` of the surface are made of, as three lists: (which of `rows`, the cage's
        point, its weight), each pair once. (Some 20 for each: a table of them all would be nearly empty.)"""
        row, col, val = np.arange(len(rows)), np.asarray(rows, dtype=np.int64), np.ones(len(rows))
        for weights in reversed(self._steps):
            first = np.searchsorted(weights.row, np.arange(weights.count + 1))
            many = first[col + 1] - first[col]
            at = np.repeat(first[col] - np.cumsum(many) + many, many) + np.arange(many.sum())
            row, val = np.repeat(row, many), np.repeat(val, many) * weights.val[at]
            wide = int(weights.col.max()) + 1
            name, back = np.unique(row * wide + weights.col[at], return_inverse=True)
            row, col, val = name // wide, name % wide, np.bincount(back, val, minlength=len(name))
        return row, col, val

    def volume(self):
        """mm3 inside (a closed cage), from the small faces: tests compare with it."""
        a, b, c, d = (self.points[self.quads[:, i]] for i in range(4))
        one = np.einsum("ij,ij->i", a, np.cross(b, c)) + np.einsum("ij,ij->i", a, np.cross(c, d))
        return float(one.sum() / 6.0)
