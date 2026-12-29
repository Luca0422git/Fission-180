# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat faces, whatever surface OpenCASCADE gave them.

OpenCASCADE's loft makes the walls of a tapered extrude (extrude_prism.tapered), of a ruled
loft between two polygons and of other features B-spline surfaces, flat as they are. A tool
that asks "is this face a Plane?" then refuses them: Luca's tapered prism (2026-12-18), whose
walls an Asymmetric round, Offset Plane, Mirror, Draft, Measure... would not take as flat.
OpenCASCADE's own test (isPlanar, findPlane) says no to one of that prism's three walls, whose
poles lie within 1e-12 mm of one plane, so a B-spline face is judged by its poles here.

  flat(face)       True for a flat face
  plane_of(face)   its plane (a Part.Plane), or None: the face's own Plane, or a Plane made
                   for it whose Axis is the surface's own normal (so the face's orientation
                   applies to it as to a real Plane's), through the middle of the face
  surface(face)    plane_of(face) for a flat face, else face.Surface
  kind(face)       "Plane" for a flat face, else the surface's class name
  type_id(face)    "Part::GeomPlane" for a flat face, else the surface's TypeId
  near_number(...) the flat face at a point, looked for from the number it has in another step

A Plane made for a B-spline face has its own parameters: read a point's (u, v) on the face
with face.Surface.parameter, not with this plane's.
"""

FLAT = 1e-7  # mm: a face whose surface lies this near to one plane is flat
CURVED = ("Cylinder", "Cone", "Sphere", "Toroid")


def _unit(vector):
    length = vector.Length
    if length < 1e-12:
        return None
    return vector * (1.0 / length)


def _coplanar(points):
    """True when all `points` lie in one plane (within FLAT)."""
    if len(points) < 3:
        return False
    first = points[0]
    far = max(points, key=lambda p: (p - first).Length)
    along = _unit(far - first)
    if along is None:
        return False

    def off_line(p):
        d = p - first
        return (d - along * d.dot(along)).Length

    third = max(points, key=off_line)
    normal = _unit(along.cross(third - first))
    if normal is None:
        return False
    return all(abs((p - first).dot(normal)) <= FLAT for p in points)


def _plane(face, surface):
    name = surface.__class__.__name__
    if name == "Plane":
        return surface
    if name in CURVED:
        return None
    import Part

    try:
        if name in ("BSplineSurface", "BezierSurface"):
            if not _coplanar([p for row in surface.getPoles() for p in row]):
                return None
        elif not surface.isPlanar(FLAT):
            return None  # (an extruded line, an offset plane, ...: OpenCASCADE's test)
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        normal = _unit(surface.normal(u, v))
        if normal is None:
            return None
        return Part.Plane(surface.value(u, v), normal)
    except Exception:
        return None


def plane_of(face):
    """The plane a flat face lies in (a Part.Plane), or None."""
    try:
        surface = face.Surface
    except Exception:
        return None
    return _plane(face, surface)


def flat(face):
    """True for a flat face, whatever surface OpenCASCADE gave it."""
    return plane_of(face) is not None


def surface(face):
    """The face's plane for a flat face (plane_of), else its own surface."""
    own = face.Surface
    plane = _plane(face, own)
    return plane if plane is not None else own


def kind(face):
    """ "Plane" for a flat face, else the class name of its surface ("Cylinder", ...)."""
    return surface(face).__class__.__name__


def type_id(face):
    """ "Part::GeomPlane" for a flat face, else its surface's TypeId."""
    return surface(face).TypeId


