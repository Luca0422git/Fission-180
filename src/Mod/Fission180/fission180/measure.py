# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Measure, the maths: what one picked thing measures (length, area, volume,
position...) and what two picked things measure together (minimum distance, angle, the X / Y /
Z parts of the distance). No Qt code; measure_ui.py shows it and the unit tests call it.

Everything is in global coordinates and millimetres (and degrees); fmt() turns a value into
the text Fusion shows in the design's units with the chosen precision.

Picks:
  point   a corner, a sketch point, a construction / origin point, a snap point
  edge    an edge or sketch curve (length; radius / diameter when round)
  face    a face (area; radius / diameter when round)
  body    a whole body (volume, area; a surface body: its area)
  mesh    a whole mesh body (volume, area; measure_mesh.py). A click on a mesh takes a corner
  plane   a construction / origin plane (endless)
  axis    a construction / origin axis (endless)
"""
import math

from . import edge_kind, flat_faces, seam_edges
from .i18n import tr

try:
    import FreeCAD as App

    V = App.Vector
except ImportError:  # unit tests of the formatting run without FreeCAD
    App = V = None

PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
LINE_TYPES = ("App::Line", "PartDesign::Line", "Part::DatumLine")
POINT_TYPES = ("App::Point", "PartDesign::Point", "Part::DatumPoint")

# Fusion's design units -> millimetres per unit
UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
PRECISIONS = ["0", "0.1", "0.12", "0.123", "0.1234", "0.12345", "0.123456", "0.1234567"]
DEFAULT_PRECISION = 3
PARALLEL = 1e-9  # the sine of the angle below which two directions are the same


class MeasureError(ValueError):
    pass


class Entity:
    """One pick. kind: point / edge / face / body / plane / axis. shape: a Part shape in
    global coordinates (None for endless planes and axes, which keep origin + direction)."""

    def __init__(self, kind, obj=None, sub="", shape=None, point=None, direction=None, label=""):
        self.kind = kind
        self.obj = obj
        self.sub = sub
        self.shape = shape
        self.point = point  # a point's position, a plane's / axis' origin
        self.direction = direction  # a plane's normal, an axis' direction
        self.label = label

    def key(self):
        if self.obj is None:
            return ("snap", round(self.point.x, 9), round(self.point.y, 9), round(self.point.z, 9))
        return (self.obj.Name, self.sub)


# -- turning a pick into an entity ---------------------------------------------------------------
def _parent_placement(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    if parent is None:
        return App.Placement()
    try:
        return parent.getGlobalPlacement()
    except Exception:
        return App.Placement()


def global_element(obj, sub):
    try:
        item = obj.Shape.getElement(sub).copy()
    except Exception:
        raise MeasureError(tr("{body} {element} is no longer there.", body=obj.Label, element=sub))
    place = _parent_placement(obj)
    if not place.isIdentity():
        item.transformShape(place.toMatrix())
    return item


def global_shape(obj):
    shape = obj.Shape.copy()
    place = _parent_placement(obj)
    if not place.isIdentity():
        shape.transformShape(place.toMatrix())
    return shape


def body_of(obj):
    """The body a pick belongs to (the body itself for a body)."""
    if obj is None:
        return None
    if obj.TypeId == "PartDesign::Body":
        return obj
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    return None


def entity(obj, sub="", point=None, whole_body=False):
    """The Entity for a pick (object, element name, picked point). whole_body: the body the
    pick belongs to (Selection Filter: Body)."""
    sub = (sub or "").split(".")[-1]
    if whole_body:
        if is_mesh(obj):
            return _mesh_entity(obj)
        body = body_of(obj)
        target = body if body is not None else obj
        # (a body's Shape carries the body's own placement, never its component's: two bodies
        # 100 mm apart in moved components read 0 mm)
        shape = global_shape(target)
        if shape.isNull() or not shape.Faces:
            raise MeasureError(tr("{body} has no solid or surface to measure.", body=target.Label))
        return Entity("body", target, "", shape=shape, label=target.Label)
    if is_mesh(obj):
        return _mesh_corner(obj, sub, point)
    if obj.TypeId in PLANE_TYPES:
        gp = obj.getGlobalPlacement()
        return Entity(
            "plane",
            obj,
            "",
            point=gp.Base,
            direction=gp.Rotation.multVec(V(0, 0, 1)),
            label=_name(obj),
        )
    if obj.TypeId in LINE_TYPES:
        gp = obj.getGlobalPlacement()
        local = V(1, 0, 0) if obj.TypeId == "App::Line" else V(0, 0, 1)
        return Entity(
            "axis", obj, "", point=gp.Base, direction=gp.Rotation.multVec(local), label=_name(obj)
        )
    if obj.TypeId in POINT_TYPES:
        gp = obj.getGlobalPlacement()
        return Entity("point", obj, "", point=gp.Base, label=_name(obj))
    if obj.TypeId == "PartDesign::Body" and not sub:
        return entity(obj, "", point, whole_body=True)
    if sub.startswith("Vertex"):
        item = global_element(obj, sub)
        return Entity("point", obj, sub, shape=item, point=item.Point, label=_label(obj, "point"))
    if sub.startswith("Edge"):
        item = global_element(obj, sub)
        return Entity("edge", obj, sub, shape=item, label=_label(obj, "edge"))
    if sub.startswith("Face"):
        item = global_element(obj, sub)
        return Entity("face", obj, sub, shape=item, point=point, label=_label(obj, "face"))
    if not sub:
        try:
            shape = global_shape(obj)
        except Exception:
            shape = None
        if shape is not None and not shape.isNull() and shape.Solids:
            return Entity("body", obj, "", shape=shape, label=obj.Label)
    raise MeasureError(tr("{obj} cannot be measured.", obj=obj.Label))


def is_mesh(obj):
    try:
        return obj.isDerivedFrom("Mesh::Feature")
    except Exception:
        return False


def _placed_mesh(obj):
    """(corners, faces) of a mesh body where it stands."""
    from . import insert, measure_mesh, mesh

    return measure_mesh.placed(insert.kernel_copy(obj), mesh.global_placement(obj))


def _mesh_entity(obj):
    corners, faces = _placed_mesh(obj)
    if not len(faces):
        raise MeasureError(tr("{obj} has no faces to measure.", obj=obj.Label))
    e = Entity("mesh", obj, "", label=obj.Label)
    e.triangles = corners[faces]
    e.closed = bool(obj.Mesh.isSolid())
    return e


def _mesh_corner(obj, sub, point):
    """The corner of a mesh nearest the click (or the one a pick named before: "Corner7")."""
    from . import measure_mesh

    points, _faces = _placed_mesh(obj)
    if sub.startswith("Corner"):
        number = int(sub[6:])
        if number >= len(points):
            raise MeasureError(tr("That corner of {obj} is no longer there.", obj=obj.Label))
        at = points[number]
    elif point is None or not len(points):
        raise MeasureError(tr("Click a corner of {obj}, or use the Body filter.", obj=obj.Label))
    else:
        number, at = measure_mesh.nearest_corner(points, point)
    return Entity(
        "point", obj, "Corner%d" % number, point=V(*[float(c) for c in at]), label=tr("{obj} mesh corner", obj=obj.Label)
    )


def component_of(obj):
    """The component (App::Part) a pick lies in: the nearest one holding it, or None at the
    design's root."""
    from . import components

    if obj is None:
        return None
    return components.component_of(obj)


