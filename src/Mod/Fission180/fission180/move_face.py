# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Move/Copy with Move Object "Faces": the document side, no Qt. The Move dialog
(move_ui.py) and the golden-model builder both call build().

Fusion moves the picked faces and heals the part around them (a direct edit recorded as a
Move step). Fission 180 does the same in two ways:
  * the faces close up into a feature (every face of a hole, a pocket or a boss: the same
    test as Pattern Type Faces, pattern.face_tool): that feature is taken out of the part
    (a hole filled, a boss cut away) and put back where the move takes it;
  * flat faces: each face's plane is moved (turned) and the faces around it are extended or
    trimmed to meet it (Replace Face's healing, replace_face.replace). A flat face moved
    within its own plane does not change the part, as in Fusion.
Other faces (a fillet's round alone, a free-form face) are refused with the reason.

Options are move.py's (move_type, dx/dy/dz, rx/ry/rz, pivot, axis, points...) plus
  faces       (feature, ["FaceN", ...]): the faces, on the body's current end
  more_faces  [(feature, ["FaceN", ...]), ...]: faces of other bodies moved with them: each body
              gets a Move step, kept together by MoveId as a Move of several bodies is (build_all)
The step: "Move" in the timeline (Fission180Type "MoveFace", MoveFaceFeature), at the history
marker of the faces' body; the movement is stored as a placement in design coordinates,
like Fusion's Move feature. A value typed as a parameter or formula follows it, as for a
Move of bodies (move.FORMULA_PROPS, move.follow_formulas).
"""

import FreeCAD as App

from . import bodies, merge_faces, move, stood
from .i18n import tjoin, tr

TYPE = "PartDesign::FeaturePython"
FISSION180_TYPE = "MoveFace"
META = "Fission180Move"
TOL = 1e-7


class MoveFaceError(move.MoveError):
    """The faces cannot be moved as asked; the message says why and what to try."""


def is_move_face(obj):
    return bodies.kind(obj) == FISSION180_TYPE


# -- geometry ----------------------------------------------------------------------------------
def _inner_point(face):
    from . import drafting

    return drafting._inner_point(face)


def _face_at(shape, point):
    import Part

    probe = Part.Vertex(point)
    for face in shape.Faces:
        try:
            if face.distToShape(probe)[0] < 1e-6:
                return face
        except Exception:
            continue
    return None


def _still_there(shape, face, point):
    """Flat face `face` as `shape` has it after the moves of the faces before it. Not only by its
    inner point: that may lie on the border of a face that was moved there, which was then moved
    a second time in its place."""
    current = _face_at(shape, point)
    if current is not None and current.Surface.TypeId == "Part::GeomPlane":
        if _same_plane(current, face):
            return current
    for other in shape.Faces:
        if other.Surface.TypeId == "Part::GeomPlane" and _same_plane(other, face):
            if other.common(face).Area > 1e-6:
                return other
    return None


def _same_plane(a, b, tol=1e-7):
    na = a.Surface.Axis
    nb = b.Surface.Axis
    if abs(abs(na.dot(nb)) - 1.0) > 1e-9:
        return False
    return abs((b.Surface.Position - a.Surface.Position).dot(na)) < tol


def _moved(shape, place):
    out = shape.copy()
    out.transformShape(place.toMatrix(), True)
    return out


def _still_joined(solid, moved, faces, place):
    """A hole moved along its way, or tilted, still opens where it did, and a boss still stands
    on the part: the walls go on until they meet the part's faces again, as Fusion trims them.
    The feature's own piece was moved alone: a through hole moved 5 mm up left 5 mm of material
    in its lower end, a boss moved up hung in the air."""
    try:
        for cap in solid.Faces:
            if cap.Surface.TypeId != "Part::GeomPlane":
                continue
            point = _inner_point(cap)
            if any(f.isInside(point, 1e-6, True) for f in faces):
                continue  # a picked face (a floor, a boss's top): no opening
            u, v = cap.Surface.parameter(point)
            out = cap.normalAt(u, v)
            level = out.dot(point)
            there = _moved(cap, place)
            low = min(out.dot(p) for p in there.tessellate(0.1)[0])
            way = place.Rotation.multVec(out)
            if low > level - 1e-7 or way.dot(out) < 0.1:
                continue  # it still reaches the face it meets
            length = (level - low) / way.dot(out)
            moved = moved.fuse(there.extrude(way * (length * 1.01 + 0.01)))
            moved = merge_faces.refined(moved)  # (its walls in one piece)
    except Exception:
        pass
    return moved


def _one_solid(base, result, what, refine=True):
    """`what` moved: "hole", "boss" or "faces"."""
    solids = bodies.solids_of(result)
    if not solids:
        raise MoveFaceError(tr("Moving the faces there would remove the whole body."))
    if len(solids) > max(1, len(bodies.solids_of(base))):
        if what == "hole":
            raise MoveFaceError(tr("Moving the hole there would leave the part in pieces. Move it less far."))
        if what == "boss":
            raise MoveFaceError(tr("Moving the boss there would leave the part in pieces. Move it less far."))
        raise MoveFaceError(tr("Moving the faces there would leave the part in pieces. Move it less far."))
    out = bodies.as_result(solids, refine=refine)
    if not out.isValid():
        raise MoveFaceError(tr("Moving the faces gave an invalid solid. Try another move."))
    return out


def _on_planes(shape, faces):
    """The same solid with its flat walls on real planes (flat_faces.as_planes): the sides of a tapered extrude are
    B-spline surfaces, which were refused as "not flat"."""
    from . import flat_faces

    if len(shape.Solids) != 1:
        return shape, faces
    at = [next((i for i, f in enumerate(shape.Faces) if f.isSame(face)), None) for face in faces]
    solid = flat_faces.as_planes(shape.Solids[0])
    if None in at or solid is None or len(solid.Faces) != len(shape.Faces):
        return shape, faces
    return solid, [solid.Faces[i] for i in at]


def move_faces(shape, faces, place, report=None):
    """`shape` (design coordinates) with `faces` (faces of it) moved by `place`. Raises
    MoveFaceError with the reason. `report`, a list, gets a note when a step stays beside a
    face (its neighbours could not be extended)."""
    from . import pattern, replace_face
    from .pattern_core import PatternError

    if not faces:
        raise MoveFaceError(tr("Select the faces to move."))
    if move.is_identity(place):
        return shape.copy()
    if not shape.Solids:
        return _move_open(shape, faces, place)  # a surface body (surface-4)
    try:
        solid, how = pattern.face_tool(shape, faces)
    except PatternError:
        solid = None
    except Exception:
        solid = None
    if solid is not None:
        moved = _moved(solid, place)
        moved = _still_joined(solid, moved, faces, place)
        try:
            if how == "cut":  # a hole or a pocket: filled where it was, cut where it goes
                result = shape.fuse(solid).cut(moved)
                what = "hole"
            else:  # a boss: cut away where it was, joined where it goes
                result = shape.cut(solid).fuse(moved)
                what = "boss"
        except Exception as exc:
            raise MoveFaceError(tr("The kernel could not move the faces there: {error}", error=exc))
        return _one_solid(shape, result, what)
    shape, faces = _on_planes(shape, faces)
    flat = [f for f in faces if f.Surface.TypeId == "Part::GeomPlane"]
    if len(flat) != len(faces):
        raise MoveFaceError(
            tr("Only flat faces, or every face of a hole, a pocket or a boss, can be moved. Pick "
            "all the faces of the feature, or flat faces.")
        )
    points = [_inner_point(f) for f in faces]
    result = shape
    for face, point in zip(faces, points):
        if _same_plane(face, _moved(face, place)):
            continue  # moved within its own plane: nothing changes (Fusion)
        current = _still_there(result, face, point)
        if current is None:
            continue  # an earlier face's move took this one in
        target = _moved(current, place)
        try:
            result = replace_face.replace(result, [current], target, refine=True, report=report)
        except replace_face.ReplaceFaceError as exc:
            raise MoveFaceError(str(exc))
    # (replace() merged the faces; merging again left the slanted end of a hole's wall broken)
    return _one_solid(shape, result, "faces", refine=False)


def _move_open(shape, faces, place):
    """Move Object Faces on a surface body (SURFACE > MODIFY > Move/Copy, surface-4): each flat
    face is replaced by itself moved (Replace Face on a surface body: the faces round it are
    carried on or cut back to its new plane)."""
    from . import replace_face

    if any(f.Surface.TypeId != "Part::GeomPlane" for f in faces):
        raise MoveFaceError(
            tr("On a surface body only flat faces can be moved this way. Move the whole body "
            "(Move Object Bodies), or push a curved face with Press Pull.")
        )
    points = [_inner_point(f) for f in faces]
    result = shape
    for point in points:
        current = _face_at(result, point)
        if current is None:
            continue  # an earlier face's move took this one in
        target = _moved(current, place)
        if _same_plane(current, target):
            continue  # moved within its own plane: nothing changes (Fusion)
        try:
            result = replace_face.replace(result, [current], target, refine=False)
        except replace_face.ReplaceFaceError as exc:
            raise MoveFaceError(str(exc))
    return result


# -- the step ----------------------------------------------------------------------------------
class MoveFaceFeature:
    """The Move step of faces. Saved as "fission180.move_face.MoveFaceFeature"."""

    MOVES_IN_DESIGN = True  # (stood.py)

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Move", doc)
                return True
            return False

        # no-tr: begin (what FreeCAD keeps with the property)
        add("App::PropertyLinkSub", "Faces", "The faces moved")
        add("App::PropertyPlacement", "Movement", "The movement, in design coordinates")
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane"):
        # no-tr: end
            obj.Refine = True
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)
            raise

    def _build(self, obj):
        from . import curves

        move.follow_formulas(obj)  # a value that follows a parameter: the movement again
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Faces:
            raise MoveFaceError(tr("There is no solid or surface before this step."))
        try:
            curves.refind(obj, ("Faces",))
        except Exception:
            pass
        link = obj.Faces
        if not link or not link[1]:
            raise MoveFaceError(tr("Select the faces to move."))
        source, names = link[0], list(link[1])  # ("?Face3": lost; not any face of that number)
        body = bodies.body_of(obj)
        shape = bodies.global_shape(base)
        faces = []
        for name in names:
            try:
                # Faces of the shape itself (not copies): the feature test walks its edges.
                if source is base:
                    faces.append(shape.getElement(name))
                else:
                    faces.append(_matching_face(shape, _global_face(source, name)))
            except Exception:
                raise MoveFaceError(
                    tr("The face {face} no longer exists (an earlier step changed the part). Edit "
                    "the Move and pick the faces again.", face=name.lstrip("?"))
                )
        notes = []
        result = move_faces(shape, faces, stood.as_meant(obj.Movement), notes)
        self.note = tjoin(" ", notes)  # shown by the dialog
        obj.Shape = bodies.to_local(result, body)
        try:
            curves.remember(obj, ("Faces",))
        except Exception:
            pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _matching_face(shape, face):
    """The face of `shape` at the place of `face` (a face picked on another step)."""
    point = _inner_point(face)
    found = _face_at(shape, point)
    if found is None or found.Surface.TypeId != face.Surface.TypeId:
        raise MoveFaceError(tr("A picked face is not on the part before this step."))
    return found


def _global_face(obj, name):
    face = obj.Shape.getElement(name).copy()
    body = bodies.body_of(obj)
    if body is not None:
        place = body.getGlobalPlacement()
        if not place.isIdentity():
            face.transformShape(place.toMatrix(), True)
    return face


def groups(options):
    """[(source, names)] of the picked faces, one per body."""
    found = [options.get("faces")] + list(options.get("more_faces") or [])
    return [(g[0], list(g[1])) for g in found if g and g[1]]


def with_groups(options, found):
    """Put the picked faces [(source, names)] into the options."""
    options["faces"] = found[0] if found else None
    options["more_faces"] = list(found[1:])
    return options


def steps_of(step):
    """Every step of a Move of faces (one per body), as they were made."""
    same = getattr(step, "MoveId", "")
    if not same:
        return [step]
    found = [
        o for o in step.Document.Objects if is_move_face(o) and getattr(o, "MoveId", "") == same
    ]
    return sorted(found, key=lambda o: o.ID) or [step]


def build_all(options, steps=None, name="Move"):
    """The steps of a Move of faces of one or more bodies: made, or `steps` brought up to date
    (a body added gets a step, one dropped loses its own). Returns them."""
    options = move.with_defaults(options)
    check(options)
    alive = [s for s in steps or [] if bodies.alive(s)]
    have = {bodies.body_of(s).Name: s for s in alive if bodies.body_of(s) is not None}
    result = []
    for source, names in groups(options):
        body = bodies.body_of(source)
        if body is None:
            raise MoveFaceError(tr("The faces must be faces of a body."))
        one = dict(options, faces=(source, names), more_faces=[])
        result.append(build(one, have.pop(body.Name, None), name))
    for step in have.values():
        remove(step)
    same = next((s.MoveId for s in result if getattr(s, "MoveId", "")), "")
    if len(result) > 1:
        same = same or move.new_id()
        for step in result:
            if "MoveId" not in step.PropertiesList:
                step.addProperty("App::PropertyString", "MoveId", "Move", "The Move it is part of", 4)
            if step.MoveId != same:
                step.MoveId = same
    return result


def read_all(feature):
    """(options, steps) of a Move of faces, whichever of its steps is given."""
    steps = steps_of(feature)
    options = read(feature)
    found = [read(step)["faces"] for step in steps]
    return with_groups(options, [g for g in found if g]), steps


def check(options):
    faces = options.get("faces")
    if not faces or not faces[1]:
        raise move.NeedsPick(tr("Select the faces to move."))
    move.transform(options)  # raises NeedsPick while an axis or a point is still missing


def build(options, feature=None, name="Move"):
    """Create the Move step of faces, or update `feature`. Returns it."""
    options = move.with_defaults(options)
    check(options)
    source, names = options["faces"]
    body = bodies.body_of(source)
    if body is None:
        raise MoveFaceError(tr("The faces must be faces of a body."))
    if feature is not None and bodies.alive(feature) and bodies.body_of(feature) is not body:
        bodies.remove_step(feature)
        feature = None
    if feature is None or not bodies.alive(feature):
        feature = bodies.insert_after_tip(body, TYPE, name)
        MoveFaceFeature(feature)
        _attach_view_provider(feature)
    old = feature.Faces
    if not (old and old[0] is source and list(old[1]) == list(names)):
        feature.Faces = (source, list(names))
    place = move.transform(options)
    if not feature.Movement.isSame(place, 1e-12):
        feature.Movement = place
    meta = move._meta(options)
    meta["move_object"] = "faces"
    bodies.save_meta(feature, META, meta)
    move._bind_formulas(feature, options)
    return feature


def read(feature):
    """The dialog options of a Move step of faces."""
    options = move._options_of(feature)  # (a value with a formula: as it gives it now)
    link = feature.Faces
    options["faces"] = (link[0], [n.lstrip("?") for n in link[1]]) if link else None
    options["move_object"] = "faces"
    return options


def remove(feature):
    bodies.remove_step(feature)


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass
