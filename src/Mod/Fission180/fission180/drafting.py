# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Draft (Fixed Plane and Parting Line, One Side / Two Side / Symmetric), without
GUI code: the Draft dialog (draft_ui.py) and the golden-model builder both use this module.

What the user picks:
  plane  the fixed plane: an origin plane, a construction plane of the body, or a flat
         face of the part. The drafted faces turn about the line where they meet it.
  faces  the faces to tilt: faces that run along the pull direction (flat, round or
         free-form side walls; flat and conical faces may lean already). Tangent Chain picks
         the faces that continue a picked one smoothly.
Options: {"angle": degrees, "flip": bool, "tangent": bool, "draft_type": "fixed" or
"parting", "sides": "one", "two" or "symmetric", "angle2": degrees, "parting": [refs],
"angle_mode": "relative" or "absolute"}.

Angle Mode (Fusion since October 2026, Fixed Plane only): Relative turns a face from how it leans
now, Absolute sets its lean from the pull direction. OpenCASCADE only knows Absolute: a Relative
draft gives each face the angle plus its own lean (_relative_groups), so a step with a leaning
face is Fission 180's DraftFeature. Drafts saved before this setting are Absolute, as they were.

Fixed Plane, One Side is FreeCAD's PartDesign::Draft. Two Side and Symmetric (the faces split
at the fixed plane, each side drafted away from it: Angle 1 toward the pull direction, Angle 2
(Two Side) or Angle 1 (Symmetric) toward the other way) and Parting Line (Fusion: the faces
turn about a parting line, a plane, a flat face, edges or sketch curves; the pull direction
is picked on its own; Fix Parting Line keeps the line where it is; One Side drafts the pull
side only) are Fission 180's DraftFeature at the end of this file.

The pull direction is the way a mould would be pulled off the part: across the plane,
out of a picked face (its outward side) or along an origin/construction plane's normal,
and "flip" turns it round. A positive angle makes the part narrower toward the pull
direction, as Fusion does. FreeCAD's Draft always pulls along the plane's own normal
and has a Reversed switch; apply() works out which to use.

OpenCASCADE's draft (FreeCAD's Draft) only tilts planes and round faces about the pull
direction; every other wall (the side of an extruded spline or ellipse...) is drafted by
Fission 180's draft_walls.py, in _scratch(), and its step is always a DraftFeature.

OpenCASCADE's draft also never adds or removes an edge: it only moves the ones there are.
Where a corner of the drafted faces sits on the edge of another face (a prism standing on a
base with its corner on the base's rim) and the fixed plane is not at that corner (the XY
plane under the base), the corner moves off the rim and the base's face needs a new edge
there: OpenCASCADE gives up or makes a broken solid (Luca, 2026-12-17: the XY plane "refuses
to draft", the base's own top face worked). Fission 180 then drafts the part slab by slab
(_sliced: cut across the pull direction at the heights of the faces' corners, each slab
drafted by OpenCASCADE, the slabs joined again), and the step is a DraftFeature
(needs_own_feature asks _native_breaks). Where that does not help either (two bores that touch
in a line, drafted apart: a new wall between them), the room around the faces is put together
anew (_anew: draft_cells.py). Sometimes it does not give up but hands over a solid that counts as
valid, with a hole that a huge tolerance hides and a wrong volume (blown() finds these), or with two
walls that have met and run through each other (crosses()); the other ways join what meets.

FreeCAD's Draft is silent about some failures (a face it cannot tilt is just skipped,
with a message in the Report view only), so check() refuses such faces first and
undrafted() finds any face the result left untouched.
"""

import functools
import json
import math
from . import flat_faces, merge_faces, stood
from . import transactions
from .piecewise import in_pieces
from .i18n import known_text, tfmt, tr, trn

NATIVE = "PartDesign::Draft"
OWN_TYPE = "PartDesign::FeaturePython"
KIND = "Draft"  # Fission180Type of Fission 180's own draft (DraftFeature)
PLANE_TYPES = ("App::Plane", "PartDesign::Plane")
META = "Fission180Draft"
NO_LONGER = tr("The face %s no longer exists. Edit the draft and pick it again.")
PARALLEL = 1.0 - 1e-6
TURN = 20.0  # degrees: a face lying further off the pull, turned further, is named (refusal())
LEAST = 0.006  # degrees: OpenCASCADE's draft leaves a face alone below 1e-4 rad
TURNS_FAR = "would have to turn about"  # no-tr (the words of that refusal: not a limit)


class DraftError(ValueError):
    """The draft cannot be made; the message says why and what to try."""


class Unfit(DraftError):
    """The angle is fine, but this way of building did not give the drafted part: another may.
    `nearly`: what it gave when only a small flat step is there that nobody asked for, `off`: how
    much (0.0: a step at the end of a wall, where the next one is not drafted). `stands`: a wall did
    not move at all, held by a face in the same surface that is not picked."""

    nearly, off = None, 0.0
    stands = False


class Uncut(DraftError):
    """A draft slab by slab has no height to cut the part at: it would be the whole part again."""


def default_options():
    return {
        "angle": 1.0,
        "flip": False,
        "tangent": True,
        "draft_type": "fixed",  # Fusion's Type: "fixed" (Fixed Plane) or "parting" (Parting Line)
        "sides": "one",  # Draft Sides: "one", "two" (Two Side) or "symmetric"
        "angle2": 1.0,  # the other side's angle (Two Side)
        "angle_mode": "relative",  # Angle Mode: "relative" (Fusion's default) or "absolute"
        "parting": [],  # Parting Line: the parting tool, [(object, element name)]
        "parting_mode": "fix",  # Fix Parting Line (Move Parting Line is not built)
    }


def is_draft(obj):
    return obj is not None and (getattr(obj, "TypeId", "") == NATIVE or is_own(obj))


def _unit(vector):
    v = vector.__class__(vector)
    if v.Length > 1e-12:
        v.normalize()
    return v


# -- the plane -------------------------------------------------------------------------
def is_plane_object(obj):
    return obj is not None and getattr(obj, "TypeId", "") in PLANE_TYPES


def plane_label(ref):
    obj, sub = ref
    if sub:
        return "%s (%s)" % (sub, obj.Label)
    return obj.Label


def of_another_part(ref, base):
    """True when the plane or face `ref` lies in another body than the step `base`: FreeCAD's
    Draft reads its numbers as if they were this body's (a wall drafted 28 to 34 mm instead of
    39.1 to 40.9 from the plane of a moved part, 2026-12-22)."""
    if ref is None or ref[0] is None or base is None:
        return False
    body = owner_body(base)
    if body is None or owner_body(ref[0]) is body:
        return False
    origin = getattr(body, "Origin", None)
    return origin is None or not any(o is ref[0] for o in origin.OriginFeatures)


def _reads_it(ref, base):
    """True when FreeCAD's Draft makes the draft by a plane of another part all the same: an origin plane that stands as
    this body does. Only steps made until 2026-12-30 are such: FreeCAD says of them at every recompute, in a message of
    its own, that a link goes out of the allowed scope."""
    from . import modify_bodies

    there, here = modify_bodies.placement_of(ref[0]), modify_bodies.placement_of(base)
    return ref[0].TypeId == "App::Plane" and there.isSame(here, 1e-9)


def plane_frame(ref, into=None):
    """(point, FreeCAD's plane axis, default pull direction) of a plane reference
    (object, element name) in its body's coordinates, or in those of the body of `into` (the
    step drafted). Raises DraftError."""
    point, axis, pull = _plane_frame(ref)
    if into is None or not of_another_part(ref, into):
        return point, axis, pull
    return (
        _to_body(ref[0], into, point=point),
        _to_body(ref[0], into, vector=axis),
        _to_body(ref[0], into, vector=pull),
    )


def _plane_frame(ref):
    import FreeCAD as App

    obj, sub = ref
    if obj is None:
        raise DraftError(tr("Pick the fixed plane first."))
    if not sub:
        if not is_plane_object(obj):
            raise DraftError(tr("The fixed plane must be a plane or a flat face."))
        place = obj.Placement
        axis = _unit(place.Rotation.multVec(App.Vector(0, 0, 1)))
        return App.Vector(place.Base), axis, axis
    try:
        face = obj.Shape.getElement(sub)
    except Exception:
        raise DraftError(tr("The fixed plane {face} no longer exists. Pick it again.", face=sub))
    plane = flat_faces.plane_of(face)  # (a tapered extrude's B-spline wall is flat too)
    if plane is None:
        raise DraftError(tr("The fixed plane must be flat: pick a flat face or a plane."))
    axis = _unit(plane.Axis)
    point = face.CenterOfMass
    u, v = face.Surface.parameter(point)
    outward = _unit(face.normalAt(u, v))  # points out of the solid (feature guide #4)
    return point, axis, outward


def pull_direction(ref, flip=False, into=None):
    """Unit pull direction (body coordinates; into: plane_frame) for the plane reference."""
    _point, _axis, pull = plane_frame(ref, into)
    return -pull if flip else pull


def reversed_flag(ref, flip=False):
    """FreeCAD's Draft.Reversed giving our pull direction (FreeCAD pulls along the axis)."""
    _point, axis, _pull = plane_frame(ref)
    return pull_direction(ref, flip).dot(axis) < 0


# -- the faces -------------------------------------------------------------------------
def why_not(shape, name, pull, plane_ref=None):
    """Why face `name` cannot be drafted with this pull direction, or "" if it can."""
    if plane_ref is not None and plane_ref[1] == name:
        return tr("The fixed plane's own face cannot be drafted.")
    try:
        face = shape.getElement(name)
    except Exception:
        return tr("{face} no longer exists.", face=name)
    from . import draft_walls

    kind = face.Surface.__class__.__name__
    if kind == "Plane":
        u, v = face.Surface.parameter(face.CenterOfMass)
        normal = _unit(face.normalAt(u, v))
        if abs(normal.dot(pull)) >= PARALLEL:
            return tr("A face parallel to the fixed plane cannot be drafted.")
        return ""
    if draft_walls.native_ok(face, pull) or draft_walls.is_wall(face, pull):
        return ""  # FreeCAD's Draft, or a side wall along the pull (draft_walls)
    return (
        tr("Only faces that run along the pull direction (side walls, flat, round or free-form) "
        "can be drafted; this {kind} face does not.", kind=_KIND_WORDS.get(kind, _CURVED))
    )


_CURVED = tr("curved", about="a kind of face")
_FREE_FORM = tr("free-form", about="a kind of face")
_KIND_WORDS = {
    "Cylinder": tr("round", about="a kind of face"),
    "Cone": tr("conical", about="a kind of face"),
    "Sphere": tr("spherical", about="a kind of face"),
    "Toroid": tr("torus", about="a kind of face"),
    "BSplineSurface": _FREE_FORM,
    "BezierSurface": _FREE_FORM,
    "SurfaceOfExtrusion": _FREE_FORM,
    "SurfaceOfRevolution": tr("revolved", about="a kind of face"),
}


def needs_engine(shape, plane_ref, names, options, into=None):
    """True when some face needs Fission 180's draft_walls (FreeCAD's Draft cannot tilt it)."""
    from . import draft_walls

    if shape is None or plane_ref is None or not names:
        return False
    try:
        pull = pull_direction(plane_ref, bool(options.get("flip")), into)
        return bool(draft_walls.engine_names(shape, list(names), pull))
    except Exception:
        return False


def tangent_faces(shape, names):
    from . import shelling

    return shelling.tangent_faces(shape, names)


def check(shape, plane_ref, names, options, into=None):
    """Raise DraftError if the draft cannot be made (before touching the document). into: the
    step drafted, for a plane of another part (plane_frame)."""
    if plane_ref is None or plane_ref[0] is None:
        raise DraftError(tr("Pick the fixed plane first (a plane or a flat face)."))
    if not names:
        raise DraftError(tr("Pick the faces to draft."))
    angle = float(options.get("angle", 0.0))
    if abs(angle) < 1e-9:
        raise DraftError(tr("The draft angle must not be 0."))
    if abs(angle) >= 89.9:
        raise DraftError(tr("The draft angle must be between -89.9 and 89.9 degrees."))
    if options.get("sides", "one") == "two":
        angle2 = float(options.get("angle2", 0.0))
        if abs(angle2) < 1e-9:
            raise DraftError(tr("Angle 2 must not be 0."))
        if abs(angle2) >= 89.9:
            raise DraftError(tr("Angle 2 must be between -89.9 and 89.9 degrees."))
    if options.get("draft_type", "fixed") == "parting":
        if options.get("parting_mode", "fix") != "fix":
            raise DraftError(tr("Move Parting Line is not available yet: use Fix Parting Line."))
        if not options.get("parting"):
            raise DraftError(tr("Pick the parting tool: a plane, a flat face, edges or sketch curves."))
    pull = pull_direction(plane_ref, bool(options.get("flip")), into)
    for name in names:
        reason = why_not(shape, name, pull, plane_ref)
        if reason:
            raise DraftError(tfmt("{reason} ({face})", reason=reason, face=name))


