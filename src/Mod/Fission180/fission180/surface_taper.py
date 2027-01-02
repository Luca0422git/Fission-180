# SPDX-License-Identifier: LGPL-2.1-or-later
"""Surface Extrude with a Taper Angle from a start that is slanted or curved (Start From
Object). No GUI code.

From a start parallel to the profile the taper is the profile moved sideways (surface_geom.
_extrude_piece). Here every line of the extrusion starts at its own height, where it meets the
object. The wall leans by the taper angle from there on: at every point it stands at that angle
to the extrusion's direction (a surface of constant slope through the start curve), and it ends on
the start object moved on by the distance, as a straight extrusion from it does. Where two
walls meet at a corner they are carried on, or cut back, to the edge they share. A positive
taper goes the way it goes from a flat start: a closed profile grows, an open one moves to its
left seen along the direction.

Autodesk's help names From Object and Taper Angle side by side and says nothing of the two
together, so this rule is Fission 180's."""

import math

import FreeCAD as App
import Part

from . import curves
from . import loft_skin_core as skin
from .surface_core import SurfaceError
from .i18n import tr

SAMPLES = 48  # lines of a wall whose start is curved
TOO_STEEP = (
    tr("The taper leans more than the start object's slope along the profile allows. Use a smaller "
    "angle.")
)
SHRINKS = (
    tr("The taper shrinks the profile to nothing before the extrusion ends. Use a smaller angle or "
    "distance.")
)


class _Wall:
    """One curve's wall: its start points, the directions its lines go and their ends."""

    def __init__(self, starts, ways, tangents, normals, ends, flat):
        self.starts = starts
        self.ways = ways
        self.tangents = tangents
        self.normals = normals
        self.ends = ends
        self.flat = flat
        self.fans = []
        self.cutters = []


def extrude(wires, n, start, lengths, tapers, stops=None):
    """The faces of the tapered extrusion of `wires` along n from the object `start` (a face or
    faces). lengths: (against n, along n), mm, from the start (0: nothing that way); tapers:
    the angle of each side, degrees; stops: instead of a length, the plane face each side ends
    on (Extent All), or None."""
    faces = []
    whole = _carried_on(start)
    for side, (length, taper) in enumerate(zip(lengths, tapers)):
        if length < 1e-9:
            continue
        way = n * (-1.0 if side == 0 else 1.0)
        if stops is not None and stops[side] is not None:
            end = stops[side]
        else:
            end = whole.copy()
            end.translate(way * length)
        for wire in wires:
            faces.extend(_side(curves.Path(list(wire.Edges)), n, way, start, end, taper))
    return faces


def _carried_on(start):
    """The start object with its surface carried on past its edges (a wall that leans out ends
    past them), when it is one simple face."""
    from . import surface_geom as g

    if len(start.Faces) == 1:
        bigger = g.extended_face(start.Faces[0])
        if bigger is not None:
            return bigger
    return start


def _side(path, n, way, start, end, taper):
    turn = _turn(path, n)
    walls = [_wall(edge, n, way, start, end, taper, turn) for edge in path.edges]
    count = len(walls)
    for i in range(count if path.closed else count - 1):
        a, b = walls[i], walls[(i + 1) % count]
        if a.ways[-1].getAngle(b.ways[0]) > 1e-6:
            _corner(a, b, way, end)
    faces = []
    for wall in walls:
        faces.extend(_faces(wall))
    return faces


def _turn(path, n):
    """+1: a positive taper goes to the left of the curves (seen along n), -1: to their right."""
    if not path.closed:
        return 1.0
    total = App.Vector()
    points = [path.point_at(path.length * k / 96.0) for k in range(97)]
    for a, b in zip(points[1:], points[2:]):
        total += (a - points[0]).cross(b - points[0])
    return -1.0 if total.dot(n) > 0 else 1.0


