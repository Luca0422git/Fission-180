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

from . import merge_faces, surface_geom
from .i18n import tr

V = App.Vector
STEEP = 0.17  # cos 80: a rim face steeper than this along the pull cannot carry a lip


_kept = []  # the last few rims: one step asks for the same rim three or four times


def rim_on(shape, edges, direction=None, turns=()):
    """CurvedRim(...), the one made before when the shape, the edges and the direction are the
    same (each asker holds its own copy of the shape, so they are compared by their points)."""

    def rounded(point):
        return (round(point.x, 7), round(point.y, 7), round(point.z, 7))

    key = (
        tuple(direction) if direction is not None else None,
        tuple(tuple(turn.Q) for turn in turns),
        len(shape.Faces),
        round(shape.Area, 6),
        tuple(rounded(v.Point) for v in shape.Vertexes),
        tuple(rounded(e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))) for e in edges),
    )
    for kept_key, rim in _kept:
        if kept_key == key:
            return rim
    rim = CurvedRim(shape, edges, direction, turns)
    _kept.insert(0, (key, rim))
    del _kept[4:]
    return rim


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
        self._feet, self._slabs, self._span = {}, {}, None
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
            raise self.flat.LipError(tr("These edges are on no face of the part: pick them again."))
        if direction is not None and V(*direction).Length > 1e-9:
            way = V(*direction)
            candidates, axes = [way, way * -1.0], 2
        else:
            candidates = [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)]
            for turn in turns:
                candidates += [turn.multVec(axis) for axis in list(candidates[:3])]
            axes = 2 * len(candidates)
            candidates += [way * -1.0 for way in candidates]
            candidates += _along_the_walls(beside)
        found = []
        for way in candidates:
            way = V(way)
            way.normalize()
            chosen, least, lean = [], 1.0, 0.0
            for faces in beside:
                rated = sorted(
                    (
                        (min(n.dot(way) for n in normals), i)
                        for i, (_f, normals) in enumerate(faces)
                    ),
                    reverse=True,
                )
                least = min(least, rated[0][0])
                chosen.append(faces[rated[0][1]][0])
                for _rate, i in rated[1:]:
                    lean = max(lean, max(abs(n.dot(way)) for n in faces[i][1]))
            # (an axis is taken before a direction worked out from the walls, unless the walls
            # say clearly otherwise: walls with a draft lean a little)
            score = least - lean - (0.1 if len(found) >= axes else 0.0)
            found.append((score, least, way, chosen))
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
                tr("This parting line runs straight up beside some of the edges, along the "
                "direction the parts come apart: no lip fits there. Make a Lip on each side of "
                "it, or pick another Direction.")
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
        self.pieces = []  # [(edge, its first parameter, its last)] in chain order
        self.beside = []  # the rim face beside each of them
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
            self.beside.append(self._rim_face_at(edge))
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

    def _rim_face_at(self, edge):
        import Part

        probe = Part.Vertex(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        return min(self.faces, key=lambda face: face.distToShape(probe)[0])

    def _reach(self):
        """(least, most) height of the rim's faces along the pull, with room to spare."""
        if self._span is not None:
            return self._span
        low, high = None, None
        for face in self.faces:
            for point in [v.Point for v in face.Vertexes] + face.tessellate(0.5)[0]:
                at = (point - self.origin).dot(self.normal)
                low = at if low is None else min(low, at)
                high = at if high is None else max(high, at)
        self._span = (low - 1.0, high + 1.0)
        return self._span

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
                for piece in self.face.section(sheet).Edges:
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
        edges (a < 0, the groove's clearance) their surfaces go on."""
        key = (round(a, 9), round(b, 9))
        if key in self._feet:
            return self._feet[key]
        faces = []
        low, high = self._reach()
        patch = self._patch(a, b)
        if patch is not None:
            band = self.shadow.band(a, b).translated(self.normal * low)
            faces += patch.common(band.extrude(self.normal * (high - low))).Faces
            if len(faces) == 1:
                self._feet[key] = faces[0]
                return faces[0]
            faces = []
        if b > 1e-9:
            band = self.shadow.band(max(a, 0.0), b).translated(self.normal * low)
            faces += self.face.common(band.extrude(self.normal * (high - low))).Faces
        if a < -1e-9:
            faces += self._past_the_edges(min(b, 0.0), a)
        if not faces:
            raise self.flat.LipError(tr("These edges give no band on the rim: pick other edges."))
        shape = faces[0]
        if len(faces) > 1:
            shape = surface_geom.sew(faces)
            try:
                shape = merge_faces.refined(shape)
            except Exception:
                pass
        self._feet[key] = shape
        return shape

    def _patch(self, a, b):
        """The surface of the rim when it is one surface that reaches from a to b mm from the
        edges, else None."""
        if len(self.faces) != 1:
            return None
        try:
            patch = _larger(self.faces[0], 2.0 * max(0.0, -a) + 0.5)
            if _covers(patch, self.shadow.band(a, b), self.normal, self._reach()):
                return patch
        except Exception:
            pass
        return None

    def _sheet(self, a, b):
        """The rim's surface, at least from a to b mm from the edges."""
        return self._patch(a, b) or self.foot(a, b)

    def _past_the_edges(self, near, far):
        """The rim's surfaces beside the edges, between `near` and `far` mm (both 0 or less)
        out from them: each edge's strip on the surface of the rim face it bounds, or, where
        that surface ends at the edge, level with the edge."""
        import Part

        low, high = self._reach()
        rows = [self._moved(near), self._moved(far)]
        out = []
        for i, (p, q) in enumerate(zip(*rows)):
            strip = Part.makeRuledSurface(p, q)
            area = strip.Area
            column = strip.translated(self.normal * low).extrude(self.normal * (high - low))
            try:
                found = _larger(self.beside[i], 2.0 * abs(far) + 0.5).common(column).Faces
                if sum(_shadow_area(f, self.normal) for f in found) < area * (1.0 - 1e-4):
                    found = []
            except Exception:
                found = []
            if not found:
                found = [Part.makeRuledSurface(self._lifted(i, p), self._lifted(i, q))]
            out += found
        return out

    def _moved(self, offset):
        """The shadow's edges moved `offset` mm (0 or less: away from the rim), one for one."""
        if abs(offset) < 1e-9:
            return self.flat_edges
        wire = self.shadow.offset(self.shadow.side * offset)
        left = list(wire.Edges)
        if len(left) != len(self.flat_edges):
            raise self.flat.LipError(
                tr("The clearance does not fit round a corner of these edges: make it smaller.")
            )
        out = []
        for edge in self.flat_edges:
            middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
            probe = middle

            def gap(other):
                centre = other.valueAt(0.5 * (other.FirstParameter + other.LastParameter))
                return (centre - probe).Length

            match = min(left, key=gap)
            left.remove(match)
            out.append(match)
        return out

    def _lifted(self, i, flat):
        """`flat` (a moved shadow edge) at the height of the edge it was moved from."""
        edge, first, last = self.pieces[i]
        one, two = flat.FirstParameter, flat.LastParameter
        start = self._flattened(edge.valueAt(first))
        if (flat.valueAt(one) - start).Length > (flat.valueAt(two) - start).Length:
            one, two = two, one
        points = []
        for k in range(17):
            share = k / 16.0
            at = edge.valueAt(first + (last - first) * share)
            points.append(
                flat.valueAt(one + (two - one) * share)
                + self.normal * (at - self.origin).dot(self.normal)
            )
        return _curve_through(points)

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
        """The band (a, b) of the rim swept by the vector `move`: the band's upright column
        between the rim's surface and that surface moved. (Sweeping the rim's faces themselves
        gives sides that OpenCASCADE does not know to be flat or round: every cut with them
        took 20 times as long, and some came back uncut.)"""
        key = (round(a, 9), round(b, 9), tuple(round(c, 9) for c in move))
        if key in self._slabs:
            return self._slabs[key]
        low, high = self._reach()
        far = move.dot(self.normal)
        low, high = low + min(0.0, far), high + max(0.0, far)
        band = self.shadow.band(a, b)
        column = band.translated(self.normal * low).extrude(self.normal * (high - low))
        room = 0.5 if not self.wall else min(0.5, max(0.0, 0.5 * (self.wall - b)))
        sheet = self._sheet(a - 0.5, b + room)
        volume = band.Area * abs(far)
        for way in (self._from_faces, self._from_pieces)[:: 1 if len(sheet.Faces) == 1 else -1]:
            try:
                solid = way(column, sheet, move, far)
            except Exception:
                continue
            if solid is not None and abs(solid.Volume - volume) < 1e-3 * volume:
                self._slabs[key] = solid
                return solid
        raise self.flat.LipError(tr("No lip could be made on this parting line."))

    def _from_faces(self, column, sheet, move, _far):
        """The column's part in what the sheet's faces sweep."""
        parts = [column.common(face.extrude(move)) for face in sheet.Faces]
        solids = [solid for part in parts for solid in part.Solids]
        solid = solids[0] if len(solids) == 1 else solids[0].fuse(solids[1:])
        return merge_faces.refined(solid)

    def _from_pieces(self, column, sheet, move, far):
        """The column cut at the sheet and at the sheet moved: what lies between."""
        parts = column.generalFuse([sheet, sheet.translated(move)])[1][0]
        kept = []
        for piece in [solid for part in parts for solid in part.Solids]:
            at = self.height(_inside(piece), sheet)
            if at is not None and min(0.0, far) < at < max(0.0, far):
                kept.append(piece)
        if not kept:
            return None
        solid = kept[0] if len(kept) == 1 else kept[0].fuse(kept[1:])
        return merge_faces.refined(solid)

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
            tr("The drafted section could not be built along this parting line: set the drafts "
            "to 0.")
        )

    # -- where a point is, for the rounds -----------------------------------------------------------
    def height(self, point, surface=None):
        """How far `point` is past the rim's faces (or past `surface`) along the pull, or None
        beside them."""
        import Part

        low, high = self._reach()
        flat = self._flattened(point)
        line = Part.makeLine(flat + self.normal * low, flat + self.normal * high)
        near = None
        for vertex in (surface or self.face).section(line).Vertexes:
            at = (point - vertex.Point).dot(self.normal)
            near = at if near is None or abs(at) < abs(near) else near
        return near

    def far(self, point):
        """How far `point` is from the edges, seen along the pull."""
        import Part

        return self.shadow.wire.distToShape(Part.Vertex(self._flattened(point)))[0]


def _along_the_walls(beside):
    """Directions that the faces beside the edges run along: square to two of their normals (a
    housing turned in space has its walls along no axis)."""
    ways = []
    for faces in beside:
        for _face, normals in faces:
            for normal in normals[::2]:
                if not any(abs(normal.dot(w)) > 0.999 for w in ways):
                    ways.append(normal)
    ways = ways[:12]
    found = []
    for i, one in enumerate(ways):
        for other in ways[i + 1 :]:
            way = one.cross(other)
            if way.Length < 0.3:
                continue
            way.normalize()
            if not any(abs(way.dot(w)) > 0.9999 for w in found):
                found.append(way)
    return found + [way * -1.0 for way in found]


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
            point = edge.valueAt(
                edge.FirstParameter + k * (edge.LastParameter - edge.FirstParameter)
            )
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
        if all(
            ((p - first) - way * (p - first).dot(way)).Length < 1e-6 * max(1.0, size)
            for p in points
        ):
            return Part.makeLine(first, last)
    try:
        # (a whole turn: its end is its start)
        third = points[len(points) // 3]
        arc = Part.Arc(first, points[len(points) // 2], last if chord.Length > 1e-7 else third)
        circle = (
            arc.Circle
            if hasattr(arc, "Circle")
            else Part.Circle(
                first, points[len(points) // 2], last if chord.Length > 1e-7 else third
            )
        )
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


def _larger(face, margin):
    """The face's surface over a bigger rectangle, about `margin` mm more all round (as far as
    the surface goes)."""
    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    su, sv = 1e-4 * (u1 - u0), 1e-4 * (v1 - v0)
    du = max(1e-9, (surface.value(u + su, v) - surface.value(u - su, v)).Length / (2.0 * su))
    dv = max(1e-9, (surface.value(u, v + sv) - surface.value(u, v - sv)).Length / (2.0 * sv))
    a0, a1, b0, b1 = surface.bounds()
    wide = (max(a0, u0 - margin / du), min(a1, u1 + margin / du))
    high = (max(b0, v0 - margin / dv), min(b1, v1 + margin / dv))
    return surface.toShape(wide[0], wide[1], high[0], high[1])


def _covers(patch, band, direction, reach):
    """True when `patch` lies over the whole of `band` (a flat face square to `direction`)."""
    import Part

    low, high = reach
    points = [
        e.valueAt(e.FirstParameter + k * (e.LastParameter - e.FirstParameter))
        for e in band.Edges
        for k in (0.0, 0.5)
    ]
    return all(
        patch.section(Part.makeLine(p + direction * low, p + direction * high)).Vertexes
        for p in points
    )


def _shadow_area(face, direction):
    """The face's area seen along `direction`: what it sweeps in 1 mm."""
    try:
        return face.extrude(direction).Volume
    except Exception:
        return 0.0


def _inside(solid):
    """A point inside the solid (its centre may be in the hole of a ring)."""
    centre = solid.CenterOfMass
    if solid.isInside(centre, 1e-6, False):
        return centre
    for face in solid.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for i, j in ((0.5, 0.5), (0.31, 0.37), (0.71, 0.13), (0.17, 0.83)):
            u, v = u0 + i * (u1 - u0), v0 + j * (v1 - v0)
            if not face.isPartOfDomain(u, v):
                continue
            normal = V(face.normalAt(u, v))
            for depth in (0.02, 0.005):
                point = face.valueAt(u, v) - normal * depth
                if solid.isInside(point, 1e-6, False):
                    return point
    return centre


def _outlines(shape):
    """The boundary of a sheet as wires, longest first."""
    import Part

    edges = surface_geom.free_edges(shape)
    return sorted((Part.Wire(c) for c in Part.sortEdges(edges)), key=lambda w: -w.Length)


def _matched(lower, upper, move):
    """[(wire, wire)] pairs of outlines, each upper wire starting and running as its lower one
    does, so that the sides between them do not twist."""
    if len(lower) != len(upper):
        raise ValueError("%d outlines under %d" % (len(lower), len(upper)))  # no-tr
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
            raise ValueError("%d edges under %d" % (len(wire.Edges), len(other.Edges)))  # no-tr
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