def component_entity(component):
    """The Entity of a whole component (Selection Filter: Component): every solid of its
    bodies (and of the components inside it) where it shows in the design."""
    import Part

    from . import bodies, components

    solids = []  # (and the surfaces of surface bodies)
    for body in components.bodies_in(component.Document, component, recursive=True):
        if not bodies.alive(body) or not bodies.is_shown(body):
            continue
        try:
            shape = bodies.global_shape(body)
        except Exception:
            continue
        if shape is not None and not shape.isNull():
            solids += list(shape.Solids) or list(shape.Shells) or list(shape.Faces)
    if not solids:
        raise MeasureError(tr("{component} has no body to measure.", component=components.label_of(component)))
    shape = Part.Compound(solids) if len(solids) > 1 else solids[0]
    return Entity("component", component, "", shape=shape, label=components.label_of(component))


def sketch_entity(sketch, name, point=None):
    """The Entity for a pick in a sketch that is open for editing. The sketch editor names
    its picks after the sketch's own lists, not after its shape: "Edge2" is the second curve
    (construction lines count, the shape leaves them out), "Vertex3" the third sketch point,
    "RootPoint" / "H_Axis" / "V_Axis" the sketch's origin and axes, "ExternalEdge1" the
    first projected curve."""
    name = (name or "").split(".")[-1]
    place = sketch.getGlobalPlacement()
    label = (
        tr("{sketch} point", sketch=sketch.Label)
        if "Vertex" in name or name == "RootPoint"
        else tr("{sketch} curve", sketch=sketch.Label)
    )
    try:
        if name == "RootPoint":
            return Entity("point", sketch, name, point=place.Base, label=tr("{sketch} origin", sketch=sketch.Label))
        if name in ("H_Axis", "V_Axis"):
            local = V(1, 0, 0) if name == "H_Axis" else V(0, 1, 0)
            return Entity(
                "axis",
                sketch,
                name,
                point=place.Base,
                direction=place.Rotation.multVec(local),
                label=tr("{sketch} horizontal axis", sketch=sketch.Label)
                if name == "H_Axis"
                else tr("{sketch} vertical axis", sketch=sketch.Label),
            )
        if name.startswith("Vertex"):
            geo, pos = sketch.getGeoVertexIndex(int(name[6:]) - 1)
            if geo < -1999:
                raise MeasureError(tr("That sketch point is no longer there."))
            p = place.multVec(sketch.getPoint(geo, pos))
            return Entity("point", sketch, name, shape=None, point=p, label=label)
        if name.startswith("ExternalEdge"):
            curve = list(sketch.ExternalGeo)[int(name[12:]) + 1]
        elif name.startswith("Edge"):
            curve = list(sketch.Geometry)[int(name[4:]) - 1]
        else:
            raise MeasureError(tr("{name} cannot be measured.", name=name))
        shape = curve.toShape()
        shape.transformShape(place.toMatrix())
        return Entity("edge", sketch, name, shape=shape, label=label)
    except MeasureError:
        raise
    except Exception:
        raise MeasureError(tr("That sketch element is no longer there."))


