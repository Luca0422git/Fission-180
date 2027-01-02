# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft of side walls that OpenCASCADE's draft cannot tilt, without GUI code (drafting.py
calls it for the faces FreeCAD's PartDesign::Draft refuses).

Fusion drafts any face that runs along the pull direction: flat, round, or free-form (the
side of an extruded spline or ellipse). OpenCASCADE's draft (BRepOffsetAPI_DraftAngle,
behind FreeCAD's Draft) only knows planes, and cylinders / cones whose axis is the pull
direction: every other face is skipped with "Failed to add some face for drafting".

A "wall" is a face whose normal is square to the pull direction everywhere: the side of a
shape extruded along the pull direction. Its cross-section C (the curve where it meets the
fixed plane) stays where it is; the drafted wall is the ruled surface W through C whose
rulings lean by the draft angle from the pull direction, toward the inside of the part on
the pull side (a positive angle makes the part narrower toward the pull direction, as
Fusion does). At the height h above the fixed plane, W lies h * tan(angle) inside the old
wall: on a straight wall W is a plane, on a round one a cone, otherwise a ruled B-spline.

How the solid is changed: the thin slab next to the wall (the wall thickened inward and
outward, as far as its edges go) is split by W. Material inside the wall but outside W is
taken away, room outside the wall but inside W is filled. The slab's top and bottom follow
the wall's own edges, so caps square to the pull direction (the usual top and bottom faces)
end exactly on W. Where the wall ends at a face that is not drafted with it, the slab goes
on past the end and the filling stops at that face, so the face meets W like Fusion's.

Walls that touch each other are drafted together in one cut and one fuse: tangent chains of
flat, round and free-form walls stay tangent.

What comes out is looked at (misplaced): a face that lies on no drafted wall and on no face that
is not drafted means that a piece of a wall was left standing. Then drafting._walls tries again,
slab by slab and with walls that go on along their own curves (_Bent), or the draft is refused.
(Made-up parts of two prisms, judged by their sections: 19 of 72 came out wrong and were reported
as done; with the look and the second tries none of them. 2026-12-30.)

A free-form wall that is no plain band (a hole, a notch, a rib or a step in it) is first drafted as
the whole band it was cut out of, and gets its holes and ribs back (_whole).
"""

import math
from . import edge_faces
from . import kernel_offset
from . import merge_faces
from .piecewise import in_pieces
from .i18n import tr, trn

WALL_TOL = 1e-5  # |normal . pull| below this everywhere: the face runs along the pull
TOL = 1e-7


def _err(message):
    from .drafting import DraftError

    return DraftError(message)


def _unfit(message):
    from .drafting import Unfit

    return Unfit(message)


def _unit(vector):
    v = vector.__class__(vector)
    if v.Length > 1e-12:
        v.normalize()
    return v


# -- which faces ------------------------------------------------------------------------------
def kind(face):
    return face.Surface.__class__.__name__


def native_ok(face, pull, parallel=1.0 - 1e-6):
    """True when OpenCASCADE's draft can tilt the face (FreeCAD's Draft does it)."""
    name = kind(face)
    if name == "Plane":
        u, v = face.Surface.parameter(face.CenterOfMass)
        return abs(_unit(face.normalAt(u, v)).dot(pull)) < parallel
    if name in ("Cylinder", "Cone"):
        return abs(_unit(face.Surface.Axis).dot(pull)) >= parallel
    return False


def is_wall(face, pull):
    """True when the face runs along the pull direction (its normal square to it everywhere)."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
    except Exception:
        return False
    seen = 0
    for i in range(5):
        for j in range(5):
            u = u0 + (u1 - u0) * (0.05 + 0.225 * i)
            v = v0 + (v1 - v0) * (0.05 + 0.225 * j)
            try:
                normal = face.normalAt(u, v)
            except Exception:
                continue  # a degenerate point of the surface
            if normal.Length < 1e-12:
                continue
            if abs(_unit(normal).dot(pull)) > WALL_TOL:
                return False
            seen += 1
    return seen >= 5


def _adjacent(face_a, face_b):
    for edge in face_a.Edges:
        for other in face_b.Edges:
            if edge.isSame(other):
                return True
    return False


# A live preview rebuilds the draft many times on the same shape (only the angle changes):
# what does not depend on the angle (which faces are walls, their cross-sections, ends and
# neighbours) is worked out once and kept here, keyed by drafting.shape_key.
_CACHE = {}
_CACHE_SIZE = 256


def _cached(key, make):
    if key not in _CACHE:
        if len(_CACHE) >= _CACHE_SIZE:
            _CACHE.clear()
        _CACHE[key] = make()
    return _CACHE[key]


def forget():
    """Let go of the kept shapes (drafting.forget: a Draft dialog or a design closed)."""
    _CACHE.clear()


def _vec_key(v):
    return (round(v.x, 9), round(v.y, 9), round(v.z, 9))


def engine_names(shape, names, pull):
    """The faces of `names` this module drafts: the walls OpenCASCADE cannot tilt, and the
    walls joined to them through other picked walls (a tangent chain of flat, round and
    spline walls is drafted as one, so it stays tangent)."""
    from .drafting import shape_key

    key = ("engine", shape_key(shape), tuple(names), _vec_key(pull))
    return list(_cached(key, lambda: (_engine_names(shape, names, pull), shape))[0])


def _engine_names(shape, names, pull):
    faces = {}
    for name in names:
        try:
            faces[name] = shape.getElement(name)
        except Exception:
            continue
    walls = [n for n, f in faces.items() if is_wall(f, pull)]
    group = [n for n in walls if not native_ok(faces[n], pull)]
    todo = list(group)
    while todo:
        name = todo.pop()
        for other in walls:
            if other not in group and _adjacent(faces[name], faces[other]):
                group.append(other)
                todo.append(other)
    return [n for n in names if n in group]


# -- the cross-section of one wall ----------------------------------------------------------
def _heights(face, pull, origin):
    values = []
    for edge in face.Edges:
        try:
            points = edge.discretize(24)
        except Exception:
            points = [v.Point for v in edge.Vertexes]
        values += [(p - origin).dot(pull) for p in points]
    return min(values), max(values)


def _big_plane(point, normal, size):
    import Part

    plane = Part.Plane(point, normal)
    return plane.toShape(-size, size, -size, size)