def _wall(edge, n, way, start, end, taper, turn):
    from . import surface_geom as g

    line = edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
    level = len(start.Faces) == 1 and start.Faces[0].Surface.TypeId == "Part::GeomPlane"
    flat = line and level and len(end.Faces) == 1
    flat = flat and end.Faces[0].Surface.TypeId == "Part::GeomPlane"
    count = 1 if flat else SAMPLES
    size = g.reach([edge, start, end], 0.0)
    sine = math.sin(math.radians(taper))
    starts, ways, tangents, normals, ends = [], [], [], [], []
    for k in range(count + 1):
        u = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k / float(count)
        foot = edge.valueAt(u)
        along = g.unit(edge.tangentAt(u))
        height = _height(start, foot, n, size, level)
        p = foot + n * height
        up = _normal_at(start, p, level)
        across = up.dot(n)
        if abs(across) < 1e-6:
            raise SurfaceError(tr("The start object runs along the extrusion at the profile."))
        t = g.unit(along - n * (along.dot(up) / across))
        # the wall's plane holds t and stands at the taper to the direction: its normal m has
        # m . t = 0 and m . way = -sin(taper); (out: the side a positive taper goes to)
        out = g.unit(n.cross(along)) * turn
        level_side = g.unit(out - t * out.dot(t))
        rise = way - t * way.dot(t)
        slope = rise.Length
        if abs(sine) >= slope - 1e-9:
            raise SurfaceError(TOO_STEEP)
        m = level_side * math.sqrt(1.0 - (sine / slope) ** 2) - rise * (sine / slope**2)
        r = g.unit(way - m * way.dot(m))
        starts.append(p)
        tangents.append(t)
        normals.append(g.unit(m))
        ways.append(r)
        ends.append(_end(end, p, r, size))
    for a, b, c, d in zip(starts, starts[1:], ends, ends[1:]):
        if (b - a).dot(d - c) <= 1e-12:
            raise SurfaceError(SHRINKS)
    return _Wall(starts, ways, tangents, normals, ends, flat)


def _height(start, foot, n, size, level):
    from . import surface_geom as g

    if level:
        face = start.Faces[0]
        normal = g.face_normal_at(face, g.face_point(face))
        return (g.face_point(face) - foot).dot(normal) / n.dot(normal)
    height = g._nearest_hit(start, foot, n, size)
    if height is None:
        raise SurfaceError(
            tr("The start object does not lie across the whole profile along the extrusion: part of "
            "it would start nowhere. Pick a bigger face or a plane.")
        )
    return height


def _normal_at(start, point, level):
    from . import surface_geom as g

    if level:
        face = start.Faces[0]
        return g.unit(g.face_normal_at(face, g.face_point(face)))
    near = min(start.Faces, key=lambda f: f.distToShape(Part.Vertex(point))[0])
    return g.unit(near.normalAt(*near.Surface.parameter(point)))


def _end(end, point, way, size):
    """Where the line from `point` along `way` meets the end."""
    from . import surface_geom as g

    if len(end.Faces) == 1 and end.Faces[0].Surface.TypeId == "Part::GeomPlane":
        face = end.Faces[0]
        normal = g.face_normal_at(face, g.face_point(face))
        across = way.dot(normal)
        if abs(across) < 1e-9:
            raise SurfaceError(TOO_STEEP)
        far = (g.face_point(face) - point).dot(normal) / across
    else:
        ahead = [t for t in g._hits(end, point, way, size) if t > 1e-7]
        far = min(ahead) if ahead else -1.0
    if far <= 1e-9:
        raise SurfaceError(
            tr("Part of the tapered extrusion never reaches its end: it leans past the edge of the "
            "start object. Use a smaller angle or distance, or a bigger object.")
        )
    return point + way * far


