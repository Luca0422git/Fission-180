# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Utilities > Convert: the faces of a solid or surface body as a form (needs Part).

Every face is laid out in cells that share their corners with the neighbours': a face with four
sides as a grid, a small one as a ring of cells round its middle, any other one from triangles
joined in pairs, each cell then cut from its middle so that all are four-cornered. Edges that are
sharp become creases. The cage is then pulled until its surface passes through all the corners, and
the distance in between is measured on the body itself; it is laid out finer until that is within
the tolerance."""

import math

import numpy as np

from . import form_cage as fc, form_create, form_modify_base as base, form_subdiv as fs
from . import form_utilities as tools
from .i18n import tr, trn

FormError = fc.FormError
MOST = 500  # faces of a body
SHARP = math.radians(12)  # neighbours that bend more than this at their edge: a crease
BEND = math.radians(60)  # of an edge for each of its cells (each is cut in two)
TRIES = 7


def from_shape(shape, faces=None, tolerance=None, spacing=None):
    """(Cage, {"off": the largest distance found, "tolerance", "note"}). faces: numbers of the shape's
    faces (None: all). tolerance in mm: None is a five-hundredth of the size, at least 0.01. spacing:
    (length faces, width faces) for a single face with four sides."""
    chosen = list(range(len(shape.Faces))) if faces is None else sorted({int(f) for f in faces})
    if not chosen:
        raise FormError(tr("The body has no faces."))
    if len(chosen) > MOST:
        raise FormError(trn(
            "{n} face is too many for one form (at most {most}). Pick the ones you need.",
            "{n} faces are too many for one form (at most {most}). Pick the ones you need.",
            len(chosen), most=MOST,
        ))  # fmt: skip
    size = shape.BoundBox.DiagonalLength
    tolerance = max(0.01, size / 500.0) if tolerance is None else float(tolerance)
    if not tolerance > 0:
        raise FormError(tr("The tolerance must be more than 0."))
    layout, best, fine, held = _Layout(shape, chosen, spacing), None, 1, False
    for _ in range(TRIES):
        try:
            cage, source = layout.cage(fine)
        except _Finer as more:
            layout.more(more.edge)
            continue
        off, where = _off(cage, source, layout.faces, tolerance)
        if best is None or off < best[1]:
            best = (cage, off)
        if off <= tolerance or spacing or len(cage.faces) > 6000:
            break
        if fine > 1 and layout.hold(where):
            held = True
            continue
        fine += 1
    if best is None:
        raise FormError(tr("These faces cannot be laid out as a form."))
    cage, off = best
    note = tr("The form lies within {distance} mm of the body.", distance="%.2g" % max(off, 1e-3))
    if off > tolerance:
        note = tr("The form is up to {distance} mm away from the body.", distance="%.2g" % off)
    if held and cage.creases:
        note += " " + tr("Where a flat face runs into a tight bend the edge between them is a crease.")
    return cage, {"off": off, "tolerance": tolerance, "note": note}


class _Finer(Exception):
    """An edge needs more cells (edge: its number)."""

    def __init__(self, edge):
        self.edge = edge


class _Layout:
    def __init__(self, shape, chosen, spacing):
        self.faces = [shape.Faces[f] for f in chosen]
        self.edges, self.vertices, self._edge_at, self._vertex_at = [], [], {}, {}
        self.loops = [self._loops(face) for face in self.faces]
        self.least = [1] * len(self.edges)
        self.bend = [self._bends(e) for e in self.edges]
        self.spacing = spacing
        self.around = [[] for _ in self.edges]
        for f, loops in enumerate(self.loops):
            for loop in loops:
                for e, _forward, _curve in loop:
                    self.around[e].append(f)
        self._groups()
        self.sharp = [self._is_sharp(e) for e in range(len(self.edges))]
        for f, loops in enumerate(self.loops):  # (a ball's bend lies between its poles, on no edge)
            if self.square[f] and not self._flat(f):
                for i in (0, 1):
                    e = loops[0][i][0]
                    self.bend[e] = max(self.bend[e], self._bend_inside(f, i))

    def hold(self, faces):
        """Creases on the smooth edges between these faces and neighbours that bend otherwise (a round
        beside a flat): even spacing cannot follow both. Whether there were any."""
        new = False
        for e, there in enumerate(self.around):
            if not self.sharp[e] and len(set(there)) == 2 and set(there) & faces:
                self.sharp[e] = new = True
        return new

    def more(self, edge):
        self.least[edge] = max(2, 2 * self.least[edge])

    @staticmethod
    def _number(one, there, at):
        same = at.setdefault(one.hashCode(), [])
        for k in same:
            if there[k].isSame(one):
                return k
        there.append(one)
        same.append(len(there) - 1)
        return len(there) - 1

    def _loops(self, face):
        outer = face.OuterWire
        wires = [outer] + [w for w in face.Wires if not w.isSame(outer)]
        out = []
        for wire in wires:
            loop = []
            for edge in wire.OrderedEdges:
                if edge.Orientation in ("Internal", "External"):
                    continue
                found = face.curveOnSurface(edge)
                if not found:
                    raise FormError(tr("A face of the body cannot be read."))
                curve, first, last = found
                forward = edge.Orientation == "Forward"
                loop.append(
                    (self._number(edge, self.edges, self._edge_at), forward, (curve, first, last))
                )
            out.append(_in_a_row(loop))
        return out

    def _bends(self, edge):
        """How far it turns in all, in radians."""
        if edge.Degenerated:
            return 0.0
        a, b = edge.ParameterRange
        ways = []
        for t in np.linspace(a, b, 33):
            try:
                ways.append(np.array(edge.tangentAt(float(t))))
            except Exception:  # (a curve that stands still there)
                continue
        return sum(math.acos(max(-1.0, min(1.0, float(p @ q)))) for p, q in zip(ways, ways[1:]))

    def _bend_inside(self, f, i):
        """How far the face bends half way between its sides i and i + 2, along them."""
        one, two = self.loops[f][0][i], self.loops[f][0][i + 2]
        rows = []
        for (_e, forward, (curve, first, last)), way in ((one, 1), (two, -1)):
            t = np.linspace(first, last, 25)[:: (1 if forward else -1) * way]
            rows.append([(p.x, p.y) for p in map(curve.value, t.tolist())])
        middle = (np.array(rows[0]) + np.array(rows[1])) / 2.0
        places = np.array([tuple(self.faces[f].Surface.value(*uv)) for uv in middle.tolist()])
        ways = np.diff(places, axis=0)
        sizes = np.linalg.norm(ways, axis=1)
        if sizes.min() < 1e-9:
            return 0.0
        ways /= sizes[:, None]
        turns = np.arccos(np.clip((ways[1:] * ways[:-1]).sum(axis=1), -1, 1))
        return float(turns.sum()) * 24 / 23.0

    def _groups(self):
        """Opposite sides of four-sided faces get the same number of cells."""
        self.group = list(range(len(self.edges)))

        def root(e):
            while self.group[e] != e:
                e = self.group[e]
            return e

        self.root, self.square = root, []
        for loops in self.loops:
            ok = len(loops) == 1 and len(loops[0]) == 4
            self.square.append(ok)
            if ok:
                for i in (0, 1):
                    self.group[root(loops[0][i][0])] = root(loops[0][i + 2][0])

    def _counts(self, fine):
        want = {}
        for e, edge in enumerate(self.edges):
            k = max(self.least[e], math.ceil(self.bend[e] * fine / BEND - 1e-6), 1)
            if fine > 1 and any(not self._flat(f) for f in self.around[e]):
                k = max(k, fine)
            if edge.isClosed() and not edge.Degenerated:
                k = max(k, 3)
            r = self.root(e)
            want[r] = max(want.get(r, 1), k)
        if self.spacing and len(self.faces) == 1 and self.square[0]:
            long = [
                sum(self.edges[self.loops[0][0][i][0]].Length for i in (k, k + 2)) for k in (0, 1)
            ]
            for i, count in zip((0, 1) if long[0] >= long[1] else (1, 0), self.spacing):
                want[self.root(self.loops[0][0][i][0])] = max(1, int(count)) / 2.0
        return [want[self.root(e)] for e in range(len(self.edges))]

    def _flat(self, f):
        return self.faces[f].Surface.TypeId == "Part::GeomPlane"

    def _is_sharp(self, e):
        there = self.around[e]
        if len(there) != 2 or there[0] == there[1] or self.edges[e].Degenerated:
            return False
        a, b = self.edges[e].ParameterRange
        for t in (0.21, 0.5, 0.83):
            normals = []
            for f in there:
                curve, first, last = next(
                    c for loop in self.loops[f] for k, _w, c in loop if k == e
                )
                uv = curve.value(first + t * (last - first))
                normals.append(np.array(self.faces[f].normalAt(uv.x, uv.y)))
            if math.acos(max(-1.0, min(1.0, float(normals[0] @ normals[1])))) > SHARP:
                return True
        return False

    # ------------------------------------------------------------ the cells
    def cage(self, fine):
        """(the cage whose surface passes through the corners, the body's face under each)."""
        self.counts = [round(2 * k) for k in self._counts(fine)]  # (cells cut in two: always even)
        self.points, self.names, self.cells, self.source = [], {}, [], []
        for f in range(len(self.faces)):
            before = len(self.cells)
            self._face(f, fine)
            if self.faces[f].Orientation == "Reversed":
                self.cells[before:] = [c[::-1] for c in self.cells[before:]]
            self.source += [f] * (len(self.cells) - before)
        cage = fc.Cage(self.points, self.cells)
        cage, new = fc.compact(cage)
        if cage.problems():
            turned = form_create._agree(cage)
            if turned is None:
                raise FormError(tr("These faces do not form one clean body."))
            cage = turned
        self._creases(cage, new)
        cage = form_create.through(cage, cage.points)
        if base.unsound(cage):
            raise FormError(tr("These faces do not form one clean body."))
        return form_create.outward(cage), self.source

    def _name(self, name, place):
        if name not in self.names:
            self.names[name] = len(self.points)
            self.points.append(tuple(place))
        return self.names[name]

    def _on_edge(self, e, step):
        """The point after `step` of the edge's pieces, counted along its own direction."""
        edge, n = self.edges[e], self.counts[e]
        if step in (0, n) or edge.Degenerated:
            corner = edge.firstVertex() if step == 0 else edge.lastVertex()
            return self._name(
                ("v", self._number(corner, self.vertices, self._vertex_at)), corner.Point
            )
        a, b = edge.ParameterRange
        return self._name(("e", e, step), edge.valueAt(a + (b - a) * step / n))

    def _side(self, e, forward, curve):
        """[(point, (u, v))] along a side of a face, as the face runs, its last one left out."""
        curve, first, last = curve
        n, out = self.counts[e], []
        for i in range(n):
            step = i if forward else n - i
            uv = curve.value(first + (last - first) * step / n)
            out.append((self._on_edge(e, step), np.array([uv.x, uv.y])))
        return out

    def _face(self, f, fine):
        face, self.surface = self.faces[f], self.faces[f].Surface
        loops = [[self._side(*side) for side in loop] for loop in self.loops[f]]
        u0, u1, v0, v1 = face.ParameterRange
        du, dv = (self.surface.getDN((u0 + u1) / 2, (v0 + v1) / 2, *n) for n in ((1, 0), (0, 1)))
        self.scale = np.array([max(du.Length, 1e-9), max(dv.Length, 1e-9)])
        self.f, self.inside = f, 0
        rings = [[p for side in loop for p in side] for loop in loops]
        area = _area(np.array([uv for _i, uv in rings[0]]))
        if self.square[f] and len(loops[0]) == 4:
            sides = loops[0]
            if len(sides[0]) == len(sides[2]) and len(sides[1]) == len(sides[3]):
                self._grid(sides, area < 0)
                return
        for k, ring in enumerate(rings):  # (the outline against the clock, holes with it)
            if (_area(np.array([uv for _i, uv in ring])) < 0) == (k == 0):
                # keep the coarse corners at even places when the ring is turned round
                rings[k] = [ring[0]] + ring[1:][::-1]
        self._from_middle(rings, fine)

    def _inner(self, uv):
        self.inside += 1
        place = self.surface.value(float(uv[0]), float(uv[1]))
        return self._name(("f", self.f, self.inside), place)

    def _grid(self, sides, back):
        a, b = len(sides[0]), len(sides[1])
        ring = [p for side in sides for p in side]
        at = {}
        for i in range(a):
            at[(i, 0)], at[(a - i, b)] = ring[i], ring[a + b + i]
        for j in range(b):
            at[(a, j)], at[(0, b - j)] = ring[a + j], ring[2 * a + b + j]
        number = {k: p[0] for k, p in at.items()}
        uv = {k: p[1] for k, p in at.items()}
        for i in range(1, a):
            for j in range(1, b):
                s, t = i / a, j / b
                spot = (1 - t) * uv[(i, 0)] + t * uv[(i, b)] + (1 - s) * uv[(0, j)] + s * uv[(a, j)]
                spot = spot - (1 - s) * (1 - t) * uv[(0, 0)] - s * (1 - t) * uv[(a, 0)]
                spot = spot - (1 - s) * t * uv[(0, b)] - s * t * uv[(a, b)]
                number[(i, j)] = self._inner(spot)
        for i in range(a):
            for j in range(b):
                cell = []
                for k in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                    if number[k] not in cell:
                        cell.append(number[k])
                if len(cell) >= 3:
                    self.cells.append(cell[::-1] if back else cell)

    def _from_middle(self, rings, fine):
        """Coarse cells over the face, each cut into four-cornered ones from its middle."""
        corners, middle_of, loops = [], {}, []
        for ring in rings:
            start = len(corners)
            n = len(ring) // 2
            loops.append(list(range(start, start + n)))
            corners += [ring[2 * i] for i in range(n)]
            for i in range(n):
                middle_of[(start + i, start + (i + 1) % n)] = ring[2 * i + 1][0]
        spots = np.array([uv for _i, uv in corners]) * self.scale
        numbers = [i for i, _uv in corners]
        whole = loops[0]
        if len(loops) == 1 and 3 <= len(whole) <= 6 and _is_round(spots[whole]):
            coarse = [tuple(whole)]
        else:
            extra = self._extra(spots, loops, fine)
            numbers += [self._inner(p / self.scale) for p in extra]
            spots = np.vstack([spots, extra]) if len(extra) else spots
            coarse = _cells(spots, loops, lambda i: self._edge_of(rings, i))
        for cell in coarse:
            centre = self._inner(spots[list(cell)].mean(axis=0) / self.scale)
            k, middles = len(cell), []
            for a, b in zip(cell, cell[1:] + cell[:1]):
                if (a, b) not in middle_of:
                    middle_of[(a, b)] = middle_of[(b, a)] = self._inner(
                        (spots[a] + spots[b]) / 2 / self.scale
                    )
                middles.append(middle_of[(a, b)])
            for i in range(k):
                self.cells.append([numbers[cell[i]], middles[i], centre, middles[i - 1]])

    def _edge_of(self, rings, coarse):
        """The edge under coarse piece number `coarse`, over all rings."""
        for ring in rings:
            n = len(ring) // 2
            if coarse < n:
                name = next(k for k, v in self.names.items() if v == ring[2 * coarse + 1][0])
                return name[1] if name[0] == "e" else self.loops[self.f][0][0][0]
            coarse -= n
        return self.loops[self.f][0][0][0]

    def _extra(self, spots, loops, fine):
        """Places inside a bent face, for cells that are not larger than its bending allows."""
        if self._flat(self.f):
            return np.zeros((0, 2))
        low, high = spots.min(axis=0), spots.max(axis=0)
        step = float((high - low).max()) / (2 + 2 * fine)
        x, y = (np.arange(a + step / 2, b, step) for a, b in zip(low, high))
        out = []
        for j, v in enumerate(y):
            for u in x + (step / 2 if j % 2 else 0):
                p = np.array([u, v])
                if _inside(p, spots, loops) and _far_from(p, spots, loops) > 0.6 * step:
                    out.append(p)
        return np.array(out).reshape(-1, 2)

    def _creases(self, cage, new):
        """Sharp edges, and the points where a sharp line turns a corner."""
        for e, sharp in enumerate(self.sharp):
            if sharp:
                row = [self._on_edge(e, s) for s in range(self.counts[e] + 1)]
                cage.creases.update(fc.edge(new[a], new[b]) for a, b in zip(row, row[1:]))
        lines = {}
        for a, b in set(cage.creases) | set(cage.rim()):
            lines.setdefault(a, []).append(b)
            lines.setdefault(b, []).append(a)
        for name, i in self.names.items():
            if name[0] == "v" and i in new and len(lines.get(new[i], ())) == 2:
                if self._turns(name[1]):
                    cage.corners.add(new[i])

        for e, edge in enumerate(self.edges):
            if edge.Degenerated and self._is_tip(e):
                cage.corners.add(new[self._on_edge(e, 0)])

    def _is_tip(self, e):
        """Whether a side that is one point is a tip (a cone's) and no pole (a ball's)."""
        f = self.around[e][0]
        curve, first, last = next(c for loop in self.loops[f] for k, _w, c in loop if k == e)
        u0, u1, v0, v1 = self.faces[f].ParameterRange
        middle, ways = np.array([(u0 + u1) / 2, (v0 + v1) / 2]), []
        for t in np.linspace(first, last, 5):
            uv = curve.value(float(t))
            uv = np.array([uv.x, uv.y]) * 0.999 + middle * 0.001  # (the pole itself has no normal)
            ways.append(np.array(self.faces[f].normalAt(*uv.tolist())))
        return min(float(ways[0] @ w) for w in ways) < math.cos(SHARP)

    def _turns(self, vertex):
        """Whether two sharp or open edges meet there at an angle."""
        ways = []
        for e, edge in enumerate(self.edges):
            if edge.Degenerated or not (self.sharp[e] or len(self.around[e]) == 1):
                continue
            a, b = edge.ParameterRange
            for t, corner, sign in ((a, edge.firstVertex(), 1), (b, edge.lastVertex(), -1)):
                if corner.isSame(self.vertices[vertex]):
                    ways.append(sign * np.array(edge.tangentAt(t)))
        return len(ways) == 2 and float(ways[0] @ ways[1]) > -math.cos(SHARP)


def _in_a_row(loop):
    """The sides of a face so that each begins where the last one ends, on the face's own flat map (a
    ring's seams come in any order)."""

    def ends(side):
        _e, forward, (curve, first, last) = side
        a, b = (np.array([p.x, p.y]) for p in (curve.value(first), curve.value(last)))
        return (a, b) if forward else (b, a)

    left, out = list(loop[1:]), [loop[0]]
    while left:
        here = ends(out[-1])[1]
        out.append(left.pop(int(np.argmin([np.linalg.norm(ends(s)[0] - here) for s in left]))))
    return out


# -------------------------------------------------------------------- flat geometry
def _area(p):
    q = np.roll(p, -1, axis=0)
    return float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum()) / 2.0