def snap_entity(point, label=tr("Point")):
    return Entity("point", None, "", point=V(point), label=label)


def _name(obj):
    role = getattr(obj, "Role", "") or ""
    names = {
        "X_Axis": tr("X axis"),
        "Y_Axis": tr("Y axis"),
        "Z_Axis": tr("Z axis"),
        "XY_Plane": tr("XY plane"),
        "XZ_Plane": tr("XZ plane"),
        "YZ_Plane": tr("YZ plane"),
        "Origin": tr("Origin"),
    }
    return names.get(role, obj.Label)


def _label(obj, word):
    body = body_of(obj)
    owner = body.Label if body is not None and obj.TypeId != "Sketcher::SketchObject" else obj.Label
    if obj.TypeId == "Sketcher::SketchObject":
        if word == "point":
            return tr("{sketch} sketch point", sketch=owner)
        return tr("{sketch} sketch curve", sketch=owner)
    if word == "point":
        return tr("{body} point", body=owner)
    return tr("{body} edge", body=owner) if word == "edge" else tr("{body} face", body=owner)


# -- what one entity measures ---------------------------------------------------------------------
def _round_kind(shape, kind):
    if kind == "edge":  # (edge_kind: a degenerated edge or one with no curve FreeCAD can name)
        return edge_kind.is_circle(shape)
    if kind == "face":
        try:
            return type(shape.Surface).__name__ in ("Cylinder",)
        except Exception:  # ("undefined surface type")
            return False
    return False


def properties(e):
    """[(name, value, quantity)] that one entity shows. quantity: length / area / volume /
    angle / coordinate."""
    rows = []
    if e.kind == "point":
        p = e.point
        rows += [("X", p.x, "coordinate"), ("Y", p.y, "coordinate"), ("Z", p.z, "coordinate")]
    elif e.kind == "edge":
        rows.append((tr("Length"), e.shape.Length, "length"))
        if _round_kind(e.shape, "edge"):
            r = e.shape.Curve.Radius
            rows += [(tr("Radius"), r, "length"), (tr("Diameter"), 2 * r, "length")]
    elif e.kind == "face":
        rows.append((tr("Area"), _exact_area(e.shape), "area"))
        rows += _round_face_rows(e.shape)
        around = perimeter(e.shape)
        if around > 1e-9:  # (a whole sphere has no boundary: no "Loop Length 0")
            rows.append((tr("Loop Length"), around, "length"))  # (Autodesk's name for it)
    elif e.kind in ("body", "component"):
        if e.shape.Solids:
            rows.append((tr("Volume"), _exact_volume(e.shape), "volume"))
        rows.append((tr("Area"), _exact_area(e.shape), "area"))
    elif e.kind == "mesh":
        from . import measure_mesh

        if e.closed:  # (an open mesh holds no volume)
            rows.append((tr("Volume"), measure_mesh.volume(e.triangles), "volume"))
        rows.append((tr("Area"), measure_mesh.area(e.triangles), "area"))
    elif e.kind == "plane":
        p = e.point
        rows += [("X", p.x, "coordinate"), ("Y", p.y, "coordinate"), ("Z", p.z, "coordinate")]
    elif e.kind == "axis":
        p = e.point
        rows += [("X", p.x, "coordinate"), ("Y", p.y, "coordinate"), ("Z", p.z, "coordinate")]
    return rows


