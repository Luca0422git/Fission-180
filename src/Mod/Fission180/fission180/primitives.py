# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Box, Cylinder, Sphere and Torus (SOLID > CREATE) on top of PartDesign. No GUI
code: the dialogs (primitives_ui.py) and the golden-model builder both call this module.

Where a primitive sits, `ref` = (object, sub-element), the plane the user clicked:
  (origin plane, "")      XY / XZ / YZ of a body's origin (App::Plane)
  (datum plane, "")       a construction plane (PartDesign::Plane)
  (feature, "FaceN")      a flat face of a body

Positions and sizes are given in that plane's own frame, the frame FreeCAD's FlatFace
attachment gives it (the same one a sketch on that plane gets): x along the plane's
first axis, y along its second, the height along its normal (out of a face's solid).

Options (dict, see DEFAULTS), lengths in mm:
  box       x, y        first corner clicked
            sx, sy      +1 / -1: the side of the first corner the box goes to
            length      along x (> 0), width along y (> 0)
            height      along the normal, signed: negative goes the other way
  cylinder  x, y        centre; diameter; height (signed)
  sphere    x, y        centre (the sphere's centre lies on the plane); diameter
  torus     x, y        centre (the ring's middle lies on the plane)
            inner_diameter   the circle the torus is measured from
            torus_diameter   thickness of the ring
            position         inside | center | outside: where the ring's section sits
                             against that circle (inside: tangent from the inside...)
  all       operation   join | cut | intersect | new_body | new_component
            expressions {field: formula} typed in the dialog (parameters)

What is built:
  join / new_body   PartDesign::Additive<Kind> attached to the plane (FlatFace) with the
                    position in AttachmentOffset; new_body puts it in a new body (the first
                    solid of an empty body already is a new body), new_component in a new
                    body inside a new component; a Join that touches nothing makes a new
                    body (Fusion never leaves a separate piece in a body)
  cut               PartDesign::Subtractive<Kind>
  intersect         Fission 180's PrimitiveFeature (the body keeps what lies inside)
Changing the operation swaps the step for one of the other kind at the same place in the
timeline. Fusion-only data (the corners as clicked, the operation) is kept as JSON in the
hidden property "Fission180Primitive", so the timeline edit shows the dialog as it was left.
"""

import json

import FreeCAD as App

from . import extrude, stood
from . import primitives_core as core
from . import merge_faces
from . import primitive_sizes, shape_checks
from . import bodies
from .bodies import has_result
from .i18n import tr, trn

KINDS = core.KINDS
OPERATIONS = core.OPERATIONS
POSITIONS = core.POSITIONS
NATIVE = {"box": "Box", "cylinder": "Cylinder", "sphere": "Sphere", "torus": "Torus"}
TITLES = {"box": tr("Box"), "cylinder": tr("Cylinder"), "sphere": tr("Sphere"), "torus": tr("Torus")}
# How a sentence calls the solid a step makes: "This box cannot be built", "Make the box smaller"
WORDS = {
    "box": tr("box", about="noun: the solid a Box makes"),
    "cylinder": tr("cylinder", about="noun: the solid a Cylinder makes"),
    "sphere": tr("sphere", about="noun: the solid a Sphere makes"),
    "torus": tr("torus", about="noun: the solid a Torus makes"),
    "coil": tr("coil", about="noun: the solid a Coil makes"),
    "gear": tr("gear", about="noun: the solid a Gear makes"),
}
THE_WORDS = {
    "box": tr("the box"),
    "cylinder": tr("the cylinder"),
    "sphere": tr("the sphere"),
    "torus": tr("the torus"),
    "coil": tr("the coil"),
    "gear": tr("the gear"),
}
MISSES = {
    "the box": tr("The box does not overlap the body, so Intersect would leave nothing."),
    "the cylinder": tr("The cylinder does not overlap the body, so Intersect would leave nothing."),
    "the sphere": tr("The sphere does not overlap the body, so Intersect would leave nothing."),
    "the torus": tr("The torus does not overlap the body, so Intersect would leave nothing."),
    "the coil": tr("The coil does not overlap the body, so Intersect would leave nothing."),
    "the gear": tr("The gear does not overlap the body, so Intersect would leave nothing."),
    "the part": tr("The part does not overlap the body, so Intersect would leave nothing."),
}
FP_TYPE = "PartDesign::FeaturePython"
META = "Fission180Primitive"
ROLE = "Fission180Role"
TIMELINE = "Fission180Timeline"
PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
TOL = 1e-7

DEFAULTS = {
    "box": {
        "x": 0.0,
        "y": 0.0,
        "sx": 1.0,
        "sy": 1.0,
        "length": 10.0,
        "width": 10.0,
        "height": 10.0,
        "operation": "join",
    },
    "cylinder": {"x": 0.0, "y": 0.0, "diameter": 10.0, "height": 10.0, "operation": "join"},
    "sphere": {"x": 0.0, "y": 0.0, "diameter": 10.0, "operation": "join"},
    "torus": {
        "x": 0.0,
        "y": 0.0,
        "inner_diameter": 20.0,
        "torus_diameter": 5.0,
        "position": "center",
        "operation": "join",
    },
}

# Dialog field -> (property of the PartDesign feature, how the formula becomes its value).
FORMULA_PROPS = {
    "box": {"length": ("Length", "{}"), "width": ("Width", "{}"), "height": ("Height", "{}")},
    "cylinder": {"diameter": ("Radius", "({}) / 2"), "height": ("Height", "{}")},
    "sphere": {"diameter": ("Radius", "({}) / 2")},
    "torus": {},
}


PrimitiveError = core.PrimitiveError
nice = core.nice
torus_radii = core.torus_radii


owner_body = extrude.owner_body


# -- the plane ---------------------------------------------------------------------------------
def is_plane(obj):
    return obj is not None and obj.TypeId in PLANE_TYPES


def check_ref(ref):
    """The plane reference, or raise PrimitiveError saying what to pick instead."""
    if not ref or ref[0] is None:
        raise PrimitiveError(tr("Select a plane or a flat face to put it on."))
    obj, sub = ref[0], ref[1] or ""
    try:
        if obj.Document.getObject(obj.Name) is None:
            raise PrimitiveError(tr("The plane it sat on is gone. Select a plane or a flat face."))
    except ReferenceError:
        raise PrimitiveError(tr("The plane it sat on is gone. Select a plane or a flat face."))
    if is_plane(obj):
        return (obj, "")
    if not sub.startswith("Face"):
        raise PrimitiveError(tr("Select a plane or a flat face to put it on."))
    try:
        face = obj.Shape.getElement(sub)
    except Exception:
        raise PrimitiveError(tr("The face it sat on is gone. Select a plane or a flat face."))
    if face.Surface.TypeId != "Part::GeomPlane":
        raise PrimitiveError(tr("It needs a flat face or a plane. Pick a flat one."))
    if owner_body(obj) is None:
        raise PrimitiveError(tr("Pick a face of a body or a plane."))
    return (obj, sub)


def earliest_ref(ref):
    """A flat face clicked on the part, as the same face of the step that made it: a box on
    the top of a block with a hole drilled in it hangs on the block, not on the hole. Fusion
    leaves it alone when that unrelated hole is suppressed, deleted or edited; on the
    hole's face it was suppressed with the hole and froze when the hole was deleted
    (found by the primitives QA). Planes and anything else come back unchanged."""
    obj, sub = ref
    if obj is None or is_plane(obj) or not (sub or "").startswith("Face"):
        return ref
    try:
        from . import hole

        face = obj.Shape.getElement(sub)
        if face.Surface.TypeId != "Part::GeomPlane":
            return ref
        point = point_on(face)
        if point is None:
            return ref
        step, name = hole.earliest_face(obj, sub, point)
        if step is None or not name or owner_body(step) is not owner_body(obj):
            return ref
        return (step, name)
    except Exception:
        return ref


def point_on(face):
    """A point that lies on the face (its centre can be in a hole of it)."""
    centre = face.CenterOfMass
    try:
        if face.isInside(centre, 1e-6, True):
            return centre
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(1, 8):
            for j in range(1, 8):
                point = face.valueAt(u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0)
                if face.isInside(point, 1e-6, True):
                    return point
    except Exception:
        pass
    return None


# Fusion's Front plane looks the other way than FreeCAD's XZ plane (extrude.is_front_plane):
# its normal is +Y, a sketch on it has x = X and y = -Z. A primitive or coil made in its
# dialog since wave 7 notes "front": True in its options and then counts on such a plane in
# Fusion's frame: a positive Height goes to +Y, as a positive Extrude distance does. Steps
# made before, and steps made from code without the note (the AI tools, scripts), keep
# FreeCAD's frame: the same call builds the same solid as it always did.
FRONT_TURN = App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180))


def front_turned(ref, options):
    """True when what is built on `ref` with `options` counts in Fusion's frame of the
    Front plane."""
    try:
        if not options or not options.get("front"):
            return False
        return bool(ref) and is_plane(ref[0]) and extrude.is_front_plane(ref[0])
    except Exception:
        return False


def frame(ref, options=None):
    """Placement of the plane's frame in its body's coordinates: FreeCAD's FlatFace
    attachment (the frame a sketch on that plane gets); with `options`, the frame that step
    counts in (lift)."""
    import Part

    obj, sub = check_ref(ref)
    engine = Part.AttachEngine("Attacher::AttachEngine3D")
    engine.References = [(obj, sub)]
    engine.Mode = "FlatFace"
    try:
        place = engine.calculateAttachedPlacement(App.Placement())
    except Exception as exc:
        raise PrimitiveError(tr("Cannot put it on {place}: {error}", place=ref_label(ref), error=str(exc)))
    return place.multiply(lift((obj, sub), options))


def body_placement(obj):
    body = owner_body(obj)
    if body is None or body is obj:
        return stood.loose_place(obj)
    return stood.place_of(body)


def global_frame(ref, options=None):
    """The plane's frame in global coordinates (what the mouse ray meets)."""
    return body_placement(ref[0]).multiply(frame(ref, options))


def ref_label(ref):
    if not ref or ref[0] is None:
        return ""
    obj, sub = ref
    if is_plane(obj):
        role = getattr(obj, "Role", "") or ""
        planes = (("XY", tr("XY Plane")), ("XZ", tr("XZ Plane")), ("YZ", tr("YZ Plane")))
        for key, text in planes:
            if role.startswith(key):
                return text
        return obj.Label
    if sub:
        return tr("{element} of {name}", element=tr("Face"), name=step_name(obj))
    return step_name(obj)


def step_name(obj):
    """What the timeline calls a step ("Extrude 2"), or its label."""
    try:
        from . import timeline_ops

        for item in timeline_ops.timeline(obj.Document, deps=False).items:
            if item.name == obj.Name:
                return item.display
    except Exception:
        pass
    return obj.Label


# -- options and shapes -----------------------------------------------------------------------
def lift(ref, options):
    """From FreeCAD's frame of the plane to the one the step counts in: turned round on the
    Front plane (front_turned), and `offset` mm up the plane's plus side (a step that starts
    above or below its plane: the dialogs' Offset)."""
    up = App.Placement(
        App.Vector(0, 0, float((options or {}).get("offset") or 0.0)), App.Rotation()
    )
    return FRONT_TURN.multiply(up) if front_turned(ref, options) else up


def with_defaults(kind, options):
    out = dict(DEFAULTS[kind], offset=0.0)
    out.update({k: v for k, v in (options or {}).items() if v is not None})
    out.setdefault("expressions", {})
    return out


def check(kind, options):
    """Raise PrimitiveError when the values cannot make a solid (said in the dialog)."""
    return core.check_sizes(kind, options)


def local_offset(kind, options):
    """Where the PartDesign primitive sits in the plane's frame (its AttachmentOffset when
    attached to the plane itself)."""
    x, y = float(options["x"]), float(options["y"])
    if kind == "box":
        x0, y0, z0 = core.box_corner(options)
        return App.Placement(App.Vector(x0, y0, z0), App.Rotation())
    if kind == "cylinder":
        height = float(options["height"])
        return App.Placement(App.Vector(x, y, min(height, 0.0)), App.Rotation())
    return App.Placement(App.Vector(x, y, 0.0), App.Rotation())


def local_solid(kind, options):
    """The primitive's solid in the plane's frame."""
    import Part

    place = local_offset(kind, options)
    if kind == "box":
        shape = Part.makeBox(
            abs(float(options["length"])),
            abs(float(options["width"])),
            abs(float(options["height"])),
        )
    elif kind == "cylinder":
        shape = Part.makeCylinder(float(options["diameter"]) / 2.0, abs(float(options["height"])))
    elif kind == "sphere":
        shape = Part.makeSphere(float(options["diameter"]) / 2.0)
    else:
        major, minor = torus_radii(options)
        shape = Part.makeTorus(major, minor)
    shape.Placement = place.multiply(shape.Placement)
    return shape


def tool_shape(kind, ref, options):
    """The primitive's solid in global coordinates, as it will be added or cut."""
    options = with_defaults(kind, options)
    check(kind, options)
    shape = local_solid(kind, options)
    shape.Placement = global_frame(ref, options).multiply(shape.Placement)
    return shape


def corners(kind, ref, options):
    """Global points of the base outline (for the dialog's handles): the box's rectangle
    corners in the plane, or the circle's centre."""
    place = global_frame(ref, options)
    x, y = float(options["x"]), float(options["y"])
    if kind != "box":
        return [place.multVec(App.Vector(x, y, 0))]
    x2 = x + float(options.get("sx", 1.0)) * float(options["length"])
    y2 = y + float(options.get("sy", 1.0)) * float(options["width"])
    return [place.multVec(App.Vector(px, py, 0)) for px, py in ((x, y), (x2, y), (x2, y2), (x, y2))]


def auto_operation(base_shape, tool):
    """Fusion's choice when the user did not pick one: a primitive mostly inside the part
    cuts it, one touching or overlapping it joins, one away from every solid (or the first
    solid) is a new body (core.operation_for)."""
    if base_shape is None or base_shape.isNull() or not base_shape.Solids or tool is None:
        return "new_body"
    try:
        inside = shape_checks.common_volume(base_shape, tool)
    except Exception:
        return "join"
    gap = 0.0
    if inside <= 1e-9:
        try:
            gap = base_shape.distToShape(tool)[0]
        except Exception:
            gap = 0.0
    return core.operation_for(True, inside, tool.Volume - inside, gap)


def work_body(home, options, doc=None):
    """The body a step acts on: the body its dialog found it going into (options["into"],
    a body's name, for a Join, Cut or Intersect: Fusion acts on the body the shape goes
    into, extrude_bodies_core.one_body), else `home` (the plane's, face's or path's body).
    A step saved before 2026-12-17 has no "into": it stays in `home`, as it was made."""
    try:
        name = (options or {}).get("into")
        if not name or (options or {}).get("operation") not in ("join", "cut", "intersect"):
            return home
        doc = doc or (home.Document if home is not None else None)
        body = doc.getObject(name) if doc is not None else None
        if body is not None and body.TypeId == "PartDesign::Body":
            return body
    except Exception:
        pass
    return home


def made_operation(meta):
    """The operation an adding step (not a cut or an intersect) was made with: Join, or
    New Body / New Component when it made its own body (component)."""
    saved = meta.get("options", {}).get("operation")
    return saved if saved in ("new_body", "new_component") else "join"


def joins_nothing(src, feature, tool):
    """True when a Join of `tool` (global) would not even touch `src`'s solid: Fusion then
    makes a new body (it never leaves a separate piece in a body)."""
    if src is None or tool is None:
        return False
    before = feature if feature is not None and owner_body(feature) is src else None
    base = base_shape(src, before=before)
    if base is None:
        return False  # the first solid of a body is a new body already
    try:
        return auto_operation(base, tool) == "new_body"
    except Exception:
        return False


def base_shape(body, before=None):
    """The body's solid the new step builds on (global coordinates), or None."""
    if body is None:
        return None
    tip = before.BaseFeature if before is not None else body.Tip
    if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    shape = tip.Shape.copy()
    shape.Placement = stood.place_of(body).multiply(shape.Placement)
    return shape


def _middle(edge, curve, verts):
    """The point half way along an open edge, or None."""
    import Part

    try:
        if isinstance(curve, (Part.Line, Part.LineSegment)):
            return (verts[0].Point + verts[-1].Point) * 0.5
        if isinstance(curve, Part.Circle):  # (its parameter runs evenly along it)
            return edge.valueAt(sum(edge.ParameterRange) / 2.0)
        return edge.valueAt(edge.getParameterByLength(edge.Length / 2.0))
    except Exception:
        return None


_EDGE_POINTS = {}  # (design, object) -> (its shape, its edges' points)


def _edge_points(obj):
    """For each edge of the body or sketch `obj`, the points a click snaps to: an arc's
    centre, an open edge's ends and its middle, where obj.Shape has them. Remembered while the
    shape is the same: 0.4 s for a body of 5,000 edges, and Box, Cylinder, Sphere... ask for it each
    time they open or change plane."""
    import Part

    key = (obj.Document.Name, obj.Name)
    shape = obj.Shape
    kept = _EDGE_POINTS.get(key)
    if kept is not None and kept[0].isSame(shape):
        return kept[1]
    found = []
    if not shape.isNull():
        for edge in shape.Edges:
            points = []
            curve = getattr(edge, "Curve", None)
            if isinstance(curve, Part.Circle):  # a circle or an arc of one
                points.append(curve.Center)
            if not edge.isClosed():
                verts = edge.Vertexes  # (a new list each time it is read: once, S10-14)
                points.append(verts[0].Point)
                points.append(verts[-1].Point)
                middle = _middle(edge, curve, verts)
                if middle is not None:
                    points.append(middle)
            found.append(points)
    there = App.listDocuments()
    for gone in [k for k in _EDGE_POINTS if k[0] not in there]:
        _EDGE_POINTS.pop(gone)
    _EDGE_POINTS[key] = (shape, found)
    return found


class PlacingPoints:
    """What a click on the plane snaps to, gathered a body at a time, so that a dialog on a
    design of a hundred bodies opens at once (1 s).

    on: the points on the plane, in its own (x, y): its origin first, then the corners, line
    ends, edge middles and circle centres of the visible bodies and sketches that lie on it
    (Fusion snaps to them while placing a shape). off: the same kinds of points that lie off the
    plane, global (x, y, z): the mouse over one of them places at the spot of the plane straight
    under or over it."""

    def __init__(self, doc, frame, limit=4000):
        self.on = [(0.0, 0.0)]
        self.off = []
        self._inverse = frame.inverse()
        self._limit = limit
        self._seen = {(0.0, 0.0)}
        self._seen_off = set()
        self._left = [o for o in doc.Objects if _to_snap_to(o)]
        self._left.reverse()

    def step(self):
        """The points of one more body or sketch. True while there are more."""
        while self._left and len(self.on) < self._limit:
            obj = self._left.pop()
            try:
                if not bodies.on_screen(obj):
                    continue
                parent = obj.getParentGeoFeatureGroup()
                place = stood.place_of(parent) if parent is not None else App.Placement()
                self._add(_edge_points(obj), place)
            except Exception:  # (deleted meanwhile, a shape that cannot be read)
                continue
            return bool(self._left)
        self._left = []
        return False

    def finish(self):
        while self.step():
            pass
        return self

    def _add(self, edges, place):
        local = self._inverse.multiply(place)
        for points in edges:
            for point in points:
                at = local.multVec(point)
                if abs(at.z) > 1e-4:
                    key = (round(at.x, 6), round(at.y, 6), round(at.z, 6))
                    if key not in self._seen_off:
                        self._seen_off.add(key)
                        self.off.append(tuple(place.multVec(point)))
                    continue
                key = (round(at.x, 6), round(at.y, 6))
                if key not in self._seen:
                    self._seen.add(key)
                    self.on.append((at.x, at.y))
            if len(self.on) >= self._limit:
                return


def _to_snap_to(obj):
    try:
        if obj.TypeId != "PartDesign::Body" and not obj.isDerivedFrom("Sketcher::SketchObject"):
            return False
        return not is_helper(obj)
    except Exception:
        return False


# -- meta and helpers (shared with coil.py and pipe.py) ----------------------------------------------
def load_meta(obj, prop=META):
    try:
        text = getattr(obj, prop, "")
        found = json.loads(text) if text else {}
        if not isinstance(found, dict):  # (a file somebody changed)
            return {}
        return found if isinstance(found.get("options", {}), dict) else dict(found, options={})
    except Exception:
        return {}


def save_meta(obj, meta, prop=META):
    if prop not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", prop, "Fission180", "Fusion options", 0)
        obj.setEditorMode(prop, 2)  # hidden
    text = json.dumps(meta, sort_keys=True)
    if getattr(obj, prop) != text:
        setattr(obj, prop, text)


def mark_type(obj, fission180_type):
    """Fission180Type tells the timeline which Fusion step it is ("Coil", "Pipe"...)."""
    if "Fission180Type" not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
    if obj.Fission180Type != fission180_type:
        obj.Fission180Type = fission180_type


def mark_helper(obj, role):
    """A hidden object Fission 180 made for a step: never a timeline step of its own."""
    if ROLE not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyString", ROLE, "Fission180", "What Fission 180 made this for", 0
        )
        obj.setEditorMode(ROLE, 2)
    setattr(obj, ROLE, role)
    if TIMELINE not in obj.PropertiesList:
        obj.addProperty("App::PropertyBool", TIMELINE, "Fission180", "", 4)
    obj.Fission180Timeline = False


def is_helper(obj):
    return bool(getattr(obj, ROLE, "")) or getattr(obj, TIMELINE, True) is False


def hide(obj):
    try:
        obj.Visibility = False
    except Exception:
        pass
    if App.GuiUp:
        try:
            obj.ViewObject.Visibility = False
            if "ShowInTree" in obj.ViewObject.PropertiesList:
                obj.ViewObject.ShowInTree = False
        except Exception:
            pass


def delete(obj):
    if obj is None:
        return
    try:
        doc = obj.Document
        name = obj.Name
    except ReferenceError:
        return
    body = owner_body(obj)
    try:
        if body is not None and body is not obj and obj in body.Group:
            body.removeObject(obj)
    except Exception:
        pass
    try:
        if doc.getObject(name) is not None:
            doc.removeObject(name)
    except Exception:
        pass


def show_tip(body):
    """FreeCAD hid the step before a new one; after removing one from Python the body's
    new Tip must be shown again, or the whole part seems to vanish."""
    if not App.GuiUp or body is None:
        return
    try:
        if body.Document.getObject(body.Name) is None:
            return
        tip = body.Tip
        if tip is not None and tip.ViewObject is not None and not tip.ViewObject.Visibility:
            tip.ViewObject.Visibility = True
    except Exception:
        pass


def has_solid(body, before=None):
    tip = before.BaseFeature if before is not None else body.Tip
    return tip is not None and not tip.Shape.isNull() and bool(tip.Shape.Solids)


def word(title):
    """ "box" of "Box": the name of a shape inside a sentence."""
    return WORDS.get(title.lower(), title.lower())


def the_word(title):
    """ "the box" of "Box"."""
    return THE_WORDS.get(title.lower(), "the " + title.lower())


def problem(feature, what="it"):
    """What is wrong with a computed step that FreeCAD accepts without a word, or ''.
    FreeCAD's Subtractive box / helix / pipe that misses the part changes nothing, one that
    takes all of it leaves an empty body, and a joined shape away from the part (or a cut
    through it) leaves separate solids in one body: all "valid" for FreeCAD. Fusion says so
    (like Fission 180's Extrude), so the dialog does too and OK waits. `what`: "the box"..."""
    try:
        if feature is None or "Invalid" in list(feature.State) or "Error" in list(feature.State):
            return ""  # FreeCAD's own failure text is shown instead
        base = feature.BaseFeature
        has_base = base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)
        shape = feature.Shape
        subtractive = feature.TypeId.startswith("PartDesign::Subtractive")
        keeps_inside = subtractive and bool(getattr(feature, "Outside", False))
        if not has_base:
            return ""
        if shape.isNull() or not shape.Solids or shape.Volume < TOL:
            if keeps_inside:
                return MISSES.get(what) or tr(
                    "{shape} does not overlap the body, so Intersect would leave nothing.",
                    shape=what[:1].upper() + what[1:],
                )
            return tr("This cut would remove the whole body. Make {shape} smaller or move it.", shape=what)
        if len(shape.Solids) > 1:
            return (
                trn(
                    "This would leave {n} separate piece in one body. Use New Body, or change the size or the position so it stays one piece.",
                    "This would leave {n} separate pieces in one body. Use New Body, or change the size or the position so it stays one piece.",
                    len(shape.Solids),
                )
            )
        if subtractive and not keeps_inside:
            before = base.Shape.Volume
            if abs(before - shape.Volume) <= 1e-9 * max(1.0, before):
                return (
                    tr("The cut does not touch the body. Move {shape} into the part, or use Join or "
                    "New Body.", shape=what)
                )
    except Exception:
        return ""
    return ""


def insert(body, type_id, name, before=None):
    """A new step in `body`: at the history marker, or just before `before`."""
    if before is not None:
        obj = body.Document.addObject(type_id, name)
        body.insertObject(obj, before, False)
        return obj
    return body.newObject(type_id, name)


def insert_helper(body, feature, type_id, name, role):
    """A hidden helper in `body` just before `feature`."""
    obj = body.Document.addObject(type_id, name)
    body.insertObject(obj, feature, False)
    mark_helper(obj, role)
    return obj


def new_body(src, component=False):
    """A new body in the active component (New Body; beside `src` without a GUI), or a new
    body inside a new component under the active component (New Component, Fusion's fifth
    operation): components.body_for_new."""
    from . import components

    # (wave 7) New Body too: in the ACTIVE component, standing where `src` stands (a box
    # put on another component's face went into that component)
    return components.body_for_new(src, bool(component))


def remove_step(feature, keep_body=True, prop=META):
    """Delete a step with its helpers, its hidden steps in other bodies (primitive_bodies)
    and the body it created, when asked."""
    from . import extrude_bodies, primitive_bodies

    meta = load_meta(feature, prop)
    doc = feature.Document
    body = owner_body(feature)
    helpers = [doc.getObject(n) for n in meta.get("helpers", [])]
    for follower in primitive_bodies.followers_of(feature):
        extrude_bodies.remove_follower(follower)
    delete(feature)
    for helper in helpers:
        if helper is not None:
            delete(helper)
    if not keep_body and body is not None and meta.get("created_body") == body.Name:
        rest = [o for o in body.Group if o.TypeId != "App::Origin" and not is_origin(o)]
        if not rest:
            from . import components

            container = components.container_of(body)
            try:
                body.removeObjectsFromDocument()
            except Exception:
                pass
            try:
                doc.removeObject(body.Name)
            except Exception:
                pass
            components.drop_if_empty(container)  # a New Component that failed or went


def is_origin(obj):
    return obj.TypeId in ("App::Origin", "App::Line", "App::Plane", "App::Point")


def structure(feature, src, operation, prop=META):
    """(target body or None for 'make a new one', the body it made before or None)."""
    meta = load_meta(feature, prop) if feature is not None else {}
    created = None
    if feature is not None and meta.get("created_body"):
        created = feature.Document.getObject(meta["created_body"])
    if created is not None:
        from .components_core import same_new

        if not same_new(made_operation(meta), operation):
            created = None  # New Body <-> New Component: the result moves (made again)
    if operation in ("new_body", "new_component"):
        if created is not None:
            return created, created
        if operation == "new_component":
            return None, None  # always a new component with a new body in it
        if feature is not None and owner_body(feature) is src and not has_result(src, feature):
            return src, None  # the first solid of a body already is a new body
        if feature is None and not has_result(src):
            return src, None
        return None, None
    return src, None


def bodies_for(feature, src, options, tool_fn, prop=META, what="shape"):
    """Every body in the way (primitive_bodies.py): (the body the step goes in, the bodies
    it acts on or None for its own body only, the options without the list). A Join that
    touches no body makes a new body; a Cut or Intersect that reaches none is refused.
    tool_fn() gives the step's solid in design coordinates (None: a coil)."""
    from . import extrude_bodies, primitive_bodies

    options = dict(options)
    wanted = options.pop(primitive_bodies.KEY, None)
    doc = src.Document if src is not None else None
    if src is None or options.get("operation") not in primitive_bodies.OPERATIONS:
        return src, None, options
    found = primitive_bodies.participants(
        feature, doc, dict(options, **{primitive_bodies.KEY: wanted}), tool_fn, prop
    )
    if found is None:
        return src, None, options
    if not found:
        if options["operation"] == "join":
            options["operation"] = "new_body"  # touching nothing: a new body (Fusion)
            return src, None, options
        raise PrimitiveError(extrude_bodies.nothing_touched(options, WORDS.get(what, what), doc))
    return primitive_bodies.lead_body(src, found, feature), found, options


def build_step(
    feature, src, operation, type_id, name, update, setup_new=None, prop=META, participants=None
):
    """Create the step, or rebuild `feature`. update(step, target body) sets everything
    (and raises PrimitiveError when it cannot). setup_new(step) runs once on a new object
    (Python features get their proxy there). `participants`: the bodies it acts on
    (bodies_for; None: its own body only). Returns the step (another object when its
    kind or body had to change)."""
    from . import extrude_bodies, primitive_bodies

    if src is None:
        raise PrimitiveError(tr("Select a plane or a face of a body first."))
    if operation in ("cut", "intersect") and not has_solid(
        src, feature if feature is not None and owner_body(feature) is src else None
    ):
        raise PrimitiveError(
            tr("Cut needs a solid to work on, and there is none yet. Use Join or New Body.")
            if operation == "cut"
            else tr("Intersect needs a solid to work on, and there is none yet. Use Join or New Body.")
        )
    target, created = structure(feature, src, operation, prop)
    # (acting on other bodies, or did: its hidden steps there follow; else as before)
    many = participants is not None or primitive_bodies.is_lead(feature)
    if feature is not None:
        same_type = feature.TypeId == type_id
        if owner_body(feature) is target and same_type:
            update(feature, target)
            if many or primitive_bodies.stored(feature, prop) is not None:
                primitive_bodies.sync(feature, participants, operation, prop)
                primitive_bodies.finish(feature)
                extrude_bodies._show_only_tip(target)  # (a merge removed: its end shown)
            return feature
        blocking = [o for o in extrude.dependents(feature) if not is_helper(o)]
        if blocking:
            raise PrimitiveError(
                tr("{feature} is used by {steps}, so its operation cannot change here. Make a new one "
                "instead.", feature=feature.Label, steps=", ".join(o.Label for o in blocking))
            )
    if target is None:
        target = created = new_body(src, component=operation == "new_component")
    before = feature if (feature is not None and owner_body(feature) is target) else None
    # (its Join's merge after it is its body's end then: extrude_bodies.ends_body)
    was_tip = before is not None and extrude_bodies.ends_body(target, before)
    after = None
    if many and feature is not None and before is None and created is None:
        # The step moves to another body of its list (its own was left out): at its own
        # place in time there, as Extrude's lead does.
        after = extrude_bodies.place_in(target, feature)
        if after is target.Tip:
            after = None
    if after is not None:
        new = target.Document.addObject(type_id, name)
        target.insertObject(new, extrude_bodies.insert_point(target, after, feature), True)
    else:
        new = insert(target, type_id, name, before)
    if feature is not None:
        extrude._keep_timeline_place(new, feature)
    if hasattr(new, "Refine"):
        new.Refine = True
    if setup_new is not None:
        setup_new(new)
    save_meta(new, {"created_body": created.Name if created is not None else None}, prop)
    try:
        update(new, target)
    except Exception:
        remove_step(new, keep_body=created is None or before is not None, prop=prop)
        raise
    if many:
        # the other bodies' steps follow the new step (before the old one goes)
        primitive_bodies.sync(new, participants, operation, prop, old=feature)
    if feature is not None:
        label = feature.Label
        old_body = owner_body(feature)
        remove_step(feature, keep_body=old_body is target, prop=prop)
        new.Label = label
        if old_body is not None and old_body is not target:
            show_tip(old_body)
    if (before is None and after is None) or was_tip:
        target.Tip = new
    elif after is not None:
        extrude_bodies._show_only_tip(target)
    if many:
        primitive_bodies.relabel(new)
        primitive_bodies.finish(new)
        # a removed merge or old step left the body's end hidden (the dialog's automatic
        # operation then took the body for a hidden one, and a Cut turned into a Join)
        extrude_bodies._show_only_tip(target)
    return new


def local_support(body, feature, ref, helpers, old_helpers):
    """A plane reference `feature` (in `body`) may attach to, standing for `ref`: the ref
    itself in its own body; the same origin plane of `body` when the bodies coincide; a
    hidden copy of the face (SubShapeBinder) for a face of another body; else `body`'s XY
    plane (the offset then carries the whole placement)."""
    obj, sub = ref
    if owner_body(obj) is body:
        return (obj, sub)
    if obj.TypeId == "App::Plane":
        role = (getattr(obj, "Role", "") or obj.Name)[:2]
        mine = _origin_plane(body, role)
        if mine is not None and body_placement(obj).isSame(stood.place_of(body), 1e-9):
            return (mine, "")
        return (_origin_plane(body, "XY"), "")
    existing = None
    for helper in list(old_helpers):
        if helper.TypeId == "PartDesign::SubShapeBinder" and getattr(helper, ROLE, "") == (
            "PrimitivePlane"
        ):
            existing = helper
            old_helpers.remove(helper)
            break
    binder = existing
    if binder is None:
        binder = insert_helper(
            body, feature, "PartDesign::SubShapeBinder", "PrimitivePlane", "PrimitivePlane"
        )
    binder.Label = "%s plane" % feature.Label
    support = [(obj, (sub,) if sub else ())]
    extrude.copy_support(binder, body, support, again=True)
    hide(binder)
    binder.recompute()
    helpers.append(binder)
    return (binder, "Face1")


def _origin_plane(body, role):
    for feature in body.Origin.OriginFeatures:
        if (getattr(feature, "Role", "") or feature.Name).startswith(role):
            return feature
    return None


def attachment_offset(body, support, ref, offset, options=None):
    """AttachmentOffset on `support` (in `body`) that puts `offset` (given in the frame of
    `ref`, the plane the user clicked: Fusion's frame of the Front plane for a step that
    counts that way) at the same place."""
    if support[0] is ref[0] and (support[1] or "") == (ref[1] or ""):
        return lift(ref, options).multiply(offset)
    wanted = global_frame(ref, options).multiply(offset)
    have = stood.place_of(body).multiply(frame(support))
    return have.inverse().multiply(wanted)


def set_support(obj, support):
    """Attach `obj` flat to `support` = (plane or feature, "" or "FaceN"), only if needed
    (setting it again re-attaches and recomputes)."""
    obj_, sub = support
    have = [(o.Name, tuple(s for s in subs if s)) for o, subs in obj.AttachmentSupport]
    want = [(obj_.Name, (sub,) if sub else ())]
    if have != want:
        obj.AttachmentSupport = [(obj_, sub)]
    if obj.MapMode != "FlatFace":
        obj.MapMode = "FlatFace"


HELPER_ROLES = ("PrimitivePlane", "CoilSection", "PipePath", "PipeSection", "GearProfile")


def drop_orphans(doc):
    """Hidden helpers whose step is gone (the timeline's Delete keeps a helper another
    helper still links, e.g. a pipe's path, which its section reads). Removed when a
    primitive dialog opens, inside its undo step."""
    for _ in range(4):
        gone = []
        for obj in list(doc.Objects):
            if getattr(obj, ROLE, "") not in HELPER_ROLES:
                continue
            users = [u for u in obj.InList if u.TypeId not in ("PartDesign::Body", "App::Part")]
            if not users:
                gone.append(obj)
        if not gone:
            return
        for obj in gone:
            delete(obj)


def drop_helpers(doc, names, keep):
    for name in names:
        helper = doc.getObject(name)
        if helper is not None and name not in keep:
            delete(helper)


# -- the intersect feature ------------------------------------------------------------------------
class PrimitiveFeature:
    """Box / Cylinder / Sphere / Torus with operation Intersect: the body keeps what lies
    inside the primitive. Its properties have the names of PartDesign's primitives, so the
    dialog sets either kind the same way. Saved documents store
    "fission180.primitives.PrimitiveFeature": keep the name stable."""

    def __init__(self, obj, kind):
        obj.Proxy = self
        self.ensure_properties(obj, kind)

    @staticmethod
    def ensure_properties(obj, kind=None):
        def add(kind_, name, doc, group="Primitive"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind_, name, group, doc)
                return True
            return False

        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = NATIVE.get(kind, "Box")
        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSubList", "AttachmentSupport", "The plane it sits on", "Attachment")
        if add("App::PropertyEnumeration", "MapMode", "Attached or fixed", "Attachment"):
            obj.MapMode = ["Deactivated", "FlatFace"]
            obj.MapMode = "FlatFace"
        add("App::PropertyPlacement", "AttachmentOffset", "Place on the plane", "Attachment")
        add("App::PropertyPlacement", "Frame", "Last frame of the plane", "Attachment")
        obj.setEditorMode("Frame", 2)
        for name in ("Length", "Width", "Height", "Radius", "Radius1", "Radius2"):
            if add("App::PropertyLength", name, "Size"):
                setattr(obj, name, 10.0)
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        # no-tr: end

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        bodies.opened(obj, lambda: self.tool(obj))

    def execute(self, obj):
        kind = KIND_OF_TYPE.get(obj.Fission180Type, "box")
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise PrimitiveError(tr("Intersect needs a solid before it in the timeline."))
        tool = self.tool(obj)
        result = base.Shape.common(tool)
        if obj.Refine:
            result = merge_faces.refined(result)
        if result.isNull() or not result.Solids or result.Volume < TOL:
            raise PrimitiveError(MISSES["the " + kind])
        bodies.set_shape(obj, result.Solids[0] if len(result.Solids) == 1 else result)

    @staticmethod
    def tool(obj):
        """The primitive's solid in its body's coordinates (what the body keeps the inside
        of; primitive_bodies.lead_tool: the other bodies it acts on keep it too)."""
        kind = KIND_OF_TYPE.get(obj.Fission180Type, "box")
        place = obj.Frame  # where the plane was when the step was last edited
        support = list(obj.AttachmentSupport)
        if obj.MapMode == "FlatFace" and support:
            linked, subs = support[0]
            place = frame((linked, (subs or [""])[0]))
        options = _fp_options(obj, kind)
        tool = local_solid(kind, options)
        tool.Placement = place.multiply(obj.AttachmentOffset).multiply(tool.Placement)
        return tool

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


KIND_OF_TYPE = {v: k for k, v in NATIVE.items()}


def _fp_options(obj, kind):
    """Options (positioned at the offset's origin) from the intersect feature's sizes."""
    options = {"x": 0.0, "y": 0.0, "sx": 1.0, "sy": 1.0}
    if kind == "box":
        options.update(length=obj.Length.Value, width=obj.Width.Value, height=obj.Height.Value)
    elif kind == "cylinder":
        options.update(diameter=2.0 * obj.Radius.Value, height=obj.Height.Value)
    elif kind == "sphere":
        options.update(diameter=2.0 * obj.Radius.Value)
    else:
        options.update(
            inner_diameter=2.0 * obj.Radius1.Value,
            torus_diameter=2.0 * obj.Radius2.Value,
            position="center",
        )
    return options


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .primitives_ui import ViewProviderPrimitive

        ViewProviderPrimitive(obj.ViewObject)
    except Exception:
        pass


# -- building ------------------------------------------------------------------------------------------
def type_id(kind, operation):
    if operation == "cut":
        return "PartDesign::Subtractive" + NATIVE[kind]
    if operation == "intersect":
        return FP_TYPE
    return "PartDesign::Additive" + NATIVE[kind]


def kind_of(feature):
    """box / cylinder / sphere / torus of a step, or None."""
    if feature is None:
        return None
    meta = load_meta(feature)
    if meta.get("kind") in KINDS:
        return meta["kind"]
    for kind, word in NATIVE.items():
        if feature.TypeId in ("PartDesign::Additive" + word, "PartDesign::Subtractive" + word):
            return kind
    if feature.TypeId == FP_TYPE and getattr(feature, "Fission180Type", "") in KIND_OF_TYPE:
        if isinstance(getattr(feature, "Proxy", None), PrimitiveFeature):
            return KIND_OF_TYPE[feature.Fission180Type]
    return None


def is_ours(feature):
    """True for a primitive Fission 180's dialog made (it knows where it was clicked)."""
    return kind_of(feature) is not None and bool(load_meta(feature).get("ref"))


@stood.asked_for("feature")
def build(kind, ref, options, feature=None, name=None):
    """Create the primitive, or rebuild `feature` with a new plane/options. Returns the
    step (another object when the operation changed its kind)."""
    options = with_defaults(kind, options)
    check(kind, options)
    ref = check_ref(ref)
    src = work_body(owner_body(ref[0]), options, ref[0].Document)
    if src is None:
        raise PrimitiveError(tr("Select a plane or a face of a body."))
    if feature is not None and _uses_itself(feature, ref):
        raise PrimitiveError(
            tr("That face belongs to this {shape} itself. Pick a face that was there before it.", shape=word(kind))
        )
    src, found, options = bodies_for(
        feature, src, options, lambda: tool_shape(kind, ref, options), META, kind
    )
    if options["operation"] == "join" and found is None:
        try:
            tool = tool_shape(kind, ref, options)
        except Exception:
            tool = None
        if joins_nothing(src, feature, tool):
            options = dict(options, operation="new_body")  # Fusion: a new body, not a lump
    operation = options["operation"]
    tid = type_id(kind, operation)

    def setup(new):
        if tid == FP_TYPE:
            PrimitiveFeature(new, kind)
            _attach_view_provider(new)

    def update(step, body):
        _update(step, body, kind, ref, options)

    return build_step(
        feature, src, operation, tid, name or NATIVE[kind], update, setup, participants=found
    )


def _uses_itself(feature, ref):
    obj = ref[0]
    if obj is feature:
        return True
    body = owner_body(feature)
    if body is None or owner_body(obj) is not body or is_plane(obj):
        return False
    group = list(body.Group)
    try:
        return group.index(obj) > group.index(feature)
    except ValueError:
        return False


def _update(feature, body, kind, ref, options):
    meta = load_meta(feature)
    doc = feature.Document
    old_names = list(meta.get("helpers", []))
    old = [doc.getObject(n) for n in old_names]
    old = [h for h in old if h is not None]
    helpers = []
    support = local_support(body, feature, ref, helpers, old)
    drop_helpers(doc, old_names, {h.Name for h in helpers})
    offset = attachment_offset(body, support, ref, local_offset(kind, options), options)
    set_support(feature, support)
    _apply_sizes(feature, kind, options)
    if not feature.AttachmentOffset.isSame(offset, 1e-12):
        feature.AttachmentOffset = offset
    if feature.TypeId == FP_TYPE:
        place = frame(support)
        if not feature.Frame.isSame(place, 1e-12):
            feature.Frame = place
    if hasattr(feature, "Refine") and not feature.Refine:
        feature.Refine = True
    _apply_formulas(feature, kind, options)
    _apply_offset_formula(feature, options, support, ref)
    primitive_sizes.keep(feature, kind, options)
    meta.update(
        {
            "v": 1,
            "kind": kind,
            "ref": [ref[0].Name, ref[1]],
            "options": {k: v for k, v in options.items() if k != "expressions"},
            "formulas": {k: v for k, v in (options.get("expressions") or {}).items() if v},
            "helpers": [h.Name for h in helpers],
        }
    )
    save_meta(feature, meta)


def _set(obj, prop, value):
    if abs(getattr(obj, prop).Value - value) > 1e-12:
        setattr(obj, prop, value)


def _apply_sizes(feature, kind, options):
    if kind == "box":
        _set(feature, "Length", abs(float(options["length"])))
        _set(feature, "Width", abs(float(options["width"])))
        _set(feature, "Height", abs(float(options["height"])))
    elif kind == "cylinder":
        _set(feature, "Radius", float(options["diameter"]) / 2.0)
        _set(feature, "Height", abs(float(options["height"])))
    elif kind == "sphere":
        _set(feature, "Radius", float(options["diameter"]) / 2.0)
    else:
        # Radius1 = the ring's middle, Radius2 = its section (both features). Grow before
        # shrinking so FreeCAD never sees a torus thicker than its ring on the way.
        major, minor = torus_radii(options)
        if major > feature.Radius1.Value:
            _set(feature, "Radius1", major)
            _set(feature, "Radius2", minor)
        else:
            _set(feature, "Radius2", minor)
            _set(feature, "Radius1", major)


def set_formulas(targets):
    """Expressions on the properties that hold a dialog's values, so a parameter typed in
    a field keeps driving it: targets [(object, property, expression or "")]. A formula
    FreeCAD cannot take is dropped (the plain value stays)."""
    from . import preview

    for obj, prop, text in targets:
        try:
            preview.set_formula(obj, prop, text)
        except Exception:
            try:
                preview.set_formula(obj, prop, "")
            except Exception:
                pass


def let_go(meta, options, helper, props):
    """Before a step's hidden helper gets new values: when the step's formulas change, the old
    ones go first (the new ones are bound at the end). One left on a size put its old value
    back when the helper was recomputed, so a number typed over a formula in a Pipe's, Coil's
    or Gear's dialog (or given by an AI) changed nothing (2026-12-21)."""
    now = {k: v for k, v in (options.get("expressions") or {}).items() if v}
    if now != (meta.get("formulas") or {}):
        set_formulas([(helper, prop, "") for prop in props])


def term(options, key, owner=None):
    """A length typed in the dialog, inside a composed expression: its formula, else the
    number, always as a length (FreeCAD refuses "ring_d / 2 - 6 / 2": mm minus a plain
    number). A formula without a unit (a parameter with no unit) counts as mm."""
    text = (options.get("expressions") or {}).get(key, "")
    if not text:
        return "%r mm" % float(options.get(key, 0.0))
    if owner is not None and _unitless(owner, text):
        return "(%s) * 1 mm" % text
    return "(%s)" % text


def _unitless(owner, text):
    """True when the formula's value is a plain number (no length unit)."""
    from . import parameters, parameters_core

    try:
        expr = parameters_core.to_freecad(text, parameters.user_names(owner.Document))
        value = owner.evalExpression(expr)
    except Exception:
        return False
    unit = getattr(value, "Unit", None)
    return unit is None or unit == App.Units.Quantity(1.0).Unit


def kept_formulas(meta, targets):
    """The formulas saved in a step's meta whose property still has an expression (one
    removed in Change Parameters or by a plain number is gone)."""
    from . import preview

    saved = meta.get("formulas") or {}
    out = {}
    for key, objs in targets.items():
        if saved.get(key) and any(preview.formula_of(o, p) for o, p in objs if o is not None):
            out[key] = saved[key]
    return out


def _apply_formulas(feature, kind, options):
    formulas = options.get("expressions") or {}
    targets = []
    if kind == "torus":
        if formulas.get("inner_diameter") or formulas.get("torus_diameter"):
            sign = {"inside": " - ", "outside": " + "}.get(options.get("position"), "")
            ring = "%s / 2" % term(options, "inner_diameter", feature)
            if sign:
                ring += sign + "%s / 2" % term(options, "torus_diameter", feature)
            targets += [
                (feature, "Radius1", ring),
                (feature, "Radius2", "%s / 2" % term(options, "torus_diameter", feature)),
            ]
        else:
            targets += [(feature, "Radius1", ""), (feature, "Radius2", "")]
    for key, (prop, template) in FORMULA_PROPS.get(kind, {}).items():
        text = formulas.get(key, "")
        if text and key == "height" and float(options.get(key, 1.0)) < 0:
            template = "-({})"
        targets.append((feature, prop, template.format(text) if text else ""))
    set_formulas(targets)


# The step's height over its support: what a formula on its offset drives.
UP = "AttachmentOffset.Base.z"


def _apply_offset_formula(feature, options, support, ref):
    """A formula on the offset (and on a height that goes below the plane, which moves the
    step's corner) drives how high the step sits on its support."""
    engine = {str(k).lstrip("."): k for k, _v in feature.ExpressionEngine}
    formulas = options.get("expressions") or {}
    below = float(options.get("height") or 0.0) < 0
    text = ""
    if formulas.get("offset") or (below and formulas.get("height")):
        flat = App.Placement()
        body = owner_body(feature)
        low, high = (
            attachment_offset(body, support, ref, flat, dict(options, offset=v)).Base
            for v in (0.0, 1.0)
        )
        along = high.z - low.z
        if abs(abs(along) - 1.0) < 1e-9:  # (else its support does not lie in its plane)
            text = term(options, "offset", feature)
            if below:
                text += " + " + term(options, "height", feature)
            text = "%r mm %s (%s)" % (low.z + 0.0, "+" if along > 0 else "-", text)
    if text:
        from . import parameters

        try:  # (it may name another step's size: d7)
            feature.setExpression(UP, parameters.read(feature.Document, text, "length").freecad)
            return
        except Exception:
            pass
    if UP in engine:
        feature.setExpression(engine[UP], None)


def _formula_targets(feature, kind):
    up = [(feature, UP), (feature, "." + UP)]
    if kind == "torus":
        both = [(feature, "Radius1"), (feature, "Radius2")]
        return {"inner_diameter": both, "torus_diameter": both, "offset": up}
    found = {key: [(feature, prop)] for key, (prop, _t) in FORMULA_PROPS.get(kind, {}).items()}
    return dict(found, offset=up)


# -- reading back --------------------------------------------------------------------------------------
def read(feature):
    """(kind, ref, options) of an existing primitive, as the dialog shows them. The sizes
    come from the feature (a parameter may drive them), the rest from the meta."""
    from . import preview

    kind = kind_of(feature)
    if kind is None:
        raise PrimitiveError(tr("{feature} is not a box, cylinder, sphere or torus.", feature=feature.Label))
    meta = load_meta(feature)
    options = with_defaults(kind, meta.get("options", {}))
    ref = None
    data = meta.get("ref")
    if data:
        obj = feature.Document.getObject(data[0])
        if obj is not None:
            ref = (obj, data[1])
    if ref is None:
        support = list(feature.AttachmentSupport)
        if support:
            obj, subs = support[0]
            ref = (obj, (subs or [""])[0] if isinstance(subs, (list, tuple)) else subs)
            off = feature.AttachmentOffset.Base
            options["x"], options["y"] = off.x, off.y
    if feature.TypeId == FP_TYPE:
        options["operation"] = "intersect"
    elif feature.TypeId.startswith("PartDesign::Subtractive"):
        options["operation"] = "cut"
    else:
        options["operation"] = made_operation(meta)
    sign = -1.0 if float(options.get("height", 1.0) or 1.0) < 0 else 1.0
    if kind == "box":
        options["length"] = feature.Length.Value
        options["width"] = feature.Width.Value
        options["height"] = sign * feature.Height.Value
    elif kind == "cylinder":
        options["diameter"] = 2.0 * feature.Radius.Value
        options["height"] = sign * feature.Height.Value
    elif kind == "sphere":
        options["diameter"] = 2.0 * feature.Radius.Value
    else:
        ring, minor = feature.Radius1.Value, feature.Radius2.Value
        inner = {"inside": ring + minor, "outside": ring - minor}.get(options["position"], ring)
        options["inner_diameter"] = 2.0 * inner
        options["torus_diameter"] = 2.0 * minor
    if "formulas" in meta:
        expressions = kept_formulas(meta, _formula_targets(feature, kind))
    else:  # a step from before formulas were kept in the meta
        expressions = {}
        for key, (prop, _template) in FORMULA_PROPS.get(kind, {}).items():
            text = preview.formula_of(feature, prop)
            if text:
                expressions[key] = _strip_template(text)
    # (another step's size, saved before it had a name of its own: by its name now)
    from .parameters_core import from_freecad

    options["expressions"] = {key: from_freecad(text) for key, text in expressions.items()}
    if expressions.get("offset"):  # (what the formula gives now, not when the step was made)
        from . import parameters

        try:
            options["offset"] = parameters.read(
                feature.Document, expressions["offset"], "length"
            ).value
        except Exception:
            pass
    return kind, ref, options


def _strip_template(text):
    """The formula the user typed, from the expression set on a property."""
    t = text.strip()
    if t.startswith("-(") and t.endswith(")"):
        t = t[2:-1].strip()
    if t.endswith("/ 2") and t.startswith("("):
        t = t[: -len("/ 2")].strip()
        if t.startswith("(") and t.endswith(")"):
            t = t[1:-1].strip()
    return t


def make(kind, ref, options, name=None):
    return build(kind, ref, options, name=name)


def update(feature, ref=None, options=None):
    """Rebuild an existing primitive; what is not given stays as it is."""
    kind, old_ref, old_options = read(feature)
    merged = dict(old_options)
    merged.update(options or {})
    return build(kind, ref if ref is not None else old_ref, merged, feature=feature)


def remove(feature):
    body = owner_body(feature)
    remove_step(feature, keep_body=False)
    show_tip(body)