def _turn(a, b, c):
    return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def _is_round(p):
    """Whether every corner of the ring turns left (straight on is allowed once or twice)."""
    size = float(np.ptp(p, axis=0).max()) ** 2
    turns = [_turn(p[i - 1], p[i], p[(i + 1) % len(p)]) for i in range(len(p))]
    return min(turns) > -1e-9 * size and sum(t > 1e-3 * size for t in turns) >= 3


def _inside(p, spots, loops):
    odd = False
    for loop in loops:
        a, b = spots[loop], spots[loop[1:] + loop[:1]]
        across = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
        with np.errstate(divide="ignore", invalid="ignore"):
            x = a[:, 0] + (p[1] - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        odd ^= bool(np.count_nonzero(across & (x > p[0])) % 2)
    return odd


def _far_from(p, spots, loops):
    far = np.inf
    for loop in loops:
        a, b = spots[loop], spots[loop[1:] + loop[:1]]
        way = b - a
        t = np.clip(((p - a) * way).sum(axis=1) / np.maximum((way**2).sum(axis=1), 1e-300), 0, 1)
        far = min(far, float(np.linalg.norm(a + t[:, None] * way - p, axis=1).min()))
    return far


def _cells(spots, loops, edge_of):
    """Triangles over the face (Delaunay's: Bowyer 1981, Watson 1981), joined in pairs. A piece of
    the outline that is no side of a triangle asks for a finer edge (Ruppert's way)."""
    n, middle = len(spots), spots.mean(axis=0)
    size = float(np.ptp(spots, axis=0).max())
    p = np.vstack([spots, middle + size * np.array([[-60, -50], [60, -50], [0, 70]])])
    triangles = [(n, n + 1, n + 2)]
    for i in range(n):
        t = np.array(triangles)
        a, b, c = (p[t[:, k]] - p[i] for k in range(3))
        det = ((a**2).sum(axis=1) * (b[:, 0] * c[:, 1] - c[:, 0] * b[:, 1])
               - (b**2).sum(axis=1) * (a[:, 0] * c[:, 1] - c[:, 0] * a[:, 1])
               + (c**2).sum(axis=1) * (a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]))  # fmt: skip
        bad = det > 1e-12 * size**4
        sides = {}
        for k in np.nonzero(bad)[0]:
            q = triangles[k]
            for e in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                sides[e] = True
        triangles = [q for k, q in enumerate(triangles) if not bad[k]]
        triangles += [(x, y, i) for x, y in sides if (y, x) not in sides]
    out = []
    for q in triangles:
        if max(q) < n and _turn(*p[list(q)]) > 1e-9 * size * size:
            if _inside(p[list(q)].mean(axis=0), spots, loops):
                out.append(q)
    ways = {(q[k], q[(k + 1) % 3]) for q in out for k in range(3)}
    piece = 0
    for loop in loops:
        for a, b in zip(loop, loop[1:] + loop[:1]):
            if (a, b) not in ways:
                raise _Finer(edge_of(piece))
            piece += 1
    flat = fc.Cage(np.column_stack([spots, np.zeros(n)]), out)
    small, new = fc.compact(flat)
    back = {v: k for k, v in new.items()}
    joined, names = tools.paired(small), None
    names = {tuple(np.round(x, 9)): back[i] for i, x in enumerate(small.points.tolist())}
    return [
        tuple(names[tuple(np.round(joined.points[i].tolist(), 9))] for i in f) for f in joined.faces
    ]


def _off(cage, source, faces, tolerance):
    """(the largest distance from the form's surface to the body, looked at between its corners, the
    faces where it is above the tolerance)."""
    import Part
    from FreeCAD import Vector

    made = fs.Refined(cage, 2)
    first = {}
    for q, f in zip(made.quads.tolist(), made.source.tolist()):
        for i in q:
            if i >= len(cage.points):
                first.setdefault(i, f)
    picked = sorted(first)
    if len(picked) > 1500:
        picked = picked[:: len(picked) // 1500 + 1]
    worst, whole, where = 0.0, None, set()
    for i in picked:
        vertex = Part.Vertex(Vector(*made.points[i]))
        f = source[first[i]]
        far = vertex.distToShape(faces[f])[0]
        if far > worst and far > 0.5 * tolerance:  # (perhaps it lies nearer to the next face)
            whole = whole or Part.Compound(faces)
            far = min(far, vertex.distToShape(whole)[0])
        if far > tolerance:
            where.add(f)
        worst = max(worst, far)
    return worst, where