class _Wall:
    """One wall: its cross-section on the fixed plane and what the draft does to it."""

    whole_band = False  # drafted as the whole band it was cut out of (_whole)

    def __init__(self, shape, name, origin, pull, tan_a, size):
        self.name = name
        self.face = shape.getElement(name)
        self.origin = origin
        self.pull = pull
        self.tan_a = tan_a
        self.size = size
        self.hmin, self.hmax = _heights(self.face, pull, origin)
        if self.hmax - self.hmin < 1e-6:
            raise _err(tr("{face} has no height along the pull direction.", face=name))
        # the cross-section: the face's surface (untrimmed) cut at mid height, moved to the plane
        hmid = 0.5 * (self.hmin + self.hmax)
        surface = self.face.Surface
        curve = self._extruded_curve(surface)
        if curve is None:
            curve = self._section_curve(surface, hmid)
        self.curve = curve  # Part.Edge on the fixed plane
        self.closed = curve.isClosed()
        self.u0, self.u1 = curve.FirstParameter, curve.LastParameter
        # which way is out of the part
        um = 0.5 * (self.u0 + self.u1)
        point = curve.valueAt(um) + pull * hmid
        u, v = surface.parameter(point)
        out = _unit(self.face.normalAt(u, v))
        self.sign = 1.0 if self._side(um).dot(out) >= 0 else -1.0
        self.kind = self._geometry_kind()
        self._radii()
        self._ends(shape)

    def _extruded_curve(self, surface):
        """The side of an extrusion along the pull: its own profile curve, exact, moved onto
        the fixed plane (a section of the surface would be an approximation)."""
        if kind(self.face) != "SurfaceOfExtrusion":
            return None
        try:
            if abs(_unit(surface.Direction).dot(self.pull)) < 1.0 - 1e-9:
                return None
            u0, u1 = self.face.ParameterRange[:2]
            edge = surface.BasisCurve.toShape(u0, u1)
        except Exception:
            return None
        start = edge.valueAt(edge.FirstParameter)
        edge.translate(self.pull * (-(start - self.origin).dot(self.pull)))
        return edge

    def _section_curve(self, surface, hmid):
        """The face's surface (untrimmed) cut at mid height, moved onto the fixed plane; one
        smooth curve (planes and round faces give exact lines and circles)."""
        import Part

        patch = surface.toShape(*self.face.ParameterRange)
        cut = patch.section(_big_plane(self.origin + self.pull * hmid, self.pull, self.size))
        edges = [e for e in cut.Edges if e.Length > 1e-7]
        if not edges:
            raise _err(tr("The cross-section of {face} could not be found.", face=self.name))
        if len(edges) > 1 or (
            edges[0].Curve.__class__.__name__ == "BSplineCurve"
            and edges[0].Curve.Continuity == "C0"
        ):
            try:
                edges = Part.__sortEdges__(edges)
                wire = Part.Wire(edges)
                count = max(64, min(400, int(wire.Length / 0.05)))
                points = wire.discretize(count)
                curve = Part.BSplineCurve()
                closed = wire.isClosed()
                if closed:
                    points = points[:-1]
                    curve.interpolate(points, PeriodicFlag=True)
                else:
                    curve.approximate(points, DegMin=3, DegMax=8, Tolerance=1e-6, Continuity="C2")
                edges = [curve.toShape()]
            except Exception:
                raise _err(tr("The cross-section of {face} could not be made smooth.", face=self.name))
        edge = edges[0].copy()
        start = edge.valueAt(edge.FirstParameter)
        edge.translate(self.pull * (-(start - self.origin).dot(self.pull)))
        return edge

    # 2D helpers (vectors in 3D, square to the pull direction)
    def _side(self, u):
        return _unit(self.pull.cross(self.curve.tangentAt(u)))

    def normal(self, u):
        """Out of the part, square to the pull direction, at the cross-section's u."""
        return self._side(u) * self.sign

    def _geometry_kind(self):
        name = self.curve.Curve.__class__.__name__
        if name in ("Line", "LineSegment"):
            return "line"
        if name in ("Circle", "ArcOfCircle"):
            return "circle"
        return "curve"

    def shift(self, h):
        """How far the drafted wall lies out of the old one at height h (negative: in)."""
        return -h * self.tan_a

    def _radii(self):
        """The tightest bend of the cross-section with its centre inside / outside the part:
        offsetting further than that toward the centre folds the curve over."""
        self.r_in = self.r_out = float("inf")
        if self.kind == "line":
            return
        count = 48
        for i in range(count + 1):
            u = self.u0 + (self.u1 - self.u0) * i / count
            try:
                k = self.curve.curvatureAt(u)
            except Exception:
                continue
            if k < 1e-9:
                continue
            try:
                center = self.curve.centerOfCurvatureAt(u)
            except Exception:
                continue
            side = (center - self.curve.valueAt(u)).dot(self.normal(u))
            if side < 0:
                self.r_in = min(self.r_in, 1.0 / k)
            else:
                self.r_out = min(self.r_out, 1.0 / k)

    def _ends(self, shape):
        """For an open wall: per end (u, outward tangent, the face there or None when that face
        is drafted with it is decided later)."""
        self.end_info = []
        if self.closed:
            return
        for u, direction in ((self.u0, -1.0), (self.u1, 1.0)):
            point = self.curve.valueAt(u)
            tangent = _unit(self.curve.tangentAt(u)) * direction
            neighbours, lo, hi = [], None, None
            for edge in self.face.Edges:
                pts = edge.discretize(5)
                flat = [p - self.pull * (p - self.origin).dot(self.pull) for p in pts]
                if all((q - point).Length < 1e-5 for q in flat):
                    hs = [(p - self.origin).dot(self.pull) for p in pts]
                    lo = min(hs) if lo is None else min(lo, min(hs))
                    hi = max(hs) if hi is None else max(hi, max(hs))
                    for i, other in enumerate(shape.Faces, start=1):
                        if other.isSame(self.face):
                            continue
                        if any(e.isSame(edge) for e in other.Edges):
                            neighbours.append("Face%d" % i)
            self.end_info.append(
                {
                    "u": u,
                    "point": point,
                    "tangent": tangent,
                    "faces": neighbours,
                    "lo": lo,
                    "hi": hi,
                }
            )

    def side_of(self, point):
        """(t, h) of a point: t its distance out of the wall's (extended) cross-section, h its
        height above the fixed plane."""
        import Part

        h = (point - self.origin).dot(self.pull)
        q = point - self.pull * h
        if self.kind == "line":
            base = self.curve.valueAt(self.u0)
            return (q - base).dot(self.normal(self.u0)), h
        if self.kind == "circle":
            circle = self.curve.Curve
            center = circle.Center
            center = center - self.pull * (center - self.origin).dot(self.pull)
            radial = (q - center).Length - circle.Radius
            outward = (self.curve.valueAt(self.u0) - center).dot(self.normal(self.u0)) > 0
            return (radial if outward else -radial), h
        vertex = Part.Vertex(q)
        _dist, pairs, info = self.curve.distToShape(vertex)
        u = info[0][2] if info and info[0][0] == "Edge" else self.curve.Curve.parameter(pairs[0][0])
        u = min(max(u, self.u0), self.u1)
        if not self.closed:
            for end in self.end_info:
                if abs(u - end["u"]) < 1e-9 * max(1.0, abs(self.u1 - self.u0)):
                    if (q - end["point"]).dot(end["tangent"]) > 0:
                        return self.end_side(end, point)
        base = self.curve.valueAt(u)
        return (q - base).dot(self.normal(u)), h

    def end_side(self, end, point):
        """(t, h) of a point past an end, the wall going on along its tangent there."""
        h = (point - self.origin).dot(self.pull)
        q = point - self.pull * h
        return (q - end["point"]).dot(self.normal(end["u"])), h

    def inside_drafted(self, point, end=None):
        """True when the point is on the part's side of the drafted wall (past `end`: of the
        wall going on along its tangent there)."""
        t, h = self.side_of(point) if end is None else self.end_side(end, point)
        return t < self.shift(h)

    def end_tool(self, end, reach, length):
        """The drafted wall going on along its tangent past `end` (a splitting tool)."""
        return self._strip(end, self.hmin - reach, self.hmax + reach, length, -0.25 * length)

    # -- the drafted surface (a splitting tool, larger than the slab) --------------------------
    def drafted_surface(self, reach):
        import Part

        lo = self.hmin - reach
        hi = self.hmax + reach
        if self.kind == "line":
            p = self.curve.valueAt(self.u0)
            t = _unit(self.curve.tangentAt(self.u0))
            n = self.normal(self.u0)
            lean = _unit(self.pull - n * self.tan_a)  # going up, inward by tan(angle)
            normal = _unit(t.cross(lean))
            plane = Part.Plane(p, normal)
            u, v = plane.parameter(p)
            s = self.size
            return plane.toShape(u - s, u + s, v - s, v + s)
        if self.kind == "circle":
            circle = self.curve.Curve
            center = circle.Center - self.pull * (circle.Center - self.origin).dot(self.pull)
            outward = (self.curve.valueAt(self.u0) - center).dot(self.normal(self.u0)) > 0
            sgn = 1.0 if outward else -1.0
            r_lo = circle.Radius + sgn * self.shift(lo)
            r_hi = circle.Radius + sgn * self.shift(hi)
            if r_lo <= TOL or r_hi <= TOL:
                raise _err(
                    tr("{face} is too small for this angle: the drafted wall would close up. Try a "
                    "smaller angle.", face=self.name)
                )
            base = center + self.pull * lo
            if abs(r_lo - r_hi) < 1e-9:
                solid = Part.makeCylinder(r_lo, hi - lo, base, self.pull)
            else:
                solid = Part.makeCone(r_lo, r_hi, hi - lo, base, self.pull)
            return [f for f in solid.Faces if kind(f) != "Plane"][0]
        # any other curve: a ruled surface between the cross-section offset at both heights,
        # with flat strips along the tangents past an open curve's ends
        ruled = self._ruled(self.curve, lo, hi)
        faces = list(ruled.Faces)
        if not self.closed:
            for end in self.end_info:
                faces.append(self._strip(end, lo, hi, reach * 2.0 + self.size * 0.25))
        return Part.makeCompound(faces)

    def _offset_edge(self, d, h):
        import Part

        if abs(d) < 1e-12:
            edge = self.curve.copy()
        elif self.kind == "line":
            edge = self.curve.copy()
            edge.translate(self.normal(self.u0) * d)
        elif self.kind == "circle":
            # a concentric circle with the same frame: same parameters, exact
            circle = self.curve.Curve.copy()
            center = circle.Center
            outward = (self.curve.valueAt(self.u0) - center).dot(self.normal(self.u0)) > 0
            radius = circle.Radius + (d if outward else -d)
            if radius <= TOL:
                raise _err(tr("{face} is too small for this angle. Try a smaller angle.", face=self.name))
            circle.Radius = radius
            edge = circle.toShape(self.u0, self.u1)
        else:
            probe = Part.OffsetCurve(self.curve.Curve, 1.0, self.pull)
            um = 0.5 * (self.u0 + self.u1)
            k = 1.0 if (probe.value(um) - self.curve.valueAt(um)).dot(self.normal(um)) > 0 else -1.0
            offset = Part.OffsetCurve(self.curve.Curve, k * d, self.pull)
            # an offset-curve edge makes OpenCASCADE's split / booleans go wrong: a B-spline
            # (same parameters, so the ruled surface stays exact along its rulings)
            edge = offset.toBSpline(self.u0, self.u1).toShape()
        start = edge.valueAt(edge.FirstParameter)
        edge.translate(self.pull * (h - (start - self.origin).dot(self.pull)))
        return edge

    def _ruled(self, curve, lo, hi):
        """Ruled between offset rows; the row on the fixed plane is the cross-section itself
        (exact), so the surface goes exactly through the hinge (a wall drafted about its own
        bottom edge: a near miss there makes OpenCASCADE's split do nothing)."""
        import Part

        faces = [face for _a, _b, face in self._ruled_bands(lo, hi)]
        return faces[0] if len(faces) == 1 else Part.makeCompound(faces)

    def _ruled_bands(self, lo, hi):
        """[(bottom height, top height, ruled face)] of the drafted surface from lo to hi,
        made once per wall and height range: the wedges cut their drafted face out of these
        same surfaces, so FreeCAD's Refine merges it with the pieces the corners leave (it
        merges B-spline faces only when their definitions are identical)."""
        import Part

        cache = self.__dict__.setdefault("_bands", {})
        key = (round(lo, 9), round(hi, 9), round(self.tan_a, 12))
        if key not in cache:
            on_edge = min(abs(self.hmin), abs(self.hmax)) < 1e-6
            heights = [lo, 0.0, hi] if on_edge and lo < -1e-9 and hi > 1e-9 else [lo, hi]
            rows = [self._offset_edge(self.shift(h), h) for h in heights]
            bands = []
            for (ha, bottom), (hb, top) in zip(zip(heights, rows), zip(heights[1:], rows[1:])):
                face = Part.makeRuledSurface(bottom, top)
                if face.isNull() or face.Area < TOL:
                    raise _err(tr("The drafted surface of {face} could not be made.", face=self.name))
                bands.append((ha, hb, face))
            cache[key] = bands
        return cache[key]

    def _strip(self, end, lo, hi, length, start=0.0):
        import Part

        n = self.normal(end["u"])
        p, t = end["point"], end["tangent"]
        corners = []
        for h in (lo, hi):
            base = p + n * self.shift(h) + self.pull * h
            corners.append(base + t * start)
            corners.append(base + t * length)
        a, b, c, d = corners[0], corners[1], corners[3], corners[2]
        return Part.Face(Part.makePolygon([a, b, c, d, a]))

    # -- the slab ---------------------------------------------------------------------------------
    def rectangular(self):
        """True when the wall is a plain band: cut square at a top and a bottom height (the
        usual extruded side), no holes. Its slab can be a prism with flat ends, which merge
        with the part's flat top and bottom (an offset face's ends are flat B-splines)."""
        if len(self.face.Wires) != 1:
            return False
        for edge in self.face.Edges:
            points = edge.discretize(9)
            hs = [(p - self.origin).dot(self.pull) for p in points]
            if all(abs(h - self.hmin) < 1e-6 for h in hs) or all(
                abs(h - self.hmax) < 1e-6 for h in hs
            ):
                continue  # the top or bottom edge
            flat = [p - self.pull * h for p, h in zip(points, hs)]
            if all((q - flat[0]).Length < 1e-6 for q in flat):
                continue  # an upright edge (an end, or a seam)
            return False
        return True

    def _prism_slab(self, outward, depth):
        import Part

        if not self.rectangular():
            return None
        try:
            off = self._offset_edge(depth if outward else -depth, 0.0)
            if self.closed:
                face = Part.makeFace(
                    [Part.Wire([self.curve.copy()]), Part.Wire([off])], "Part::FaceMakerBullseye"
                )
            else:
                a0, a1 = self.curve.Vertexes[0].Point, self.curve.Vertexes[-1].Point
                b0, b1 = off.Vertexes[0].Point, off.Vertexes[-1].Point
                if (a0 - b0).Length + (a1 - b1).Length > (a0 - b1).Length + (a1 - b0).Length:
                    b0, b1 = b1, b0
                edges = [self.curve.copy(), off]
                for a, b in ((a0, b0), (a1, b1)):
                    edges.append(Part.LineSegment(a, b).toShape())
                face = Part.Face(Part.Wire(Part.__sortEdges__(edges)))
            if face.isNull() or face.Area < TOL:
                return None
            face.translate(self.pull * self.hmin)
            solid = _prism(face, self.pull, self.hmax - self.hmin)
            if solid.isNull() or not solid.isValid() or solid.Volume < TOL:
                return None
            return solid
        except Exception:
            return None

    def slab(self, outward, depth):
        """The wall thickened `depth` out of (outward) or into the part, as far as its edges
        go."""
        thick = self._prism_slab(outward, depth)
        if thick is not None:
            return thick
        offset = depth if outward else -depth
        thick = kernel_offset.offset(self.face, offset, TOL, fill=True)
        if thick.isNull() or not thick.Solids:
            raise _unfit(tr("{face} could not be thickened (offset {depth}).", face=self.name, depth="%.3g" % depth))
        thick = thick.Solids[0]
        # makeOffsetShape follows the face's own orientation: check the side
        um = 0.5 * (self.u0 + self.u1)
        hmid = 0.5 * (self.hmin + self.hmax)
        probe = (
            self.curve.valueAt(um)
            + self.pull * hmid
            + self.normal(um) * (0.5 * depth if outward else -0.5 * depth)
        )
        if not thick.isInside(probe, 1e-9, True):
            thick = kernel_offset.offset(self.face, -offset, TOL, fill=True).Solids[0]
        return thick

    # -- the wedges, built directly (the fast way) ----------------------------------------------
    # The material a draft takes away (or adds) next to a plain band of a wall is a wedge:
    # between the old wall and the drafted one, from the band's bottom to its top. Built from
    # its faces it costs a few milliseconds; splitting a slab with the drafted surface (slab()
    # and _pieces(), still used for other walls and at corners) cost ~60 ms a wall, most of a
    # live preview's time.
    def wedges(self, outward, span=None):
        """The wedge(s) of material to add (outward) or take away, as solids, or None when
        the wall is no plain band (then slab() and _pieces() do it). `span`: those of the whole
        band the wall was cut out of, between these heights (see _whole)."""
        if not (span or self.rectangular()) or abs(self.tan_a) < 1e-12:
            return None
        lo, hi = span or (self.hmin, self.hmax)
        thin = 1e-5 if span else 1e-9
        # where the drafted wall lies out of the old one (shift > 0) or in it (shift < 0)
        spans = [(max(lo, 0.0), hi), (lo, min(hi, 0.0))]
        found = []
        for ha, hb in spans:
            if hb - ha < thin:
                continue
            mid = 0.5 * (ha + hb)
            if (self.shift(mid) > 0) != outward:
                continue
            solid = self._wedge(ha, hb, span is not None)
            if solid is None:
                return None
            found.append(solid)
        return found

    def span(self, more, end=None):
        """The heights of the whole band, or of one of its upright `end`s: `more` past a top or a
        bottom that is not level (behind the wall the part may go on higher)."""
        lo, hi = (self.hmin, self.hmax) if end is None else (end["lo"], end["hi"])
        level = set()
        for edge in self.face.Edges:
            hs = [(p - self.origin).dot(self.pull) for p in edge.discretize(5)]
            if edge.Length > 1e-3 and max(hs) - min(hs) < 1e-6:
                level.add(round(hs[0], 5))
        at_lo, at_hi = (any(abs(h - at) < 2e-5 for at in level) for h in (lo, hi))
        return lo if at_lo else lo - more, hi if at_hi else hi + more

    def ring(self, outward):
        """wedges() of a wall that goes all round, cut out of whole solids, or None: a thin wedge
        may not close when it is sewn, and the drafted surface may not split a thin slab."""
        if not self.closed or not self.rectangular():
            return None
        try:
            old, new = self._body(0.0), self._body(self.tan_a)
            middle = self.pull * (0.5 * (self.hmin + self.hmax))
            within = self.curve.valueAt(self.u0) - self.normal(self.u0) * 1e-3 + middle
            pin = old.isInside(within, 1e-7, False)  # (else the part lies round it: a hole)
            return (new.cut(old) if pin == outward else old.cut(new)).Solids or None
        except Exception:
            return None

    def _body(self, tan_a):
        """The solid inside the wall's closed curve, drafted by `tan_a`, as high as the wall."""
        import Part

        from .shell_solid import solid_of

        rows = [self._offset_edge(-h * tan_a, h) for h in (self.hmin, self.hmax)]
        faces = [Part.makeRuledSurface(*rows)] + [Part.Face(Part.Wire([row])) for row in rows]
        shape = Part.makeCompound(faces)
        shape.sewShape()
        return solid_of(shape.Shells[0])

    def _wedge(self, ha, hb, whole=False):
        import Part

        try:
            da, db = self.shift(ha), self.shift(hb)
            base_a = self._offset_edge(0.0, ha)
            base_b = self._offset_edge(0.0, hb)
            rows = {
                ha: (base_a, self._offset_edge(da, ha), da),
                hb: (base_b, self._offset_edge(db, hb), db),
            }
            band = self._drafted_band(ha, hb, rows)
            faces = [base_a.extrude(self.pull * (hb - ha)), band]
            for h in (ha, hb):
                old, new, d = rows[h]
                if abs(d) < 1e-9:
                    continue  # on the fixed plane: the wedge ends in an edge there
                if whole:  # (a band cut out of a longer one is a hair off its own row)
                    new = self._row(band, h) or new
                faces.append(self._cap(old, new))
            if not self.closed:
                for end in self.end_info:
                    n = self.normal(end["u"])
                    p = end["point"]
                    ring = [p + self.pull * ha, p + self.pull * hb]
                    ends = [v.Point for v in band.Vertexes] if whole else []
                    for d, h in ((db, hb), (da, ha)):
                        if abs(d) > 1e-9:
                            at = p + n * d + self.pull * h
                            ring.append(min(ends, key=lambda q: (q - at).Length) if ends else at)
                    faces.append(Part.Face(Part.makePolygon(ring + [ring[0]])))
            shape = Part.makeCompound(faces)
            shape.sewShape()
            if len(shape.Shells) != 1:
                return None
            from .shell_solid import solid_of

            solid = solid_of(shape.Shells[0])
            if not solid.isValid() or solid.Volume < 1e-12:
                return None
            return solid
        except Exception:
            return None

    def _row(self, band, h):
        """The edge of the drafted wall's `band` at height `h`, or None."""
        for edge in band.Edges:
            points = edge.discretize(5)
            if all(abs((p - self.origin).dot(self.pull) - h) < 1e-5 for p in points):
                return edge
        return None

    def _drafted_band(self, ha, hb, rows):
        """The drafted wall between heights ha and hb: a plane, a cone (exact) or a ruled
        B-spline between the offset rows."""
        import Part

        a, b = rows[ha][1], rows[hb][1]
        if self.kind == "line":
            pts = [a.Vertexes[0].Point, a.Vertexes[-1].Point]
            pts += [b.Vertexes[-1].Point, b.Vertexes[0].Point]
            if (pts[0] - pts[3]).Length > (pts[0] - pts[2]).Length:
                pts[2], pts[3] = pts[3], pts[2]
            return Part.Face(Part.makePolygon(pts + [pts[0]]))
        if self.kind == "circle":
            # the line from row to row at the arc's start, turned round the axis: a cone
            circle = self.curve.Curve
            center = circle.Center - self.pull * (circle.Center - self.origin).dot(self.pull)
            p, n = self.curve.valueAt(self.u0), self.normal(self.u0)
            p = p - self.pull * (p - self.origin).dot(self.pull)
            da, db = rows[ha][2], rows[hb][2]
            line = Part.LineSegment(p + n * da + self.pull * ha, p + n * db + self.pull * hb)
            angle = math.degrees(self.u1 - self.u0)
            return line.toShape().revolve(center, circle.Axis, angle).Faces[0]
        reach = getattr(self, "reach", None)
        if reach is not None:
            # trimmed from the drafted surface itself (see _ruled_bands)
            for h0, h1, face in self._ruled_bands(self.hmin - reach, self.hmax + reach):
                if h0 - 1e-9 <= ha and hb <= h1 + 1e-9:
                    surface = face.Surface
                    u0, u1, v0, v1 = face.ParameterRange
                    um = 0.5 * (u0 + u1)
                    z0 = (surface.value(um, v0) - self.origin).dot(self.pull)
                    z1 = (surface.value(um, v1) - self.origin).dot(self.pull)
                    if abs(z1 - z0) < 1e-12:
                        break

                    def v_at(h):
                        return v0 + (v1 - v0) * (h - z0) / (z1 - z0)

                    va, vb = sorted((v_at(ha), v_at(hb)))
                    return surface.toShape(u0, u1, va, vb)
        return Part.makeRuledSurface(a, b)

    def _cap(self, old, new):
        """The flat face between the old and the drafted wall at one height."""
        import Part

        if self.closed:
            return Part.makeFace([Part.Wire([old]), Part.Wire([new])], "Part::FaceMakerBullseye")
        a0, a1 = old.Vertexes[0].Point, old.Vertexes[-1].Point
        b0, b1 = new.Vertexes[0].Point, new.Vertexes[-1].Point
        if (a0 - b0).Length + (a1 - b1).Length > (a0 - b1).Length + (a1 - b0).Length:
            b0, b1 = b1, b0
        edges = [old, new, Part.LineSegment(a0, b0).toShape(), Part.LineSegment(a1, b1).toShape()]
        return Part.Face(Part.Wire(Part.__sortEdges__(edges)))

    def end_box(self, end, outward, depth):
        """Past an end of the wall: the slab going on along the tangent for a while (the
        corner with the next face is finished there), or None."""
        import Part

        if end["lo"] is None or end["hi"] - end["lo"] < 1e-9:
            return None
        n = self.normal(end["u"])
        p, t = end["point"], end["tangent"]
        length = END_LENGTH * depth + 0.5
        t0, t1 = (0.0, depth) if outward else (-depth, 0.0)
        ring = [
            p + n * t0 + self.pull * end["lo"],
            p + n * t1 + self.pull * end["lo"],
            p + n * t1 + t * length + self.pull * end["lo"],
            p + n * t0 + t * length + self.pull * end["lo"],
        ]
        face = Part.Face(Part.makePolygon(ring + [ring[0]]))
        return _prism(face, self.pull, end["hi"] - end["lo"])

    def past(self, end, outward, depth, reach, length):
        """The pieces past an end of the wall to add (outward) or take away, not trimmed yet, or
        None (no upright end)."""
        box = self.end_box(end, outward, depth)
        if box is None:
            return None
        tool = self.end_tool(end, reach, 1.5 * length)
        return [
            p for p in _pieces(box, tool) if self.inside_drafted(piece_point(p), end) == outward
        ]

    def as_it_was(self):
        import copy

        flat = copy.copy(self)
        flat.tan_a = 0.0
        return flat

    def end_zone(self, end, depth, margin):
        """Around an end of the wall: from END_LENGTH slab depths back along it to past its
        end box, as deep as the slabs on both sides (where the corner rule applies), `margin`
        above and below the wall (less than any drafted surface goes past it: a zone as tall
        as the other wall's surface is not split by it)."""
        import Part

        n = self.normal(end["u"])
        p, t = end["point"], end["tangent"]
        length = END_LENGTH * depth + 0.5
        back, ahead, deep = length, 1.5 * length, 2.0 * depth + 0.5
        lo = self.hmin - margin
        ring = [
            p - t * back - n * deep + self.pull * lo,
            p + t * ahead - n * deep + self.pull * lo,
            p + t * ahead + n * deep + self.pull * lo,
            p - t * back + n * deep + self.pull * lo,
        ]
        face = Part.Face(Part.makePolygon(ring + [ring[0]]))
        return _prism(face, self.pull, self.hmax - self.hmin + 2.0 * margin)


