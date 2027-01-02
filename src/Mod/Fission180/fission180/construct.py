# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's CONSTRUCT menu: construction planes, axes and points. No Qt code (the dialog is
construct_ui.py; the golden-model builder calls this module too).

Every entry makes a PartDesign datum (PartDesign::Plane / Line / Point) in a body, so it is
listed in the browser's Construction folder and in the timeline, and Create Sketch,
Extrude, Revolve, Mirror and the patterns take it like an origin plane or axis.

How each one is attached:
  Offset Plane (geometry of its own body): FreeCAD's FlatFace on the face or plane, the
    distance in AttachmentOffset (a formula goes on that offset as an expression). With
    Fusion's Extent "To Object" (a second pick, a corner or a point) the plane goes through
    that point and follows it (the helper below).
  Everything else (and an Offset Plane on another body's face): FreeCAD's attacher has no
    mode for a midplane, a plane at an angle about an edge, a point where three planes
    meet..., and its edge modes print warnings for straight edges. A hidden helper
    (ConstructionFrame, a Part2DObjectPython just before the datum in the same body,
    Fission180Timeline = False) links the picked geometry, works the frame out every
    recompute and the datum is attached to it (ObjectXY / ObjectZ / ObjectOrigin). The
    construction follows the model when an earlier step changes, as in Fusion, and the
    datum's own Fission180Refs link tells the timeline what it is built on.

Inputs are picks (object, element name, picked point): an element "FaceN" / "EdgeN" /
"VertexN" of a solid or a sketch, or "" for a whole datum / origin plane, axis or point.
Values: "distance" (mm), "angle" (degrees), "distance_type" ("proportional" /
"physical") with "fraction" (0..1) or "distance" for the Along Path entries.
Problems raise ConstructError with a sentence for the dialog.
"""

import math

from .i18n import known_text, tr

try:
    import FreeCAD as App

    V = App.Vector
except ImportError:  # the ribbon's unit tests read SPECS without FreeCAD
    App = V = None

from . import edge_kind, flat_faces, labels  # noqa: E402

EPS = 1e-9
TOL = 1e-6  # mm: "on", "meets", "in one plane"
# The sine of the angle (0.0006 degree) up to which two directions are parallel. The faces of an
# imported part are out by up to a millionth: at 1e-7 a Midplane between two such walls stood
# where they "meet", 60 km away, and the axis through them too (2026-12-22).
PARALLEL = 1e-5

PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
LINE_TYPES = ("App::Line", "PartDesign::Line", "Part::DatumLine")
POINT_TYPES = ("App::Point", "PartDesign::Point", "Part::DatumPoint")
UCS_TYPE = "PartDesign::CoordinateSystem"
DATUM_TYPES = ("PartDesign::Plane", "PartDesign::Line", "PartDesign::Point", UCS_TYPE)
# A User Coordinate System's values: how far it stands from its point along its own axes, and how
# it is turned about them (X, then Y, then Z)
FRAME_VALUES = (
    ("offset_x", tr("Offset X"), "OffsetX", "length"),
    ("offset_y", tr("Offset Y"), "OffsetY", "length"),
    ("offset_z", tr("Offset Z"), "OffsetZ", "length"),
    ("angle_x", tr("X Angle"), "AngleX", "angle"),
    ("angle_y", tr("Y Angle"), "AngleY", "angle"),
    ("angle_z", tr("Z Angle"), "AngleZ", "angle"),
)
SKETCH_TYPES = ("Sketcher::SketchObject",)
REVOLVED = ("Cylinder", "Cone", "Toroid", "Sphere")

PROP_KEY = "Fission180Construct"  # the CONSTRUCT entry a datum was made with
PROP_REFS = "Fission180Refs"  # what it is built on (the timeline reads it)
HELPER_CLASS = "ConstructionFrame"


class ConstructError(ValueError):
    pass


class LostReference(ConstructError):
    """What a construction is built on is gone (deleted, or its face / edge no longer
    exists after an edit)."""


LOST = tr("Lost what it was built on (deleted or changed). Edit it and pick again.")
WARNING = "Fission180Warning"  # the timeline shows this text as the step's warning


def _inp(name, kinds, optional=False, hint="", when=None):
    """One selection box. `when`: the box is there only with that Extent (Offset Plane's
    "object"); then it must be picked."""
    return {"name": name, "kinds": set(kinds), "optional": optional, "hint": hint, "when": when}


# key -> spec. "type": the datum made; "inputs": the selection boxes in order;
# "value": the field the dialog shows (None, "distance", "angle" or "path").
SPECS = {
    "OffsetPlane": {
        "label": tr("Offset Plane"),
        "type": "PartDesign::Plane",
        "inputs": [
            _inp(tr("Plane"), {"plane"}, hint=tr("a flat face or a plane")),
            _inp(
                tr("Object"),
                {"point"},
                optional=True,
                hint=tr("a corner, a sketch point or a point the plane goes through"),
                when="object",
            ),
        ],
        "value": "distance",
        "default": 10.0,
        "extents": ((tr("Distance"), "distance"), (tr("To Object"), "object")),
    },
    "PlaneAtAngle": {
        "label": tr("Plane at Angle"),
        "type": "PartDesign::Plane",
        "inputs": [_inp(tr("Line"), {"line"}, hint=tr("a straight edge, a sketch line or an axis"))],
        "value": "angle",
        "default": 0.0,
    },
    "TangentPlane": {
        "label": tr("Tangent Plane"),
        "type": "PartDesign::Plane",
        "inputs": [_inp(tr("Face"), {"curved"}, hint=tr("a round face (cylinder, cone, sphere)"))],
        "value": "angle",
        "default": 0.0,
    },
    "Midplane": {
        "label": tr("Midplane"),
        "type": "PartDesign::Plane",
        "inputs": [
            _inp(tr("Plane 1"), {"plane"}, hint=tr("a flat face or a plane")),
            _inp(tr("Plane 2"), {"plane"}, hint=tr("a second flat face or plane")),
        ],
        "value": None,
    },
    "PlaneTwoEdges": {
        "label": tr("Plane Through Two Edges"),
        "type": "PartDesign::Plane",
        "inputs": [
            _inp(tr("Line 1"), {"line"}, hint=tr("a straight edge, a sketch line or an axis")),
            _inp(tr("Line 2"), {"line"}, hint=tr("a second line in the same plane")),
        ],
        "value": None,
    },
    "PlaneThreePoints": {
        "label": tr("Plane Through Three Points"),
        "type": "PartDesign::Plane",
        "inputs": [
            _inp(tr("Point 1"), {"point"}, hint=tr("a corner, a sketch point or a point")),
            _inp(tr("Point 2"), {"point"}, hint=tr("a second point")),
            _inp(tr("Point 3"), {"point"}, hint=tr("a third point")),
        ],
        "value": None,
    },
    "PlaneAtPoint": {
        "label": tr("Plane Tangent to Face at Point"),
        "type": "PartDesign::Plane",
        "inputs": [
            _inp(tr("Face"), {"face"}, hint=tr("a face")),
            _inp(tr("Point"), {"point"}, hint=tr("a point on (or above) the face")),
        ],
        "value": None,
    },
    "PlaneAlongPath": {
        "label": tr("Plane Along Path"),
        "type": "PartDesign::Plane",
        "inputs": [_inp(tr("Path"), {"path"}, hint=tr("an edge or a sketch curve"))],
        "value": "path",
        "default": 0.5,
    },
    "AxisCylinder": {
        "label": tr("Axis Through Cylinder/Cone/Torus"),
        "type": "PartDesign::Line",
        "inputs": [_inp(tr("Face"), {"round"}, hint=tr("a round face or a circular edge"))],
        "value": None,
    },
    "AxisNormal": {
        "label": tr("Axis Perpendicular to Face at Point"),
        "type": "PartDesign::Line",
        "inputs": [
            _inp(tr("Face"), {"face"}, hint=tr("a face, clicked where the axis goes")),
            _inp(tr("Point"), {"point"}, optional=True, hint=tr("a point to go through (optional)")),
        ],
        "value": None,
    },
    "AxisTwoPlanes": {
        "label": tr("Axis Through Two Planes"),
        "type": "PartDesign::Line",
        "inputs": [
            _inp(tr("Plane 1"), {"plane"}, hint=tr("a flat face or a plane")),
            _inp(tr("Plane 2"), {"plane"}, hint=tr("a second flat face or plane")),
        ],
        "value": None,
    },
    "AxisTwoPoints": {
        "label": tr("Axis Through Two Points"),
        "type": "PartDesign::Line",
        "inputs": [
            _inp(tr("Point 1"), {"point"}, hint=tr("a corner, a sketch point or a point")),
            _inp(tr("Point 2"), {"point"}, hint=tr("a second point")),
        ],
        "value": None,
    },
    "AxisEdge": {
        "label": tr("Axis Through Edge"),
        "type": "PartDesign::Line",
        "inputs": [_inp(tr("Edge"), {"line"}, hint=tr("a straight edge or a sketch line"))],
        "value": None,
    },
    "PointVertex": {
        "label": tr("Point at Vertex"),
        "type": "PartDesign::Point",
        "inputs": [_inp(tr("Point"), {"point"}, hint=tr("a corner or a sketch point"))],
        "value": None,
    },
    "PointTwoEdges": {
        "label": tr("Point Through Two Edges"),
        "type": "PartDesign::Point",
        "inputs": [
            _inp(tr("Edge 1"), {"path", "line"}, hint=tr("an edge or a sketch line")),
            _inp(tr("Edge 2"), {"path", "line"}, hint=tr("a second edge that crosses it")),
        ],
        "value": None,
    },
    "PointThreePlanes": {
        "label": tr("Point Through Three Planes"),
        "type": "PartDesign::Point",
        "inputs": [
            _inp(tr("Plane 1"), {"plane"}, hint=tr("a flat face or a plane")),
            _inp(tr("Plane 2"), {"plane"}, hint=tr("a second flat face or plane")),
            _inp(tr("Plane 3"), {"plane"}, hint=tr("a third flat face or plane")),
        ],
        "value": None,
    },
    "PointCenter": {
        "label": tr("Point at Center of Circle/Sphere/Torus"),
        "type": "PartDesign::Point",
        "inputs": [_inp(tr("Circle/Sphere/Torus"), {"center"}, hint=tr("a circular edge or a ball"))],
        "value": None,
    },
    "PointEdgePlane": {
        "label": tr("Point at Edge and Plane"),
        "type": "PartDesign::Point",
        "inputs": [
            _inp(tr("Edge"), {"path", "line"}, hint=tr("an edge, a sketch line or an axis")),
            _inp(tr("Plane"), {"plane"}, hint=tr("a flat face or a plane it crosses")),
        ],
        "value": None,
    },
    "PointAlongPath": {
        "label": tr("Point Along Path"),
        "type": "PartDesign::Point",
        "inputs": [_inp(tr("Path"), {"path"}, hint=tr("an edge or a sketch curve"))],
        "value": "path",
        "default": 0.5,
    },
    # Fusion: Design > Construct > User Coordinate System: a snap point, an edge or face for the Z
    # and the X axis, X / Y / Z Angle and Offset X / Y / Z
    "UCS": {
        "label": tr("User Coordinate System"),
        "type": UCS_TYPE,
        "inputs": [
            _inp(tr("Origin"), {"point", "center"}, hint=tr("a corner, a point or a round edge")),
            _inp(tr("Z Axis"), {"line", "plane"}, optional=True, hint=tr("a straight edge or a flat face")),
            _inp(tr("X Axis"), {"line", "plane"}, optional=True, hint=tr("a straight edge or a flat face")),
        ],
        "value": "frame",
    },
}

# Kept for the ribbon data, the unit tests and older callers.
PRESETS = {key: (spec["label"], spec["type"], []) for key, spec in SPECS.items()}
NEEDS = {
    key: len([i for i in spec["inputs"] if not i["optional"]])
    for key, spec in SPECS.items()
    if len(spec["inputs"]) > 1
}
DISTANCE = {"OffsetPlane"}
ANGLE = {"PlaneAtAngle", "TangentPlane"}
PATH = {"PlaneAlongPath", "PointAlongPath"}
SHORT_NAMES = {
    "PartDesign::Plane": "Plane",
    "PartDesign::Line": "Axis",
    "PartDesign::Point": "Point",
    UCS_TYPE: "UCS",
}


def required(key):
    return [i for i in SPECS[key]["inputs"] if not i["optional"]]


# -- what a pick is ------------------------------------------------------------------------
def alive(obj):
    if obj is None:
        return False
    try:
        if hasattr(obj, "isAttachedToDocument"):
            return obj.isAttachedToDocument()
        return bool(obj.Name)
    except Exception:
        return False


def _surface_kind(face):
    # "Plane" for every flat face: a tapered extrude's B-spline walls too (flat_faces)
    return flat_faces.kind(face)


def _curve_kind(edge):
    return edge_kind.curve_name(edge)  # ("" for a degenerated edge or an unnamed curve)


def is_straight(edge):
    # (a tapered extrude's upright edges are straight B-spline curves: edge_kind.is_straight)
    return edge_kind.is_straight(edge)


def is_circular(edge):
    return _curve_kind(edge) in ("Circle", "ArcOfCircle")


def normalize_pick(obj, sub):
    """(object, element) as the construct code stores it: a datum / origin plane, axis or
    point is the whole object (FreeCAD reports a click on a datum plane as "Plane")."""
    if obj is None:
        return None, ""
    sub = (sub or "").split(".")[-1]
    if obj.TypeId in PLANE_TYPES + LINE_TYPES + POINT_TYPES:
        return obj, ""
    return obj, sub


def _step_pick(obj, sub):
    """normalize_pick for what is stored: a face, edge or corner of a whole body is its last
    step's (as a click gives it). Kept as the body's, the construction in that body was a loop:
    FreeCAD then computes the two in any order, and the plane, axis or point could stand where
    the part was one change ago (2026-12-21)."""
    obj, sub = normalize_pick(obj, sub)
    if obj is not None and sub and obj.TypeId == "PartDesign::Body" and obj.Tip is not None:
        return obj.Tip, sub
    return obj, sub


def kinds_of(obj, sub):
    """What a pick can stand for: a set of "plane", "line", "point", "face", "curved",
    "round", "center", "path"."""
    obj, sub = normalize_pick(obj, sub)
    if obj is None:
        return set()
    if obj.TypeId in PLANE_TYPES:
        return {"plane"}
    if obj.TypeId in LINE_TYPES:
        return {"line"}
    if obj.TypeId in POINT_TYPES:
        return {"point"}
    try:
        element = obj.Shape.getElement(sub) if sub else None
    except Exception:
        return set()
    if element is None:
        return set()
    if sub.startswith("Vertex"):
        return {"point"}
    if sub.startswith("Edge"):
        found = {"path"}
        if is_straight(element):
            found.add("line")
        elif is_circular(element):
            found |= {"round", "center"}
        return found
    if sub.startswith("Face"):
        kind = _surface_kind(element)
        found = {"face"}
        if kind == "Plane":
            found.add("plane")
        elif kind in REVOLVED:
            found.add("curved")
            if kind in ("Cylinder", "Cone", "Toroid"):
                found.add("round")
            if kind in ("Sphere", "Toroid"):
                found.add("center")
        return found
    return set()


def seam_face(obj, sub):
    """The face whose seam `sub` is (the line FreeCAD draws along a cylinder or cone where
    its surface closes; Fusion draws none, so a click there means the face), or None."""
    if not sub or not sub.startswith("Edge"):
        return None
    try:
        import Part

        shape = obj.Shape
        edge = shape.getElement(sub)
        faces = shape.ancestorsOfType(edge, Part.Face)
    except Exception:
        return None
    if not faces or any(not f.isSame(faces[0]) for f in faces[1:]):
        return None
    face = faces[0]
    from . import seam_edges

    if not seam_edges.is_seam(edge, face):
        return None
    for i, candidate in enumerate(shape.Faces, start=1):
        if candidate.isSame(face):
            return "Face%d" % i
    return None


def as_input(key, index, obj, sub):
    """(obj, sub) to store when the pick goes into input `index` of `key`, or None if it
    does not fit. A click on a seam counts as a click on its face."""
    inputs = SPECS[key]["inputs"]
    if index < 0 or index >= len(inputs):
        return None
    obj, sub = normalize_pick(obj, sub)
    if obj is None:
        return None
    wanted = inputs[index]["kinds"]
    if wanted & kinds_of(obj, sub):
        return obj, sub
    if wanted & {"face", "curved", "round", "center"}:
        face = seam_face(obj, sub)
        if face is not None and wanted & kinds_of(obj, face):
            return obj, face
    return None


def fits(key, index, obj, sub):
    """May the pick go into input `index` of entry `key`?"""
    return as_input(key, index, obj, sub) is not None


def describe(obj, sub):
    """A short text for a selection box ("Extrude1 face", "XY plane", "Sketch line")."""
    obj, sub = normalize_pick(obj, sub)
    if obj is None:
        return ""
    role = getattr(obj, "Role", "") or ""
    if obj.TypeId in PLANE_TYPES + LINE_TYPES + POINT_TYPES and role:
        return {
            "X_Axis": tr("X axis"),
            "Y_Axis": tr("Y axis"),
            "Z_Axis": tr("Z axis"),
            "XY_Plane": tr("XY plane"),
            "XZ_Plane": tr("XZ plane"),
            "YZ_Plane": tr("YZ plane"),
            "Origin": tr("Origin"),
        }.get(role, obj.Label)
    if not sub:
        return obj.Label
    if sub.startswith(("Face", "Edge", "Vertex")):
        name = _owner_label(obj)
        if obj.TypeId in SKETCH_TYPES and sub.startswith("Edge"):
            return tr("{name} sketch curve", name=name)
        if obj.TypeId in SKETCH_TYPES:
            return tr("{name} sketch point", name=name)
        if sub.startswith("Face"):
            return tr("{name} face", name=name)
        return tr("{name} edge", name=name) if sub.startswith("Edge") else tr("{name} point", name=name)
    return "%s %s" % (obj.Label, sub)


def _owner_label(obj):
    body = owner_body(obj)
    if body is not None and obj.TypeId not in SKETCH_TYPES:
        return body.Label
    return obj.Label


# -- geometry in global coordinates --------------------------------------------------------
def owner_body(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    return None


# (wave 7, components-2) While a construction built on ANOTHER component works its frame
# out, each pick's body stands where it stood when the construction was made
# (ConstructionFrame.execute): {object name: the placement to read its elements with}.
_FROZEN = {}


def _parent_placement(obj):
    try:
        frozen = _FROZEN.get(obj.Name)
        if frozen is not None:
            return frozen
    except Exception:
        pass
    return _live_parent_placement(obj)


def _live_parent_placement(obj):
    """Where the body (or component) of ``obj`` stands in the design now."""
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


def _placement_of(obj):
    """Where a datum, an origin plane or axis, or a sketch stands in the design; while a
    construction works its frame out (_FROZEN), where it stood in that frozen world. A plane
    read where it stands now beside a face read where it stood gave a frame that was
    neither (2026-12-21)."""
    now = obj.getGlobalPlacement()
    if obj.Name not in _FROZEN:
        return now
    return _FROZEN[obj.Name].multiply(_live_parent_placement(obj).inverse().multiply(now))


def element(obj, sub):
    """Element `sub` of `obj` in global coordinates (a copy)."""
    try:
        item = obj.Shape.getElement(sub)
    except Exception:
        raise LostReference(tr("{name} is no longer there. Pick it again.", name=describe(obj, sub)))
    item = item.copy()
    place = _parent_placement(obj)
    if not place.isIdentity():
        item.transformShape(place.toMatrix())
    return item


def _unit(v):
    v = V(v)
    if v.Length < EPS:
        raise ConstructError(tr("A direction could not be worked out here."))
    v.normalize()
    return v


def any_perpendicular(d):
    d = _unit(d)
    other = V(1, 0, 0) if abs(d.x) < 0.9 else V(0, 1, 0)
    return _unit(d.cross(other))


def _face_point(face, point=None):
    """(u, v) on the face: at `point` projected onto it, else the middle of the face."""
    if point is not None:
        try:
            u, v = face.Surface.parameter(V(point))
            return u, v
        except Exception:
            pass
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def plane_of(ref):
    """(origin, normal) of a flat face or a plane, global. A face's normal points out of
    the part (FreeCAD's normalAt already takes the face's orientation into account)."""
    obj, sub = ref[0], ref[1]
    if obj.TypeId in PLANE_TYPES:
        gp = _placement_of(obj)
        return gp.Base, _unit(gp.Rotation.multVec(V(0, 0, 1)))
    if not sub.startswith("Face"):
        raise ConstructError(tr("{name} is not flat: pick a flat face or a plane.", name=describe(obj, sub)))
    face = element(obj, sub)
    if _surface_kind(face) != "Plane":
        raise ConstructError(tr("{name} is not flat: pick a flat face or a plane.", name=describe(obj, sub)))
    u, v = _face_point(face)
    normal = _unit(face.normalAt(u, v))
    centre = face.CenterOfMass
    origin = centre - normal * (centre - face.valueAt(u, v)).dot(normal)
    return origin, normal


def plane_frame(ref):
    """The frame of a plane or flat face (global): local Z its normal (out of the part for a
    face), local X the plane's own X (an origin or construction plane) or the face's."""
    obj, sub = ref[0], ref[1]
    if obj.TypeId in PLANE_TYPES:
        gp = _placement_of(obj)
        return App.Placement(gp.Base, gp.Rotation)
    origin, normal = plane_of(ref)
    x = None
    try:
        surface = element(obj, sub).Surface
        x = V(surface.value(1.0, 0.0)) - V(surface.value(0.0, 0.0))  # the face's u direction
    except Exception:
        x = None
    return frame(origin, normal, x)


def line_of(ref):
    """(point, direction, length or None) of a straight edge, sketch line or axis."""
    obj, sub = ref[0], ref[1]
    if obj.TypeId in LINE_TYPES:
        gp = _placement_of(obj)
        local = V(1, 0, 0) if obj.TypeId == "App::Line" else V(0, 0, 1)
        return gp.Base, _unit(gp.Rotation.multVec(local)), None
    if not sub.startswith("Edge"):
        raise ConstructError(tr("{name} is not a line: pick a straight edge or an axis.", name=describe(*ref)))
    edge = element(obj, sub)
    if not is_straight(edge):
        raise ConstructError(
            tr("{name} is not straight: pick a straight edge or an axis.", name=describe(*ref))
        )
    a = edge.valueAt(edge.FirstParameter)
    b = edge.valueAt(edge.LastParameter)
    return a, _unit(b - a), (b - a).Length


def point_of(ref):
    obj, sub = ref[0], ref[1]
    if obj.TypeId in POINT_TYPES:
        return _placement_of(obj).Base
    if not sub.startswith("Vertex"):
        raise ConstructError(tr("{name} is not a point: pick a corner or a point.", name=describe(*ref)))
    return element(obj, sub).Point


def edge_of(ref):
    obj, sub = ref[0], ref[1]
    if obj.TypeId in LINE_TYPES or not sub.startswith("Edge"):
        raise ConstructError(tr("{name} is not an edge: pick an edge or a sketch curve.", name=describe(*ref)))
    return element(obj, sub)


def face_of(ref):
    obj, sub = ref[0], ref[1]
    if not sub.startswith("Face"):
        raise ConstructError(tr("{name} is not a face: pick a face.", name=describe(*ref)))
    return element(obj, sub)


def upward(v):
    """`v` turned to point "up": its Z part positive, else its Y part, else its X part.
    Angles turn right-handed about such an axis, so they do not depend on which way
    OpenCASCADE happens to run an edge or a surface's axis."""
    v = _unit(v)
    for part in (v.z, v.y, v.x):
        if abs(part) > 1e-9:
            return v if part > 0 else v * -1.0
    return v


def revolution_of(ref):
    """(centre, axis, kind) of a cylinder / cone / torus / sphere face or a circular edge;
    the axis points up (see upward)."""
    obj, sub = ref[0], ref[1]
    if sub.startswith("Edge"):
        edge = element(obj, sub)
        if not is_circular(edge):
            raise ConstructError(tr("{name} is not round: pick a round face or a circle.", name=describe(*ref)))
        return V(edge.Curve.Center), upward(edge.Curve.Axis), "Circle"
    face = face_of(ref)
    surface = face.Surface
    kind = _surface_kind(face)
    if kind not in REVOLVED:
        raise ConstructError(
            tr("{name} is not round: pick a cylinder, cone, torus or ball face.", name=describe(*ref))
        )
    centre = V(surface.Apex) if kind == "Cone" else V(surface.Center)
    return centre, upward(surface.Axis), kind


# -- frames ------------------------------------------------------------------------------
def frame(origin, z, x=None):
    """Placement at `origin` whose local Z is `z` (and X along `x` where possible)."""
    z = _unit(z)
    if x is None or V(x).cross(z).Length < 1e-6:
        x = any_perpendicular(z)
    x = _unit(V(x) - z * V(x).dot(z))
    y = z.cross(x)
    return App.Placement(V(origin), App.Rotation(x, y, z, "ZXY"))


def rotate_about(point, centre, axis, degrees):
    rot = App.Rotation(V(axis), degrees)
    return V(centre) + rot.multVec(V(point) - V(centre))


def _project_on_line(point, base, direction):
    return V(base) + V(direction) * (V(point) - V(base)).dot(V(direction))


def zero_normal(ref, direction):
    """Plane at Angle at 0 degrees: the plane the line lies in already. A sketch line: its
    sketch; an edge of the part: the flat face it bounds; an origin axis: XY for X, YZ for
    Y, XZ for Z (FreeCAD's own planes through those axes); a construction axis: any."""
    obj, sub = ref[0], ref[1]
    n0 = None
    if obj.TypeId in SKETCH_TYPES:
        n0 = _placement_of(obj).Rotation.multVec(V(0, 0, 1))
    elif obj.TypeId == "App::Line":
        n0 = _placement_of(obj).Rotation.multVec(V(0, 0, 1))
    elif obj.TypeId in LINE_TYPES:
        n0 = _placement_of(obj).Rotation.multVec(V(1, 0, 0))
    elif sub.startswith("Edge"):
        try:
            edge = obj.Shape.getElement(sub)
            place = _parent_placement(obj)
            for face in obj.Shape.ancestorsOfType(edge, _face_type()):
                if _surface_kind(face) == "Plane":
                    face = face.copy()
                    if not place.isIdentity():
                        face.transformShape(place.toMatrix())
                    u, v = _face_point(face)
                    n0 = face.normalAt(u, v)
                    break
        except Exception:
            n0 = None
    if n0 is not None:
        n0 = V(n0) - direction * V(n0).dot(direction)
        if n0.Length > 1e-6:
            return _unit(n0)
    return any_perpendicular(direction)


def _face_type():
    import Part

    return Part.Face


def _scale(*points):
    size = 1.0
    for p in points:
        size = max(size, abs(p.x), abs(p.y), abs(p.z))
    return size


def path_parameter(edge, values):
    """The curve parameter of the Along Path position (proportional by length, or a
    physical distance from the path's start)."""
    length = edge.Length
    if values.get("distance_type", "proportional") == "physical":
        s = float(values.get("distance", 0.0))
        if s < -TOL or s > length + TOL:
            raise ConstructError(
                tr("The path is {length} mm long: the distance must be between 0 and that.", length="%.4g" % length)
            )
    else:
        f = float(values.get("fraction", 0.5))
        if f < -1e-9 or f > 1 + 1e-9:
            raise ConstructError(tr("The distance along the path goes from 0 to 1."))
        s = f * length
    s = min(max(s, 0.0), length)
    if s <= 0.0:
        return edge.FirstParameter
    if s >= length:
        return edge.LastParameter
    return edge.getParameterByLength(s)


def compute(key, refs, points=None, values=None):
    """The global Placement of the construction `key` built on `refs` [(obj, sub)], with
    `points` (picked point per ref, or None) and `values`. Raises ConstructError."""
    spec = SPECS[key]
    values = dict(values or {})
    points = list(points or [])
    points += [None] * (len(refs) - len(points))
    need = required(key)
    if len(refs) < len(need):
        missing = need[len(refs)]
        raise ConstructError(tr("Select {what}.", what=missing["hint"]))
    refs = [(r[0], r[1]) for r in refs]
    for ref in refs:
        if not alive(ref[0]):
            raise LostReference(tr("Something it was built on is gone. Pick it again."))
    handler = globals()["_c_" + key]
    return handler(refs, points, values, spec)


# (wave 7, builder extrude-2) Fusion's Front plane looks to +Y, FreeCAD's XZ plane to -Y
# (extrude.is_front_plane). An Offset Plane made in its dialog since then notes FRONT and
# counts its distance Fusion's way on the Front plane (and on a plane offset from it): plus
# is +Y, as for Extrude, Box and Cylinder. Planes made before, and planes made from code
# without "front" in their values (the AI tools, scripts), count FreeCAD's way as always.
FRONT = "Fission180FrontNormal"


def offset_side(refs, values):
    """-1.0 when an Offset Plane on `refs` with `values` counts its distance against the
    picked plane's own normal (Fusion's Front plane), else 1.0."""
    try:
        if values and values.get("front") and refs and not (refs[0][1] or ""):
            from . import extrude

            if extrude.is_front_plane(refs[0][0]):
                return -1.0
    except Exception:
        pass
    return 1.0


def _note_front(obj, values):
    try:
        if values.get("front") and FRONT not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyBool", FRONT, "Fission180", "Plus is +Y on the Front plane", 0
            )
            obj.setEditorMode(FRONT, 2)
            setattr(obj, FRONT, True)
    except Exception:
        pass


