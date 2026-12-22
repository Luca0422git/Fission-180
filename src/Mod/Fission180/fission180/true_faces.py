# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part whose faces are all free-form surfaces, built again from planes and cylinders. No GUI.

Some CAD programs write a STEP file with every face as a B-spline surface and every edge as a
B-spline curve, flat walls and round bends too. The part looks right, but Convert to Sheet Metal
found no flat wall and no bend in it, and a hole would leave the DXF as a row of short lines.

    rebuilt(shape)        the solid with each face that is flat, or part of a cylinder, on a real
                          plane or cylinder, and its straight and round edges real lines and
                          circles; `shape` itself when it has none, None when it cannot be done
    has_splines(shape)    whether that is worth a try
    same_face(shape, name, other)   the name on `other` of face `name` of `shape`

A face or edge counts as flat, round or straight within NEAR; the rest stays as it is, and the
part is only taken when every one of its faces is found again in its place.
"""

import math

import FreeCAD as App
import Part

from . import seam_edges

NEAR = 1e-4  # mm
ROUGH = 1e-2  # (OpenCASCADE measures free-form faces to a thousandth of their area at best)
SPLINES = ("BSplineSurface", "BezierSurface")
V = App.Vector


def _unit(v):
    return V(v) * (1.0 / v.Length) if v.Length > 1e-12 else None


def _grid(face, n=6):
    """[(point, outward normal of the surface)] all over the face's surface."""
    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    found = []
    for i in range(n + 1):
        for j in range(n + 1):
            u, v = u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * j / n
            normal = _unit(surface.normal(u, v))
            if normal is not None:
                found.append((surface.value(u, v), normal))
    return found


