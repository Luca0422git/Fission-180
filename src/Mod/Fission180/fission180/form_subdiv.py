# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the smooth surface of a cage (no Qt, no FreeCAD: numpy only).

A Catmull-Clark surface: cubic B-splines wherever four faces meet at every point, smooth at star
points, sharp along creases, rims followed as cubic B-spline curves, corners of a rim and points
where three or more creases meet held in place. Each new point is a weighted sum of the cage's
points, and the weights only depend on what is joined to what: a Refined keeps them, so moving a
point draws again without working out the rest (`places`)."""

import numpy as np

from . import form_cage as fc


class Weights:
    """Rows of (point, weight): new places = the sum over each row."""

    def __init__(self, rows):
        self.count = len(rows)
        self.row = np.array([r for r, row in enumerate(rows) for _ in row], dtype=np.int64)
        self.col = np.array([p for row in rows for p in row], dtype=np.int64)
        self.val = np.array([w for row in rows for w in row.values()], dtype=float)

    def __call__(self, points):
        points = np.asarray(points, dtype=float)
        out = np.empty((self.count, points.shape[1]))
        for d in range(points.shape[1]):
            out[:, d] = np.bincount(self.row, self.val * points[self.col, d], minlength=self.count)
        return out


def _add(row, point, weight):
    row[point] = row.get(point, 0.0) + weight


def _sharp_at(cage, sharp):
    """For each point, the far ends of its sharp edges."""
    ends = [[] for _ in range(len(cage.points))]
    for a, b in sharp:
        ends[a].append(b)
        ends[b].append(a)
    return ends


def _held(cage, ends, around):
    """The points that stay where they are: marked corners, ends and crossings of creases, and the
    corners of a rim (one face only)."""
    held = set(cage.corners)
    rim = {i for e in cage.rim() for i in e}
    for i, far in enumerate(ends):
        if len(far) > 2 or (i in rim and len(around[i]) == 1):
            held.add(i)
    return held


def refine(cage):
    """(finer cage, Weights, the face of `cage` each new face lies on): one step. The new points are
    the cage's own points in their order, then one for each edge (in cage.edges() order), then one
    for each face."""
    if cage.tees:
        raise fc.FormError("T points are not worked out yet.")  # (form_brep's builder: brief, A3)
    edges, count = cage.edges(), len(cage.points)
    names = list(edges)
    at_edge = {e: count + i for i, e in enumerate(names)}
    at_face = [count + len(names) + i for i in range(len(cage.faces))]
    sharp = set(cage.creases) | set(cage.rim())
    around, ends = cage.around(), _sharp_at(cage, sharp)
    held, joined = _held(cage, ends, around), cage.neighbours()
    middles = []
    for face in cage.faces:
        middles.append({p: 1.0 / len(face) for p in face})
    rows = []
    for i in range(count):
        row = {}
        if i in held:
            row[i] = 1.0
        elif len(ends[i]) == 2:
            _add(row, i, 0.75)
            for p in ends[i]:
                _add(row, p, 0.125)
        else:  # (no sharp edge, or the end of one: a dart is smooth)
            n = len(around[i])
            _add(row, i, 1.0 - 2.0 / n)
            for p in joined[i]:
                _add(row, p, 1.0 / (n * n))
            for f in around[i]:
                for p, w in middles[f].items():
                    _add(row, p, w / (n * n))
        rows.append(row)
    for e in names:
        row = {}
        if e in sharp or len(edges[e]) != 2:
            _add(row, e[0], 0.5)
            _add(row, e[1], 0.5)
        else:
            _add(row, e[0], 0.25)
            _add(row, e[1], 0.25)
            for f in edges[e]:
                for p, w in middles[f].items():
                    _add(row, p, 0.25 * w)
        rows.append(row)
    rows.extend(middles)
    faces, source = [], []
    for number, face in enumerate(cage.faces):
        n = len(face)
        for i, a in enumerate(face):
            faces.append((a, at_edge[fc.edge(a, face[(i + 1) % n])], at_face[number],
                          at_edge[fc.edge(face[i - 1], a)]))  # fmt: skip
            source.append(number)
    creases = []
    for e in cage.creases:
        creases += [(e[0], at_edge[e]), (e[1], at_edge[e])]
    weights = Weights(rows)
    finer = fc.Cage(weights(cage.points), faces, creases, held & cage.corners)
    return finer, weights, np.array(source, dtype=np.int64)


def limit(cage):
    """Weights of the cage's points' places on the surface itself: for a cage of four-cornered faces
    only (after one refine() every cage is)."""
    sharp = set(cage.creases) | set(cage.rim())
    around, ends = cage.around(), _sharp_at(cage, sharp)
    held, joined = _held(cage, ends, around), cage.neighbours()
    rows = []
    for i in range(len(cage.points)):
        if i in held:
            rows.append({i: 1.0})
        elif len(ends[i]) == 2:
            row = {i: 4.0 / 6.0}
            for p in ends[i]:
                _add(row, p, 1.0 / 6.0)
            rows.append(row)
        else:
            n = len(around[i])
            row, whole = {}, n * (n + 5.0)
            _add(row, i, n * n / whole)
            for p in joined[i]:
                _add(row, p, 4.0 / whole)
            for f in around[i]:
                face = cage.faces[f]
                _add(row, face[(face.index(i) + 2) % 4], 1.0 / whole)
            rows.append(row)
    return Weights(rows)


class Refined:
    """The surface of a cage as small four-sided faces, `levels` steps finer, every point on the
    surface itself. quads: (m, 4) point numbers. source: the cage's face under each. lines: the
    cage's own edges as rows of points along the surface. places(points): the same surface for
    other places of the cage's points, quickly (what a drag calls)."""

    def __init__(self, cage, levels=2):
        if not cage.faces:
            raise fc.FormError("The form has no faces.")
        self.levels, self._steps = max(1, int(levels)), []
        chains = {e: list(e) for e in cage.edges()}
        source, now = np.arange(len(cage.faces)), cage
        for _ in range(self.levels):
            middle = {e: len(now.points) + i for i, e in enumerate(now.edges())}
            now, weights, below = refine(now)
            self._steps.append(weights)
            source = source[below]
            for e, chain in chains.items():
                longer = [chain[0]]
                for a, b in zip(chain, chain[1:]):
                    longer += [middle[fc.edge(a, b)], b]
                chains[e] = longer
        self._steps.append(limit(now))
        self.quads = np.array(now.faces, dtype=np.int64)
        self.source, self.lines = source, chains
        self.points = self.places(cage.points)

    def places(self, points):
        for weights in self._steps:
            points = weights(points)
        return points

    def volume(self):
        """mm3 inside (a closed cage), from the small faces: tests compare with it."""
        a, b, c, d = (self.points[self.quads[:, i]] for i in range(4))
        one = np.einsum("ij,ij->i", a, np.cross(b, c)) + np.einsum("ij,ij->i", a, np.cross(c, d))
        return float(one.sum() / 6.0)