def undrafted(base_shape, result_shape, names):
    """Faces of `names` the result left as they were (FreeCAD skips a face it cannot tilt
    and only says so in the Report view). Only the result's faces with the same box as a
    picked face are measured (comparing every face's area and centre took 0.5 s a preview
    on a part of 180 faces; the boxes are kept per shape: shape_checks.face_boxes)."""
    from . import shape_checks

    boxes = shape_checks.face_boxes(result_shape)
    left = []
    for name in names:
        try:
            face = base_shape.getElement(name)
        except Exception:
            continue
        box = face.BoundBox
        kind = face.Surface.__class__
        area = center = None
        for other, other_box in boxes:
            if not _same_box(box, other_box):
                continue
            if other.Surface.__class__ is not kind:
                continue
            if area is None:
                area, center = face.Area, face.CenterOfMass
            if (
                abs(other.Area - area) < 1e-7 * max(1.0, area)
                and (other.CenterOfMass - center).Length < 1e-6
            ):
                left.append(name)
                break
    return left


def _same_box(a, b, tol=1e-4):
    """Two bounding boxes alike (an unchanged face keeps its box; the tolerance allows for a
    box grown by a changed edge tolerance)."""
    return (
        abs(a.XMin - b.XMin) < tol
        and abs(a.XMax - b.XMax) < tol
        and abs(a.YMin - b.YMin) < tol
        and abs(a.YMax - b.YMax) < tol
        and abs(a.ZMin - b.ZMin) < tol
        and abs(a.ZMax - b.ZMax) < tol
    )


# -- the angle handle --------------------------------------------------------------------
def lean_of(face, pull, point=None):
    """How far `face` leans in toward the pull direction already, in degrees: 0 for a wall along
    it (what a draft's angle is measured from in Relative)."""
    from . import draft_live_core

    if point is None:
        u0, u1, v0, v1 = face.ParameterRange
        u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    else:
        u, v = face.Surface.parameter(point)
    normal, pull = _unit(face.normalAt(u, v)), _unit(pull)
    lean = draft_live_core.lean_tan(tuple(normal), tuple(pull))
    return math.degrees(math.atan(lean))


def _is_relative(options):
    return (
        options.get("angle_mode", "absolute") == "relative"
        and options.get("draft_type", "fixed") == "fixed"
    )


def _leans(shape, plane_ref, names, options, into=None):
    """True for a Relative draft of a face that leans already: FreeCAD's Draft cannot do it."""
    if shape is None or plane_ref is None or not names or not _is_relative(options):
        return False
    try:
        pull = pull_direction(plane_ref, bool(options.get("flip")), into)
        return any(abs(lean_of(shape.getElement(name), pull)) > 1e-6 for name in names)
    except Exception:
        return False


def _relative_groups(shape, points, pull, angle):
    """[(angle, the direction it is measured from, points)] of a Relative draft of the faces at
    `points`: faces that lean alike together."""
    import FreeCAD as App

    groups = {}
    for point in points:
        face = shape.getElement(_face_at(shape, point))
        lean = lean_of(face, pull, point)
        total = angle + lean
        if abs(total) >= 89.9:
            raise DraftError(
                tr("A face that leans by {lean} degrees already would lean by {total}: at most 89.9 is "
                "possible. Try a smaller angle.", lean="%.4g" % lean, total="%.4g" % total)
            )
        start = pull
        if abs(total) < LEAST and flat_faces.flat(face):
            # back to upright: OpenCASCADE takes such an angle for "leave the face". The same
            # wall is 1 degree off a direction that is itself 1 degree off the pull.
            u, v = face.Surface.parameter(point)
            axis = _unit(face.normalAt(u, v)).cross(_unit(pull))
            start = App.Rotation(_unit(axis), -1.0).multVec(_unit(pull))
            total += 1.0
        key = (round(total, 6), _vec_key(start))
        groups.setdefault(key, (total, start, []))[2].append(point)
    return [groups[key] for key in sorted(groups)]


def handle_frame(shape, plane_ref, names, options, point0=None, into=None):
    """Where the angle handle goes: (pivot point, turning axis, zero direction) in the
    body's coordinates, or None. The handle turns about the line where the first drafted
    face meets the fixed plane (turning toward axis x zero is a positive angle). `point0`: a
    point of the hinge when it is not the plane's (a Parting Line)."""
    if plane_ref is None or not names:
        return None
    try:
        if point0 is None:
            point0, _axis, _out = plane_frame(plane_ref, into)
        pull = pull_direction(plane_ref, bool(options.get("flip")), into)
        face = shape.getElement(names[0])
    except Exception:
        return None
    center = face.CenterOfMass
    try:
        u, v = face.Surface.parameter(center)
        normal = _unit(face.normalAt(u, v))
    except Exception:
        return None
    if face.Surface.__class__.__name__ != "Plane":
        # a round face: use the tangent plane at its middle
        u0, u1, v0, v1 = face.ParameterRange
        center = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        normal = _unit(face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0))
    axis = normal.cross(pull)
    if axis.Length < 1e-6:
        return None
    axis = _unit(axis)
    across = axis.cross(normal)  # in the face, across the pivot line
    denom = across.dot(pull)
    if abs(denom) < 1e-9:
        return None
    s = (point0 - center).dot(pull) / denom
    pivot = center + across * s
    # The handle sits on the face's continuation beyond the pivot line, outside the part:
    # a handle inside the see-through part could not be grabbed (Coin gives the click to
    # the part's face in front of it). Turning it leans that continuation, so positive
    # angles still lean the face itself into the part.
    toward_face = center - pivot
    zero = -pull if toward_face.dot(pull) >= 0 else pull
    if _is_relative(options):  # (from how the face stands: along its continuation)
        zero = -across if across.dot(pull) * zero.dot(pull) < 0 else across
    return pivot, axis, zero


# -- the feature -------------------------------------------------------------------------
def load_meta(feature):
    try:
        return json.loads(getattr(feature, META, "") or "{}")
    except Exception:
        return {}


def _save_meta(feature, meta):
    if META not in feature.PropertiesList:
        feature.addProperty("App::PropertyString", META, "Base", "", 4)  # hidden
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def _set(feature, prop, value):
    from . import shelling

    shelling._set(feature, prop, value)


def owner_body(obj):
    from . import shelling

    return shelling.owner_body(obj)


def solid_base(body):
    from . import shelling

    return shelling.solid_base(body)


@in_pieces
def needs_own_feature(options, shape=None, plane_ref=None, names=None, probe=False, base=None, made=False):
    """True when FreeCAD's Draft cannot make it: a Parting Line draft, Two Side / Symmetric
    (both split the faces at a line first), a face only draft_walls can tilt (a free-form
    side wall), or faces FreeCAD's Draft refuses where Fission 180's own draft builds them
    (_native_breaks: a corner that must leave the edge of another face, a prism's foot drafted
    out past the rim of the face it stands on...). Give the base shape, plane and faces to
    check the last two, and `base` (the step drafted) for a plane of another part
    (of_another_part); `probe`: build FreeCAD's draft to find out when that is not known yet
    (update() of a step that is Fission 180's own already). `made`: it is FreeCAD's Draft already and has this plane
    (has_plane): that stays where FreeCAD's reads it (_reads_it)."""
    if _always_own(options, shape, plane_ref, names, base, made):
        return True
    return (yield from _native_breaks.pieces(shape, plane_ref, names, options, probe))


def _always_own(options, shape, plane_ref, names, base, made=False):
    """The part of needs_own_feature() that nothing is built for."""
    if options.get("draft_type", "fixed") == "parting" or options.get("sides", "one") != "one":
        return True
    if _plane_not_native(plane_ref):
        return True
    if of_another_part(plane_ref, base) and not (made and _reads_it(plane_ref, base)):
        return True
    if _leans(shape, plane_ref, names, options, base):
        return True
    return needs_engine(shape, plane_ref, names, options)


def may_be_own(options, shape, plane_ref, names, probe=False, base=None, made=False):
    """needs_own_feature() where that is known; True too where it would build a draft to find out
    (draft_shape() then tells both, and a dialog makes that in pieces). Nothing is built here."""
    if _always_own(options, shape, plane_ref, names, base, made):
        return True
    if shape is None or plane_ref is None or not names:
        return False
    try:
        names = list(names)
        spec = build_spec(plane_ref, options)
        direct = _direct_known(shape, names, spec["plane"], _unit(spec["pull"]), spec["angle"])
        if direct is None:
            return probe or _risky(shape, names, spec["plane"])
        if not isinstance(direct, DraftError):
            return False
        return not isinstance(_result_known(shape, names, spec), DraftError)
    except Exception:
        return False


def has_plane(feature, plane_ref):
    """True when `feature` is FreeCAD's Draft by the plane `plane_ref`."""
    if is_own(feature) or plane_ref is None or not feature.NeutralPlane:
        return False
    obj, subs = feature.NeutralPlane
    return obj is plane_ref[0] and [s for s in subs if s] == [s for s in (plane_ref[1],) if s]


def _plane_not_native(plane_ref):
    """True for a fixed plane FreeCAD's Draft refuses: a flat face whose surface is not a Plane
    (a tapered extrude's B-spline wall, flat_faces: "Neutral plane reference face must be
    planar")."""
    try:
        obj, sub = plane_ref
        if not sub or not sub.startswith("Face"):
            return False
        face = obj.Shape.getElement(sub)
        return face.Surface.TypeId != "Part::GeomPlane" and flat_faces.flat(face)
    except Exception:
        return False


@in_pieces
def _native_breaks(shape, plane_ref, names, options, probe=False):
    """True when FreeCAD's Draft (OpenCASCADE's draft of the whole part) refuses this draft
    and Fission 180's own draft (the same draft, else slab by slab: _sliced) builds it.

    Nothing is built for it where FreeCAD's Draft is not known to fail: FreeCAD's Draft is
    tried first, by the step itself, and where it fails trial() (the limit search, the AI's
    steps) and the dialog's preview (draft_ui) try Fission 180's own draft and keep both
    answers (_occ_direct, draft_shape), so this asks them without building again. Only a
    corner of the faces that moves and is shared by more than three faces (_risky: it must
    leave the edge of another face, which OpenCASCADE's draft never does) or `probe` has
    FreeCAD's draft tried here first."""
    if shape is None or plane_ref is None or not names:
        return False
    try:
        names = list(names)
        spec = build_spec(plane_ref, options)
        _check_spec(spec)
        pull = _unit(spec["pull"])
        known = _direct_known(shape, names, spec["plane"], pull, spec["angle"])
        if known is None:
            if not (probe or _risky(shape, names, spec["plane"])):
                return False
            try:
                native_shape(shape, names, spec)
                return False
            except DraftError:
                pass
        elif not isinstance(known, DraftError):
            return False
        yield
        try:
            yield from draft_shape.pieces(shape, names, spec)
            return True
        except DraftError:
            return False  # neither builds: FreeCAD's Draft, and its refusal
    except Exception:
        return False


def _direct_known(shape, names, hinge, pull, angle):
    """What _occ_direct already found for these inputs (a solid or DraftError), else None:
    nothing is built."""
    try:
        key = _direct_key(shape, names, hinge, pull, angle)
    except Exception:
        return None
    for k, kept, result in _DIRECT:
        if k == key and kept.isSame(shape):
            return result
    return None


def _risky(shape, names, hinge):
    """True when a corner of the faces `names` that the draft moves (it is not on the hinge
    plane) is shared by more than three faces of the part: moving it needs a new edge in one of
    them, which OpenCASCADE's draft never makes. Kept for the last shapes asked."""
    origin, normal = hinge
    normal = _unit(normal)
    key = (shape_key(shape), tuple(names), _vec_key(origin), _vec_key(normal))
    for k, kept, answer in _RISKY:
        if k == key and kept.isSame(shape):
            return answer
    around = _corners(shape)
    answer = False
    for name in names:
        try:
            face = shape.getElement(name)
        except Exception:
            continue
        for vertex in face.Vertexes:
            if abs((vertex.Point - origin).dot(normal)) < 1e-7:
                continue  # on the hinge: it stays where it is
            for other, faces in around.get(vertex.hashCode(), []):
                if other.isSame(vertex) and len(faces) > 3:
                    answer = True
                    break
            if answer:
                break
        if answer:
            break
    _RISKY.append((key, shape, answer))
    del _RISKY[:-8]
    return answer


_RISKY = []  # [(key, shape, answer)], newest last


def _corners(shape):
    """{a corner's hash: [(the corner, the faces of the part it is on)]} of `shape`, kept for
    the last shapes asked (picking faces one by one asks again for the same part: ~25 ms on a
    part of 180 faces)."""
    key = shape_key(shape)
    for k, kept, around in _CORNERS:
        if k == key and kept.isSame(shape):
            return around
    around = {}
    for index, face in enumerate(shape.Faces):
        for vertex in face.Vertexes:
            entries = around.setdefault(vertex.hashCode(), [])
            for entry in entries:
                if entry[0].isSame(vertex):
                    entry[1].add(index)
                    break
            else:
                entries.append((vertex, {index}))
    _CORNERS.append((key, shape, around))
    del _CORNERS[:-4]
    return around


_CORNERS = []  # [(shape key, shape, its corners)], newest last


def _vec_key(v):
    return (round(v.x, 9), round(v.y, 9), round(v.z, 9))


def is_own(obj):
    return (
        obj is not None
        and getattr(obj, "TypeId", "") == OWN_TYPE
        and getattr(obj, "Fission180Type", "") == KIND
    )