def _c_OffsetPlane(refs, points, values, spec):
    origin, normal = plane_of(refs[0])
    if len(refs) > 1 and refs[1] is not None:
        # Extent To Object: through the picked point (Fusion's "offset through point").
        d = (point_of(refs[1]) - origin).dot(normal)
    else:
        d = float(values.get("distance", spec.get("default", 0.0))) * offset_side(refs, values)
    base = frame(origin, normal)
    return frame(origin + normal * d, normal, base.Rotation.multVec(V(1, 0, 0)))


def offset_extent(refs):
    """Offset Plane's Extent for these picks: "object" with a point picked, else
    "distance"."""
    return "object" if len(refs) > 1 and refs[1] is not None else "distance"


def angle_line(ref):
    """(middle point, upward direction) of the line Plane at Angle turns about."""
    p, d, length = line_of(ref)
    if length:
        p = p + d * (length / 2.0)
    return p, upward(d), length


def _c_PlaneAtAngle(refs, points, values, spec):
    p, d, length = angle_line(refs[0])
    n0 = zero_normal(refs[0], d)
    n = App.Rotation(d, float(values.get("angle", 0.0))).multVec(n0)
    return frame(p, n, d)


def _c_TangentPlane(refs, points, values, spec):
    face = face_of(refs[0])
    centre, axis, kind = revolution_of(refs[0])
    u, v = _face_point(face, points[0])
    p0 = face.valueAt(u, v)
    n0 = _unit(face.normalAt(u, v))
    angle = float(values.get("angle", 0.0))
    p = rotate_about(p0, centre, axis, angle)
    n = App.Rotation(axis, angle).multVec(n0)
    x = axis if kind != "Sphere" else None
    if x is not None and V(x).cross(n).Length < 1e-6:
        x = None
    return frame(p, n, x)


