# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Hole on top of FreeCAD's PartDesign::Hole. No Qt here: the golden-model
builder and the headless tests run exactly the code behind the Hole dialog.

Placement
  Single Hole   click a face: the hole goes where you clicked. Under the hood a hidden
                sketch named after the hole ("Hole Sketch") sits on that face with one point
                at the clicked spot, and the hole is drilled from it. Up to two straight
                edges can be picked as references, each with a distance from the hole's
                centre (Fusion's way of placing a hole exactly); they are Distance
                constraints to the edges projected into that sketch, so the hole follows the
                edges when the part changes. Without references the X / Y position of the
                point on the face can be typed. Editing the hole moves the point.
  From Sketch   pick points and circles of a sketch you drew: one hole at each point and at
                each circle's centre. The holes go into the material (flipped automatically
                when the sketch lies under the part; Flip turns them round).

Extents Distance / To (a face or plane) / All. Hole Type Simple / Counterbore /
Countersink. Hole Tap Type Simple / Clearance (ISO metric or ANSI sizes, a fastener type and
a Close / Normal / Loose fit: hole_tables.py) / Tapped (size, designation, class, direction,
Modeled, full or partial tap depth; a modeled thread sits in the middle of its class's
tolerance zone) / Taper Tapped (NPT or BSPT pipe threads, cosmetic or Modeled: a hole tapering
1 in 16 from the
thread's minor diameter at the opening, the thread itself cosmetic, as in Fusion). Drill
Point Flat / Angle (118 degrees by default). The depth is measured to the end of the full
diameter; an angled drill point comes on top, as a drill makes it.

The hole and its sketch are created in one undo step by the dialog (taskui.Panel).
"""

import json
import math

import FreeCAD as App

from . import flat_faces, hole_tables, shape_checks, sketch_upright, stood
from . import thread_tables as tables
from .i18n import tr

TYPE = "PartDesign::Hole"
SKETCH_TYPE = "Sketcher::SketchObject"
META = "Fission180Hole"  # JSON: the Fusion options FreeCAD's Hole has no property for
ROLE = "Fission180Role"  # same marker property as extrude.py's helpers
SKETCH_ROLE = "HoleSketch"
TIMELINE = "Fission180Timeline"  # False: the timeline does not show this object
PLANE_TYPES = ("App::Plane", "PartDesign::Plane")
Z = App.Vector(0, 0, 1)
TOL = 1e-6

# FreeCAD's screw-standard hole cuts that are countersinks (the others are counterbores).
COUNTERSINK_CUTS = (
    "Countersink",
    "ISO 10642",
    "ISO 2009",
    "ISO 7046",
    "ISO 14583",
    "ISO 14583 (partial)",
)

PLACEMENTS = ("single", "sketch")
EXTENTS = ("distance", "to", "all")
HOLE_TYPES = ("simple", "counterbore", "countersink")
TAP_TYPES = ("simple", "clearance", "tapped", "taper")
DRILL_POINTS = ("flat", "angle")

DEFAULTS = {
    "placement": "single",
    "extent": "distance",
    "depth": 10.0,
    "to": None,  # (object, "FaceN" or "") for extent "to"
    "flip": False,
    "hole_type": "simple",
    "tap_type": "simple",
    "diameter": 5.0,
    "cbore_diameter": 10.0,
    "cbore_depth": 5.0,
    "csink_diameter": 10.0,
    "csink_angle": 90.0,
    "drill_point": "angle",
    "drill_angle": 118.0,
    "standard": "iso",
    "size": "6",
    "designation": "M6x1",
    "fit": "normal",
    "fastener": "",  # clearance: the fastener type (hole_tables.FASTENERS key; "" = first)
    "taper_kind": "npt",  # taper tapped: npt | bspt
    "taper_size": "1/8",
    "thread_class": "6H",
    "direction": "right",
    "modeled": False,
    "full_tap": True,
    "tap_depth": 8.0,
    "expressions": {},  # value field -> formula typed in it ("holedepth * 2"), see FORMULAS
}

# Value fields that take a parameter or a formula (Fusion: every value field does), and the
# PartDesign::Hole property the formula drives. A formula only drives its property while the
# field is in use (a counterbore's diameter does nothing on a countersink).
FORMULAS = {
    "depth": "Depth",
    "diameter": "Diameter",
    "cbore_diameter": "HoleCutDiameter",
    "cbore_depth": "HoleCutDepth",
    "csink_diameter": "HoleCutDiameter",
    "csink_angle": "HoleCutCountersinkAngle",
    "drill_angle": "DrillPointAngle",
    "tap_depth": "ThreadDepth",
}


class HoleError(ValueError):
    """The hole cannot be built as asked; the message says why and what to do."""


def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None or k == "to"})
    merged["expressions"] = dict(merged.get("expressions") or {})
    return merged


# -- objects -----------------------------------------------------------------------------------
def owner_body(obj):
    if obj is None:
        return None
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    return None


def is_hole(obj):
    return obj is not None and getattr(obj, "TypeId", "") == TYPE


def is_helper(obj):
    return obj is not None and getattr(obj, ROLE, "") == SKETCH_ROLE


def profile_sketch(hole):
    """The sketch the hole is drilled from, or None."""
    link = hole.Profile
    if not link:
        return None
    obj = link[0]
    return obj if obj is not None and obj.isDerivedFrom(SKETCH_TYPE) else None


def helper_sketch(hole):
    """The hidden sketch Fission 180 made for a Single Hole, or None."""
    sketch = profile_sketch(hole)
    return sketch if is_helper(sketch) else None


def hole_of(sketch):
    """The hole a helper sketch places, or None."""
    for obj in getattr(sketch, "InList", []):
        if is_hole(obj) and profile_sketch(obj) is sketch:
            return obj
    return None


def placement_of(hole):
    return "single" if helper_sketch(hole) is not None else "sketch"


def _mark(obj, role):
    if ROLE not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", ROLE, "Fission180", "What Fission 180 made this for", 0)
        obj.setEditorMode(ROLE, 2)
    setattr(obj, ROLE, role)
    if TIMELINE not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyBool", TIMELINE, "Fission180", "Shown in the timeline (helpers are not)", 0
        )
        obj.setEditorMode(TIMELINE, 2)
    setattr(obj, TIMELINE, False)
    # Double-clicking it (browser) or "Edit Profile Sketch" (timeline) opens the Hole dialog:
    # taskui looks editors up by "Fission180::<Fission180Type>".
    if "Fission180Type" not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
    obj.Fission180Type = role


def load_meta(hole):
    try:
        text = getattr(hole, META, "")
        return json.loads(text) if text else {}
    except Exception:
        return {}


def _save_meta(hole, meta):
    if META not in hole.PropertiesList:
        hole.addProperty("App::PropertyString", META, "Fission180", "Fusion hole options", 0)
        hole.setEditorMode(META, 2)
    text = json.dumps(meta, sort_keys=True)
    if getattr(hole, META) != text:
        setattr(hole, META, text)


def _ref_json(ref):
    if not ref or ref[0] is None:
        return None
    return [ref[0].Name, ref[1]]


def _ref_load(doc, data):
    if not data:
        return None
    obj = doc.getObject(data[0])
    return (obj, data[1]) if obj is not None else None


def _hide(obj):
    try:
        if App.GuiUp and obj.ViewObject is not None:
            obj.ViewObject.Visibility = False
    except Exception:
        pass
    try:
        obj.Visibility = False
    except Exception:
        pass


def display_name(hole):
    """What the timeline calls the hole ("Hole 2", or the name the user gave it)."""
    try:
        from . import timeline_ops

        return timeline_ops.shown_label(hole)  # (the timeline itself reads the state of every step for it)
    except Exception:
        return hole.Label


def helper_label(hole):
    return "%s Sketch" % display_name(hole)  # no-tr (a name in the design)


def sync_label(hole):
    """Keep the helper sketch named after its hole (the user may rename the hole)."""
    sketch = helper_sketch(hole)
    if sketch is not None and sketch.Label != helper_label(hole):
        sketch.Label = helper_label(hole)


# -- coordinates -------------------------------------------------------------------------------
def body_placement(obj):
    body = owner_body(obj)
    return stood.place_of(body) if body is not None else stood.loose_place(obj)


def to_local(body, point):
    return stood.place_of(body).inverse().multVec(App.Vector(point))


def to_global(body, point):
    return stood.place_of(body).multVec(App.Vector(point))


def face_normal_at(face, point):
    """Outward normal of a face at a point on it (normalAt already points out of the solid)."""
    try:
        u, v = face.Surface.parameter(App.Vector(point))
        normal = face.normalAt(u, v)
    except Exception:
        normal = face.normalAt(0, 0)
    if normal.Length < TOL:
        return App.Vector(Z)
    normal.normalize()
    return normal


PICK_TOL = 0.3  # mm: a click on a curved face lands on its drawn facets, not the true surface


def base_face_at(base, point, normal_hint=None, tol=1e-4, loose=PICK_TOL):
    """'FaceN' of `base` (a feature, body coordinates) that contains `point` (body
    coordinates). A point clicked on the part with this hole already in it (on a face it
    shrank) is looked up on the part before the hole. Among faces through the point (an
    edge), the one facing `normal_hint` wins. A clicked point can be a little off a curved
    face (it lies on the face's drawn facets): if no face holds the point exactly, the
    nearest one within `loose` is taken. None if no face is there."""
    import Part

    if base is None or base.Shape.isNull():
        return None
    point = App.Vector(point)
    vertex = Part.Vertex(point)
    found = []
    x, y, z = point.x, point.y, point.z
    around = max(tol * 10, loose)
    # (the boxes are remembered: Create Sketch looks up its face four times, 0.1 s each on a
    # plate of 1700 faces)
    for i, (face, box) in enumerate(shape_checks.face_boxes(base.Shape), start=1):
        try:
            if not (
                box.XMin - around <= x <= box.XMax + around
                and box.YMin - around <= y <= box.YMax + around
                and box.ZMin - around <= z <= box.ZMax + around
            ):
                continue
            gap = face.distToShape(vertex)[0]
        except Exception:
            continue
        if gap <= max(tol, loose):
            score = 0.0
            if normal_hint is not None:
                score = -face_normal_at(face, point).dot(normal_hint)
            found.append((gap > tol, score, gap, i))
    if not found:
        return None
    found.sort()
    return "Face%d" % found[0][3]


def snap_to_face(face, point):
    """The point of `face` nearest to `point` (a click on a curved face lands on its
    facets, a little off the true surface). On a flat face a point inside one of its holes stays
    where it is: a second hole on the same centre slid to the first one's rim."""
    import Part

    try:
        if isinstance(face.Surface, Part.Plane):
            plane = face.Surface
            flat = App.Vector(point) - plane.Axis * (App.Vector(point) - plane.Position).dot(
                plane.Axis
            )
            whole = Part.makeFace([face.OuterWire], "Part::FaceMakerBullseye")
            if whole.distToShape(Part.Vertex(flat))[0] < 1e-6:
                return flat
        return App.Vector(face.distToShape(Part.Vertex(App.Vector(point)))[1][0][0])
    except Exception:
        return App.Vector(point)


def _circle(edge):
    """The circle a round edge lies on, or None for any other edge."""
    try:
        curve = edge.Curve
        return curve if curve.TypeId == "Part::GeomCircle" else None
    except Exception:
        return None


def _circle_like(base, edge):
    """'EdgeN' of `base` on the same circle as the round `edge` (body coordinates), or None."""
    circle = _circle(edge)
    for i, candidate in enumerate(base.Shape.Edges, start=1):
        other = _circle(candidate)
        if (
            other is not None
            and (other.Center - circle.Center).Length < 1e-6
            and abs(other.Radius - circle.Radius) < 1e-6
            and abs(other.Axis.dot(circle.Axis)) > 1 - 1e-9
        ):
            return "Edge%d" % i
    return None


def base_edge_like(base, edge):
    """'EdgeN' of `base` that is the same straight edge as `edge` (body coordinates) or the
    longer edge it lies on (an edge of the part the hole cut in two)."""
    if base is None or base.Shape.isNull():
        return None
    if _circle(edge) is not None:
        return _circle_like(base, edge)
    ends = [v.Point for v in edge.Vertexes]
    if len(ends) < 2 or edge.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment"):
        return None
    import Part

    for i, candidate in enumerate(base.Shape.Edges, start=1):
        other = [v.Point for v in candidate.Vertexes]
        if len(other) < 2 or abs(candidate.Length - edge.Length) > 1e-6:
            continue
        same = (other[0] - ends[0]).Length < 1e-6 and (other[-1] - ends[-1]).Length < 1e-6
        swapped = (other[0] - ends[-1]).Length < 1e-6 and (other[-1] - ends[0]).Length < 1e-6
        if same or swapped:
            return "Edge%d" % i
    for i, candidate in enumerate(base.Shape.Edges, start=1):
        if candidate.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment"):
            continue
        try:
            if all(candidate.distToShape(Part.Vertex(p))[0] < 1e-6 for p in ends):
                return "Edge%d" % i
        except Exception:
            continue
    return None


# -- the helper sketch (Single Hole) -----------------------------------------------------------
def _origin_plane(body, role="XY_Plane"):
    for feature in body.Origin.OriginFeatures:
        if (getattr(feature, "Role", "") or feature.Name).startswith(role):
            return feature
    raise HoleError("The body has no %s." % role)  # no-tr (never seen)


def _history(feature):
    """The steps before `feature` in its body, newest first (its BaseFeature chain)."""
    seen = set()
    obj = getattr(feature, "BaseFeature", None)
    while obj is not None and obj.Name not in seen:
        seen.add(obj.Name)
        yield obj
        obj = getattr(obj, "BaseFeature", None)


MOVING_STEPS = ("MoveCopy", "Align", "Scale")  # Fission180Type of steps that move the solid


def moves_solid(step):
    """True for a step that moves, turns or scales its body's whole solid (Move/Copy, Align,
    Scale): every face after it is that step's own, even one that still lies in the plane it
    lay in before (a part moved along its top face). A sketch on such a face hangs on the
    step, so it goes along when the step is edited to lift or tilt the part (Fusion: the
    sketch is on the moved face); on the face before the move it stayed behind."""
    return getattr(step, "Fission180Type", "") in MOVING_STEPS


def earliest_face(base, face_name, point, same_outline=False):
    """(step, 'FaceN'): the earliest step in `base`'s history that already has the flat face
    `face_name` of `base` where `point` (body coordinates) is: the step that made the face,
    not the hole drilled in it just before. A hole hangs its sketch (and its To target) on
    that step, so suppressing, deleting or editing an unrelated earlier hole leaves it alone,
    as in Fusion; a step that moved the face (Press Pull, a taller extrude) stops the search,
    and so does a step that moved the whole solid (Move, Align, Scale: see moves_solid) or
    the start of the body (a copied body's first step: its base lies outside the body).
    same_outline: an earlier step's face counts only with the same outer boundary (holes
    inside it may differ): a sketch projects the face's edges (sketch_auto_project), and a
    later step that reshaped the face (a Draft tilting its walls, a fillet round it) left
    the earlier face larger or another shape (Luca, 2026-10-23: the top of a drafted block
    projected as the block before the Draft).
    Only the reference goes back to the earlier step: the design is still shown and built as
    it is now (sketch_ui.show_design_at; Luca: "sketching on an edited object will revert it
    to a previous state")."""
    return earliest_faces(base, face_name, point)[1 if same_outline else 0]


def earliest_faces(base, face_name, point):
    """(earliest_face(...), earliest_face(..., same_outline=True)): the history read once."""
    try:
        face = base.Shape.getElement(face_name)
    except Exception:
        return (base, face_name), (base, face_name)
    if not flat_faces.flat(face):
        return (base, face_name), (base, face_name)
    normal = face_normal_at(face, point)
    best = alike = (base, face_name)
    same = True  # the outline, in every step so far
    body = owner_body(base)
    newer = base
    for obj in _history(base):
        if moves_solid(newer) or owner_body(obj) is not body:
            break
        newer = obj
        try:
            if obj.Shape.isNull():
                break
            shape = obj.Shape
            name = flat_faces.near_number(shape, best[1], point, normal)
            if name is None:
                name = base_face_at(obj, point, normal_hint=normal, loose=0.0)
            if name is None:
                break
            other = shape.getElement(name)
        except Exception:
            break
        if not flat_faces.flat(other):
            break
        if face_normal_at(other, point).dot(normal) < 1.0 - 1e-9:
            break
        best = (obj, name)
        same = same and same_outer_boundary(face, other)
        if same:
            alike = best
    return best, alike


def same_outer_boundary(a, b, tol=1e-6):
    """Two flat faces in one plane bounded by the same outer wire (what lies inside may
    differ: a hole drilled in one of them). Compared by the wire's length, its box and
    the area it encloses."""
    import Part

    try:
        wa, wb = a.OuterWire, b.OuterWire
        if abs(wa.Length - wb.Length) > tol * max(1.0, wa.Length):
            return False
        ba, bb = wa.BoundBox, wb.BoundBox
        box_a = (ba.XMin, ba.YMin, ba.ZMin, ba.XMax, ba.YMax, ba.ZMax)
        box_b = (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)
        if any(abs(x - y) > 1e-4 for x, y in zip(box_a, box_b)):
            return False
        area_a, area_b = Part.Face(wa).Area, Part.Face(wb).Area
        return abs(area_a - area_b) <= tol * max(1.0, area_a)
    except Exception:
        return False


def earliest_edge(base, edge_name):
    """(step, 'EdgeN'): the earliest step in `base`'s history with the same straight edge
    (or the longer edge it lies on): a reference measured from it then does not depend on
    the holes drilled in between (see earliest_face; a step that moves the solid or the
    start of the body stops it too)."""
    try:
        edge = base.Shape.getElement(edge_name)
    except Exception:
        return base, edge_name
    best = (base, edge_name)
    body = owner_body(base)
    newer = base
    for obj in _history(base):
        if moves_solid(newer) or owner_body(obj) is not body:
            break
        newer = obj
        try:
            name = base_edge_like(obj, edge)
        except Exception:
            name = None
        if name is None:
            break
        best = (obj, name)
    return best


def _attach(sketch, body, base, face_name, point, hole=None):
    """Put the sketch flat on the face (planar faces: parametric attachment, the sketch
    follows the face, on the step that made it: earliest_face). On a curved face the sketch
    is tangent to the face at `point` (body coordinates), its normal the face's outward
    normal there, and it keeps that spot on the face when the face changes later (a hidden
    HoleOnFace helper: cylinders, cones, spheres and tori; other faces keep the spot)."""
    face = base.Shape.getElement(face_name)
    point = snap_to_face(face, point)
    if flat_faces.flat(face):
        _drop_follow_face(hole, sketch)
        sketch.AttachmentOffset = App.Placement()
        sketch.AttachmentSupport = [earliest_face(base, face_name, point)]
        sketch.MapMode = "FlatFace"
        sketch.recompute()  # (upright, as a sketch on that face: its X and Y are the dialog's)
        sketch.AttachmentOffset = sketch_upright.offset(sketch.Placement.Rotation)
        return "planar"
    normal = face_normal_at(face, point)
    rotation = App.Rotation(Z, normal)
    sketch.AttachmentSupport = [(_origin_plane(body), "")]
    sketch.MapMode = "FlatFace"
    if face.Surface.TypeId in CURVED_KINDS and hole is not None:
        _follow_face(hole, sketch, body, base, face_name, face, point)
    else:
        _drop_follow_face(hole, sketch)
        sketch.AttachmentOffset = App.Placement(App.Vector(point), rotation)
    return "curved"


def _sketch_xy(sketch, point):
    """Body coordinates -> (x, y) in the sketch."""
    local = sketch.Placement.inverse().multVec(App.Vector(point))
    return local.x, local.y


def _line_xy(sketch, edge_ref):
    """The reference edge projected into the sketch: ((x1, y1), (x2, y2)) or None."""
    obj, sub = edge_ref
    try:
        edge = obj.Shape.getElement(sub)
    except Exception:
        return None
    if edge.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment"):
        return None
    body = owner_body(sketch)
    owner = owner_body(obj)
    a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    if owner is not body and body is not None:  # another body: through global coordinates
        a, b = body_placement(obj).multVec(a), body_placement(obj).multVec(b)
        a, b = to_local(body, a), to_local(body, b)
    pa, pb = _sketch_xy(sketch, a), _sketch_xy(sketch, b)
    if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 1e-7:
        return None  # the edge stands straight up from the face: it projects to a point
    return pa, pb


def point_line_distance(p, line):
    (x1, y1), (x2, y2) = line
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    return abs((p[0] - x1) * dy - (p[1] - y1) * dx) / length


def check_reference(sketch, edge_ref):
    """None if the edge can be a reference for the hole, else why not."""
    if _line_xy(sketch, edge_ref) is None:
        return tr("Pick a straight edge that does not stand straight up from the face.")
    return None


def is_round_edge(edge_ref):
    """True when a reference is a round edge: the hole is concentric with it."""
    try:
        return _circle(edge_ref[0].Shape.getElement(edge_ref[1])) is not None
    except Exception:
        return False


def _centre_xy(sketch, edge_ref):
    """Where the centre of a round edge lies in the sketch, or None when the edge does not lie
    level with the sketch (its projection would be no circle)."""
    try:
        circle = _circle(edge_ref[0].Shape.getElement(edge_ref[1]))
        normal = sketch.Placement.Rotation.multVec(Z)
        if circle is None or abs(circle.Axis.dot(normal)) < 1 - 1e-6:
            return None
        return _sketch_xy(sketch, circle.Center)
    except Exception:
        return None


def check_concentric(sketch, edge_ref):
    """None if the hole can be concentric with this round edge, else why not."""
    if _centre_xy(sketch, edge_ref) is None:
        return tr("Pick a round edge that runs level with the face the hole is on.")
    return None


def concentric(hole):
    """(obj, "EdgeN") of the round edge a Single Hole is concentric with, or None."""
    sketch = helper_sketch(hole)
    if sketch is None or not any(c.Name == CONCENTRIC for c in sketch.Constraints):
        return None
    for obj, subs in sketch.ExternalGeometry:
        for sub in subs:
            return obj, sub
    return None


def _parallel(line_a, line_b):
    (ax1, ay1), (ax2, ay2) = line_a
    (bx1, by1), (bx2, by2) = line_b
    cross = (ax2 - ax1) * (by2 - by1) - (ay2 - ay1) * (bx2 - bx1)
    la = math.hypot(ax2 - ax1, ay2 - ay1)
    lb = math.hypot(bx2 - bx1, by2 - by1)
    return abs(cross) < 1e-9 * la * lb


CONCENTRIC = "Concentric"  # the constraint that holds a hole at a round edge's centre


def _rebuild_sketch(sketch, xy, references, centre=None):
    """The sketch's content: one point at xy, the reference edges projected, a distance
    from the point to each. references: [((obj, "EdgeN"), distance), ...]. `centre`: a round
    edge instead (obj, "EdgeN"), the point held at its centre."""
    import Part
    import Sketcher

    for path, _text in list(sketch.ExpressionEngine):
        # (set_position_formulas puts these on again. Not AttachmentOffset's: it holds the
        # sketch on a curved face, _follow_face)
        if path.lstrip(".").startswith("Constraints."):
            sketch.setExpression(path, None)
    sketch.deleteAllGeometry()
    while len(sketch.ExternalGeometry) > 0:
        sketch.delExternal(len(sketch.ExternalGeometry) - 1)
    sketch.addGeometry(Part.Point(App.Vector(xy[0], xy[1], 0)))
    if centre is not None:
        sketch.addExternal(centre[0].Name, centre[1])
        index = sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -3, 3))
        sketch.renameConstraint(index, CONCENTRIC)
        return
    for i, (ref, distance) in enumerate(references):
        obj, sub = ref
        sketch.addExternal(obj.Name, sub)
        index = sketch.addConstraint(
            Sketcher.Constraint("Distance", 0, 1, -3 - i, max(float(distance), 1e-6))
        )
        sketch.renameConstraint(index, "Reference%d" % (i + 1))