def apply(feature, base, plane_ref, names, options, formula="", formula2=""):
    """Write the picks and options onto the Draft feature (FreeCAD's or Fission 180's)."""
    from . import some_picks

    names = list(names or [])
    if is_own(feature):
        _apply_own(feature, base, plane_ref, names, options, formula, formula2)
        return
    if needs_own_feature(options, base.Shape if base else None, plane_ref, names, base=base, made=True):
        raise DraftError("FreeCAD's draft cannot do this; use update() to switch.")  # no-tr
    old = feature.Base
    if not (old and old[0] is base and [s for s in old[1] if s] == names):
        feature.Base = (base, names)
        some_picks.forget(feature)
    obj, sub = plane_ref
    old_plane = feature.NeutralPlane
    if not (old_plane and old_plane[0] is obj and [s for s in old_plane[1] if s] == [sub]):
        feature.NeutralPlane = (obj, [sub] if sub else [""])
    if feature.PullDirection is not None and feature.PullDirection[0] is not None:
        feature.PullDirection = None  # pulled across the plane (Fusion's Fixed Plane)
    flip = bool(options.get("flip"))
    _set(feature, "Reversed", reversed_flag(plane_ref, flip))
    from . import shelling

    shelling._set_formula(feature, "Angle", formula or "")
    _set(feature, "Angle", float(options.get("angle", 1.0)))
    if not feature.Refine:
        feature.Refine = True  # Fusion never leaves seam faces
    _save_meta(feature, _meta(options, formula))


def _meta(options, formula="", formula2=""):
    return {
        "v": 2,
        "flip": bool(options.get("flip")),
        "tangent": bool(options.get("tangent", True)),
        "formula": formula or "",
        "formula2": formula2 or "",
        "draft_type": options.get("draft_type", "fixed"),
        "sides": options.get("sides", "one"),
        "parting_mode": options.get("parting_mode", "fix"),
        "angle_mode": options.get("angle_mode", "absolute"),
    }


def make(
    body,
    base,
    plane_ref,
    names,
    options,
    name="Draft",
    formula="",
    formula2="",
    before=None,
    own=None,
):
    """A new Draft at the end of `body` (or just before `before`) on `base` (normally
    body.Tip). FreeCAD's Draft for Fixed Plane / One Side, Fission 180's DraftFeature for the
    rest (`own` True / False: that kind whatever the options). Not recomputed."""
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        raise DraftError(tr("Make a solid first (Create Sketch, then Extrude)."))
    if own is None:
        own = needs_own_feature(options, base.Shape, plane_ref, names, base=base)
    if own:
        if before is not None:
            feature = body.Document.addObject(OWN_TYPE, name)
            body.insertObject(feature, before, False)
        else:
            feature = body.newObject(OWN_TYPE, name)
        DraftFeature(feature)
        _attach_view_provider(feature)
    elif before is not None:
        feature = body.Document.addObject(NATIVE, name)
        body.insertObject(feature, before, False)
    else:
        feature = body.newObject(NATIVE, name)
    if before is None:
        body.Tip = feature  # newObject() does not always move the Tip (feature guide #5)
    apply(feature, base, plane_ref, names, options, formula, formula2)
    return feature


@stood.asked_for("feature")
def update(feature, base, plane_ref, names, options, formula="", formula2="", own=None):
    """Change a draft. Returns the feature: a new object when the change needs the other
    kind (FreeCAD's Draft <-> Fission 180's DraftFeature); it takes the old one's place and
    label, later steps and the draft's followers in other bodies move over to it. `own`: which
    kind it needs, when that is known (nothing is changed)."""
    # (a step that is Fission 180's own already stays so only where FreeCAD's Draft is found
    # to fail: probe; switching back and forth on every angle dragged past where it fails
    # built both kinds each time)
    if own is None:
        shape = base.Shape if base else None
        own = needs_own_feature(options, shape, plane_ref, names, is_own(feature), base, has_plane(feature, plane_ref))
    if own == is_own(feature):
        apply(feature, base, plane_ref, names, options, formula, formula2)
        return feature
    body = owner_body(feature)
    if body is None:
        raise DraftError(tr("The draft is not in a body."))
    new = make(
        body, base, plane_ref, names, options, formula=formula, formula2=formula2, before=feature
    )
    _swap(feature, new, body)
    return new


def _swap(old, new, body):
    """`new` (made just before `old` in `body`) takes `old`'s place: the later steps and the
    draft's followers in other bodies move over to it, it gets `old`'s label (and the Tip),
    and `old` is deleted."""
    from . import modify_bodies, shelling

    doc = old.Document
    was_tip = body.Tip is old
    label = old.Label
    stood.hand_over(old, new)
    shelling._compute(new)  # its faces must exist to point the later steps at them
    shelling._repoint(old, new)
    modify_bodies.move_followers(old, new)
    from . import configurations

    configurations.step_replaced(old, new)  # (its columns in the configuration table)
    try:
        body.removeObject(old)
    except Exception:
        pass
    doc.removeObject(old.Name)
    try:
        new.Label = label
    except Exception:
        pass
    if was_tip:
        body.Tip = new
    shelling.show_tip(body)


# -- a step of FreeCAD's Draft that an earlier change breaks ------------------------------------
# The choice between FreeCAD's Draft and Fission 180's own is made when the step is made or
# edited (needs_own_feature). An earlier step changed afterwards (the base made smaller, so a
# prism's corner now stands on its rim; made thicker, so a prism's foot drafted out now passes
# the rim) can leave FreeCAD's Draft unable to build what Fission 180's own builds: the step
# failed on recompute (red in the timeline), or gave a broken solid without a word (FreeCAD's
# Draft does that: "Up-to-date", isValid() False). mend() (run after each
# recompute: timeline_ops.settle, and in a dialog's own undo step: preview.catch_up) turns
# such a step into Fission 180's own, which tries FreeCAD's draft first on every recompute and
# goes slab by slab only where that fails. It keeps the step's name (expressions such as
# Draft.Angle still find it), label, place in the timeline and what uses it.
BUSY = set()  # names of the documents a Draft dialog is open in (it makes the choice itself)
_WENT = set()  # (design, step): FreeCAD's Drafts whose plane, in another part, stands elsewhere for them now


def plane_went(step):
    """The part that `step`, FreeCAD's own Draft, takes its fixed plane from went somewhere by something before it in
    the timeline (stood.py). FreeCAD's Draft reads the plane's numbers without asking where it stands: mend() makes
    the step Fission 180's own, which asks."""
    _WENT.add((step.Document.Name, step.Name))


def _went(doc):
    """The steps of plane_went() that the history marker does not stand before."""
    from . import timeline_ops

    names = {name for design, name in _WENT if design == doc.Name}
    if not names:
        return set()
    names -= set(timeline_ops.steps_after_marker(doc))
    _WENT.difference_update({(doc.Name, name) for name in names})
    return names


def _failed_state(obj):
    try:
        state = list(obj.State)
    except Exception:
        return False
    return "Invalid" in state or "Error" in state


def _broken(obj):
    """True when FreeCAD's Draft step `obj` failed, or gave a broken solid (not valid, a round
    face through its point, blown, or walls that run through each other) without saying so."""
    if _failed_state(obj):
        return True
    from . import shape_checks

    try:
        shape = obj.Shape
        if shape.isNull() or not shape.Solids:
            return False  # (nothing built yet: a step after the history marker)
        if not shape_checks.is_valid(shape) or past_point(shape) is not None:
            return True
        base = getattr(obj, "BaseFeature", None)
        if base is None:
            return False
        if blown(shape, base.Shape):
            return True
        _base, plane_ref, _names, options, _formula = read(obj)
        with stood.of(obj):
            spec = build_spec(plane_ref, options, base)
        return crosses(shape, spec["pull"], spec["angle"])
    except Exception:
        return False


def _leans_now(obj):
    """True when a face of FreeCAD's Relative Draft step `obj` leans after an earlier change (it
    was upright when the step was made): only Fission 180's own step counts from there."""
    if load_meta(obj).get("angle_mode") != "relative":
        return False
    try:
        base, plane_ref, names, options, _formula = read(obj)
        with stood.of(obj):
            return base is not None and _leans(base.Shape, plane_ref, names, options, base)
    except Exception:
        return False


def mend(doc):
    """The steps of `doc` made by FreeCAD's Draft that failed, or broke without a word
    (_broken), made Fission 180's own (the notes above): where Fission 180's own draft builds
    them, mended; where it does not either but FreeCAD's step looks fine (a broken solid, an
    hourglass, all "Up-to-date"), the step shows its error now, red in the timeline with the
    reason (Fission 180's own step raises it and passes the part on, as a failed step does).
    A step FreeCAD itself marked as failed and that cannot be built stays as it is.

    In the undo step that is open (the edit's: one Ctrl+Z takes both), else in one of its own
    right after the recompute that broke it ("Draft"). Nothing is done while Ctrl+Z has stepped
    back (there is something to redo): the design is then shown as it was, the broken step
    included, and Ctrl+Y gives the mend back (one Ctrl+Z after a mend of its own gave the broken
    step back, and the next recompute mended it again: the edit before it could not be undone).
    Returns the new steps (recompute after)."""
    try:
        if doc is None or doc.Name in BUSY or _in_history(doc):
            return []
        went = _went(doc)
        broken = [o for o in doc.Objects if o.TypeId == NATIVE and (o.Name in went or _broken(o) or _leans_now(o))]
    except Exception:
        return []
    mended = []
    step = None
    for feature in broken:
        shown = False  # True: it cannot be built either; the step is switched to say so
        try:
            base, plane_ref, names, options, formula = read(feature)
            if base is None or plane_ref is None or not names or owner_body(feature) is None:
                continue
            if base.Shape.isNull() or not base.Shape.Solids:
                continue  # (a step before it failed: nothing to mend here)
            with stood.of(feature):
                trial(base.Shape, plane_ref, names, options, base)
                if not needs_own_feature(options, base.Shape, plane_ref, names, base=base, made=True):
                    continue  # FreeCAD's Draft builds it on the part as it is now
        except DraftError as exc:
            if _failed_state(feature):
                continue  # FreeCAD says it failed already (red, its reason): left as it is
            shown = str(exc)
        except Exception as exc:
            _warn("Draft %s could not be checked: %s" % (feature.Label, exc))
            continue
        if step is None:
            step = _open_step(doc)
        try:
            new = _own_in_place(feature, base, plane_ref, names, options, formula)
            mended.append(new)
            if shown:  # (the timeline shows it red with the reason: no warning on top)
                _log(
                    "Draft %s no longer fits the changed part (FreeCAD's draft gave a broken "
                    "solid without saying so): %s" % (new.Label, shown)
                )
            else:
                _log(
                    "Draft %s: FreeCAD's draft no longer builds it on the changed part; it "
                    "is now Fission 180's own draft (the same step)" % new.Label
                )
        except Exception as exc:
            _warn("Draft %s could not be mended: %s" % (feature.Label, exc))
    if step:
        try:
            transactions.close(doc)
        except Exception:
            pass
    return mended


def _in_history(doc):
    """True while Ctrl+Z has stepped back (there is something to redo)."""
    try:
        return int(doc.RedoCount) > 0
    except Exception:
        return False


def _open_step(doc):
    """True when an undo step was opened for mend() (none was open)."""
    import FreeCAD as App

    try:
        if App.getActiveTransaction() is not None or not doc.UndoMode:
            return False
        if getattr(doc, "HasPendingTransaction", False):
            return False  # (an undo step the document opened itself: the change's own)
        doc.openTransaction("Draft")
        return True
    except Exception:
        return False


def _own_in_place(feature, base, plane_ref, names, options, formula=""):
    """Fission 180's own DraftFeature in the place of `feature`, with its name: a stand-in
    takes the place first (the name is free once `feature` is gone), then the step of that
    name takes it from the stand-in."""
    body = owner_body(feature)
    if body is None:
        raise DraftError(tr("The draft is not in a body."))
    name = feature.Name
    formula2 = options.get("formula2", "") or ""
    stand_in = make(
        body, base, plane_ref, names, options, "%sMend" % name, formula, formula2, feature, True
    )
    _swap(feature, stand_in, body)
    new = make(body, base, plane_ref, names, options, name, formula, formula2, stand_in, True)
    _swap(stand_in, new, body)
    return new


def _log(text):
    from . import log

    log(text)


def _warn(text):
    from . import warn

    warn(text)


def read(feature):
    """(base, plane_ref, names, options, formula) of an existing Draft (FreeCAD's or
    Fission 180's). options carry draft_type, sides, angle2, parting (refs) and formula2."""
    meta = load_meta(feature)
    from . import shelling

    if is_own(feature):
        return _read_own(feature, meta)
    link = feature.Base
    base = feature.BaseFeature or (link[0] if link else None)
    names = [s for s in (link[1] if link else []) if s]
    plane = feature.NeutralPlane
    plane_ref = None
    if plane and plane[0] is not None:
        subs = [s for s in plane[1] if s]
        plane_ref = (plane[0], subs[0] if subs else "")
    options = default_options()
    options["angle"] = feature.Angle.Value
    options["angle2"] = feature.Angle.Value
    flip = bool(meta.get("flip", False))
    if plane_ref is not None and "flip" not in meta:
        # A draft made elsewhere: find the flip that gives its Reversed.
        try:
            flip = reversed_flag(plane_ref, False) != bool(feature.Reversed)
        except DraftError:
            flip = False
    options["flip"] = flip
    options["tangent"] = bool(meta.get("tangent", True))
    options["angle_mode"] = meta.get("angle_mode", "absolute")  # (made before it: as it was)
    formula = shelling.formula_of(feature, "Angle")
    options["formula2"] = ""
    return base, plane_ref, names, options, formula