def _c_Midplane(refs, points, values, spec):
    o1, n1 = plane_of(refs[0])
    o2, n2 = plane_of(refs[1])
    if n1.cross(n2).Length < PARALLEL:
        between = _unit(n1 - n2 if n1.dot(n2) < 0 else n1 + n2)  # (n1, when truly parallel)
        gap = (o2 - o1).dot(between)
        if abs(gap) < TOL:
            raise ConstructError(tr("The two planes are the same plane: pick two different ones."))
        return frame((o1 + o2) * 0.5, between)
    d = _unit(n1.cross(n2))
    point = _plane_line_point(o1, n1, o2, n2, d)
    centre = _project_on_line((o1 + o2) * 0.5, point, d)
    n = n1 - n2
    if n.Length < 1e-7:
        n = n1 + n2
    return frame(centre, _unit(n), d)


def _plane_line_point(o1, n1, o2, n2, d):
    """A point on the line where two planes meet (d = n1 x n2, unit)."""
    d1, d2 = o1.dot(n1), o2.dot(n2)
    raw = n1.cross(n2)
    denom = raw.Length**2
    return (n2.cross(raw) * d1 + raw.cross(n1) * d2) * (1.0 / denom)


def _c_PlaneTwoEdges(refs, points, values, spec):
    p1, d1, l1 = line_of(refs[0])
    p2, d2, l2 = line_of(refs[1])
    if l1:
        p1 = p1 + d1 * (l1 / 2.0)
    if l2:
        p2 = p2 + d2 * (l2 / 2.0)
    gap = p2 - p1
    n = d1.cross(d2)
    parallel = n.Length < PARALLEL
    if parallel:
        n = d1.cross(gap)
        if n.Length < TOL:
            raise ConstructError(tr("The two lines lie on one line: pick two different lines."))
    n = _unit(n)
    if abs(gap.dot(n)) > TOL * _scale(p1, p2):
        raise ConstructError(tr("The two lines are not in one plane: pick lines that are."))
    return frame((p1 + p2) * 0.5, n, d1)


