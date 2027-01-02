# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rectangular Pattern, Circular Pattern, Pattern on Path and Mirror: the document side
(no Qt), shared by the dialogs (pattern_ui.py, mirror_ui.py) and the golden models.

What gets built, by Fusion's Pattern Type:

  Features  PartDesign::LinearPattern / PolarPattern / Mirrored, the features FreeCAD's
            own commands make (Direction 2 is LinearPattern's second direction). Features
            FreeCAD cannot repeat (fillets, chamfers, shells, Press Pull...) and Pattern on
            Path use Fission 180's PatternFeature below.
  Faces     PatternFeature: the picked faces are closed into a solid (the hole or boss
            they bound), which is copied and joined or cut at every instance.
  Bodies    one new body per copy (Rectangular, Circular, Path, Mirror with Operation New
            Body), copying the body as it stands at the pattern's place in the timeline
            (see "Bodies: the copies are new bodies" below). Mirror with Operation Join:
            FreeCAD's Mirrored in "Whole shape" mode (the mirror image joins the body).

Spacing rules (Quantity, Distance, Extent/Spacing, One Direction/Symmetric, Full/Angle/
Symmetric) live in pattern_core.py. Every feature carries Fission180Type (the timeline shows
it as Fusion's step and opens Fission 180's dialog on it) and a hidden JSON property with the
dialog choices FreeCAD has no property for.

FreeCAD 1.1.4 stores LinearPattern.Spacings2 = [0.0] by default, which stacks a second row
on the first (core patch #4 fixes the default in C++). Fission 180 always writes both spacing
lists itself, so two-direction patterns are right on stock FreeCAD and in old files too.
"""

import json
import math
import re

import FreeCAD as App
import Part

from . import bodies, edge_kind, flat_faces, stood
from . import pattern_core as core
from .pattern_core import PatternError
from . import merge_faces
from .i18n import known_text, tr

KINDS = ("rectangular", "circular", "path", "mirror")
TITLES = {
    "rectangular": tr("Rectangular Pattern"),
    "circular": tr("Circular Pattern"),
    "path": tr("Pattern on Path"),
    "mirror": tr("Mirror"),
}
NATIVE = {
    "rectangular": "PartDesign::LinearPattern",
    "circular": "PartDesign::PolarPattern",
    "mirror": "PartDesign::Mirrored",
}
KIND_OF_TYPE = {type_id: kind for kind, type_id in NATIVE.items()}
FISSION180_TYPE = {
    "rectangular": "RectangularPattern",
    "circular": "CircularPattern",
    "path": "PatternOnPath",
    "mirror": "Mirror",
}
KIND_OF_FISSION180 = {value: kind for kind, value in FISSION180_TYPE.items()}
ENGINE = "PartDesign::FeaturePython"
META = "Fission180Pattern"
LINE_TYPES = ("App::Line", "PartDesign::Line", "Part::DatumLine")
PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
SKETCH = "Sketcher::SketchObject"
SUBTRACTIVE = (
    "PartDesign::Pocket",
    "PartDesign::Groove",
    "PartDesign::Hole",
)
TOL = 1e-7

DEFAULTS = {
    "pattern_type": "features",  # "faces", "bodies" or "features"
    "objects": [],  # [(feature, "")], [(feature, "FaceN")] or [(body, "")]
    # rectangular (and the shared fields of Pattern on Path)
    "direction": None,
    "quantity": 2,
    "distance": 20.0,
    "direction_type": "one",
    "direction2": None,
    "quantity2": 1,
    "distance2": 20.0,
    "direction_type2": "one",
    "distribution": "extent",  # or "spacing"; Pattern on Path also "points": a copy at every
    # point of the path, whose number and places those of the drawn curves are
    # circular
    "axis": None,
    "circular_type": "full",
    "angle": 360.0,
    # mirror
    "plane": None,
    "operation": "new_body",  # Mirror of a body: "new_body" or "join"
    # Join of a surface body: the copies are stitched, gaps up to this closed (surface-4)
    "stitch_tolerance": 1.0,
    # pattern on path
    "path": None,
    "orientation": "identical",  # or "path": copies turn with the path
    "suppressed": [],  # Suppression: copies (index among the copies) that are not made
    "expressions": {},  # value field key -> formula typed in the dialog
    # Compute Option (Fusion): "optimized" (its default), "identical" or "adjust" (every
    # copy of an extrude built again where it lands: pattern_adjust.py)
    "compute": "optimized",
    # Pattern on Path: where along the path the distance is counted from, 0 (the path's
    # start) to 1 (its end); None = the point of the path nearest the objects
    "start_point": None,
    # where a reference of another body or component stood, seen from the patterned body,
    # when it was picked (see option_frame)
    "frames": {},
}


class NeedsPick(PatternError):
    """A selection the pattern cannot do without is still empty: the dialog waits for it
    (Fusion shows no error for that, the selection box is just still blue)."""


def with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update(options or {})
    merged["expressions"] = dict(merged.get("expressions") or {})
    merged["objects"] = list(merged.get("objects") or [])
    merged["frames"] = dict(merged.get("frames") or {})
    merged["suppressed"] = sorted({int(i) for i in (merged.get("suppressed") or [])})
    return merged


# -- objects in the document ---------------------------------------------------------------
def owner_body(obj):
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


def alive(obj):
    if obj is None:
        return False
    try:
        if hasattr(obj, "isAttachedToDocument"):
            return obj.isAttachedToDocument()
        return bool(obj.Name)
    except Exception:
        return False


def kind_of(obj):
    """'rectangular' / 'circular' / 'path' / 'mirror' for a pattern feature, else None."""
    if obj is None:
        return None
    kind = KIND_OF_FISSION180.get(getattr(obj, "Fission180Type", ""))
    if kind is not None:
        return kind
    return KIND_OF_TYPE.get(obj.TypeId)


def is_pattern(obj):
    return kind_of(obj) is not None


def is_solid_feature(obj):
    """A step of a body's history that has a solid (what Features can pattern)."""
    try:
        return obj.isDerivedFrom("PartDesign::Feature") and obj.TypeId not in (
            "PartDesign::Body",
            "PartDesign::FeatureBase",
        )
    except Exception:
        return False


def is_add_sub(obj):
    try:
        return obj.isDerivedFrom("PartDesign::FeatureAddSub")
    except Exception:
        return False


def is_subtractive(obj):
    if obj.TypeId in SUBTRACTIVE or obj.TypeId.startswith("PartDesign::Subtractive"):
        return True
    if getattr(obj, "Fission180Type", "") == "Extrude":
        return getattr(obj, "Operation", "") == "Cut"
    return False


def _is_dress_up(obj):
    try:
        return obj.isDerivedFrom("PartDesign::DressUp")
    except Exception:
        return False


def natively_patternable(features):
    """True when FreeCAD's own pattern features can repeat every one of `features`."""
    return bool(features) and all(is_add_sub(f) for f in features)


def body_history(body):
    """The body's solid steps, in timeline order."""
    return [o for o in body.Group if is_solid_feature(o)] if body is not None else []


def before(body, feature, other):
    """True if `other` comes before `feature` in the body's timeline."""
    order = [o.Name for o in body.Group]
    try:
        return order.index(other.Name) < order.index(feature.Name)
    except ValueError:
        return False


# -- references (edges, axes, planes) in body coordinates ----------------------------------
def _element(obj, sub):
    try:
        return obj.Shape.getElement(sub)
    except Exception:
        raise PatternError(tr("{element} of {name} no longer exists. Pick it again.", element=sub, name=obj.Label))


def _datum_frame(obj):
    """(base point, X direction, Z direction) of an origin/datum element, body coordinates."""
    place = obj.Placement
    return (
        App.Vector(place.Base),
        place.Rotation.multVec(App.Vector(1, 0, 0)),
        place.Rotation.multVec(App.Vector(0, 0, 1)),
    )


def _line_of_datum(obj):
    if obj.TypeId == "App::Line":
        base, x, _z = _datum_frame(obj)
        return base, x
    if obj.TypeId in ("PartDesign::Line", "Part::DatumLine"):
        # the line through its placement along its Z: exact (its shape is a line 1e100
        # long, whose start lost the point's place: z 7 came back as -4e84)
        base, _x, z = _datum_frame(obj)
        return base, z
    edges = obj.Shape.Edges if not obj.Shape.isNull() else []
    if edges:
        edge = edges[0]
        return edge.valueAt(edge.FirstParameter), _unit(edge.tangentAt(edge.FirstParameter))
    base, _x, z = _datum_frame(obj)
    return base, z


def _plane_of_datum(obj):
    if obj.TypeId in ("App::Plane", "PartDesign::Plane", "Part::DatumPlane"):
        # (a construction plane's shape is 1e100 wide: the middle of one that is not square to
        # the axes came out 1e84 off, and the mirrored part with it, 2026-12-22)
        base, _x, z = _datum_frame(obj)
        return base, z
    faces = obj.Shape.Faces if not obj.Shape.isNull() else []
    if faces:
        face = faces[0]
        return face.CenterOfMass, _unit(face.normalAt(0, 0))
    base, _x, z = _datum_frame(obj)
    return base, z


def _unit(vec):
    vec = App.Vector(vec)
    if vec.Length < 1e-12:
        raise PatternError(tr("That reference has no direction."))
    return vec.normalize()


def _is_line(edge):
    # (straight whatever curve it has: a tapered extrude's upright edges are B-splines)
    return edge_kind.is_straight(edge)


def _ends_direction(edge):
    """(start, unit direction) of a straight edge, from its ends (any curve)."""
    a = edge.valueAt(edge.FirstParameter)
    return a, _unit(edge.valueAt(edge.LastParameter) - a)


def _is_circle(edge):
    return edge_kind.is_circle(edge)


ORIGIN_NAMES = {
    "X_Axis": tr("X Axis"),
    "Y_Axis": tr("Y Axis"),
    "Z_Axis": tr("Z Axis"),
    "XY_Plane": tr("XY Plane"),
    "XZ_Plane": tr("XZ Plane"),
    "YZ_Plane": tr("YZ Plane"),
}


def ref_label(ref):
    """How a picked reference is shown in a selection box (Fusion's origin names)."""
    if not ref:
        return ""
    obj, sub = ref
    if not alive(obj):
        return ""
    role = getattr(obj, "Role", "")
    if role in ORIGIN_NAMES:
        return ORIGIN_NAMES[role]
    if obj.TypeId in LINE_TYPES + PLANE_TYPES:
        return obj.Label
    if sub:
        element = known_text(sub.rstrip("0123456789") or sub)
        return tr("{element} of {name}", element=element, name=obj.Label)
    return obj.Label


def direction_of(ref):
    """(point, unit vector) of a rectangular pattern direction, body coordinates.
    A straight edge or axis, or the normal of a flat face or plane."""
    obj, sub = ref
    if obj.TypeId in LINE_TYPES:
        return _line_of_datum(obj)
    if obj.TypeId in PLANE_TYPES:
        return _plane_of_datum(obj)
    if not sub:
        raise PatternError(tr("Pick a straight edge, an axis or a flat face for the direction."))
    element = _element(obj, sub)
    if sub.startswith("Edge"):
        if not _is_line(element):
            raise PatternError(tr("The direction must be a straight edge. Pick a straight edge."))
        return _ends_direction(element)
    if sub.startswith("Face"):
        if not flat_faces.flat(element):
            raise PatternError(tr("Only a flat face gives a direction (its normal)."))
        return element.CenterOfMass, _unit(element.normalAt(0, 0))
    raise PatternError(tr("Pick a straight edge, an axis or a flat face for the direction."))


def axis_of(ref):
    """(point, unit vector) of a circular pattern axis, body coordinates: an axis, a
    straight edge, a circular edge (its centre line) or a round face (its axis)."""
    obj, sub = ref
    if obj.TypeId in LINE_TYPES:
        return _line_of_datum(obj)
    if not sub:
        raise PatternError(tr("Pick an axis, a straight or round edge, or a round face."))
    element = _element(obj, sub)
    if sub.startswith("Edge"):
        if _is_line(element):
            return _ends_direction(element)
        if _is_circle(element):
            return App.Vector(element.Curve.Center), _unit(element.Curve.Axis)
        raise PatternError(tr("That edge has no axis. Pick a straight or round edge."))
    if sub.startswith("Face"):
        surface = element.Surface
        if surface.TypeId in ("Part::GeomCylinder", "Part::GeomCone"):
            return App.Vector(surface.Center), _unit(surface.Axis)
        raise PatternError(tr("That face has no axis. Pick a round face (a hole or a shaft)."))
    raise PatternError(tr("Pick an axis, a straight or round edge, or a round face."))


def plane_of(ref):
    """(point, unit normal) of a mirror plane, body coordinates."""
    obj, sub = ref
    if obj.TypeId in PLANE_TYPES:
        return _plane_of_datum(obj)
    if sub.startswith("Face"):
        element = _element(obj, sub)
        if not flat_faces.flat(element):
            raise PatternError(tr("The mirror plane must be flat. Pick a flat face or a plane."))
        return element.CenterOfMass, _unit(element.normalAt(0, 0))
    raise PatternError(tr("Pick a plane or a flat face to mirror across."))


# -- references of another body or component ---------------------------------------------------
# direction_of, axis_of, plane_of and path_edges read a reference in the coordinates of the body
# it is in. For a reference of another body that stands somewhere else (another component's shaft,
# a face of a part that was moved) those are not the patterned body's: a Mirror across another
# part's face mirrored somewhere else, a Circular Pattern turned about the wrong place, without a
# word (hunt of 2026-12-21). option_frame says where that body stood, seen from the patterned
# one, when the reference was picked. It is kept with the pattern and not read again: parts that
# are moved or jointed later do not change a pattern made before, as in Fusion (constructions do
# the same: construct._freeze).
REFERENCES = ("direction", "direction2", "axis", "plane", "path")


def _frame_note(ref, place):
    turn = place.Rotation.Q
    return {
        "of": [ref[0].Name, ref[1] or ""],
        "base": [place.Base.x, place.Base.y, place.Base.z],
        "turn": [turn[0], turn[1], turn[2], turn[3]],
    }


def option_frame(options, key, body=None):
    """Where the body of the reference `key` stands, seen from the patterned body."""
    ref = options.get(key)
    if ref is None:
        return App.Placement()
    note = (options.get("frames") or {}).get(key)
    if note and note.get("of") == [ref[0].Name, ref[1] or ""]:
        return App.Placement(App.Vector(*note["base"]), App.Rotation(*note["turn"]))
    if body is None:
        body = target_body(options)
    if body is None or owner_body(ref[0]) is body:
        return App.Placement()
    from . import component_pattern

    try:
        place = stood.place_of(body).inverse().multiply(component_pattern.frame_of(ref[0]))
    except Exception:
        return App.Placement()
    if place.Base.Length < 1e-9 and place.Rotation.isSame(App.Rotation(), 1e-12):
        return App.Placement()
    return place


def _seen(found, frame):
    point, vector = found
    if frame.isIdentity():
        return point, vector
    return frame.multVec(point), frame.Rotation.multVec(vector)


def option_direction(options, key, body=None):
    """direction_of() the reference `key`, in the patterned body's coordinates."""
    return _seen(direction_of(options[key]), option_frame(options, key, body))


def option_axis(options, body=None):
    return _seen(axis_of(options["axis"]), option_frame(options, "axis", body))


def option_plane(options, body=None):
    return _seen(plane_of(options["plane"]), option_frame(options, "plane", body))


def option_path(options, body=None):
    edges = path_edges(options["path"])
    frame = option_frame(options, "path", body)
    if frame.isIdentity():
        return edges
    return [_moved(edge, frame) for edge in edges]


def _frames_now(options, body=None):
    """The frames to keep with a pattern (those that are not the patterned body's own)."""
    notes = {}
    for key in REFERENCES:
        frame = option_frame(options, key, body)
        if not frame.isIdentity():
            notes[key] = _frame_note(options[key], frame)
    return notes


def frames_now(obj):
    """The references a pattern has in other bodies are taken from where those stand now (stood.use_now)."""
    meta = load_meta(obj)
    if not is_pattern(obj) or not meta.get("frames"):
        return
    options = read(obj)[1]
    options["frames"] = {}
    meta["frames"] = _frames_now(options, feature_body(obj))
    _save_meta(obj, meta)


def _frames_kept(obj, options):
    """The frames of a pattern's references as they were kept (none kept: the body's own, as
    every pattern made before 2026-12-21 was built)."""
    kept = load_meta(obj).get("frames") or {}
    notes = {}
    for key in REFERENCES:
        ref = options.get(key)
        if ref is None:
            continue
        note = kept.get(key)
        if note:
            notes[key] = dict(note, of=[ref[0].Name, ref[1] or ""])
        else:
            notes[key] = _frame_note(ref, App.Placement())
    return notes


def native_axis_ref(ref):
    """FreeCAD's PolarPattern takes an axis or an edge, not a face: a round face is
    replaced by one of its circular edges (same axis)."""
    obj, sub = ref
    if not sub.startswith("Face"):
        return ref
    face = _element(obj, sub)
    point, axis = axis_of(ref)
    face_edges = None  # listed once, not again for every circular edge (efficiency S09-13)
    for i, edge in enumerate(obj.Shape.Edges, start=1):
        if not _is_circle(edge):
            continue
        if face_edges is None:
            face_edges = face.Edges
        if not any(edge.isSame(e) for e in face_edges):
            continue
        if abs(abs(_unit(edge.Curve.Axis).dot(axis)) - 1.0) > 1e-9:
            continue
        offset = App.Vector(edge.Curve.Center) - point
        if (offset - axis * offset.dot(axis)).Length < 1e-6:
            return (obj, "Edge%d" % i)
    raise PatternError(tr("This round face has no circular edge to use as the axis. Pick an axis."))


def to_global(body, point=None, vector=None):
    place = stood.place_of(body) if body is not None else App.Placement()
    out = []
    if point is not None:
        out.append(place.multVec(point))
    if vector is not None:
        out.append(place.Rotation.multVec(vector))
    return out[0] if len(out) == 1 else tuple(out)


# -- what is patterned -----------------------------------------------------------------------
def _features(options):
    """The picked features in timeline order, whatever order they were clicked in (FreeCAD
    repeats them in list order: a boss picked after the hole in it filled the hole)."""
    found = [obj for obj, sub in options["objects"] if not sub and is_solid_feature(obj)]
    return in_timeline_order(found)


def in_timeline_order(features):
    body = owner_body(features[0]) if features else None
    if body is None:
        return list(features)
    order = {o.Name: i for i, o in enumerate(body.Group)}
    return sorted(features, key=lambda o: order.get(o.Name, len(order)))


def _faces(options):
    return [(obj, sub) for obj, sub in options["objects"] if sub.startswith("Face")]


def _bodies(options):
    return [obj for obj, sub in options["objects"] if obj.TypeId == "PartDesign::Body"]


def target_body(options):
    for obj, _sub in options.get("objects") or []:
        body = owner_body(obj)
        if body is not None:
            return body
    return None


def quantity_formulas(options):
    """The quantity fields that follow a parameter or formula."""
    exprs = options.get("expressions") or {}
    return [k for k in ("quantity", "quantity2") if (exprs.get(k) or "").strip()]


def adjusts(options):
    """True when Compute Option Adjust has something to compute again: a pattern of
    features with one among them that ends elsewhere at another place (an extrude, a hole or a
    revolve To Object: pattern_adjust.runner; other features' copies are identical anyway)."""
    if options.get("compute") != "adjust" or options.get("pattern_type") != "features":
        return False
    from . import pattern_adjust

    return any(pattern_adjust.runner(f) is not None for f in _features(options))


def implementation(kind, options):
    """'native' (FreeCAD's pattern features) or 'engine' (Fission 180's PatternFeature)."""
    if kind == "path":
        return "engine"
    if adjusts(options):
        return "engine"  # FreeCAD's pattern features copy the feature's result as it is
    if options.get("suppressed") and kind != "mirror":
        return "engine"  # FreeCAD's pattern features cannot leave an instance out
    if quantity_formulas(options) and kind != "mirror":
        return "engine"  # a count that follows a parameter: Fission 180's feature recounts
    kind_type = options["pattern_type"]
    if kind_type == "faces":
        return "engine"
    if options.get("crowded"):
        return "engine"  # (the dialog: only Fission 180's can wait for OK, pattern_light.crowded)
    used = {"rectangular": ("direction", "direction2"), "circular": ("axis",), "mirror": ("plane",)}
    if any(not option_frame(options, key).isIdentity() for key in used.get(kind, ())):
        return "engine"  # FreeCAD's own read another body's reference as if it were this one's
    if kind == "mirror" and _flat_not_plane(options.get("plane")):
        return "engine"  # FreeCAD's Mirrored takes only a Plane surface as its mirror face
    if kind == "rectangular" and any(
        _flat_not_plane(options.get(k)) for k in ("direction", "direction2")
    ):
        return "engine"  # (and its LinearPattern only a Plane as a direction face)
    if kind == "rectangular" and any(
        _straight_not_line(options.get(k)) for k in ("direction", "direction2")
    ):
        return "engine"  # (and only a Line as a direction edge)
    if kind == "circular" and _straight_not_line(options.get("axis")):
        return "engine"  # (its PolarPattern too, as an axis)
    if kind_type == "bodies" and _surface_pick(options):
        return "engine"  # FreeCAD's Mirrored needs a solid; Fission 180's stitches (surface-4)
    if kind_type == "features" and not natively_patternable(_features(options)):
        return "engine"
    return "native"


def _flat_not_plane(ref):
    """True for a flat face whose surface is not a Plane (a tapered extrude's B-spline wall:
    flat_faces), which FreeCAD's own features refuse as a plane."""
    try:
        obj, sub = ref
        if not sub or not sub.startswith("Face"):
            return False
        face = obj.Shape.getElement(sub)
        return face.Surface.TypeId != "Part::GeomPlane" and flat_faces.flat(face)
    except Exception:
        return False


def _straight_not_line(ref):
    """True for a straight edge whose curve is not a Line (a tapered extrude's upright edge,
    a B-spline: edge_kind.is_straight), which FreeCAD's own features refuse as a line."""
    try:
        obj, sub = ref
        if not sub or not sub.startswith("Edge"):
            return False
        edge = obj.Shape.getElement(sub)
        return not edge_kind.is_line(edge) and edge_kind.is_straight(edge)
    except Exception:
        return False


def _is_surface(body):
    try:
        from . import surfmod

        return surfmod.is_surface_body(body)
    except Exception:
        return False


def _surface_pick(options):
    """True when the body picked for a pattern of bodies is a surface body (surface-4)."""
    try:
        from . import surfmod

        picked = _bodies(options)
        return bool(picked) and surfmod.is_surface_body(picked[0])
    except Exception:
        return False


def total_instances(kind, options):
    """How many instances the pattern has, the original included."""
    if kind == "mirror":
        return 2
    if kind == "circular":
        kind_of = "symmetric" if options["circular_type"] == "symmetric" else "one"
        return core.instance_count(options["quantity"], kind_of)
    if by_points(kind, options):
        if options["path"] is None:
            return 1
        return len(point_offsets(_Path(path_edges(options["path"])), 0.0)[1])
    total = core.instance_count(options["quantity"], options["direction_type"])
    if kind == "rectangular" and options.get("direction2") is not None:
        total *= core.instance_count(options["quantity2"], options["direction_type2"])
    return total


def check(kind, options):
    """Raise NeedsPick / PatternError when the pattern cannot be built yet."""
    ptype = options["pattern_type"]
    mirror = kind == "mirror"
    if ptype == "features":
        if not _features(options):
            raise NeedsPick(
                tr("Select the features to mirror: click them in the timeline.")
                if mirror
                else tr("Select the features to pattern: click them in the timeline.")
            )
    elif ptype == "faces":
        if not _faces(options):
            raise NeedsPick(
                tr("Select the faces to mirror (all faces of a hole or a boss).")
                if mirror
                else tr("Select the faces to pattern (all faces of a hole or a boss).")
            )
    elif ptype == "bodies":
        bodies = _bodies(options)
        if not bodies:
            raise NeedsPick(
                tr("Select the bodies to mirror (or features in the timeline).")
                if mirror
                else tr("Select the bodies to pattern (or features in the timeline).")
            )
        for body in bodies:  # several bodies: one step, every body copied (Fusion)
            if body.Tip is None or body.Shape.isNull():
                raise PatternError(tr("{body} has no solid to copy yet.", body=body.Label))
        if len(bodies) > 1 and mirror and not makes_bodies(kind, options):
            if _surface_pick(options) or any(_is_surface(b) for b in bodies[1:]):
                raise PatternError(
                    tr("Join stitches one surface body at a time: mirror the surface bodies one "
                    "by one, or choose Operation New Body.")
                )
    elif ptype == "components":  # components-2: component_pattern.py
        from . import component_pattern

        component_pattern.check(kind, options)
    elif ptype == "construction":  # construct_pattern.py
        from . import construct_pattern

        construct_pattern.check(kind, options)
    else:
        raise PatternError(tr("Unknown pattern type {type}.", type="%r" % (ptype,)))
    core.check_total(total_instances(kind, options))
    if kind == "rectangular":
        if options["direction"] is None:
            raise NeedsPick(tr("Select Direction 1: an edge, an axis or a flat face."))
        _check_direction(options, "")
        if options["direction2"] is not None:
            _check_direction(options, "2")
    elif kind == "circular":
        if options["axis"] is None:
            raise NeedsPick(tr("Select the axis: an axis, an edge or a round face."))
        axis_of(options["axis"])
        if int(options["quantity"]) < 1:
            raise PatternError(tr("The quantity must be at least 1."))
        if options["circular_type"] != "full":
            angle = float(options["angle"])
            if abs(angle) < 1e-9:
                raise PatternError(tr("The total angle must not be 0."))
            if abs(angle) > 360.0 + 1e-9:
                raise PatternError(tr("The total angle can be at most 360 deg."))
    elif kind == "mirror":
        if options["plane"] is None:
            raise NeedsPick(tr("Select the mirror plane: a plane or a flat face."))
        plane_of(options["plane"])
    elif kind == "path":
        if options["path"] is None:
            raise NeedsPick(tr("Select the path: an edge or a sketch curve."))
        path_edges(options["path"])
        if not by_points(kind, options):
            if int(options["quantity"]) < 1:
                raise PatternError(tr("The quantity must be at least 1."))
            core.check_distance(options["quantity"], options["distance"])
        _check_start(options.get("start_point"))
    else:
        raise PatternError(tr("Unknown pattern {kind}.", kind="%r" % (kind),))
    if options.get("compute", "optimized") not in ("optimized", "identical", "adjust"):
        raise PatternError(tr("Compute Option must be Optimized, Identical or Adjust."))


def _check_direction(options, suffix):
    direction_of(options["direction" + suffix])
    quantity = int(options["quantity" + suffix])
    if quantity < 1:
        raise PatternError(tr("The quantity must be at least 1."))
    core.check_distance(quantity, options["distance" + suffix])


# -- building --------------------------------------------------------------------------------
@stood.asked_for("feature")
def build(kind, options, feature=None, name=None):
    """Create the pattern, or update `feature` with new options. Returns the feature (a new
    object when the change needs the other kind of feature: FreeCAD's or Fission 180's; it
    keeps the place in the timeline)."""
    from . import extrude

    place = extrude.timeline_place(feature) if feature is not None and alive(feature) else None
    made = _build(kind, options, feature, name)
    if place is not None and made is not feature:
        extrude.take_timeline_place(made, place)
    return made


def _build(kind, options, feature, name):
    options = with_defaults(options)
    check(kind, options)
    if options["pattern_type"] == "components":  # components-2: instances of a component
        from . import component_pattern

        return component_pattern.build(kind, options, feature, name)
    if options["pattern_type"] == "construction":
        from . import construct_pattern

        return construct_pattern.build(kind, options, feature, name)
    if feature is not None and _is_construction_pattern(feature):
        remove(feature)  # the copies were planes, axes or points
        feature = None
    if feature is not None and _is_component_pattern(feature):
        remove(feature)  # the copies were instances of a component
        feature = None
    if makes_bodies(kind, options):
        return _build_body_copies(kind, options, feature, name)
    if feature is not None and is_body_pattern(feature):
        remove(feature)  # the copies were new bodies; now they join the body
        feature = None
    impl = implementation(kind, options)
    body = target_body(options)
    if body is None:
        raise PatternError(tr("The picked objects are not in a body."))
    wanted = NATIVE[kind] if impl == "native" else ENGINE
    if feature is not None and alive(feature):
        same = feature.TypeId == wanted and kind_of(feature) == kind
        if same and owner_body(feature) is body:
            _update(feature, kind, options)
            _sync_followers(feature, kind, options)
            return feature
    new = _create(body, kind, wanted, name or TITLES[kind].replace(" ", ""), feature)
    try:
        _update(new, kind, options)
    except Exception:
        _delete(new)
        raise
    if feature is not None and alive(feature):
        label = feature.Label
        was_tip = owner_body(feature) is not None and owner_body(feature).Tip is feature
        _same_visibility(feature, new)
        # Later steps built on the old pattern (a sketch on its top face, a fillet on its
        # edges, another pattern of it) move over to the new one; FreeCAD would just drop
        # those references when the old one is deleted.
        relink_dependents(feature, new)
        from . import configurations, modify_bodies, pattern_copies

        configurations.step_replaced(feature, new)  # (its columns in the configuration table)
        pattern_copies.renamed(feature, new)
        stood.hand_over(feature, new)
        modify_bodies.move_followers(feature, new)  # (they are synced to `new` below)
        _delete(feature)
        new.Label = label
        if was_tip:
            body.Tip = new
    _sync_followers(new, kind, options)
    return new


def _joins_several(kind, options):
    """A Mirror of several bodies with Operation Join: every body joined with its own mirror
    image, one timeline step (the lead in the first body, a follower in each other one)."""
    return (
        kind == "mirror"
        and options.get("pattern_type") == "bodies"
        and not makes_bodies(kind, options)
        and len(_bodies(options)) > 1
    )


def _sync_followers(feature, kind=None, options=None):
    """A Mirror (Join) of several bodies: a MirrorFollower in each other body. A pattern of
    an extrude that cut other bodies repeats the cut there too (a hidden follower step in
    each of them, pattern_adjust.py)."""
    if (
        kind == "mirror"
        and options is not None
        and options.get("pattern_type") == "bodies"
        and not makes_bodies(kind, options)
    ):
        from . import modify_bodies

        others = _bodies(options)[1:]
        modify_bodies.sync(
            feature, [(b, None) for b in others], modify_bodies.MirrorFollower, "Mirror"
        )
        return
    from . import pattern_adjust

    pattern_adjust.sync_followers(feature)


def _create(body, kind, type_id, name, replacing=None):
    doc = body.Document
    if replacing is not None and alive(replacing) and owner_body(replacing) is body:
        obj = doc.addObject(type_id, name)
        body.insertObject(obj, replacing, False)
    else:
        obj = body.newObject(type_id, name)
        body.Tip = obj  # newObject() does not move the Tip for pattern features
    if type_id == ENGINE:
        PatternFeature(obj)
        _attach_view_provider(obj)
    _mark(obj, kind)
    if hasattr(obj, "Refine"):
        obj.Refine = True  # Fusion never leaves seam faces
    return obj


def _mark(obj, kind):
    if "Fission180Type" not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
    obj.Fission180Type = FISSION180_TYPE[kind]
    if META not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", META, "Base", "", 4)


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .pattern_ui import ViewProviderPattern

        ViewProviderPattern(obj.ViewObject)
    except Exception:
        pass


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


def _same_visibility(old, new):
    """A pattern rebuilt in the middle of the timeline stays hidden like the step it replaces
    (FreeCAD shows a new feature, which drew it over the part)."""
    if not App.GuiUp:
        return
    try:
        new.ViewObject.Visibility = bool(old.ViewObject.Visibility)
    except Exception:
        pass


# -- later steps that use a pattern which is rebuilt as another feature -------------------------
# Changing a pattern can need the other kind of feature (FreeCAD's LinearPattern cannot leave a
# copy out, follow a parameter in its count or repeat faces; Fission 180's PatternFeature can), so
# the step is rebuilt as a new object. Fusion keeps everything that was built on the pattern: a
# sketch on its top face, a fillet on its edges. FreeCAD clears links to a deleted object, so
# before the old one goes, every link to it is moved to the new one, each face / edge / vertex
# found again on the new shape by where it is.
_CHAIN = {"BaseFeature", "_Body", "Group", "Tip", "Origin"}
_ELEMENT = re.compile(r"^(Face|Edge|Vertex)(\d+)$")


def _quiet():
    from .preview import quiet

    return quiet()


def _computed(obj):
    """obj recomputed on its own (its base is up to date), quietly: (True if it has a shape)."""
    try:
        with _quiet():
            obj.recompute()
    except Exception:
        pass
    try:
        return not obj.Shape.isNull()
    except Exception:
        return False


def _sample_points(element):
    """A few points that lie on `element` (inside a face, along an edge)."""
    kind = element.ShapeType
    if kind == "Vertex":
        return [element.Point]
    if kind == "Edge":
        a, b = element.FirstParameter, element.LastParameter
        return [element.valueAt(a + (b - a) * t) for t in (0.5, 0.31, 0.73)]
    points = []
    try:
        u0, u1, v0, v1 = element.ParameterRange
        for fu, fv in ((0.5, 0.5), (0.31, 0.37), (0.71, 0.67), (0.29, 0.73), (0.73, 0.27)):
            p = element.valueAt(u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv)
            if element.isInside(p, 1e-6, True):
                points.append(p)
    except Exception:
        pass
    if not points:  # a narrow face (a ring, a sliver): the middles of its facets
        try:
            vertices, triangles = element.tessellate(0.5)
            surface = element.Surface
            for a, b, c in triangles[:5]:
                middle = (vertices[a] + vertices[b] + vertices[c]) * (1.0 / 3.0)
                points.append(surface.value(*surface.parameter(middle)))
        except Exception:
            points = []
    return points or [element.CenterOfMass]


def _size(element):
    kind = element.ShapeType
    if kind == "Face":
        return element.Area
    if kind == "Edge":
        return element.Length
    return 0.0


def twin_element(shape, element, tol=1e-6):
    """Name ("Face7") of the element of `shape` at the place of `element` (the same plane
    and spot, the same edge line...), or None. When a face was split or grew (a copy left
    out), the one covering most of it wins."""
    kind = element.ShapeType
    pool = {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}.get(kind)
    if not pool:
        return None
    points = _sample_points(element)
    probes = [Part.Vertex(p) for p in points]
    size = _size(element)
    # the element's own surface / curve type, read once (a B-spline surface is copied on
    # every read; efficiency sweep S09-13); when it cannot be read, no candidate matches,
    # as when it failed for each one
    try:
        if kind == "Face":
            want = element.Surface.TypeId
        elif kind == "Edge":
            want = element.Curve.TypeId
    except Exception:
        return None
    best = None
    for i, candidate in enumerate(pool, start=1):
        try:
            if kind == "Face" and candidate.Surface.TypeId != want:
                continue
            if kind == "Edge" and candidate.Curve.TypeId != want:
                continue
            box = candidate.BoundBox
            box.enlarge(10 * tol)
            if not any(box.isInside(p) for p in points):
                continue
            hits = sum(1 for v in probes if candidate.distToShape(v)[0] < 10 * tol)
        except Exception:
            continue
        if not hits:
            continue
        key = (hits, -abs(_size(candidate) - size))
        if best is None or key > best[0]:
            best = (key, i)
    return "%s%d" % (kind, best[1]) if best is not None else None


def _mapped(sub, old_shape, new_shape, cache):
    """`sub` of the old pattern ("Face5", or a long name ending in it) as the same place on
    the new shape; the old name when it cannot be found."""
    if not sub or new_shape is None:
        return sub
    short = sub.split(".")[-1]
    if not _ELEMENT.match(short):
        return sub
    if short not in cache:
        found = None
        try:
            found = twin_element(new_shape, old_shape.getElement(short))
        except Exception:
            found = None
        cache[short] = found or short
    return cache[short]


def _swapped(value, old, new, old_shape, new_shape, cache):
    """(value with `old` replaced by `new` and its element names mapped, changed?)."""
    if value is None:
        return value, False
    if hasattr(value, "TypeId"):  # a single link
        return (new, True) if value is old else (value, False)
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "TypeId"):
        obj, subs = value
        if obj is not old:
            return value, False
        if isinstance(subs, str):
            return (new, _mapped(subs, old_shape, new_shape, cache)), True
        return (new, [_mapped(s, old_shape, new_shape, cache) for s in subs]), True
    if isinstance(value, (list, tuple)):
        out, changed = [], False
        for item in value:
            swapped, did = _swapped(item, old, new, old_shape, new_shape, cache)
            out.append(swapped)
            changed = changed or did
        return out, changed
    return value, False


def relink_dependents(old, new):
    """Point every object that links to `old` (except the body's own history chain) at `new`,
    with its faces/edges/vertices found again on `new`'s shape (a sketch's projected edges
    are projected again: sketch_external). Returns the objects changed."""
    from . import sketch_external

    if old is None or new is None or old is new:
        return []
    users = [o for o in old.InList if o is not new and o.TypeId != "PartDesign::Body"]
    if not users:
        return []
    old_shape = None
    try:
        old_shape = old.Shape if not old.Shape.isNull() else None
    except Exception:
        old_shape = None
    new_shape = new.Shape if _computed(new) else None
    cache = {}
    changed = []

    def rename(name):  # a projected edge of a sketch, found again on `new` (None: gone)
        if old_shape is None:
            return None
        try:
            return twin_element(new.Shape, old_shape.getElement(name))
        except Exception:
            return None

    for user in users:
        for prop in user.PropertiesList:
            if prop in _CHAIN:
                continue
            if prop == "ExternalGeometry" and sketch_external.is_sketch(user):
                # read-only in FreeCAD 1.1 (the setattr below failed in silence and the
                # projected edges froze when `old` went): projected again from `new`
                if sketch_external.relink(user, old, new, rename) and user not in changed:
                    changed.append(user)
                continue
            try:
                kind = user.getTypeIdOfProperty(prop)
            except Exception:
                continue
            if not kind.startswith(("App::PropertyLink", "App::PropertyXLink")):
                continue
            try:
                value = getattr(user, prop)
            except Exception:
                continue
            if old_shape is None:
                swapped, did = _swapped(value, old, new, None, None, cache)
            else:
                swapped, did = _swapped(value, old, new, old_shape, new_shape, cache)
            if not did:
                continue
            try:
                setattr(user, prop, swapped)
                if user not in changed:
                    changed.append(user)
            except Exception:
                pass
    return changed


# -- a pattern whose features were all deleted -----------------------------------------------------
# FreeCAD's pattern features return without touching their shape when none of the features they
# repeat is left (FeatureTransformed.cpp: "originals.empty() -> StdReturn"): the part kept the
# copies of a deleted hole, and froze there (a later change of the box never reached the steps
# after the pattern). Fusion shows such a pattern with a warning and it adds nothing: Fission 180
# passes the shape before it through and says why in the timeline.
WARNING_PROP = "Fission180Warning"  # the timeline shows this text as the step's warning
ORPHAN_NOTE = (
    tr("Nothing to repeat: the features it used were deleted or suppressed. Edit it to pick "
    "others, or delete it.")
)


def live_originals(obj):
    return [o for o in (getattr(obj, "Originals", None) or []) if alive(o) and not _suppressed(o)]


def _suppressed(obj):
    try:
        return bool(getattr(obj, "Suppressed", False))
    except Exception:
        return False


def orphaned(obj):
    """True for a pattern of features (FreeCAD's or Fission 180's) with nothing left to repeat."""
    try:
        if kind_of(obj) is None or is_body_pattern(obj) or _suppressed(obj):
            return False
        if obj.TypeId == ENGINE:
            if _enum_get(obj, "PatternType") != "features":
                return False
        elif getattr(obj, "TransformMode", "Features") != "Features":
            return False
        return not live_originals(obj)
    except Exception:
        return False


def set_note(obj, text):
    """The warning the timeline shows on a step ('' clears it); never marks it for recompute."""
    if WARNING_PROP not in obj.PropertiesList:
        if not text:
            return
        # 4 = hidden, 16 = changing it does not mark the step for recompute
        obj.addProperty(
            "App::PropertyString", WARNING_PROP, "Fission180", "Timeline warning", 4 | 16
        )
    if getattr(obj, WARNING_PROP) != text:
        setattr(obj, WARNING_PROP, text)


def _base_shape(obj):
    base = getattr(obj, "BaseFeature", None)
    if base is not None and not base.Shape.isNull():
        return base.Shape.copy()
    return Part.Shape()


class OrphanWatch:
    """Document observer: right after FreeCAD recomputes one of its pattern features that has
    nothing left to repeat, its shape becomes the shape before it (see above)."""

    def slotRecomputedObject(self, obj):
        try:
            if obj.TypeId not in KIND_OF_TYPE:
                return
            if orphaned(obj):
                obj.Shape = _base_shape(obj)
                set_note(obj, ORPHAN_NOTE)
            elif getattr(obj, WARNING_PROP, "") == ORPHAN_NOTE:
                set_note(obj, "")
        except Exception:
            pass


_ORPHANS = {"observer": None}


def install_orphan_watch():
    if _ORPHANS["observer"] is None:
        _ORPHANS["observer"] = OrphanWatch()
        App.addDocumentObserver(_ORPHANS["observer"])


def show_tip(body):
    # (a pattern of components has a component, not a body, as its "body": nothing to show;
    # Esc in Rectangular Pattern with Components warned "'App.Part' object has no attribute
    # 'Tip'": the book replay, Tesla Turbine)
    tip = getattr(body, "Tip", None) if body is not None else None
    if tip is None:
        return
    try:
        if App.GuiUp and tip.ViewObject is not None:
            tip.ViewObject.Visibility = True
        else:
            tip.Visibility = True
    except Exception:
        pass


def remove(feature):
    """Take a pattern out again (a dialog's preview that is cancelled or dropped)."""
    if not alive(feature):
        return
    if _is_component_pattern(feature):  # components-2: the step and its instances
        from . import component_pattern

        component_pattern.remove(feature)
        return
    if _is_construction_pattern(feature):
        from . import construct_pattern

        construct_pattern.remove(feature)
        return
    from . import modify_bodies

    modify_bodies.remove_all(feature)
    if is_body_pattern(feature):
        _remove_body_copies(feature)
        return
    body = owner_body(feature)
    was_tip = body is not None and body.Tip is feature
    _delete(feature)
    if was_tip:
        show_tip(body)


def load_meta(obj):
    try:
        return json.loads(getattr(obj, META, "") or "{}")
    except Exception:
        return {}


def _save_meta(obj, meta):
    if META not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", META, "Base", "", 4)
    text = json.dumps(meta, sort_keys=True)
    if getattr(obj, META) != text:
        setattr(obj, META, text)


def _link(ref):
    obj, sub = ref
    return (obj, [sub])


def _set(obj, prop, value):
    """Set a property only when it changes (no needless recompute of what follows)."""
    current = getattr(obj, prop)
    if hasattr(current, "Value"):
        if abs(current.Value - float(value)) < 1e-12:
            return
    elif current == value:
        return
    setattr(obj, prop, value)


def _set_link(obj, prop, ref):
    value = _link(ref) if ref is not None else None
    current = getattr(obj, prop)
    if value is None:
        if current is not None:
            setattr(obj, prop, None)
        return
    if current is None or current[0] is not value[0] or list(current[1]) != value[1]:
        setattr(obj, prop, value)


def _update(obj, kind, options):
    if obj.TypeId == ENGINE:
        _update_engine(obj, kind, options)
    else:
        _update_native(obj, kind, options)
    meta = {
        "v": 1,
        "kind": kind,
        "pattern_type": options["pattern_type"],
        "distribution": options["distribution"],
        "direction_type": options["direction_type"],
        "direction_type2": options["direction_type2"],
        "circular_type": options["circular_type"],
        "quantity": int(options["quantity"]),
        "quantity2": int(options["quantity2"]),
        "orientation": options["orientation"],
        "expressions": {k: v for k, v in options["expressions"].items() if v},
        "compute": options.get("compute", "optimized"),
        "frames": _frames_now(options, owner_body(obj)),
    }
    if options.get("start_point") is not None:
        meta["start_point"] = float(options["start_point"])
    _save_meta(obj, meta)


# -- FreeCAD's pattern features ------------------------------------------------------------------
def _update_native(obj, kind, options):
    ptype = options["pattern_type"]
    if ptype == "bodies":
        _set(obj, "TransformMode", "Whole shape")  # no-tr
        if list(obj.Originals):
            obj.Originals = []
        body = _bodies(options)[0]
        if owner_body(obj) is not body:
            raise PatternError(tr("A body pattern must live in the body it copies."))
    else:
        _set(obj, "TransformMode", "Features")
        wanted = _features(options)
        if [o.Name for o in obj.Originals] != [o.Name for o in wanted]:
            obj.Originals = wanted
    if kind == "rectangular":
        _native_direction(obj, options, "")
        if options["direction2"] is not None:
            _native_direction(obj, options, "2")
        else:
            _set_link(obj, "Direction2", None)
            _set(obj, "Occurrences2", 1)
            _set(obj, "Mode2", "Spacing")
            _set_list(obj, "Spacings2", [])
            _clear_expressions(obj, ("Length2", "Offset2", "Spacings2"))
    elif kind == "circular":
        _native_circular(obj, options)
    elif kind == "mirror":
        _set_link(obj, "MirrorPlane", options["plane"])


def _set_list(obj, prop, values):
    values = [float(v) for v in values]
    current = list(getattr(obj, prop))
    if len(current) != len(values) or any(abs(a - b) > 1e-12 for a, b in zip(current, values)):
        setattr(obj, prop, values)


def _clear_expressions(obj, props):
    engine = dict(obj.ExpressionEngine)
    for prop in props:
        if prop in engine:
            obj.setExpression(prop, None)


def _formula(options, key, doc):
    """The formula typed for a value field, in FreeCAD's expression syntax ('' if none)."""
    from . import parameters, parameters_core

    text = (options["expressions"].get(key) or "").strip()
    if not text:
        return ""
    return parameters_core.to_freecad(text, parameters.user_names(doc))


def _expr(obj, prop, expr):
    engine = dict(obj.ExpressionEngine)
    if expr:
        if engine.get(prop) != expr:
            obj.setExpression(prop, expr)
    elif prop in engine:
        obj.setExpression(prop, None)


def _signed(obj, prop, formula, backwards):
    """Which way a pattern goes (FreeCAD's Reversed): the sign of the distance or angle, and
    with a formula the sign it has now. FreeCAD's distances are never negative: a parameter
    that went from 20 to -20 failed the pattern ("Pattern length too small"), and an angle
    of -90 still turned the +90 way (hunt of 2026-12-21)."""
    if formula:
        _expr(obj, prop, "(%s) < 0" % formula)
        return
    _expr(obj, prop, "")
    _set(obj, prop, bool(backwards))


def _symmetric_list_expression(quantity, offset_prop):
    """The Spacings walk as an expression of Offset, so the copies follow a parameter."""
    terms = []
    for term in core.symmetric_walk_terms(quantity):
        if term == 1:
            terms.append("%s.Value" % offset_prop)
        else:
            k = -term
            terms.append(
                "(%d * %s.Value == 1 ? %r : -%d * %s.Value)"  # no-tr
                % (k, offset_prop, core.SENTINEL - core.NUDGE, k, offset_prop)
            )
    return "list(%s)" % "; ".join(terms)


def _native_direction(obj, options, suffix):
    ref = options["direction" + suffix]
    _set_link(obj, "Direction" + suffix, ref)
    quantity = max(1, int(options["quantity" + suffix]))
    distance = float(options["distance" + suffix])
    distribution = options["distribution"]
    symmetric = options["direction_type" + suffix] == "symmetric"
    formula = _formula(options, "distance" + suffix, obj.Document)
    occurrences = core.instance_count(quantity, options["direction_type" + suffix])
    length_prop, offset_prop = "Length" + suffix, "Offset" + suffix
    spacings_prop = "Spacings" + suffix
    if not symmetric:
        mode = "Extent" if distribution == "extent" else "Spacing"
        _set(obj, "Mode" + suffix, mode)
        _signed(obj, "Reversed" + suffix, formula, distance < 0)
        _set(obj, "Occurrences" + suffix, occurrences)
        size = abs(distance)
        wrapped = "abs(%s)" % formula if formula else ""
        if mode == "Extent":
            _expr(obj, offset_prop, "")
            _set(obj, length_prop, size)
            _expr(obj, length_prop, wrapped)
        else:
            _expr(obj, length_prop, "")
            _set(obj, offset_prop, size)
            _expr(obj, offset_prop, wrapped)
        _expr(obj, spacings_prop, "")
        _set_list(obj, spacings_prop, [core.SENTINEL] * (occurrences - 1))
        return
    # Symmetric: a walk of gaps, 0, s, .. (n-1)s, then over to -(n-1)s and back up to -s.
    step = abs(core.step_of(quantity, distance, distribution))
    _set(obj, "Mode" + suffix, "Spacing")
    _signed(obj, "Reversed" + suffix, "", False)
    _set(obj, "Occurrences" + suffix, occurrences)
    _expr(obj, length_prop, "")
    if quantity > 1:
        _set(obj, offset_prop, step)
    if formula and quantity > 1:
        if distribution == "extent":
            _expr(obj, offset_prop, "abs(%s) / %d" % (formula, quantity - 1))
        else:
            _expr(obj, offset_prop, "abs(%s)" % formula)
    else:
        _expr(obj, offset_prop, "")
    gaps = [step * t for t in core.symmetric_walk_terms(quantity)]
    if formula and quantity > 1:
        _expr(obj, spacings_prop, _symmetric_list_expression(quantity, offset_prop))
    else:
        _expr(obj, spacings_prop, "")
        _set_list(obj, spacings_prop, core.safe_walk(gaps))


def _native_circular(obj, options):
    ref = native_axis_ref(options["axis"])
    _set_link(obj, "Axis", ref)
    ctype = options["circular_type"]
    quantity = max(1, int(options["quantity"]))
    angle = float(options["angle"])
    formula = _formula(options, "angle", obj.Document)
    occurrences = core.instance_count(quantity, "symmetric" if ctype == "symmetric" else "one")
    if ctype in ("full", "angle"):
        _set(obj, "Mode", "Extent")
        _set(obj, "Occurrences", occurrences)
        if ctype == "full":
            _signed(obj, "Reversed", "", False)
            _expr(obj, "Angle", "")
            _set(obj, "Angle", 360.0)
        else:
            _signed(obj, "Reversed", formula, angle < 0)
            _set(obj, "Angle", min(abs(angle), 360.0))
            # (a parameter may give more than the 360 the dialog takes: once round is the most)
            _expr(obj, "Angle", ("min(abs(%s); 360 deg)" % formula) if formula else "")  # no-tr
        _expr(obj, "Offset", "")
        _expr(obj, "Spacings", "")
        _set_list(obj, "Spacings", [core.SENTINEL] * (occurrences - 1))
        return
    step = abs(angle) / (quantity - 1) if quantity > 1 else 0.0
    _set(obj, "Mode", "Spacing")
    _signed(obj, "Reversed", "", False)
    _set(obj, "Occurrences", occurrences)
    _expr(obj, "Angle", "")
    if quantity > 1:
        _set(obj, "Offset", step)
        turn = "min(abs(%s); 360 deg) / %d" % (formula, quantity - 1)  # no-tr
        _expr(obj, "Offset", turn if formula else "")
        if formula:
            _expr(obj, "Spacings", _symmetric_list_expression(quantity, "Offset"))
        else:
            _expr(obj, "Spacings", "")
            gaps = [step * t for t in core.symmetric_walk_terms(quantity)]
            _set_list(obj, "Spacings", core.safe_walk(gaps))
    else:
        _expr(obj, "Offset", "")
        _expr(obj, "Spacings", "")
        _set_list(obj, "Spacings", [])


# -- Fission 180's own pattern feature ---------------------------------------------------------------
# no-tr: begin (what designs hold)
ENUMS = {
    "PatternType": ["Features", "Faces", "Bodies"],
    "Distribution": ["Extent", "Spacing", "Path Points"],
    "DirectionType": ["One Direction", "Symmetric"],
    "DirectionType2": ["One Direction", "Symmetric"],
    "CircularType": ["Full", "Angle", "Symmetric"],
    "Orientation": ["Identical", "Path Direction"],
    "ComputeOption": ["Optimized", "Identical", "Adjust"],
}
# no-tr: end
ENUM_VALUES = {
    "PatternType": ["features", "faces", "bodies"],
    "Distribution": ["extent", "spacing", "points"],
    "DirectionType": ["one", "symmetric"],
    "DirectionType2": ["one", "symmetric"],
    "CircularType": ["full", "angle", "symmetric"],
    "Orientation": ["identical", "path"],
    "ComputeOption": ["optimized", "identical", "adjust"],
}


def _enum_set(obj, prop, value):
    label = ENUMS[prop][ENUM_VALUES[prop].index(value)]
    if label not in obj.getEnumerationsOfProperty(prop):  # (a pattern made before the choice was there)
        now = getattr(obj, prop)
        setattr(obj, prop, ENUMS[prop])
        setattr(obj, prop, now)
    if getattr(obj, prop) != label:
        setattr(obj, prop, label)


def _enum_get(obj, prop):
    try:
        return ENUM_VALUES[prop][ENUMS[prop].index(getattr(obj, prop))]
    except (ValueError, AttributeError):
        return ENUM_VALUES[prop][0]


class PatternFeature:
    """A PartDesign feature that repeats faces, features FreeCAD's patterns cannot repeat,
    or anything along a path. Its shape is the body before it with the copies joined or
    cut. Saved files store "fission180.pattern.PatternFeature": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Pattern", doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        for prop, labels in ENUMS.items():
            if add("App::PropertyEnumeration", prop, "Dialog choice (Fusion's field)"):
                setattr(obj, prop, labels)
        add("App::PropertyLinkSub", "Faces", "The faces that are patterned")
        add("App::PropertyLinkList", "Originals", "The features that are patterned")
        # (global: they may be in another component, see option_frame)
        add("App::PropertyLinkSubGlobal", "Direction", "Direction 1")
        add("App::PropertyLinkSubGlobal", "Direction2", "Direction 2")
        add("App::PropertyLinkSubGlobal", "Axis", "Axis of a circular pattern")
        add("App::PropertyLinkSubGlobal", "MirrorPlane", "Mirror plane")
        add("App::PropertyLinkSubGlobal", "Path", "Path of a pattern on path")
        if add("App::PropertyInteger", "Quantity", "Instances (the original included)"):
            obj.Quantity = 2
        if add("App::PropertyInteger", "Quantity2", "Instances in direction 2"):
            obj.Quantity2 = 1
        add("App::PropertyDistance", "Distance", "Distance (extent or spacing)")
        add("App::PropertyDistance", "Distance2", "Distance in direction 2")
        if add("App::PropertyAngle", "Angle", "Total angle of a circular pattern"):
            obj.Angle = 360.0
        if add("App::PropertyBool", "Refine", "Merge faces that end up coplanar, like Fusion"):
            obj.Refine = True
        add("App::PropertyIntegerList", "SuppressedCopies", "Copies left out (Suppression)")
        if add(
            "App::PropertyFloat",
            "StartPoint",
            "Pattern on Path: where the distance is counted from, 0 (path start) to 1 (path "
            "end); -1 = nearest the objects",
        ):
            obj.StartPoint = -1.0
        # Mirror / pattern with Operation Join of a surface body: the copies are stitched to
        # it, gaps up to this closed (Fusion's Stitch Tolerance; surface-4)
        if add("App::PropertyLength", "StitchTolerance", "Stitch Tolerance (surface bodies)"):
            obj.StitchTolerance = 1.0
        # no-tr: end

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        if base is not None and _is_open(base.Shape) and _enum_get(obj, "PatternType") == "bodies":
            obj.Shape = _surface_join(obj, base)  # a surface body mirrored and stitched
            return
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise PatternError(tr("A pattern needs a solid before it in the timeline."))
        if orphaned(obj):  # every feature it repeated was deleted: it adds nothing
            obj.Shape = _baked(base.Shape)
            set_note(obj, ORPHAN_NOTE)
            return
        if getattr(obj, WARNING_PROP, "") == ORPHAN_NOTE:
            set_note(obj, "")
        kind = kind_of(obj)
        if is_light(obj):  # its dialog shows the copies as shaded faces; OK builds them
            obj.Shape = _baked(base.Shape)
            return
        try:
            options = read_engine(obj)
            tools = engine_tools(obj, options, base)
            # A path pattern starts where the dialog's arrow is: nearest the objects' centre.
            center = objects_center(options)[0] if kind == "path" else None
            moves = placements(kind, options, tools, center)
            if adjusts(options):
                shape = _adjusted(obj, base.Shape, moves)
            elif tools:
                shape = apply_tools(
                    base.Shape, tools, moves, kind, refine=obj.Refine, title=obj.Label
                )
            else:
                shape = base.Shape.copy()  # only Split Faces are repeated
            # (baked: FreeCAD drops the placement of a shape a step is given. With no copy to
            # join or cut, quantity 1 or every copy left out, the shape is the one before it,
            # placed as its box or cylinder is, and the whole part jumped to the origin)
            obj.Shape = _baked(repeat_splits(obj, shape, moves))
        except PatternError:
            raise
        except Exception as exc:
            from . import pattern_adjust

            if isinstance(exc, pattern_adjust.AdjustError):
                raise PatternError(str(exc))
            # OpenCASCADE's own errors read "<unknown exception data>" in the dialog/timeline
            raise PatternError(kernel_message(exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _is_open(shape):
    try:
        return not shape.isNull() and bool(shape.Faces) and not shape.Solids
    except Exception:
        return False


def _surface_join(obj, base):
    """Mirror (or a pattern) of a surface body with Operation Join: the copies stitched to the
    body with the Stitch Tolerance (Fusion, A: the mirrored surface bodies are stitched; a
    stitch that closes is a solid). surface-4."""
    from . import surfmod

    kind = kind_of(obj)
    try:
        options = read_engine(obj)
        center = objects_center(options)[0] if kind == "path" else None
        moves = placements(kind, options, [(base.Shape.copy(), "add")], center)
        copies = [_moved(base.Shape, move) for move in moves]
        tolerance = float(getattr(obj, "StitchTolerance", 1.0) or 1.0)
        return surfmod.stitch_join(base.Shape, copies, tolerance)
    except PatternError:
        raise
    except Exception as exc:
        raise PatternError(kernel_message(exc))


def _adjusted(obj, base_shape, moves):
    """Compute Option Adjust: every feature that ends elsewhere there built again at each copy
    (pattern_adjust.py), a fillet or chamfer of theirs put on it, the other features' copies
    identical."""
    from . import pattern_adjust

    per_copy, runs, copies, blends = [], [], [], []
    for feature in in_timeline_order(list(obj.Originals)):
        if not alive(feature) or _suppressed(feature):
            continue
        tools = pattern_adjust.adjusted_tools(feature, moves, base_shape)
        if tools is not None:
            per_copy += tools
            runs.append((feature, pattern_adjust.runner(feature)))
            copies.append([tool for tool, _how in tools])
            continue
        plan = pattern_adjust.blend_plan(feature, runs, base_shape) if moves else None
        if plan is not None:
            blends.append((feature, plan))
            continue
        for tool, how in feature_tools(feature):
            per_copy += [(_moved(tool, move), how) for move in moves]
    result = pattern_adjust.apply_adjusted(base_shape, per_copy, refine=obj.Refine)
    for feature, plan in blends:
        result = pattern_adjust.blended(result, base_shape, feature, plan, copies)
    if result.isNull() or not result.Solids:
        raise PatternError(tr("The pattern leaves no solid."))
    solids = result.Solids
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def kernel_message(exc):
    """A geometry kernel failure said in words (its own text is often empty or internal)."""
    text = str(exc).strip()
    if not text or "unknown exception" in text.lower() or text.startswith("{"):
        return (
            tr("The copies cannot be built here (the geometry kernel failed). Try other values, "
            "or pick the features instead of their faces.")
        )
    return tr("The copies cannot be built here: {error}", error=known_text(text))


def _update_engine(obj, kind, options):
    body = owner_body(obj)
    base = obj.BaseFeature
    if base is None and body is not None:
        group = body_history(body)
        if obj in group and group.index(obj) > 0:
            obj.BaseFeature = group[group.index(obj) - 1]
    ptype = options["pattern_type"]
    _enum_set(obj, "PatternType", ptype)
    if ptype == "faces":
        faces = _faces(options)
        owner = faces[0][0]
        names = [sub for o, sub in faces if o is owner]
        if len(names) != len(faces):
            raise PatternError(tr("Pick faces of one part."))
        current = obj.Faces
        if current is None or current[0] is not owner or list(current[1]) != names:
            obj.Faces = (owner, names)
    elif obj.Faces is not None:
        obj.Faces = None
    wanted = _features(options) if ptype == "features" else []
    if [o.Name for o in obj.Originals] != [o.Name for o in wanted]:
        obj.Originals = wanted
    _enum_set(obj, "Distribution", options["distribution"])
    _enum_set(obj, "DirectionType", options["direction_type"])
    _enum_set(obj, "DirectionType2", options["direction_type2"])
    _enum_set(obj, "CircularType", options["circular_type"])
    _enum_set(obj, "Orientation", options["orientation"])
    _enum_set(obj, "ComputeOption", options.get("compute", "optimized"))
    start = options.get("start_point")
    formula = _formula(options, "start_point", obj.Document) if kind == "path" else ""
    if not formula:
        _expr(obj, "StartPoint", "")  # (first: a bound one puts its old value back)
    _set(obj, "StartPoint", -1.0 if start is None else float(start))
    if formula:
        _expr(obj, "StartPoint", formula)
    tolerance = float(options.get("stitch_tolerance", 1.0) or 1.0)
    if (
        "StitchTolerance" in obj.PropertiesList
        and abs(obj.StitchTolerance.Value - tolerance) > 1e-12
    ):
        obj.StitchTolerance = tolerance
    for prop, key in (
        ("Direction", "direction"),
        ("Direction2", "direction2"),
        ("MirrorPlane", "plane"),
        ("Path", "path"),
    ):
        _set_link(obj, prop, options[key] if kind in _USES[prop] else None)
    _set_link(obj, "Axis", options["axis"] if kind == "circular" else None)
    _set(obj, "Quantity", max(1, int(options["quantity"])))
    _set(obj, "Quantity2", max(1, int(options["quantity2"])))
    for prop, key in (
        ("Distance", "distance"),
        ("Distance2", "distance2"),
        ("Angle", "angle"),
        ("Quantity", "quantity"),
        ("Quantity2", "quantity2"),
    ):
        if key.startswith("quantity"):
            formula = _formula(options, key, obj.Document)
            _expr(obj, prop, "round(%s)" % formula if formula else "")
            continue
        _set(obj, prop, float(options[key]))
        _expr(obj, prop, _formula(options, key, obj.Document))
    _set_suppressed(obj, options)


def layout(kind, options):
    """How the copies are numbered: what pattern_core.same_copies takes."""
    quantity = max(1, int(options["quantity"]))
    if kind == "circular":
        both = "symmetric" if options["circular_type"] == "symmetric" else "one"
        return (quantity, both, 1, "one")
    second = kind == "rectangular" and options.get("direction2") is not None
    return (
        quantity,
        options["direction_type"],
        max(1, int(options["quantity2"])) if second else 1,
        options["direction_type2"] if second else "one",
    )


def left_out(kind, options):
    """The copies left out, by their numbers now: the same copies when a quantity or a
    direction's type has changed since they were clicked. Keeps `options` up to date."""
    wanted = [int(i) for i in options.get("suppressed") or []]
    now = layout(kind, options)
    before = options.get("suppressed_in")
    if wanted and before and tuple(before) != now:
        wanted = core.same_copies(wanted, before, now)
        options["suppressed"] = wanted
    options["suppressed_in"] = now
    return wanted


def _suppressed_in(obj):
    """The layout the step's SuppressedCopies were counted in (None: a step made before)."""
    try:
        kept = json.loads(getattr(obj, "SuppressedIn", "") or "null")
        return tuple(kept) if kept else None
    except Exception:
        return None


def _set_suppressed(obj, options):
    wanted = left_out(kind_of(obj), options)
    if list(obj.SuppressedCopies) != wanted:
        obj.SuppressedCopies = wanted
    text = json.dumps(options["suppressed_in"]) if wanted else ""
    if getattr(obj, "SuppressedIn", "") != text:
        if "SuppressedIn" not in obj.PropertiesList:
            obj.addProperty(  # 4: hidden
                "App::PropertyString", "SuppressedIn", "Pattern", "How those copies are counted", 4
            )
        obj.SuppressedIn = text


_USES = {
    "Direction": ("rectangular",),
    "Direction2": ("rectangular",),
    "MirrorPlane": ("mirror",),
    "Path": ("path",),
}


def read_engine(obj):
    """The options of a PatternFeature (values as FreeCAD has them now)."""
    options = with_defaults({})
    options["pattern_type"] = _enum_get(obj, "PatternType")
    options["distribution"] = _enum_get(obj, "Distribution")
    options["direction_type"] = _enum_get(obj, "DirectionType")
    options["direction_type2"] = _enum_get(obj, "DirectionType2")
    options["circular_type"] = _enum_get(obj, "CircularType")
    options["orientation"] = _enum_get(obj, "Orientation")
    options["compute"] = _enum_get(obj, "ComputeOption")
    start = float(getattr(obj, "StartPoint", -1.0))
    # (a formula that gives less than 0 is refused in words, not "nearest the objects")
    bound = "StartPoint" in dict(obj.ExpressionEngine)
    options["start_point"] = start if start >= 0.0 or bound else None
    for prop, key in (
        ("Direction", "direction"),
        ("Direction2", "direction2"),
        ("Axis", "axis"),
        ("MirrorPlane", "plane"),
        ("Path", "path"),
    ):
        link = getattr(obj, prop)
        options[key] = (link[0], (list(link[1]) or [""])[0]) if link else None
    options["quantity"] = int(obj.Quantity)
    options["quantity2"] = int(obj.Quantity2)
    options["distance"] = obj.Distance.Value
    options["distance2"] = obj.Distance2.Value
    options["angle"] = obj.Angle.Value
    options["suppressed"] = list(getattr(obj, "SuppressedCopies", []) or [])
    options["suppressed_in"] = _suppressed_in(obj)
    options["frames"] = _frames_kept(obj, options)
    if options["pattern_type"] == "faces" and obj.Faces:
        options["objects"] = [(obj.Faces[0], sub) for sub in obj.Faces[1]]
    elif options["pattern_type"] == "features":
        options["objects"] = [(o, "") for o in obj.Originals]
    else:
        body = owner_body(obj)
        options["objects"] = [(body, "")] if body is not None else []
    return options


# -- the copies ----------------------------------------------------------------------------------
def placements(kind, options, tools=None, center=None):
    """Body-coordinate transforms of the copies that are made (the original's identity not
    included, suppressed copies left out): App.Placement for moves, ("mirror", point, normal)
    for the mirror."""
    moves = all_placements(kind, options, tools, center)
    skip = set(left_out(kind, options)) if kind != "mirror" else set()
    return [move for i, move in enumerate(moves) if i not in skip]


def all_placements(kind, options, tools=None, center=None):
    """Every copy's transform, suppressed ones included (Suppression shows them as dots)."""
    core.check_total(total_instances(kind, options))
    if kind == "rectangular":
        _p, u1 = option_direction(options, "direction")
        core.check_distance(options["quantity"], options["distance"])
        offsets1 = core.linear_offsets(
            options["quantity"],
            options["distance"],
            options["distribution"],
            options["direction_type"],
        )
        offsets2 = [0.0]
        u2 = App.Vector()
        if options["direction2"] is not None:
            _p, u2 = option_direction(options, "direction2")
            core.check_distance(options["quantity2"], options["distance2"])
            offsets2 = core.linear_offsets(
                options["quantity2"],
                options["distance2"],
                options["distribution"],
                options["direction_type2"],
            )
        moves = []
        for a, b in core.grid(offsets1, offsets2)[1:]:
            moves.append(App.Placement(u1 * a + u2 * b, App.Rotation()))
        return moves
    if kind == "circular":
        point, axis = option_axis(options)
        angles = core.circular_angles(
            options["quantity"], options["angle"], options["circular_type"]
        )
        return [App.Placement(App.Vector(), App.Rotation(axis, a), point) for a in angles[1:]]
    if kind == "mirror":
        point, normal = option_plane(options)
        return [("mirror", point, normal)]
    if kind == "path":
        return path_placements(options, tools, center)
    raise PatternError(tr("Unknown pattern {kind}.", kind="%r" % (kind),))


def _moved(shape, move):
    if isinstance(move, tuple):
        _tag, point, normal = move
        return shape.mirror(point, normal)
    copy = shape.copy()
    copy.transformShape(move.toMatrix())
    return copy


def engine_tools(obj, options, base):
    """[(solid, "add" | "cut")] in body coordinates: what each instance adds or removes."""
    ptype = options["pattern_type"]
    if ptype == "faces":
        link = obj.Faces
        if not link:
            raise PatternError(tr("Select the faces to pattern."))
        owner, names = link[0], list(link[1])
        shape = owner.Shape
        faces = [_element(owner, n) for n in names]
        # Faces picked on an earlier step: find them again on the shape this builds on.
        if owner is not base:
            faces = [_same_face(base.Shape, f) for f in faces]
            shape = base.Shape
        try:
            return [face_tool(shape, faces)]
        except PatternError:
            raise
        except Exception:  # OpenCASCADE could not close them (a fillet's round face alone)
            raise PatternError(_NOT_CLOSED)
    if ptype == "bodies":
        return [(base.Shape.copy(), "add")]
    tools = []
    for feature in obj.Originals:
        tools += feature_tools(feature)
    if not tools and not split_originals(obj):
        raise PatternError(tr("Select the features to pattern."))
    return tools


def _same_face(shape, face):
    for candidate in shape.Faces:
        if (
            abs(candidate.Area - face.Area) < 1e-6 * max(1.0, face.Area)
            and (candidate.CenterOfMass - face.CenterOfMass).Length < 1e-6
        ):
            return candidate
    raise PatternError(tr("A picked face no longer exists after an earlier change. Pick it again."))


def add_sub_shape(feature):
    """A copy of FreeCAD's tool solid of an add/sub feature (AddSubShape), in body
    coordinates. FreeCAD keeps it in the feature's own coordinates: a feature takes the
    Placement of the step before it (Feature::positionByPrevious), and a primitive's is where
    it is attached (FreeCAD's Transformed applies getLocation() to it the same way). (Wave
    7, the book replay: the Geocache's knob, a Cylinder with Height -8, sits at z = -8, so
    the Coil after it has that Placement; its tool was taken 8 mm too high and the knurl's
    25 copies of the coil cut nothing, only the mirror's were there.)"""
    tool = feature.AddSubShape.copy()
    place = getattr(feature, "Placement", None)
    if place is not None and not place.isIdentity():
        own = tool.Placement
        same = (own.Base - place.Base).Length < 1e-12 and own.Rotation.isSame(place.Rotation, 1e-12)
        if not same:
            tool.Placement = place.multiply(own)
    return tool


def feature_tools(feature):
    """What a feature adds or removes: its tool shape for extrudes, holes and the like, else
    the difference it made to the part (fillets, chamfers, Press Pull...)."""
    if is_add_sub(feature) and not _is_dress_up(feature):
        try:
            tool = add_sub_shape(feature)
        except Exception:
            tool = None
        if tool is not None and not tool.isNull() and tool.Solids:
            return [(tool, "cut" if is_subtractive(feature) else "add")]
    if _divides_faces(feature):
        return []  # a Split Face: its lines are drawn on each copy (repeat_splits)
    before_obj = getattr(feature, "BaseFeature", None)
    after = feature.Shape
    if before_obj is None or before_obj.Shape.isNull():
        return [(after.copy(), "add")]
    before_shape = before_obj.Shape
    tools = _differences(before_shape, after, adds=not _only_cuts(feature))
    if not tools:
        raise PatternError(
            tr("{feature} does not change the part, so there is nothing to repeat.", feature=feature.Label)
        )
    return tools


# [(key, before, after, [(tool, how)])], newest last: what a feature added and removed, for
# the last few. Two booleans of the whole part each time: 3.8 s for the book's Mirror of a
# groove on the threaded Geocache (FreeCAD's Mirrored: no tool solid of its own), and they
# ran for each preview of the pattern dialog, its highlight of the picked Mirror and OK. The
# kept shapes cannot be reused meanwhile, so the same hash codes and isSame are the same
# shapes, unchanged (decal._mass does the same).
_DIFFERENCES = []


# FreeCAD's own pattern steps (the book's Mirror is one): with TransformMode "Features" they
# repeat their features' tool solids, joining the additive ones and cutting the subtractive.
TRANSFORMED = (
    "PartDesign::Mirrored",
    "PartDesign::LinearPattern",
    "PartDesign::PolarPattern",
    "PartDesign::MultiTransform",
)


def _only_cuts(feature):
    """True for a FreeCAD pattern step of subtractive features only: it adds nothing, so
    what it added (a boolean of the whole part, half of the time) need not be worked out."""
    try:
        if feature.TypeId not in TRANSFORMED:
            return False
        if getattr(feature, "TransformMode", "Features") != "Features":
            return False  # "Whole shape": the body itself is repeated
        originals = list(getattr(feature, "Originals", []) or [])
        # FreeCAD's own subtractive features only (their tool solid is a cut for certain)
        return bool(originals) and all(
            o.TypeId in SUBTRACTIVE or o.TypeId.startswith("PartDesign::Subtractive")
            for o in originals
        )
    except Exception:
        return False


def _differences(before, after, adds=True):
    """[(solid, "add" | "cut")]: what `after` added to `before` (when `adds`) and what it
    removed."""
    try:
        key = (before.hashCode(), after.hashCode(), bool(adds))
        for k, kept_before, kept_after, tools in _DIFFERENCES:
            if k == key and kept_before.isSame(before) and kept_after.isSame(after):
                return [(tool.copy(), how) for tool, how in tools]
    except Exception:
        key = None
    tools = []
    added = after.cut(before) if adds else None
    if added is not None and added.Solids and added.Volume > TOL:
        tools.append((added, "add"))
    removed = before.cut(after)
    if removed.Solids and removed.Volume > TOL:
        tools.append((removed, "cut"))
    if key is not None:
        _DIFFERENCES.append((key, before, after, tools))
        del _DIFFERENCES[:-8]
    return [(tool.copy(), how) for tool, how in tools]


def _divides_faces(feature):
    """True for a Split Face step: it changes no volume, it draws edges on faces."""
    try:
        from . import split_face

        return split_face.is_split_face(feature)
    except Exception:
        return False


def split_originals(obj):
    """The Split Face steps among the features a pattern / mirror of features repeats."""
    try:
        if _enum_get(obj, "PatternType") != "features":
            return []
        return [f for f in obj.Originals if alive(f) and _divides_faces(f)]
    except Exception:
        return []


def repeat_splits(obj, shape, moves):
    """Fusion patterns a Split Face with the other features (the book's Saturn V: the fins
    of every copy are split, so each can be painted in two colours; Fission 180 said "Split
    Face 3 does not change the part, so there is nothing to repeat" and refused the whole
    pattern). The lines each picked Split Face drew are drawn again on each copy. The
    pattern is then a step that keeps splits (split_face.keep_splits)."""
    from . import split_face

    splits = split_originals(obj)
    flag = split_face.SPLITS
    try:
        if splits and flag not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", flag, "Base", "", 4)
        if flag in obj.PropertiesList and bool(getattr(obj, flag)) != bool(splits):
            setattr(obj, flag, bool(splits))
    except Exception:
        pass
    if not splits:
        return shape
    edges = []
    for feature in splits:
        if _suppressed(feature):
            continue
        made = split_face.made_edges(feature)
        for move in moves:
            edges += [_moved(edge, move) for edge in made]
    return split_face.imprint(shape, edges)


class Cancelled(PatternError):
    """The person pressed Cancel while the copies were being built."""


# Light previews: (document name, object name) of the PatternFeatures whose dialog shows the
# copies as shaded faces instead of building them (pattern_ui.py). Such a step is the part
# before it until its dialog builds it (OK).
LIGHT = set()
# What builds heavy copies with the window open (pattern_progress.build_outside, set by
# pattern_ui.py; None without a window: the golden models, the AI tools). It runs the one
# boolean in a command-line FreeCAD of its own, so the window stays alive, shows how long
# the build has taken, can stop it, and the memory the kernel takes (830 MB for the book's
# 25 times knurl) is given back when it is done.
BUILDER = None
# True while a dialog's OK builds its pattern: only then can the build be cancelled (a step
# cancelled in the middle of a recompute of the whole design would fail every step after it).
CANCELLABLE = [False]
# Copies that score more than this (pattern_light.score of the tools' faces) are built by
# BUILDER: about 4 s of kernel time and more.
HEAVY_BUILD = 400


def set_light(obj, on):
    key = (obj.Document.Name, obj.Name)
    if on:
        LIGHT.add(key)
    else:
        LIGHT.discard(key)


def is_light(obj):
    try:
        return (obj.Document.Name, obj.Name) in LIGHT
    except Exception:
        return False


def _heavy_build(tools, moves):
    try:
        from . import pattern_light

        faces = [face for tool, _how in tools for face in tool.Faces]
        return pattern_light.score(faces, len(moves)) > HEAVY_BUILD
    except Exception:
        return False


def combine(base_shape, adds, cuts, refine=True, heavy=False):
    """The part with `adds` joined and `cuts` cut, each in ONE boolean (the fastest of the
    routes measured for the book's knurl: one by one takes twice as long, in groups a fifth
    longer and leaves some faces split), then tidied. Also what the command-line FreeCAD of
    a heavy build runs (pattern_worker.py). `heavy`: built as that program builds it (the
    kernel's oriented boxes, pattern_worker.boolean; the result without element names, as
    the one that comes back from there), for the same solid in the same time without a
    window (the AI tools, the golden models)."""
    result = base_shape.copy()
    if heavy:
        from . import pattern_worker

        if adds:
            result = pattern_worker.boolean("fuse", result, adds)
        if cuts:
            result = pattern_worker.boolean("cut", result, cuts)
        adds = cuts = None
    if adds:
        result = result.fuse(adds)
    if cuts:
        result = result.cut(cuts)
    if refine:
        try:
            result = merge_faces.refined(result)
        except Exception:
            pass
    return result


def apply_tools(base_shape, tools, moves, kind, refine=True, title=""):
    adds, cuts = [], []
    for tool, how in tools:
        for move in moves:
            (adds if how == "add" else cuts).append(_moved(tool, move))
    result = None
    heavy = _heavy_build(tools, moves)
    if BUILDER is not None and heavy:
        # None: it could not run there (no command-line program): built here, as before
        result = BUILDER(
            base_shape, adds, cuts, refine, title or TITLES.get(kind, "Pattern"), CANCELLABLE[0]
        )
    if result is None:
        result = combine(base_shape, adds, cuts, refine, heavy=heavy)
        if not heavy:
            from . import pattern_guard

            result = pattern_guard.whole(base_shape, result, tools, moves, title or TITLES.get(kind, "Pattern"), refine)
    if result.isNull() or not result.Solids:
        raise PatternError(tr("The pattern leaves no solid."))
    solids = result.Solids
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


# -- closing picked faces into a solid ------------------------------------------------------------
def face_tool(shape, faces):
    """(solid, "add" | "cut"): the solid that the picked faces of `shape` bound together with
    the faces around them (a hole's wall gives the hole's cylinder; a boss's side and top
    give the boss). "cut" when it is a hollow in the part, "add" when it is material."""
    picked = list(faces)
    boundary = []
    for face in picked:
        for edge in face.Edges:
            hosts = [
                f
                for f in shape.ancestorsOfType(edge, Part.Face)
                if not any(f.isSame(p) for p in picked)
            ]
            if hosts and not any(edge.isSame(b[0]) for b in boundary):
                boundary.append((edge, hosts))
    if not boundary:
        raise PatternError(
            tr("These faces are the whole part. Pick the faces of a hole, a pocket or a boss.")
        )
    patches = []
    for group in Part.sortEdges([e for e, _h in boundary]):
        wire = Part.Wire(group)
        if not wire.isClosed():
            raise PatternError(_NOT_CLOSED)
        hosts = None
        for edge in group:
            found = next((h for e, h in boundary if e.isSame(edge)), None)
            if found is None:
                # sortEdges gives a copy of an edge it had to turn round (the outline of a
                # square pocket or boss, which could not be patterned or moved): the same line
                found = next((h for e, h in boundary if _same_line(e, edge)), None)
            if found is None:
                raise PatternError(_NOT_CLOSED)
            names = {_face_key(h) for h in found}
            hosts = names if hosts is None else hosts & names
        if not hosts:
            raise PatternError(_NOT_CLOSED)
        host = next(h for e, hs in boundary for h in hs if _face_key(h) in hosts)
        try:
            patches.append(_patch(host, wire))
        except PatternError:
            raise
        except Exception:  # OpenCASCADE could not trim the surface around it
            raise PatternError(_NOT_CLOSED)
    try:
        shell = Part.Shell(picked + patches)
        shell.sewShape()  # the patches get their own copies of the boundary edges
        solid = Part.makeSolid(shell)  # Part.Solid()'s error passes every except clause
        if solid.Volume < 0:
            solid.reverse()
    except Exception:
        raise PatternError(_NOT_CLOSED)
    if not shell.isClosed() or not solid.isValid() or abs(solid.Volume) < TOL:
        raise PatternError(_NOT_CLOSED)
    return solid, _hollow_or_material(shape, picked[0], solid)


_NOT_CLOSED = (
    tr("These faces do not close up into a feature. Pick every face of the hole, pocket or "
    "boss (for a boss: its sides and its top).")
)


def _same_line(a, b, tol=1e-6):
    """True if edges a and b run along the same line, whichever way round."""
    if abs(a.Length - b.Length) > tol:
        return False
    parts = (0.0, 0.25, 0.5, 0.75, 1.0)
    ends = [
        [e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * t) for t in parts]
        for e in (a, b)
    ]
    return any(
        all((p - q).Length < tol for p, q in zip(ends[0], other))
        for other in (ends[1], ends[1][::-1])
    )