def hole_xy(hole):
    """(x, y) of a Single Hole's point in its sketch."""
    sketch = helper_sketch(hole)
    if sketch is None or sketch.GeometryCount == 0:
        return None
    p = sketch.getPoint(0, 1)
    return p.x, p.y


def hole_point(hole):
    """Body coordinates of a Single Hole's centre on its face, or None."""
    sketch = helper_sketch(hole)
    xy = hole_xy(hole)
    if sketch is None or xy is None:
        return None
    return sketch.Placement.multVec(App.Vector(xy[0], xy[1], 0))


def placed_face(hole):
    """(base feature, 'FaceN') a Single Hole sits on, or None."""
    return _ref_load(hole.Document, load_meta(hole).get("face"))


def on_flat_face(hole):
    """True when a Single Hole sits on a flat face (its point moves in the face's plane);
    False on a curved face, where moving it means placing it again on the face."""
    spot = placed_face(hole)
    if spot is None:
        return True
    try:
        return flat_faces.flat(spot[0].Shape.getElement(spot[1]))
    except Exception:
        return True


FREEFORM_NOTE = (
    tr("\u26a0 Freeform face (a loft, sweep or patch): the hole is placed square to the face once "
    "and does not follow the face when earlier steps change it. Holes on such shapes are a "
    "known limitation.")
)