def remove(feature):
    from . import modify_bodies, shelling

    modify_bodies.remove_all(feature)
    shelling.remove(feature)


# Refusals that no other angle cures: the picks themselves (a face that cannot be drafted
# with this pull direction, nothing on the pull side of the parting line...). The dialog
# shows no live picture for such picks (review finding DRAFT-1-F4).
# no-tr: begin
_ANGLE_FREE = (
    "Only faces that run along the pull direction",
    "cannot be drafted",
    "no longer exists",
    "Pick the",
    "Pick one plane",
    "The fixed plane",
    "None of the faces lies on the pull side",
    "cannot be split at the parting line",
    "Splitting the faces at the parting line",
    "The parting line is not flat",
    "The parting tool has no curves",
    "Move Parting Line is not available",
    "The draft has no pull direction",
    "Make a solid first",
    "The draft is not in a body",
    TURNS_FAR,  # a face lying far off the pull: another fixed plane, not another angle
)
# no-tr: end


def angle_free(reason):
    """True when the refusal `reason` does not depend on the draft angle."""
    text = reason or ""
    return any(words in text for words in _ANGLE_FREE)


# A round face drafted in so far that it narrows to the point of its cone before its far end:
# OpenCASCADE goes on through the point and opens the face out again (an hourglass, two cones
# meeting at a point) and calls the solid valid. Fusion refuses that angle like any angle that
# is too steep, so the angle is held just short of the point (value_limits: "cannot be tilted"
# is a limit refusal).
CLOSED = (
    tr("The faces cannot be tilted this far: a round face would narrow to a point before its "
    "far end and open out again past it. Try a smaller angle.")
)


BLOWN = 0.1  # mm: a draft whose edges or corners need a tolerance above this is not one


def blown(out, shape):
    """True when `out`, OpenCASCADE's draft of `shape`, counts as valid but its edges and corners
    need tolerances far above the part's (more than BLOWN mm, and ten times the part's own): a
    solid with an open rim that a huge tolerance hides. Two bores that touch in one line, drafted
    3 deg: the wall between them ended a millimetre off its circles, the volume was wrong, every
    point counted as inside and a cut through the part gave nothing. (Four of 905 drafts of made-up
    parts were so, at 36 mm and above; the sound ones need 0.06 mm at most. 2026-12-30.) False when
    it cannot be told."""
    try:
        return out.getTolerance(1) > max(BLOWN, 10.0 * shape.getTolerance(1))
    except Exception:
        return False


def crosses(out, pull, angle):
    """True when two faces of `out`, OpenCASCADE's draft by `angle` along `pull`, run through each other
    (draft_cells.crossing). Kept for the last shapes asked: mend() asks after every recompute."""
    from . import draft_cells

    key = (shape_key(out), _vec_key(_unit(pull)), round(float(angle), 9))
    for k, kept, answer in _CROSSED:
        if k == key and kept.isSame(out):
            return answer
    answer = draft_cells.crossing(out, pull, angle) is not None
    _CROSSED.append((key, out, answer))
    del _CROSSED[:-8]
    return answer


_CROSSED = []  # [(key, shape, answer)], newest last


def past_point(shape):
    """The first face of `shape` that runs through the point of its cone (None: none does).

    A cone's radius along it is Radius + v sin(SemiAngle) (v: its second parameter), so a face
    whose v runs from one side of the point to the other has radii of both signs at its two
    ends: it passes through the point (any face reaching both sides of it does: its points
    there are all the point). A face that only ends at the point (a cone's tip) does not
    count. No face of a sound solid does that, so every face is looked at (only cones are
    measured): about 13 ms on a part of 180 faces, where a trial draft of it takes 0.35 s."""
    try:
        faces = shape.Faces
    except Exception:
        return None
    for face in faces:
        try:
            surface = face.Surface
            if surface.TypeId != "Part::GeomCone":
                continue
            _u0, _u1, v0, v1 = face.ParameterRange
            slope = math.sin(surface.SemiAngle)
            radius = surface.Radius
            r0, r1 = radius + v0 * slope, radius + v1 * slope
        except Exception:
            continue
        tol = 1e-6 * max(1.0, abs(radius))
        if r0 * r1 < 0.0 and min(abs(r0), abs(r1)) > tol:
            return face
    return None


# A draft sets each face's angle to the pull direction (as Fusion's does): a flat face lying
# far off the pull (Luca's triangular prism's slanted sides when YZ is picked as the fixed
# plane: the pull runs along X, 63 degrees off them) would have to turn that far, which
# OpenCASCADE refuses at any angle. Its refusal then says so instead of "try a smaller angle" (TURN,
# TURNS_FAR at the top).
def _turn(face, pull, angle):
    """(how far the draft turns flat face `face`, how far it lies off the pull direction now),
    in degrees, or None for a face that is not flat. A face leaning in toward the pull side
    (its outward side facing the pull a little) leans by a positive angle, like the draft's."""
    try:
        if face.Surface.TypeId != "Part::GeomPlane":
            return None
        u, v = face.Surface.parameter(face.CenterOfMass)
        normal = _unit(face.normalAt(u, v))
    except Exception:
        return None
    lean = math.degrees(math.asin(max(-1.0, min(1.0, normal.dot(_unit(pull))))))
    return abs(float(angle) - lean), abs(lean)


def refusal(text, shape=None, names=(), pull=None, angle=0.0):
    """The words for a draft that FreeCAD's Draft (OpenCASCADE) refused, FreeCAD's error text
    being `text`: friendly(text), or why when one of the faces `names` of `shape` lies more
    than TURN degrees off the pull direction and the draft would turn it more than that."""
    words = friendly(text)
    if shape is None or pull is None or words != friendly(""):
        return words
    worst = _far_turn(shape, names, pull, angle)
    return words if worst is None else _turn_words(worst)


def _far_turn(shape, names, pull, angle):
    """(name, turn, lean) of the face of `names` the draft turns furthest among those lying
    more than TURN degrees off the pull and turned more than that, or None."""
    worst = None
    for name in names or ():
        try:
            turned = _turn(shape.getElement(name), pull, angle)
        except Exception:
            turned = None
        if turned is None or turned[1] <= TURN or turned[0] <= TURN:
            continue  # (a wall along the pull asked to turn far: an angle too steep)
        if worst is None or turned[0] > worst[1]:
            worst = (name, turned[0], turned[1])
    return worst


def _turn_words(worst):
    name, turn, lean = worst
    return (
        tr("{face} would have to turn about {turn} degrees: it lies about {lean} degrees off the pull direction (square to the "
        "fixed plane), and a draft sets each face's angle to the pull. Pick a fixed plane "
        "that the faces cross, so they run along the pull: for upright walls, XY or a flat "
        "face on the top or bottom.", face=name, turn="%d" % round(turn), lean="%d" % round(lean))
    )


RUNAWAY = 4.0  # times the most a draft of these faces can change the volume (_reach)


def _reach(shape, names, hinge, pull, angle):
    """The most the volume can change when the faces `names` turn about their hinge lines:
    the sum over the faces of area x the furthest a point of it lies from its hinge line x
    tan(the turn) (each point moves at most its distance from the line times that), the turn
    capped at tan 20 (a steeper one is refused by its own words). Infinite when a face's hinge
    line cannot be found (a face parallel to the fixed plane is refused before)."""
    origin, normal = hinge
    m = _unit(normal)
    h2 = m.dot(origin)
    total = 0.0
    for name in names:
        try:
            face = shape.getElement(name)
            turned = _turn(face, pull, angle)
            vertices = [v.Point for v in face.Vertexes] or [face.CenterOfMass]
            if turned is None:  # (a round face about the pull: its distance is its height)
                turn = abs(float(angle))
                far = max(abs((p - origin).dot(m)) for p in vertices)
            else:
                turn = turned[0]
                u, v = face.Surface.parameter(face.CenterOfMass)
                n = _unit(face.normalAt(u, v))
                c = n.dot(m)
                if abs(c) > PARALLEL:
                    return float("inf")
                h1 = n.dot(face.CenterOfMass)
                q = (n * (h1 - h2 * c) + m * (h2 - h1 * c)) * (1.0 / (1.0 - c * c))
                line = _unit(n.cross(m))
                far = max((p - q).cross(line).Length for p in vertices)
            total += face.Area * far * min(math.tan(math.radians(min(turn, 89.0))), 20.0)
        except Exception:
            return float("inf")
    return total


def friendly(text):
    """FreeCAD's error text for a failed Draft (often empty), in plain words."""
    low = (text or "").lower()
    if (
        not low
        or "failed" in low
        or "command not done" in low
        or "null" in low
        or _kernel_words(text)
    ):
        return tr("The faces cannot be tilted this far: try a smaller angle, or draft fewer faces.")
    if "multiple solids" in low:
        return tr("This draft would cut the part into pieces. Try a smaller angle.")
    if "neutral plane" in low and "planar" in low:
        return tr("The fixed plane must be flat: pick a flat face or a plane.")
    return known_text(text)


def _kernel_words(text):
    """True for an OpenCASCADE exception's own name given as the error ("NCollection_Sequence::
    Value", "Standard_OutOfRange", "StdFail_NotDone"...): words for programmers, not people."""
    import re

    pattern = r"^\s*(Standard|StdFail|NCollection|BRep\w*|Geom\w*|TopoDS)\w*(::\w+)?\s*$"
    return bool(re.match(pattern, text or ""))


def to_degrees(radians):
    return math.degrees(radians)


# -- Fission 180's own draft: Two Side, Symmetric, Parting Line ------------------------------------
# Fusion splits the faces at the fixed plane or the parting line and drafts each side on its
# own. FreeCAD's Draft cannot split a face, and has one pull direction and one plane per
# step. Fission 180's DraftFeature splits the picked faces first (OpenCASCADE's general fuse,
# like Split Face), then tilts each group of pieces with FreeCAD's own Draft (the same
# OpenCASCADE draft) run in a hidden scratch document: the pieces on the pull side toward
# the pull direction, the others toward the opposite one, each about the line where it
# meets the plane or the parting line.
def parting_label(refs):
    if not refs:
        return ""
    if len(refs) == 1:
        obj, sub = refs[0]
        return plane_label(refs[0]) if sub else obj.Label
    return trn("{n} object", "{n} objects", len(refs))


def is_parting_object(obj, sub):
    """What the Parting Tool box takes: a plane, a flat face, an edge, a sketch or one of its
    curves."""
    if obj is None:
        return False
    if not sub:
        return is_plane_object(obj) or obj.TypeId == "Sketcher::SketchObject"
    return sub.startswith(("Face", "Edge"))


def _to_body(obj, target, point=None, vector=None, shape=None):
    """A point / vector / shape of `obj`'s body coordinates in `target`'s body coordinates."""
    from . import modify_bodies

    if target is None or obj is None:
        return point if point is not None else vector if vector is not None else shape
    if point is not None:
        return modify_bodies.point_between(point, obj, target)
    if vector is not None:
        return modify_bodies.vector_between(vector, obj, target)
    return modify_bodies.shape_between(shape, obj, target)


def _parting_geometry(refs, target):
    """("plane", point, normal) for a plane or a flat face, ("curves", compound, [sweep
    directions]) for edges and sketch curves, in `target`'s body coordinates."""
    import FreeCAD as App
    import Part

    if not refs:
        raise DraftError(tr("Pick the parting tool: a plane, a flat face, edges or sketch curves."))
    if len(refs) == 1:
        obj, sub = refs[0]
        if (not sub and is_plane_object(obj)) or sub.startswith("Face"):
            point, axis, _out = plane_frame(refs[0])
            return (
                "plane",
                _to_body(obj, target, point=point),
                _to_body(obj, target, vector=axis),
            )
    edges, sweeps = [], []
    for obj, sub in refs:
        if obj.TypeId == "Sketcher::SketchObject":
            normal = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
            found = [obj.Shape.getElement(sub)] if sub.startswith("Edge") else list(obj.Shape.Edges)
            edges += [_to_body(obj, target, shape=e) for e in found if not e.isNull()]
            sweep = _to_body(obj, target, vector=normal)
            if not any(abs(abs(sweep.dot(s)) - 1.0) < 1e-9 for s in sweeps):
                sweeps.append(sweep)
        elif sub.startswith("Edge"):
            try:
                edges.append(_to_body(obj, target, shape=obj.Shape.getElement(sub)))
            except Exception:
                raise DraftError(tr("The parting edge {edge} no longer exists. Pick it again.", edge=sub))
        elif sub.startswith("Face") or is_plane_object(obj):
            raise DraftError(tr("Pick one plane or flat face as the parting tool, or curves."))
    if not edges:
        raise DraftError(tr("The parting tool has no curves."))
    return "curves", Part.makeCompound(edges), sweeps