def _surface_name(face):
    try:
        return type(face.Surface).__name__
    except Exception:  # ("undefined surface type")
        return ""


def _round_face_rows(face):
    """What Fusion's Measure shows of a round face besides its area: a cylinder's and a
    sphere's radius and diameter; a cone's half angle and the radius at each of its ends
    (at its point the cone has none). [] for other faces."""
    kind = _surface_name(face)
    if kind in ("Cylinder", "Sphere"):
        r = face.Surface.Radius
        return [(tr("Radius"), r, "length"), (tr("Diameter"), 2 * r, "length")]
    if kind != "Cone":
        return []
    rows = [(tr("Half Angle"), math.degrees(abs(face.Surface.SemiAngle)), "angle")]
    radii = []
    for edge in face.Edges:
        if edge_kind.is_circle(edge):
            r = edge.Curve.Radius
            if all(abs(r - other) > 1e-9 for other in radii):
                radii.append(r)
    radii.sort()
    if len(radii) == 1:
        rows.append((tr("End Radius"), radii[0], "length"))
    elif len(radii) >= 2:
        rows += [
            (tr("Small End Radius"), radii[0], "length"),
            (tr("Large End Radius"), radii[-1], "length"),
        ]
    return rows


def perimeter(face):
    """Length of a face's boundary: every edge of its outer wire except a seam (the line
    where a cylinder's or cone's surface closes on itself is no boundary: a round side of
    radius 5 and height 10 has the perimeter of its two circles, 62.832, not 72.832)."""
    total = 0.0
    seen = []
    for edge in face.OuterWire.Edges:
        if seam_edges.is_seam(edge, face):
            continue
        if any(edge.isSame(other) for other in seen):
            continue
        seen.append(edge)
        total += edge.Length
    return total


# -- what two entities measure together ----------------------------------------------------------
def _direction(e):
    """('line', d) or ('plane', n) of an entity with a direction, else None."""
    if e.kind == "axis":
        return ("line", e.direction)
    if e.kind == "plane":
        return ("plane", e.direction)
    if e.kind == "edge" and edge_kind.is_straight(e.shape):  # (B-spline lines too)
        a = e.shape.valueAt(e.shape.FirstParameter)
        b = e.shape.valueAt(e.shape.LastParameter)
        return ("line", b - a)
    if e.kind == "face" and flat_faces.flat(e.shape):  # (B-spline walls too)
        u0, u1, v0, v1 = e.shape.ParameterRange
        return ("plane", e.shape.normalAt((u0 + u1) / 2, (v0 + v1) / 2))
    if e.kind == "face" and type(e.shape.Surface).__name__ in ("Cylinder", "Cone"):
        return ("line", e.shape.Surface.Axis)
    return None


def _acute(a, b):
    a, b = V(a), V(b)
    if a.Length < 1e-12 or b.Length < 1e-12:
        return None
    a.normalize()
    b.normalize()
    c = max(-1.0, min(1.0, abs(a.dot(b))))
    return math.degrees(math.acos(c))


def angle(e1, e2):
    """Angle between two entities that have a direction (lines, flat faces, planes, round
    faces' axes), 0..90 degrees; None when one of them has none."""
    d1, d2 = _direction(e1), _direction(e2)
    if d1 is None or d2 is None:
        return None
    a = _acute(d1[1], d2[1])
    if a is None:
        return None
    if d1[0] == d2[0]:
        return a
    return 90.0 - a  # a line against a plane: measured from the plane


def _proxy(e, other_box):
    """A finite shape for an endless plane or axis, big enough around `other_box`."""
    import Part

    reach = 1000.0
    if other_box is not None:
        reach = max(reach, 4 * other_box.DiagonalLength + (other_box.Center - e.point).Length)
    if e.kind == "plane":
        n = V(e.direction)
        n.normalize()
        x = V(1, 0, 0) if abs(n.x) < 0.9 else V(0, 1, 0)
        x = n.cross(x)
        x.normalize()
        y = n.cross(x)
        corner = e.point - x * reach - y * reach
        return Part.makePlane(2 * reach, 2 * reach, corner, n, x)
    d = V(e.direction)
    d.normalize()
    return Part.LineSegment(e.point - d * reach, e.point + d * reach).toShape()