def _plane(points):
    middle = points[len(points) // 2]
    if all(abs((p - middle[0]).dot(middle[1])) <= NEAR for p, _n in points):
        if all(n.dot(middle[1]) > 1.0 - 1e-6 for _p, n in points):
            return Part.Plane(middle[0], middle[1])
    return None


def _snapped(axis):
    """An axis within a rounding error of X, Y or Z is that one."""
    values = [round(c) if abs(c - round(c)) < 1e-9 else c for c in axis]
    return _unit(V(*values))


def _cylinder(points):
    """(centre, axis, radius) of the cylinder through the points, or None."""
    p0, n0 = points[0]
    p1, n1 = max(points, key=lambda it: n0.cross(it[1]).Length)
    axis = _unit(n0.cross(n1))
    if axis is None or n0.cross(n1).Length < 1e-3:
        return None
    axis = _snapped(axis)
    if any(abs(n.dot(axis)) > 1e-5 for _p, n in points):
        return None
    # the two normals meet on the axis
    across = p1 - p0
    across = across - axis * across.dot(axis)
    side = _unit(axis.cross(n1))
    down = n0.dot(side)
    centre = p0 + n0 * (across.dot(side) / down)
    radii = []
    for p, _n in points:
        rel = p - centre
        radii.append((rel - axis * rel.dot(axis)).Length)
    radius = sum(radii) / len(radii)
    if radius < 10 * NEAR or max(abs(r - radius) for r in radii) > NEAR:
        return None
    return centre, axis, radius


def _true_edge(edge):
    """The edge as a line or a circle between the same corners, or None when it is neither (or
    is one already)."""
    if edge.Degenerated or edge.Curve.__class__.__name__ in ("Line", "LineSegment", "Circle"):
        return None
    first, last = edge.FirstParameter, edge.LastParameter
    points = [edge.valueAt(first + (last - first) * i / 12.0) for i in range(13)]
    ends = edge.Vertexes
    if len(ends) == 2:
        along = _unit(points[-1] - points[0])
        if along is None:
            return None
        if all((p - points[0]).cross(along).Length <= NEAR for p in points):
            return Part.Edge(ends[0], ends[1])
    try:
        circle = Part.Circle(points[0], points[4], points[8])
    except Exception:
        return None
    for p in points:
        rel = p - circle.Center
        if abs(rel.Length - circle.Radius) > NEAR or abs(rel.dot(circle.Axis)) > NEAR:
            return None
    if len(ends) == 2:
        return Part.Arc(points[0], points[6], points[-1]).toShape()
    return _circle(circle.Center, circle.Axis, circle.Radius, points[0]).toShape()


def _circle(centre, axis, radius, start):
    """The circle that begins on the side of `start` (its seam meets the others' there)."""
    circle = Part.Circle(centre, axis, radius)
    circle.rotate(App.Placement(centre, _turn(circle.value(0.0) - centre, start - centre, axis)))
    return circle


def _turn(one, other, axis):
    """The rotation about the axis that turns one direction to the side of the other."""
    angle = math.atan2(axis.dot(one.cross(other)), one.dot(other) - one.dot(axis) * other.dot(axis))
    return App.Rotation(axis, math.degrees(angle))


def _round_side(face, centre, axis, radius):
    """The whole side of a cylinder between two flat ends (a hole), or None."""
    heights, start = [], None
    for edge in face.Edges:
        if len(edge.Vertexes) != 1 or seam_edges.is_seam(edge, face):
            continue
        start = edge.Vertexes[0].Point
        for i in range(5):
            at = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * i / 5.0
            heights.append((edge.valueAt(at) - centre).dot(axis))
    low, high = (min(heights), max(heights)) if heights else (0.0, 0.0)
    if high - low < NEAR or any(min(h - low, high - h) > NEAR for h in heights):
        return None
    circle = _circle(centre + axis * low, axis, radius, start)
    return circle.toShape().extrude(axis * (high - low)).Faces[0]


def _turned_away(cylinder, face, axis, centre):
    """The cylinder with its seam on the other side of the face."""
    u0, u1, v0, v1 = face.ParameterRange
    away = centre - face.Surface.value((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    angle = _turn(cylinder.value(0.0, 0.0) - centre, away, axis)
    out = cylinder.copy()
    out.rotate(App.Placement(centre, angle))
    return out


def _face(surface, wires, area):
    """The face `wires` (the outer one first) cut out of the surface, or None."""
    if surface.__class__.__name__ == "Plane":
        new = Part.makeFace(wires, "Part::FaceMakerBullseye")
        new = new.Faces[0] if len(new.Faces) == 1 else None
        return new if new is not None and abs(new.Area - area) <= ROUGH * area else None
    # A cylinder's face needs its edges drawn on the cylinder too (ShapeFix does that); one whose
    # edges run the wrong way round comes out as all but the face.
    for turned in (True, False):
        own = [wire.copy() for wire in wires]
        if turned:
            own = [wire.reversed() for wire in own]
        new = Part.Face(surface, own[0]) if len(own) == 1 else Part.Face(surface, own)
        fix = Part.ShapeFix.Face(new)
        fix.perform()
        new = fix.face()
        if new.isValid() and abs(new.Area - area) <= ROUGH * area:
            return new
    return None


def _outside(face):
    """(a point of the face, its outward normal there)."""
    from . import sheetmetal_unfold as unfolder

    point = unfolder.inner_point(face)
    return point, unfolder.normal_at(face, point)


def has_splines(shape):
    """True for one solid with a free-form face in it."""
    try:
        return len(shape.Solids) == 1 and any(
            face.Surface.__class__.__name__ in SPLINES for face in shape.Faces
        )
    except Exception:
        return False


def rebuilt(shape):
    """The solid on its real planes and cylinders (see the module)."""
    try:
        return _rebuilt(shape)
    except Exception:
        return None


def _rebuilt(shape):
    solid = shape.Solids[0] if len(shape.Solids) == 1 else None
    if solid is None or len(solid.Shells) != 1:
        return None
    surfaces, sides = {}, {}
    for i, face in enumerate(solid.Faces):
        if face.Surface.__class__.__name__ not in SPLINES:
            continue
        points = _grid(face)
        plane = _plane(points)
        if plane is not None:
            surfaces[i] = plane
            continue
        found = _cylinder(points)
        if found is None:
            continue
        centre, axis, radius = found
        if any(seam_edges.is_seam(edge, face) for edge in face.Edges):
            side = _round_side(face, centre, axis, radius)
            if side is not None:
                sides[i] = side
            continue
        cylinder = Part.Cylinder(Part.Circle(centre, axis, radius))
        surfaces[i] = _turned_away(cylinder, face, axis, centre)
    if not surfaces and not sides:
        return shape
    keep = set(range(len(solid.Faces))) - set(surfaces) - set(sides)
    fixed = [e for i in keep if solid.Faces[i].Surface.__class__.__name__ in SPLINES
             for e in solid.Faces[i].Edges]  # fmt: skip
    fixed = {e.hashCode() for e in fixed}  # (beside a face that stays free-form)
    edges = {}
    for edge in solid.Edges:
        new = None if edge.hashCode() in fixed else _true_edge(edge)
        if new is not None:
            edges[edge.hashCode()] = new
    faces = []
    for i, face in enumerate(solid.Faces):
        if i in sides:
            new = sides[i]
        elif i in keep and not any(e.hashCode() in edges for e in face.Edges):
            faces.append(face)
            continue
        else:
            outer = face.OuterWire
            wires = [outer] + [w for w in face.Wires if not w.isSame(outer)]
            wires = [
                Part.Wire([edges.get(e.hashCode(), e) for e in w.OrderedEdges]) for w in wires
            ]
            new = _face(surfaces.get(i) or face.Surface, wires, face.Area)
            if new is None:
                return None
        point, normal = _outside(face)
        u, v = new.Surface.parameter(point)
        if new.normalAt(u, v).dot(normal) < 0:
            new.reverse()
        faces.append(new)
    shell = Part.Shell(faces)
    shell.sewShape()
    if shell.ShapeType != "Shell":
        shell = shell.Shells[0]
    out = Part.Solid(shell)
    if out.Volume < 0:
        out.reverse()
    if not out.isValid() or len(out.Solids) != 1 or len(out.Faces) != len(solid.Faces):
        return None
    if abs(out.Volume - solid.Volume) > ROUGH * abs(solid.Volume):
        return None
    if any(same_face(solid, "Face%d" % (i + 1), out) is None for i in range(len(solid.Faces))):
        return None
    return out


def same_face(shape, name, other):
    """The name on `other` of the face in the same place, None when there is none."""
    face = shape.getElement(name)
    point, area = _outside(face)[0], face.Area
    vertex = Part.Vertex(point)
    for i, one in enumerate(other.Faces):
        if abs(one.Area - area) > ROUGH * area:
            continue
        box = one.BoundBox
        box.enlarge(10 * NEAR)
        if box.isInside(point) and one.distToShape(vertex)[0] < 10 * NEAR:
            return "Face%d" % (i + 1)
    return None