def build_spec(plane_ref, options, target=None):
    """What draft_shape() needs, in `target`'s body coordinates (target None: the plane's
    own body): the pull direction, the fixed plane or the parting tool, sides, angles."""
    flip = bool(options.get("flip"))
    obj = plane_ref[0]
    pull = _unit(_to_body(obj, target, vector=pull_direction(plane_ref, flip)))
    spec = {
        "type": options.get("draft_type", "fixed"),
        "pull": pull,
        "sides": options.get("sides", "one"),
        "angle": float(options.get("angle", 1.0)),
        "angle2": float(options.get("angle2", options.get("angle", 1.0))),
        "relative": _is_relative(options),
        "plane": None,
        "curves": None,
        "sweeps": [],
    }
    if spec["type"] == "fixed":
        point, axis, _out = plane_frame(plane_ref)
        spec["plane"] = (_to_body(obj, target, point=point), _to_body(obj, target, vector=axis))
        return spec
    geometry = _parting_geometry(list(options.get("parting") or []), target)
    if geometry[0] == "plane":
        spec["plane"] = (geometry[1], geometry[2])
    else:
        spec["curves"], spec["sweeps"] = geometry[1], geometry[2]
    return spec


def spec_of(lead, follower=None):
    """The spec of a draft step (its own or FreeCAD's), in `follower`'s body coordinates
    (a follower in another body reads its lead's options this way)."""
    _base, plane_ref, _names, options, _formula = read(lead)
    if plane_ref is None:
        raise DraftError(tr("The draft has no pull direction."))
    return build_spec(plane_ref, options, follower)


def _check_spec(spec):
    for key in ("angle", "angle2"):
        angle = float(spec.get(key, 0.0))
        if key == "angle2" and spec["sides"] != "two":
            continue
        if abs(angle) < 1e-9:
            raise DraftError(tr("The draft angle must not be 0."))
        if abs(angle) >= 89.9:
            raise DraftError(tr("The draft angle must be between -89.9 and 89.9 degrees."))


def _inner_point(face):
    """A point well inside a face (on its surface), to find it again after other faces
    changed."""
    import FreeCAD as App

    u0, u1, v0, v1 = face.ParameterRange
    for fu, fv in ((0.5, 0.5), (0.37, 0.41), (0.61, 0.57), (0.27, 0.71), (0.73, 0.29)):
        point = face.valueAt(u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv)
        if face.isInside(point, 1e-7, False) and not _on_outline(face, point):
            return point
    try:
        points, triangles = face.tessellate(0.1)
        best = None
        for a, b, c in triangles:
            pa, pb, pc = App.Vector(points[a]), App.Vector(points[b]), App.Vector(points[c])
            area = (pb - pa).cross(pc - pa).Length
            if best is None or area > best[0]:
                best = (area, (pa + pb + pc) * (1.0 / 3.0))
        if best is not None:
            surface = face.Surface
            return surface.value(*surface.parameter(best[1]))
    except Exception:
        pass
    return face.CenterOfMass


def _on_outline(face, point):
    """True when `point` lies on an edge of `face` (isInside may say it is inside): the middle of a
    wall at the height of a step beside it is a point of the step's top as well, which was then
    drafted in the wall's place."""
    import Part

    vertex = None
    for edge in face.Edges:
        box = edge.BoundBox
        box.enlarge(1e-5 + 0.05 * box.DiagonalLength)  # (a drawn edge's box may be a bit small)
        if not box.isInside(point):
            continue
        vertex = vertex or Part.Vertex(point)
        if edge.distToShape(vertex)[0] < 1e-5:
            return True
    return False


def _big_plane(point, normal, around):
    import Part

    size = max(around.BoundBox.DiagonalLength, 1.0) * 4.0 + 50.0
    plane = Part.Plane(point, normal)
    u, v = plane.parameter(around.BoundBox.Center)
    return plane.toShape(u - size, u + size, v - size, v + size)


def _swept_curves(curves, sweeps, around):
    import Part

    size = max(around.BoundBox.DiagonalLength, 1.0) * 4.0 + 50.0
    sheets = []
    for edge in curves.Edges:
        for sweep in sweeps:
            moved = edge.copy()
            moved.translate(sweep * -size)
            sheets.append(moved.extrude(sweep * (2.0 * size)))
    return Part.makeCompound(sheets)


def _split(shape, faces, spec):
    """`shape` with the picked faces divided where they cross the plane / parting tool."""
    import Part

    if spec["plane"] is not None:
        tool = _big_plane(spec["plane"][0], spec["plane"][1], shape)
    elif spec["curves"] is not None and spec["sweeps"]:
        tool = _swept_curves(spec["curves"], spec["sweeps"], shape)
    else:
        return shape  # edges of the part: they already bound the faces
    edges = []
    for face in faces:
        try:
            edges += [e for e in face.section(tool).Edges if e.Length > 1e-6]
        except Exception as exc:
            raise DraftError(tr("The faces cannot be split at the parting line: {error}", error=str(exc)))
    if not edges:
        return shape
    try:
        result, _map = shape.generalFuse([Part.makeCompound(edges)])
    except Exception as exc:
        raise DraftError(tr("The faces cannot be split at the parting line: {error}", error=str(exc)))
    solids = [s for s in result.Solids if s.Volume > 1e-9]
    if len(solids) != len(shape.Solids) or not solids:
        raise DraftError(tr("Splitting the faces at the parting line broke the part."))
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def _pieces(split_shape, faces):
    """The faces of `split_shape` that are (pieces of) the picked faces."""
    import Part

    found = []
    for piece in split_shape.Faces:
        point = _inner_point(piece)
        probe = Part.Vertex(point)
        for face in faces:
            if type(face.Surface) is not type(piece.Surface):
                continue
            try:
                if face.distToShape(probe)[0] < 1e-6:
                    found.append(piece)
                    break
            except Exception:
                continue
    return found


def _hinge(piece, spec, pull, point):
    """(side, (hinge point, hinge normal)) of a piece: "above" on the pull side of the plane
    or parting line, else "below"; the hinge plane the piece turns about."""
    import Part

    if spec["plane"] is not None:
        origin, normal = spec["plane"]
        normal = _unit(normal)
        across = normal.dot(pull)
        if abs(across) < 1e-6:
            raise DraftError(
                tr("The parting plane runs along the pull direction: pick a plane across it.")
            )
        toward = normal if across > 0 else -normal
        side = "above" if (point - origin).dot(toward) > 0 else "below"
        return side, (origin, normal)
    curves = spec["curves"]
    dist, pairs, _info = curves.distToShape(Part.Vertex(point))
    nearest = pairs[0][0]
    side = "above" if (point - nearest).dot(pull) >= 0 else "below"
    best = None
    for edge in piece.Edges:
        try:
            mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            if curves.distToShape(Part.Vertex(mid))[0] > 1e-5:
                continue
        except Exception:
            continue
        if best is None or edge.Length > best.Length:
            best = edge
    if best is None:
        return side, (nearest, pull)
    mid = best.valueAt((best.FirstParameter + best.LastParameter) / 2.0)
    if best.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment"):
        d = _unit(best.valueAt(best.LastParameter) - best.valueAt(best.FirstParameter))
        across = pull - d * pull.dot(d)
        if across.Length < 1e-6:
            raise DraftError(
                tr("The parting line runs along the pull direction there: a face cannot turn "
                "about it. Pick another parting line or pull direction.")
            )
        return side, (mid, _unit(across))
    try:
        plane = Part.Wire([best]).findPlane()
    except Exception:
        plane = None
    if plane is None:
        raise DraftError(tr("The parting line is not flat where it meets a face."))
    import FreeCAD as App

    return side, (mid, _unit(App.Vector(plane.Axis)))


@in_pieces
def draft_shape(shape, names, spec):
    """`shape` (body coordinates) with faces `names` drafted as `spec` says (build_spec).
    Raises DraftError with the reason.

    The last few results (and refusals) are kept per shape, faces and spec: the limit search
    builds an angle (value_limits) and the preview then builds the same one in the document
    (a DraftFeature's execute) - once is enough. The result is shared: callers do not change
    it (DraftFeature refines a copy)."""
    _check_spec(spec)
    key = _result_key(shape, names, spec)
    if key is not None:
        for k, kept, result in _RESULTS:
            if k == key and kept.isSame(shape):
                if isinstance(result, DraftError):
                    raise DraftError(str(result))
                return result
    try:
        result = yield from _draft_shape.pieces(shape, names, spec)
    except DraftError as exc:
        _remember(key, shape, DraftError(str(exc)))
        raise
    _remember(key, shape, result)
    return result


def known(shape, names, spec):
    """True when draft_shape() has this draft, or its refusal, already."""
    return _result_known(shape, names, spec) is not None


def _result_known(shape, names, spec):
    """What draft_shape() has for this draft already (a solid or DraftError), else None."""
    key = _result_key(shape, names, spec)
    if key is None:
        return None
    return next((r for k, kept, r in _RESULTS if k == key and kept.isSame(shape)), None)


def draft_all(drafts):
    """In pieces (piecewise): draft_shape() of each of `drafts` [(shape, names, spec)], for whoever
    asks for them next. It ends at the first that is refused."""
    for draft in drafts:
        try:
            yield from draft_shape.pieces(*draft)
        except DraftError:
            return


def native_shape(shape, names, spec):
    """What FreeCAD's own Draft (PartDesign::Draft: Fixed Plane, One Side) makes of the faces
    `names` of `shape` (body coordinates), or DraftError: OpenCASCADE's draft of the whole
    part, with no slab-by-slab second try (that is Fission 180's DraftFeature's)."""
    _check_spec(spec)
    pull = _unit(spec["pull"])
    for name in names:
        reason = why_not(shape, name, pull)
        if reason:
            raise DraftError(tfmt("{reason} ({face})", reason=reason, face=name))
    return _occ_direct(shape, list(names), spec["plane"], pull, spec["angle"])


@in_pieces
def trial(shape, plane_ref, names, options, target=None):
    """The solid the Draft step would make with these options, built the way the step builds
    it (FreeCAD's Draft where it builds, else Fission 180's own: needs_own_feature), or
    DraftError. The dialog's search of the steepest angle that fits builds these: built
    another way, an angle the step cannot make would be taken for one it can.

    Where FreeCAD's Draft refuses, Fission 180's own draft is tried (slab by slab: a prism's
    foot drafted out past the rim of the base it stands on, which Fusion builds); both
    answers are kept, so the step then takes Fission 180's own (needs_own_feature) without
    building them again. When neither builds, FreeCAD's refusal is the reason."""
    check(shape, plane_ref, names, options, target)
    spec = build_spec(plane_ref, options, target)
    if (yield from needs_own_feature.pieces(options, shape, plane_ref, names, base=target)):
        return (yield from draft_shape.pieces(shape, names, spec))
    try:
        return native_shape(shape, names, spec)
    except DraftError as exc:
        first = exc
    yield
    try:
        # (its first try, FreeCAD's, is kept: not again)
        return (yield from draft_shape.pieces(shape, names, spec))
    except DraftError:
        raise first


_RESULTS = []  # [(key, base shape, result or DraftError)], newest last
_KEEP_RESULTS = 8


def _remember(key, shape, result):
    if key is None:
        return
    _RESULTS.append((key, shape, result))
    del _RESULTS[:-_KEEP_RESULTS]


def _result_key(shape, names, spec):
    """What a draft_shape() result depends on, as a hashable key (None: do not keep it)."""
    try:

        def vec(v):
            return (round(v.x, 9), round(v.y, 9), round(v.z, 9))

        plane = spec.get("plane")
        curves = spec.get("curves")
        curve_key = None
        if curves is not None:
            curve_key = tuple(
                (
                    e.Curve.__class__.__name__,
                    round(e.Length, 9),
                    vec(e.valueAt(e.FirstParameter)),
                    vec(e.valueAt(e.LastParameter)),
                    vec(e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))),
                )
                for e in curves.Edges
            )
        return (
            shape_key(shape),
            tuple(names),
            spec.get("type"),
            spec.get("sides"),
            bool(spec.get("relative")),
            round(float(spec.get("angle", 0.0)), 9),
            round(float(spec.get("angle2", 0.0)), 9),
            vec(spec["pull"]),
            None if plane is None else (vec(plane[0]), vec(plane[1])),
            curve_key,
            tuple(vec(v) for v in spec.get("sweeps") or []),
        )
    except Exception:
        return None