def on_freeform_face(hole):
    """True when a Single Hole sits on a face that is neither flat nor a cylinder, cone,
    sphere or torus (a loft, sweep, patch): it is placed once there and does not follow the
    face later (Luca, 2026-10-16: "holes on complex shapes is rough ... call it a
    limitation")."""
    spot = placed_face(hole) if hole is not None else None
    if spot is None:
        return False
    try:
        kind = flat_faces.type_id(spot[0].Shape.getElement(spot[1]))
    except Exception:
        return False
    return kind != "Part::GeomPlane" and kind not in CURVED_KINDS


def references(hole):
    """[((obj, "EdgeN"), distance), ...] of a Single Hole."""
    sketch = helper_sketch(hole)
    if sketch is None:
        return []
    links = []
    for obj, subs in sketch.ExternalGeometry:
        for sub in subs:
            links.append((obj, sub))
    found = []
    for c in sketch.Constraints:
        if c.Name.startswith("Reference") and c.Type == "Distance":
            k = -3 - c.Second
            if 0 <= k < len(links):
                found.append((links[k], c.Value))
    return found


def set_position(hole, base, face_name, point, refs=None, centre=None):
    """Put a Single Hole on `face_name` of `base` at `point` (body coordinates). refs:
    [((obj, "EdgeN"), distance or None), ...]; a None distance takes the distance the point
    has now. Two parallel edges cannot both be references (the second is dropped). `centre`: a
    round edge (obj, "EdgeN") the hole is concentric with, instead of refs; it stays at that
    centre when the edge moves or grows (Fusion: a round edge clicked after the face). Returns
    the hole's (x, y) in its sketch after the references moved it."""
    sketch = helper_sketch(hole)
    if sketch is None:
        raise HoleError(tr("This hole is placed from a sketch; edit that sketch to move it."))
    body = owner_body(hole)
    try:
        face = base.Shape.getElement(face_name)
        point = snap_to_face(face, point)
    except Exception:
        raise HoleError(tr("That face is gone. Click a face of the part."))
    current = sketch.AttachmentSupport
    if flat_faces.flat(face):
        src, src_name = earliest_face(base, face_name, point)
    else:
        src, src_name = None, ""  # a curved face: always placed again (tangent plane)
    same_face = (
        src is not None
        and current
        and current[0][0] is src
        and list(current[0][1]) == [src_name]
        and sketch.MapMode == "FlatFace"
        and sketch_upright.only_turned(sketch.AttachmentOffset)
    )
    if not same_face:
        _attach(sketch, body, base, face_name, point, hole)
        sketch.recompute()
    xy = _sketch_xy(sketch, point)
    if centre is not None:
        if centre[0] is not None and owner_body(centre[0]) is body:
            centre = earliest_edge(centre[0], centre[1])
        why = check_concentric(sketch, centre)
        if why:
            raise HoleError(why)
        xy, refs = _centre_xy(sketch, centre), []
    wanted, lines = [], []
    for ref, distance in refs or []:
        if ref[0] is not None and owner_body(ref[0]) is body:
            ref = earliest_edge(ref[0], ref[1])  # on the step that made the edge
        line = _line_xy(sketch, ref)
        if line is None or any(_parallel(line, other) for other in lines):
            continue
        if distance is None:
            distance = point_line_distance(xy, line)
        wanted.append((ref, distance))
        lines.append(line)
    _rebuild_sketch(sketch, xy, wanted[:2], centre)
    sketch.solve()
    sketch.recompute()  # its shape tells where the hole is (a To extent measures from it)
    meta = load_meta(hole)
    meta["face"] = _ref_json((base, face_name))
    _save_meta(hole, meta)
    return hole_xy(hole)


def move_to(hole, xy):
    """Move a Single Hole's point to (x, y) in its sketch (the centre dragged or typed). The
    reference distances follow, like Fusion's dimensions while you drag."""
    sketch = helper_sketch(hole)
    if sketch is None:
        return
    refs = []
    for ref, _old in references(hole):
        line = _line_xy(sketch, ref)
        if line is not None:
            refs.append((ref, point_line_distance(xy, line)))
    _rebuild_sketch(sketch, xy, refs)
    sketch.solve()
    sketch.recompute()


def set_reference_distance(hole, index, distance):
    """Type a reference distance (index 0 or 1)."""
    sketch = helper_sketch(hole)
    if sketch is None:
        return
    name = "Reference%d" % (index + 1)
    for i, c in enumerate(sketch.Constraints):
        if c.Name == name:
            if distance <= 0:
                raise HoleError(tr("A reference distance must be more than 0."))
            sketch.setDatum(i, App.Units.Quantity("%r mm" % float(distance)))
            sketch.solve()
            sketch.recompute()
            return


# A box of the hole's place in the dialog -> the constraint of its sketch the formula drives
POSITION_FORMULAS = {
    "ref0": "Reference1",
    "ref1": "Reference2",
    "pos_x": "PositionX",
    "pos_y": "PositionY",
}


def _constraint_path(sketch, name):
    for path, _text in sketch.ExpressionEngine:
        if path.lstrip(".") == "Constraints.%s" % name:
            return path
    return None


