# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: T points and lines at uneven knots (no Qt, no FreeCAD: numpy only).

A line of the cage may end in the middle of a face's side (a T point). The surface is then that of the
T-spline (T. Sederberg, J. Zheng, A. Bakenov, A. Nasri, "T-splines and T-NURCCs", SIGGRAPH 2003): the
line runs on through the rest of the body without anybody seeing it, and each row of points it crosses
gets the point it needs by knot insertion (W. Boehm, 1980), which leaves the surface there as it was.
`plain` does that when the surface is worked out: a cage without T points, and the sums that give its
points from the person's.

For this the lines have knots. Every edge covers a stretch of them (Cage.knots; 1 when nobody said
otherwise); edges across a face from each other cover the same; the two halves of a side with a T point
together as much as the side. Round a star point (three, five or more edges) all edges must cover
the same: where they do not, `plain` halves the lines round it by Catmull and Clark's own rule (`halve`)
until they do: the star point's place always counts for the widest line round it.

`insert` is Insert Edge's "Exact": lines beside picked edges, the surface as it was (but beside star
points, where no B-spline rule exists: it changes a little there)."""

import numpy as np

from . import form_cage as fc
from .form_subdiv import _blend
from .i18n import tr

SAME = 1e-7  # of a side: two places nearer than this are one
TOO_NEAR = (tr("Other lines end or stand too near for Exact to keep the surface there. Use Simple."))
MOST = 10  # a cage grows to this many times its faces (and 200) at most: see plain()


class _Wait(Exception):
    """The row runs over a T point whose own line has to go on first."""

    def __init__(self, point):
        super().__init__(point)
        self.point = point


class _Star(Exception):
    """A star point has to be halved before a second line comes between it and its first one."""

    def __init__(self, point):
        super().__init__(point)
        self.point = point


class _TooMany(Exception):
    """The lines do not fit together: plain() takes the T points as corners, beside() says no."""


class Plain:
    """cage: without T points, every face with four corners when it had to be changed. weights: the
    Weights that give its points from the first cage's, one after the other ([]: they are the same).
    source: the first cage's face under each face. lines: each of the first cage's edges as points.
    nearly: the T points count as corners here (see plain)."""

    def __init__(self, cage, weights, source, lines, nearly=False):
        self.cage, self.weights, self.source, self.lines = cage, weights, source, lines
        self.nearly = nearly


# -------------------------------------------------------------------- how much each edge covers
def stretches(cage):
    """{edge: its stretch of knots}, the same for edges across a face from each other. Also for the gap
    between two T points that faces on both banks of a side have there, which is nobody's edge."""
    names = list(cage.edges())
    names += _gaps(cage)
    number = {e: i for i, e in enumerate(names)}
    parent = list(range(len(names)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for face in cage.faces:
        sides = [number[fc.edge(a, b)] for a, b in zip(face, face[1:] + face[:1])]
        pairs = ((0, 2), (1, 3)) if len(sides) == 4 else [(0, i) for i in range(1, len(sides))]
        for i, j in pairs:
            parent[root(sides[i])] = root(sides[j])
    said = {}
    for e, k in cage.knots.items():
        if e in number and k > 0:
            said.setdefault(root(number[e]), []).append(k)
    value = {c: float(np.mean(ks)) for c, ks in said.items()}
    whole = []  # (class of a side, classes of its pieces)
    for (a, b), points in cage.split_sides().items():
        chain = [a, *points, b]
        pieces = [fc.edge(p, q) for p, q in zip(chain, chain[1:])]
        if (a, b) in number and all(e in number for e in pieces):
            whole.append((root(number[(a, b)]), [root(number[e]) for e in pieces]))
    classes = {root(i) for i in range(len(names))}
    while len(value) < len(classes):
        known = len(value)
        for side, pieces in whole:
            free = [c for c in pieces if c not in value]
            have = sum(value[c] for c in pieces if c in value)
            if side in value and free:
                left = value[side] - have
                for c in free:
                    value[c] = max(left, 0.25 * value[side]) / len(free)
            elif side not in value and not free:
                value[side] = have
        if len(value) > known:
            continue
        inner = {c for _side, pieces in whole for c in pieces}
        open_ = sorted(classes - set(value))
        value[next((c for c in open_ if c not in inner), open_[0])] = 1.0
    return {e: value[root(i)] for e, i in number.items()}


def _gaps(cage):
    """The pieces between neighbours on sides with T points that no face has as a side."""
    edges, out = cage.edges(), {}
    for (a, b), points in cage.split_sides().items():
        chain = [a, *points, b]
        for p, q in zip(chain, chain[1:]):
            if fc.edge(p, q) not in edges:
                out[fc.edge(p, q)] = True
    return list(out)


# -------------------------------------------------------------------- a cage being cut
class _Mesh:
    """Faces that can be cut. go[a][b]: the face with the side a -> b. rows: each point as {point of
    the first cage: weight}. line_of: which of the first cage's edges a piece belongs to."""

    def __init__(self, cage, knots, lines=None):
        self.cage, self.knots = cage, dict(knots)
        self.faces = [list(f) for f in cage.faces]
        self.source = list(range(len(self.faces)))
        self.go = [{} for _ in cage.points]
        for n, face in enumerate(self.faces):
            self._enter(n, face)
        self.rows = [{i: 1.0} for i in range(len(cage.points))]
        self.tees, self.sharp = dict(cage.tees), set(cage.creases)
        self.sides = {}  # {side: [its T points from its first end]}
        for side, points in cage.split_sides().items():
            self.sides[side] = list(points)
            chain = [side[0], *points, side[1]]
            pieces = [fc.edge(p, q) for p, q in zip(chain, chain[1:])]
            if side in self.sharp or all(e in self.sharp for e in pieces):
                self.sharp.add(side)
                self.sharp.update(pieces)
        self.corners = set(cage.corners)
        self.lines = {e: list(e) for e in cage.edges()} if lines is None else lines
        self.line_of = {}
        for e, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                self.line_of.setdefault(fc.edge(p, q), set()).add(e)
        for side, points in cage.split_sides().items():
            chain = [side[0], *points, side[1]]
            self.lines[side] = chain
            for p, q in zip(chain, chain[1:]):
                self.line_of.setdefault(fc.edge(p, q), set()).add(side)
        self.loose = set()  # T points whose own line cannot go first
        # star points: how far apart the lines were round each when its own place was set
        self.wide, self.busy = {}, set()  # (busy: being halved just now)
        for v in range(len(self.go)):
            if self.go[v] and v not in self.tees and self.special(v):
                self.wide[v] = max(self.knot(v, x) for x in self.ring(v)[0])
        # and what stands round them on an even ring that wide: no cut changes it, only halve() does.
        # beside: the point next to each on each of its lines, in the order of `even`
        self.even, self.beside = {}, {}
        for v in list(self.wide):
            try:
                rows, there = self._even(v)
            except (_Wait, fc.FormError, np.linalg.LinAlgError):
                # (T points crowd round it, or a face beside it has not four corners: as it is)
                self.exact = False
                ring, closed = self.ring(v)
                k = len(ring) if closed else len(ring) - 1
                faces = [self.faces[self.go[v].get(x, self.go[v].get((self.stretch(v, x) or [x])[-1]))]
                         for x in ring[:k]]  # fmt: skip
                across = [f[(f.index(v) + 2) % len(f)] for f in faces]
                self.even[v] = [self.rows[x] for x in (v, *ring, *across)]
                self.beside[v] = ring
            else:
                self.even[v], self.beside[v] = rows, there[2]
        self.exact = True  # did every row have what the rule needs
        self.limit = MOST * len(self.faces) + 200
        self.done = 0

    def _enter(self, n, face):
        for a, b in zip(face, face[1:] + face[:1]):
            self.go[a][b] = n

    def _replace(self, n, new):
        """Face n becomes these faces."""
        old = self.faces[n]
        for a, b in zip(old, old[1:] + old[:1]):
            if self.go[a].get(b) == n:
                del self.go[a][b]
        self.faces[n] = new[0]
        self._enter(n, new[0])
        for face in new[1:]:
            self.faces.append(face)
            self.source.append(self.source[n])
            self._enter(len(self.faces) - 1, face)

    # ---------------------------------------------------------------- round a point
    def stretch(self, a, b):
        """The side with T points that a and b lie on next to each other, or whose two ends they are, as
        points from a's end to b's; None when the edge is an ordinary one."""
        for side in (fc.edge(a, b), self.tees.get(a), self.tees.get(b)):
            on = self.sides.get(side) if side is not None else None
            if on:
                line = [side[0], *on, side[1]]
                if a in line and b in line:
                    i, j = line.index(a), line.index(b)
                    if abs(i - j) in (1, len(line) - 1):
                        return line if i < j else line[::-1]
        return None

    def near(self, v, x):
        """The next point from v on the edge towards x: x, or the first T point on that side."""
        on = self.sides.get(fc.edge(v, x))
        return x if not on else (on[0] if v < x else on[-1])

    def face_on(self, v, x):
        """The face on the left of the way from v to x, whichever of its names it has the side under."""
        face = self.go[v].get(x)
        if face is None:
            line = self.stretch(v, x)
            if line is not None:
                face = self.go[line[0]].get(line[-1])
                if face is None and v == line[0]:
                    face = self.go[v].get(line[1])
        return face

    def ring(self, v):
        """(the next points on the lines out of v, counter-clockwise, closed: all the way round)."""
        out = [self.near(v, x) for x in self.go[v]]
        first = next((x for x in out if self.face_on(x, v) is None), None)
        closed = first is None
        if closed:
            first = out[0]
        ring, x = [first], first
        while True:
            n = self.go[v].get(x)
            if n is None:
                line = self.stretch(v, x)
                n = self.go[v].get(line[-1]) if line is not None and line[0] == v else None
            if n is None or len(ring) > len(self.go[v]) + 1:
                break
            face = self.faces[n]
            x = self.near(v, face[face.index(v) - 1])
            if x == first:
                break
            ring.append(x)
        return ring, closed

    def is_sharp(self, a, b):
        return (fc.edge(a, b) in self.sharp or self.face_on(a, b) is None
                or self.face_on(b, a) is None)  # fmt: skip

    def special(self, v):
        """A star point: the surface beside it is no B-spline surface."""
        ring, closed = self.ring(v)
        sharp = [self.is_sharp(v, x) for x in ring]
        held = v in self.corners or sum(sharp) > 2 or (not closed and len(ring) == 2)
        if held:  # (every face between two creases of its own)
            return not all(sharp)
        if not closed:
            return len(ring) != 3
        if sum(sharp) == 2:
            return len(ring) != 4 or sharp[0] != sharp[2]
        return len(ring) != 4 or any(sharp)

    def along(self, before, v):
        """The point after v on the line that comes from `before`, or None: the line's surface ends at
        v (a crease or a rim across it), or v is a star point: the row is mirrored there."""
        if v in self.tees:
            a, b = self.tees[v]
            chain = [a, *self.sides[(a, b)], b]
            i = chain.index(v)
            if before == chain[i - 1]:
                return chain[i + 1]
            if before == chain[i + 1]:
                return chain[i - 1]
            if v in self.loose:
                self.exact = False
                return None
            raise _Wait(v)
        ring, closed = self.ring(v)
        if self.special(v):
            return None
        if before not in ring:
            self.exact = False
            return None
        i = ring.index(before)
        if not closed:
            if len(ring) == 3 and i != 1:
                return None if self.is_sharp(v, ring[1]) else ring[2 - i]
            return None
        if self.is_sharp(v, ring[(i + 1) % 4]):
            return None
        return ring[(i + 2) % 4]

    def knot(self, a, b):
        k = self.knots.get(fc.edge(a, b))
        if k is None:  # (T points of both banks so mixed up that nobody knows this gap)
            raise _TooMany()
        return k

    def _clear(self, v, first):
        """Raises _Star when v is a star point and a line stands nearer to it than its ring is wide."""
        if first < self.wide.get(v, 0.0) * (1.0 - SAME):
            if v not in self.busy:
                raise _Star(v)
            self.exact = False

    def _alike(self, a, b):
        """Raises _Wait when a line beside a, along a-b, ends before it comes past b: only points with the
        same lines beside them can be added up, so that one runs on first."""
        if self.is_sharp(a, b):
            return
        for near, far, left in ((a, b, True), (b, a, True), (a, b, False), (b, a, False)):
            ring, closed = self.ring(near)
            if far not in ring:
                continue
            i, n = ring.index(far), len(ring)
            j = i + 1 if left else i - 1
            if not closed and not 0 <= j < n:
                continue
            t = ring[j % n]
            side = self.tees.get(t)
            # (its line ends on the way across from `near`, towards the face beside a-b)
            if side is not None and near in (side[0], *self.sides[side], side[1]) and t not in self.loose:
                m = self.face_on(near, far) if left else self.face_on(far, near)
                if m is not None and t not in self.faces[m] and self._coarse(t) == m:
                    raise _Wait(t)

    def _coarse(self, t):
        """The face a T point lies on a side of."""
        a, b = self.tees[t]
        n = self.go[a].get(b)
        return self.go[b].get(a) if n is None or t in self.faces[n] else n

    # ---------------------------------------------------------------- a new point on an edge
    def row(self, d, c, part):
        """What a point on the edge d-c, `part` of its knots from d, is by knot insertion along its row, and
        what becomes of d and c: (its sum, {d or c: its new sum})."""
        own, at = self.knot(d, c), part * self.knot(d, c)
        self._alike(d, c)
        sides = []
        for near, far in ((d, c), (c, d)):
            p = self.along(far, near)
            if p is None:
                self._clear(near, own)
                sides.append((None, own, own))
                continue
            self._alike(near, p)
            one = self.knot(near, p)
            q = self.along(near, p)
            if p in self.wide:
                self._clear(p, one)
                sides.append((self._seen(p, near), one, one))
            else:
                sides.append((self.rows[p], one, one if q is None else self.knot(p, q)))
        (p, d1, d2), (q, c1, c2) = sides
        far = (at + d1) / (d1 + own + c1)
        rows = self.rows
        one, two = (self._seen(v, w) if v in self.wide else rows[v] for v, w in ((d, c), (c, d)))
        new = _mix(one, 1.0 - far, two, far)
        moved = {}
        if p is not None:
            keep = (at + d1 + d2) / (own + d1 + d2)
            moved[d] = _mix(p, 1.0 - keep, rows[d], keep)
        if q is not None:
            go = at / (own + c1 + c2)
            moved[c] = _mix(rows[c], 1.0 - go, q, go)
        return new, moved

    def put(self, d, c, part, sums):
        """The point goes in (row() said what it is). -> its number."""
        own, at = self.knot(d, c), part * self.knot(d, c)
        rows, (new, moved) = self.rows, sums
        for v, row in moved.items():
            rows[v] = row
        number = len(rows)
        rows.append(new)
        self.go.append({})
        whole = fc.edge(d, c)
        first, second = fc.edge(d, number), fc.edge(number, c)
        self.knots[first], self.knots[second] = at, own - at
        for v, x in ((d, c), (c, d)):
            if v in self.beside:
                self.beside[v] = [number if y == x else y for y in self.beside[v]]
        if whole in self.sharp:
            self.sharp |= {first, second}
        for name in self.line_of.pop(whole, ()):
            line = self.lines[name]
            i = next(i for i, pair in enumerate(zip(line, line[1:])) if fc.edge(*pair) == whole)
            line.insert(i + 1, number)
            for piece in (first, second):
                self.line_of.setdefault(piece, set()).add(name)
        return number

    def find(self, a, b, part):
        """Where the place `part` of the way (in knots) from a to b, a side of a face, is: a point that is
        there, or (the two points it lies between, how far between them, what it is: row())."""
        side = fc.edge(a, b)
        chain = [side[0], *self.sides.get(side, ()), side[1]]
        if side[0] != a:
            chain.reverse()
        steps = [self.knot(p, q) for p, q in zip(chain, chain[1:])]
        want, seen = part * sum(steps), 0.0
        for i, step in enumerate(steps):
            if abs(want - seen) <= SAME * sum(steps) and i:
                return chain[i]
            if want < seen + step * (1.0 - SAME) or i == len(steps) - 1:
                break
            seen += step
        x, y, part = chain[i], chain[i + 1], (want - seen) / step
        return x, y, part, self.row(x, y, part)

    def at(self, a, b, found):
        """The point find() found, made when there is none. The side's T points stay in order."""
        if isinstance(found, int):
            return found
        x, y, part, sums = found
        side = fc.edge(a, b)
        chain = [side[0], *self.sides.get(side, ()), side[1]]
        # the side may itself be a piece of a longer one that a face on the other bank has
        longer = None
        for v in (x, y):
            s = self.tees.get(v)
            if s is not None and s != side:
                line = [s[0], *self.sides[s], s[1]]
                if x in line and y in line and abs(line.index(x) - line.index(y)) == 1:
                    longer = s
        new = self.put(x, y, part, sums)
        if longer is not None:
            line = [longer[0], *self.sides[longer], longer[1]]
            i = min(line.index(x), line.index(y))
            self.sides[longer].insert(i, new)
            self.tees[new] = longer
            if len(chain) > 2:
                self.sides[side].insert(min(chain.index(x), chain.index(y)), new)
        elif len(chain) == 2:
            self.sides[side], self.tees[new] = [new], side
        else:  # (between two T points, or a T point and an end: the other bank has that piece)
            piece, line = fc.edge(x, y), self.sides[side]
            chain = [side[0], *line, side[1]]
            line.insert(min(chain.index(x), chain.index(y)), new)
            if y in self.go[x] or x in self.go[y]:
                self.sides[piece], self.tees[new] = [new], piece
        return new

    def cut(self, n, i, part):
        """Face n cut in two from its side i, `part` of the way along it, to the side across. The points
        the cut ends in are T points of the faces beyond, unless those have them already."""
        face = self.faces[n]
        a, b, c, d = (face[(i + j) % 4] for j in range(4))
        self._work()
        ends = self.find(a, b, part), self.find(d, c, part)  # (both before anything changes)
        q, r = self.at(a, b, ends[0]), self.at(d, c, ends[1])
        self._replace(n, [[a, q, r, d], [q, b, c, r]])
        self.knots[fc.edge(q, r)] = self._whole(b, c)
        for x, m, y in ((a, q, b), (d, r, c)):
            self._part(x, m, y)

    def _part(self, x, m, y):
        """The side x-y of the face just cut is x-m and m-y now."""
        side = fc.edge(x, y)
        there = y in self.go[x] or x in self.go[y]  # (a face beyond still has it whole)
        points = self.sides.pop(side, [])
        chain = [side[0], *points, side[1]]
        if side[0] != x:
            chain.reverse()
        if there:
            self.sides[side] = points
            if m not in points:  # (cannot be: it was put there)
                raise fc.FormError(tr("The lines of the form cannot be followed."))
            self.tees[m] = side
            return
        if m not in chain:
            return  # (a rim, or a piece of a longer side: that one knows it)
        i = chain.index(m)
        beyond = {}
        for ends, inner in (((x, m), chain[1:i]), ((m, y), chain[i + 1 : -1])):
            name = fc.edge(*ends)
            for p in inner:
                beyond[p] = name
            if inner:
                self.sides[name] = inner if name[0] == ends[0] else inner[::-1]
                total = sum(self.knot(p, q) for p, q in zip([ends[0], *inner], [*inner, ends[1]]))
                self.knots.setdefault(name, total)
                if side in self.sharp:
                    self.sharp.add(name)
        for p in points:
            if p == m:
                # is it a T point still, of a face on the other bank that has not got it?
                if self.tees.get(m) == side:
                    del self.tees[m]
            else:
                self.tees[p] = beyond[p]

    def wrong(self):
        """What does not fit together in the lists of T points (tests ask; []: nothing)."""
        # no-tr: begin
        out = ["%d has no place on %s" % (p, side) for p, side in self.tees.items()
               if p not in self.sides.get(side, ())]  # fmt: skip
        out += ["%s lists %d" % (side, p) for side, on in self.sides.items() for p in on
                if self.tees.get(p) != side]  # fmt: skip
        out += ["no face has %s whole" % (side,) for side, on in self.sides.items()
                if on and side[1] not in self.go[side[0]] and side[0] not in self.go[side[1]]]  # fmt: skip
        # no-tr: end
        return out

    # ---------------------------------------------------------------- every line to its end
    def run_on(self):
        """Every line that ends in a T point goes on until none is left: the newest first, so a line
        goes all the way before the next one starts. In turns, two lines that cross again on the far
        side of the body would each wait for the other there, and the surface moved (0.02 mm on a box
        of 20)."""
        while self.tees:
            self.go_on(next(reversed(self.tees)))

    def go_on(self, point):
        """The line that ends in this T point goes on through one face, others it needs before it."""
        waiting = [point]
        while waiting:
            t = waiting[-1]
            if t not in self.tees:
                waiting.pop()
                continue
            n = self._coarse(t)
            if n is None:
                raise fc.FormError(tr("A T point lies on an edge that is not there."))
            a, b = self.tees[t]
            if self.go[a].get(b) != n:
                a, b = b, a
            face = self.faces[n]
            if len(face) != 4:
                self._take_in(n, fc.edge(a, b))
                continue
            chain = self.sides[fc.edge(a, b)]
            chain = [a, *(chain if a < b else chain[::-1]), b]
            steps = [self.knot(p, q) for p, q in zip(chain, chain[1:])]
            i = chain.index(t)
            try:
                try:
                    self.cut(n, face.index(a), sum(steps[:i]) / sum(steps))
                except _Star as star:
                    self.halve(star.point)
            except _Wait as wait:
                if wait.point in waiting:
                    self.loose.add(wait.point)
                else:
                    waiting.append(wait.point)

    def _take_in(self, n, side):
        """A face that has not four corners cannot be cut across: its side's T points become corners."""
        points = self.sides.pop(side)
        face, new = self.faces[n], []
        for i, a in enumerate(face):
            new.append(a)
            if fc.edge(a, face[(i + 1) % len(face)]) == side:
                new += points if a == side[0] else points[::-1]
        self._replace(n, [new])
        for p in points:
            del self.tees[p]

    def _work(self):
        """Raises _TooMany when this goes on for longer than it can be worth."""
        self.done += 1
        if len(self.faces) > self.limit or self.done > 3 * self.limit:
            raise _TooMany()

    # ---------------------------------------------------------------- star points
    def _width(self, v, x, left):
        """How far it is across, at the point x next to star point v, to the next line on one side."""
        ring, closed = self.ring(x)
        if v in ring:
            i = ring.index(v)
            j = i - 1 if left else i + 1  # (seen from x the way back to v turns left and right round)
            if closed or 0 <= j < len(ring):
                return self.knot(x, ring[j % len(ring)])
        if x in self.tees:  # (a line that ends in x: across the face beyond, as wide as at v)
            around, closed = self.ring(v)
            j = around.index(x) + (1 if left else -1)
            if closed or 0 <= j < len(around):
                return self.knot(v, around[j % len(around)])
        return None

    def _stand(self, v, wide):
        """What the points beside star point v stand for. An even ring round it, `wide` apart, has v, a point
        e on each line and a point f across each face; the points there now are sums of those:
        (their numbers, the matrix of the sums, the ring, which of its lines are sharp)."""
        ring, closed = self.ring(v)
        n = len(ring)
        sharp = [self.is_sharp(v, x) for x in ring]
        k = n if closed else n - 1
        numbers = [v, *ring]
        table = np.zeros((1 + n + k, 1 + n + k))
        table[0, 0] = 1.0

        def share(first, second):
            """The sums of (the point across v, v, e) for the point between the knots 0, first, second."""
            low, own, high = _blend(first, second, wide, wide, wide, wide)
            if abs(low) > 1e-6:  # (two lines nearer than the ring: only nearly so)
                self.exact = False
                own, high = own + 2.0 * low, high - low
            return own, high

        for j, x in enumerate(ring):
            first = self.knot(v, x)
            after = self.along(v, x)
            own, far = share(first, 2.0 * first if after is None else first + self.knot(x, after))
            left = right = wide
            if not sharp[j] and x not in self.wide:
                left, right = self._width(v, x, True) or wide, self._width(v, x, False) or wide
            low, mid, high = _blend(-left, right, wide, wide, wide, wide)
            row = table[1 + j]
            row[0] += own * mid
            row[1 + j] += far * mid
            if abs(low) > 1e-12:
                row[1 + (j + 1) % n] += own * low
                row[1 + n + j] += far * low
            if abs(high) > 1e-12:
                row[1 + (j - 1) % n] += own * high
                row[1 + n + (j - 1) % k] += far * high
        for i in range(k):
            x = ring[i]
            face = self.go[v].get(x)
            if face is None:
                face = self.go[v][self.stretch(v, x)[-1]]
            face = self.faces[face]
            if len(face) != 4:
                raise fc.FormError("not four corners")  # no-tr
            at = face.index(v)
            p, g, r = (face[(at + m) % 4] for m in (1, 2, 3))
            on = self.near(r, g), self.near(p, g)
            if on[0] != g and on[1] != g:
                self.exact = False
            elif on[0] != g:
                g = on[0]
            elif on[1] != g:
                g = on[1]
            numbers.append(g)
            one = share(*self._reach(v, p, r, g))
            two = share(*self._reach(v, r, p, g))
            row = table[1 + n + i]
            row[0], row[1 + i] = one[0] * two[0], one[1] * two[0]
            row[1 + (i + 1) % n], row[1 + n + i] = one[0] * two[1], one[1] * two[1]
        return numbers, table, ring, sharp

    def _reach(self, v, p, r, g):
        """The knots of point g across a face of v, along the way from v to p: (its own, the next)."""
        line = self.stretch(r, g)
        if line is not None and g in line and r in line:
            i, j = line.index(r), line.index(g)
            own = sum(self.knot(a, b) for a, b in zip(line[i:j], line[i + 1 : j + 1]))
        elif fc.edge(r, g) in self.knots:
            own = self.knot(r, g)
        else:  # (g is a T point on the side across: it lies on the line through p)
            own = self._whole(v, p)
        if g in self.tees and self.near(p, self.tees[g][0]) != g and self.near(p, self.tees[g][1]) != g:
            onward = None
        else:
            onward = self._onward(r, g)
        return own, own + (own if onward is None else onward)

    def _whole(self, a, b):
        line = self.stretch(a, b)
        if line is None:
            return self.knot(a, b)
        return sum(self.knot(p, q) for p, q in zip(line, line[1:]))

    def across(self, n, a):
        """How wide face n is, away from its side that begins at a."""
        face = self.faces[n]
        i = face.index(a)
        return self._whole(face[(i + 1) % 4], face[(i + 2) % 4])

    def _onward(self, r, g):
        """The stretch after g on the way from r (None: the surface ends there)."""
        ring, closed = self.ring(g)
        before = self.near(g, r)
        if g in self.tees and before not in ring:
            return self.knot(g, ring[1])  # (its line leads straight on)
        try:
            after = self.along(before, g)
        except _Wait:
            return None
        return None if after is None else self.knot(g, after)

    def _even(self, v):
        """The even ring's points, each as a sum of the cage's: (their rows, _stand's answer)."""
        there = self._stand(v, self.wide[v])
        back = np.linalg.inv(there[1])
        rows = [self.rows[x] for x in there[0]]
        return [_sum((row, w) for row, w in zip(rows, line) if abs(w) > 1e-14) for line in back], there

    def _seen(self, v, x):
        """Star point v as the line to x sees it: where the lines beside that one are not even, as much of
        their points is in it as a point of that line has."""
        wide = self.wide[v]
        if x in self.wide:  # (two star points side by side: the lines as they stand round this one)
            around, closed = self.ring(v)
            j, n = around.index(x), len(around)
            left = self.knot(v, around[(j + 1) % n]) if closed or j + 1 < n else None
            right = self.knot(v, around[j - 1]) if closed or j > 0 else None
        else:
            left, right = self._width(v, x, True), self._width(v, x, False)
        same = all(w is None or abs(w - wide) <= SAME * wide for w in (left, right))
        if same or self.is_sharp(v, x):
            return self.rows[v]
        even, ring = self.even[v], self.beside[v]
        low, mid, high = _blend(-(left or wide), right or wide, wide, wide, wide, wide)
        j, n = ring.index(x), len(ring)
        return _sum(((even[1 + (j + 1) % n], low), (even[0], mid), (even[1 + (j - 1) % n], high)))

    def halve(self, v):
        """The lines round star point v at half their distance, v and the points next to it by Catmull and
        Clark's rule: the surface stays what it is. Lines that are not there yet are put in."""
        self._work()
        wide, rows, even, ring = self.wide[v], self.rows, self.even[v], self.beside[v]
        if any(len(self.faces[n]) != 4 for n in self.go[v].values()):
            self.exact = False
            self.busy.add(v)  # (no rule for it: it stays as it is, for good)
            return
        sharp = [self.is_sharp(v, x) for x in ring]
        n = len(ring)
        k, own, e, f = len(even) - 1 - n, even[0], even[1 : n + 1], even[n + 1 :]
        closed = k == n
        sharp = [self.is_sharp(v, x) for x in ring]
        if v in self.corners or sum(sharp) > 2 or (not closed and n == 2):
            new = own
        elif sum(sharp) == 2:
            new = _sum([(own, 0.75)] + [(p, 0.125) for p, is_ in zip(e, sharp) if is_])
        else:
            new = _sum([(own, 1.0 - 1.75 / n)] + [(p, 1.5 / (n * n)) for p in e]
                       + [(p, 0.25 / (n * n)) for p in f])  # fmt: skip
        halves = []
        for s in range(n):
            if sharp[s]:
                halves.append(_sum(((own, 0.5), (e[s], 0.5))))
            else:
                halves.append(_sum(((own, 0.375), (e[s], 0.375), (e[s - 1], 0.0625),
                                    (e[(s + 1) % n], 0.0625), (f[s], 0.0625), (f[s - 1], 0.0625))))  # fmt: skip
        middles = [_sum(((own, 0.25), (e[s], 0.25), (e[(s + 1) % n], 0.25), (f[s], 0.25)))
                   for s in range(k)]  # fmt: skip
        # the lines, each run on before the next (they may come round to v again)
        self.busy.add(v)
        for _ in range(4 * n):
            place = None
            for x in self.ring(v)[0]:
                place = place or self._half_way(v, x, 0.5 * wide)
            if place is None:
                break
            a, b, part = place
            face = self.go[a].get(b)
            try:
                if face is not None:
                    self.cut(face, self.faces[face].index(a), part)
                else:
                    face = self.go[b][a]
                    self.cut(face, self.faces[face].index(b), 1.0 - part)
            except _Star as star:  # (another one beside it has to be halved first)
                self.halve(star.point)
            except _Wait as wait:
                self.go_on(wait.point)
            self.run_on()
        self.busy.discard(v)
        self.wide[v] = 0.5 * wide
        rows[v] = new
        numbers, table, now, _sharp = self._stand(v, 0.5 * wide)
        turn = now.index(self.beside[v][0])  # (the walk round v may begin elsewhere now)
        halves = [halves[(j - turn) % n] for j in range(n)]
        middles = [middles[(j - turn) % k] for j in range(k)]
        self.beside[v] = now
        self.even[v] = [new, *halves, *middles]
        finer = [new, *halves, *middles]
        for x, line in list(zip(numbers, table))[1:]:
            rows[x] = _sum((row, w) for row, w in zip(finer, line) if abs(w) > 1e-14)

    def _half_way(self, v, x, want):
        """Where on the line from star point v over x a point is missing that lies `want` from v: (the two
        points it lies between, how far between them); None when there is one."""
        last, now, seen = v, x, 0.0
        while now is not None:
            step = self.knot(last, now)
            if abs(seen + step - want) <= SAME * want:
                return None
            if seen + step > want:
                return last, now, (want - seen) / step
            try:
                last, now, seen = now, self.along(last, now), seen + step
            except _Wait as wait:
                self.go_on(wait.point)
        return None

    def make_even(self):
        """Star points are halved until all lines round each stand as near as the nearest."""
        while True:
            wanted = None
            for v, wide in self.wide.items():
                if v not in self.busy and min(self.knot(v, x) for x in self.ring(v)[0]) < wide * (1.0 - 1e-6):
                    wanted = v
                    break
            if wanted is None:
                return
            self.halve(wanted)

    # ---------------------------------------------------------------- what comes out
    def result(self, symmetry=()):
        there = {fc.edge(a, b) for a, onward in enumerate(self.go) for b in onward}
        edges = set(there)
        for side, on in self.sides.items():
            line = [side[0], *on, side[1]]
            edges.update(fc.edge(a, b) for a, b in zip(line, line[1:]) if on)
        return fc.Cage(np.zeros((len(self.rows), 3)), self.faces, self.sharp & there, self.corners,
                       self.tees, self.cage.frozen, symmetry,
                       {e: k for e, k in self.knots.items() if e in edges})  # fmt: skip

    def weights(self):
        from .form_subdiv import Weights

        return Weights.of_rows(self.rows)


def _mix(one, a, two, b):
    return _sum(((one, a), (two, b)))


def _sum(parts):
    out = {}
    for row, by in parts:
        for p, w in row.items():
            out[p] = out.get(p, 0.0) + by * w
    return {p: w for p, w in out.items() if abs(w) > 1e-15}


# -------------------------------------------------------------------- for the surface
def plain(cage):
    """The Plain cage whose surface is the cage's. Beside a face that has not four corners the T points
    count as corners of the faces they end at (_beside_others). Where the lines that end in T points run
    round the form too often, or cross in a way that cannot be followed, all of them do: a smooth
    surface too, only not quite the T-spline's (`nearly`). So a form can always be drawn, finished and
    mended."""
    if not cage.tees and not cage.knots:
        return Plain(cage, [], np.arange(len(cage.faces)), {e: list(e) for e in cage.edges()})
    if any(side not in cage.edges() for side in cage.tees.values()):
        raise fc.FormError(tr("A T point lies on an edge that is not there."))
    from .form_modify_base import without_tees

    now = cage
    for _ in range(len(cage.tees)):  # (beside a face that has not four corners: only there)
        faces = _beside_others(now)
        if not faces:
            break
        now = without_tees(now, faces)
    try:
        made = _plain(now, stretches(now))
    except (_TooMany, fc.FormError, LookupError, ValueError, ArithmeticError, RecursionError):
        now = without_tees(cage)
        now = now.copy() if now is cage else now
        now.knots = {}
        made = _plain(now, {})
        made.nearly = True
    if now is not cage:
        sides, lines = cage.split_sides(), {}
        for e in cage.edges():
            line, chain = made.lines.get(e), [e[0], *sides.get(e, ()), e[1]]
            if line is None:  # (a side whose T points are corners now: its pieces, one after another)
                line = [e[0]]
                for a, b in zip(chain, chain[1:]):
                    piece = made.lines[fc.edge(a, b)]
                    line += (piece if piece[0] == a else piece[::-1])[1:]
            lines[e] = line
        made.lines = lines
    return made


def _beside_others(cage):
    """The faces with T points on a side whose pieces run on into a face that has not four corners. All
    sides of such a face count the same, so a piece of a side would count as much as a whole one there,
    and the lines all along the row would stand unevenly, far away from it too."""
    odd = [n for n, face in enumerate(cage.faces) if len(face) != 4]
    if not odd or not cage.tees:
        return set()
    edges, tied = cage.edges(), set()
    todo = [fc.edge(a, b) for n in odd for a, b in zip(cage.faces[n], cage.faces[n][1:] + cage.faces[n][:1])]
    while todo:  # (across every four-cornered face from there)
        e = todo.pop()
        if e in tied:
            continue
        tied.add(e)
        for n in edges[e]:
            face = cage.faces[n]
            if len(face) == 4:
                i = next(i for i in range(4) if fc.edge(face[i], face[(i + 1) % 4]) == e)
                todo.append(fc.edge(face[(i + 2) % 4], face[(i + 3) % 4]))
    out = set()
    for (a, b), on in cage.split_sides().items():
        chain = [a, *on, b]
        if any(fc.edge(p, q) in tied for p, q in zip(chain, chain[1:])):
            out.update(edges[(a, b)])
    return out


def _plain(cage, knots):
    if not cage.tees and not cage.knots:
        return Plain(cage, [], np.arange(len(cage.faces)), {e: list(e) for e in cage.edges()})
    from .form_subdiv import refine

    mesh = _Mesh(cage, knots)
    mesh.run_on()
    weights, source, lines = [mesh.weights()], np.array(mesh.source), mesh.lines
    now = mesh.result()
    now.points = weights[0](cage.points)
    now.knots = stretches(now)
    if any(len(f) != 4 for f in now.faces):
        number = {e: len(now.points) + i for i, e in enumerate(now.edges())}
        now, more, below = refine(now)
        weights.append(more)
        source = source[below]
        for line in lines.values():
            pairs = list(zip(line, line[1:]))
            line[1:] = [p for a, b in pairs for p in (number[fc.edge(a, b)], b)]
        now.knots = stretches(now)
    even = _Mesh(now, now.knots, {e: list(line) for e, line in lines.items()})
    even.limit = max(mesh.limit, 2 * len(now.faces))
    even.make_even()
    if len(even.rows) > len(now.points):
        places = now.points
        now = even.result()
        weights.append(even.weights())
        now.points = weights[-1](places)
        source, lines = source[np.array(even.source)], even.lines
    if now.knots and max(now.knots.values()) <= min(now.knots.values()) * (1.0 + 1e-9):
        now.knots = {}
    return Plain(now, weights, source, lines)


# -------------------------------------------------------------------- Insert Edge, Exact
def insert(cage, edges, at=0.5):
    """Insert Edge, Exact: a new line beside the picked edges, `at` of the way to the edges across the faces on their left (a
    line runs from the smaller point of its first edge; below 0: on their right; two numbers: both), the surface as it was: the points near the line
    move. A line that ends inside the body ends in T points, where that keeps the surface; else (two
    lines that meet near their ends) it goes on as far as it must. -> (Cage, {"points": [], "edges": the new edges, "faces": []}).
    Raises FormError where the lines near by do not allow it."""
    return beside(cage, _one_way(cage, edges), at)


def beside(cage, ways, at=0.5):
    """insert's work, for sides (a, b) whose lines lie in the face that runs from a to b (Subdivide and
    Insert Point). Several places: the furthest first, since each is cut off the near side."""
    try:
        return _beside(cage, ways, at)
    except (_TooMany, RecursionError, LookupError):
        raise fc.FormError(TOO_NEAR) from None


def _beside(cage, ways, at):
    from .form_modify_base import unsound

    wanted = [float(t) for t in (at if isinstance(at, (tuple, list)) else (at,))]
    if any(not 0.001 <= abs(t) <= 0.999 for t in wanted):
        raise fc.FormError(tr("The new edge must lie between the picked edge and the next one."))
    knots = stretches(cage)
    size = float(np.ptp(cage.points, axis=0).max()) or 1.0
    whole, _new = _with_lines(cage, knots, ways, wanted, None)  # (every line all the way round: exact)
    true = _places(whole)
    if not _same_places(_places(cage)[: len(cage.points)], true, 1e-9 * size, False):
        raise fc.FormError(TOO_NEAR)  # (the cage's own points are not where they were on the surface)
    for further in (0, 1, 2):
        try:
            out, new = _with_lines(cage, knots, ways, wanted, further)
        except fc.FormError:
            continue
        if unsound(out):  # (lines near each other whose T points do not fit together)
            continue
        if out.tees and _same_places(_places(out), true, 1e-9 * size):
            return out, {"points": [], "edges": new, "faces": []}
    return whole, {"points": [], "edges": _new, "faces": []}


def _places(cage):
    from .form_subdiv import Refined

    return Refined(cage, 1).points


def _same_places(one, two, near, both=True):
    """Do the two sets of places hold the same ones (both=False: does the second hold all of the first)."""
    if both and len(one) != len(two):
        return False
    grid = 1e4 * near
    cells = {}
    for i, key in enumerate(map(tuple, np.floor(two / grid).astype(np.int64).tolist())):
        cells.setdefault(key, []).append(i)
    steps = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
    for p, (a, b, c) in zip(one, np.floor(one / grid).astype(np.int64).tolist()):
        close = cells.get((a, b, c), ())
        if any(abs(two[i] - p).max() <= near for i in close):
            continue
        for x, y, z in steps:
            close = cells.get((a + x, b + y, c + z), ())
            if any(abs(two[i] - p).max() <= near for i in close):
                break
        else:
            return False
    return True


def _with_lines(cage, knots, ways, wanted, further):
    """The cage with the lines, each run on through `further` more faces at both ends (None: all the way
    round). -> (Cage, the edges of the lines beside the picked edges)."""
    mesh, new, width = _Mesh(cage, knots), [], {}
    if further is None:  # (the lines that are there first, each picked edge then in the pieces they leave)
        while mesh.tees:
            _go_on(mesh, next(iter(mesh.tees)))
        pieces = []
        for a, b in ways:
            line = mesh.lines[fc.edge(a, b)]
            line = line if line[0] == a else line[::-1]
            pieces += list(zip(line, line[1:]))
        ways = pieces
    for a, b in ways:  # how wide each face beside the picked edges is before anything is cut
        for p, q in ((a, b), (b, a)):
            n = mesh.go[p].get(q)
            if n is not None and len(mesh.faces[n]) == 4:
                width[(p, q)] = mesh.across(n, p)
    for t in wanted:
        for a, b in ways:
            if t < 0:
                a, b = b, a
            n = mesh.face_on(a, b)
            if n is None and len(wanted) == 1:
                a, b = b, a  # (a rim has one side only)
                n = mesh.face_on(a, b)
            if n is None:
                continue
            # (cutting may ask for a line near by to run on first: then the face is looked up again)
            for _ in range(200):
                n = mesh.go[a].get(b)
                if n is None:
                    raise fc.FormError(TOO_NEAR)
                if len(mesh.faces[n]) != 4:
                    raise fc.FormError(tr("Exact needs faces with four corners beside the picked edges. "
                                       "Use Simple here."))  # fmt: skip
                before, had = len(mesh.faces), set(mesh.tees)
                want, wide = abs(t) * width.get((a, b), 0.0), mesh.across(n, a)
                if want > wide * (1.0 + SAME) or want == 0.0:
                    raise fc.FormError(TOO_NEAR)
                if want >= wide * (1.0 - SAME):  # (the line of an edge before runs here already)
                    face = mesh.faces[n]
                    i = face.index(a)
                    new.append((face[i - 1], face[(i + 2) % 4]))
                    break
                try:
                    mesh.cut(n, (mesh.faces[n].index(a) + 1) % 4, want / wide)
                    break
                except _Wait as wait:
                    if wait.point in mesh.loose:
                        raise fc.FormError(TOO_NEAR) from None
                    _go_on(mesh, wait.point)
                except _Star as star:
                    if further is not None:
                        raise fc.FormError(TOO_NEAR) from None
                    _go_on(mesh, None, star.point)
                except _TooMany:
                    raise fc.FormError(TOO_NEAR) from None
            else:
                raise fc.FormError(TOO_NEAR)
            if len(mesh.faces) > before:
                left = mesh.faces[n]
                new.append((left[1], left[2]))
            if further is None:
                while mesh.tees:
                    _go_on(mesh, next(iter(mesh.tees)))
            else:
                for _ in range(further):
                    for p in set(mesh.tees) - had:
                        if p in mesh.tees:
                            _go_on(mesh, p)
    if not new:
        raise fc.FormError(tr("Pick edges with a face beside them."))
    # a star point counts for the widest line round it: none is left of that width, so it moves too
    for v in list(mesh.wide):
        widest = max(mesh.knot(v, x) for x in mesh.ring(v)[0])
        steps = np.log2(mesh.wide[v] / widest)
        if abs(steps - round(steps)) > 1e-6:
            raise fc.FormError(tr("With new lines on every side of a star point, Exact can only put them half "
                               "way. Use 0.5, or Simple."))  # fmt: skip
        for _ in range(round(steps)):
            _go_on(mesh, None, v)
    out = mesh.result(cage.symmetry)
    out.points = mesh.weights()(cage.points)
    picked = []
    for a, b in new:
        line = mesh.stretch(a, b) or [a, b]
        if line[0] != a:
            line = [a, b]
        picked += [fc.edge(p, q) for p, q in zip(line, line[1:])]
    there = out.edges()
    return out, [e for e in dict.fromkeys(picked) if e in there]


def _go_on(mesh, point, star=None):
    try:
        if star is not None:
            mesh.halve(star)
        else:
            mesh.go_on(point)
    except (_TooMany, _Star, _Wait, RecursionError):
        raise fc.FormError(TOO_NEAR) from None


def _one_way(cage, edges):
    """The edges as (from, to), those of each line one after the other: a line ends where not exactly two
    of the edges meet, and its first edge runs from its smaller point (as form_modify_base.directed)."""
    edges = list(dict.fromkeys(fc.edge(int(a), int(b)) for a, b in edges))
    there = cage.edges()
    if any(e not in there for e in edges):
        raise fc.FormError(tr("Some of the picked edges are not there any more. Pick them again."))
    at = {}
    for e in edges:
        for p in e:
            at.setdefault(p, []).append(e)
    out = {}
    for start in sorted(edges):
        if start in out:
            continue
        out[start] = start
        for forward in (True, False):
            now = start
            while len(at[p := out[now][1 if forward else 0]]) == 2:
                other = at[p][0] if at[p][1] == now else at[p][1]
                if other in out:
                    break
                far = other[0] if other[1] == p else other[1]
                out[other] = (p, far) if forward else (far, p)
                now = other
    return list(out.values())