def _face_key(face):
    return (round(face.Area, 9), tuple(round(c, 6) for c in face.CenterOfMass))


def _patch(host, wire):
    """The piece of `host`'s surface inside `wire` (where the feature meets the part)."""
    if host.Surface.TypeId == "Part::GeomPlane":
        try:
            patch = Part.Face(wire)
            if patch.isValid() and patch.Area > TOL:
                return patch
        except Exception:
            pass
    patch = Part.Face(host.Surface, wire)
    patch.validate()
    if not patch.isValid() or patch.Area < TOL:
        raise PatternError(_NOT_CLOSED)
    return patch


def _hollow_or_material(shape, face, solid):
    u0, u1, v0, v1 = face.ParameterRange
    for fu, fv in ((0.5, 0.5), (0.3, 0.6), (0.7, 0.4)):
        u, v = u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv
        if not face.isInside(face.valueAt(u, v), 1e-6, True):
            continue
        point = face.valueAt(u, v)
        normal = face.normalAt(u, v)
        step = max(1e-3, min(0.05, solid.BoundBox.DiagonalLength * 1e-3))
        if solid.isInside(point - normal * step, 1e-9, False):
            return "add"
        if solid.isInside(point + normal * step, 1e-9, False):
            return "cut"
    raise PatternError(_NOT_CLOSED)