def position_formulas(hole):
    """{box: formula} of a Single Hole's place that follows a parameter."""
    from . import parameters_core

    sketch = helper_sketch(hole)
    if sketch is None:
        return {}
    engine = dict(sketch.ExpressionEngine)
    found = {}
    for key, name in POSITION_FORMULAS.items():
        path = _constraint_path(sketch, name)
        if path is not None:
            found[key] = parameters_core.from_freecad(engine[path])
    return found


def set_position_formulas(hole, formulas):
    """Formulas for a Single Hole's place, {box: text} (POSITION_FORMULAS; a box left out has
    none): its reference distances, or its X and Y (a distance from the sketch's origin, made
    for it). The hole then moves with the parameter."""
    import Sketcher

    from . import parameters, parameters_core

    sketch = helper_sketch(hole)
    if sketch is None:
        return
    names = parameters.user_names(sketch.Document)
    for key, name in POSITION_FORMULAS.items():
        text = (formulas.get(key) or "").strip()
        path = _constraint_path(sketch, name)
        index = next((i for i, c in enumerate(sketch.Constraints) if c.Name == name), None)
        if not text:
            if path is not None:
                sketch.setExpression(path, None)
            if index is not None and key.startswith("pos"):
                sketch.delConstraint(index)
            continue
        if index is None:
            if not key.startswith("pos"):
                continue  # (that reference is gone)
            point = sketch.getPoint(0, 1)
            kind, value = ("DistanceX", point.x) if key == "pos_x" else ("DistanceY", point.y)
            index = sketch.addConstraint(Sketcher.Constraint(kind, -1, 1, 0, 1, value))
            sketch.renameConstraint(index, name)
            if sketch.solve() != 0:
                sketch.delConstraint(index)
                sketch.solve()
                raise HoleError(
                    tr("The hole's place is set by its distances from the edges: put the formula "
                    "in one of those boxes.")
                )
        sketch.setExpression("Constraints.%s" % name, parameters_core.to_freecad(text, names))
    sketch.solve()
    sketch.recompute()


def drop_orphans(body):
    """Helper sketches whose hole was deleted (timeline Delete keeps a hole's sketch)."""
    doc = body.Document
    for obj in list(body.Group):
        if (
            (is_to_helper(obj) and hole_of_to(obj) is None)
            or (is_helper(obj) and hole_of(obj) is None)
            or (is_on_face_helper(obj) and hole_of_on_face(obj) is None)
        ):
            try:
                body.removeObject(obj)
                doc.removeObject(obj.Name)
            except Exception:
                pass


# -- making holes ------------------------------------------------------------------------------
def _new_hole(body, name):
    hole = body.newObject(TYPE, name)
    hole.Refine = True
    # Points, circles and arcs (FreeCAD's bit mask 1 | 2 | 4): Fusion drills at sketch points
    # and circle centres, whatever FreeCAD's preference for new holes says.
    try:
        hole.BaseProfileType = 7
    except Exception:
        pass
    return hole


def _check_base(base):
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        raise HoleError(tr("A hole needs a solid. Extrude a sketch first."))


def make_single(body, base, face_name, point, options=None, name="Hole", refs=None, centre=None):
    """A Single Hole on face `face_name` of `base` at `point` (body coordinates). refs, centre:
    see set_position."""
    _check_base(base)
    drop_orphans(body)
    sketch = body.newObject(SKETCH_TYPE, "HoleSketch")
    _mark(sketch, SKETCH_ROLE)
    hole = _new_hole(body, name)
    hole.Profile = (sketch, [""])
    _attach(sketch, body, base, face_name, point, hole)
    sketch.recompute()
    body.Tip = hole
    sketch.Label = helper_label(hole)
    _hide(sketch)
    set_position(hole, base, face_name, point, refs, centre)
    apply(hole, dict(options_with_defaults(options), placement="single", flip=False))
    return hole


def sketch_targets(sketch):
    """Sub-elements of a sketch a hole can be drilled at: lone points ('VertexN', not the
    end of a curve) and circles / arcs ('EdgeN', at their centre). Not the circles of the
    face the sketch was made on (Auto project's curves: a hole already in the face, a
    boss standing on it); a circle projected with P counts."""
    shape = sketch.Shape
    found = []
    in_edges = set()
    for edge in shape.Edges:
        for v in edge.Vertexes:
            in_edges.add((round(v.Point.x, 7), round(v.Point.y, 7), round(v.Point.z, 7)))
    face_circles = _auto_circles(sketch)
    for i, edge in enumerate(shape.Edges, start=1):
        if edge.Curve.TypeId == "Part::GeomCircle":
            curve = edge.Curve
            if any(
                (curve.Center - c).Length < 1e-6 and abs(curve.Radius - r) < 1e-6
                for c, r in face_circles
            ):
                continue
            found.append("Edge%d" % i)
    for i, v in enumerate(shape.Vertexes, start=1):
        key = (round(v.Point.x, 7), round(v.Point.y, 7), round(v.Point.z, 7))
        if key not in in_edges:
            found.append("Vertex%d" % i)
    return found


def _auto_circles(sketch):
    """[(centre, radius)] of the circles and arcs Auto project brought into the sketch
    (sketch_auto_project), where the sketch's shape has them."""
    import Part

    try:
        import Sketcher

        from . import sketch_auto_project

        ids = sketch_auto_project.auto_ids(sketch)
        if not ids:
            return []
        found = []
        for geo in list(sketch.ExternalGeo)[2:]:
            if not isinstance(geo, (Part.Circle, Part.ArcOfCircle)):
                continue
            if Sketcher.ExternalGeometryFacade(geo).Id in ids:
                found.append((sketch.Placement.multVec(geo.Center), geo.Radius))
        return found
    except Exception:
        return []


def pick_target(sketch, sub):
    """What a click on a sketch element drills at: a circle or arc -> its edge (centre), a
    point -> that vertex (a curve's end point too, as Fusion's sketch points), None for
    lines and other curves."""
    try:
        element = sketch.Shape.getElement(sub)
    except Exception:
        return None
    if sub.startswith("Edge"):
        return sub if element.Curve.TypeId == "Part::GeomCircle" else None
    if sub.startswith("Vertex"):
        # A circle's seam vertex is not a point the user drew: use the circle.
        for i, edge in enumerate(sketch.Shape.Edges, start=1):
            if edge.Curve.TypeId == "Part::GeomCircle" and edge.isClosed():
                if any(v.isSame(element) for v in edge.Vertexes):
                    return "Edge%d" % i
        return sub
    return None


def drawn_at(sketch, corner):
    """"VertexN" of the point, or the end of a curve, that was drawn in the sketch where `corner` is (a vertex in the
    sketch's own container), or None. Not what was only projected: the part's corners are in every sketch on its face."""
    place, spots = sketch.Placement, []
    for i, geo in enumerate(sketch.Geometry):
        if sketch.getConstruction(i):
            continue
        if geo.TypeId == "Part::GeomPoint":
            spots.append(App.Vector(geo.X, geo.Y, 0))
        elif hasattr(geo, "StartPoint"):
            spots += [geo.StartPoint, geo.EndPoint]
    if any((place.multVec(spot) - corner.Point).Length < SAME_PLACE for spot in spots):
        for i, vertex in enumerate(sketch.Shape.Vertexes, start=1):
            if (vertex.Point - corner.Point).Length < SAME_PLACE:
                return pick_target(sketch, "Vertex%d" % i)
    return None


SAME_PLACE = 1e-5  # mm


def make_from_sketch(body, sketch, subs, options=None, name="Hole"):
    """Holes at sketch points/circles (subs empty: every point and circle of the sketch)."""
    base = body.Tip
    _check_base(base)
    if not (subs or sketch_targets(sketch)):
        raise HoleError(tr("That sketch has no points or circles to drill at."))
    hole = _new_hole(body, name)
    hole.Profile = (sketch, list(subs or []))
    body.Tip = hole
    opts = dict(options_with_defaults(options), placement="sketch")
    if "flip" not in (options or {}):
        opts["flip"] = auto_flip(hole)
    apply(hole, opts)
    return hole


def set_sketch_points(hole, sketch, subs):
    hole.Profile = (sketch, list(subs or []))


def picked_targets(hole):
    """The sketch and sub-elements a From Sketch hole drills at."""
    link = hole.Profile
    if not link:
        return None, []
    return link[0], [s for s in (link[1] or []) if s]


# -- where the holes are -----------------------------------------------------------------------
def centres(hole):
    """[(centre, direction)] in global coordinates: where each hole starts and the way it
    goes into the part."""
    sketch = profile_sketch(hole)
    if sketch is None:
        return []
    subs = [s for s in (hole.Profile[1] or []) if s] if hole.Profile else []
    return spots(sketch, subs, hole.Reversed, owner_body(hole))


def spots(sketch, subs, reversed_, body):
    """[(centre, direction)] (global) of holes drilled from `sketch` at `subs` (none: every
    point and circle of it), the way FreeCAD's Hole drills them (`reversed_`: Reversed)."""
    place = stood.place_of(body) if body is not None else App.Placement()
    normal = sketch.Placement.Rotation.multVec(Z)
    direction = normal * (1.0 if reversed_ else -1.0)
    subs = [s for s in (subs or []) if s] or sketch_targets(sketch)
    found = []
    shape = sketch.Shape
    for sub in subs:
        try:
            element = shape.getElement(sub)
        except Exception:
            continue
        if sub.startswith("Edge"):
            if element.Curve.TypeId != "Part::GeomCircle":
                continue
            point = element.Curve.Center
        else:
            point = element.Point
        found.append((place.multVec(point), place.Rotation.multVec(direction)))
    return found