def _c_PlaneThreePoints(refs, points, values, spec):
    a, b, c = (point_of(r) for r in refs[:3])
    n = (b - a).cross(c - a)
    if n.Length < TOL * _scale(a, b, c):
        raise ConstructError(tr("The three points are on one line: pick points that are not."))
    return frame((a + b + c) * (1.0 / 3.0), n, b - a)


def _c_PlaneAtPoint(refs, points, values, spec):
    face = face_of(refs[0])
    q = point_of(refs[1])
    u, v = _face_point(face, q)
    return frame(face.valueAt(u, v), face.normalAt(u, v))


def _path_frame(refs, values):
    edge = edge_of(refs[0])
    u = path_parameter(edge, values)
    p = edge.valueAt(u)
    t = _unit(edge.tangentAt(u))
    return p, t, edge


def _c_PlaneAlongPath(refs, points, values, spec):
    p, t, edge = _path_frame(refs, values)
    x = None
    try:
        x = edge.normalAt(path_parameter(edge, values))
    except Exception:
        x = None
    return frame(p, t, x)


def _line_frame(point, direction):
    return frame(point, direction)


def _c_AxisCylinder(refs, points, values, spec):
    centre, axis, kind = revolution_of(refs[0])
    obj, sub = refs[0]
    try:
        middle = element(obj, sub).CenterOfMass if sub.startswith("Face") else centre
    except Exception:
        middle = centre
    return _line_frame(_project_on_line(middle, centre, axis), axis)