# -- pattern on path ----------------------------------------------------------------------------
def path_edges(ref):
    """The edges of a path pick, in order: one edge, or every edge of a sketch."""
    obj, sub = ref
    if sub.startswith("Edge"):
        return [_element(obj, sub)]
    if obj.TypeId == SKETCH and not sub:
        edges = _drawn_edges(obj) or list(obj.Shape.Edges)
        if not edges:
            raise PatternError(tr("{name} has no curves to follow.", name=obj.Label))
        groups = Part.sortEdges(edges)
        if len(groups) != 1:
            raise PatternError(tr("The sketch has separate curves. Pick one edge as the path."))
        return Part.Wire(groups[0]).OrderedEdges
    if not sub and _is_curves3d(obj) and obj.Shape.Edges:  # every curve of a 3D sketch, as drawn
        return Part.Wire(obj.Shape.Edges).OrderedEdges
    raise PatternError(tr("Pick an edge or a sketch curve as the path."))


def _is_curves3d(obj):
    from . import sketch3d

    try:
        return isinstance(getattr(obj, "Proxy", None), sketch3d.Curves3D)
    except Exception:
        return False


def _drawn_edges(sketch):
    """The edges of a sketch's own (not construction) curves, placed as its Shape is: the
    path a whole sketch gives. Its projected curves are left out: a sketch on a face has
    the face's edges projected (Auto project) and they are no part of the path drawn."""
    edges = []
    try:
        for i, geo in enumerate(sketch.Geometry):
            if sketch.getConstruction(i) or geo.TypeId == "Part::GeomPoint":
                continue
            edge = geo.toShape()
            edge.Placement = sketch.Shape.Placement
            edges.append(edge)
    except Exception:
        return []
    return edges