def auto_flip(hole):
    """True when the holes must go the other way to reach material (a sketch under the
    part): Fusion drills into the part."""
    base = hole.BaseFeature
    if base is None or base.Shape.isNull():
        return False
    sketch = profile_sketch(hole)
    if sketch is None:
        return False
    body = owner_body(hole)
    place = stood.place_of(body).inverse() if body is not None else App.Placement()
    was = hole.Reversed
    hole.Reversed = False
    try:
        spots = centres(hole)
    finally:
        hole.Reversed = was
    eps = 1e-3
    found = []
    for point, direction in spots:
        p = place.multVec(point)
        d = place.Rotation.multVec(direction)
        found.append((p, d))
        ahead = _inside(base.Shape, p + d * eps)
        behind = _inside(base.Shape, p - d * eps)
        if ahead != behind:
            return behind
    # over a hole that is there already (its other end countersunk): the material round it
    # tells (the countersink was cut into the air beside the part)
    for radius in (0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 20.0):
        for p, d in found:
            side = d.cross(App.Vector(1, 0, 0) if abs(d.x) < 0.9 else App.Vector(0, 1, 0))
            side.normalize()
            ahead = behind = 0
            for i in range(8):
                turn = App.Rotation(d, 45.0 * i)
                q = p + turn.multVec(side) * radius
                ahead += _inside(base.Shape, q + d * eps)
                behind += _inside(base.Shape, q - d * eps)
            if ahead != behind:
                return behind > ahead
    return False


def _inside(shape, point):
    try:
        return shape.isInside(point, 1e-7, False)
    except Exception:
        return False


def _axis_hits(shape, start, direction, length):
    """Distances along the ray where it is inside `shape`: [(t_in, t_out), ...]."""
    import Part

    line = Part.makeLine(start, start + direction * length)
    try:
        common = shape.common(line)
    except Exception:
        return []
    spans = []
    for edge in common.Edges:
        a = (edge.Vertexes[0].Point - start).dot(direction)
        b = (edge.Vertexes[-1].Point - start).dot(direction)
        spans.append((min(a, b), max(a, b)))
    return sorted(spans)


def through_length(hole, base=None):
    """How far the first hole runs through material (from its start to where it leaves the
    part for the last time), or 0."""
    base = base if base is not None else hole.BaseFeature
    spots = centres(hole)
    if base is None or base.Shape.isNull() or not spots:
        return 0.0
    body = owner_body(hole)
    inv = stood.place_of(body).inverse() if body is not None else App.Placement()
    point, direction = spots[0]
    p, d = inv.multVec(point), inv.Rotation.multVec(direction)
    reach = base.Shape.BoundBox.DiagonalLength * 2.0 + 1.0
    spans = _axis_hits(base.Shape, p, d, reach)
    return spans[-1][1] if spans else 0.0


def depth_to(hole, ref):
    """The depth that takes the first hole to the face or plane `ref` = (obj, sub)."""
    found = centres(hole)
    if not found:
        raise HoleError(tr("Place the hole first."))
    point, direction = found[0]
    return depth_along(point, direction, ref)


def depth_along(point, direction, ref):
    """How far from `point` along `direction` (global) the face or plane `ref` = (obj, sub)
    is. Raises HoleError when it is not ahead."""
    import Part

    obj, sub = ref
    if obj is None:
        raise HoleError(tr("The face the hole goes to is gone. Pick it again."))
    if obj.TypeId in PLANE_TYPES:
        # Origin and construction planes: an infinite plane through their placement.
        place = stood.place_of(obj)
        return _plane_distance(point, direction, place.Base, place.Rotation.multVec(Z))
    try:
        face = obj.Shape.getElement(sub)
    except Exception:
        raise HoleError(tr("That face no longer exists. Pick the face again."))
    face = face.copy()
    base_place = body_placement(obj)
    if not base_place.isIdentity():
        face.transformShape(base_place.toMatrix())
    if flat_faces.flat(face):
        c = face.Vertexes[0].Point if face.Vertexes else face.CenterOfMass
        return _plane_distance(point, direction, c, face.normalAt(0, 0))
    else:
        reach = face.BoundBox.DiagonalLength + (face.BoundBox.Center - point).Length + 1.0
        line = Part.makeLine(point, point + direction * reach)
        hits = [
            (v.Point - point).dot(direction)
            for v in line.section(face).Vertexes
            if (v.Point - point).dot(direction) > TOL
        ]
        if not hits:
            raise HoleError(tr("The hole does not reach that face. Pick another face."))
        t = min(hits)
    if t <= TOL:
        raise HoleError(tr("That face is not ahead of the hole. Pick a face the hole runs into."))
    return t


def _plane_distance(point, direction, origin, normal):
    denom = direction.dot(normal)
    if abs(denom) < 1e-9:
        raise HoleError(tr("The hole runs parallel to that face and never reaches it."))
    t = (origin - point).dot(normal) / denom
    if t <= TOL:
        raise HoleError(tr("That face is not ahead of the hole. Pick a face the hole runs into."))
    return t


# -- Extents "To": a depth that follows the face -----------------------------------------------
TO_ROLE = "HoleTo"
TO_TYPE = "Part::Part2DObjectPython"


class HoleToDistance:
    """Fusion's Extents "To" keeps the hole ending on its face or plane when an earlier step
    moves that face. FreeCAD's Hole has only a typed depth, so this hidden helper (in the
    body, just before the hole) measures the depth from the hole's start to the face on
    every recompute, and the hole's Depth is an expression on its Distance. Its shape is the
    measured line (hidden). Saved documents store "fission180.hole.HoleToDistance": keep the
    name and the properties stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Hole To", doc)

        # no-tr: begin (what FreeCAD keeps with the property)
        add("App::PropertyLink", "Sketch", "The sketch the hole is drilled from")
        add("App::PropertyStringList", "Spots", "Its points/circles drilled at (none: all)")
        add("App::PropertyBool", "Reversed", "The hole drills the other way (Flip)")
        add("App::PropertyLinkSubGlobal", "Target", "The face or plane the hole goes to")
        add("App::PropertyDistance", "Distance", "The depth to the target (worked out)")
        # no-tr: end
        try:
            obj.setPropertyStatus("Distance", "Output")
        except Exception:
            pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        import Part

        sketch = obj.Sketch
        if sketch is None:
            raise HoleError(tr("The hole's sketch is gone."))
        found = spots(sketch, list(obj.Spots), obj.Reversed, owner_body(obj))
        if not found:
            raise HoleError(tr("The hole has no point to start from."))
        target = obj.Target
        if not target or target[0] is None:
            raise HoleError(tr("The face the hole goes to is gone. Edit the hole and pick it again."))
        subs = [s for s in (target[1] or []) if s]
        point, direction = found[0]
        depth = depth_along(point, direction, (target[0], subs[0] if subs else ""))
        if abs(obj.Distance.Value - depth) > 1e-12:
            obj.Distance = depth
        body = owner_body(obj)
        inverse = stood.place_of(body).inverse() if body is not None else App.Placement()
        a = inverse.multVec(point)
        b = inverse.multVec(point + direction * depth)
        obj.Shape = Part.LineSegment(a, b).toShape()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def is_to_helper(obj):
    return obj is not None and getattr(obj, ROLE, "") == TO_ROLE


def to_helper(hole):
    """The HoleToDistance helper of a hole with Extents To, or None."""
    name = load_meta(hole).get("to_helper")
    obj = hole.Document.getObject(name) if name else None
    return obj if is_to_helper(obj) else None


def hole_of_to(helper):
    """The hole whose depth a To helper drives, or None."""
    for obj in getattr(helper, "InList", []):
        if is_hole(obj) and load_meta(obj).get("to_helper") == helper.Name:
            return obj
    return None


def _follow_to(hole, ref):
    """Make the hole's depth follow the face or plane `ref` (Extents To)."""
    body = owner_body(hole)
    sketch = profile_sketch(hole)
    if body is None or sketch is None:
        return
    helper = to_helper(hole)
    if helper is None:
        helper = hole.Document.addObject(TO_TYPE, "HoleTo")
        HoleToDistance(helper)
        body.insertObject(helper, hole, False)  # just before the hole
        if ROLE not in helper.PropertiesList:
            helper.addProperty("App::PropertyString", ROLE, "Fission180", "", 0)
            helper.setEditorMode(ROLE, 2)
        setattr(helper, ROLE, TO_ROLE)
        if TIMELINE not in helper.PropertiesList:
            helper.addProperty("App::PropertyBool", TIMELINE, "Fission180", "", 4)
        setattr(helper, TIMELINE, False)
        meta = load_meta(hole)
        meta["to_helper"] = helper.Name
        _save_meta(hole, meta)
    if helper.Sketch is not sketch:
        helper.Sketch = sketch
    subs = [s for s in (hole.Profile[1] or []) if s] if hole.Profile else []
    if list(helper.Spots) != subs:
        helper.Spots = subs
    if helper.Reversed != bool(hole.Reversed):
        helper.Reversed = bool(hole.Reversed)
    obj, sub = ref
    current = helper.Target
    if (
        not current
        or current[0] is not obj
        or [s for s in current[1] if s] != ([sub] if sub else [])
    ):
        helper.Target = (obj, [sub] if sub else [])
    label = "%s To" % display_name(hole)  # no-tr
    if helper.Label != label:
        helper.Label = label
    _hide(helper)
    expr = "%s.Distance" % helper.Name
    if dict(hole.ExpressionEngine).get("Depth") != expr:
        hole.setExpression("Depth", expr)


def _drop_to(hole):
    """Extents is no longer To: the depth is the typed one again."""
    helper = to_helper(hole)
    if helper is None:
        return
    if dict(hole.ExpressionEngine).get("Depth", "").startswith(helper.Name + "."):
        hole.setExpression("Depth", None)
    meta = load_meta(hole)
    meta.pop("to_helper", None)
    _save_meta(hole, meta)
    _delete(helper)


# -- a hole on a curved face follows the face ----------------------------------------------------
ON_FACE_ROLE = "HoleOnFace"
ON_FACE_TYPE = "Part::Part2DObjectPython"  # a Body takes only sketch-like helpers
CURVED_KINDS = (
    "Part::GeomCylinder",
    "Part::GeomCone",
    "Part::GeomSphere",
    "Part::GeomToroid",
)