def as_planes(shape):
    """`shape` (a solid) with every flat face that is not a Plane (a loft's B-spline wall)
    rebuilt on its plane, and every straight B-spline edge between flat faces (a tapered
    extrude's upright edges) rebuilt as a line between the same corners; face N stays face N.
    `shape` itself when it has no such face, None when it cannot be done. OpenCASCADE cannot
    carry a B-spline neighbour on past its edge (a loft's top drafted toward a B-spline wall)
    and refuses to push a B-spline wall in along straight B-spline edges (Press Pull on Luca's
    tapered prism, 2026-12-18), where the same part made of planes and lines goes."""
    import Part

    from . import edge_kind

    planes = {}
    for i, face in enumerate(shape.Faces):
        own = face.Surface
        if own.__class__.__name__ != "Plane":
            plane = _plane(face, own)
            if plane is not None:
                planes[i] = plane
    if not planes:
        return shape
    if shape.ShapeType != "Solid" or len(shape.Shells) != 1 or not shape.Placement.isIdentity():
        return None
    try:
        lines = []
        for edge in shape.Edges:
            if edge_kind.is_line(edge) or not edge_kind.is_straight(edge):
                continue
            ends = edge.Vertexes
            if len(ends) != 2 or not all(flat(f) for f in shape.ancestorsOfType(edge, Part.Face)):
                continue
            lines.append((edge, Part.Edge(ends[0], ends[1])))

        def line(edge):
            for old, new in lines:
                if edge.isSame(old):
                    return new
            return edge

        faces = []
        for i, face in enumerate(shape.Faces):
            touched = any(e.isSame(old) for e in face.Edges for old, _new in lines)
            if i not in planes and not touched:
                faces.append(face)
                continue
            outer = face.OuterWire
            wires = [outer] + [w for w in face.Wires if not w.isSame(outer)]
            wires = [Part.Wire([line(e) for e in w.OrderedEdges]) for w in wires]
            surface = planes.get(i) or face.Surface
            new = Part.Face(surface, wires[0]) if len(wires) == 1 else Part.Face(surface, wires)
            u0, u1, v0, v1 = face.ParameterRange
            was = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            u0, u1, v0, v1 = new.ParameterRange
            if new.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(was) < 0:
                new.reverse()
            faces.append(new)
        out = Part.Solid(Part.Shell(faces))
    except Exception:
        return None
    if out.isNull() or not out.isValid() or len(out.Faces) != len(shape.Faces):
        return None
    if abs(out.Volume - shape.Volume) > 1e-6 * max(1.0, abs(shape.Volume)):
        return None
    for a, b in zip(shape.Faces, out.Faces):  # (face N stays face N: callers name faces so)
        if (a.CenterOfMass - b.CenterOfMass).Length > 1e-6:
            return None
    return out


NEAR = 24  # so many numbers on either side: a step before has a few faces less, or other ones in between
EDGE = 1e-4  # mm: what hole.base_face_at counts as on a face


def near_number(shape, name, point, normal):
    """"FaceN" of `shape`: the flat face that holds `point` and looks along `normal`, looked for from the number in
    `name` outwards: the one hole.base_face_at finds. None says nothing: not near that number, or not beyond doubt (at
    an edge of the face, the rim of a hole in it too, a neighbour holds the point as well): search then. Asking all
    faces of every step before took 0.7 s of the first Create Sketch in a big design."""
    try:
        return _near_number(shape, int(name[4:]), point, normal)
    except Exception:
        return None


def _near_number(shape, start, point, normal):
    import Part

    count, vertex = shape.countElement("Face"), Part.Vertex(point)
    for away in range(NEAR + 1):
        for number in sorted({start - away, start + away}):
            if not 1 <= number <= count:
                continue
            face = shape.getElement("Face%d" % number)
            plane = plane_of(face)
            if plane is None or abs((point - plane.Position).dot(plane.Axis)) > FLAT:
                continue
            if abs(plane.Axis.dot(normal)) < 1.0 - 1e-9 or face.distToShape(vertex)[0] > FLAT:
                continue
            u, v = face.Surface.parameter(point)
            if face.normalAt(u, v).dot(normal) < 1.0 - 1e-9:
                continue
            inside = Part.Compound(face.Wires).distToShape(vertex)[0] > EDGE
            return "Face%d" % number if inside else None
    return None