def _objects_center(options, tools):
    if tools:
        box = None
        for tool, _how in tools:
            box = tool.BoundBox if box is None else box.united(tool.BoundBox)
        return box.Center
    return App.Vector()


class _Path:
    """A path made of edges in order; positions are arc lengths from its start."""

    def __init__(self, edges):
        self.edges = edges
        self.lengths = [e.Length for e in edges]
        self.total = sum(self.lengths)
        try:
            self.closed = Part.Wire(edges).isClosed()
        except Exception:
            self.closed = False
        self.normal = None  # the plane of a flat path (copies turn about it)
        try:
            plane = (
                Part.Wire(edges).findPlane() if not _is_line(edges[0]) or len(edges) > 1 else None
            )
            if plane is not None:
                self.normal = _unit(plane.Axis)
        except Exception:
            self.normal = None

    @staticmethod
    def _flipped(edge):
        return getattr(edge, "Orientation", "Forward") == "Reversed"

    def locate(self, point):
        """Arc length of the point of the path nearest to `point`."""
        best = None
        run = 0.0
        vertex = Part.Vertex(point)
        for edge, length in zip(self.edges, self.lengths):
            dist, pairs, _info = edge.distToShape(vertex)
            param = _on_edge(edge, edge.Curve.parameter(pairs[0][0]))
            along = _length_between(edge, edge.FirstParameter, param)
            if self._flipped(edge):
                along = length - along
            if best is None or dist < best[0] - 1e-9:
                best = (dist, run + along)
            run += length
        return best[1]

    def at(self, s):
        """(point, unit tangent along the path) at arc length s from the start. A closed path
        (a circle, a closed sketch) goes round and round."""
        if self.closed and self.total > 0:
            s = s % self.total
        if s < -1e-6 or s > self.total + 1e-6:
            raise PatternError(
                tr("The pattern runs off the end of the path. Make the distance shorter.")
            )
        s = min(max(s, 0.0), self.total)
        run = 0.0
        last = len(self.edges) - 1
        for i, (edge, length) in enumerate(zip(self.edges, self.lengths)):
            if s <= run + length + 1e-9 or i == last:
                local = min(max(s - run, 0.0), length)
                flipped = self._flipped(edge)
                param = edge.getParameterByLength(length - local if flipped else local)
                tangent = _unit(edge.tangentAt(param))
                return edge.valueAt(param), tangent * -1.0 if flipped else tangent
            run += length
        raise PatternError(tr("The pattern runs off the end of the path."))