class HoleOnFace:
    """Fusion puts a hole on a curved face square to the face where it was clicked, and the
    hole stays there when an earlier step changes the face (a cylinder made wider). A
    FreeCAD sketch cannot be attached to a curved face, so this hidden helper (in the body,
    just before the hole's sketch) finds the spot again on every recompute: the same surface
    parameters (u, v) on the face (a cylinder: the same angle and height), and the face's
    outward normal there. The hole's sketch takes its AttachmentOffset from "Spot" (an
    expression). When FreeCAD loses the face's name, the nearest face of the same kind is
    used. Saved documents store "fission180.hole.HoleOnFace": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Hole On Face", doc)

        # no-tr: begin (what FreeCAD keeps with the property)
        add("App::PropertyLinkSub", "Face", "The curved face the hole sits on")
        add("App::PropertyFloat", "U", "Surface parameter u of the spot")
        add("App::PropertyFloat", "V", "Surface parameter v of the spot")
        add("App::PropertyString", "Kind", "The face's surface type")
        add("App::PropertyVector", "Last", "Where the spot was last (body coordinates)")
        add("App::PropertyPlacement", "Spot", "The hole's start: on the face, square to it")
        # no-tr: end
        try:
            obj.setPropertyStatus("Spot", "Output")
            obj.setPropertyStatus("Last", "Output")
        except Exception:
            pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        import Part

        link = obj.Face
        if not link or link[0] is None:
            raise HoleError(tr("The face the hole sits on is gone. Edit the hole and click a face."))
        base = link[0]
        name = (list(link[1]) or [""])[0]
        face = None
        try:
            face = base.Shape.getElement(name) if name else None
        except Exception:
            face = None
        if face is None or face.Surface.TypeId != obj.Kind:
            face, name = _refind_curved(base.Shape, obj.Kind, obj.Last)
            if face is None:
                raise HoleError(
                    tr("The curved face the hole sits on is gone. Edit the hole and click a face.")
                )
            obj.Face = (base, [name])  # stop FreeCAD reporting the lost name every time
        point = App.Vector(face.Surface.value(obj.U, obj.V))
        normal = face_normal_at(face, point)
        spot = App.Placement(point, App.Rotation(Z, normal))
        if not obj.Spot.isSame(spot, 1e-12):
            obj.Spot = spot
        if (obj.Last - point).Length > 1e-12:
            obj.Last = point
        obj.Shape = Part.Vertex(point)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _refind_curved(shape, kind, last):
    """(face, "FaceN") of `shape`: the face of surface type `kind` nearest to `last`."""
    import Part

    best = None
    for i, face in enumerate(shape.Faces, start=1):
        if face.Surface.TypeId != kind:
            continue
        try:
            gap = face.distToShape(Part.Vertex(App.Vector(last)))[0]
        except Exception:
            continue
        if best is None or gap < best[0]:
            best = (gap, face, "Face%d" % i)
    if best is None:
        return None, ""
    return best[1], best[2]


def is_on_face_helper(obj):
    return obj is not None and getattr(obj, ROLE, "") == ON_FACE_ROLE


def on_face_helper(hole):
    """The HoleOnFace helper of a Single Hole on a curved face, or None."""
    name = load_meta(hole).get("on_face")
    obj = hole.Document.getObject(name) if name else None
    return obj if is_on_face_helper(obj) else None


def hole_of_on_face(helper):
    """The hole whose sketch a HoleOnFace helper places, or None."""
    for obj in helper.Document.Objects:
        if is_hole(obj) and load_meta(obj).get("on_face") == helper.Name:
            return obj
    return None


def _follow_face(hole, sketch, body, base, face_name, face, point):
    """The hole's sketch keeps its place on the curved face (HoleOnFace)."""
    helper = on_face_helper(hole)
    if helper is None:
        helper = body.Document.addObject(ON_FACE_TYPE, "HoleOnFace")
        HoleOnFace(helper)
        body.insertObject(helper, sketch, False)  # just before the hole's sketch
        _mark(helper, ON_FACE_ROLE)
        if TIMELINE not in helper.PropertiesList:
            helper.addProperty("App::PropertyBool", TIMELINE, "Fission180", "", 4)
        setattr(helper, TIMELINE, False)
        meta = load_meta(hole)
        meta["on_face"] = helper.Name
        _save_meta(hole, meta)
    u, v = face.Surface.parameter(App.Vector(point))
    helper.Face = (base, [face_name])
    helper.U, helper.V = float(u), float(v)
    helper.Kind = face.Surface.TypeId
    helper.Last = App.Vector(point)
    helper.Label = "%s Spot" % display_name(hole)
    _hide(helper)
    helper.recompute()
    expr = "%s.Spot" % helper.Name
    if dict(sketch.ExpressionEngine).get("AttachmentOffset") != expr:
        sketch.setExpression("AttachmentOffset", expr)
    return helper


def _drop_follow_face(hole, sketch):
    """The hole is placed on a flat face (or a face kind the helper does not follow): its
    sketch's offset is plain again and the helper goes."""
    if dict(sketch.ExpressionEngine).get("AttachmentOffset"):
        sketch.setExpression("AttachmentOffset", None)
    helper = on_face_helper(hole) if hole is not None else None
    if helper is None:
        return
    meta = load_meta(hole)
    meta.pop("on_face", None)
    _save_meta(hole, meta)
    _delete(helper)


# -- options <-> the PartDesign::Hole ----------------------------------------------------------
def _set(obj, prop, value):
    """Set a property only when it changes (every write marks the feature for recompute)."""
    current = getattr(obj, prop)
    if hasattr(current, "Value"):
        if abs(current.Value - float(value)) <= 1e-12:
            return
    elif current == value:
        return
    setattr(obj, prop, value)


def designation_of(options):
    d = tables.find(options["standard"], options["designation"])
    if d is None:
        sizes = tables.designations(options["standard"], options["size"])
        d = sizes[0] if sizes else None
    if d is None:
        raise HoleError(tr("Unknown thread size {size}.", size=options["designation"]))
    return d


def taper_of(options):
    """The taper pipe thread a Taper Tapped hole asks for (hole_tables.TaperThread)."""
    found = hole_tables.taper_thread(options["taper_kind"], options["taper_size"])
    if found is None:
        sizes = hole_tables.taper_sizes(options["taper_kind"])
        found = hole_tables.taper_thread(options["taper_kind"], sizes[0]) if sizes else None
    if found is None:
        raise HoleError(tr("Unknown pipe thread {size}.", size=options["taper_size"]))
    return found


def fastener_of(options):
    """The clearance hole's fastener type (hole_tables.Fastener) for its hole type, or None."""
    wanted = hole_tables.fastener(options["standard"], options.get("fastener") or "")
    usable = hole_tables.fasteners(options["standard"], options["hole_type"])
    if wanted in usable:
        return wanted
    return usable[0] if usable else None


def with_fastener_head(options):
    """The options with a clearance hole's counterbore or countersink sized for its
    fastener's head (hole_tables.head_cut): Fusion fills them in when the fastener, the size
    or the hole type changes (they can still be typed over afterwards). Other holes, and
    sizes the fastener has no head data for, come back unchanged."""
    o = options_with_defaults(options)
    if o["tap_type"] != "clearance" or o["hole_type"] == "simple":
        return o
    found = fastener_of(o)
    cut = hole_tables.head_cut(o["standard"], found.key, o["size"]) if found else None
    if cut is None or cut["hole_type"] != o["hole_type"]:
        return o
    o["fastener"] = found.key
    o["expressions"] = dict(o.get("expressions") or {})
    if cut["hole_type"] == "counterbore":
        o["cbore_diameter"] = cut["diameter"]
        o["cbore_depth"] = cut["depth"]
        for key in ("cbore_diameter", "cbore_depth"):
            o["expressions"].pop(key, None)
    else:
        o["csink_diameter"] = cut["diameter"]
        o["csink_angle"] = cut["angle"]
        for key in ("csink_diameter", "csink_angle"):
            o["expressions"].pop(key, None)
    return o


def _set_taper(hole, taper):
    """FreeCAD's Hole tapers its wall by TaperedAngle (90 = straight)."""
    if taper is None:
        if hole.Tapered:
            hole.Tapered = False
        return
    if not hole.Tapered:
        hole.Tapered = True
    _set(hole, "TaperedAngle", 90.0 - hole_tables.TAPER_HALF_ANGLE)


def _model_taper(hole, taper):
    """A pipe thread cut for real by FreeCAD's Hole: its taper helix with the thread laid where
    the standard has it at the opening. (FreeCAD then works a drill diameter out of its own
    table: hold_taper puts the thread's minor diameter back.)"""
    series, size = taper.freecad
    _set(hole, "ThreadType", series)
    _set(hole, "ThreadSize", size)
    if not hole.Threaded:
        hole.Threaded = True
    _set(hole, "ThreadDirection", "Right")
    _set(hole, "ModelThread", True)
    if not hole.UseCustomThreadClearance:
        hole.UseCustomThreadClearance = True
    _set(hole, "CustomThreadClearance", taper.crest - hole.ThreadDiameter.Value)


def _tell_drawings(hole):
    """The views of its body draw the light copy from the next recompute on (drawing_light.prepare)."""
    from . import drawing_light

    try:
        way = stood.place_of(hole.Profile[0]).Rotation.multVec(App.Vector(0, 0, 1))
        drawing_light.prepare(owner_body(hole), [way])
    except Exception:
        pass  # (a hole still being made: it is on no drawing)


def modeled_taper(hole):
    """The pipe thread (hole_tables.TaperThread) `hole` cuts for real, or None."""
    if not (getattr(hole, "Tapered", False) and hole.Threaded and hole.ModelThread):
        return None
    meta = load_meta(hole)
    if meta.get("tap_type") != "taper":
        return None
    return hole_tables.taper_thread(meta.get("taper_kind"), meta.get("taper_size"))


def _set_class_clearance(hole, designation, options):
    """A modeled thread in the middle of its class's tolerance zone (Fusion follows the
    class): FreeCAD's Hole moves the thread and the tap drill out by CustomThreadClearance."""
    modeled = options["tap_type"] == "tapped" and bool(options["modeled"])
    if "UseCustomThreadClearance" not in hole.PropertiesList:
        return
    if not modeled:
        if hole.UseCustomThreadClearance:
            hole.UseCustomThreadClearance = False
        return
    zone = tables.class_zone(designation, options["thread_class"], True)
    if not hole.UseCustomThreadClearance:
        hole.UseCustomThreadClearance = True
    _set(hole, "CustomThreadClearance", max(0.0, zone["shift"]))


def rests(hole):
    """The body has nothing at this step now (what the hole is in is switched off)."""
    base = hole.BaseFeature
    return base is None or base.Shape.isNull()