def _c_AxisNormal(refs, points, values, spec):
    face = face_of(refs[0])
    target = points[0]
    if len(refs) > 1 and refs[1] is not None:
        target = point_of(refs[1])
    u, v = _face_point(face, target)
    return _line_frame(face.valueAt(u, v), face.normalAt(u, v))


def _c_AxisTwoPlanes(refs, points, values, spec):
    o1, n1 = plane_of(refs[0])
    o2, n2 = plane_of(refs[1])
    raw = n1.cross(n2)
    if raw.Length < PARALLEL:
        raise ConstructError(tr("The two planes are parallel: they never meet in a line."))
    d = _unit(raw)
    point = _plane_line_point(o1, n1, o2, n2, d)
    return _line_frame(_project_on_line((o1 + o2) * 0.5, point, d), d)


def _c_AxisTwoPoints(refs, points, values, spec):
    a, b = point_of(refs[0]), point_of(refs[1])
    if (b - a).Length < TOL:
        raise ConstructError(tr("The two points are at the same place: pick two different ones."))
    return _line_frame((a + b) * 0.5, b - a)


def _c_AxisEdge(refs, points, values, spec):
    p, d, length = line_of(refs[0])
    if length:
        p = p + d * (length / 2.0)
    return _line_frame(p, d)


def _c_PointVertex(refs, points, values, spec):
    return App.Placement(point_of(refs[0]), App.Rotation())


def _line_or_edge(ref):
    obj, sub = ref
    if obj.TypeId in LINE_TYPES:
        p, d, _l = line_of(ref)
        return ("line", p, d, None)
    edge = edge_of(ref)
    if is_straight(edge):
        p, d, _l = line_of(ref)
        return ("line", p, d, edge)
    return ("curve", None, None, edge)


def _c_PointTwoEdges(refs, points, values, spec):
    a, b = _line_or_edge(refs[0]), _line_or_edge(refs[1])
    if a[0] == "line" and b[0] == "line":
        p1, d1, p2, d2 = a[1], a[2], b[1], b[2]
        w = d1.cross(d2)
        if w.Length < PARALLEL:
            raise ConstructError(tr("The two lines are parallel: they never cross."))
        # closest points of the two (endless) lines, like Fusion's extended edges
        r = p2 - p1
        t1 = r.cross(d2).dot(w) / w.Length**2
        t2 = r.cross(d1).dot(w) / w.Length**2
        q1, q2 = p1 + d1 * t1, p2 + d2 * t2
        if (q1 - q2).Length > TOL * _scale(p1, p2):
            raise ConstructError(tr("The two edges do not cross: pick edges that meet."))
        return App.Placement((q1 + q2) * 0.5, App.Rotation())
    shape_a = a[3] if a[3] is not None else _long_line(a[1], a[2], b[3])
    shape_b = b[3] if b[3] is not None else _long_line(b[1], b[2], a[3])
    dist, pairs, _info = shape_a.distToShape(shape_b)
    if dist > TOL * 10:
        raise ConstructError(tr("The two edges do not cross: pick edges that meet."))
    return App.Placement(V(pairs[0][0]), App.Rotation())


def _long_line(point, direction, near_shape):
    import Part

    reach = 1000.0
    if near_shape is not None:
        box = near_shape.BoundBox
        reach = max(reach, 4 * box.DiagonalLength + (box.Center - point).Length)
    return Part.LineSegment(point - direction * reach, point + direction * reach).toShape()


def _c_PointThreePlanes(refs, points, values, spec):
    planes = [plane_of(r) for r in refs[:3]]
    (o1, n1), (o2, n2), (o3, n3) = planes
    det = n1.dot(n2.cross(n3))
    if abs(det) < PARALLEL:
        raise ConstructError(tr("These three planes do not meet in one point."))
    p = (n2.cross(n3) * o1.dot(n1) + n3.cross(n1) * o2.dot(n2) + n1.cross(n2) * o3.dot(n3)) * (
        1.0 / det
    )
    return App.Placement(p, App.Rotation())


def _c_PointCenter(refs, points, values, spec):
    obj, sub = refs[0]
    if sub.startswith("Edge"):
        edge = element(obj, sub)
        if not is_circular(edge):
            raise ConstructError(tr("Pick a circle, an arc, a ball or a torus."))
        return App.Placement(V(edge.Curve.Center), App.Rotation())
    face = face_of(refs[0])
    if _surface_kind(face) not in ("Sphere", "Toroid"):
        raise ConstructError(tr("Pick a circle, an arc, a ball or a torus."))
    return App.Placement(V(face.Surface.Center), App.Rotation())


def _c_PointEdgePlane(refs, points, values, spec):
    o, n = plane_of(refs[1])
    kind, p, d, edge = _line_or_edge(refs[0])
    if kind == "line":
        denom = d.dot(n)
        if abs(denom) < 1e-9:
            raise ConstructError(tr("The line runs along the plane: they never cross."))
        t = (o - p).dot(n) / denom
        return App.Placement(p + d * t, App.Rotation())
    if all(abs((q - o).dot(n)) < TOL for q in edge.discretize(9)):
        raise ConstructError(tr("The curve lies in the plane: they meet everywhere, not in a point."))
    import Part

    box = edge.BoundBox
    size = 4 * box.DiagonalLength + (box.Center - o).Length + 10.0
    x = any_perpendicular(n)
    y = n.cross(x)
    corner = o - x * size - y * size
    plane = Part.makePlane(2 * size, 2 * size, corner, n, x)
    section = edge.section(plane)
    if not section.Vertexes:
        raise ConstructError(tr("The edge does not cross the plane: pick ones that meet."))
    start = edge.valueAt(edge.FirstParameter)
    best = min(section.Vertexes, key=lambda vx: (vx.Point - start).Length)
    return App.Placement(best.Point, App.Rotation())


def _c_UCS(refs, points, values, spec):
    """The frame at the picked point: Z along the edge or square to the face picked for it, X the
    same as far as it can; without them the design's own directions."""
    slots = values.get("slots") or "zx"[: len(refs) - 1]
    if refs[0][1].startswith("Edge") or refs[0][1].startswith("Face"):
        origin = _c_PointCenter(refs[:1], points, values, spec).Base
    else:
        origin = point_of(refs[0])
    way = {}
    for slot, ref in zip(slots, refs[1:]):
        way[slot] = _unit(line_of(ref)[1] if "line" in kinds_of(*ref) else plane_of(ref)[1])
    z, x = way.get("z"), way.get("x")
    if z is None:
        z = V(0, 0, 1)
        if x is not None:  # (Z as near to the design's as X lets it)
            z = z - x * z.dot(x) if abs(z.dot(x)) < 1 - 1e-6 else V(0, 1, 0)
    elif x is None:
        x = V(1, 0, 0) if abs(z.x) < 1 - 1e-6 else V(0, 1, 0)
    elif x.cross(z).Length < PARALLEL:
        raise ConstructError(tr("The Z and the X axis run the same way: pick another one."))
    place = frame(origin, z, x if x is not None else V(1, 0, 0))
    shift = V(*(float(values.get("offset_" + a, 0.0)) for a in "xyz"))
    turn = App.Rotation()
    for name, axis in (("x", V(1, 0, 0)), ("y", V(0, 1, 0)), ("z", V(0, 0, 1))):
        turn = turn.multiply(App.Rotation(axis, float(values.get("angle_" + name, 0.0))))
    return place.multiply(App.Placement(shift, turn))


def _c_PointAlongPath(refs, points, values, spec):
    p, _t, _edge = _path_frame(refs, values)
    return App.Placement(p, App.Rotation())