def _on_edge(edge, param):
    """A curve's parameter within its edge. A circle's comes back between 0 and one turn,
    while an arc across its start runs from, say, 330 to 390 degrees: the point at 0 was
    taken for the arc's start, and the pattern began there (hunt of 2026-12-21)."""
    first, last = edge.FirstParameter, edge.LastParameter
    if param < first or param > last:
        try:
            curve = edge.Curve
            turn = curve.period() if curve.isPeriodic() else 0.0
        except Exception:
            turn = 0.0
        if turn > 0:
            for near in (param + turn, param - turn, param + 2 * turn, param - 2 * turn):
                if first - 1e-9 <= near <= last + 1e-9:
                    param = near
                    break
    return min(max(param, first), last)


def _length_between(edge, a, b):
    if abs(b - a) < 1e-12:
        return 0.0
    lo, hi = min(a, b), max(a, b)
    try:
        return Part.Edge(edge.Curve, lo, hi).Length
    except Exception:
        return abs(b - a)


def _check_start(start):
    if start is not None and not (-1e-9 <= float(start) <= 1.0 + 1e-9):
        raise PatternError(tr("The start point is a share of the path: 0 (its start) to 1 (its end)."))


def by_points(kind, options):
    """Pattern on Path with a copy at every point of the path."""
    return kind == "path" and options["distribution"] == "points"