class _Bent(_Wall):
    """An open wall that goes on along its own curve past its ends: the rest of the circle, the
    ellipse or the spline it was cut out of. Two walls that cross (a rod standing in an ellipse)
    meet, once drafted, on those curves; the flat strips along the tangents (_Wall) left slivers
    there, or missed each other."""

    def __init__(self, wall, go_in, go_out):
        self.__dict__.update(wall.__dict__)
        self.__dict__.pop("_bands", None)
        far = max(END_LENGTH * (1.5 * max(go_in, go_out) + 0.05) + 0.5, 1.0) * 1.5
        bend = 1.5 * max(go_in, go_out)
        curve = self.curve.Curve
        first, last = self._further(curve, -1.0, far, bend), self._further(curve, 1.0, far, bend)
        self.long = self._stretch(curve, first, last)
        self.moved = self.long.u0 - first  # (a periodic curve's parameters may start elsewhere)
        self.r_in, self.r_out = self.long.r_in, self.long.r_out

    def _further(self, curve, way, far, bend):
        """The parameter where the curve ends, `far` past the wall's end that lies `way`: at the
        curve's own end, half way round to the wall's other end, or before it bends tighter than
        the drafted wall can follow."""
        u = self.u0 if way < 0 else self.u1
        if curve.isPeriodic():
            room = 0.49 * (curve.period() - (self.u1 - self.u0))
        else:
            room = u - curve.FirstParameter if way < 0 else curve.LastParameter - u
            room = min(room, FAR * (self.u1 - self.u0))
        steps, gone, at = 60, 0.0, u
        for i in range(1, steps + 1):
            following = u + way * room * i / steps
            if curve.curvature(following) * bend > 1.0:
                break
            gone += (curve.value(following) - curve.value(at)).Length
            at = following
            if gone >= far:
                break
        return at

    def _stretch(self, curve, first, last):
        """This wall over the curve from `first` to `last`."""
        import copy

        long = copy.copy(self)
        long.__class__ = _Wall
        edge = curve.toShape(first, last)
        edge.translate(self.pull * (-(edge.Vertexes[0].Point - self.origin).dot(self.pull)))
        long.curve, long.u0, long.u1 = edge, edge.FirstParameter, edge.LastParameter
        long._radii()
        long.end_info = []
        for end, u, way in zip(self.end_info, (long.u0, long.u1), (-1.0, 1.0)):
            tangent = _unit(edge.tangentAt(u)) * way
            long.end_info.append(dict(end, u=u, point=edge.valueAt(u), tangent=tangent))
        return long

    def side_of(self, point):
        return self.long.side_of(point)

    def whole(self):
        """This wall over all of its curve, to measure by: right at any distance past its ends."""
        curve = self.long.curve.Curve
        if curve.isPeriodic():
            wall = self._stretch(curve, curve.FirstParameter, curve.LastParameter)
            wall.closed, wall.end_info = True, []
            return wall
        span = FAR * (self.u1 - self.u0)  # (a parabola never ends)
        first, last = max(curve.FirstParameter, self.u0 - span), self.u1 + span
        return self._stretch(curve, first, min(curve.LastParameter, last))

    def drafted_surface(self, reach):
        return self.long.drafted_surface(reach)

    def as_it_was(self):
        flat = _Wall.as_it_was(self)
        flat.long = self.long.as_it_was()
        return flat

    def _drafted_band(self, ha, hb, rows):
        """Cut out of the long wall's drafted surface: one face with what lies past the ends."""
        reach = getattr(self, "reach", None)
        if self.kind != "curve" or reach is None:
            return _Wall._drafted_band(self, ha, hb, rows)
        for h0, h1, face in self.long._ruled_bands(self.hmin - reach, self.hmax + reach):
            if h0 - 1e-9 <= ha and hb <= h1 + 1e-9:
                surface = face.Surface
                ends = []
                for h in (ha, hb):
                    for vertex in rows[h][1].Vertexes:
                        ends.append(surface.parameter(vertex.Point))
                us, vs = sorted(e[0] for e in ends), sorted(e[1] for e in ends)
                found = (us[0], us[-1], vs[0], vs[-1])
                if self.whole_band:
                    shares = [(h - h0) / (h1 - h0) for h in (ha, hb)]
                    corners = [v.Point for h in (ha, hb) for v in rows[h][1].Vertexes]
                    found = self._sharp(surface, shares, corners) or found
                return surface.toShape(*found)
        return _Wall._drafted_band(self, ha, hb, rows)

    def _sharp(self, surface, shares, corners):
        """The wall's rectangle in the long wall's drafted surface, exactly: the parameters run
        alike along both, and evenly from row to row (`shares`: between which two). Looked for by
        their points the corners come out up to 5e-3 mm off, and the wedge does not close. None
        where the surface does not come by the `corners` there (its rows are other approximations than
        the short wall's: some thousandths of a mm)."""
        u0, u1, v0, v1 = surface.bounds()
        length = self.long.u1 - self.long.u0
        us = [(end["u"] + self.moved - self.long.u0) / length for end in self.end_info]
        us = sorted(u0 + (u1 - u0) * share for share in us)
        vs = sorted(v0 + (v1 - v0) * share for share in shares)
        for u in us:
            for v in vs:
                if min((surface.value(u, v) - corner).Length for corner in corners) > 1e-2:
                    return None
        return us + vs

    def _between(self, first, last, t0, t1, lo, hi):
        """The prism from height lo to hi over the strip along the curve from `first` to `last`,
        from t0 to t1 out of the wall."""
        import Part

        piece = self._stretch(self.long.curve.Curve, first, last)
        a, b = piece._offset_edge(t0, 0.0), piece._offset_edge(t1, 0.0)
        a0, a1 = a.Vertexes[0].Point, a.Vertexes[-1].Point
        b0, b1 = b.Vertexes[0].Point, b.Vertexes[-1].Point
        edges = [a, b, Part.LineSegment(a0, b0).toShape(), Part.LineSegment(a1, b1).toShape()]
        face = Part.Face(Part.Wire(Part.__sortEdges__(edges)))
        face.translate(self.pull * lo)
        return _prism(face, self.pull, hi - lo)

    def _at_end(self, end):
        """(the end's parameter on the long curve, that of the long curve's end)"""
        low = end["u"] == self.end_info[0]["u"]
        return end["u"] + self.moved, self.long.u0 if low else self.long.u1

    def past(self, end, outward, depth, reach, length):
        if end["lo"] is None or end["hi"] - end["lo"] < 1e-9:
            return None
        u, far = self._at_end(end)
        side = (0.0, depth) if outward else (-depth, 0.0)
        pieces = []
        if abs(far - u) > 1e-6 * max(1.0, abs(self.u1 - self.u0)):
            box = self._between(min(u, far), max(u, far), *side, end["lo"], end["hi"])
            pieces = [
                p
                for p in _pieces(box, self.drafted_surface(reach))
                if self.inside_drafted(piece_point(p)) == outward
            ]
        if self.long.curve.Curve.isPeriodic():
            return pieces
        # the curve itself ends there: on along its tangent
        further = self.long.end_info[0 if far == self.long.u0 else 1]
        return pieces + (self.long.past(further, outward, depth, reach, length) or [])

    def end_zone(self, end, depth, margin):
        """_Wall's, bent along the curve."""
        u, far = self._at_end(end)
        if abs(far - u) <= 1e-6 * max(1.0, abs(self.u1 - self.u0)):
            return _Wall.end_zone(self, end, depth, margin)
        back = u - (far - u)
        back = min(max(back, self.long.u0), self.long.u1)
        inner, outer = (min(2.0 * depth + 0.5, 0.9 * r) for r in (self.r_in, self.r_out))
        lo, hi = self.hmin - margin, self.hmax + margin
        zone = self._between(min(back, far), max(back, far), -inner, outer, lo, hi)
        if self.long.curve.Curve.isPeriodic():
            return zone
        further = self.long.end_info[0 if far == self.long.u0 else 1]
        return zone.fuse(self.long.end_zone(further, depth, margin))


