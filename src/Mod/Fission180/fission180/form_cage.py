# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the cage of points a sculpted body is made of (no Qt, no FreeCAD: numpy only).

A form body is a cage: control points and faces, four corners each as a rule. The smooth surface
follows the cage (form_subdiv: a Catmull-Clark surface, so away from star points it is exactly the
cubic B-spline surface a T-spline is there). A crease keeps an edge sharp; a T point ends a line
of the cage in the middle of a neighbour's side.

Every tool is a function `tool(cage, picks, numbers) -> Cage` that returns a NEW cage and leaves
the one it got as it was (Undo keeps the old ones). Picks are indexes into the cage they were
picked on: points by number, edges by their two points `edge(a, b)`, faces by number. What cannot
be done raises FormError with a sentence a person understands.

The plan, and who builds what: docs/fission180/dev/briefs/form.md."""

import json

import numpy as np
from .i18n import tr, trn

FORMAT = 1  # of the saved text; a higher number is a newer Fission's: refused, never guessed


class FormError(ValueError):
    """What a person reads when a tool cannot do it."""


def edge(a, b):
    """An edge's name: its two points, the smaller first."""
    return (a, b) if a < b else (b, a)


class Cage:
    """points: (n, 3) floats, mm, in the form's own coordinates. faces: tuples of points, counter-
    clockwise seen from outside. creases: the edges held sharp. corners: points held sharp.
    tees: {point: (a, b)}: the point lies on the side a-b of a face that does not list it (its
    line of the cage ends there). frozen: points no tool moves. symmetry: a list of plain dicts
    (form_symmetry's). knots: {edge: its stretch of knots}, only for those a tool set (Insert Edge
    Exact: half an edge counts half); an edge without one counts as much as the edges across the
    faces beside it, 1 when none of them has one (form_knots). A tool that makes other faces passes
    it on: names of edges that are not there any more do no harm. Nothing else changes a Cage after
    it was made: use copy()."""

    def __init__(self, points, faces, creases=(), corners=(), tees=None, frozen=(), symmetry=(),
                 knots=None):  # fmt: skip
        self.points = np.array(points, dtype=float).reshape(-1, 3)
        self.faces = [tuple(int(i) for i in face) for face in faces]
        self.creases = {edge(*map(int, e)) for e in creases}
        self.corners = {int(i) for i in corners}
        self.tees = {int(k): edge(*map(int, v)) for k, v in (tees or {}).items()}
        self.frozen = {int(i) for i in frozen}
        self.symmetry = [dict(s) for s in symmetry]
        self.knots = {edge(*map(int, e)): float(k) for e, k in (knots or {}).items()}
        self._edges = None

    def copy(self, points=None):
        """The same cage, with other places for its points when given."""
        return Cage(self.points if points is None else points, self.faces, self.creases,
                    self.corners, self.tees, self.frozen, self.symmetry, self.knots)  # fmt: skip

    # ---------------------------------------------------------------- what touches what
    def edges(self):
        """{edge: [face, ...]}: one face on a rim, two inside."""
        if self._edges is None:
            found = {}
            for number, face in enumerate(self.faces):
                for i, a in enumerate(face):
                    found.setdefault(edge(a, face[(i + 1) % len(face)]), []).append(number)
            self._edges = found
        return self._edges

    def around(self):
        """For each point, the numbers of its faces."""
        found = [[] for _ in range(len(self.points))]
        for number, face in enumerate(self.faces):
            for i in face:
                found[i].append(number)
        return found

    def neighbours(self):
        """For each point, the points an edge joins it to."""
        found = [set() for _ in range(len(self.points))]
        for a, b in self.edges():
            found[a].add(b)
            found[b].add(a)
        return found

    def split_sides(self):
        """{edge: [points on it, from its first end]}: the sides that T points lie on."""
        found = {}
        for point, side in self.tees.items():
            found.setdefault(side, []).append(point)
        ways = None
        for (a, b), points in found.items():
            if len(points) > 1:  # as the edges run, wherever the points were moved to
                if ways is None:
                    ways = {(p, face[(i + 1) % len(face)]) for face in self.faces
                            for i, p in enumerate(face)}  # fmt: skip
                left, chain, p = set(points), [], a
                while left:
                    near = [q for q in left if ((p, q) if (b, a) in ways else (q, p)) in ways]
                    if len(near) != 1:
                        break
                    p = near[0]
                    chain.append(p)
                    left.discard(p)
                if left:  # (edges that do not fit: as the points lie)
                    points.sort(key=lambda p: float(np.linalg.norm(self.points[p] - self.points[a])))
                else:
                    points[:] = chain
        return found

    def rim(self):
        """The edges with a face on one side only (none: the body is closed)."""
        inside = set()
        for side, points in self.split_sides().items():
            chain = [side[0]] + points + [side[1]]
            inside.add(side)
            inside.update(edge(a, b) for a, b in zip(chain, chain[1:]))
        return [e for e, faces in self.edges().items() if len(faces) == 1 and e not in inside]

    def is_closed(self):
        return bool(self.faces) and not self.rim()

    def bodies(self):
        """Lists of face numbers, one for each separate piece."""
        parent = list(range(len(self.points)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for face in self.faces:
            for i in face[1:]:
                parent[root(i)] = root(face[0])
        for point, side in self.tees.items():
            parent[root(point)] = root(side[0])
        found = {}
        for number, face in enumerate(self.faces):
            found.setdefault(root(face[0]), []).append(number)
        return list(found.values())

    # ---------------------------------------------------------------- checks
    def problems(self):
        """Plain sentences on what is wrong with the cage ([]: sound). The tools' tests call it on
        every cage a tool returns."""
        out, count = [], len(self.points)
        if not np.isfinite(self.points).all():
            out.append(tr("A point of the form has no place."))
        for number, face in enumerate(self.faces):
            if len(face) < 3 or len(set(face)) != len(face):
                out.append(tr("Face {number} has fewer than three different corners.", number=number))
            if any(i < 0 or i >= count for i in face):
                out.append(tr("Face {number} names a point that is not there.", number=number))
                return out
        ways = {}
        for face in self.faces:
            for i, a in enumerate(face):
                way = (a, face[(i + 1) % len(face)])
                ways[way] = ways.get(way, 0) + 1
        if any(n > 1 for n in ways.values()):
            out.append(tr("Two faces run the same way along an edge: one is inside out, or more than "
                       "two faces meet there."))  # fmt: skip
        used = {i for face in self.faces for i in face}
        if len(used) != count:
            out.append(trn("{n} point belongs to no face.", "{n} points belong to no face.", count - len(used)))
        edges = self.edges()
        if any(e not in edges for e in self.creases):
            out.append(tr("A crease lies on an edge that is not there."))
        if any(side not in edges for side in self.tees.values()):
            out.append(tr("A T point lies on an edge that is not there."))
        return out

    # ---------------------------------------------------------------- saving
    def to_text(self):
        """The cage as text for the document (places to a millionth of a millimetre or better)."""
        data = {"format": FORMAT, "points": [[float(repr(x)) for x in p] for p in self.points.tolist()],
                "faces": [list(f) for f in self.faces]}  # fmt: skip
        for name, value in (
            ("creases", sorted(map(list, self.creases))),
            ("corners", sorted(self.corners)),
            ("tees", [[k, *v] for k, v in sorted(self.tees.items())]),
            ("frozen", sorted(self.frozen)),
            ("symmetry", self.symmetry),
            ("knots", [[*e, k] for e, k in sorted(self.knots.items())]),
        ):
            if value:
                data[name] = value
        return json.dumps(data, separators=(",", ":"))

    @classmethod
    def from_text(cls, text):
        try:
            data = json.loads(text)
            if int(data.get("format", 0)) > FORMAT:
                raise FormError(
                    tr("This form was made with a newer Fission 180. Update Fission 180 to edit it.")
                )
            return cls(data["points"], data["faces"], data.get("creases", ()), data.get("corners", ()),
                       {t[0]: (t[1], t[2]) for t in data.get("tees", ())}, data.get("frozen", ()),
                       data.get("symmetry", ()), {(k[0], k[1]): k[2] for k in data.get("knots", ())})
        except FormError:
            raise
        except Exception as err:
            raise FormError(tr("The form's data cannot be read: {error}", error=str(err))) from err


def compact(cage):
    """The cage without the points no face uses, and {old number: new number}."""
    used = sorted({i for face in cage.faces for i in face})
    new = {old: i for i, old in enumerate(used)}
    out = Cage(
        cage.points[used] if used else np.zeros((0, 3)),
        [[new[i] for i in face] for face in cage.faces],
        [(new[a], new[b]) for a, b in cage.creases if a in new and b in new],
        [new[i] for i in cage.corners if i in new],
        {new[k]: (new[a], new[b]) for k, (a, b) in cage.tees.items()
         if k in new and a in new and b in new},
        [new[i] for i in cage.frozen if i in new],
        cage.symmetry,
        {(new[a], new[b]): k for (a, b), k in cage.knots.items() if a in new and b in new},
    )  # fmt: skip
    return out, new


def box(length, width, height, faces=(2, 2, 2), centre=(0.0, 0.0, 0.0)):
    """The cage of a box, `faces` of them along each side: the shape tests start from."""
    nx, ny, nz = (int(n) for n in faces)
    if min(nx, ny, nz) < 1 or min(length, width, height) <= 0:
        raise FormError(tr("A box needs sizes above 0 and at least one face along each side."))
    counts, sizes = (nx, ny, nz), (length, width, height)
    numbers, points = {}, []

    def at(i, j, k):
        if (i, j, k) not in numbers:
            numbers[(i, j, k)] = len(points)
            points.append([centre[d] + sizes[d] * (n / counts[d] - 0.5)
                           for d, n in enumerate((i, j, k))])  # fmt: skip
        return numbers[(i, j, k)]

    out = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for end in (0, counts[axis]):
            for i in range(counts[u]):
                for j in range(counts[v]):
                    corners = []
                    for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        place = [0, 0, 0]
                        place[axis], place[u], place[v] = end, i + du, j + dv
                        corners.append(at(*place))
                    out.append(corners if end else corners[::-1])
    return Cage(points, out)


def sheet(length, width, faces=(2, 2)):
    """The cage of a flat rectangle on XY round the origin (open: it has a rim)."""
    nx, ny = (int(n) for n in faces)
    points = [[length * (i / nx - 0.5), width * (j / ny - 0.5), 0.0]
              for j in range(ny + 1) for i in range(nx + 1)]  # fmt: skip
    row = nx + 1
    return Cage(points, [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i)
                         for j in range(ny) for i in range(nx)])  # fmt: skip