def point_offsets(path, start):
    """How far along the path each of its points is from the one nearest to `start`, that one first."""
    along = [0.0]
    for length in path.lengths:
        along.append(along[-1] + length)
    if path.closed:
        along.pop()
    first = min(range(len(along)), key=lambda i: abs(along[i] - start))
    return along[first], [0.0] + [a - along[first] for i, a in enumerate(along) if i != first]


def path_placements(options, tools, center=None):
    path = _Path(option_path(options))
    _check_start(options.get("start_point"))  # (a parameter may drive it)
    if options.get("start_point") is not None:
        start = float(options["start_point"]) * path.total
    else:
        if center is None:
            center = _objects_center(options, tools)
        start = path.locate(center)
    if by_points("path", options):
        start, offsets = point_offsets(path, start)
    else:
        core.check_distance(options["quantity"], options["distance"])
        offsets = core.linear_offsets(
            options["quantity"], options["distance"], options["distribution"], options["direction_type"]
        )
    if (
        path.closed
        and options["distribution"] == "extent"
        and options["direction_type"] != "symmetric"
        and abs(abs(options["distance"]) - path.total) < 1e-4 * path.total  # (0.01 in the box)
    ):
        offsets = core.round_offsets(options["quantity"], options["distance"], path.total)
    point0, tangent0 = path.at(start)
    moves = []
    for offset in offsets[1:]:
        point, tangent = path.at(start + offset)
        if options["orientation"] == "path":
            turn = _turn(tangent0, tangent, path.normal)
            moves.append(
                App.Placement(point - point0, App.Rotation()).multiply(
                    App.Placement(App.Vector(), turn, point0)
                )
            )
        else:
            moves.append(App.Placement(point - point0, App.Rotation()))
    return moves


def auto_start_point(options, base=None, center=None):
    """Where a Pattern on Path starts by itself, as a share of the path (0 its start, 1 its
    end): the point of the path nearest the objects (`center`: given by the caller, else
    theirs). None until objects and path are picked. ``base``: see objects_center."""
    if not options.get("path") or not options.get("objects"):
        return None
    path = _Path(option_path(options))
    if path.total <= 0:
        return None
    if center is None:
        center = objects_center(options, base)[0]
    return max(0.0, min(1.0, path.locate(center) / path.total))


def start_point_at(options, share):
    """(point, tangent) in body coordinates of the path at `share` (0..1) of its length."""
    path = _Path(option_path(options))
    return path.at(max(0.0, min(1.0, float(share))) * path.total)


def _turn(t0, t1, normal):
    """The rotation that turns the path's direction t0 into t1: about the plane of a flat path
    (so a copy half way round a circle is turned, not flipped over), else the shortest one."""
    if normal is None:
        return App.Rotation(t0, t1)
    a = t0 - normal * t0.dot(normal)
    b = t1 - normal * t1.dot(normal)
    if a.Length < 1e-12 or b.Length < 1e-12:
        return App.Rotation(t0, t1)
    a.normalize()
    b.normalize()
    angle = math.degrees(math.atan2(a.cross(b).dot(normal), a.dot(b)))
    return App.Rotation(normal, angle)


# -- reading a pattern back into the dialog --------------------------------------------------------
def read(feature):
    """(kind, options) of an existing pattern or mirror feature."""
    kind = kind_of(feature)
    if kind is None:
        raise PatternError(tr("{feature} is not a pattern.", feature=feature.Label))
    meta = load_meta(feature)
    if _is_component_pattern(feature):  # components-2
        from . import component_pattern

        options = component_pattern.read(feature)
    elif _is_construction_pattern(feature):
        from . import construct_pattern

        options = construct_pattern.read(feature)
    elif is_body_pattern(feature):
        options = read_body_pattern(feature)
    elif feature.TypeId == ENGINE:
        options = read_engine(feature)
        if kind == "mirror" and options["pattern_type"] == "bodies":
            options["operation"] = "join"  # a mirrored surface body stitched (surface-4)
        if "StitchTolerance" in feature.PropertiesList:
            options["stitch_tolerance"] = feature.StitchTolerance.Value
    else:
        options = _read_native(feature, kind, meta)
        options["compute"] = meta.get("compute", "identical")
        if kind == "mirror" and options["pattern_type"] == "bodies":
            options["operation"] = "join"
    from . import pattern_sizes

    options["expressions"] = pattern_sizes.formulas(feature, meta.get("expressions") or {})
    return kind, options


def _read_native(obj, kind, meta):
    options = with_defaults({})
    if obj.TransformMode == "Whole shape":
        options["pattern_type"] = "bodies"
        body = owner_body(obj)
        options["objects"] = [(body, "")] if body is not None else []
        try:  # a Mirror (Join) of several bodies: the bodies of its followers
            from . import modify_bodies

            for other in modify_bodies.bodies_of(obj)[1:]:
                if (other, "") not in options["objects"]:
                    options["objects"].append((other, ""))
        except Exception:
            pass
    else:
        options["pattern_type"] = "features"
        options["objects"] = [(o, "") for o in obj.Originals]
    if kind == "rectangular":
        _read_direction(obj, options, meta, "")
        if obj.Direction2 is not None:
            _read_direction(obj, options, meta, "2")
        else:
            options["direction2"] = None
            options["quantity2"] = 1
        if obj.Mode == "Spacing" and meta.get("direction_type", "one") == "one":
            options["distribution"] = "spacing"
        elif obj.Mode == "Extent":
            options["distribution"] = "extent"
        else:
            options["distribution"] = meta.get("distribution", "extent")
    elif kind == "circular":
        link = obj.Axis
        options["axis"] = (link[0], (list(link[1]) or [""])[0]) if link else None
        occurrences = int(obj.Occurrences)
        if obj.Mode == "Spacing" and meta.get("circular_type") == "symmetric":
            quantity = (occurrences + 1) // 2
            options["circular_type"] = "symmetric"
            options["quantity"] = quantity
            options["angle"] = obj.Offset.Value * (quantity - 1) if quantity > 1 else 90.0
        elif obj.Mode == "Spacing":
            options["circular_type"] = "angle"
            options["quantity"] = occurrences
            options["angle"] = obj.Offset.Value * max(occurrences - 1, 1)
        else:
            angle = obj.Angle.Value
            full = abs(angle - 360.0) < 1e-9 and meta.get("circular_type", "full") == "full"
            options["circular_type"] = "full" if full else "angle"
            options["quantity"] = occurrences
            options["angle"] = -angle if obj.Reversed else angle
    elif kind == "mirror":
        link = obj.MirrorPlane
        options["plane"] = (link[0], (list(link[1]) or [""])[0]) if link else None
    options["frames"] = _frames_kept(obj, options)
    return options


def _read_direction(obj, options, meta, suffix):
    link = getattr(obj, "Direction" + suffix)
    options["direction" + suffix] = (link[0], (list(link[1]) or [""])[0]) if link else None
    occurrences = int(getattr(obj, "Occurrences" + suffix))
    mode = getattr(obj, "Mode" + suffix)
    dtype = meta.get("direction_type" + suffix, "one")
    if mode == "Spacing" and dtype == "symmetric":
        quantity = (occurrences + 1) // 2
        step = getattr(obj, "Offset" + suffix).Value
        options["direction_type" + suffix] = "symmetric"
        options["quantity" + suffix] = quantity
        if meta.get("distribution", "extent") == "extent":
            options["distance" + suffix] = step * (quantity - 1)
        else:
            options["distance" + suffix] = step
        return
    options["direction_type" + suffix] = "one"
    options["quantity" + suffix] = occurrences
    value = getattr(obj, ("Length" if mode == "Extent" else "Offset") + suffix).Value
    reversed_ = bool(getattr(obj, "Reversed" + suffix))
    options["distance" + suffix] = -value if reversed_ else value


# -- helpers for the dialogs ------------------------------------------------------------------------
def objects_center(options, base=None):
    """(centre, box) of what is patterned, body coordinates (where the drag arrows start).
    A feature's tool is clipped to the part: a cut through all is as long as the part.
    ``base``: the step a pattern of bodies copies (the body as it stands at the pattern),
    else the body's end."""
    box = None
    for obj, sub in options.get("objects") or []:
        try:
            if options.get("pattern_type") == "construction":  # (no size: its place counts)
                import FreeCAD

                found = FreeCAD.BoundBox(stood.place_of(obj).Base, 1.0)
                box = found if box is None else box.united(found)
                continue
            if obj.TypeId == "PartDesign::Body":
                step = base if base is not None and owner_body(base) is obj else obj.Tip
                shape = step.Shape.copy()  # a step's shape is in body coordinates
                part = shape.BoundBox
            elif sub:
                shape = obj.Shape.getElement(sub)
                part = shape.BoundBox
            elif is_add_sub(obj) and not _is_dress_up(obj) and not obj.AddSubShape.isNull():
                shape = add_sub_shape(obj)
                part = obj.Shape.BoundBox
            else:
                shape = obj.Shape
                part = shape.BoundBox
        except Exception:
            continue
        found = shape.BoundBox
        if found.intersect(part):
            found = found.intersected(part)
        box = found if box is None else box.united(found)
    return (box.Center if box is not None else App.Vector()), box


def to_global_shape(body, shape):
    """A copy of a body-coordinate shape in global coordinates."""
    copy = shape.copy()
    place = stood.place_of(body) if body is not None else App.Placement()
    if not place.isIdentity():
        copy.transformShape(place.toMatrix())
    return copy


def faces_made_by(feature, shape, limit=400):
    """Faces of `shape` (the part, body coordinates) that `feature` made: they lie on what it
    added or removed (a hole's wall, a boss's sides and top, a fillet's round). For the
    highlight of a picked feature."""
    try:
        tools = [tool for tool, _how in feature_tools(feature)]
    except Exception:
        return []
    if not tools:
        return []
    faces = shape.Faces  # listed once (efficiency sweep S09-13)
    if len(faces) > limit:
        return []
    found = []
    boxes = None  # each tool's box, read once, not again for every face
    for face in faces:
        box = face.BoundBox
        if boxes is None:
            boxes = [t.BoundBox for t in tools]
        near = [t for t, tool_box in zip(tools, boxes) if tool_box.intersect(box)]
        if not near:
            continue
        points = _sample_points(face)[:3]
        if all(any(t.distToShape(Part.Vertex(p))[0] < 1e-5 for t in near) for p in points):
            found.append(face)
    return found