FAR = 10.0  # how much of a curve is looked at past a wall's end, in lengths of the wall
END_LENGTH = 6.0  # how far past a wall's end its corner is finished, in slab depths


# -- the draft --------------------------------------------------------------------------------
def _wall(shape, name, origin, pull, tan_a, size):
    """A _Wall, its angle-free part made once per shape (see _CACHE)."""
    from .drafting import shape_key

    key = ("wall", shape_key(shape), name, _vec_key(origin), _vec_key(pull), round(size, 6))
    wall = _cached(key, lambda: _Wall(shape, name, origin, pull, tan_a, size))
    if wall.tan_a != tan_a:
        wall.tan_a = tan_a
        wall.__dict__.pop("_bands", None)  # the drafted surfaces of the old angle
    wall.__dict__.pop("reach", None)
    return wall


def _prism(face, pull, height):
    """`face` (square to `pull`) extruded by `height` along `pull`. Extruded against its own
    normal, OpenCASCADE's prism comes out inside-out (splits and booleans then go wrong)."""
    u, v = face.Surface.parameter(face.Vertexes[0].Point)
    if face.normalAt(u, v).dot(pull) < 0:
        face = face.copy()
        face.reverse()
    return face.extrude(pull * height)


def piece_point(solid):
    """A point well inside a solid (thin wedges: their middle can lie outside them)."""
    from .drafting import _inner_point

    center = solid.CenterOfMass
    if solid.isInside(center, 1e-9, False):
        return center
    for face in sorted(solid.Faces, key=lambda f: -f.Area):
        try:
            point = _inner_point(face)
            u, v = face.Surface.parameter(point)
            normal = _unit(face.normalAt(u, v))
        except Exception:
            continue
        for eps in (1e-2, 1e-3, 1e-4, 1e-5):
            probe = point - normal * eps
            if solid.isInside(probe, 1e-9, False):
                return probe
    return center