# -- the helper ----------------------------------------------------------------------------
class ConstructionFrame:
    """The hidden frame a Fission 180 construction is attached to (see the module text).
    Saved documents store "fission180.construct.ConstructionFrame": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        props = obj.PropertiesList
        # no-tr: begin
        add = [
            ("App::PropertyString", "Kind", "The CONSTRUCT entry"),
            ("App::PropertyLinkSubListGlobal", "Refs", "What it is built on"),
            ("App::PropertyVectorList", "Points", "Where each pick was clicked (as Home stood)"),
            ("App::PropertyBoolList", "HasPoint", "Which picks have a clicked point"),
            ("App::PropertyDistance", "Distance", "Offset or distance along the path"),
            ("App::PropertyAngle", "Angle", "Angle"),
            ("App::PropertyFloat", "Fraction", "Proportional distance along the path (0..1)"),
            ("App::PropertyString", "DistanceType", "proportional or physical"),
            # (wave 7, components-2) picks on another component: see _freeze
            ("App::PropertyPlacement", "Home", "Where its body stood when it was made"),
            ("App::PropertyPlacementList", "Frames", "Where each pick's body stood then"),
            ("App::PropertyBoolList", "HasFrame", "Which picks are on another component"),
            ("App::PropertyVector", "Seat", "The centre of the clicked round face then"),
            ("App::PropertyBool", "HasSeat", "Seat is known"),
        ]
        if getattr(obj, "Kind", "") == "UCS":
            add.append(("App::PropertyString", "Slots", "Which axes were picked: z, x or zx"))
            kinds = {"length": "App::PropertyDistance", "angle": "App::PropertyAngle"}
            add += [(kinds[kind], prop, label) for _k, label, prop, kind in FRAME_VALUES]
        # no-tr: end
        for kind, name, doc in add:
            if name not in props:
                obj.addProperty(kind, name, "Construction", doc)
        if "Fission180Timeline" not in props:
            obj.addProperty("App::PropertyBool", "Fission180Timeline", "Fission180", "Not a step")
            obj.Fission180Timeline = False
        if "Fission180Role" not in props:
            obj.addProperty("App::PropertyString", "Fission180Role", "Fission180", "Helper of")
            obj.Fission180Role = "ConstructionFrame"
        if "Problem" not in props:
            obj.addProperty("App::PropertyString", "Problem", "Fission180", "Why it stays put")
            _output(obj, "Problem")

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        """Work the frame out from the picks. When that is not possible any more (what it
        was built on was deleted, or an earlier edit made the picks unusable) the frame
        stays where it was and the construction shows a warning in the timeline, like a
        Fusion construction that lost its references. It never fails: a failed helper
        stopped its whole body from recomputing, and the part vanished from the view."""
        from . import curves

        try:
            # A face, edge or corner FreeCAD lost after an earlier edit is found again where
            # it was (the remember-element approach of Sweep and Loft).
            if curves.refind(obj, ("Refs",)):
                _relink_datum(obj)
        except Exception as exc:
            from . import warn

            warn("construction %s: %s" % (obj.Label, exc))
        refs = helper_refs(obj)
        body = owner_body(obj)
        home = None
        try:
            if len(refs) < len(obj.HasPoint) or any(
                not alive(r[0]) or r[1].startswith("?") for r in refs
            ):
                raise LostReference(LOST)
            home = _frozen_world(obj, refs, body)
            _keep_side(obj, refs)
            place = compute(obj.Kind, refs, helper_points(obj), helper_values(obj))
        except LostReference:
            report_problem(obj, LOST)
            return
        except Exception as exc:
            report_problem(obj, str(exc) or tr("This construction cannot be built any more."))
            return
        finally:
            _FROZEN.clear()
        if home is not None:
            place = home.inverse().multiply(place)
        elif body is not None:
            place = body.getGlobalPlacement().inverse().multiply(place)
        report_problem(obj, "")
        if not obj.Placement.isSame(place, 1e-12):
            obj.Placement = place
        try:
            curves.remember(obj, ("Refs",))
        except Exception:
            pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _ref_home(obj):
    """The component a pick belongs to (None: the design itself)."""
    from . import components

    try:
        owner = owner_body(obj) or components.origin_owner(obj)
        if owner is not None and components.is_component(owner):
            return owner  # a component's own origin plane or axis
        return components.container_of(owner if owner is not None else obj)
    except Exception:
        return None


def _freeze(helper, refs):
    """Remember where the body of each pick on ANOTHER component stands, as seen from the
    construction's own body, and where that body stands (wave 7, components-2).

    Fusion works a construction out where the parts stood at its place in the timeline: a
    plane offset from a face of another component does not jump when that component is
    moved by a later Move or joint, exactly like a sketch's projection from another
    component (components.ReferenceCopy keeps its frame the same way). Before, the frame
    was worked out from where both components stand NOW at every recompute, so the plane
    followed the other component's later moves (and everything modelled on it reshaped).
    It still follows the other part's CHANGES (a face that moves because its extrude was
    made longer)."""
    from . import components

    body = owner_body(helper)
    here = body.getGlobalPlacement() if body is not None else App.Placement()
    mine = components.container_of(body) if body is not None else None
    frames, flags = [], []
    for obj, _sub in refs:
        foreign = body is not None and _ref_home(obj) is not mine
        flags.append(bool(foreign))
        frames.append(
            here.inverse().multiply(_live_parent_placement(obj)) if foreign else App.Placement()
        )
    helper.Home = here
    helper.Frames = frames
    helper.HasFrame = flags


def _frozen_world(helper, refs, body):
    """Fill _FROZEN for a construction with picks on another component and return the
    placement its body has in that world (None: it is in no body). A helper saved before
    this (no frames yet) freezes now.

    Since 2026-12-21 also when every pick is of its own component: the clicked points and
    the way an angle turns ("up", see upward) are in the world of the day it was made. Read
    where the part stands now, an axis at a clicked point left its part, and a plane at an
    angle leaned the other way, at the first recompute after the part was moved or turned."""
    _FROZEN.clear()
    if body is None:
        return None
    flags = list(getattr(helper, "HasFrame", []) or [])
    if len(flags) != len(refs):
        _freeze(helper, refs)
        flags = list(helper.HasFrame)
    frames = list(helper.Frames)
    home = App.Placement(helper.Home)
    now = body.getGlobalPlacement()
    for i, (obj, _sub) in enumerate(refs):
        if flags[i]:
            _FROZEN[obj.Name] = home.multiply(frames[i])
        else:
            # a pick of its own component: where it is for the construction's body now,
            # seen in the world the frozen picks are in
            relative = now.inverse().multiply(_live_parent_placement(obj))
            _FROZEN[obj.Name] = home.multiply(relative)
    return home


def _relink_datum(helper):
    """The datum's own Fission180Refs (what the timeline shows it is built on) follow the
    helper's picks found again."""
    for datum in helper.InList:
        if PROP_REFS in getattr(datum, "PropertiesList", []):
            refs = helper_refs(helper)
            if not _same_refs(expand(getattr(datum, PROP_REFS)), refs):
                setattr(datum, PROP_REFS, _link_list(refs))


def _output(obj, prop):
    """A worked-out property: writing it does not mark the object as changed."""
    try:
        obj.setPropertyStatus(prop, ["Output", "Hidden"])
    except Exception:
        pass


def users_of(helper):
    """The construction datums attached to `helper`."""
    found = []
    try:
        for obj in helper.InList:
            if obj.TypeId in DATUM_TYPES and helper_of(obj) is helper:
                found.append(obj)
    except Exception:
        pass
    return found


def _since_made(helper):
    """The movement of the construction's body since its frame was frozen (Home): from the
    world its clicked points are kept in to where the part stands now."""
    body = owner_body(helper)
    if body is None or not list(getattr(helper, "HasFrame", []) or []):
        return App.Placement()
    return body.getGlobalPlacement().multiply(App.Placement(helper.Home).inverse())


def turned_axis(datum, axis):
    """`axis` (an upright axis worked out where the part stands now, see upward) pointing
    the way the construction `datum` turns its angle about it: the part may have been
    turned over since. For the dialog's handle."""
    helper = helper_of(datum) if alive(datum) else None
    if helper is None:
        return axis
    then = _since_made(helper).inverse().Rotation.multVec(V(axis))
    return axis if upward(then).dot(then) > 0 else V(axis) * -1.0


def report_problem(helper, text):
    """Keep `text` on the helper and show it as the timeline warning of its construction
    ("" clears both)."""
    text = text or ""
    if getattr(helper, "Problem", "") != text:
        helper.Problem = text
    for datum in users_of(helper):
        try:
            if WARNING not in datum.PropertiesList:
                if not text:
                    continue
                datum.addProperty("App::PropertyString", WARNING, "Fission180", "Timeline warning")
                _output(datum, WARNING)
            if getattr(datum, WARNING) != text:
                setattr(datum, WARNING, text)
        except Exception:
            continue


def expand(value):
    """[(obj, sub)] of a link-sub-list property's value. FreeCAD groups picks of the same
    object that follow each other into one entry (obj, (sub1, sub2)); the order stays."""
    refs = []
    for obj, subs in value or []:
        names = list(subs) if isinstance(subs, (list, tuple)) else [subs]
        for name in names or [""]:
            refs.append((obj, name or ""))
    return refs