def feature_of_face(body, face, until=None):
    """The step of `body` that made `face` (body coordinates): the last feature before `until`
    whose tool shape has the face on its boundary. None if the face is from the first step
    or cannot be told."""
    point = face.CenterOfMass
    try:
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        if not face.isInside(point, 1e-6, True):
            point = face.CenterOfMass
    except Exception:
        pass
    vertex = Part.Vertex(point)
    found = None
    for feature in body_history(body):
        if until is not None and feature is until:
            break
        if kind_of(feature) is not None:
            continue
        tools = []
        if is_add_sub(feature):
            try:
                if not feature.AddSubShape.isNull():
                    tools.append(add_sub_shape(feature))
            except Exception:
                pass
        for tool in tools:
            try:
                if tool.distToShape(vertex)[0] < 1e-5 and _on_shell(feature.Shape, point):
                    found = feature
            except Exception:
                continue
    return found


def _on_shell(shape, point):
    try:
        return shape.distToShape(Part.Vertex(point))[0] < 1e-5
    except Exception:
        return False


# -- Bodies: the copies are new bodies (Fusion) ---------------------------------------------
# A pattern of a body (or a mirror with Operation New Body) makes one new body per copy, like
# Fusion. The pattern itself is a top-level Fission 180 feature (the timeline step) that knows the
# source body and the pattern's values; every copy is a small feature (BodyCopyFeature) that a
# new PartDesign body takes as its base feature, and more features can be added to each copy's
# body (each copy is a body of its own: it can be moved, edited, combined).
#
# Fusion copies the body AS IT STANDS AT THE PATTERN'S PLACE IN THE TIMELINE (2026-10-16, Luca's
# report: moving the original, or a hole cut in it after the pattern, moved / cut every copy,
# and deleting the original broke the pattern). So the step links the source body's step right
# before it in the timeline ("Source"), never the body and its current shape: steps of the
# original made after the pattern (a Move, a hole, a fillet) do not reach the copies, edits of
# the steps before it do. Linking that step, not the body, also keeps FreeCAD's dependency
# graph free of cycles when a later step of the original uses a copy (a Combine of a copy into
# it). Which step that is is found again (resolve_sources) whenever the timeline order may have
# changed: a step added at the history marker before the pattern, a step deleted, the pattern
# dragged along the timeline (timeline_ops.recompute / settle call it). The step rolls back
# with the history marker like a component (Fission180Rolls): while the marker stands before it,
# its copies are hidden. Deleting the original leaves the copies as they are; the pattern step
# then keeps them and says why (a warning, not a failure: nothing downstream breaks).
#
# Several bodies (Fusion patterns every selected body in one step): the first body is Source /
# SourceBody as above, the others Source2, Source3... (one link each, so a deleted body leaves
# its place empty) with their names in OtherSourceBodies. The copies go copy by copy, body by
# body (index = copy * bodies + body): a new quantity adds or drops copies at the end, the
# copies already made keep their bodies.
COPY = "Part::FeaturePython"
BODY = "PartDesign::Body"
BODY_PROPS = (
    ("Direction", "direction", ("rectangular",)),
    ("Direction2", "direction2", ("rectangular",)),
    ("Axis", "axis", ("circular",)),
    ("MirrorPlane", "plane", ("mirror",)),
    ("Path", "path", ("path",)),
)
BODY_ENUMS = (
    ("Distribution", "distribution"),
    ("DirectionType", "direction_type"),
    ("DirectionType2", "direction_type2"),
    ("CircularType", "circular_type"),
    ("Orientation", "orientation"),
)
DELETED_NOTE = (
    tr("The body it copied was deleted: its copies keep the shape they had. Undo the delete to "
    "change them again.")
)
SOME_DELETED_NOTE = (
    tr("One of the bodies it copies was deleted: its copies keep the shape they had. Undo the "
    "delete to change them again.")
)


def makes_bodies(kind, options):
    if options["pattern_type"] != "bodies":
        return False
    return kind != "mirror" or options.get("operation", "new_body") == "new_body"


def _copy_typed(doc):
    """The objects of `doc` that can be patterns of bodies (type COPY or one made from it;
    is_body_pattern tests the exact type), in the design's order. FreeCAD picks them out:
    walking every object of a big design in Python after each recompute was slow."""
    return doc.findObjects(COPY)


def is_body_pattern(obj):
    return (
        obj is not None
        and obj.TypeId == COPY
        and kind_of(obj) is not None
        and isinstance(getattr(obj, "Proxy", None), BodyPatternFeature)
    )


def is_body_copy(obj):
    return obj is not None and isinstance(getattr(obj, "Proxy", None), BodyCopyFeature)


def feature_body(feature):
    """The body a pattern works on (for a pattern of bodies: the body it copies; for a
    pattern of components: what gives the design's origin axes)."""
    if is_body_pattern(feature):
        return source_body(feature)
    if _is_component_pattern(feature):
        from . import component_move

        return component_move.frame_object(feature.Document)
    return owner_body(feature)


def base_of(feature):
    """The step a pattern builds on (for a pattern of bodies: the copied body's step right
    before the pattern in the timeline)."""
    if is_body_pattern(feature):
        return source_step(feature)
    if _is_component_pattern(feature) or _is_construction_pattern(feature):
        return None
    return getattr(feature, "BaseFeature", None)


def _is_construction_pattern(obj):
    try:
        from . import construct_pattern

        return construct_pattern.is_construction_pattern(obj)
    except Exception:
        return False


def _is_component_pattern(obj):
    try:
        from . import component_pattern

        return component_pattern.is_component_pattern(obj)
    except Exception:
        return False


# -- which step of the source body is copied ------------------------------------------------------
def source_body(definition):
    """The body a pattern of bodies copies, None once it was deleted."""
    try:
        step = definition.Source
    except Exception:
        step = None
    if step is not None and alive(step):
        if step.TypeId == BODY:
            return step  # saved before 2026-10-16 (upgraded when the file is opened)
        body = owner_body(step)
        if body is not None:
            return body
    try:
        name = getattr(definition, "SourceBody", "") or ""
        found = definition.Document.getObject(name) if name else None
    except Exception:
        found = None
    return found if found is not None and found.TypeId == BODY else None


def _other_names(definition):
    return list(getattr(definition, "OtherSourceBodies", None) or [])


def _source_prop(index):
    return "Source" if index == 0 else "Source%d" % (index + 1)


def _ensure_source_prop(definition, index):
    prop = _source_prop(index)
    if prop not in definition.PropertiesList:
        definition.addProperty(
            "App::PropertyLinkGlobal",
            prop,
            "Pattern",
            "Another copied body's step right before this pattern in the timeline",
        )
    return prop


def source_count(definition):
    """How many bodies the pattern copies (deleted ones included: their places stay)."""
    return 1 + len(_other_names(definition))


def source_bodies(definition):
    """Every body the pattern copies, in the order they were picked; None in the place of a
    deleted one."""
    out = [source_body(definition)]
    doc = definition.Document
    for i, name in enumerate(_other_names(definition), start=1):
        body = None
        step = getattr(definition, _source_prop(i), None)
        if step is not None and alive(step):
            body = step if step.TypeId == BODY else owner_body(step)
        if body is None and name:
            found = doc.getObject(name)
            body = found if found is not None and found.TypeId == BODY else None
        out.append(body)
    return out


def source_step_at(definition, index):
    """The step of the index-th copied body that its copies are made from (None: deleted)."""
    if index == 0:
        return source_step(definition)
    step = getattr(definition, _source_prop(index), None)
    if step is None or not alive(step):
        return None
    if step.TypeId == BODY:
        return wanted_source(definition, body=step)
    return step


def _is_follower(obj):
    try:
        from . import timeline_ops

        return timeline_ops.is_follower(obj)
    except Exception:
        return False


def wanted_source(definition, order=None, body=None):
    """The source body's last solid step before the pattern in the timeline (the body as it
    stands there), or None. ``order``: the timeline's step names in order (computed when not
    given). Hidden steps (a multi-body extrude's step in this body, a copy's base feature) sit
    where their lead or the step before them is. ``body``: another of the copied bodies."""
    if body is None:
        body = source_body(definition)
    if body is None:
        return None
    if order is None:
        from . import timeline_ops

        order = timeline_ops.step_order(definition.Document)
    where = {name: i for i, name in enumerate(order)}
    here = where.get(definition.Name, len(order))
    found = None
    last = -1
    for obj in body.Group:
        if "BaseFeature" not in obj.PropertiesList:
            continue  # sketches, planes, axes: they change no solid
        at = where.get(obj.Name)
        if at is None:
            lead = getattr(obj, "Source", None) if _is_follower(obj) else None
            at = where.get(lead.Name, last) if lead is not None else last
        last = at
        if at < here and not _suppressed(obj):
            found = obj
    return found


def source_step(definition):
    """The step of the source body the copies are made from (None: the body was deleted, or
    nothing of it exists before the pattern)."""
    try:
        step = definition.Source
    except Exception:
        return None
    if step is None or not alive(step):
        return None
    if step.TypeId == BODY:
        return wanted_source(definition)  # saved before 2026-10-16, not upgraded yet
    return step


def resolve_source(definition, order=None):
    """Link the step the copies come from (wanted_source); True when it changed. Nothing
    changes while the body is gone or nothing of it exists before the pattern."""
    if not is_body_pattern(definition):
        return False
    changed = False
    body = source_body(definition)
    if body is not None:
        if (getattr(definition, "SourceBody", "") or "") != body.Name:
            definition.SourceBody = body.Name
        step = wanted_source(definition, order)
        if step is not None and definition.Source is not step:
            definition.Source = step
            changed = True
    doc = definition.Document
    for i, name in enumerate(_other_names(definition), start=1):
        prop = _ensure_source_prop(definition, i)
        other = doc.getObject(name) if name else None
        if other is None or other.TypeId != BODY:
            continue  # deleted: its copies keep their shape
        step = wanted_source(definition, order, other)
        if step is not None and getattr(definition, prop) is not step:
            setattr(definition, prop, step)
            changed = True
    return changed


def resolve_sources(doc):
    """resolve_source() for every pattern of bodies of `doc` (one timeline order for all);
    True when a link changed (the caller recomputes). Never raises."""
    try:
        found = [o for o in _copy_typed(doc) if is_body_pattern(o)]
    except Exception:
        return False
    if not found:
        return False
    try:
        from . import timeline_ops

        order = timeline_ops.step_order(doc)
    except Exception:
        return False
    changed = False
    for obj in found:
        try:
            changed = resolve_source(obj, order) or changed
        except Exception:
            pass
    return changed


def _upgrade(obj):
    """A pattern saved before 2026-10-16 linked the body itself and copied its current
    shape: it now links the body's step right before it (the copies go back to where the
    pattern put them; upgrade.after_open recomputes it)."""
    source = getattr(obj, "Source", None)
    if source is None or source.TypeId != BODY:
        return False
    obj.SourceBody = source.Name
    step = wanted_source(obj)
    if step is not None:
        obj.Source = step
    try:
        from . import upgrade

        upgrade.mark(obj, "body_pattern")
    except Exception:
        pass
    return True


class BodyPatternFeature:
    """The step of a pattern of bodies. Saved as "fission180.pattern.BodyPatternFeature"."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, status=0):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Pattern", doc, status)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        for prop, _key in BODY_ENUMS:
            if add("App::PropertyEnumeration", prop, "Dialog choice (Fusion's field)"):
                setattr(obj, prop, ENUMS[prop])
        # Global links: the references sit inside the copied body, this feature outside it.
        add(
            "App::PropertyLinkGlobal",
            "Source",
            "The copied body's step right before this pattern in the timeline (what is copied)",
        )
        # The body's name (no link: a link to the body would make every later step of the
        # original reach the copies, and a Combine of a copy into it a dependency cycle)
        add("App::PropertyString", "SourceBody", "The body that is copied", 4)
        # the other bodies copied by the same step (their steps: Source2, Source3...)
        add("App::PropertyStringList", "OtherSourceBodies", "The other bodies copied", 4)
        for prop, _key, _kinds in BODY_PROPS:
            add("App::PropertyLinkSubGlobal", prop, prop)
        if add("App::PropertyInteger", "Quantity", "Instances (the original included)"):
            obj.Quantity = 2
        if add("App::PropertyInteger", "Quantity2", "Instances in direction 2"):
            obj.Quantity2 = 1
        add("App::PropertyDistance", "Distance", "Distance (extent or spacing)")
        add("App::PropertyDistance", "Distance2", "Distance in direction 2")
        if add("App::PropertyAngle", "Angle", "Total angle of a circular pattern"):
            obj.Angle = 360.0
        add("App::PropertyIntegerList", "SuppressedCopies", "Copies left out (Suppression)")
        # no-tr: end
        # 4 = hidden, 16 = changing it does not mark the step for recompute
        if WARNING_PROP not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyString", WARNING_PROP, "Fission180", "Timeline warning", 20
            )
        # Rolls back with the history marker (timeline_core): its copies hide while it does.
        if "Fission180Rolls" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Fission180Rolls", "Base", "", 4)
        if not obj.Fission180Rolls:
            obj.Fission180Rolls = True

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        try:
            _upgrade(obj)
        except Exception:
            pass
        install_count_watch()

    @stood.step
    def execute(self, obj):
        shapes = []
        for index, body in enumerate(source_bodies(obj)):
            step = source_step_at(obj, index)
            if step is None:
                if body is None:
                    # The original was deleted: its copies keep their shape (Fusion leaves
                    # the copies of a deleted body), and so does this step; it says why.
                    shapes.append(None)
                    continue
                raise PatternError(
                    tr("Nothing of {body} exists before this step in the timeline: move the step "
                    "after the steps that make {body2}.", body=body.Label, body2=body.Label)
                )
            shape = _source_shape(step)
            if shape.isNull() or not shape.Faces:  # a solid or a surface body (surface-4)
                owner = owner_body(step)
                raise PatternError(
                    tr("{body} has nothing before this step to copy.", body=owner.Label)
                    if owner is not None
                    else tr("The body has nothing before this step to copy.")
                )
            shapes.append(shape)
        if all(s is None for s in shapes):
            set_note(obj, DELETED_NOTE)
            return
        set_note(obj, SOME_DELETED_NOTE if any(s is None for s in shapes) else "")
        copies = [c for c in body_copy_shapes(obj, shapes) if c is not None]
        obj.Shape = Part.makeCompound(copies) if copies else Part.Shape()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class BodyCopyFeature:
    """One copy of a pattern of bodies: the base feature of a new body.
    Saved as "fission180.pattern.BodyCopyFeature"."""

    def __init__(self, obj):
        obj.Proxy = self
        if "Pattern" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLink", "Pattern", "Pattern", "The pattern")
        if "Index" not in obj.PropertiesList:
            obj.addProperty("App::PropertyInteger", "Index", "Pattern", "Which copy")
        _hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        """FreeCAD shows this hidden feature when a design is opened in the GUI if it has no
        view provider of its own (designs saved before 2026-10-16): a click on the copy then
        picked it instead of the copy's body. upgrade.after_open hides it again."""
        if App.GuiUp:
            try:
                from . import upgrade

                upgrade.mark(obj, "copy_view")
            except Exception:
                pass

    @stood.lays
    def execute(self, obj):
        definition = obj.Pattern
        if definition is None:
            # The pattern step was deleted: the copy keeps its shape (pattern_ui removes such
            # orphans right after a delete, as Fusion deletes the copies with the pattern).
            return
        from . import made_bodies

        if made_bodies.off_of(obj):
            obj.Shape = Part.Shape()  # (the pattern is suppressed: it has no copies)
            return
        count, copy = _computed_copy(definition, obj.Index)
        if obj.Index >= count:
            return  # about to be removed by the pattern (fewer copies now)
        if copy is None:
            return  # the body it copies was deleted (the pattern step says so): keep the shape
        # design coordinates -> the new body's own (a body in a moved component: components-2)
        body = _body_of_copy(obj)
        if body is not None:
            from . import bodies, sheetmetal

            # (a copy that was put into another component stays where it is in there)
            since = bodies.moved_since(obj, body, definition)
            if since is not None:
                copy = bodies.moved_by(copy, since.inverse())
            obj.Shape = bodies.to_local(copy, body)
            sources = source_bodies(definition)
            sheetmetal.follow_copied(body, sources[obj.Index % len(sources)])
        else:
            obj.Shape = copy

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _hide_from_timeline(obj):
    if "Fission180Timeline" not in obj.PropertiesList:
        obj.addProperty("App::PropertyBool", "Fission180Timeline", "Base", "", 4)
    obj.Fission180Timeline = False