def _reach(wall, go_in, go_out, more=0.0):
    """How far the drafted surface goes past the wall's height: past the slab (`more`: at least so
    far), but never so far that it bends round further than the cross-section's tightest radius (it
    would fold)."""
    height = wall.hmax - wall.hmin
    reach = max(0.5, 0.1 * height, 1.1 * more)
    t = abs(wall.tan_a)
    if t > 1e-12:
        for radius, gone in ((wall.r_in, go_in), (wall.r_out, go_out)):
            if radius < float("inf"):
                reach = min(reach, max(1e-3, 0.5 * (radius - gone) / t))
    return reach


def _pieces(slab, tool):
    """`slab` split by the faces of `tool`. The faces go in as separate arguments: the faces
    of one compound argument are not joined to each other, and the seam between a drafted
    wall and its tangent strip then leaves a gap the split leaks through."""
    try:
        result, _map = slab.generalFuse(list(tool.Faces), 1e-6)
    except Exception as exc:
        raise _unfit(tr("The drafted wall could not be cut into the part: {error}", error=str(exc)))
    solids = [s for s in result.Solids if s.Volume > 1e-12]
    return solids or [slab]


def _inner_region(shape, name, size):
    """The material side of face `name` of `shape`, its surface extended."""
    from . import presspull_core as pp
    from . import replace_face

    face = shape.getElement(name)
    from .drafting import _inner_point

    point = _inner_point(face)
    normal = pp.face_normal(face)
    surface = replace_face.target_surface(face, shape, size)
    return replace_face._inner_region(
        surface, kind(face), point - normal * 1e-3, size, shape, normal
    )


