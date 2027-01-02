# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: what the view draws of a cage, as arrays (no Qt, no FreeCAD: numpy only). form_view hands
them to Coin, form_pick picks in them.

Fusion's three display modes: Box (the cage itself, flat faces), Control Frame (the smooth body with
the cage round it) and Smooth (the body with the cage's lines on it)."""

import numpy as np

from . import form_cage as fc
from . import form_pick
from . import form_subdiv

BOX, FRAME, SMOOTH = MODES = ("Box", "Control Frame", "Smooth")  # no-tr


def levels_for(count, quick=False):
    """How many times the surface is refined: about 10,000 small faces, whatever the cage has."""
    levels = 3 if count <= 160 else 2 if count <= 1200 else 1
    return max(1, levels - 1) if quick else levels


class Look:
    """points: the places drawn. index: corners of the drawn faces, one after the other, each face
    ended by -1. normal_index: the same with the numbers of `normals()`. source: the cage's face each
    drawn face is of. chains: for each of `edges` its row of places. verts: where each of the cage's
    points is. move(points): the same for other places of the cage's points (a drag)."""

    def __init__(self, cage, mode=SMOOTH, hidden=(), quick=False):
        self.cage, self.mode, self.hidden = cage, mode, set(hidden)
        self.edges = list(cage.edges())
        self.fine = None
        self._picture = None
        if mode != BOX and cage.faces:
            try:
                self.fine = form_subdiv.Refined(cage, levels_for(len(cage.faces), quick))
            except fc.FormError:  # (no smooth surface can be worked out: the cage itself is drawn)
                self.mode = BOX
        if self.fine is None:
            polys, source = [list(f) for f in cage.faces], np.arange(len(cage.faces))
            self.points = cage.points.copy()
        else:
            polys, source = self.fine.quads, np.asarray(self.fine.source)
            self.points = self.fine.points
        if self.hidden:
            keep = ~np.isin(source, list(self.hidden))
            source = source[keep]
            polys = polys[keep] if self.fine is not None else [p for p, k in zip(polys, keep) if k]
        self.source = np.asarray(source, dtype=np.int64)
        self._faces(polys)
        if self.mode == SMOOTH and self.fine is not None:
            self.chains = [self.fine.lines[e] for e in self.edges]
            self.verts = np.arange(len(cage.points))
        else:
            start = 0 if self.fine is None else len(self.fine.points)
            self.verts = np.arange(len(cage.points)) + start
            self.chains = [[a + start, b + start] for a, b in self.edges]
            if start:
                self.points = np.r_[self.fine.points, cage.points]
        self.chain_of = dict(zip(self.edges, self.chains))

    # ---------------------------------------------------------------- the faces
    def _faces(self, polys):
        count = len(polys)
        if isinstance(polys, np.ndarray) or all(len(p) == 4 for p in polys):
            quads = np.asarray(polys, dtype=np.int64).reshape(-1, 4)
            self.corner, self.poly = quads.ravel(), np.repeat(np.arange(count), 4)
            self.index = np.c_[quads, np.full(count, -1)].ravel()
            self.tris = quads[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)
            self.tri_poly = np.repeat(np.arange(count), 2)
            self.quads = quads
        else:
            self.quads = None
            self.corner = np.array([i for p in polys for i in p], dtype=np.int64)
            self.poly = np.array([n for n, p in enumerate(polys) for _ in p], dtype=np.int64)
            self.index = np.array([i for p in polys for i in list(p) + [-1]], dtype=np.int64)
            self.tris = np.array([(p[0], p[i], p[i + 1]) for p in polys for i in range(1, len(p) - 1)],
                                 dtype=np.int64).reshape(-1, 3)  # fmt: skip
            self.tri_poly = np.array([n for n, p in enumerate(polys) for _ in range(len(p) - 2)],
                                     dtype=np.int64)  # fmt: skip
        self.count = count
        if self.fine is None:  # flat faces: each its own normal
            self.group, self.groups = self.poly, count
        else:
            self._smooth_groups()
        self.normal_index = np.full(len(self.index), -1, dtype=np.int64)
        self.normal_index[self.index >= 0] = self.group

    def _smooth_groups(self):
        """A normal for each small point; along a crease one for each side of it."""
        self.group = self.corner.copy()
        self.groups = len(self.fine.points)
        sharp = set()
        for e in self.cage.creases:
            chain = self.fine.lines.get(e, ())
            sharp.update(fc.edge(a, b) for a, b in zip(chain, chain[1:]))
        for a, b in self.cage.tees.values():
            sharp.discard(fc.edge(a, b))
        if not sharp or self.quads is None:
            return
        on = np.unique(np.array(list(sharp)).ravel())
        rows = np.nonzero(np.isin(self.corner, on))[0]
        at = {}
        for row in rows.tolist():
            at.setdefault(int(self.corner[row]), []).append(row)
        for point, corners in at.items():
            sides = {}  # the small edges at the point -> the corners beside them
            for row in corners:
                face, i = self.quads[row // 4], row % 4
                for q in (face[(i + 1) % 4], face[(i + 3) % 4]):
                    e = fc.edge(point, int(q))
                    if e not in sharp:
                        sides.setdefault(e, []).append(row)
            left, first = set(corners), True
            while left:
                spread = [left.pop()]
                part = set(spread)
                while spread:
                    row = spread.pop()
                    for beside in sides.values():
                        if row in beside:
                            for other in beside:
                                if other not in part:
                                    part.add(other)
                                    spread.append(other)
                left -= part
                if not first:
                    self.group[sorted(part)] = self.groups
                    self.groups += 1
                first = False

    def normals(self):
        """(groups, 3) unit normals."""
        p = self.points
        if self.quads is not None:
            a, b, c, d = (p[self.quads[:, i]] for i in range(4))
            flat = _cross(c - a, d - b)
        else:
            a, b, c = (p[self.tris[:, i]] for i in range(3))
            one = _cross(b - a, c - a)
            flat = np.stack([np.bincount(self.tri_poly, one[:, i], self.count) for i in range(3)], 1)
        each = flat[self.poly]
        out = np.stack([np.bincount(self.group, each[:, i], self.groups) for i in range(3)], 1)
        size = np.sqrt((out * out).sum(1))
        none = size < 1e-12  # (a face without an area, or the place of hidden faces)
        out[none], size[none] = (0.0, 0.0, 1.0), 1.0
        return out / size[:, None]

    # ---------------------------------------------------------------- moving, picking
    def move(self, points):
        points = np.asarray(points, dtype=float)
        if self.fine is None:
            self.points = points.copy()
        elif self.mode == SMOOTH:
            self.points = self.fine.places(points)
        else:
            self.points = np.r_[self.fine.places(points), points]
        if self._picture is not None:
            self._picture.points = self.points

    def picture(self):
        if self._picture is None:
            self._picture = form_pick.Picture(
                self.points, self.tris, self.source[self.tri_poly], self.verts, self.edges,
                self.chains, self.hidden, self.cage)  # fmt: skip
        return self._picture

    def faces_index(self, faces):
        """`index` of the drawn faces that belong to these faces of the cage, and their normals'."""
        if not len(faces):
            return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
        taken = np.isin(self.source, list(faces))
        if self.quads is not None:
            rows = np.nonzero(taken)[0]
            return (self.index.reshape(-1, 5)[rows].ravel(), self.normal_index.reshape(-1, 5)[rows].ravel())
        ends = np.cumsum(self.index < 0) - (self.index < 0)
        keep = taken[ends]
        return self.index[keep], self.normal_index[keep]

    def lines_index(self, edges):
        """The rows of places of these edges, each ended by -1."""
        out = []
        for e in edges:
            out += self.chain_of.get(fc.edge(*e), [])
            out.append(-1)
        return np.array(out, dtype=np.int64)

    def shown_edges(self):
        return [e for e, on in zip(self.edges, self.picture().show_edge) if on]

    def box(self):
        """(lowest, highest) corner of what is drawn, or None."""
        used = np.unique(self.corner)
        if not len(used):
            return None
        return self.points[used].min(0), self.points[used].max(0)


def _cross(a, b):
    """np.cross for rows of three, three times as quick."""
    out = np.empty_like(a)
    out[:, 0] = a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1]
    out[:, 1] = a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]
    out[:, 2] = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    return out