def read_body_pattern(obj):
    options = with_defaults({})
    options["pattern_type"] = "bodies"
    options["operation"] = "new_body"
    for prop, key in BODY_ENUMS:
        options[key] = _enum_get(obj, prop)
    for prop, key, _kinds in BODY_PROPS:
        link = getattr(obj, prop)
        options[key] = (link[0], (list(link[1]) or [""])[0]) if link else None
    options["quantity"] = int(obj.Quantity)
    options["quantity2"] = int(obj.Quantity2)
    options["distance"] = obj.Distance.Value
    options["distance2"] = obj.Distance2.Value
    options["angle"] = obj.Angle.Value
    options["suppressed"] = list(getattr(obj, "SuppressedCopies", []) or [])
    options["suppressed_in"] = _suppressed_in(obj)
    options["frames"] = _frames_kept(obj, options)
    options["objects"] = [(b, "") for b in source_bodies(obj) if b is not None]
    return options


def _source_shape(step):
    """The solid of the copied step in design coordinates: the body's placement (and its
    component's) included, as the body stood at that step."""
    from . import bodies

    return bodies.global_shape(step)


def body_copy_shapes(definition, shapes=None):
    """The copies of a pattern of bodies, in design coordinates (the originals not included):
    each copied body as it stands at the pattern's place in the timeline (``shapes``: those
    solids, design coordinates, one per copied body, when the caller has them already).
    Copy by copy, body by body (index = copy * bodies + body); None in the places of a
    deleted body. [] when there is nothing to copy (every body was deleted)."""
    kind = kind_of(definition)
    options = read_body_pattern(definition)
    sources = source_bodies(definition)
    if shapes is None:
        shapes = []
        for index in range(len(sources)):
            step = source_step_at(definition, index)
            shapes.append(_source_shape(step) if step is not None else None)
    shapes = [s if s is not None and not s.isNull() else None for s in shapes]
    if all(s is None for s in shapes):
        return []
    frame = next((b for b in sources if b is not None), None)
    # The references (an edge of the body, its origin axes) are read in the (first) body's
    # own coordinates; the movements are applied in design coordinates.
    place = stood.place_of(frame) if frame is not None else App.Placement()
    moves = _body_moves(kind, options, shapes, place)
    copies = []
    for move in moves:
        for shape in shapes:
            if shape is None:
                copies.append(None)
            elif isinstance(move, tuple):
                _tag, point, normal = move
                copies.append(shape.mirror(place.multVec(point), place.Rotation.multVec(normal)))
            else:
                whole = place.multiply(move).multiply(place.inverse())
                # (one geometry copy, moved: as copy() and then transformShape(.., True), which
                # copied the geometry twice; the same element names)
                copies.append(shape.transformed(whole.toMatrix(), True))
    return copies


def _body_moves(kind, options, shapes, place):
    """The moves of a pattern of bodies (placements()), with the copied bodies' shapes in
    design coordinates (None for a deleted one) and the first body's placement."""
    locals_ = []
    center = None
    if kind == "path":
        # Pattern on Path moves the bodies together: their common centre goes along the
        # path, in the (first) body's own coordinates. Only a path needs the bodies' shapes.
        for shape in shapes:
            if shape is None:
                continue
            local = shape.copy()
            local.transformShape(place.inverse().toMatrix(), True)
            locals_.append(local)
        center = Part.makeCompound(locals_).BoundBox.Center
    return placements(kind, options, [(local, "add") for local in locals_], center)


def _copy_count(definition):
    """len(body_copy_shapes(definition)), without making the copies: copies x bodies (a
    deleted body's places included), 0 when every copied body is gone."""
    kind = kind_of(definition)
    if kind == "path":
        return len(body_copy_shapes(definition))  # its moves need the bodies' shapes
    options = read_body_pattern(definition)
    sources = source_bodies(definition)
    present = False
    for index in range(len(sources)):
        step = source_step_at(definition, index)
        # (as body_copy_shapes: a missing step or an empty shape counts as gone)
        if step is not None and not step.Shape.isNull():
            present = True
    if not present:
        return 0
    return len(placements(kind, options)) * len(sources)


def _computed_copy(definition, index):
    """(how many copies the step has, copy number `index` or None), as the pattern step
    computed them (its compound: it is recomputed before its copies), else computed here (the
    step is not up to date). Only the copy asked for is baked: each copy body asks for its
    own, and baking every copy for each of them made N x N whole-body copies per rebuild."""
    try:
        state = set(definition.State)
        shape = definition.Shape
        complete = all(
            source_step_at(definition, i) is not None for i in range(source_count(definition))
        )
        if complete and not shape.isNull() and not state & {"Touched", "Invalid", "Error"}:
            children = shape.childShapes()
            if children:
                return len(children), (_baked(children[index]) if index < len(children) else None)
    except Exception:
        pass
    with stood.of(definition):
        copies = body_copy_shapes(definition)
    return len(copies), (copies[index] if index < len(copies) else None)


def _baked(shape):
    """A copy of `shape` with its placement built into the geometry: a body takes the shape of
    its base feature without the placement (the copy landed on top of the original)."""
    place = shape.Placement
    out = shape.copy()
    if not place.isIdentity():
        out.Placement = App.Placement()
        out.transformShape(place.toMatrix(), True)
    return out


def _copies_of(definition):
    found = [o for o in definition.InList if is_body_copy(o)]
    return sorted(found, key=lambda o: o.Index)


def _body_of_copy(copy):
    for obj in copy.InList:
        if obj.TypeId == BODY and obj.BaseFeature is copy:
            return obj
    return None


def _set_body_props(obj, kind, options):
    sources = _bodies(options)
    source = sources[0]
    if obj.SourceBody != source.Name or source_body(obj) is not source:
        obj.SourceBody = source.Name
        obj.Source = None  # another body: resolve_source() finds its step
    names = [b.Name for b in sources[1:]]
    old = _other_names(obj)
    if names != old:
        for i in range(1, max(len(old), len(names)) + 1):
            prop = _ensure_source_prop(obj, i)
            if i - 1 >= len(old) or i - 1 >= len(names) or old[i - 1] != names[i - 1]:
                setattr(obj, prop, None)  # another body there: resolve_source() links it
        obj.OtherSourceBodies = names
    for prop, key, kinds in BODY_PROPS:
        _set_link(obj, prop, options[key] if kind in kinds else None)
    for prop, key in BODY_ENUMS:
        _enum_set(obj, prop, options[key])
    _set(obj, "Quantity", max(1, int(options["quantity"])))
    _set(obj, "Quantity2", max(1, int(options["quantity2"])))
    # A quantity typed as a parameter or formula: the step follows it, and the copies (each
    # a body of its own, which no recompute may add or remove) are brought to the new count
    # right after the recompute (follow_counts, from timeline_ops.settle).
    for prop, key in (("Quantity", "quantity"), ("Quantity2", "quantity2")):
        formula = _formula(options, key, obj.Document) if kind != "mirror" else ""
        _expr(obj, prop, "round(%s)" % formula if formula else "")
        if formula:
            install_count_watch()  # (without the GUI: nothing else looks after a recompute)
    for prop, key in (("Distance", "distance"), ("Distance2", "distance2"), ("Angle", "angle")):
        _set(obj, prop, float(options[key]))
        _expr(obj, prop, _formula(options, key, obj.Document))
    _set_suppressed(obj, options)


def _match_copies(feature, sources=None):
    """As many copy bodies as the step has copies now. True when bodies were added or
    removed."""
    if sources is None:
        sources = source_bodies(feature)
    if not sources:
        return False
    count = _copy_count(feature)
    copies = _copies_of(feature)
    changed = False
    for copy in copies[count:]:
        _remove_copy(copy)
        changed = True
    for index in range(len(copies), count):
        source = sources[index % len(sources)]
        if source is None:
            continue  # the body this place copied was deleted: nothing to add there
        _new_copy(feature, index, source)
        changed = True
    return changed


def follow_counts(doc):
    """Patterns of bodies whose quantity follows a parameter: the count the step has now
    (the book's Metric Bolt: Quantity = "Quantity") against the copy bodies there are; bodies
    are added or removed to match. True when any were (the caller recomputes: the new
    copies take their shapes). Called after every recompute (timeline_ops.settle), so an
    undo of the parameter change brings the copies back to the old count the same way."""
    changed = False
    for obj in _copy_typed(doc):
        try:
            if not is_body_pattern(obj) or not alive(obj):
                continue
            engine = dict(obj.ExpressionEngine)
            if "Quantity" not in engine and "Quantity2" not in engine:
                continue  # a plain number: the dialog made the copies
            state = set(obj.State)
            if state & {"Invalid", "Error"} or _suppressed(obj):
                continue
            core.check_total(total_instances(kind_of(obj), read_body_pattern(obj)))
            if _match_copies(obj):
                changed = True
        except PatternError:
            continue  # too many copies, a missing reference: the step says so itself
        except Exception as exc:
            App.Console.PrintLog("[Fission 180] pattern copies not matched: %s\n" % exc)
    return changed


class _CountWatch:
    """Without the GUI (the golden models, the AI tools) nothing settles a design after a
    recompute: the copies of a pattern of bodies are matched to its count right after each
    one. (With the GUI timeline_ops.settle does it, a moment later.)"""

    busy = False

    def slotRecomputedDocument(self, doc):
        if App.GuiUp or _CountWatch.busy:
            return
        _CountWatch.busy = True
        try:
            if getattr(doc, "Restoring", False) or getattr(doc, "Transacting", False):
                return
            before = {o.Name for o in doc.Objects}
            changed = _follow_components(doc)  # (copies of components, components moved)
            if not follow_counts(doc) and not changed:
                return
            # (the design's own recompute is still going on: the new copies and their
            # bodies are built one by one)
            for obj in doc.Objects:
                if obj.Name not in before and _body_of_copy(obj) is not None:
                    obj.recompute()
                    body = _body_of_copy(obj)
                    if body is not None:
                        for step in body.Group:
                            step.recompute()
                        body.recompute()
        except Exception:
            pass
        finally:
            _CountWatch.busy = False


def _follow_components(doc):
    """Patterns of components (their count), captured moves of components and joint offsets
    that follow a parameter (component_pattern.follow_counts, component_move.follow_formulas,
    joints.follow_offset_formulas). True when something changed."""
    changed = False
    try:
        from . import component_pattern

        changed = component_pattern.follow_counts(doc) or changed
        from . import construct_pattern

        changed = construct_pattern.follow_counts(doc) or changed
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] patterns of components not matched: %s\n" % exc)
    try:
        from . import component_move

        changed = component_move.follow_formulas(doc) or changed
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] component moves not matched: %s\n" % exc)
    try:  # joints whose offsets follow a parameter: their parts put there again
        from . import joints

        if joints.assembly(doc) is not None:
            changed = joints.follow_offset_formulas(doc) or changed
            changed = joints.follow_limit_formulas(doc) or changed
            changed = joints.follow_link_formulas(doc) or changed
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] joint offsets not followed: %s\n" % exc)
    return changed


_COUNTS = {"observer": None}


def install_count_watch():
    if _COUNTS["observer"] is None:
        _COUNTS["observer"] = _CountWatch()
        App.addDocumentObserver(_COUNTS["observer"])


def _build_body_copies(kind, options, feature, name=None):
    sources = _bodies(options)
    source = sources[0]
    doc = source.Document
    label = None
    if feature is not None and alive(feature):
        if not (is_body_pattern(feature) and kind_of(feature) == kind):
            label = feature.Label
            base = None if is_body_pattern(feature) else getattr(feature, "BaseFeature", None)
            if base is not None:
                # the copies leave the body: what was built on the pattern stays on the step
                # before it (its top face is still there, without the copies)
                relink_dependents(feature, base)
            remove(feature)
            feature = None
    else:
        feature = None
    if feature is None:
        feature = doc.addObject(COPY, name or TITLES[kind].replace(" ", ""))
        BodyPatternFeature(feature)
        _mark(feature, kind)
        if label:
            feature.Label = label
        if App.GuiUp:
            try:
                from .pattern_ui import ViewProviderPattern

                ViewProviderPattern(feature.ViewObject)
                feature.ViewObject.Visibility = False
            except Exception:
                pass
        try:  # made while the timeline is rolled back: the step goes in at the marker
            from . import timeline_ops

            timeline_ops.place_root_step(feature)
        except Exception:
            pass
    _set_body_props(feature, kind, options)
    resolve_source(feature)
    if source_step(feature) is None:
        raise PatternError(tr("{body} has no solid at this point of the timeline.", body=source.Label))
    _save_meta(
        feature,
        {
            "v": 2,  # 2: copies the body as it stands at the pattern (2026-10-16)
            "kind": kind,
            "pattern_type": "bodies",
            "operation": "new_body",
            "frames": _frames_now(options, source),
            "expressions": {k: v for k, v in options["expressions"].items() if v},
        },
    )
    for index in range(len(sources)):
        if source_step_at(feature, index) is None:
            raise PatternError(
                tr("{body} has no solid at this point of the timeline.", body=sources[index].Label)
            )
    _match_copies(feature, sources)
    return feature


def _new_copy(definition, index, source):
    doc = definition.Document
    copy = doc.addObject(COPY, "BodyCopy")
    BodyCopyFeature(copy)
    copy.Pattern = definition
    copy.Index = index
    body = doc.addObject(BODY, "Body")
    container = source.getParentGeoFeatureGroup()
    if container is not None and hasattr(container, "addObject"):
        container.addObject(body)
        container.addObject(copy)  # FreeCAD refuses a body's base outside its component
    count = len([o for o in doc.Objects if o.TypeId == BODY])
    body.Label = "Body%d" % count
    body.BaseFeature = copy
    for obj in body.Group:
        if obj.TypeId == "PartDesign::FeatureBase":
            _hide_from_timeline(obj)  # the copy belongs to the pattern's step
    if App.GuiUp:
        try:
            from .pattern_ui import ViewProviderBodyCopy

            ViewProviderBodyCopy(copy.ViewObject)  # keeps it hidden when the design is opened
        except Exception:
            pass
        try:
            copy.ViewObject.Visibility = False
        except Exception:
            pass
    return body


def _remove_copy(copy):
    doc = copy.Document
    body = _body_of_copy(copy)
    if body is not None:
        try:
            body.removeObjectsFromDocument()
        except Exception:
            pass
        try:
            doc.removeObject(body.Name)
        except Exception:
            pass
    try:
        doc.removeObject(copy.Name)
    except Exception:
        pass


def _remove_body_copies(definition):
    for copy in _copies_of(definition):
        _remove_copy(copy)
    try:
        definition.Document.removeObject(definition.Name)
    except Exception:
        pass


def makers_of(bodies_):
    """(pattern and mirror steps, the other bodies) of bodies picked for Delete. Fusion: Delete on
    a body takes away the step that made it, so on one of a pattern's copies the whole pattern
    with every copy; Remove takes just that body (Autodesk forum, "Unable to delete part of
    pattern-generated bodies"). The copied body itself stays (it was made by its own steps)."""
    definitions, rest = [], []
    for body in bodies_:
        copy = getattr(body, "BaseFeature", None)
        definition = copy.Pattern if is_body_copy(copy) else None
        if definition is None:
            rest.append(body)
        elif definition not in definitions:
            definitions.append(definition)
    return definitions, rest


def say_deleted(labels):
    from . import log

    log(
        "%s deleted with all the bodies it made (Modify > Remove takes away one body)"
        % ", ".join(labels)
    )


def orphan_copies(doc):
    """Copies whose pattern step was deleted."""
    return [o for o in doc.Objects if is_body_copy(o) and o.Pattern is None]


def remove_orphans(doc):
    """Remove the copies (and their bodies) of deleted patterns. True if any were found."""
    found = orphan_copies(doc)
    for copy in found:
        _remove_copy(copy)
    return bool(found)


def copy_bodies(definition):
    """The new bodies a pattern of bodies made, in order."""
    return [b for b in (_body_of_copy(c) for c in _copies_of(definition)) if b is not None]


def _copies_not_there(definition, active):
    """The new bodies of a pattern or mirror of bodies while it is suppressed (bodies.MAKERS)."""
    return copy_bodies(definition) if not active and is_body_pattern(definition) else []


for _kind in FISSION180_TYPE.values():
    bodies.MAKERS[_kind] = _copies_not_there