def _free_form_wall(face, pull):
    return kind(face) not in ("Plane", "Cylinder") and is_wall(face, pull)


def _convex(shape, wall, end):
    """True when the part turns away at this end of the wall (an outside corner, or a wall
    that goes on bending inward): just past the end along the tangent is outside the part."""
    if end["lo"] is None:
        return True
    step = max(0.05, min(1.0, 0.1 * wall.curve.Length))
    h = 0.5 * (end["lo"] + end["hi"])
    probe = end["point"] + end["tangent"] * step + wall.pull * h
    return not shape.isInside(probe, 1e-6, False)


class _Side:
    """One side of a surface, to trim the pieces past a wall's end: the drafted or the old
    surface of a wall drafted with it (its own splitting tool, so the faces it leaves merge
    with the wall's), or the extended surface of a face that is not drafted."""

    def __init__(self, inside, wall=None, tool=None, region=None):
        self.inside = inside
        self.wall = wall
        self.tool = tool
        self.region = region

    def trim(self, pieces):
        out = []
        for piece in pieces:
            if self.wall is None:
                try:
                    kept = piece.common(self.region) if self.inside else piece.cut(self.region)
                except Exception:
                    kept = piece
                out += [s for s in kept.Solids if s.Volume > 1e-12]
                continue
            for part in _pieces(piece, self.tool):
                if self.wall.inside_drafted(piece_point(part)) == self.inside:
                    out.append(part)
        return out

    def beyond(self, zone):
        """The part of `zone` on the wrong side (what trim() would take away there)."""
        if self.wall is None:
            try:
                return zone.cut(self.region) if self.inside else zone.common(self.region)
            except Exception:
                return None
        parts = [
            p
            for p in _pieces(zone, self.tool)
            if self.wall.inside_drafted(piece_point(p)) != self.inside
        ]
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else parts[0].multiFuse(parts[1:])


@in_pieces
def _whole(shape, wall, outward, size, more):
    """wedges() of a wall that is no plain band (holes, notches or ribs in it, or cut off at a
    slant): those of the whole band it was cut out of, but nothing is added in front of a hole and
    nothing is taken away under a rib. None where that cannot be told.
    The slab of such a wall is its own outline pushed square into the part: that left a collar
    round every hole that does not run square to the wall, and splitting it with a free-form wall
    took OpenCASCADE 4 to 25 s, five times over."""
    import Part

    from . import replace_face

    pieces = wall.wedges(outward, wall.span(more))
    if not pieces:
        return pieces
    sides = _beside(shape, wall)
    if sides is None:
        return None
    # what stands out of the wall bounds what is taken away, what goes in what is added
    names = [name for name, rises in sides.items() if rises != outward]
    if not names:
        return pieces
    tools = [replace_face.target_surface(shape.getElement(name), shape, size) for name in names]
    yield
    left, tool = [], Part.makeCompound(tools)
    for piece in pieces:
        off = []
        for cell in _pieces(piece, tool):
            yield
            on = _stands_on(shape, wall, cell, outward)
            if on is None and cell.Volume > 1e-6 * piece.Volume:
                return None
            if on is False:
                off.append(cell)
        # (what is over taken off, and not the many others put together: the wall stays one face)
        left += [s for s in piece.cut(off).Solids if s.Volume > 1e-12] if off else [piece]
        yield
    return left


def _beside(shape, wall):
    """{face: does it stand out of the wall?} for what bounds the wall inside its band (not at its
    top, its bottom or its upright ends), None where a face there goes on smoothly."""
    sides, ends = {}, [end["point"] for end in wall.end_info]
    faces = edge_faces.of(shape)
    for edge in wall.face.Edges:
        if edge.Length < SPECK:
            continue
        points = edge.discretize(9)
        hs = [(p - wall.origin).dot(wall.pull) for p in points]
        if all(abs(h - wall.hmin) < 1e-6 for h in hs) or all(abs(h - wall.hmax) < 1e-6 for h in hs):
            continue
        foot = [p - wall.pull * h for p, h in zip(points, hs)]
        if any(all((q - end).Length < 1e-5 for q in foot) for end in ends):
            continue
        u = 0.5 * (edge.FirstParameter + edge.LastParameter)
        point, along = edge.valueAt(u), _unit(edge.tangentAt(u))
        out = _unit(wall.face.normalAt(*wall.face.Surface.parameter(point)))
        for face in faces.faces(edge):
            if face.isSame(wall.face):
                continue
            across = _unit(face.normalAt(*face.Surface.parameter(point))).cross(along)
            step = min(1e-2, 1e-2 * edge.Length)
            if not face.isInside(_onto(face, point + across * step), 1e-5, True):
                across = across * -1.0
                if not face.isInside(_onto(face, point + across * step), 1e-5, True):
                    return None
            rise = across.dot(out)
            if abs(rise) < 1e-3:
                return None
            if sides.setdefault("Face%d" % faces.number(face), rise > 0) != (rise > 0):
                return None
    return sides


def _over(shape, wall, end):
    """The faces that go into the part from the wall's edges at this end: at its top or its bottom,
    or, where it has no upright edge, right there."""
    found = []
    for name, rises in (_beside(shape, wall) or {}).items():
        for vertex in [] if rises else shape.getElement(name).Vertexes:
            away = vertex.Point - end["point"]
            if (away - wall.pull * away.dot(wall.pull)).Length < 1e-4:
                found.append(name)
                break
    return found


def _onto(face, point):
    """The point of the face's surface next to `point`."""
    return face.Surface.value(*face.Surface.parameter(point))


def _stands_on(shape, wall, cell, outward):
    """Does this piece of a whole band's wedge belong to the wall: does it stand on the wall itself,
    or on the foot of a rib (added), or behind the mouth of a hole (taken away)? None where some of
    it does and some does not."""
    found = set()
    for face in cell.Faces:
        points = _points(face)
        if max(abs(wall.side_of(p)[0]) for p in points) < 1e-5:  # (where the wall was)
            for p in points:
                on = wall.face.isInside(p, 1e-5, True)
                found.add(on or _covered(shape, wall, p) == outward)
    return found.pop() if len(found) == 1 else None


def _covered(shape, wall, point):
    """Is there material of the part in front of this point of the wall's band?"""
    u = wall.curve.Curve.parameter(point - wall.pull * (point - wall.origin).dot(wall.pull))
    return shape.isInside(point + wall.normal(min(max(u, wall.u0), wall.u1)) * 1e-3, 1e-7, False)


def _tangent(shape, wall, end, other):
    """True when face `other` goes on smoothly from this end of the wall."""
    if end["lo"] is None:
        return False
    try:
        face = shape.getElement(other)
        h = 0.5 * (end["lo"] + end["hi"])
        point = end["point"] + wall.pull * h
        u, v = face.Surface.parameter(point)
        return _unit(face.normalAt(u, v)).dot(wall.normal(end["u"])) > 1.0 - 1e-6
    except Exception:
        return False


def _depth(go, radius):
    """The slab's depth: past the furthest the drafted wall goes, short of folding over."""
    return go + min(0.5 * (radius - go), 0.5 * go + 0.05)


MISPLACED = (
    tr("The drafted walls could not be fitted to the faces next to them. Try another angle, or "
    "draft fewer faces at a time.")
)
SPECK = 5e-3  # mm: an edge this short does not tell which way a face goes
NEAR = 2e-3  # mm: how well a drafted free-form wall is met (its rows are approximations)
SLIGHT = 0.003  # of what the draft moves: so small a flat step is no reason to refuse the draft
COLLAR = 1e-4  # of what the draft moves: all that may be left of a wall itself (a collar round a hole)


