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


def face_areas(sketch, faces):
    """The indices of `faces` (the sketch's areas, sketch coordinates) that only the
    face's own edges Auto project made bound (not curves projected with P): with Auto
    project the face a sketch lies on is one more area of it; Fission 180 leaves that area
    to the face (a click there takes the face, Press Pull and Extrude work on the face as
    without the projected edges). Areas drawn against the
    projected edges (a rectangle from a projected corner) stay profiles."""
    from . import sketch_auto_project

    ids = sketch_auto_project.auto_ids(sketch)
    projected = _projected_edges(sketch, only=ids) if ids else []
    if not projected:
        return []
    return [i for i, f in enumerate(faces) if outline_only(f, projected)]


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


def inner_point(face):
    """A point inside the face (its centre can be in a hole of it), or None."""
    try:
        centre = face.CenterOfMass
        if face.isInside(centre, 1e-6, True):
            return centre
        u0, u1, v0, v1 = face.ParameterRange
        # odd fractions: a grid point never falls on a drawn line at a round number
        for i in range(12):
            for j in range(12):
                u = u0 + (u1 - u0) * (i + 0.4142) / 12.0
                v = v0 + (v1 - v0) * (j + 0.6180) / 12.0
                point = face.valueAt(u, v)
                if face.isInside(point, 1e-6, True):
                    return point
    except Exception:
        return None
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


def _box_near(box, point, reach):
    return (
        box.XMin - reach <= point.x <= box.XMax + reach
        and box.YMin - reach <= point.y <= box.YMax + reach
    )


def bridges(edges, tolerance=TOLERANCE, limit=None):
    """Short lines that close the gaps a hair wide between a curve's free end and another
    curve's end, or the middle of another curve (an end that stops a hair short of a line,
    an arc that is almost a full circle), so the area looks and works as closed, as Fusion
    makes it. A free end is one that touches no other curve; it is joined to the nearest
    thing within gap_limit() that is also much nearer than the curves' own lengths."""
    import Part

    if limit is None:
        limit = gap_limit(edges)
    ends = []  # (point, edge index)
    for index, edge in enumerate(edges):
        try:
            if edge.isClosed() or len(edge.Vertexes) < 2:
                continue
            ends.append((edge.Vertexes[0].Point, index))
            ends.append((edge.Vertexes[-1].Point, index))
        except Exception:
            continue
    if not ends:
        return []
    boxes = []
    for edge in edges:
        try:
            boxes.append(edge.BoundBox)
        except Exception:
            boxes.append(None)
    cell = max(limit, tolerance) * 2.0
    grid = {}
    for k, (point, _i) in enumerate(ends):
        grid.setdefault((int(point.x // cell), int(point.y // cell)), []).append(k)

    def near_ends(k, reach):
        point = ends[k][0]
        gx, gy = int(point.x // cell), int(point.y // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in grid.get((gx + dx, gy + dy), ()):
                    if other != k and (ends[other][0] - point).Length <= reach:
                        yield other

    def on_curve(point, index, reach):
        """[(distance, nearest point, curve)] of the other curves within reach of point."""
        found = []
        vertex = None
        for j, edge in enumerate(edges):
            if j == index or boxes[j] is None or not _box_near(boxes[j], point, reach):
                continue
            try:
                if vertex is None:
                    vertex = Part.Vertex(point)
                distance, pairs, _info = edge.distToShape(vertex)
                if distance <= reach:
                    found.append((distance, pairs[0][0], j))
            except Exception:
                continue
        return found

    def crossed(point, index, other, distance):
        """True when the curve already crosses `other` right beside its end (it was drawn a
        hair too long, not too short): there is no gap."""
        if other == index:
            return False  # (its own other end: an arc that is almost a full circle)
        try:
            _d, pairs, _info = edges[index].distToShape(edges[other])
            return _d <= tolerance and any(
                (pair[0] - point).Length <= 10.0 * distance for pair in pairs
            )
        except Exception:
            return False

    free = []
    for k, (point, index) in enumerate(ends):
        if any(True for _o in near_ends(k, tolerance)):
            continue
        if on_curve(point, index, tolerance):
            continue
        free.append(k)
    if not free:
        return []
    free_set = set(free)
    made, done = [], set()
    for k in free:
        point, index = ends[k]
        own = edges[index].Length
        best = None
        for other in near_ends(k, limit):
            if other not in free_set:
                continue
            distance = (ends[other][0] - point).Length
            if distance > GAP_OF_EDGE * min(own, edges[ends[other][1]].Length):
                continue
            if (best is None or distance < best[0]) and not crossed(
                point, index, ends[other][1], distance
            ):
                best = (distance, ends[other][0], other)
        if best is None:
            for distance, target, j in on_curve(point, index, limit):
                if distance > GAP_OF_EDGE * own:
                    continue
                if (best is None or distance < best[0]) and not crossed(
                    point, index, j, distance
                ):
                    best = (distance, target, None)
        if best is None or best[0] <= tolerance:
            continue
        pair = (min(k, best[2]), max(k, best[2])) if best[2] is not None else (k, None)
        if pair in done:
            continue
        done.add(pair)
        try:
            made.append(Part.LineSegment(point, best[1]).toShape())
        except Exception:
            continue
    return made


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


def _only_a_gap(face, closing):
    """True when the face is no wider than the closing lines (bridges) on its outline: two
    lines drawn a hair apart, not an area whose outline misses by a hair."""
    import Part

    widest = 0.0
    try:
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

    edges = [e for e in edges if e is not None and not e.isNull() and e.Length > tolerance]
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
        found.append(face)
    return found


def sketch_regions(sketch):
    """Closed regions of a sketch in sketch coordinates."""
    return regions(sketch_edges(sketch))