def helper_refs(helper):
    return expand(helper.Refs)


def helper_points(helper):
    """The clicked point of each pick (None where there is none). helper.Refs groups picks
    of the same object into one entry, so count the picks themselves."""
    flags = list(helper.HasPoint)
    points = list(helper.Points)
    count = len(helper_refs(helper))
    return [
        V(points[i]) if i < len(flags) and i < len(points) and flags[i] else None
        for i in range(count)
    ]


def within_a_turn(degrees):
    """An angle as FreeCAD's angle property takes it: 400 is 40, -400 is -40, 360 stays. (It
    made 400 into 360, and the plane stood at 0; a formula's 400 it holds.)"""
    degrees = float(degrees)
    return degrees if abs(degrees) <= 360.0 else math.fmod(degrees, 360.0)


def _keep_side(helper, refs):
    """A point clicked on a round face goes along when the face's centre moves: the plane or axis
    there stays on the side it was made on, as in Fusion. It stayed behind, and the Tangent
    Plane of a boss moved 8 mm swung round it by 53 degrees (2026-12-22)."""
    points = helper_points(helper)
    if not refs or not points or points[0] is None or not refs[0][1].startswith("Face"):
        return
    if _surface_kind(element(*refs[0])) not in REVOLVED:
        return
    centre, axis, kind = revolution_of(refs[0])
    if helper.HasSeat:
        moved = centre - helper.Seat
        if kind in ("Cylinder", "Cone"):  # (their centre is anywhere along the axis)
            moved = moved - axis * moved.dot(axis)
        if moved.Length <= EPS:
            return
        helper.Points = [points[0] + moved] + [V(p) for p in helper.Points[1:]]
    helper.Seat = centre
    helper.HasSeat = True


def helper_values(helper):
    return {
        "distance": float(helper.Distance.Value),
        "angle": float(helper.Angle.Value),
        "fraction": float(helper.Fraction),
        "distance_type": helper.DistanceType or "proportional",
        "front": bool(getattr(helper, FRONT, False)),  # (offset_side)
        **(
            {key: float(getattr(helper, prop).Value) for key, _l, prop, _k in FRAME_VALUES}
            if helper.Kind == "UCS" and "Slots" in helper.PropertiesList
            else {}
        ),
        "slots": getattr(helper, "Slots", ""),
    }


def is_helper(obj):
    return alive(obj) and type(getattr(obj, "Proxy", None)).__name__ == HELPER_CLASS


def helper_of(datum):
    try:
        for obj, _subs in datum.AttachmentSupport:
            if is_helper(obj):
                return obj
    except Exception:
        pass
    return None


# -- making and editing --------------------------------------------------------------------
def target_body(refs, fallback=None):
    """The body the construction goes in. Fusion puts construction geometry in the ACTIVE
    component, whatever it is built on (book parity report, bugs 7 and 8: an offset plane
    from a gasket's face went into the gasket, an axis through a pin into the pin's
    component). FreeCAD keeps it inside a body: the body its first pick belongs to when
    that body is in the active component (components.host_body), else `fallback`, the
    active component's own body. Its frame then follows the picks across the components
    (ConstructionFrame works in design coordinates)."""
    from . import components

    for ref in refs:
        if ref is None:
            continue
        body = owner_body(ref[0])
        if body is not None:
            return components.host_body(body, fallback)
    return fallback


def _native(key, body, refs):
    """Offset Plane on geometry of its own body: FreeCAD's FlatFace does exactly that."""
    if key != "OffsetPlane" or not refs or len(refs) > 1:
        return False  # To Object follows its point: the helper works it out
    obj = refs[0][0]
    return owner_body(obj) is body


def next_number(doc, type_id):
    """The number of the next Plane / Axis / Point (Fusion: Plane1, Plane2, ...)."""
    import re

    base = SHORT_NAMES[type_id]
    used = 0
    for obj in doc.Objects:
        if obj.TypeId != type_id:
            continue
        match = re.match(r"^%s\s*(\d+)$" % base, obj.Label or "")
        if match:
            used = max(used, int(match.group(1)))
    return used + 1


def next_label(doc, type_id):
    """Fusion's names: Plane1, Plane2, ... Axis1, Point1."""
    return "%s%d" % (SHORT_NAMES[type_id], next_number(doc, type_id))


def default_values(key):
    spec = SPECS[key]
    values = {"distance": 0.0, "angle": 0.0, "fraction": 0.5, "distance_type": "proportional"}
    if spec["value"] == "distance":
        values["distance"] = spec.get("default", 0.0)
    elif spec["value"] == "angle":
        values["angle"] = spec.get("default", 0.0)
    elif spec["value"] == "path":
        values["fraction"] = spec.get("default", 0.5)
    elif spec["value"] == "frame":
        values.update({name: 0.0 for name, _label, _prop, _kind in FRAME_VALUES}, slots="")
    return values


def make(body, key, refs, values=None, points=None, offset=None):
    """New construction datum `key` in `body` (or the body of the first pick) on `refs`.
    `offset` is the old way of passing the distance."""
    if key not in SPECS:
        raise ConstructError("Unknown construction %r." % (key,))  # no-tr
    values = dict(default_values(key), **(values or {}))
    if offset is not None:
        values["distance"] = float(offset)
    refs = [_step_pick(r[0], r[1]) for r in refs if r is not None]
    refs, points = on_original(body, refs, points)
    compute(key, refs, points, values)  # refuse what cannot be built before adding objects
    body = target_body(refs, body) or body
    if body is None:
        raise ConstructError(tr("There is no body to put the construction in."))
    body, refs = _off_hidden_body(body, refs)
    spec = SPECS[key]
    doc = body.Document
    datum = body.newObject(spec["type"], SHORT_NAMES[spec["type"]])
    labels.set_free(datum, SHORT_NAMES[spec["type"]], next_number(doc, spec["type"]))
    _mark(datum, key)
    update(datum, key, refs, values, points)
    return datum


ORIGIN_ROLES = ("X_Axis", "Y_Axis", "Z_Axis", "XY_Plane", "XZ_Plane", "YZ_Plane", "Origin")


def on_original(body, refs, points):
    """(refs, points) with the picks on a linked copy of the component `body` is in moved to
    the original (instances.original): built on the copy it was a loop."""
    from . import components, instances

    home = components.component_of(body) if body is not None else None
    found = [instances.original(obj, sub, home) for obj, sub in refs]
    if all(new[0] is old[0] for new, old in zip(found, refs)):
        return refs, points
    return found, None  # (the clicked points are the copy's)


def _off_hidden_body(body, refs):
    """(body, refs) for a new construction: built only on the origin (or on nothing) while
    `body` holds a solid the person hid, it goes into an empty body beside it, on that
    body's own origin (wave 7, fix-9). FreeCAD draws a body's constructions through the
    body: an Offset Plane from XY made while the active body was hidden never showed.
    Fusion keeps construction geometry in the component, where hiding a body never hides
    it. A construction on a picked face or edge stays in that face's body (as before)."""
    try:
        from . import bodies, components

        if not App.GuiUp or not bodies.solid_hidden(body):
            return body, refs
        for obj, _sub in refs:
            if getattr(obj, "Role", "") not in ORIGIN_ROLES:
                return body, refs  # (built on the part, or on another construction)
        new = components.body_beside(body)
        moved = [(components.same_role_plane(new, obj), sub) for obj, sub in refs]
        from . import log

        log("%s is hidden: the construction goes into a body of its own" % body.Label)
        return new, moved
    except Exception as exc:
        from . import warn

        warn("construction beside a hidden body: %s" % exc)
        return body, refs


def _mark(datum, key):
    if PROP_KEY not in datum.PropertiesList:
        datum.addProperty("App::PropertyString", PROP_KEY, "Fission180", "CONSTRUCT entry")
    setattr(datum, PROP_KEY, key)
    if PROP_REFS not in datum.PropertiesList:
        datum.addProperty("App::PropertyLinkSubListGlobal", PROP_REFS, "Fission180", "Built on")


def _same_refs(a, b):
    if len(a) != len(b):
        return False
    return all(x[0] is y[0] and (x[1] or "") == (y[1] or "") for x, y in zip(a, b))


def _link_list(refs):
    out = []
    for obj, sub in refs:
        out.append((obj, [sub] if sub else [""]))
    return out