def misplaced(shape, out, walls, left=None, collars=None):
    """How much (mm3, roughly) of `out`, `shape` with the `walls` (_Wall, as drafted) tilted, is not
    where it belongs: each of its faces lies on a drafted wall or on a face of the part that is not
    drafted (then 0.0). OpenCASCADE's split of a slab can do nothing without a word: the wall then
    stood upright as before and the draft was reported as done; or a slab's own end stays in the
    part. (Not judged by the volume: GProp reads some of these sound shapes 1 % off.) And a face that is
    not drafted, in line with a drafted one across a groove, is still there: a wall carried on past the
    groove took it along. Nor does such a face speak for a drafted wall that still stands beside it as
    before: the names of these walls go into the set `left`. Into the list `collars` goes what is no
    flat step (across the end of a wall, where the next one is not drafted, or level at its foot).
    A face is looked at in several points: the slab's end at a round boss that a lying cylinder runs
    into touches that cylinder all along one line, and its middle was on it."""
    from .drafting import _inner_point

    names = {wall.name for wall in walls}
    drafted = {_which(wall.face.Surface) for wall in walls} - {None}
    others, known, in_line = [], set(), []
    for i, face in enumerate(shape.Faces, start=1):
        if "Face%d" % i not in names:
            surface = face.Surface
            others.append((surface, 1e-5 + face.Tolerance, face))
            known.add(_which(surface))
            if _which(surface) in drafted:
                in_line.append(face)
    known.discard(None)
    wrong = 0.0
    for face in in_line:
        point = _inner_point(face)
        same = [f for f in out.Faces if _which(f.Surface) == _which(face.Surface)]
        if not any(f.isInside(point, 1e-5, True) for f in same):
            wrong += face.Area
    for face in out.Faces:
        which = _which(face.Surface)
        if which in known and which not in drafted:
            continue  # (most faces of a big part: not looked for among all the others)
        points = _points(face)
        at_first = [other for other in others if _on_surface(other[0], points[0], other[1])]
        on = [f for s, reach, f in at_first if all(_on_surface(s, p, reach) for p in points)]
        if on:
            still = _standing(walls, points)
            if not still or any(f.isInside(points[0], 1e-5, True) for f in on):
                continue
            if left is not None:
                left.update(still)
        off = _off_walls(walls, points[0])
        if at_first or off <= NEAR:  # (its middle looks right: then the worst of its points counts)
            off = max(_off_walls(walls, point) for point in points)
        if off > NEAR:
            wrong += off * face.Area
            if collars is not None and not _flat_step(face, walls[0].pull):
                collars.append(off * face.Area)
    return wrong


def _flat_step(face, pull):
    if not face.Surface.isPlanar():
        return False
    u0, u1, v0, v1 = face.ParameterRange
    lean = abs(_unit(face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))).dot(pull))
    return lean < 1e-6 or lean > 1.0 - 1e-6


def _standing(walls, points):
    """The names of the `walls` that were, before they were drafted, where all these points lie."""
    names = set()
    for wall in walls:
        at = [wall.side_of(point) for point in points]
        if all(abs(t) < 1e-5 for t, _h in at) and max(abs(wall.shift(h)) for _t, h in at) > NEAR:
            names.add(wall.name)
    return names


def _in_one_surface(shape, left, names):
    """What to do about the walls `left` standing because each lies in one surface with a face that is
    not drafted, in words."""
    picked = min(left, key=lambda name: int(name[4:]))
    face = shape.getElement(picked)
    others = [
        "Face%d" % i
        for i, other in enumerate(shape.Faces, start=1)
        if "Face%d" % i not in names
        and all(_on_surface(other.Surface, p, 1e-5 + other.Tolerance) for p in _points(face))
    ]
    if not others:
        return MISPLACED
    said = others[0]
    for name in others[1:]:
        said = tr("{names} and {last}", names=said, last=name)
    return (
        trn(
            "{face} lies in one surface with {others}, which is not picked, and could not be tilted "
            "without it. Pick both.",
            "{face} lies in one surface with {others}, which are not picked, and could not be tilted "
            "without them. Pick them all.",
            len(others),
            face=picked,
            others=said,
        )
    )


def _same_volume(a, b):
    """(Measured exactly: Shape.Volume is up to 1 % off on a wall with holes in it, and the faces of a
    good draft were left in pieces for that.)"""
    from . import mass_exact

    volume = mass_exact.volume(a)
    return abs(volume - mass_exact.volume(b)) < 1e-6 * max(1.0, volume)


def _harmed(shape, out, names):
    """Was a face changed that does not touch a drafted wall (a pin in a groove, the floor of a
    shallow pocket: a whole band's wedge goes through them)?"""
    drafted = [shape.getElement(name) for name in names]
    edges = {edge.hashCode() for face in drafted for edge in face.Edges}
    same = {face.hashCode() for face in out.Faces}
    for face in shape.Faces:
        if face.hashCode() in same or any(edge.hashCode() in edges for edge in face.Edges):
            continue
        middle = face.CenterOfMass
        if not any(
            abs(f.Area - face.Area) < 1e-6 * max(1.0, face.Area)
            and (f.CenterOfMass - middle).Length < 1e-5
            for f in out.Faces
        ):
            return True
    return False


def _off_walls(walls, point):
    """How far `point` lies from the nearest of the drafted `walls`."""
    off = float("inf")
    for wall in walls:
        t, h = wall.side_of(point)
        off = min(off, abs(t - wall.shift(h)))
    return off


def _points(face):
    """A few points of `face`, spread over it, the first one well inside."""
    from .drafting import _inner_point

    points = [_inner_point(face)]
    u0, u1, v0, v1 = face.ParameterRange
    for fu in (0.1, 0.35, 0.65, 0.9):
        for fv in (0.1, 0.5, 0.9):
            u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
            try:
                if face.isPartOfDomain(u, v):
                    points.append(face.valueAt(u, v))
            except Exception:
                continue
    return points


def _which(surface):
    """What tells a plane or a cylinder from every other one (None: another surface). Two that are
    the same can differ in the last digit: then they are compared by points."""
    kind = surface.TypeId
    if kind not in ("Part::GeomPlane", "Part::GeomCylinder"):
        return None
    axis = _unit(surface.Axis)
    first = next((c for c in (axis.x, axis.y, axis.z) if abs(c) > 1e-6), 1.0)
    axis = axis if first > 0 else axis * -1.0
    if kind == "Part::GeomPlane":
        place = (surface.Position.dot(axis),)
    else:
        middle = surface.Center - axis * surface.Center.dot(axis)
        place = (middle.x, middle.y, middle.z, surface.Radius)
    return (kind,) + tuple(round(c, 6) + 0.0 for c in (axis.x, axis.y, axis.z) + place)


def _measure(wall, go_in, go_out):
    """`wall` to measure a drafted part by: past its ends it goes on along its own curve."""
    if wall.kind != "curve" or not wall.end_info:
        return wall
    return (wall if isinstance(wall, _Bent) else _Bent(wall, go_in, go_out)).whole()


def _on_surface(surface, point, reach):
    try:
        if surface.TypeId == "Part::GeomPlane":
            return abs((point - surface.Position).dot(surface.Axis)) < reach
        return (surface.value(*surface.parameter(point)) - point).Length < reach
    except Exception:
        return False


def broken(shape, names, hinge, pull, angle):
    """The free-form ones of these walls that are no plain band (a hole, a notch, a rib or a step in
    it), as _Wall. Splitting the slab of such a wall is slow and often wrong (_whole)."""
    found, pull = [], _unit(pull)
    for name in names:
        if kind(shape.getElement(name)) in ("Plane", "Cylinder"):
            continue
        wall = _wall(shape, name, hinge[0], pull, math.tan(math.radians(float(angle))), _size(shape))
        if wall.kind == "curve" and not wall.rectangular():
            found.append(wall)
    return found


def torn(shape, walls, names):
    """Why these `walls` (broken()) cannot be drafted with `names` alone, or "": one that is tilted
    outward goes on smoothly into a wall that is not drafted, and would tear away from it. (Every way
    of making it was tried, for up to a minute and a half, and none ever did.)"""
    for wall in walls:
        if max(wall.shift(wall.hmin), wall.shift(wall.hmax)) < 1e-6:
            continue
        for end in wall.end_info:
            for other in end["faces"]:
                if other not in names and _tangent(shape, wall, end, other):
                    return (
                        tr("{face} goes on smoothly into {other}, which is not picked, and would tear away from "
                        "it. Pick both.", face=wall.name, other=other)
                    )
    return ""


def _size(shape):
    return max(shape.BoundBox.DiagonalLength, 1.0) * 3.0 + 50.0