@in_pieces
def _draft_shape(shape, names, spec):
    import Part

    # flat B-spline faces (a loft's walls) on their planes first: OpenCASCADE's draft cannot
    # carry a B-spline neighbour on past its edge (flat_faces.as_planes)
    shape = flat_faces.as_planes(shape) or shape
    faces = []
    for name in names:
        try:
            faces.append(shape.getElement(name))
        except Exception:
            raise DraftError(NO_LONGER % name)
    if not faces:
        raise DraftError(tr("Pick the faces to draft."))
    pull = _unit(spec["pull"])
    for name in names:
        reason = why_not(shape, name, pull)
        if reason:
            raise DraftError(tfmt("{reason} ({face})", reason=reason, face=name))
    sides = spec["sides"]
    if spec["type"] == "fixed" and sides == "one":
        point = [_inner_point(f) for f in faces]
        return (yield from _tilted.pieces(shape, point, spec, pull, spec["angle"]))
    if spec["plane"] is not None and sides in ("two", "symmetric"):
        return (yield from _by_halves.pieces(shape, faces, spec, pull))
    split = _split(shape, faces, spec)
    groups = []
    for piece in _pieces(split, faces):
        point = _inner_point(piece)
        side, hinge = _hinge(piece, spec, pull, point)
        if side == "above":
            direction, angle = pull, spec["angle"]
        elif sides == "one":
            continue  # One Side: only the pull side of the parting line is drafted
        else:
            direction = -pull
            angle = spec["angle2"] if sides == "two" else spec["angle"]
        key = (side, _plane_key(hinge))
        for group in groups:
            if group["key"] == key:
                group["points"].append(point)
                break
        else:
            groups.append(
                {"key": key, "hinge": hinge, "pull": direction, "angle": angle, "points": [point]}
            )
    if not groups:
        raise DraftError(
            tr("None of the faces lies on the pull side of the parting line. Flip the pull "
            "direction or pick other faces.")
        )
    result = split
    for group in groups:
        yield
        result = yield from _scratch.pieces(
            result, group["points"], group["hinge"], group["pull"], group["angle"]
        )
    if not isinstance(result, Part.Shape) or result.isNull() or not result.Solids:
        raise DraftError(tr("The draft leaves no solid."))
    return result


def _closed_checked(result):
    """`result`, or DraftError when a drafted round face runs through its point (past_point).
    Every draft is built by _occ_build (checked there), _sliced (checked: pieces joined
    through a point) or draft_walls (checked in _scratch); the halves of _by_halves are
    _scratch's. About 13 ms on a part of 180 faces (a trial build: 0.35 s)."""
    if past_point(result) is not None:
        raise DraftError(CLOSED)
    return result


@in_pieces
def _by_halves(shape, faces, spec, pull):
    """`shape` with the faces drafted on both sides of the plane spec["plane"] (Two Side,
    Symmetric; a Parting Line that is a plane): the part is cut at the plane, the pieces of
    the faces in each half drafted away from it on that half alone (toward the pull direction
    on its side, by Angle 1; the other way on the other side, by Angle 2 or Angle 1), and the
    halves joined again.

    Drafted one side after the other on the whole part, OpenCASCADE had to meet the second
    side's new surface with the first side's where they join: for a round face two cones
    mirrored about the plane, and that intersection does not always come back (a cylinder
    r5 x 10 drafted Symmetric about its middle hung at 2.5, 3.5, 13, 27, 40 degrees and
    more: Draft_Modification looping in IntPatch_ImpImpIntersection, 2026-12-17). On its
    half each side meets only the cut, a plane across the pull."""
    import Part

    origin, normal = spec["plane"]
    normal = _unit(normal)
    across = normal.dot(pull)
    if abs(across) < 1e-6:
        raise DraftError(tr("The parting plane runs along the pull direction: pick a plane across it."))
    toward = normal if across > 0 else -normal  # the pull side
    tool = _big_plane(origin, normal, shape)
    try:
        cut, _map = shape.generalFuse([tool])
    except Exception as exc:
        raise DraftError(tr("The faces cannot be split at the parting line: {error}", error=str(exc)))
    halves = [s for s in cut.Solids if s.Volume > 1e-12]
    if not halves:
        raise DraftError(tr("Splitting the faces at the parting line broke the part."))
    done, drafted = [], False
    for half in halves:
        pieces = _pieces(half, faces)
        if not pieces:
            done.append(half)
            continue
        if (half.CenterOfMass - origin).dot(toward) > 0:  # (a half lies all on one side)
            direction, angle = pull, spec["angle"]
        else:
            direction = -pull
            angle = spec["angle2"] if spec["sides"] == "two" else spec["angle"]
        points = [_inner_point(piece) for piece in pieces]
        yield
        done.append((yield from _tilted.pieces(half, points, spec, direction, angle)))
        drafted = True
    if not drafted:
        raise DraftError(tr("Pick the faces to draft."))
    yield
    try:
        joined = _together(done)
    except Exception as exc:
        raise DraftError(tr("The drafted sides could not be joined: {error}", error=str(exc)))
    try:
        refined = merge_faces.refined(joined)  # the faces the cut divided, whole again
        if refined.isValid() and len(refined.Solids) == len(joined.Solids):
            joined = refined
    except Exception:
        pass
    solids = [s for s in joined.Solids if s.Volume > 1e-9]
    if not solids:
        raise DraftError(tr("The draft leaves no solid."))
    if len(solids) != len(shape.Solids):
        raise DraftError(tr("This draft would cut the part into pieces. Try a smaller angle."))
    out = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if not out.isValid():
        raise DraftError(friendly(""))
    return out


def _plane_key(hinge):
    point, normal = hinge
    n = _unit(normal)
    if n.x < -1e-9 or (abs(n.x) < 1e-9 and (n.y < -1e-9 or (abs(n.y) < 1e-9 and n.z < 0))):
        n = -n
    return (round(n.x, 6), round(n.y, 6), round(n.z, 6), round(n.dot(point), 5))


def _faces_at(shape, points):
    names = []
    for point in points:
        found = _face_at(shape, point)
        if found not in names:
            names.append(found)
    return names


def _face_at(shape, point):
    """The name of the face of `shape` that `point` lies on. A live preview asks this for
    every picked face on every rebuild: the faces whose box holds the point are tried by
    projecting it onto their surface (fast), the slow distance search only if that fails."""
    import Part

    key = (shape_key(shape), round(point.x, 9), round(point.y, 9), round(point.z, 9))
    if key in _FACE_AT:
        return _FACE_AT[key][0]
    found = None
    faces = shape.Faces
    for i, face in enumerate(faces, start=1):
        box = face.BoundBox
        box.enlarge(1e-5)
        if not box.isInside(point):
            continue
        try:
            u, v = face.Surface.parameter(point)
            if (face.Surface.value(u, v) - point).Length < 1e-6 and face.isPartOfDomain(u, v):
                found = "Face%d" % i
                break
        except Exception:
            continue
    if found is None:
        probe = Part.Vertex(point)
        for i, face in enumerate(faces, start=1):
            try:
                if face.distToShape(probe)[0] < 1e-6:
                    found = "Face%d" % i
                    break
            except Exception:
                continue
    if found is None:
        raise DraftError(tr("A face to draft was lost while drafting the faces next to it."))
    if len(_FACE_AT) > 256:
        _FACE_AT.clear()
    _FACE_AT[key] = (found, shape)  # the shape is kept: its key cannot be reused meanwhile
    return found


_FACE_AT = {}


def shape_key(shape):
    """Tells shapes apart between rebuilds of a live preview: the same shape (the step before
    a draft, unchanged while only the angle is dragged) gives the same key. Whoever caches
    by it keeps the shape with the key (shape_id), so no other one can get it meanwhile."""
    from . import shape_id

    return (shape_id.of(shape), shape.ShapeType)  # (counting its faces costs ~0.5 ms a call)


@in_pieces
def _tilted(shape, points, spec, pull, angle):
    """_scratch() about the plane of `spec`, in its Angle Mode."""
    if not spec.get("relative"):
        return (yield from _scratch.pieces(shape, points, spec["plane"], pull, angle))
    for total, start, members in _relative_groups(shape, points, pull, angle):
        shape = yield from _scratch.pieces(shape, members, spec["plane"], start, total)
    return shape


@in_pieces
def _scratch(shape, points, hinge, pull, angle):
    """The faces at `points` of `shape` tilted by `angle` toward `pull` about the hinge plane
    (point, normal): FreeCAD's own Draft for the faces OpenCASCADE can tilt (planes, round
    faces about the pull direction), Fission 180's draft_walls for the other walls (free-form
    sides, and the walls joined to them, so a tangent chain stays tangent)."""
    from . import draft_walls

    at = [_face_at(shape, p) for p in points]
    names = []
    for name in at:
        if name not in names:
            names.append(name)
    own = draft_walls.engine_names(shape, names, _unit(pull))
    if not own:
        return (yield from _occ_draft.pieces(shape, names, hinge, pull, angle))
    own_points = [p for p, name in zip(points, at) if name in own]
    native_points = [p for p, name in zip(points, at) if name not in own]
    if native_points:
        there = _faces_at(shape, native_points)
        shape = yield from _occ_draft.pieces(shape, there, hinge, pull, angle)
        yield
    made = yield from _walls.pieces(shape, _faces_at(shape, own_points), hinge, pull, angle)
    return _closed_checked(made)


@in_pieces
def _walls(shape, names, hinge, pull, angle):
    """draft_walls' draft of the faces `names`; where that is not fitted to the part as a whole (a
    neighbour covers only a piece of a wall's height), slab by slab: there each wall runs from one
    cut to the other. The second tries let a wall go on past its end along its own curve (two round
    walls that cross), the first one along its tangent, as always.
    The order of the tries stays as it is from 0.1.0-beta.7.1 on: another one gives the same draft
    other faces, and later steps have to find the ones they hold on to again. From 0.1.0-beta.7.2 on a
    free-form wall with holes, notches, ribs or steps in it is first tried as the whole band it was cut
    out of: the slabs took up to a minute for it and left a collar round its holes."""
    from . import draft_walls

    plain = draft_walls.draft.pieces
    bent = functools.partial(plain, bent=True)
    of = (shape, names, hinge, pull, angle)
    close, holed = [], draft_walls.broken(*of)
    if holed:  # (whole bands first, the holes and ribs in them afterwards)
        why = draft_walls.torn(shape, holed, names)
        if why:
            raise Unfit(why)
        stands = None
        for make in (plain, bent):
            try:
                return (yield from make(*of, whole=True))
            except Unfit as exc:
                if exc.nearly is not None:
                    if exc.off < 1e-9:
                        return exc.nearly
                    close.append(exc)
                stands = exc if exc.stands else None
            except Exception:
                stands = None
        if stands is not None:
            raise stands  # (no other way ever moved such a wall)
    try:
        return (yield from plain(*of))
    except Unfit as exc:
        first = exc
    # (of the made-up parts the first try leaves, slabs with bent walls make most, with the fewest
    # faces)
    try:
        for make in (bent, plain):
            try:
                return (yield from _sliced.pieces(*of, make=make))
            except Uncut:
                return (yield from bent(*of))
            except Exception:
                continue
    except Exception:
        pass
    if first.nearly is not None:
        close.append(first)
    if close:
        return min(close, key=lambda exc: exc.off).nearly
    raise first


@in_pieces
def _occ_draft(shape, names, hinge, pull, angle):
    """FreeCAD's own Draft of the faces `names` of `shape`, run in a hidden throw-away
    document. Where it cannot (a corner of the faces must leave the edge of another face: the
    module's notes) the part is drafted slab by slab (_sliced), and where a face next to them needs
    other edges, put together anew (_anew). When that fails too, the first refusal is raised (its
    words are the ones the steepest-angle search knows)."""
    try:
        return _occ_direct(shape, names, hinge, pull, angle)
    except DraftError as exc:
        first = exc
    yield
    for other in (_sliced, _anew):
        try:
            return (yield from other.pieces(shape, names, hinge, pull, angle))
        except Exception:
            continue
    if str(first) == friendly(""):
        rim = _rim_of(shape, names, pull)
        if rim is not None:
            raise DraftError(_rim_words(rim))
    raise first


@in_pieces
def _anew(shape, names, hinge, pull, angle):
    """The faces `names` and those that go on smoothly from them (OpenCASCADE drafts these too), with the
    edges next to them made anew: by draft_cells, else by draft_walls when both of its ways give the
    same solid, no face vanishes and none is new (either way alone can be wrong without a word,
    2026-12-30)."""
    from . import draft_cells, draft_walls

    every = list(names) + [n for n in tangent_faces(shape, names) if n not in names]
    of = (shape, every, hinge, pull, angle)
    made = yield from draft_cells.draft.pieces(*of)
    if made is not None:
        return _closed_checked(made)
    if not all(draft_walls.is_wall(shape.getElement(name), _unit(pull)) for name in every):
        raise DraftError(friendly(""))
    one = yield from draft_walls.draft.pieces(*of)
    yield
    other = yield from draft_walls.draft.pieces(*of, bent=True)
    yield
    apart = one.cut(other).Volume + other.cut(one).Volume
    moved = abs(one.Volume - _volume(shape))
    if apart > 1e-3 * max(1.0, moved) or draft_cells.vanished(shape, one, every):
        raise DraftError(friendly(""))
    if draft_cells.ledge(shape, one, every) is not None:
        raise DraftError(friendly(""))
    return _closed_checked(one)


# A drafted wall that ends at a chamfer or a round (a hole's chamfered rim) and is drafted so far
# that it runs past it: the rim would have to be swallowed or rebuilt around the new wall, which
# OpenCASCADE's draft cannot do; slab by slab it left a lip (_slices_meet). Fusion probably
# swallows the rim (not measured): cutting the region the wall sweeps did that for a round hole
# (the frustum, exact), but draft_walls' and the slabs' corner rules both gave the lip, and a
# general rule for where the swept region must stop (a blind hole's floor, a boss's top) is not
# built: refused, saying why (a smaller angle fits, so it is a limit).
def _rim_words(face):
    return tr(
        "The faces cannot be tilted this far: {face} would run past the chamfered or rounded rim at "
        "its end, which cannot be rebuilt around the drafted face. Try a smaller angle, or draft "
        "the face before chamfering or rounding its rim.",
        face=face,
    )