def _shape(e, other):
    if e.shape is not None:
        return e.shape
    if e.kind in ("plane", "axis"):
        other_box = None
        if other is not None:
            if other.shape is not None:
                other_box = other.shape.BoundBox
            elif other.point is not None:
                import FreeCAD as A

                other_box = A.BoundBox(other.point, other.point)
        return _proxy(e, other_box)
    import Part

    return Part.Vertex(e.point)


def _endless(e1, e2):
    """(distance, (p1, p2)) between two endless things (planes, axes), worked out from their
    positions and directions; None when one of them is not endless. Never from finite
    stand-ins: two planes 100 mm apart and half a degree out of parallel meet 11 m away,
    past any stand-in, and the distance read 91 mm instead of 0."""
    if e1.kind not in ("plane", "axis") or e2.kind not in ("plane", "axis"):
        return None
    p1, p2 = V(e1.point), V(e2.point)
    d1, d2 = V(e1.direction), V(e2.direction)
    d1.normalize()
    d2.normalize()
    if e1.kind == "plane" and e2.kind == "plane":
        across = d1.cross(d2)
        if across.Length <= PARALLEL:
            gap = (p2 - p1).dot(d1)
            return abs(gap), (p1, p1 + d1 * gap)
        # the point of the line they meet in that is nearest to the first plane's origin
        down = across.cross(d1)  # in the first plane, towards the second
        met = p1 + down * ((p2 - p1).dot(d2) / down.dot(d2))
        return 0.0, (met, V(met))
    if e1.kind == "axis" and e2.kind == "axis":
        across = d1.cross(d2)
        if across.Length <= PARALLEL:
            on2 = p2 + d2 * (p1 - p2).dot(d2)
            return (on2 - p1).Length, (p1, on2)
        k = across.dot(across)
        on1 = p1 + d1 * ((p2 - p1).cross(d2).dot(across) / k)
        on2 = p2 + d2 * ((p2 - p1).cross(d1).dot(across) / k)
        gap = (on2 - on1).Length
        return (0.0, (on1, V(on1))) if gap < 1e-9 else (gap, (on1, on2))
    if e1.kind == "axis":
        gap, (on2, on1) = _endless(e2, e1)
        return gap, (on1, on2)
    lean = d1.dot(d2)  # a plane and an axis
    if abs(lean) <= PARALLEL:
        gap = (p2 - p1).dot(d1)
        return abs(gap), (p2 - d1 * gap, p2)
    met = p2 + d2 * ((p1 - p2).dot(d1) / lean)
    return 0.0, (met, V(met))


# -- cones ---------------------------------------------------------------------------------------
# OpenCASCADE's distToShape misses the nearest points of a cone's side now and then (about one
# pose in fifty of a cone that runs to a point, up to 3 % too far: it answers with a corner or
# the rim instead). Each cone's side is tried again: a grid of points on it against points of the
# other shape, and from the nearest pairs back and forth between the two (the nearest point on
# the other shape, the nearest on this one...), which only ever gets shorter.
# The same for a free-form face against a curve (an ellipse, a circle, a spline): about one pair in
# sixty read up to 0.6 mm too long (2026-12-22).
MAX_CONES = 24
MAX_POINTS = 3000


FREE_FORM = ("BSplineSurface", "BezierSurface", "SurfaceOfRevolution", "SurfaceOfExtrusion")


def _cone_faces(shape):
    return [f for f in shape.Faces if _surface_name(f) == "Cone"]


def _faces_to_search(shape, other):
    """The faces of `shape` whose distance to `other` is looked for again."""
    found = _cone_faces(shape)
    if not other.Faces and any(not edge_kind.is_straight(e) for e in other.Edges):
        found += [
            f for f in shape.Faces if _surface_name(f) in FREE_FORM and not flat_faces.flat(f)
        ]
    return found


def _grid(face, around=24, along=8):
    u0, u1, v0, v1 = face.ParameterRange
    found = []
    for i in range(around + 1):
        for j in range(along + 1):
            u, v = u0 + (u1 - u0) * i / around, v0 + (v1 - v0) * j / along
            if face.isPartOfDomain(u, v):
                found.append(face.valueAt(u, v))
    return found


def _points_of(shape):
    """Points spread over a shape, to start from (never the answer itself)."""
    if not shape.Faces:
        found = [v.Point for v in shape.Vertexes]
        for edge in shape.Edges:
            if not edge.Degenerated and edge.Length > 1e-9:
                found += list(edge.discretize(33))
    else:
        found = []
        for face in shape.Faces:
            flat = flat_faces.flat(face)
            found += _grid(face, 6, 6) if flat else _grid(face, 16, 8)
            for edge in face.Edges:
                if not edge.Degenerated and edge.Length > 1e-9:
                    found += list(edge.discretize(9))
    step = len(found) // MAX_POINTS + 1
    return found[::step]


