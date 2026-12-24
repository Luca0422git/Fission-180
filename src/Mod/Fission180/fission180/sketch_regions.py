# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch "profiles": the closed regions a sketch's curves enclose.

Fusion shades every area the curves close off, also where curves cross each other
(two overlapping circles make three profiles; a line across a rectangle makes two).
FreeCAD's face makers only accept separate, non-crossing loops, so the regions are
found here with the planar split OpenCASCADE does in a general fuse: a large flat
sheet is cut by all curves, and every piece that does not touch the sheet's border
is a closed region.

No Qt, no GUI: used by the sketch shading (sketch_mode.py), unit-checked by the golden
runner through the same code.
"""

import math

import FreeCAD as App

TOLERANCE = 1e-7
TYPES_WITHOUT_AREA = ("Part::GeomPoint",)


def sketch_edges(sketch, include_construction=False, projected=True):
    """Edges of a sketch's own curves, in sketch coordinates (z = 0), and (`projected`)
    its profile-making projected curves.

    Construction curves and points never make profiles in Fusion."""
    edges = []
    for index, geometry in enumerate(sketch.Geometry):
        try:
            if not include_construction and sketch.getConstruction(index):
                continue
            if geometry.TypeId in TYPES_WITHOUT_AREA or type(geometry).__name__ == "Point":
                continue
            edges.append(geometry.toShape())
        except Exception:
            continue
    if projected:
        edges += _projected_edges(sketch)
    return edges


def _projected_edges(sketch, only=None):
    """Projected part edges that are "defining" (Fusion: projected geometry makes
    profiles; Include 3D Geometry and construction projections do not). `only`: a set of
    curve ids (the face's own edges Auto project made) to keep, None for all."""
    edges = []
    try:
        import Sketcher

        external = list(sketch.ExternalGeo)[2:]  # the first two are the sketch axes
    except Exception:
        return edges
    for geometry in external:
        try:
            if geometry.TypeId in TYPES_WITHOUT_AREA:
                continue
            facade = Sketcher.ExternalGeometryFacade(geometry)
            if not facade.testFlag("Defining"):
                continue
            if only is not None and facade.Id not in only:
                continue
            edges.append(geometry.toShape())
        except Exception:
            continue
    return edges


def outline_only(face, projected, tolerance=1e-6):
    """True when the face's outer outline lies wholly on the `projected` edges (sketch
    coordinates): an area only the projected face's edges bound (the face itself, less
    what is drawn inside it), not a shape the person drew against them."""
    import Part

    if not projected:
        return False
    try:
        outline = face.OuterWire.Edges
    except Exception:
        return False
    for edge in outline:
        try:
            first, last = edge.ParameterRange
            probes = [edge.valueAt(first + (last - first) * k) for k in (0.25, 0.5, 0.75)]
        except Exception:
            return False
        for point in probes:
            vertex = Part.Vertex(point)
            if not any(p.distToShape(vertex)[0] <= tolerance for p in projected):
                return False
    return True


def _on_material(sketch, area):
    """False when the area lies in a hole of the face whose edges Auto project made (there is no
    face there to click); True on the face, and when it cannot be told."""
    try:
        point = inner_point(area)
        if point is None:
            return True
        point = sketch.getGlobalPlacement().multVec(point)
        found = []
        for obj, subs in sketch.ExternalGeometry:
            place = obj.getGlobalPlacement().multiply(obj.Placement.inverse()).inverse()
            for sub in subs:
                if sub.startswith("Face"):
                    found.append(obj.Shape.getElement(sub).isInside(place.multVec(point), 1e-4, True))
        return any(found) if found else True
    except Exception:
        return True


def face_areas(sketch, faces, holes=False):
    """The indices of `faces` (the sketch's areas, sketch coordinates) that only the
    face's own edges Auto project made bound (not curves projected with P): with Auto
    project the face a sketch lies on is one more area of it; Fission 180 leaves that area
    to the face (a click there takes the face, Press Pull and Extrude work on the face as
    without the projected edges). Areas drawn against the
    projected edges (a rectangle from a projected corner) stay profiles, and so does one whose
    outline was drawn over them all the way round (a cap's ring: a circle on the disc's rim and a
    smaller one; a click on the ring took the whole face, the cap came out without its hole).
    A hole of the face is no part of it: a profile, as in Fusion (a hole plugged, a plate drawn
    under a hollow rim); `holes` True: those too are given back."""
    from . import sketch_auto_project

    ids = sketch_auto_project.auto_ids(sketch)
    projected = _projected_edges(sketch, only=ids) if ids else []
    if not projected:
        return []
    drawn = sketch_edges(sketch, projected=False)
    return [
        i
        for i, f in enumerate(faces)
        if outline_only(f, projected)
        and not outline_only(f, drawn)
        and (holes or _on_material(sketch, f))
    ]


def profile_regions(sketch):
    """The sketch's areas (sketch_regions) without the face's own (face_areas)."""
    faces = sketch_regions(sketch)
    left = set(face_areas(sketch, faces))
    return [f for i, f in enumerate(faces) if i not in left]


def drawn_regions(sketch, faces):
    """The indices of `faces` (the sketch's areas with its projected curves, sketch
    coordinates) that lie inside the one area the sketch's own curves close by
    themselves, or [] when they close none or several. With the face's edges projected
    (Auto project) a circle drawn on a face makes two areas (the disc and the face
    around it) and a rectangle drawn over a face's outline is split by the face's inner
    edges: Extrude still takes what was drawn by itself, as without the projected
    curves (Fission 180's choice: Fusion with its Auto project option on takes nothing)."""
    try:
        own = regions(sketch_edges(sketch, projected=False))
    except Exception:
        return []
    if len(own) != 1:
        return []
    found = []
    for i, face in enumerate(faces):
        point = inner_point(face)
        if point is not None and own[0].isInside(point, 1e-6, True):
            found.append(i)
    return found


CLEAR = 1e-4  # mm: a point this far from an outline is inside for every way of asking


def inner_point(face):
    """A point inside the face (its centre can be in a hole of it, or on its very edge: the centre of an L), or None."""
    import Part

    try:
        centre, edges = face.CenterOfMass, Part.Compound(face.Edges)

        def clear(point):
            return edges.distToShape(Part.Vertex(point))[0] > CLEAR

        if face.isInside(centre, 1e-6, True) and clear(centre):
            return centre
        u0, u1, v0, v1 = face.ParameterRange
        close = None  # (inside, but of an area too narrow to be clear of its edges)
        # odd fractions: a grid point never falls on a drawn line at a round number
        for i in range(12):
            for j in range(12):
                u = u0 + (u1 - u0) * (i + 0.4142) / 12.0
                v = v0 + (v1 - v0) * (j + 0.6180) / 12.0
                point = face.valueAt(u, v)
                if face.isInside(point, 1e-6, True):
                    if clear(point):
                        return point
                    close = close or point
        return close
    except Exception:
        return None


GAP_SHARE = 1e-3  # of the sketch's size: a gap this narrow between free ends "looks closed"
GAP_MIN = 1e-4  # mm
GAP_MAX = 0.05  # mm
GAP_OF_EDGE = 0.05  # a gap is closed only when it is this small next to the curves it joins
SELF_CROSSING_TYPES = ("BSplineCurve", "BezierCurve", "OffsetCurve")
SELF_CROSSING_MAX = 800  # points a spline is looked at with


def gap_limit(edges):
    """The widest gap (mm) between free curve ends that is closed for the areas."""
    import Part

    try:
        size = Part.Compound(edges).BoundBox.DiagonalLength
    except Exception:
        return GAP_MIN
    return min(GAP_MAX, max(GAP_MIN, GAP_SHARE * size))


def _ends(edges):
    """[(point, edge index)] of both ends of every curve that has ends."""
    found = []
    for index, edge in enumerate(edges):
        try:
            if edge.isClosed() or len(edge.Vertexes) < 2:
                continue
            found.append((edge.Vertexes[0].Point, index))
            found.append((edge.Vertexes[-1].Point, index))
        except Exception:
            continue
    return found


def _on_segment(point, a, b):
    """The point of the segment a-b nearest to `point`."""
    along = b - a
    square = along.dot(along)
    if square <= 0.0:
        return a
    return a + along * max(0.0, min(1.0, (point - a).dot(along) / square))


def _beside(edge, end, length):
    """The piece of `edge` of that length at `end`, one of its two ends; the whole edge when it
    is short. Two whole outlines of a lofted board, splines of hundreds of pieces, took seconds to
    measure against each other, for each loose end, at every click (replay_03_surfboard)."""
    try:
        if edge.Length <= 2.0 * length:
            return edge
        first, last = edge.ParameterRange
        curve = edge.Curve
        if (curve.value(first) - end).Length < (curve.value(last) - end).Length:
            piece = curve.toShape(first, curve.parameterAtDistance(length, first))
        else:
            piece = curve.toShape(curve.parameterAtDistance(-length, last), last)
        # (a curve moved by its shape's placement is somewhere else: measured whole)
        near = min((v.Point - end).Length for v in piece.Vertexes)
        return piece if near <= TOLERANCE else edge
    except Exception:
        return edge


class _Ends:
    """The curves' ends, and what lies near a point (for bridges and open_ends)."""

    def __init__(self, edges, reach, tolerance):
        self.edges = edges
        self.tolerance = tolerance
        self.ends = _ends(edges)
        self.boxes = []  # (index, xmin, ymin, xmax, ymax), grown by the reach
        self.straight = {}  # {index: its two ends} of the lines: measured without the kernel
        if self.ends:
            for index, edge in enumerate(edges):
                try:
                    box = edge.BoundBox
                    self.boxes.append((index, box.XMin - reach, box.YMin - reach,
                                       box.XMax + reach, box.YMax + reach))  # fmt: skip
                    if edge.Curve.TypeId == "Part::GeomLine":
                        a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
                        if a.z == 0.0 and b.z == 0.0:
                            self.straight[index] = (a, b)
                except Exception:
                    continue
        self.cell = max(reach, tolerance) * 2.0
        self.grid = {}
        for k, (point, _i) in enumerate(self.ends):
            self.grid.setdefault(self._cell(point), []).append(k)
        self.free = [k for k in range(len(self.ends)) if self._is_free(k)]
        self.crossing = set()  # the free ends found a hair too long, not too short (gap)

    def _cell(self, point):
        return int(point.x // self.cell), int(point.y // self.cell)

    def near(self, k, reach):
        """The numbers of the other ends within reach of end k."""
        point = self.ends[k][0]
        gx, gy = self._cell(point)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in self.grid.get((gx + dx, gy + dy), ()):
                    if other != k and (self.ends[other][0] - point).Length <= reach:
                        yield other

    def on_curves(self, k, reach):
        """[(distance, nearest point, curve)] of the other curves within reach of end k."""
        import Part

        point, index = self.ends[k]
        x, y = point.x, point.y
        close = [j for j, x0, y0, x1, y1 in self.boxes if x0 <= x <= x1 and y0 <= y <= y1]
        found, vertex = [], None
        for j in close:
            if j == index:
                continue
            if j in self.straight and point.z == 0.0:
                foot = _on_segment(point, *self.straight[j])
                if (foot - point).Length <= reach:
                    found.append(((foot - point).Length, foot, j))
                continue
            try:
                if vertex is None:
                    vertex = Part.Vertex(point)
                distance, pairs, _info = self.edges[j].distToShape(vertex)
                if distance <= reach:
                    found.append((distance, pairs[0][0], j))
            except Exception:
                continue
        return found

    def _is_free(self, k):
        """True when end k touches no other curve."""
        if any(True for _o in self.near(k, self.tolerance)):
            return False
        return not self.on_curves(k, self.tolerance)

    def _crossed(self, k, other, distance):
        """True when end k's curve already crosses `other` right beside the end (it was
        drawn a hair too long, not too short): there is no gap."""
        point, index = self.ends[k]
        if other == index:
            return False  # (its own other end: an arc that is almost a full circle)
        try:
            reach = 10.0 * distance
            own = _beside(self.edges[index], point, 2.0 * reach)
            apart, pairs, _info = own.distToShape(self.edges[other])
            return apart <= self.tolerance and any(
                (pair[0] - point).Length <= reach for pair in pairs
            )
        except Exception:
            return False

    def gap(self, k, limit):
        """(distance, the point the free end k misses, that end's number or None for the
        middle of a curve) when it is within limit and much nearer than the curves' own
        lengths; else None."""
        point, index = self.ends[k]
        own = self.edges[index].Length
        free = set(self.free)
        found = []
        for other in self.near(k, limit):
            if other in free:
                j = self.ends[other][1]
                distance = (self.ends[other][0] - point).Length
                if distance <= GAP_OF_EDGE * min(own, self.edges[j].Length):
                    found.append((distance, self.ends[other][0], other, j))
        if not found:
            for distance, target, j in self.on_curves(k, limit):
                if distance <= GAP_OF_EDGE * own:
                    found.append((distance, target, None, j))
        for distance, target, other, j in sorted(found, key=lambda f: f[0]):
            if not self._crossed(k, j, distance):
                return distance, target, other
        if found:
            self.crossing.add(k)
        return None


def bridges(edges, tolerance=TOLERANCE, limit=None):
    """Short lines that close the gaps a hair wide between a curve's free end and another
    curve's end, or the middle of another curve (an end that stops a hair short of a line,
    an arc that is almost a full circle), so the area looks and works as closed, as Fusion
    makes it. A free end is one that touches no other curve; it is joined to the nearest
    thing within gap_limit() that is also much nearer than the curves' own lengths."""
    import Part

    if limit is None:
        limit = gap_limit(edges)
    ends = _Ends(edges, limit, tolerance)
    made, done = [], set()
    for k in ends.free:
        gap = ends.gap(k, limit)
        if gap is None or gap[0] <= tolerance:
            continue
        pair = (k, None) if gap[2] is None else (min(k, gap[2]), max(k, gap[2]))
        if pair in done:
            continue
        done.add(pair)
        try:
            made.append(Part.LineSegment(ends.ends[k][0], gap[1]).toShape())
        except Exception:
            continue
    return made


NEAR_MISS_SHARE = 0.02  # of the sketch's size: a gap this narrow may be taken for closed


def open_ends(edges, near_only=False, tolerance=TOLERANCE):
    """The points where the curves are open: ends that touch nothing and are not closed as a
    hair wide (bridges). near_only: only those that miss another curve by a little, a gap
    that is easily taken for closed on the screen."""
    import Part

    edges = _once([e for e in edges if e is not None and not e.isNull() and e.Length > tolerance])
    if not edges:
        return []
    closed = gap_limit(edges)
    reach = max(closed, NEAR_MISS_SHARE * Part.Compound(edges).BoundBox.DiagonalLength)
    ends = _Ends(edges, reach, tolerance)
    found = []
    joined = set()  # (an end that another one was joined to is closed too)
    for k in ends.free:
        gap = ends.gap(k, closed)
        if gap is not None:
            joined.update((k, gap[2]))
    joined |= ends.crossing  # (its curve is met right beside its end: closed there)
    for k in ends.free:
        if k not in joined and not (near_only and ends.gap(k, reach) is None):
            found.append(ends.ends[k][0])
    return found


def self_crossings(points):
    """[(i, j)] of the pieces of a polyline ([(x, y), ...]) that cross each other, neighbours
    left out; the pieces are sorted into a grid, so a long curve stays quick."""
    if len(points) < 4:
        return []
    size = max(
        max(abs(b[0] - a[0]), abs(b[1] - a[1])) for a, b in zip(points, points[1:])
    )
    if size <= 0.0:
        return []
    grid, found, last = {}, [], len(points) - 2
    closed = math.dist(points[0], points[-1]) <= 1e-9
    for j, (c, d) in enumerate(zip(points, points[1:])):
        cells = {
            (gx, gy)
            for gx in range(
                int(min(c[0], d[0]) // size), int(max(c[0], d[0]) // size) + 1
            )
            for gy in range(
                int(min(c[1], d[1]) // size), int(max(c[1], d[1]) // size) + 1
            )
        }
        for i in {k for cell in cells for k in grid.get(cell, ())}:
            if j - i < 2 or (closed and i == 0 and j == last):
                continue
            a, b = points[i], points[i + 1]
            if (_turn(a, b, c) > 0) != (_turn(a, b, d) > 0) and (
                _turn(c, d, a) > 0
            ) != (_turn(c, d, b) > 0):
                found.append((i, j))
        for cell in cells:
            grid.setdefault(cell, []).append(j)
    return found


def _turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def split_self_crossing(edges):
    """Free-form curves (splines) that cross themselves, cut once between the two passes of
    each crossing: the planar split does not cut a curve where it crosses itself (a spline
    drawn as a figure eight), but it does cut two pieces of it where they cross."""
    out = []
    for edge in edges:
        try:
            if type(edge.Curve).__name__ in SELF_CROSSING_TYPES:
                first, last = edge.ParameterRange
                poles = getattr(edge.Curve, "NbPoles", 20)
                count = min(SELF_CROSSING_MAX, max(64, 12 * poles))
                step = (last - first) / count
                points = [edge.valueAt(first + step * i) for i in range(count + 1)]
                crossed = self_crossings([(p.x, p.y) for p in points])
                cuts = sorted({first + step * (i + j + 1) / 2.0 for i, j in crossed})
                if cuts:
                    out.extend(edge.split(cuts).Edges)
                    continue
        except Exception:
            pass
        out.append(edge)
    return out


def _once(edges):
    """The curves without those drawn twice on exactly the same place (old drawings are full of
    them): the two ends of such a pair touch each other, so a gap beside them was never seen as
    one and the area stayed open."""
    seen, out = set(), []
    for edge in edges:
        try:
            first, last = edge.ParameterRange
            points = [edge.valueAt(first + (last - first) * k / 4.0) for k in range(5)]
            keys = tuple((round(p.x, 6), round(p.y, 6)) for p in points)
            key = min(keys, keys[::-1])
        except Exception:
            out.append(edge)
            continue
        if key not in seen:
            seen.add(key)
            out.append(edge)
    return out


def _only_a_gap(face, closing):
    """True when the face is no wider than the closing lines (bridges) on its outline: two
    lines drawn a hair apart, not an area whose outline misses by a hair."""
    import Part

    widest = 0.0
    try:
        if face.Area > max(bridge.Length for bridge in closing) * face.OuterWire.Length:
            return False  # (too wide for any of them: nearly every face)
        for edge in face.OuterWire.Edges:
            middle = Part.Vertex(edge.valueAt(sum(edge.ParameterRange) / 2.0))
            for bridge in closing:
                if bridge.Length > widest and bridge.distToShape(middle)[0] <= 1e-7:
                    widest = bridge.Length
        return widest > 0.0 and face.Area <= widest * face.OuterWire.Length
    except Exception:
        return False


def regions(edges, tolerance=TOLERANCE, close_gaps=True):
    """Faces of all closed regions the edges (flat, z = 0) enclose, smallest pieces;
    [] when nothing is closed. close_gaps: gaps a hair wide between free curve ends are
    closed (bridges)."""
    import Part

    edges = _once([e for e in edges if e is not None and not e.isNull() and e.Length > tolerance])
    if not edges:
        return []
    closing = []
    if close_gaps:
        try:
            closing = bridges(edges, tolerance)
        except Exception:
            closing = []
    edges = split_self_crossing(edges) + closing
    box = Part.Compound(edges).BoundBox
    pad = max(box.DiagonalLength, 1.0)
    x0, y0 = box.XMin - pad, box.YMin - pad
    x1, y1 = box.XMax + pad, box.YMax + pad
    sheet = Part.makePlane(x1 - x0, y1 - y0, App.Vector(x0, y0, 0))
    pieces, _ = sheet.generalFuse(edges, tolerance)
    found = []
    limit = 1e-6 * max(1.0, pad)
    for face in pieces.Faces:
        on_border = False
        for vertex in face.Vertexes:
            p = vertex.Point
            if (
                abs(p.x - x0) < limit
                or abs(p.y - y0) < limit
                or abs(p.x - x1) < limit
                or abs(p.y - y1) < limit
            ):
                on_border = True
                break
        if on_border or face.Area <= tolerance or (closing and _only_a_gap(face, closing)):
            continue
        found.append(_outlines_only(face))
    return found


def _outlines_only(face):
    """The area without the lines that end inside it. The planar split keeps such a line in the face (the rest of a side
    of a rectangle that reaches into the next one), and every solid made from it had a fault in it."""
    import Part

    wires, kept = face.Wires, []
    for wire in wires:
        around = [e for e in wire.Edges if e.Orientation in ("Forward", "Reversed")]
        if around:
            kept.append(wire if len(around) == len(wire.Edges) else Part.Wire(around))
    if len(kept) == len(wires) and all(a.isSame(b) for a, b in zip(kept, wires)):
        return face
    try:
        made = Part.Face(face.Surface, kept)
        if made.isValid() and abs(made.Area - face.Area) <= 1e-6 * face.Area:
            return made
    except Exception:
        pass
    return face


def sketch_regions(sketch):
    """Closed regions of a sketch in sketch coordinates."""
    return regions(sketch_edges(sketch))


# -- an area's triangles, kept while the area stays as it is --------------------------------------
_MESHES = {}  # an area's outline (_outline) -> (its corners, its triangles)
MESHES_KEPT = 4000


def _numbers(vector):
    return (vector.x, vector.y, vector.z)


def _outline(face, deflection):
    """What a flat area's triangles depend on: its edges in order, each exactly where it is.
    None when an edge is of a kind not listed here (its area is worked out every time)."""
    key = [deflection, face.Orientation, _numbers(face.Surface.Axis)]
    for edge in face.Edges:
        curve = edge.Curve
        kind = curve.TypeId
        t0, t1 = edge.ParameterRange
        item = (kind, edge.Orientation, t0, t1, _numbers(edge.valueAt(t0)), _numbers(edge.valueAt(t1)))
        if kind == "Part::GeomLine":
            key.append(item)
        elif kind == "Part::GeomCircle":
            key.append(item + (_numbers(curve.Center), _numbers(curve.Axis), curve.Radius))
        else:
            return None
    return tuple(key)


def triangles(face, deflection):
    """face.tessellate(deflection) of a flat area. After a change of a sketch nearly all its
    areas are the ones from before, made again: their triangles are remembered (1.5 ms for
    each, 0.2 s after every click in a sketch with 130)."""
    try:
        key = _outline(face, deflection)
    except Exception:
        key = None
    if key is None:
        return face.tessellate(deflection)
    found = _MESHES.pop(key, None)
    if found is None:
        found = face.tessellate(deflection)
        while len(_MESHES) >= MESHES_KEPT:
            _MESHES.pop(next(iter(_MESHES)))  # (the one not asked for the longest)
    _MESHES[key] = found
    return found
