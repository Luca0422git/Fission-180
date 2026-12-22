# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Lip on a parting line that is not flat: two halves split along a curved or a stepped
surface (Fusion's Pull Direction guide sweeps the section along such edges; Fission 180 refused
them until 2026-12-22). No Qt.

The pull direction is one axis for the whole rim. The picked edges are looked at along it (their
shadow on a plane square to it): the lip's and the groove's widths are measured in that shadow,
exactly as on a flat rim (plastic_lip.Rim's own offsets), and their heights along the pull, from
the rim's own faces. So the lip follows the parting line up and down, and slides out of its
groove along the pull."""

import FreeCAD as App

from . import surface_geom

V = App.Vector
STEEP = 0.17  # cos 80: a rim face steeper than this along the pull cannot carry a lip


class CurvedRim:
    """The picked edges on a rim that is not flat, with plastic_lip.Rim's interface: `wire`
    (the edges as they are), `closed`, `normal` (the pull, out of the material), `face` (the rim
    faces beside the edges), `wall`, and the sections made by slab() and section()."""

    curved = True

    def __init__(self, shape, edges, direction=None, turns=()):
        from . import plastic_lip as flat

        import Part

        self.flat = flat
        sorted_edges = Part.__sortEdges__([e.copy() for e in edges])
        self.wire = Part.Wire(sorted_edges)
        if len(self.wire.Edges) != len(edges):
            raise flat.LipError(flat._not_one_chain(edges))
        self.shape = shape
        self.edges = list(edges)
        self.closed = self.wire.isClosed()
        self.normal, self.faces = self._pull(direction, turns)
        self.face = Part.makeCompound(self.faces)
        self.shadow = self._shadow()
        self.side = self.shadow.side
        self.wall = self._wall()

    # -- the pull direction and the faces that make the rim --------------------------------------
    def _pull(self, direction, turns):
        """(unit pull, rim faces). A picked direction is taken either way round; else the axis
        (of the design or of the part) that the walls beside the edges run along most nearly and
        the rim faces look along best."""
        import Part

        beside = []
        for edge in self.edges:
            faces = self.shape.ancestorsOfType(edge, Part.Face)
            looks = []
            for face in faces:
                looks.append((face, _normals(face, edge)))
            beside.append([(f, n) for f, n in looks if n])
        if any(not faces for faces in beside):
            raise self.flat.LipError("These edges are on no face of the part: pick them again.")
        if direction is not None and V(*direction).Length > 1e-9:
            way = V(*direction)
            candidates = [way, way * -1.0]
        else:
            candidates = [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)]
            for turn in turns:
                candidates += [turn.multVec(axis) for axis in list(candidates[:3])]
            candidates += [way * -1.0 for way in candidates]
        found = []
        for way in candidates:
            way = V(way)
            way.normalize()
            chosen, least, lean = [], 1.0, 0.0
            for faces in beside:
                rated = sorted(
                    ((min(n.dot(way) for n in normals), i) for i, (_f, normals) in enumerate(faces)),
                    reverse=True,
                )
                least = min(least, rated[0][0])
                chosen.append(faces[rated[0][1]][0])
                for _rate, i in rated[1:]:
                    lean = max(lean, max(abs(n.dot(way)) for n in faces[i][1]))
            found.append((least - lean, least, way, chosen))
        # an edge between the rim and a flat wall can be looked at along either: the rim is the
        # narrow one of the two
        along = sum(edge.Length for edge in self.edges)
        good = [item for item in found if item[0] > 0.3]
        if good:
            narrow = min(_total_area(item[3]) / along for item in good)
            good = [item for item in good if _total_area(item[3]) / along < 1.5 * narrow]
        _score, least, way, chosen = max(good or found, key=lambda item: item[0])
        if least < STEEP:
            raise self.flat.LipError(
                "This parting line runs straight up beside some of the edges, along the "
                "direction the parts come apart: no lip fits there. Pick the edges on both "
                "sides of it one after the other, or pick another Direction."
            )
        faces = []
        for face in chosen:
            if not any(face.isSame(f) for f in faces):
                faces.append(face)
        return way, faces

    # -- the edges seen along the pull -------------------------------------------------------------
    def _flattened(self, point):
        """`point` moved along the pull onto the plane of the shadow."""
        return point - self.normal * (point - self.origin).dot(self.normal)

    def _shadow(self):
        """A flat Rim of the edges seen along the pull (plastic_lip.Rim without its faces)."""
        import Part

        self.origin = V(self.wire.OrderedVertexes[0].Point)
        self.pieces = []  # [(edge, its first parameter, its last, shadow edge)] in chain order
        ends = [v.Point for v in self.wire.OrderedVertexes]
        if self.closed:
            ends.append(ends[0])
        flat_edges = []
        for edge, start in zip(self.wire.OrderedEdges, ends):
            first, last = edge.FirstParameter, edge.LastParameter
            if (edge.valueAt(first) - start).Length > (edge.valueAt(last) - start).Length:
                first, last = last, first
            points = [
                self._flattened(edge.valueAt(first + (last - first) * i / 16.0)) for i in range(17)
            ]
            if self.closed and len(self.edges) == 1:
                points[-1] = points[0]
            self.pieces.append((edge, first, last))
            flat_edges.append(_curve_through(points))
        self.flat_edges = flat_edges
        rim = self.flat.Rim.__new__(self.flat.Rim)
        rim.wire = Part.Wire(flat_edges)
        rim.closed = self.closed
        rim.normal = V(self.normal)
        rim.edges, rim.faces, rim.shape, rim.wall = flat_edges, [], self.shape, None
        rim.side = 1
        low, high = self._reach()
        best = None
        for side in (1, -1):
            rim.side = side
            try:
                band = rim.band(0.0, 0.05)
                band = band.translated(self.normal * low)
                share = self.face.common(band.extrude(self.normal * (high - low))).Area
            except Exception:
                continue
            if best is None or share > best[1]:
                best = (side, share)
        rim.side = best[0] if best is not None else 1
        return rim

    def _reach(self):
        """(least, most) height of the rim's faces along the pull, with room to spare."""
        low, high = None, None
        for face in self.faces:
            for point in [v.Point for v in face.Vertexes] + face.tessellate(0.5)[0]:
                at = (point - self.origin).dot(self.normal)
                low = at if low is None else min(low, at)
                high = at if high is None else max(high, at)
        return low - 1.0, high + 1.0

    def _wall(self):
        """The rim's width across from the middle of the first edge, seen along the pull."""
        edge = self.flat_edges[0]
        middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        along = V(edge.tangentAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        across = self.normal.cross(along)
        across.normalize()
        import Part

        low, high = self._reach()
        found = None
        for way in (across, across * -1.0):
            line = Part.makeLine(middle, middle + way * 1000.0)
            sheet = line.translated(self.normal * low).extrude(self.normal * (high - low))
            try:
                for piece in self.face.common(sheet).Edges:
                    ends = [self._flattened(v.Point) for v in piece.Vertexes]
                    near = min((p - middle).Length for p in ends)
                    if near < 1e-4:
                        width = max((p - middle).Length for p in ends)
                        found = width if found is None else max(found, width)
            except Exception:
                continue
        return found

    # -- the rim's surface over a band of the shadow ------------------------------------------------
    def foot(self, a, b):
        """The rim's own faces between a and b mm from the edges, towards the rim. Past the
        edges (a < 0, the groove's clearance) they go on level, square to the edge."""
        import Part

        faces = []
        low, high = self._reach()
        if b > 1e-9:
            band = self.shadow.band(max(a, 0.0), b).translated(self.normal * low)
            faces += self.face.common(band.extrude(self.normal * (high - low))).Faces
        if a < -1e-9:
            faces += self._past_the_edges(min(b, 0.0), a)
        if not faces:
            raise self.flat.LipError("These edges give no band on the rim: pick other edges.")
        if len(faces) == 1:
            return faces[0]
        return surface_geom.sew(faces)

    def _past_the_edges(self, near, far):
        import Part

        rows = [self._raised(near), self._raised(far)]
        return [Part.makeRuledSurface(p, q) for p, q in zip(*rows)]

    def _raised(self, offset):
        """The edges moved `offset` mm sideways in the shadow (< 0: away from the rim), each
        point as high as the edge's point beside it."""
        if abs(offset) < 1e-9:
            return [piece[0] for piece in self.pieces]
        import Part

        moved = self.shadow.offset(self.shadow.side * offset) if self.closed else None
        out = []
        for i, (edge, first, last) in enumerate(self.pieces):
            flat = self.flat_edges[i]
            f0, f1 = flat.FirstParameter, flat.LastParameter
            points = []
            for k in range(17):
                share = k / 16.0
                on_edge = edge.valueAt(first + (last - first) * share)
                on_flat = self._flattened(on_edge)
                t = flat.Curve.parameter(on_flat)
                t = min(max(t, min(f0, f1)), max(f0, f1))
                across = self.normal.cross(V(flat.tangentAt(t)))
                across.normalize()
                points.append((on_edge, on_flat, across))
            sign = self._towards_rim(points[8][1], points[8][2])
            row = [on_edge + across * (sign * offset) for on_edge, _f, across in points]
            if moved is not None:
                # (the corners where the moved edges meet)
                for end in (0, -1):
                    row[end] = self._corner(moved, row[end])
            out.append(_curve_through(row))
        return out

    def _towards_rim(self, point, across):
        import Part

        low, high = self._reach()
        line = Part.makeLine(point + across * 0.02, point + across * 0.03)
        sheet = line.translated(self.normal * low).extrude(self.normal * (high - low))
        return 1.0 if self.face.common(sheet).Edges else -1.0

    def _corner(self, moved, point):
        """`point` moved sideways onto the nearest corner of the moved shadow."""
        flat = self._flattened(point)
        nearest = min((v.Point for v in moved.Vertexes), key=lambda p: (p - flat).Length)
        return nearest + (point - flat)

    def fits(self, a, b):
        """True when the band (a, b) lies on the rim's faces."""
        band = self.shadow.band(a, b)
        try:
            lifted = self.foot(a, b)
        except Exception:
            return False
        got = sum(_shadow_area(face, self.normal) for face in lifted.Faces)
        return got >= band.Area * (1.0 - 1e-3) - 1e-6

    def slab(self, a, b, move):
        """The band (a, b) of the rim swept by the vector `move`."""
        return _swept(self.foot(a, b), move)

    def section(self, bottom, top, height, vector):
        """plastic_lip.section_solid on this rim."""
        import Part

        move = vector * height
        if abs(bottom[0] - top[0]) < 1e-9 and abs(bottom[1] - top[1]) < 1e-9:
            return self.slab(bottom[0], bottom[1], move)
        low = self.foot(*bottom)
        high = self.foot(*top).translated(move)
        try:
            rings = _matched(_outlines(low), _outlines(high), move)
            sides = []
            for one, other in rings:
                sides += Part.makeLoft([one, other], False, True).Faces
            shell = surface_geom.sew(low.Faces + high.Faces + sides, 1e-3)
            from . import shell_solid

            solid = shell_solid.solid_of(shell.Shells[0] if shell.Shells else shell)
            if solid.isValid() and solid.Volume > 1e-9 and solid.isClosed():
                return solid
        except Exception as exc:
            self.flat.log("lip: the drafted section on this parting line failed: %s" % exc)
        raise self.flat.LipError(
            "The drafted section could not be built along this parting line: set the drafts "
            "to 0."
        )

    # -- where a point is, for the rounds -----------------------------------------------------------
    def height(self, point):
        """How far `point` is past the rim's faces along the pull, or None beside them."""
        import Part

        low, high = self._reach()
        flat = self._flattened(point)
        line = Part.makeLine(flat + self.normal * low, flat + self.normal * high)
        near = None
        for vertex in self.face.section(line).Vertexes:
            at = (point - vertex.Point).dot(self.normal)
            near = at if near is None or abs(at) < abs(near) else near
        return near

    def far(self, point):
        """How far `point` is from the edges, seen along the pull."""
        import Part

        return self.shadow.wire.distToShape(Part.Vertex(self._flattened(point)))[0]


def _total_area(faces):
    kept = []
    for face in faces:
        if not any(face.isSame(f) for f in kept):
            kept.append(face)
    return sum(face.Area for face in kept)


def _normals(face, edge):
    """The outward unit normals of `face` at five points of `edge`."""
    found = []
    for k in (0.02, 0.25, 0.5, 0.75, 0.98):
        try:
            point = edge.valueAt(edge.FirstParameter + k * (edge.LastParameter - edge.FirstParameter))
            u, v = face.Surface.parameter(point)
            normal = V(face.normalAt(u, v))
            normal.normalize()
            found.append(normal)
        except Exception:
            continue
    return found


def _curve_through(points):
    """A line or an arc when the points lie on one (the usual corners of a box seen along its
    walls: their offsets then stay exact), else a smooth curve through them."""
    import Part

    first, last = points[0], points[-1]
    chord = last - first
    size = max((p - first).Length for p in points)
    if chord.Length > 1e-7:
        way = V(chord)
        way.normalize()
        if all(((p - first) - way * (p - first).dot(way)).Length < 1e-6 * max(1.0, size)
               for p in points):
            return Part.makeLine(first, last)
    try:
        # (a whole turn: its end is its start)
        third = points[len(points) // 3]
        arc = Part.Arc(first, points[len(points) // 2], last if chord.Length > 1e-7 else third)
        circle = arc.Circle if hasattr(arc, "Circle") else Part.Circle(
            first, points[len(points) // 2], last if chord.Length > 1e-7 else third)
        off = [abs((p - circle.Center).Length - circle.Radius) for p in points]
        if max(off) < 1e-6 * max(1.0, size):
            if chord.Length <= 1e-7:
                return Part.Edge(circle)
            return arc.toShape()
    except Exception:
        pass
    curve = Part.BSplineCurve()
    if chord.Length <= 1e-7:
        curve.interpolate(points[:-1], PeriodicFlag=True)
    else:
        curve.interpolate(points)
    return curve.toShape()


def _shadow_area(face, direction):
    """The face's area seen along `direction`: what it sweeps in 1 mm."""
    try:
        return face.extrude(direction).Volume
    except Exception:
        return 0.0


def _swept(shape, move):
    solids = [face.extrude(move) for face in shape.Faces]
    if len(solids) == 1:
        return solids[0]
    out = solids[0].fuse(solids[1:])
    return out.Solids[0] if len(out.Solids) == 1 else out


def _outlines(shape):
    """The boundary of a sheet as wires, longest first."""
    import Part

    edges = surface_geom.free_edges(shape)
    return sorted((Part.Wire(c) for c in Part.sortEdges(edges)), key=lambda w: -w.Length)


def _matched(lower, upper, move):
    """[(wire, wire)] pairs of outlines, each upper wire starting and running as its lower one
    does, so that the sides between them do not twist."""
    if len(lower) != len(upper):
        raise ValueError("%d outlines under %d" % (len(lower), len(upper)))
    import Part

    pairs = []
    left = list(upper)
    for wire in lower:
        centre = wire.CenterOfMass + move
        other = min(
            left, key=lambda w: abs(w.Length - wire.Length) + (w.CenterOfMass - centre).Length
        )
        left.remove(other)
        if len(other.Edges) != len(wire.Edges):
            raise ValueError("%d edges under %d" % (len(wire.Edges), len(other.Edges)))
        points = [v.Point + move for v in wire.OrderedVertexes]
        there = [v.Point for v in other.OrderedVertexes]
        n = len(there)
        if n > 1:
            best = None
            for back in (False, True):
                for shift in range(n):
                    order = [(shift + (-i if back else i)) % n for i in range(n)]
                    gap = sum((there[k] - p).Length for k, p in zip(order, points))
                    if best is None or gap < best[0]:
                        best = (gap, back, shift)
            _gap, back, shift = best
            edges = other.OrderedEdges
            if back:
                chain = [edges[(shift - 1 - i) % n] for i in range(n)]
            else:
                chain = [edges[(shift + i) % n] for i in range(n)]
            other = Part.Wire(chain)
        pairs.append((wire, other))
    return pairs