def _walk(face, other, start, steps=400):
    """(distance, (on the face, on the other)) going back and forth from a point of the
    other shape until it gets no shorter."""
    import Part

    at, best, pair = start, None, None
    for _ in range(steps):
        _d, near, _i = face.distToShape(Part.Vertex(at))
        here = V(near[0][0])
        dist, near, _i = other.distToShape(Part.Vertex(here))
        at = V(near[0][0])
        if best is not None and dist > best - 1e-11:
            break
        best, pair = dist, (here, at)
    return best, pair


def _nearer(s1, s2, dist, pts):
    """(dist, pts) of distToShape, or a shorter one found on a cone's side or a free-form face."""
    for face_side, other, swap in ((s1, s2, False), (s2, s1, True)):
        cones = _faces_to_search(face_side, other)
        if not cones or len(cones) > MAX_CONES:
            continue
        spread = _points_of(other)
        for cone in cones:
            pairs = []
            for p in _grid(cone):
                q = min(spread, key=lambda x: (x - p).dot(x - p), default=None)
                if q is not None:
                    pairs.append(((q - p).Length, q))
            pairs.sort(key=lambda x: x[0])
            for _rough, start in pairs[:3]:
                found, pair = _walk(cone, other, start)
                if found is not None and found < dist - 1e-7:
                    dist = found
                    pts = (pair[1], pair[0]) if swap else pair
    return dist, pts