def _edge_faces(shape, edge):
    """The faces of `shape` that have `edge`: those whose box holds its middle, looked through
    (the boxes are kept per shape: shape_checks.face_boxes). shape.ancestorsOfType took ~9 ms
    an edge on a part of 180 faces, 0.15 s for each angle the limit search tried past the
    limit."""
    import FreeCAD as App

    from . import shape_checks

    middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    found = []
    for face, box in shape_checks.face_boxes(shape):
        if not box.isInside(middle):
            grown = App.BoundBox(box)  # (a copy: the kept boxes are shared)
            grown.enlarge(1e-6)
            if not grown.isInside(middle):
                continue
        if any(e.isSame(edge) for e in face.Edges):
            found.append(face)
    return found


def _rim_of(shape, names, pull, tol=1e-7):
    """The name of a face of `names` with an edge across the pull that borders a face which is
    neither drafted with it nor flat across the pull (a chamfer or round at its end), or None.
    The same for every angle: kept for the last shapes asked (the limit search asks at each
    angle it tries past the limit; ~20 ms on a part of 180 faces)."""
    pull = _unit(pull)
    try:
        key = (shape_key(shape), tuple(names), _vec_key(pull))
    except Exception:
        key = None
    for k, kept, answer in _RIMS:
        if k == key and kept.isSame(shape):
            return answer
    answer = _find_rim(shape, names, pull, tol)
    if key is not None:
        _RIMS.append((key, shape, answer))
        del _RIMS[:-4]
    return answer


_RIMS = []  # [(key, shape, the rim face's name or None)], newest last


def _find_rim(shape, names, pull, tol):
    faces = []
    for name in names:
        try:
            faces.append((name, shape.getElement(name)))
        except Exception:
            return None
    for name, face in faces:
        for edge in face.Edges:
            try:
                heights = [v.Point.dot(pull) for v in edge.Vertexes]
                middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
                heights.append(middle.dot(pull))
                if max(heights) - min(heights) > tol * max(1.0, abs(heights[0])):
                    continue
                for other in _edge_faces(shape, edge):
                    if other.isSame(face) or any(other.isSame(f) for _n, f in faces):
                        continue
                    surface = other.Surface
                    if surface.TypeId != "Part::GeomPlane":
                        return name
                    if abs(_unit(surface.Axis).dot(pull)) < PARALLEL:
                        return name
            except Exception:
                continue
    return None


def _occ_direct(shape, names, hinge, pull, angle, keep=True):
    """OpenCASCADE's draft of the whole of `shape` (FreeCAD's own Draft in the throw-away
    document), or DraftError. Results and refusals are kept for the last few shapes (`keep`):
    the trial of _native_breaks is the first try of the DraftFeature that follows it."""
    key = None
    if keep:
        try:
            key = _direct_key(shape, names, hinge, pull, angle)
        except Exception:
            key = None
    if key is not None:
        for k, kept, result in _DIRECT:
            if k == key and kept.isSame(shape):
                if isinstance(result, DraftError):
                    raise DraftError(str(result))
                return result
    try:
        result = _occ_build(shape, names, hinge, pull, angle)
    except DraftError as exc:
        if key is not None:
            _DIRECT.append((key, shape, DraftError(str(exc))))
            del _DIRECT[:-8]
        raise
    if key is not None:
        _DIRECT.append((key, shape, result))
        del _DIRECT[:-8]
    return result


_DIRECT = []  # [(key, shape, result or DraftError)], newest last


def _direct_key(shape, names, hinge, pull, angle):
    return (
        shape_key(shape),
        tuple(names),
        _vec_key(hinge[0]),
        _vec_key(_unit(hinge[1])),
        _vec_key(_unit(pull)),
        round(float(angle), 9),
    )


def slice_levels(heights, low, high, tol=1e-7):
    """The heights (along the pull direction) to cut the part at for _sliced: each height of
    a corner of the drafted faces once (closer than `tol` are one), in order, only those inside
    the part (strictly between its lowest `low` and highest `high` points: a cut at its very
    bottom or top cuts nothing)."""
    levels = []
    for h in sorted(float(x) for x in heights):
        scale = tol * max(1.0, abs(h))
        if levels and abs(h - levels[-1]) <= scale:
            continue
        levels.append(h)
    bottom = low + tol * max(1.0, abs(low))
    top = high - tol * max(1.0, abs(high))
    return [h for h in levels if bottom < h < top]


MAX_SLICES = 64  # more cuts than this: the slab-by-slab draft is not tried (too slow)


@in_pieces
def _sliced(shape, names, hinge, pull, angle, make=None):
    """The faces `names` of `shape` drafted slab by slab, where OpenCASCADE's draft of the whole
    part cannot move a corner off another face's edge. The part is cut across the pull
    direction at the height of every corner of the faces; inside a slab no corner of the faces
    is left between its two cuts, so each slab holding pieces of the faces is drafted by
    OpenCASCADE (about the same hinge, by the same angle), and the slabs are joined again.
    The cut faces lie across the pull and are not drafted: two neighbouring slabs meet in the
    same outline, drafted alike from both sides, so the joined slabs are the part drafted as a
    whole, with the edges the corners need (the join makes them).
    `make`: another draft than OpenCASCADE's for each slab, in pieces (piecewise)."""
    import Part

    pull = _unit(pull)
    names = list(names)
    if make is None:
        # OpenCASCADE drafts the faces that go on smoothly from these too. In a slab a bore can part
        # such a face, and the piece behind it is not reached any more: it stayed upright, with a
        # ledge (a wall round the corner from the picked one, 2026-12-30). So they are named.
        names += [name for name in tangent_faces(shape, names) if name not in names]
    faces = [shape.getElement(name) for name in names]
    heights = [v.Point.dot(pull) for face in faces for v in face.Vertexes]
    part = [v.Point.dot(pull) for v in shape.Vertexes]
    if not heights or not part:
        raise Uncut("Nothing to cut the part at.")  # no-tr
    levels = slice_levels(heights, min(part), max(part))
    if not levels or len(levels) > MAX_SLICES:
        raise Uncut("Nothing to cut the part at.")  # no-tr
    if not _slices_meet(shape, faces, pull, levels, need=make is None):
        raise DraftError("Slab by slab does not help here.")  # no-tr
    tools = [_big_plane(pull * h, pull, shape) for h in levels]
    split, _map = shape.generalFuse(tools)
    slabs = []
    for solid in split.Solids:
        yield
        if solid.Volume <= 1e-12:
            continue
        try:
            # the cut and the face it lies on as one face again (the base's top under a
            # prism): a corner shared by four faces would stop OpenCASCADE again
            refined = merge_faces.refined(solid)
            if refined.isValid() and len(refined.Solids) == 1:
                solid = refined.Solids[0]
        except Exception:
            pass
        slabs.append(solid)
    if len(slabs) < 2:
        raise Uncut("Nothing to cut the part at.")  # no-tr
    done = []
    for slab in slabs:
        yield
        found = _pieces(slab, faces)
        if not found:
            done.append(slab)
            continue
        slab_names = [
            "Face%d" % i
            for i, face in enumerate(slab.Faces, start=1)
            if any(face.isSame(piece) for piece in found)
        ]
        if make is not None:
            done.append((yield from make(slab, slab_names, hinge, pull, angle)))
        else:
            done.append(_occ_direct(slab, slab_names, hinge, pull, angle, keep=False))
    yield
    joined = _together(done, only_met=True)
    yield
    try:
        refined = merge_faces.refined(joined)  # each drafted face in one piece again
        if refined.isValid():
            joined = refined
    except Exception:
        pass
    solids = [s for s in joined.Solids if s.Volume > 1e-9]
    if not solids or len(solids) != len(shape.Solids):
        raise DraftError(tr("This draft would cut the part into pieces. Try a smaller angle."))
    out = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    if not out.isValid():
        raise DraftError(friendly(""))
    if make is not None and not _holds(out, done):
        raise DraftError("A slab was lost while the slabs were joined.")  # no-tr
    return _closed_checked(out)  # (pieces ending at a point, joined through it)


def _together(parts, only_met=False):
    """The `parts` of a solid as one again. They only touch, or share what two walls have both grown into: together they
    hold as much as each for itself, or less, never more.
    Two of one round wall can lie on the same surface a full turn apart, where OpenCASCADE's join loses a piece
    (half a rod joined to its other half: a third of the rod; a slot whose walls meet: all they share, 2026-12-30). So when
    the join holds less, copies are joined too, each with a surface of its own, and taken when they hold more. Only
    then, so that every other join gives the faces it always gave.
    `only_met`: refused where the parts share nothing and the join lost some all the same. draft_cells makes such a
    draft with its cones in one piece; here they would stay in two, and later steps would find other faces."""
    if len(parts) == 1:
        return parts[0]
    joined = parts[0].fuse(parts[1:])
    whole = sum(part.Volume for part in parts)
    if joined.Volume < whole * (1 - 1e-6):
        copies = [part.copy() for part in parts]
        again = copies[0].fuse(copies[1:])
        if joined.Volume + 1e-6 * whole < again.Volume <= whole * (1 + 1e-6):
            if only_met and again.Volume > whole * (1 - 1e-6):
                raise DraftError("A slab was lost while the slabs were joined.")  # no-tr
            return again
    return joined


def _holds(out, parts):
    """True when each of `parts` (one can be in several pieces) is in `out`: a point well inside each is."""
    from . import draft_walls

    points = [draft_walls.piece_point(solid) for part in parts for solid in part.Solids]
    return all(out.isInside(point, 1e-6, True) for point in points)


def _slices_meet(shape, faces, pull, levels, tol=1e-7, need=True):
    """True when drafting `faces` slab by slab (_sliced) gives the part drafted as a whole and
    can do what OpenCASCADE's draft of the whole part could not.

    Right: an edge of a drafted face that lies at a cut (across the pull, at one of `levels`)
    must meet only a flat face across the pull there (the base's top under a prism's foot: the
    foot then moves over it) or another drafted face. Where it meets anything else (a hole's
    wall under its chamfered rim, a wall under a rounded top edge), the slab beyond the cut is
    not drafted and would keep its old outline there: the joined slabs got a lip, a ledge
    undercutting the drafted wall (12 holes drafted 5 deg past their rims' chamfers,
    2026-12-17).
    Of use: some drafted face must stand on such a flat face (the face lies on the other side of
    the cut, its outside toward the drafted face: the base's top under the prism), so that the
    cut parts them. Where the flat face is the drafted faces' own slab's (a block's top at the
    walls' top edges, bosses standing higher), the slab is drafted as the part was, refused the
    same way: 5 s of cutting and joining a part of 180 faces for every angle the limit search
    tried past the limit. (Not asked without `need`: draft_walls gains by every cut.)"""

    def at_level(h):
        return any(abs(h - level) <= tol * max(1.0, abs(h)) for level in levels)

    helps = False
    for face in faces:
        for edge in face.Edges:
            try:
                ends = [v.Point.dot(pull) for v in edge.Vertexes]
                middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
                heights = ends + [middle.dot(pull)]
            except Exception:
                continue
            if max(heights) - min(heights) > tol * max(1.0, abs(heights[0])):
                continue  # (along or slanting across the pull: no cut runs along it)
            if not at_level(heights[0]):
                continue
            try:
                others = _edge_faces(shape, edge)
            except Exception:
                return False
            try:
                side = face.CenterOfMass.dot(pull) - heights[0]  # the face above (+) or below
            except Exception:
                return False
            for other in others:
                if other.isSame(face) or any(other.isSame(f) for f in faces):
                    continue
                try:
                    surface = other.Surface
                    flat = surface.TypeId == "Part::GeomPlane"
                    u, v = surface.parameter(middle)  # (not the face's centre: costly on a big top)
                    outside = _unit(other.normalAt(u, v)).dot(pull)
                except Exception:
                    return False
                if not (flat and abs(outside) >= PARALLEL):
                    return False
                if outside * side > 0:
                    helps = True  # the drafted face stands on it (its outside faces the face)
    return helps or not need