def apply(hole, options):
    """Write the Fusion options onto the PartDesign::Hole (and remember the rest)."""
    if not rests(hole) or options_with_defaults(options)["extent"] != "all":
        return _apply(hole, options, False)
    # FreeCAD measures the part at every write to a through hole, and with no part there each one
    # failed half done: it has a depth while it is written, and goes through again at the end
    _set(hole, "DepthType", "Dimension")
    try:
        _apply(hole, options, True)
    finally:
        try:
            hole.DepthType = "ThroughAll"
        except ValueError:  # (written all the same; the depth comes with the part)
            pass


def _apply(hole, options, resting):
    o = options_with_defaults(options)
    for key, allowed in (
        ("extent", EXTENTS),
        ("hole_type", HOLE_TYPES),
        ("tap_type", TAP_TYPES),
        ("drill_point", DRILL_POINTS),
    ):
        if o[key] not in allowed:
            raise HoleError("%s must be one of %s" % (key, ", ".join(allowed)))  # no-tr (a mistake in our code)
    tap = o["tap_type"]
    pitch = 0.0
    taper = None
    if tap == "taper":
        # Fusion's Taper Tapped: the hole starts at the pipe thread's minor diameter and
        # narrows 1 in 16. The thread is cosmetic as in Fusion, or cut (Modeled; G-46).
        taper = taper_of(o)
        pitch = taper.pitch
        if o["modeled"]:
            _model_taper(hole, taper)
        else:
            _set(hole, "ThreadType", "None")
            if hole.Threaded:
                hole.Threaded = False
        _set(hole, "Diameter", taper.minor)
        if not o["modeled"] and getattr(hole, "UseCustomThreadClearance", False):
            hole.UseCustomThreadClearance = False
    elif tap == "simple":
        _set(hole, "ThreadType", "None")
        if hole.Threaded:
            hole.Threaded = False
        if o["diameter"] <= 0:
            raise HoleError(tr("The diameter must be more than 0."))
        _set(hole, "Diameter", o["diameter"])
    else:
        d = designation_of(o)
        pitch = d.pitch
        _set(hole, "ThreadType", d.series)
        _set(hole, "ThreadSize", d.freecad)
        if tap == "clearance":
            if hole.Threaded:
                hole.Threaded = False
            _set(hole, "ThreadFit", tables.clearance_fit(d.series, o["fit"]))
        else:
            if not hole.Threaded:
                hole.Threaded = True
            _set(hole, "ThreadClass", tables.freecad_class(d.series, o["thread_class"]))
            _set(hole, "ThreadDirection", "Left" if o["direction"] == "left" else "Right")
            _set(hole, "ModelThread", bool(o["modeled"]))
            if o["modeled"]:
                _tell_drawings(hole)
        _set_class_clearance(hole, d, o)
    _check_cut(o, hole.Diameter.Value)
    _set_taper(hole, taper)
    _set(hole, "Reversed", bool(o["flip"]) and placement_of(hole) == "sketch")
    if o["extent"] == "all" and taper is not None:
        _drop_to(hole)
        _set(hole, "DepthType", "Dimension")
        _set(hole, "Depth", _through_taper(hole, taper))
    elif o["extent"] == "all":
        _drop_to(hole)
        if not resting:
            _set(hole, "DepthType", "ThroughAll")
    else:
        if o["extent"] == "to":
            if not o.get("to"):
                raise HoleError(tr("Pick the face or plane the hole goes to."))
            depth = depth_to(hole, o["to"])
            o["depth"] = depth
        else:
            depth = float(o["depth"])
        if depth <= 0:
            raise HoleError(tr("The depth must be more than 0."))
        _set(hole, "DepthType", "Dimension")
        _set(hole, "Depth", depth)
        if o["extent"] == "to":
            _follow_to(hole, o["to"])  # the depth follows the face from now on
        else:
            _drop_to(hole)
    _set(hole, "DrillPoint", "Angled" if o["drill_point"] == "angle" else "Flat")
    if o["drill_point"] == "angle":
        if not 0 < o["drill_angle"] < 180:
            raise HoleError(tr("The drill point angle must be between 0 and 180 degrees."))
        _set(hole, "DrillPointAngle", o["drill_angle"])
    if tap == "tapped":
        if o["full_tap"] and not (o["extent"] == "all" and o["modeled"]):
            _set(hole, "ThreadDepthType", "Hole Depth")  # no-tr
        else:
            if o["full_tap"]:
                # A through hole: a modeled thread as long as the part is thick, not as long
                # as FreeCAD's through-all length (twice the part's size: far too slow).
                length = through_length(hole) + pitch
                if resting:  # (as long as it was, until apply is called with the part there)
                    length = hole.ThreadDepth.Value or pitch
            else:
                length = float(o["tap_depth"])
                if length <= 0:
                    raise HoleError(tr("The tap depth must be more than 0."))
            _set(hole, "ThreadDepthType", "Dimension")
            _set(hole, "ThreadDepth", length)
    elif taper is not None and o["modeled"]:
        if o["extent"] == "all":
            _set(hole, "ThreadDepthType", "Dimension")
            _set(hole, "ThreadDepth", min(through_length(hole) + pitch, hole.Depth.Value))
        else:
            _set(hole, "ThreadDepthType", "Hole Depth")  # no-tr
    if taper is not None:
        _set(hole, "Diameter", taper.minor)
    kind = o["hole_type"]
    if kind == "simple":
        _set(hole, "HoleCutType", "None")
    elif kind == "counterbore":
        _set(hole, "HoleCutType", "Counterbore")
        _set(hole, "HoleCutDiameter", o["cbore_diameter"])
        _set(hole, "HoleCutDepth", o["cbore_depth"])
    else:
        _set(hole, "HoleCutType", "Countersink")
        _set(hole, "HoleCutCountersinkAngle", o["csink_angle"])
        _set(hole, "HoleCutDiameter", o["csink_diameter"])
    _apply_formulas(hole, o)
    meta = load_meta(hole)
    meta.update(
        {
            "v": 1,
            "placement": placement_of(hole),
            "extent": o["extent"],
            "to": _ref_json(o.get("to")),
            "fit": o["fit"],
            "fastener": (
                (fastener_of(o).key if fastener_of(o) is not None else "")
                if tap == "clearance"
                else o.get("fastener", "")
            ),
            "taper_kind": o["taper_kind"],
            "taper_size": taper.size if taper is not None else o["taper_size"],
            "thread_class": o["thread_class"],
            "full_tap": bool(o["full_tap"]),
            "tap_depth": float(o["tap_depth"]),
            "tap_type": tap,
            "standard": o["standard"],
            "designation": o["designation"],
            "user_flip": bool(o.get("user_flip", meta.get("user_flip", False))),
        }
    )
    _save_meta(hole, meta)
    sync_label(hole)


def goes_through(hole):
    """True for a hole with the extent All (a taper pipe hole has a depth: _through_taper)."""
    if hole.DepthType == "ThroughAll":
        return True
    meta = load_meta(hole)
    return meta.get("extent") == "all" and meta.get("tap_type") == "taper"


def follow_through(doc):
    """A modeled thread all the way through ends where the part ends now: it stayed as long as the part
    was thick when the hole was made, and stopped 7.5 mm into a plate that became 20 mm thick. True when
    one changed (the caller recomputes)."""
    changed = False
    for obj in doc.Objects:
        if obj.TypeId != "PartDesign::Hole" or not obj.ModelThread or obj.ThreadDepthType != "Dimension":
            continue
        meta = load_meta(obj)
        if not meta.get("full_tap") or not goes_through(obj) or rests(obj) or getattr(obj, "Suppressed", False):
            continue
        taper = meta.get("tap_type") == "taper"
        found = (
            hole_tables.taper_thread(meta.get("taper_kind"), meta.get("taper_size"))
            if taper
            else tables.from_freecad(obj.ThreadType, obj.ThreadSize)
        )
        length = through_length(obj)
        if length <= 0 or found is None:
            continue
        length += found.pitch
        if taper:
            length = min(length, obj.Depth.Value)
        if abs(obj.ThreadDepth.Value - length) > 1e-6:
            obj.ThreadDepth = length
            changed = True
    return changed


def _through_taper(hole, taper):
    """The depth of a taper pipe hole through the part. It narrows as it goes, and FreeCAD's
    through-all (twice the part's size) went past the point where nothing is left of it: 1/8
    NPT, the first size, failed in a 60 mm part. As deep as the size allows instead, so the
    hole still goes through when the part gets a little thicker."""
    most = 0.95 * taper.minor / 2.0 / math.tan(math.radians(hole_tables.TAPER_HALF_ANGLE))
    if through_length(hole) > most:
        raise HoleError(
            tr("This part is too thick here: a {size} hole narrows to nothing before it is through. "
            "Pick a bigger size, or give it a depth.", size=taper.size)
        )
    return most


def _check_cut(options, diameter):
    """Raise HoleError for a counterbore or countersink FreeCAD answers with "command not
    done", or leaves out without a word."""
    kind = options["hole_type"]
    if kind == "simple":
        return
    wide = float(options["cbore_diameter" if kind == "counterbore" else "csink_diameter"])
    if abs(wide - diameter) < 1e-6:
        raise HoleError(
            tr("The counterbore must be wider than the hole.")
            if kind == "counterbore"
            else tr("The countersink must be wider than the hole.")
        )
    if kind == "countersink":
        if not 0 < float(options["csink_angle"]) < 180:
            raise HoleError(tr("The countersink angle must be between 0 and 180 degrees."))
        return
    deep = float(options["cbore_depth"])
    if deep <= 0:
        raise HoleError(tr("The counterbore depth must be more than 0."))
    if options["extent"] == "distance" and abs(deep - float(options["depth"])) < 1e-6:
        raise HoleError(
            tr("The counterbore is as deep as the hole. Make the hole deeper or the counterbore "
            "shallower.")
        )


def active_formulas(options):
    """{property: formula} of the formulas typed in fields that are in use with these
    options (see FORMULAS)."""
    o = options
    used = set()
    if o["extent"] == "distance":
        used.add("depth")
    if o["tap_type"] == "simple":
        used.add("diameter")
    if o["hole_type"] == "counterbore":
        used |= {"cbore_diameter", "cbore_depth"}
    elif o["hole_type"] == "countersink":
        used |= {"csink_diameter", "csink_angle"}
    if o["drill_point"] == "angle" and o["extent"] != "all":
        used.add("drill_angle")
    if o["tap_type"] == "tapped" and not o["full_tap"]:
        used.add("tap_depth")
    found = {}
    for key, text in (o.get("expressions") or {}).items():
        if key in used and key in FORMULAS and text:
            found[FORMULAS[key]] = text
    return found