def _to_mesh(e1, e2):
    """(distance, (p1, p2)) when one of the two is a whole mesh, else None."""
    from . import measure_mesh

    if "mesh" not in (e1.kind, e2.kind):
        return None
    try:
        if e1.kind == e2.kind:
            dist, pts = measure_mesh.between(e1.triangles, e2.triangles)
            # (which mesh a point is on: the one it lies nearer to)
            if _off(e1, pts[0]) > _off(e2, pts[0]) + 1e-9:
                pts = (pts[1], pts[0])
            for holder, inner in ((e1, e2), (e2, e1)):  # (one inside the other: 0, as bodies)
                corner = inner.triangles[0, 0]
                if dist > 0 and holder.closed and measure_mesh.holds(holder.triangles, corner):
                    dist, pts = 0.0, (corner, corner)
            return dist, (V(*map(float, pts[0])), V(*map(float, pts[1])))
        whole, other = (e1, e2) if e1.kind == "mesh" else (e2, e1)
        if other.kind == "plane":
            dist, pts = measure_mesh.to_plane(whole.triangles, other.point, other.direction)
        else:
            around = App.BoundBox()
            for p in whole.triangles.reshape(-1, 3)[:: max(1, len(whole.triangles) // 500)]:
                around.add(V(*[float(c) for c in p]))
            shape = _proxy(other, around) if other.kind == "axis" else _shape(other, None)
            dist, pts = measure_mesh.distance(whole.triangles, shape)
            if dist > 0 and whole.closed and measure_mesh.holds(whole.triangles, pts[1]):
                dist, pts = 0.0, (pts[1], pts[1])  # (inside the mesh)
    except measure_mesh.TooMany as exc:
        raise MeasureError(str(exc))
    except Exception as exc:
        raise MeasureError(tr("Could not measure between these: {error}", error=str(exc)))
    pts = (V(pts[0]), V(pts[1]))
    return dist, pts if whole is e1 else (pts[1], pts[0])


def _off(e, point):
    import Part

    from . import measure_mesh

    return measure_mesh.distance(e.triangles, Part.Vertex(V(point)))[0]


# distToShape is wrong for other faces too, far more rarely: a spline beside a flat ring (a face
# with a hole) read 1.404 mm for 0.105, a cylinder beside one 0.001 mm too much (2 of 3200 random
# pairs). So every pair of a face or an edge, and of small bodies, is looked at once more from the
# places where points spread over the two lie nearest to each other.
MAX_FACES = 40
STARTS = 4


def _looked_again(s1, s2, dist, pts):
    """(dist, pts), or a shorter distance found from the nearest of points spread over both."""
    import numpy as np

    if len(s1.Faces) > MAX_FACES or len(s2.Faces) > MAX_FACES:
        return dist, pts
    if all(_plain(s) for s in (s1, s2)):
        return dist, pts
    a, b = _points_of(s1), _points_of(s2)
    if len(a) < 2 and len(b) < 2:
        return dist, pts
    pa, pb = np.array([tuple(p) for p in a]), np.array([tuple(p) for p in b])
    gaps = np.empty(len(pa))
    near = np.empty(len(pa), dtype=int)
    for k in range(0, len(pa), 500):
        d = ((pa[k : k + 500, None, :] - pb[None, :, :]) ** 2).sum(axis=2)
        near[k : k + 500] = d.argmin(axis=1)
        gaps[k : k + 500] = np.sqrt(d.min(axis=1))
    starts = []
    for k in np.argsort(gaps):
        at = b[near[k]]
        if all((at - other).Length > 0.05 * (gaps[k] + dist) for other in starts):
            starts.append(at)
        if len(starts) >= STARTS:
            break
    for start in starts:
        found, pair = _walk(s1, s2, start, 60)
        if found is not None and found < dist - 1e-7:
            dist, pts = _walk(s1, s2, pair[1])
            if dist > found:
                dist, pts = found, pair
    return dist, pts


def _plain(shape):
    """Points, straight edges and flat faces with straight edges: distToShape is right."""
    return all(edge_kind.is_straight(e) for e in shape.Edges) and all(
        flat_faces.flat(f) for f in shape.Faces
    )


def _near_parts(s1, s2):
    """The two shapes, or of each only the faces that can hold the nearest places: those whose triangles lie about
    as near to the other shape as any. The answer is the same; between two whole bodies the kernel looks at every
    face of both (many seconds, with the window standing still as soon as both were selected, 2026-12-28; and
    longer still where only the boxes of their faces were asked, 2026-12-29)."""
    from . import body_gap, contact_mesh

    try:
        if len(s1.Faces) * len(s2.Faces) < MANY_PAIRS:
            return s1, s2
        one, other = contact_mesh.Net.read(s1), contact_mesh.Net.read(s2)
        faces = s1.Faces, s2.Faces
        if any(len(set(net.faces.tolist())) != len(own) for net, own in zip((one, other), faces)):
            return s1, s2  # (a face without triangles: nothing is known of it)
        near, mine, theirs = contact_mesh.nearest_faces(one, other)
        if near > 0.0 and (s1.Solids or s2.Solids):
            if near < SURELY and body_gap._one_in_the_other(body_gap.Measured(s1), body_gap.Measured(s2)):
                return s1, s2
            if near >= SURELY and (_in_it(one, s1, s2) or _in_it(other, s2, s1)):
                return s1, s2
        return body_gap._together([faces[0][i] for i in mine]), body_gap._together([faces[1][k] for k in theirs])
    except Exception:
        return s1, s2


def _in_it(net, shape, other):
    """Whether a piece of `other` lies in a solid of `shape` (`net`), their skins well apart."""
    import numpy as np

    if not shape.Solids:
        return False
    return any(
        net.holds(np.array(tuple(piece.Vertexes[0].Point)))
        for piece in other.Solids or [other]
        if piece.Vertexes
    )


MANY_PAIRS = 60  # (faces of one x faces of the other) from which _near_parts pays
SURELY = 0.2  # mm between the triangles of two bodies: then their skins do not touch


def relation(e1, e2):
    """{"distance", "angle" (or None), "dx", "dy", "dz", "points": (p1, p2)} for two
    entities: the minimum distance between them and where it is."""
    endless = _endless(e1, e2) or _to_mesh(e1, e2)
    if endless is not None:
        dist, pts = endless
    else:
        s1, s2 = _near_parts(_shape(e1, e2), _shape(e2, e1))
        try:
            dist, pairs, _info = s1.distToShape(s2)
        except Exception as exc:
            raise MeasureError(tr("Could not measure between these: {error}", error=str(exc)))
        if not pairs:
            raise MeasureError(tr("Could not measure between these."))
        pts = (V(pairs[0][0]), V(pairs[0][1]))
        if dist > 1e-7:
            dist, pts = _nearer(s1, s2, dist, pts)
            dist, pts = _looked_again(s1, s2, dist, pts)
    delta = pts[1] - pts[0]
    return {
        "distance": float(dist),
        "angle": angle(e1, e2),
        "dx": abs(delta.x),
        "dy": abs(delta.y),
        "dz": abs(delta.z),
        "points": pts,
    }


def centre(e):
    """The middle of a round pick: a circle's or arc's, a ball's; None for others."""
    try:
        if e.kind == "edge" and edge_kind.is_circle(e.shape):
            return V(e.shape.Curve.Center)
        if e.kind == "face" and _surface_name(e.shape) == "Sphere":
            return V(e.shape.Surface.Center)
    except Exception:
        pass
    return None


def _turned_about(e):
    """(a point, the direction) of a cylinder's side's or a circle's axis, else None."""
    try:
        if e.kind == "face" and _surface_name(e.shape) == "Cylinder":
            return V(e.shape.Surface.Center), V(e.shape.Surface.Axis)
        if e.kind == "edge" and edge_kind.is_circle(e.shape):
            return V(e.shape.Curve.Center), V(e.shape.Curve.Axis)
    except Exception:
        pass
    return None


def between_centres(e1, e2):
    """[(name, value, quantity)]: how far the middles of two round picks lie apart (two holes'
    edges, a ball and a point...), or the axes of two parallel holes. The shortest distance
    is that of their rims."""
    c1, c2 = centre(e1), centre(e2)
    if c1 is None and c2 is None:
        a1, a2 = _turned_about(e1), _turned_about(e2)
    else:
        if c1 is None and e1.kind == "point":
            c1 = e1.point
        if c2 is None and e2.kind == "point":
            c2 = e2.point
        if c1 is not None and c2 is not None:
            return [(tr("Center to Center"), (c2 - c1).Length, "length")]
        a1, a2 = _turned_about(e1), _turned_about(e2)
    if a1 is None or a2 is None:
        return []
    d = V(a1[1])
    d.normalize()
    if d.cross(V(a2[1])).Length > 1e-7 * a2[1].Length:
        return []
    return [(tr("Axis to Axis"), (a2[0] - a1[0]).cross(d).Length, "length")]


def results(e1, e2):
    """[(name, value, quantity)] of two entities measured together."""
    r = relation(e1, e2)
    rows = [(tr("Distance"), r["distance"], "length")] + between_centres(e1, e2)
    if r["angle"] is not None:
        rows.append((tr("Angle"), r["angle"], "angle"))
    rows += [
        (tr("Delta X"), r["dx"], "length"),
        (tr("Delta Y"), r["dy"], "length"),
        (tr("Delta Z"), r["dz"], "length"),
    ]
    return rows, r


# -- snap points --------------------------------------------------------------------------------
def snap_points(e):
    """Points a person can snap to on an edge or a face: its ends, middle, the centre of a
    circle or arc, the centre of a flat face, the centres of a face's round edges."""
    found = []
    if e is None or e.shape is None:
        return found
    if e.kind == "edge":
        edge = e.shape
        found.append(("Start", edge.valueAt(edge.FirstParameter)))
        found.append(("End", edge.valueAt(edge.LastParameter)))
        try:
            middle = edge.valueAt(edge.getParameterByLength(edge.Length / 2.0))
        except Exception:
            middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        found.append(("Middle", middle))
        if edge_kind.is_circle(edge):
            found.append(("Centre", V(edge.Curve.Center)))
    elif e.kind == "face":
        face = e.shape
        try:
            if flat_faces.flat(face):
                found.append(("Centre", face.CenterOfMass))
        except Exception:  # ("undefined surface type")
            pass
        for edge in face.Edges:  # (a sphere's or a dome's face has a degenerated pole edge)
            if edge_kind.is_circle(edge):
                found.append(("Centre", V(edge.Curve.Center)))
    unique = []
    for name, p in found:
        if all((p - q).Length > 1e-7 for _n, q in unique):
            unique.append((name, p))
    return unique


# -- text ----------------------------------------------------------------------------------------
_POWER = {"length": 1, "coordinate": 1, "area": 2, "volume": 3}
_SUFFIX = {"area": "^2", "volume": "^3"}


def fmt(value, quantity, decimals=DEFAULT_PRECISION, unit="mm"):
    """Fusion-style text of a measured value in the design's unit."""
    decimals = max(0, min(8, int(decimals)))
    if quantity == "angle":
        return "%.*f deg" % (decimals, value)
    factor = UNIT_MM.get(unit, 1.0) ** _POWER.get(quantity, 1)
    text = "%.*f" % (decimals, value / factor)
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return "%s %s%s" % (text, unit, _SUFFIX.get(quantity, ""))


def _exact_volume(shape):
    """The volume, exact for free-form solids (mass_exact: OpenCASCADE's default measuring was
    1e-4 to 3e-4 off on a spline wall, Luca's NREAL benchmark)."""
    from . import mass_exact

    try:
        if shape.Solids:
            return mass_exact.volume(shape)
    except Exception:
        pass
    return shape.Volume


def _exact_area(shape):
    from . import mass_exact

    return mass_exact.area(shape)