def _occ_build(shape, names, hinge, pull, angle):
    """FreeCAD's own Draft run on `shape` in a hidden throw-away document."""
    import FreeCAD as App

    doc = _scratch_document()
    try:
        holder = doc.addObject("Part::Feature", "Solid")
        _unseen(holder)
        holder.Shape = _unplaced(shape)
        body = doc.addObject("PartDesign::Body", "Body")
        _unseen(body)
        base = body.newObject("PartDesign::FeatureBase", "Base")
        _unseen(base)
        base.BaseFeature = holder
        origin, normal = hinge
        plane = body.newObject("PartDesign::Plane", "Hinge")
        plane.MapMode = "Deactivated"
        plane.Placement = App.Placement(origin, App.Rotation(App.Vector(0, 0, 1), _unit(normal)))
        line = body.newObject("PartDesign::Line", "Pull")
        line.MapMode = "Deactivated"
        line.Placement = App.Placement(origin, App.Rotation(App.Vector(0, 0, 1), _unit(pull)))
        draft = body.newObject("PartDesign::Draft", "Draft")
        _unseen(draft)
        draft.Base = (base, names)
        draft.NeutralPlane = (plane, [""])
        draft.PullDirection = (line, [""])
        draft.Angle = float(angle)
        draft.Reversed = False
        draft.Refine = False
        for obj in (base, plane, line, draft):
            obj.recompute()
        state = list(draft.State)
        out = draft.Shape  # a shape of its own: it outlives the scratch objects (no copy)
        status = draft.getStatusString() if ("Invalid" in state or "Error" in state) else ""
    finally:
        _release_scratch(doc)
    if status or out.isNull() or not out.Solids or not out.isValid() or blown(out, shape):
        raise DraftError(refusal(status, shape, names, pull, angle))
    # The same volume: the faces were left as they were (FreeCAD skips a face it cannot tilt)
    # or they turn about their middle (a fixed plane across them: as much goes as comes).
    # Only the first is a refusal: compare the faces.
    change = abs(out.Volume - _volume(shape))
    if change < 1e-9 and undrafted(shape, out, names):
        raise DraftError(
            tr("The faces could not be tilted with this plane and angle. Try another angle or "
            "pick other faces.")
        )
    words = runaway(shape, out, names, hinge, pull, angle, change)
    if words:
        raise DraftError(words)
    if crosses(out, pull, angle):  # (after runaway: faces turned far cross too, and it says why)
        raise DraftError(friendly(""))  # (the other ways join what meets)
    return _closed_checked(out)  # (an hourglass is valid for OpenCASCADE)


def runaway(shape, out, names, hinge, pull, angle, change=None):
    """Why `out`, OpenCASCADE's draft of the faces `names` of `shape`, is no draft, or None.
    A face lying far off the pull turned far (a fixed plane the faces do not cross): where
    OpenCASCADE builds it anyway, the turned face meets its neighbours far away and the part
    grows out of all proportion to the turn (Luca's triangular prism, YZ as the fixed plane,
    its front and right sides at 1 deg: a wedge many times the part; a hexagonal prism's two
    sides: 50 times it). Nothing is measured for faces that run along the pull."""
    try:
        worst = _far_turn(shape, names, pull, angle)
        if worst is None:
            return None
        if change is None:
            change = abs(out.Volume - _volume(shape))
        if change > RUNAWAY * _reach(shape, names, hinge, pull, angle):
            return _turn_words(worst)
    except Exception:
        return None
    return None


def _unplaced(shape):
    """`shape` with its Placement built into its geometry (same faces, same order). A body's
    solid made from a YZ or XZ sketch carries a turned Placement; given to the scratch
    Part::Feature, the Placement went to the feature and the PartDesign Draft worked on the
    shape without it: the hinge and pull (body coordinates) met the faces in the wrong frame,
    so the trial drafts of the limit search tilted the wrong way and the dialog held angles at
    a false limit (review finding DRAFT-1-F6). Kept for the last few shapes."""
    try:
        if shape.Placement.isIdentity():
            return shape
    except Exception:
        return shape
    key = shape_key(shape)
    for k, kept, baked in _UNPLACED:
        if k == key and kept.isSame(shape):
            return baked
    import FreeCAD as App

    matrix = shape.Placement.toMatrix()
    baked = shape.copy()
    baked.Placement = App.Placement()
    baked = baked.transformed(matrix, True)
    _UNPLACED.append((key, shape, baked))
    del _UNPLACED[:-4]
    return baked


_UNPLACED = []  # [(shape key, shape, the same shape without a Placement)], newest last


def _unseen(obj):
    """A scratch object is never drawn: in the GUI its view provider would tessellate every
    shape it gets (the part, again and again during a limit search)."""
    try:
        view = getattr(obj, "ViewObject", None)
        if view is not None:
            view.Visibility = False
        obj.Visibility = False
    except Exception:
        pass


_VOLUMES = []  # [(shape key, shape, volume)], newest last


def _volume(shape):
    """shape.Volume, kept for the last few shapes (the part before the draft: every trial of
    a limit search compares with it)."""
    key = shape_key(shape)
    for k, kept, volume in _VOLUMES:
        if k == key and kept.isSame(shape):
            return volume
    volume = shape.Volume
    _VOLUMES.append((key, shape, volume))
    del _VOLUMES[:-4]
    return volume


def forget():
    """Let go of every shape the caches above keep (and draft_walls'): they only make a
    repeat faster. Called when a Draft dialog closes and when a design closes: a symmetric
    draft dragged over 40 angles of a 150-face block left 56 MB behind for the session."""
    _FACE_AT.clear()
    del _RESULTS[:]
    del _UNPLACED[:]
    del _VOLUMES[:]
    del _DIRECT[:]
    del _RISKY[:]
    del _CROSSED[:]
    del _CORNERS[:]
    del _RIMS[:]
    from . import draft_walls

    draft_walls.forget()


# The throw-away document is kept and reused. In the GUI, closing a document ends the undo
# step that is open (FreeCAD 1.1): a Draft preview inside a dialog cut the dialog's undo step
# in two, the rest of the preview went unrecorded and Ctrl+Z after OK left the drafted shape
# behind. It is closed later, when no undo step is open, nothing is selected and no dialog
# is open (closing a document also clears FreeCAD's selection).
_SCRATCH = {"name": None, "waiting": False}


def _same_units(scratch, design_name):
    """The throw-away document takes the design's units: FreeCAD writes a hidden document's
    units into the active design at every property change in it (report bug 2: an inch
    design went back to mm), so with the same units there is nothing to carry over."""
    import FreeCAD as App

    try:
        design = App.getDocument(design_name) if design_name else None
        if design is not None and design.Name != scratch.Name:
            from . import design_units

            design_units.same_units(scratch, design)
    except Exception:
        pass


def _scratch_document():
    import FreeCAD as App

    name = _SCRATCH["name"]
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    if name and name in App.listDocuments():
        doc = App.getDocument(name)
        _same_units(doc, active)
        return doc
    doc = App.newDocument("Fission180Scratch", "scratch", True, True)
    try:
        doc.UndoMode = 0
    except Exception:
        pass
    _same_units(doc, active)
    _SCRATCH["name"] = doc.Name
    _restore_active(active)
    return doc


def _release_scratch(doc):
    """Empty the throw-away document; close it now without a GUI, later with one."""
    import FreeCAD as App

    for _attempt in range(3):
        names = [o.Name for o in doc.Objects]
        if not names:
            break
        for name in reversed(names):
            try:
                if doc.getObject(name) is not None:
                    doc.removeObject(name)
            except Exception:
                pass
    if not App.GuiUp:
        _close_scratch()
        return
    if not _SCRATCH["waiting"]:
        _SCRATCH["waiting"] = True
        _close_later()


def _close_later(delay=1500):
    try:
        from PySide import QtCore

        QtCore.QTimer.singleShot(delay, _try_close)
    except Exception:
        _SCRATCH["waiting"] = False


def _try_close():
    import FreeCAD as App

    try:
        busy = App.getActiveTransaction() is not None or any(
            getattr(d, "Recomputing", False) for d in App.listDocuments().values()
        )
        if not busy:
            import FreeCADGui as Gui

            busy = bool(Gui.Control.activeDialog()) or bool(Gui.Selection.getCompleteSelection())
        if busy:
            _close_later(3000)
            return
        _SCRATCH["waiting"] = False
        _close_scratch()
    except Exception:
        _SCRATCH["waiting"] = False


def _close_scratch():
    import FreeCAD as App

    name = _SCRATCH["name"]
    _SCRATCH["name"] = None
    if not name or name not in App.listDocuments():
        return
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        App.closeDocument(name)
    except Exception:
        pass
    _restore_active(active)


def _restore_active(name):
    import FreeCAD as App

    if not name or name not in App.listDocuments():
        return
    try:
        if App.ActiveDocument is None or App.ActiveDocument.Name != name:
            App.setActiveDocument(name)
    except Exception:
        pass


class DraftFeature:
    """Fission 180's Draft (Two Side, Symmetric, Parting Line). Saved documents store
    "fission180.drafting.DraftFeature": keep the name and the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Draft"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin
        add("App::PropertyLinkSub", "Faces", "The faces drafted")
        if add("App::PropertyEnumeration", "DraftType", "Fixed Plane or Parting Line"):
            obj.DraftType = list(TYPE_LABELS.values())
        add(
            "App::PropertyLinkSubGlobal",
            "Plane",
            "Fixed Plane: the plane; Parting Line: the pull direction (a plane or flat face)",
        )
        add("App::PropertyLinkSubListGlobal", "PartingTool", "The parting line or plane")
        if add("App::PropertyEnumeration", "Sides", "Which sides are drafted"):
            obj.Sides = list(SIDE_LABELS.values())
        if add("App::PropertyAngle", "Angle", "Draft angle (the pull side)"):
            obj.Angle = 1.0
        if add("App::PropertyAngle", "Angle2", "Draft angle of the other side (Two Side)"):
            obj.Angle2 = 1.0
        add("App::PropertyBool", "Flip", "Pull the other way")
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane, like Fusion"):
        # no-tr: end
            obj.Refine = True
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
            obj.Fission180Type = KIND

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        from . import bodies, some_picks

        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise DraftError(tr("Draft needs a solid before it in the timeline."))
        try:
            link = obj.Faces
            gone = some_picks.lost_pick(obj, "Faces")
            if gone:
                raise DraftError(NO_LONGER % gone)
            names = [s.lstrip("?") for s in (link[1] if link else []) if s]
            _base, plane_ref, _names, options, _f = _read_own(obj, load_meta(obj))
            if plane_ref is None:
                raise DraftError(tr("Pick the pull direction (a plane or a flat face)."))
            spec = build_spec(plane_ref, options, obj)
            # not a copy: the same shape between rebuilds lets draft_walls reuse its work
            result = draft_shape(base.Shape, names, spec)
            if obj.Refine:
                try:
                    result = merge_faces.refined(result)
                except Exception:
                    pass
        except DraftError:
            bodies.pass_through(obj)
            raise
        except Exception as exc:
            bodies.pass_through(obj)
            raise DraftError(friendly(str(exc)))
        obj.Shape = result

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


TYPE_LABELS = {"fixed": tr("Fixed Plane"), "parting": tr("Parting Line")}
SIDE_LABELS = {"one": tr("One Side"), "two": tr("Two Side"), "symmetric": tr("Symmetric")}


def _attach_view_provider(obj):
    try:
        import FreeCAD as App

        if not App.GuiUp or obj.ViewObject is None:
            return
        from .draft_ui import ViewProviderDraft

        ViewProviderDraft(obj.ViewObject)
    except Exception:
        pass


def _link_ref(link):
    if not link or link[0] is None:
        return None
    subs = [s for s in (link[1] or []) if s]
    return (link[0], subs[0] if subs else "")


def _apply_own(feature, base, plane_ref, names, options, formula, formula2):
    from . import shelling, some_picks

    old = feature.Faces
    if not (old and old[0] is base and [s for s in old[1] if s] == names):
        feature.Faces = (base, names)
        some_picks.forget(feature)
    if feature.BaseFeature is not base:
        feature.BaseFeature = base
    obj, sub = plane_ref
    current = _link_ref(feature.Plane)
    if current is None or current[0] is not obj or current[1] != sub:
        feature.Plane = (obj, [sub] if sub else [""])
    refs = list(options.get("parting") or [])
    wanted = (
        [(o, [s] if s else [""]) for o, s in refs] if options.get("draft_type") == "parting" else []
    )
    have = [(o, list(s)) for o, s in (feature.PartingTool or [])]
    if [(o.Name, s) for o, s in have] != [(o.Name, s) for o, s in wanted]:
        feature.PartingTool = wanted
    _set(feature, "DraftType", TYPE_LABELS[options.get("draft_type", "fixed")])
    _set(feature, "Sides", SIDE_LABELS[options.get("sides", "one")])
    _set(feature, "Flip", bool(options.get("flip")))
    shelling._set_formula(feature, "Angle", formula or "")
    shelling._set_formula(feature, "Angle2", formula2 or "")
    _set(feature, "Angle", float(options.get("angle", 1.0)))
    _set(feature, "Angle2", float(options.get("angle2", options.get("angle", 1.0))))
    if not feature.Refine:
        feature.Refine = True
    _save_meta(feature, _meta(options, formula, formula2))


def _read_own(feature, meta):
    from . import shelling

    link = feature.Faces
    base = feature.BaseFeature or (link[0] if link else None)
    names = [s.lstrip("?") for s in (link[1] if link else []) if s]
    plane_ref = _link_ref(feature.Plane)
    labels = {v: k for k, v in TYPE_LABELS.items()}
    sides = {v: k for k, v in SIDE_LABELS.items()}
    options = default_options()
    options.update(
        {
            "angle": feature.Angle.Value,
            "angle2": feature.Angle2.Value,
            "flip": bool(feature.Flip),
            "tangent": bool(meta.get("tangent", True)),
            "draft_type": labels.get(feature.DraftType, "fixed"),
            "sides": sides.get(feature.Sides, "one"),
            "parting": [
                (o, (list(s) or [""])[0]) for o, s in (feature.PartingTool or []) if o is not None
            ],
            "parting_mode": meta.get("parting_mode", "fix"),
            "angle_mode": meta.get("angle_mode", "absolute"),
            "formula2": shelling.formula_of(feature, "Angle2"),
        }
    )
    return base, plane_ref, names, options, shelling.formula_of(feature, "Angle")