def _apply_formulas(hole, options):
    """Put the formulas typed in the dialog on the hole's properties (FreeCAD expressions,
    so the hole follows a parameter later) and take away those no longer typed."""
    from . import parameters, parameters_core

    wanted = active_formulas(options)
    names = parameters.user_names(hole.Document)
    engine = dict(hole.ExpressionEngine)
    for prop in sorted(set(FORMULAS.values())):
        if prop == "Depth" and options["extent"] == "to":
            continue  # the To helper drives it
        text = wanted.get(prop)
        if text:
            expr = parameters_core.to_freecad(text, names)
            if engine.get(prop) != expr:
                hole.setExpression(prop, expr)
        elif prop in engine:
            hole.setExpression(prop, None)


def formulas_of(hole, options):
    """{value field: formula} of an existing hole (the fields its expressions belong to)."""
    from . import parameters_core

    try:
        engine = dict(hole.ExpressionEngine)
    except Exception:
        return {}
    found = {}
    for key, prop in FORMULAS.items():
        expr = engine.get(prop)
        if not expr:
            continue
        if key == "depth" and options["extent"] == "to":
            continue  # driven by the To helper, not typed
        if key.startswith("cbore") and options["hole_type"] != "counterbore":
            continue
        if key.startswith("csink") and options["hole_type"] != "countersink":
            continue
        found[key] = parameters_core.from_freecad(expr)
    return found


def _walls(faces):
    """[(a point of its axis, the axis, radius)] of the round ones."""
    found = [face.Surface for face in faces if face.Surface.TypeId == "Part::GeomCylinder"]
    return [(wall.Center, wall.Axis, wall.Radius) for wall in found]


def _wall_there(hole):
    """True when the part has a new round wall around one of the hole's centres: the hole met it. (False says nothing.)"""
    gone, new = shape_checks.changed_faces(hole.BaseFeature.Shape, hole.Shape)
    old = _walls(gone)  # (a wall that was there and is another face now is none of the hole's)
    walls = [w for w in _walls(new) if not any(abs(w[2] - o[2]) < 1e-6 and _off(o[0], w[0], w[1]) < 1e-6 for o in old)]
    if not walls:
        return False
    body = owner_body(hole)
    place = stood.place_of(body) if body is not None else App.Placement()
    for centre, way in centres(hole):
        for point, axis, _radius in walls:
            point, axis = place.multVec(point), place.Rotation.multVec(axis)
            if axis.cross(way).Length < 1e-6 and _off(centre, point, axis) < 1e-5:
                return True
    return False


def _off(point, on, axis):
    """How far `point` is from the line through `on` along `axis` (of length 1)."""
    return (point - on).cross(axis).Length


def misses(hole):
    """True when a computed hole takes nothing away from the part (it was moved off it)."""
    base = hole.BaseFeature
    try:
        if base is None or base.Shape.isNull() or hole.Shape.isNull():
            return False
        if _wall_there(hole):
            return False  # (measuring a big part twice took 1.2 s of opening the dialog, 0.6 s of each value typed)
        # (each shape's volume once: the part's stays the same while the dialog is open)
        before, grown = shape_checks.volume(base.Shape), shape_checks.grown(base.Shape, hole.Shape)
    except Exception:
        return False
    return -grown <= 1e-9 * max(1.0, abs(before))


def read(hole):
    """The Fusion options of an existing hole (Fission 180's or one made in FreeCAD)."""
    o = dict(DEFAULTS)
    meta = load_meta(hole)
    o["placement"] = placement_of(hole)
    o["flip"] = bool(hole.Reversed)
    o["user_flip"] = bool(meta.get("user_flip", False))
    if goes_through(hole):
        o["extent"] = "all"
    else:
        o["extent"] = "to" if meta.get("extent") == "to" else "distance"
        o["depth"] = hole.Depth.Value
        if o["extent"] == "to":
            o["to"] = _ref_load(hole.Document, meta.get("to"))
            helper = to_helper(hole)
            if helper is not None and helper.Target and helper.Target[0] is not None:
                # The face as the helper follows it now (FreeCAD keeps its name current).
                subs = [x for x in helper.Target[1] if x]
                o["to"] = (helper.Target[0], subs[0] if subs else "")
            if o["to"] is None:
                o["extent"] = "distance"
    o["drill_point"] = "angle" if hole.DrillPoint == "Angled" else "flat"
    o["drill_angle"] = hole.DrillPointAngle.Value
    cut = hole.HoleCutType
    if cut == "None":
        o["hole_type"] = "simple"
    elif cut in COUNTERSINK_CUTS:
        o["hole_type"] = "countersink"
        o["csink_diameter"] = hole.HoleCutDiameter.Value
        o["csink_angle"] = hole.HoleCutCountersinkAngle.Value
    else:
        o["hole_type"] = "counterbore"
        o["cbore_diameter"] = hole.HoleCutDiameter.Value
        o["cbore_depth"] = hole.HoleCutDepth.Value
    series = hole.ThreadType
    o["diameter"] = hole.Diameter.Value
    o["fastener"] = meta.get("fastener", "") or ""
    o["taper_kind"] = meta.get("taper_kind", o["taper_kind"])
    o["taper_size"] = meta.get("taper_size", o["taper_size"])
    if meta.get("tap_type") == "taper" and bool(getattr(hole, "Tapered", False)):
        o["tap_type"] = "taper"
        o["modeled"] = bool(hole.Threaded and hole.ModelThread)
    elif series == "None" or series not in tables.TABLES:
        o["tap_type"] = "simple"
    else:
        d = tables.from_freecad(series, hole.ThreadSize)
        if d is not None:
            o["standard"] = d.standard
            o["size"] = d.size
            o["designation"] = d.label
        if hole.Threaded:
            o["tap_type"] = "tapped"
            o["thread_class"] = hole.ThreadClass
            remembered = meta.get("thread_class")
            if remembered in tables.classes(o["standard"], True):
                o["thread_class"] = remembered
            o["direction"] = "left" if hole.ThreadDirection == "Left" else "right"
            o["modeled"] = bool(hole.ModelThread)
            if hole.ThreadDepthType == "Hole Depth":
                o["full_tap"] = True
            else:
                o["full_tap"] = bool(meta.get("full_tap", False)) and o["extent"] == "all"
                o["tap_depth"] = float(meta.get("tap_depth", hole.ThreadDepth.Value))
                if not o["full_tap"]:
                    o["tap_depth"] = hole.ThreadDepth.Value
        else:
            o["tap_type"] = "clearance"
            o["fit"] = tables.fit_from_freecad(series, hole.ThreadFit)
    o["expressions"] = formulas_of(hole, o)
    return o


def thread_pitch(hole):
    if hole.ThreadType in tables.TABLES:
        d = tables.from_freecad(hole.ThreadType, hole.ThreadSize)
        if d is not None:
            return d.pitch
    return 0.0


def cosmetic_threads(hole):
    """Where a tapped hole that is not modeled has its thread (drawn as a cosmetic thread):
    [{"start", "direction" (global), "radius" (drilled), "major", "length", "pitch",
    "left"}], or [] for any other hole. A Taper Tapped hole's pipe thread (not Modeled): drawn at its size at the opening, the hole's whole depth."""
    taper = None
    meta = load_meta(hole)
    if meta.get("tap_type") == "taper" and bool(getattr(hole, "Tapered", False)):
        taper = hole_tables.taper_thread(meta.get("taper_kind"), meta.get("taper_size"))
        if taper is None or (hole.Threaded and hole.ModelThread):
            return []
        major, pitch = taper.major / 2.0, taper.pitch
    else:
        if not hole.Threaded or hole.ModelThread or hole.ThreadType not in tables.TABLES:
            return []
        d = tables.from_freecad(hole.ThreadType, hole.ThreadSize)
        if d is None:
            return []
        major, pitch = d.diameter / 2.0, d.pitch
    if taper is not None:
        length = through_length(hole) if goes_through(hole) else hole.Depth.Value
    elif hole.ThreadDepthType == "Dimension":
        length = hole.ThreadDepth.Value
    elif goes_through(hole):
        length = through_length(hole)
    else:
        length = hole.Depth.Value
    found = []
    for centre, direction in centres(hole):
        found.append(
            {
                "start": centre,
                "direction": direction,
                "radius": hole.Diameter.Value / 2.0,
                "major": major,
                "length": length,
                "pitch": pitch,
                "left": hole.ThreadDirection == "Left" and taper is None,
            }
        )
    return found


# -- removing ----------------------------------------------------------------------------------
def _delete(obj):
    doc = obj.Document
    body = owner_body(obj)
    try:
        if body is not None:
            body.removeObject(obj)
    except Exception:
        pass
    try:
        doc.removeObject(obj.Name)
    except Exception:
        pass


def remove(hole):
    """Delete a hole and the helper sketch Fission 180 made for it."""
    from .extrude_bodies import followers_of, remove_follower

    for follower in followers_of(hole):  # its steps in other bodies go too
        remove_follower(follower)
    body = owner_body(hole)
    base = hole.BaseFeature
    helper = helper_sketch(hole)
    to = to_helper(hole)
    spot = on_face_helper(hole)
    was_tip = body is not None and body.Tip is hole
    _delete(hole)
    if to is not None:
        _delete(to)
    if spot is not None:
        _delete(spot)
    if helper is not None:
        _delete(helper)
    if was_tip and base is not None:
        try:
            body.Tip = base
        except Exception:
            pass
    if was_tip:
        show_tip(body)


def show_tip(body):
    """FreeCAD draws a body through its Tip, and a new feature hides the one before it. A
    hole removed by code (a preview whose face was cleared) left the new Tip hidden: the
    whole part vanished from the view although it was still there."""
    if body is None or not App.GuiUp:
        return
    try:
        tip = body.Tip
        if tip is not None and tip.ViewObject is not None:
            tip.ViewObject.Visibility = True
    except Exception:
        pass  # the body went with an undo or a closed design