def _corner(a, b, way, end):
    """Walls a and b meet at a corner: their common edge goes from the corner to the end."""
    edge = a.normals[-1].cross(b.normals[0])
    if edge.Length < 1e-9:
        return
    edge.normalize()
    if edge.dot(way) < 0:
        edge = edge * -1.0
    corner = a.starts[-1]
    size = max((e - s).Length for e, s in zip(a.ends + b.ends, a.starts + b.starts))
    size = 100.0 * (size + end.BoundBox.DiagonalLength)
    middle = a.tangents[-1] + b.tangents[0]
    if (b.ways[0] - a.ways[-1]).dot(middle) > 0 or (a.flat and b.flat):
        tip = _end(end, corner, edge, size)
        if a.flat:
            a.ends[-1] = tip
        else:
            a.fans.append(_fan(corner, a.ways[-1], edge, a.ends[-1], tip, end, size))
        if b.flat:
            b.ends[0] = tip
        else:
            b.fans.append(_fan(corner, edge, b.ways[0], tip, b.ends[0], end, size))
        return
    a.cutters.append(b)  # the walls run into each other: each is cut at the other
    b.cutters.append(a)


def _fan(corner, first, last, one, two, end, size):
    """The flat piece between two lines from the corner, up to the end."""
    points = [one]
    if len(end.Faces) != 1 or end.Faces[0].Surface.TypeId != "Part::GeomPlane":
        for k in range(1, 12):
            way = first * (1.0 - k / 12.0) + last * (k / 12.0)
            way.normalize()
            points.append(_end(end, corner, way, size))
    points.append(two)
    if len(points) == 2:
        rim = Part.LineSegment(one, two).toShape()
    else:
        rim = Part.BSplineCurve()
        rim.interpolate(points)
        rim = rim.toShape()
    sides = [Part.LineSegment(corner, one).toShape(), rim, Part.LineSegment(two, corner).toShape()]
    return Part.Face(Part.Wire(sides))


def _faces(wall):
    across = wall.starts[-1] - wall.starts[0]
    if across.Length > 1e-7 and across.dot(wall.ends[-1] - wall.ends[0]) <= 1e-12:
        raise SurfaceError(SHRINKS)  # (a corner took the whole wall away)
    if wall.flat and not wall.cutters:
        p0, p1, e0, e1 = wall.starts[0], wall.starts[-1], wall.ends[0], wall.ends[-1]
        return [Part.Face(Part.makePolygon([p0, p1, e1, e0, p0]))]
    face = _ruled(wall)
    if wall.cutters:
        others = [_ruled(w, longer=1.05) for w in wall.cutters]
        try:
            _all, pieces = face.generalFuse(others)
            pieces = [f for shape in pieces[0] for f in shape.Faces]
        except Exception as exc:
            raise SurfaceError(tr("The tapered walls cannot be joined at a corner ({error}).", error=str(exc)))
        foot = Part.Vertex(wall.starts[len(wall.starts) // 2])
        if len(wall.starts) == 2:
            foot = Part.Vertex((wall.starts[0] + wall.starts[1]) * 0.5)
        kept = [f for f in pieces if f.distToShape(foot)[0] < 1e-5]
        if len(kept) != 1:
            raise SurfaceError(SHRINKS)
        face = kept[0]
    return [face] + wall.fans


def _ruled(wall, longer=1.0):
    """The wall's face: straight lines from the start points to their ends."""
    starts = list(wall.starts)
    ends = [s + (e - s) * longer for s, e in zip(wall.starts, wall.ends)]
    if len(starts) == 2:
        p0, p1, e0, e1 = starts[0], starts[1], ends[0], ends[1]
        return Part.Face(Part.makePolygon([p0, p1, e1, e0, p0]))
    count = len(starts) - 1
    us = [k / float(count) for k in range(count + 1)]
    rows = []
    for points in (starts, ends):
        values = [(p.x, p.y, p.z) for p in points]
        slopes = (skin.end_slope(us, values), skin.end_slope(us[::-1], values[::-1]))
        if (points[0] - points[-1]).Length < 1e-7:  # a closed curve: smooth where it closes
            values[-1] = values[0]
            slopes = "periodic"
        rows.append(skin.poles_of(skin.Spline(us, values, slopes)))
    poles = [[App.Vector(*a), App.Vector(*b)] for a, b in zip(*rows)]
    surface = Part.BSplineSurface()
    mults = [4] + [1] * (count - 1) + [4]
    surface.buildFromPolesMultsKnots(poles, mults, [2, 2], us, [0.0, 1.0], False, False, 3, 1)
    return Part.Face(surface)