@in_pieces
def draft(shape, names, hinge, pull, angle, bent=False, whole=False):
    """`shape` with the walls `names` drafted by `angle` degrees about the hinge plane
    (point, normal), pulled along `pull`. Raises DraftError with the reason.

    Past each end of a wall, the corner with the next face N is finished from the wall's
    side (each region is taken by one wall, whatever N is):
      outside corner  material to add stops at N as drafted (filled up to where the two
                      drafted surfaces meet); material to take away needs no trim
      inside corner   material to take away stops at N as drafted, material to add at N
                      as it was
    N "as drafted" is N itself when it is not drafted with the wall.

    `bent`: past its ends a wall goes on along its own curve (_Bent), not along its tangent.
    `whole`: a wall that is no plain band is drafted as the whole band it was cut out of (_whole),
    not by splitting its slab."""
    import Part

    pull = _unit(pull)
    origin, normal = hinge
    if abs(_unit(normal).dot(pull)) < 1.0 - 1e-6:
        raise _err(
            tr("These faces can only turn about a plane square to the pull direction. Pick a "
            "fixed plane across the pull direction.")
        )
    tan_a = math.tan(math.radians(float(angle)))
    size = _size(shape)
    walls = {}
    for name in names:
        face = shape.getElement(name)
        if not is_wall(face, pull):
            raise _err(tr("{face} does not run along the pull direction.", face=name))
        walls[name] = _wall(shape, name, origin, pull, tan_a, size)
        yield
    reach, go, banded = {}, {}, {}
    for name, wall in walls.items():
        shifts = [wall.shift(wall.hmin), wall.shift(wall.hmax)]
        go_in, go_out = max(0.0, -min(shifts)), max(0.0, max(shifts))
        if go_in >= wall.r_in * (1.0 - 1e-6) or go_out >= wall.r_out * (1.0 - 1e-6):
            raise _err(
                tr("{face} bends too tightly for this angle over its height: the drafted wall would "
                "fold over. Try a smaller angle.", face=name)
            )
        go[name] = (go_in, go_out)
        if bent and wall.end_info and wall.kind != "line":
            wall = walls[name] = _Bent(wall, go_in, go_out)
        more = 0.0
        if whole and not wall.rectangular():
            more = 0.02 * (wall.hmax - wall.hmin) + 4.0 * max(go_in, go_out)
        reach[name] = wall.reach = _reach(wall, go_in, go_out, more)
        wall.whole_band = bool(more)
        if more:
            banded[name] = min(more, 0.9 * reach[name])

    tools, olds, regions = {}, {}, {}

    def tool_of(name):
        if name not in tools:
            tools[name] = walls[name].drafted_surface(reach[name])
        return tools[name]

    def old_of(name):
        if name not in olds:
            flat = walls[name].as_it_was()
            olds[name] = (flat, flat.drafted_surface(reach[name]))
        return olds[name]

    def region_of(name):
        if name not in regions:
            from .drafting import shape_key

            key = ("region", shape_key(shape), name, round(size, 6))
            regions[name] = _cached(key, lambda: (_inner_region(shape, name, size), shape))[0]
        return regions[name]

    def upright(name):
        """A free-form wall that is not drafted, as a wall drafted by nothing, as high as all the
        others (region_of pushes its surface sideways: no solid for one that turns far)."""
        if name not in olds:
            flat = _wall(shape, name, origin, pull, tan_a, size).as_it_was()
            if flat.end_info:
                flat = _Bent(flat, *(max(way) for way in zip(*go.values())))
            for each in (flat, getattr(flat, "long", flat)):
                each.hmin = min(wall.hmin for wall in walls.values())
                each.hmax = max(wall.hmax for wall in walls.values())
            olds[name] = (flat, flat.drafted_surface(max(reach.values())))
        return olds[name]

    cuts, adds = [], []
    for name, wall in walls.items():
        go_in, go_out = go[name]
        length = END_LENGTH * max(_depth(go_in, wall.r_in), _depth(go_out, wall.r_out)) + 0.5
        for outward, gone, radius in ((False, go_in, wall.r_in), (True, go_out, wall.r_out)):
            if gone <= 0:
                continue
            yield
            depth = _depth(gone, radius)
            pieces = wall.wedges(outward)
            if name in banded:
                pieces = yield from _whole.pieces(shape, wall, outward, size, banded[name])
                if pieces is None:
                    raise _unfit(MISPLACED)
            if pieces is None and bent:
                pieces = wall.ring(outward)
            if pieces is None:  # no plain band: split the slab with the drafted surface
                pieces = []
                for p in _pieces(wall.slab(outward, depth), tool_of(name)):
                    yield
                    if wall.inside_drafted(piece_point(p)) == outward:
                        pieces.append(p)
            for end in wall.end_info:
                yield
                others = end["faces"]
                if any(o in walls and _tangent(shape, wall, end, o) for o in others):
                    continue  # goes on smoothly into a wall drafted with it: nothing to finish
                over = []
                if name in banded:
                    span = wall.span(banded[name], end if end["lo"] is not None else None)
                    if outward and span != (end["lo"], end["hi"]):
                        over = _over(shape, wall, end)
                    end = dict(end, lo=span[0], hi=span[1])
                past = wall.past(end, outward, depth, reach[name], length)
                if past is None:
                    continue
                for other in over:
                    past = [x for p in past for x in p.common(region_of(other)).Solids]
                    yield
                pieces += past
                convex = _convex(shape, wall, end)
                off = convex and not outward
                if off and not bent:
                    continue  # taken out of the part only where there is part: no trim
                trimmers = []
                for other in others:
                    if other in walls:
                        if off:  # (the part may come back further on: a bulge behind the corner)
                            flat, flat_tool = old_of(other)
                            trimmers.append(_Side(True, wall=flat, tool=flat_tool))
                        elif convex or not outward:  # the other wall as drafted
                            trimmers.append(_Side(convex, wall=walls[other], tool=tool_of(other)))
                        else:  # inside corner, material to add: the other wall as it was
                            flat, flat_tool = old_of(other)
                            trimmers.append(_Side(False, wall=flat, tool=flat_tool))
                    elif bent and _free_form_wall(shape.getElement(other), pull):
                        flat, flat_tool = upright(other)
                        trimmers.append(_Side(convex, wall=flat, tool=flat_tool))
                    else:
                        trimmers.append(_Side(convex, region=region_of(other)))
                    yield
                # the rule holds near the end only (an extended surface may cross the wall
                # again further on): take away what lies beyond the other face in the end's
                # zone (cutting just that keeps the drafted wall in one face)
                least = min(reach.values())
                zone = wall.end_zone(
                    end, depth, max(0.25 * least, min(0.95 * least, 1.05 * banded.get(name, 0.0)))
                )
                for trimmer in trimmers:
                    gone = trimmer.beyond(zone)
                    yield
                    if gone is None or gone.isNull() or gone.Volume < 1e-12:
                        continue
                    kept = []
                    for piece in pieces:
                        yield
                        try:
                            kept += [x for x in piece.cut(gone).Solids if x.Volume > 1e-12]
                        except Exception:
                            kept.append(piece)
                    pieces = kept
            (adds if outward else cuts).extend(pieces)
    result = shape
    yield
    try:
        # all pieces as tools of one boolean (fusing the thin, overlapping wedges first made
        # a solid the cut then went wrong with)
        if cuts:
            result = result.cut(cuts)
            yield
        if adds:
            result = result.fuse(adds)
    except Exception as exc:
        raise _unfit(tr("The drafted walls could not be joined to the part: {error}", error=str(exc)))
    solids = [s for s in result.Solids if s.Volume > 1e-9]
    if not solids:
        raise _unfit(tr("The draft leaves no solid."))
    if len(solids) > len(shape.Solids):
        raise _unfit(tr("This draft would cut the part into pieces. Try a smaller angle."))
    out = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if banded and _harmed(shape, out, names):
        raise _unfit(MISPLACED)
    yield
    try:
        refined = merge_faces.refined(out)  # the slab ends merge into the flat top / bottom
        # (OpenCASCADE's volume of B-spline faces is a little off: only a gross change counts)
        if (
            refined.isValid()
            and len(refined.Solids) == len(out.Solids)
            and (
                abs(refined.Volume - out.Volume) < 1e-3 * max(1.0, out.Volume)
                or banded and _same_volume(refined, out)
            )
        ):
            out = refined
    except Exception:
        pass
    if not out.isValid():
        out = out.copy()
        out.fix(1e-7, 1e-7, 1e-7)
        if not out.isValid():
            raise _unfit(tr("The drafted part is not a valid solid. Try a smaller angle."))
    yield
    left, collars = set(), []
    measured = [_measure(wall, *go[name]) for name, wall in walls.items()]
    wrong = misplaced(shape, out, measured, left, collars)
    if wrong > (1e-6 if banded else 0.0):
        moved = sum(0.5 * max(go[name]) * wall.face.Area for name, wall in walls.items())
        unfit = _unfit(_in_one_surface(shape, left, names) if left else MISPLACED)
        unfit.stands = bool(left)
        if not bent:  # (what is flat past a wall's end was always taken)
            collars = []
            wrong = misplaced(shape, out, list(walls.values()), None, collars)
        if wrong < SLIGHT * moved and sum(collars) < COLLAR * moved:
            unfit.nearly, unfit.off = out, wrong
        raise unfit
    return out