def update(datum, key, refs, values=None, points=None, formulas=None):
    """Put `datum` on `refs` with `values` (the dialog calls this on every change)."""
    values = dict(default_values(key), **(values or {}))
    refs = [_step_pick(r[0], r[1]) for r in refs if r is not None]
    points = list(points or [])
    points += [None] * (len(refs) - len(points))
    formulas = formulas or {}
    body = owner_body(datum)
    _mark(datum, key)
    if getattr(datum, PROP_KEY) != key:
        setattr(datum, PROP_KEY, key)
    if not _same_refs(expand(getattr(datum, PROP_REFS)), refs):
        setattr(datum, PROP_REFS, _link_list(refs))
    helper = helper_of(datum)
    _note_front(datum, values)
    if _native(key, body, refs):
        if helper is not None:
            _drop_helper(datum, helper)
        _set_support(datum, [refs[0]], "FlatFace")
        side = offset_side(refs, values)  # (-1: Fusion's Front plane, plus is +Y)
        offset = App.Placement(V(0, 0, values["distance"] * side), App.Rotation())
        formula = formulas.get("distance")
        _set_expression(
            datum,
            ".AttachmentOffset.Base.z",
            "-(%s)" % formula if formula and side < 0 else formula,
        )
        if not formulas.get("distance") and not datum.AttachmentOffset.isSame(offset, 1e-12):
            datum.AttachmentOffset = offset
        _clear_warning(datum)  # picked again: no longer "lost what it was on"
        return datum
    _set_expression(datum, ".AttachmentOffset.Base.z", None)
    if not datum.AttachmentOffset.isIdentity():
        datum.AttachmentOffset = App.Placement()
    if helper is None:
        helper = _new_helper(datum)
    _fill_helper(helper, key, refs, points, values, formulas)
    mode = {
        "PartDesign::Plane": "ObjectXY",
        "PartDesign::Line": "ObjectZ",
        "PartDesign::Point": "ObjectOrigin",
        UCS_TYPE: "ObjectXY",
    }[datum.TypeId]
    _set_support(datum, [(helper, "")], mode)
    return datum


def _clear_warning(datum):
    try:
        if WARNING in datum.PropertiesList and getattr(datum, WARNING):
            setattr(datum, WARNING, "")
    except Exception:
        pass


def _set_support(datum, refs, mode):
    try:
        current = expand(datum.AttachmentSupport)
    except Exception:
        current = []
    if not _same_refs(current, refs):
        datum.AttachmentSupport = _link_list(refs)
    if datum.MapMode != mode:
        datum.MapMode = mode


def _set_expression(obj, path, formula):
    """`formula` (bare parameter names, as typed) on obj's `path`, or none."""
    try:
        engine = dict(obj.ExpressionEngine)
    except Exception:
        engine = {}
    if formula:
        from . import parameters, parameters_core

        expr = parameters_core.to_freecad(formula, parameters.user_names(obj.Document))
        if engine.get(path) != expr:
            obj.setExpression(path, expr)
    elif path in engine:
        obj.setExpression(path, None)


def formula_of(obj, path):
    try:
        expr = dict(obj.ExpressionEngine).get(path, "")
    except Exception:
        return ""
    if not expr:
        return ""
    try:
        from . import parameters_core

        return parameters_core.from_freecad(expr)
    except Exception:
        return expr


def _new_helper(datum):
    doc = datum.Document
    helper = doc.addObject("Part::Part2DObjectPython", "ConstructionFrame")
    ConstructionFrame(helper)
    body = owner_body(datum)
    if body is not None:
        body.insertObject(helper, datum, False)
    helper.Label = "%s frame" % datum.Label
    try:
        if helper.ViewObject is not None:
            helper.ViewObject.Visibility = False
            helper.ViewObject.ShowInTree = False
    except Exception:
        pass
    return helper


def _drop_helper(datum, helper):
    """The construction no longer needs its helper (Offset Plane back on its own body)."""
    _set_support(datum, [], "Deactivated")
    body = owner_body(helper)
    try:
        if body is not None and helper in body.Group:
            body.removeObject(helper)
        datum.Document.removeObject(helper.Name)
    except Exception:
        pass


def _sizes(key):
    """[(the helper's property, the value's name)] of a construction's sizes."""
    found = [("Distance", "distance"), ("Angle", "angle"), ("Fraction", "fraction")]
    if key == "UCS":
        found += [(prop, name) for name, _label, prop, _kind in FRAME_VALUES]
    return found


def _fill_helper(helper, key, refs, points, values, formulas):
    _note_front(helper, values)
    if helper.Kind != key:
        helper.Kind = key
        ConstructionFrame.ensure_properties(helper)
    if key == "UCS" and helper.Slots != values.get("slots", ""):
        helper.Slots = values.get("slots", "")
    if not _same_refs(expand(helper.Refs), refs) or len(helper.HasFrame) != len(refs):
        helper.Refs = _link_list(refs)
        helper.HasSeat = False
        _FROZEN.clear()
        _freeze(helper, refs)  # (wave 7, components-2) picks on another component
    flags = [p is not None for p in points]
    back = _since_made(helper).inverse()  # clicked where the part stands now
    vectors = [back.multVec(V(p)) if p is not None else V() for p in points]
    if list(helper.HasPoint) != flags:
        helper.HasPoint = flags
    old = [V(p) for p in helper.Points]
    if len(old) != len(vectors) or any((a - b).Length > 1e-9 for a, b in zip(old, vectors)):
        helper.Points = vectors
        helper.HasSeat = False  # (clicked anew: _keep_side notes the centre it has now)
    for prop, name in _sizes(key):
        _set_expression(helper, prop, formulas.get(name))
        if formulas.get(name):
            continue
        current = getattr(helper, prop)
        current = float(getattr(current, "Value", current))
        turned = name.startswith("angle")
        wanted = within_a_turn(values[name]) if turned else float(values[name])
        if abs(current - wanted) > 1e-12:
            setattr(helper, prop, wanted)
    kind = values.get("distance_type", "proportional")
    if helper.DistanceType != kind:
        helper.DistanceType = kind
    helper.touch()


def read(datum):
    """(key, refs, points, values, formulas) of a construction datum, for editing it. A
    datum not made by Fission 180's CONSTRUCT gives its key from FreeCAD's attachment where
    that is clear, else None."""
    key = getattr(datum, PROP_KEY, "") or guess_key(datum)
    if not key or key not in SPECS:
        return None
    values = default_values(key)
    formulas = {}
    helper = helper_of(datum)
    if helper is not None:
        refs = helper_refs(helper)
        moved = _since_made(helper)
        points = [None if p is None else moved.multVec(p) for p in helper_points(helper)]
        values.update(helper_values(helper))
        for prop, name in _sizes(key):
            text = formula_of(helper, prop)
            if text:
                formulas[name] = text
        return key, refs, points, values, formulas
    try:
        refs = [normalize_pick(o, s) for o, s in expand(datum.AttachmentSupport)]
    except Exception:
        refs = []
    points = [None] * len(refs)
    values["front"] = bool(getattr(datum, FRONT, False))
    side = offset_side(refs, values)
    values["distance"] = float(datum.AttachmentOffset.Base.z) * side
    text = formula_of(datum, ".AttachmentOffset.Base.z")
    if text and side < 0:
        text = _unturned(text)
    if text:
        formulas["distance"] = text
    return key, refs, points, values, formulas


def _unturned(text):
    """The formula as typed, from "-(formula)" (what a plane that counts Fusion's way on
    the Front plane keeps on its offset)."""
    from .parameters_core import without_factor

    return without_factor(text, -1)


def guess_key(datum):
    """Offset Plane for a datum plane FreeCAD attached flat to one face or plane with only a
    height offset (also what earlier Fission 180 versions made); None otherwise."""
    try:
        if datum.TypeId != "PartDesign::Plane" or datum.MapMode != "FlatFace":
            return None
        support = list(datum.AttachmentSupport)
        rot = datum.AttachmentOffset.Rotation
        base = datum.AttachmentOffset.Base
        if len(support) == 1 and rot.isIdentity() and abs(base.x) < EPS and abs(base.y) < EPS:
            return "OffsetPlane"
    except Exception:
        return None
    return None


def failure(datum):
    """The reason a construction does not compute, or ''."""
    helper = helper_of(datum)
    if helper is not None and getattr(helper, "Problem", ""):
        return known_text(helper.Problem)
    for obj in (helper, datum):
        if obj is None:
            continue
        state = list(getattr(obj, "State", []))
        if "Invalid" in state or "Error" in state:
            try:
                from . import failed_steps

                text = failed_steps.why(obj)
            except Exception:
                text = ""
            return text or tr("This construction cannot be built on that selection.")
    return ""


def delete(datum):
    """Remove a construction datum and its helper (a cancelled preview)."""
    doc = datum.Document
    helper = helper_of(datum)
    for obj in (datum, helper):
        if obj is None or not alive(obj):
            continue
        body = owner_body(obj)
        try:
            if body is not None and obj in body.Group:
                body.removeObject(obj)
            doc.removeObject(obj.Name)
        except Exception:
            pass
