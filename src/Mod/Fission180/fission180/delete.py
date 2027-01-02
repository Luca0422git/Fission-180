# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Delete (Del) on what is selected: the document side, no Qt. delete_ui.py runs
it from the Del key, the ribbon and the marking menu.

What a selection means (Fusion):
  a body (browser)                     the body and everything in it
  a step: feature, sketch, plane...    that step; the steps after it keep working where they
                                       can (the body's history is re-linked around it, the
                                       Tip moves back, a sketch that sat on a face of it stays
                                       where it was); the ones that cannot are shown red or
                                       yellow in the timeline with the reason, never as
                                       errors in the Report view
  faces of a body (3D view)            a "Delete Face" step: the faces are removed and the
                                       faces around them grow to close the gap (OpenCASCADE
                                       defeaturing); refused with the reason when they cannot
  curves of a sketch (3D view)         those curves are deleted from the sketch

Steps that made bodies take them along: deleting a Split Body deletes the bodies it split
off, deleting a copy (Move/Copy with Create Copy) deletes the copy. A body that others were
copied or split from can be deleted: its copies keep their shape.

Everything is one undo step.
"""
import os

import FreeCAD as App

from . import transactions
from . import bodies
from . import failed_steps
from . import merge_faces
from . import parameters
from .i18n import known_text, tjoin, tr

TYPE = "PartDesign::FeaturePython"
FISSION180_TYPE = "DeleteFace"
WARNING = "Fission180Warning"
STEP_TYPES_NOT_DELETABLE = ("App::Origin", "App::Line", "App::Plane", "App::Point", "App::VarSet")


class DeleteError(ValueError):
    """Nothing can be deleted as asked; the message says why."""


# -- what the selection means --------------------------------------------------------------------
def plan(entries):
    """{"components": [...], "bodies": [...], "steps": [...], "faces": {feature: [FaceN]}, "curves": {sketch: [i]},
    "refused": "why"} for selection entries [(object, short element name)]."""
    from . import components

    found = {"components": [], "bodies": [], "steps": [], "faces": {}, "curves": {}, "refused": ""}
    whole = [o for o, short in entries if o is not None and not short and components.is_component(o)]
    for obj, short in entries:
        if obj is None or _goes_with(obj, whole):
            continue
        if obj in whole:
            if obj not in found["components"]:
                found["components"].append(obj)
            continue
        if obj.TypeId in STEP_TYPES_NOT_DELETABLE or getattr(obj, "Role", None):
            found["refused"] = tr("The origin and its planes and axes cannot be deleted.")
            continue
        if bodies.is_body(obj) and not short:
            if obj not in found["bodies"]:
                found["bodies"].append(obj)
            continue
        if obj.TypeId == "Sketcher::SketchObject" and short.startswith("Edge"):
            index = int(short[4:]) - 1
            found["curves"].setdefault(obj, [])
            if index not in found["curves"][obj]:
                found["curves"][obj].append(index)
            continue
        if obj.TypeId == "Sketcher::SketchObject" and short.startswith("InternalFace"):
            # a closed area clicked after Finish Sketch: it is made by the curves around it
            found["refused"] = (
                tr("A sketch area goes with the curves around it: edit the sketch to change it.")
            )
            continue
        if obj.TypeId == "Sketcher::SketchObject" and short:
            found["refused"] = tr("Points of a sketch are deleted with the sketch's curves.")
            continue
        if short.startswith("Face") and _plain_solid(obj):
            # A solid without history (a STEP file opened by FreeCAD, a converted mesh): it
            # becomes a body built on it when the faces go (run()).
            found["faces"].setdefault(obj, [])
            if short not in found["faces"][obj]:
                found["faces"][obj].append(short)
            continue
        if short.startswith("Face") and bodies.body_of(obj) is not None:
            body = bodies.body_of(obj)
            feature = body.Tip
            name = short if obj in (body, feature) else _same_face(obj, short, feature)
            if feature is None or not name:
                found["refused"] = tr("That face is not on the body as it is now.")
                continue
            found["faces"].setdefault(feature, [])
            if name not in found["faces"][feature]:
                found["faces"][feature].append(name)
            continue
        if short.startswith(("Edge", "Vertex")):
            found["refused"] = (
                tr("Edges and corners of a solid cannot be deleted. Select a face, a body, a "
                "sketch or a step.")
            )
            continue
        if not short and obj not in found["steps"]:
            found["steps"].append(obj)
    inside = {b.Name for b in found["bodies"]}
    found["steps"] = [s for s in found["steps"] if not _in_bodies(s, inside)]
    found["faces"] = {f: n for f, n in found["faces"].items() if not _in_bodies(f, inside)}
    return found


def _goes_with(obj, parts):
    """True for what is in one of the components `parts`: it goes with it."""
    from . import components

    at = components.container_of(bodies.body_of(obj) or obj) if parts else None
    while at is not None and at not in parts:
        at = components.container_of(at)
    return at is not None


def _plain_solid(obj):
    try:
        from . import direct

        return direct.is_adoptable(obj)
    except Exception:
        return False


def _same_face(obj, short, feature):
    """The name of face `short` of `obj` on `feature` (the body as it is now), or ''."""
    try:
        face = obj.Shape.getElement(short)
    except Exception:
        return ""
    point = face.CenterOfMass
    for i, other in enumerate(feature.Shape.Faces, start=1):
        if abs(other.Area - face.Area) > 1e-6 * max(1.0, face.Area):
            continue
        if other.distToShape(Part_vertex(point))[0] < 1e-6:
            return "Face%d" % i
    return ""


def Part_vertex(point):
    import Part

    return Part.Vertex(point)


def _in_bodies(obj, names):
    body = bodies.body_of(obj)
    return body is not None and body.Name in names


def is_empty(found):
    return not any(found.get(kind) for kind in ("components", "bodies", "steps", "faces", "curves"))


# -- the deleting ---------------------------------------------------------------------------------
def _objects_in(value):
    if value is None:
        return []
    if hasattr(value, "TypeId") and hasattr(value, "Name"):
        return [value]
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out += _objects_in(v)
        return out
    return []


def _warn_step(obj, text):
    bodies.add_prop(obj, "App::PropertyString", WARNING, "Base")
    setattr(obj, WARNING, text)


def _keep_attached(doc, gone):
    """Sketches and planes that sat on something deleted stay where they are (Fusion), with
    a warning in the timeline, instead of failing."""
    for obj in doc.Objects:
        if obj.Name in gone:
            continue
        support = getattr(obj, "AttachmentSupport", None)
        if not support or not any(o.Name in gone for o in _objects_in(support)):
            continue
        mode = getattr(obj, "MapMode", None)
        if mode and mode != "Deactivated":
            obj.MapMode = "Deactivated"  # keeps its current placement
        _warn_step(obj, tr("Lost the face or plane it was on (deleted); it stays where it was."))


def _show_profiles(doc, gone):
    """A sketch whose extrude (pipe, sweep...) is deleted shows again (Fusion)."""
    from .timeline_ops import used_sketches

    for name in gone:
        obj = doc.getObject(name)
        if obj is None:
            continue
        for sketch in used_sketches(obj):
            if sketch.Name in gone:
                continue
            users = [
                o
                for o in sketch.InList + [u for h in sketch.InList for u in h.InList]
                if o.Name not in gone and o is not obj and sketch in used_sketches(o)
            ]
            if not users:
                bodies.set_shown(sketch, True)


def extra_steps(steps):
    """Steps that go with the ones deleted: the bodies a split, copy or Derive made."""
    from . import derive, move, split

    more_bodies = []
    for step in steps:
        if derive.is_derive(step):
            more_bodies += derive.result_bodies(step)
        if split.is_split(step):
            more_bodies += split.piece_bodies(step)
        if move.is_copy(step):
            body = move.copy_body(step)
            if body is not None:
                more_bodies.append(body)
    return more_bodies


def _same_element(shape, element, kind):
    """Name of the element of `shape` that is geometrically `element` (same place), or ''."""
    import Part

    tol = 1e-6
    if kind == "Vertex":
        for i, v in enumerate(shape.Vertexes, start=1):
            if (v.Point - element.Point).Length < tol:
                return "Vertex%d" % i
        return ""
    if kind == "Edge":
        mid = element.valueAt((element.FirstParameter + element.LastParameter) / 2.0)
        for i, e in enumerate(shape.Edges, start=1):
            if abs(e.Length - element.Length) > tol * max(1.0, element.Length):
                continue
            if e.distToShape(Part.Vertex(mid))[0] < tol:
                return "Edge%d" % i
        return ""
    if kind == "Face":
        center = element.CenterOfMass
        for i, f in enumerate(shape.Faces, start=1):
            if abs(f.Area - element.Area) > tol * max(1.0, element.Area):
                continue
            if (f.CenterOfMass - center).Length < tol:
                return "Face%d" % i
        return ""
    return ""


def _relink_to_base(doc, step, gone):
    """Steps that use edges/faces of `step` (a fillet on its edges, a sketch on its face) are
    pointed at the same edges/faces of the step before it, where those exist unchanged: they
    then keep working after the delete (Fusion re-finds geometry the same way)."""
    from . import sketch_external

    base = getattr(step, "BaseFeature", None)
    if base is None or base.Shape.isNull():
        return

    def rename(name):
        try:
            element = step.Shape.getElement(name)
            return _same_element(base.Shape, element, name.rstrip("0123456789"))
        except Exception:
            return None

    for obj in list(step.InList):
        if obj.Name in gone or obj is step:
            continue
        for prop in obj.PropertiesList:
            if prop == "ExternalGeometry" and sketch_external.is_sketch(obj):
                # read-only in FreeCAD 1.1: the projected edges are projected again from
                # the base (they froze as "missing reference" copies of the deleted step)
                sketch_external.relink(obj, step, base, rename)
                continue
            try:
                kind = obj.getTypeIdOfProperty(prop)
            except Exception:
                continue
            if not kind.startswith("App::PropertyLinkSub") or prop in ("BaseFeature",):
                continue
            try:
                value = getattr(obj, prop)
            except Exception:
                continue
            entries = value if isinstance(value, list) else ([value] if value else [])
            changed, out = False, []
            for entry in entries:
                if not entry:
                    continue
                target, subs = entry[0], entry[1]
                subs = [subs] if isinstance(subs, str) else list(subs)
                if target is not step:
                    out.append((target, subs))
                    continue
                mapped = []
                for sub in subs:
                    elem_kind = sub.rstrip("0123456789")
                    try:
                        element = step.Shape.getElement(sub)
                    except Exception:
                        mapped = None
                        break
                    name = _same_element(base.Shape, element, elem_kind) if sub else ""
                    if sub and not name:
                        mapped = None
                        break
                    mapped.append(name)
                if mapped is None:
                    out.append((target, subs))
                    continue
                out.append((base, mapped))
                changed = True
            if not changed:
                continue
            try:
                if "List" in kind:
                    setattr(obj, prop, out)
                else:
                    setattr(obj, prop, out[0])
            except Exception:
                pass


def delete_steps(doc, steps):
    """Delete steps (no transaction of its own). Later steps of the body are re-linked
    around each one by PartDesign; the body's Tip moves back if it was deleted."""
    from . import extrude_bodies, modify_bodies, move, split
    from . import text as sketch_text

    steps = [s for s in steps if bodies.alive(s)]
    for step in list(steps):  # a multi-body extrude's steps in the other bodies go with it
        steps += [f for f in extrude_bodies.followers_of(step) if f not in steps]
        steps += [f for f in modify_bodies.followers_of(step) if f not in steps]
    from . import derive

    for step in list(steps):  # a Derive's sketches and planes go with it (bodies: extra_steps)
        if derive.is_derive(step):
            steps += [o for o in derive.result_steps(step) if o not in steps]
    from . import sketch_companions

    for step in list(steps):  # a sketch's texts go with it (in the same undo step)
        if step.TypeId == "Sketcher::SketchObject":
            steps += [t for t in sketch_text.texts_of(step) if t not in steps]
            # its Project to Surface / 3D curves too (sketch-2)
            steps += [c for c in sketch_companions.companions(step) if c not in steps]
    gone = {s.Name for s in steps}
    extra = extra_steps(steps)
    for body in extra:
        gone.add(body.Name)
        gone.update(o.Name for o in body.Group)
    for step in sorted(steps, key=lambda o: -o.ID):
        _relink_to_base(doc, step, gone)
        _reroute_users(doc, step, gone)
    _freeze_users(doc, gone)
    parameters.keep_values_of(doc, gone)
    _keep_attached(doc, gone)
    _show_profiles(doc, gone)
    for body in extra:
        bodies.remove_body(body)
    # Later steps first, so each removal re-links the history of what is left.
    for step in sorted(steps, key=lambda o: -o.ID):
        if not bodies.alive(step):
            continue
        if split.is_split(step):
            split.remove(step)
        elif move.is_copy(step):
            move.remove(step)
        elif sketch_text.is_text(step):
            sketch_text.remove(step)  # its frame lines too, when its sketch stays
        elif derive.is_derive(step):
            derive.remove_master_parts(step)  # its parameters
            bodies.remove_step(step)
        else:
            bodies.remove_step(step)
    for holder in derive.orphan_solids(doc):  # the solids of the derived bodies that went
        try:
            doc.removeObject(holder.Name)
        except Exception:
            pass


def delete_bodies(doc, targets):
    """Delete bodies with everything in them (no transaction of its own)."""
    targets = [b for b in targets if bodies.alive(b)]
    gone = set()
    for body in targets:
        gone.add(body.Name)
        gone.update(o.Name for o in body.Group)
    # Steps of these bodies that made other bodies take them along (a split's pieces).
    from . import split

    for body in targets:
        for step in body.Group:
            if split.is_split(step):
                for piece in split.pieces_of(step):
                    piece.Split = None  # the pieces keep their shape (the source is gone)
    _keep_attached(doc, gone)
    _freeze_users(doc, gone)
    parameters.keep_values_of(doc, gone)
    from . import extrude_bodies, move

    # An extrude in a deleted body no longer changes the other bodies.
    for body in targets:
        for step in list(body.Group):
            for follower in extrude_bodies.followers_of(step):
                if follower.Name not in gone:
                    extrude_bodies.remove_follower(follower)
    for body in targets:
        base = body.BaseFeature
        bodies.remove_body(body)
        # The hidden first step of a copied or split-off body goes with it.
        if base is not None and bodies.alive(base) and (
            move.is_copy(base) or split.is_piece(base) or bodies.kind(base) == "DerivedSolid"
        ):
            try:
                doc.removeObject(base.Name)
            except Exception:
                pass


def delete_components(doc, parts):
    """Delete components with everything in them, as the browser does (no transaction of its own)."""
    from . import components, timeline_ops

    with timeline_ops.inside(doc):
        if App.GuiUp:
            from . import components_ui

            components_ui.delete_components(doc, parts)
            return
        for part in parts:
            if bodies.alive(part):
                components.remove(doc, part)


def _reroute_users(doc, step, gone):
    """A Combine that used the deleted step as a tool, or a copy made from it, uses the
    step before it instead (the tool body as it was just before that step)."""
    from . import combine, move

    base = getattr(step, "BaseFeature", None)
    if base is None or base.Name in gone:
        return
    for obj in list(step.InList):
        if obj.Name in gone:
            continue
        try:
            if combine.is_combine(obj) and step in obj.Tools:
                obj.Tools = [base if t is step else t for t in obj.Tools]
            elif combine.is_combine(obj) and obj.NewBody and obj.Target is step:
                obj.Target = base
            elif move.is_copy(obj) and obj.Source is step:
                obj.Source = base
        except Exception:
            pass


def _freeze_users(doc, gone):
    """Combines (outside what is deleted) that use a deleted body as a tool keep it as it
    was: they go on giving the same result."""
    from . import combine

    for obj in doc.Objects:
        if obj.Name in gone or not combine.is_combine(obj):
            continue
        try:
            combine.freeze_tools(obj, gone)
        except Exception:
            pass


def delete_curves(sketch, indices):
    """Delete curves from a sketch (with their constraints)."""
    indices = sorted(set(i for i in indices if 0 <= i < sketch.GeometryCount))
    if not indices:
        return
    sketch.delGeometries(indices)


def run(doc, found, title="Delete", heal=True):
    """Do what plan() found, as one undo step, then recompute without FreeCAD's error
    output (failures are shown in the timeline). Returns the Delete Face steps made.
    heal: Fusion's SOLID Delete (the faces around grow to close the gap); False is the
    SURFACE tab's Delete (the faces go, the hole stays: surfmod, surface-4). Faces of a
    surface body are never healed: there is no solid to close."""
    try:
        return _run(doc, found, title, heal)
    finally:
        del _CHECKED[:]  # the steps are built: no checked heal waits for its step any more


def _run(doc, found, title, heal):
    from . import timeline_ops

    if is_empty(found):
        raise DeleteError(found.get("refused") or tr("Select what to delete."))
    if not doc.UndoMode:
        doc.UndoMode = 1
    from . import pattern

    makers, rest = pattern.makers_of(found["bodies"])
    labels = [m.Label for m in makers]
    if makers:  # (a pattern's copy: the pattern goes, with every copy)
        steps = list(found["steps"]) + [m for m in makers if m not in found["steps"]]
        found = dict(found, bodies=rest, steps=steps)
    timeline_ops.remember_references(doc)  # the steps after the gap keep their places (settle)
    doc.openTransaction(timeline_ops.transaction_title(title))  # (an AI call names it)
    made = []
    try:
        for sketch, indices in found["curves"].items():
            delete_curves(sketch, indices)
        for feature, names in found["faces"].items():
            if _plain_solid(feature):
                from . import direct

                body = direct.adopt(feature)  # its base feature holds the solid
                feature = body.Tip
            if heal and not _open_body(feature):
                made.append(delete_faces(feature, names))
            else:
                made.append(delete_faces_open(feature, names))
        if found["steps"]:
            delete_steps(doc, found["steps"])
            pattern.remove_orphans(doc)  # (its copies in this undo step, not in one of their own)
        if found["bodies"]:
            delete_bodies(doc, found["bodies"])
            from . import components

            components.keep_root_origin(doc)  # (the root's last body was deleted)
        if found.get("components"):
            delete_components(doc, found["components"])
        timeline_ops.recompute(doc)
        for step in made:
            if bodies.alive(step) and "Invalid" in list(step.State):
                raise DeleteError(_face_failure(step))
        from . import direct

        direct.bake_before_commit(doc)  # a design without history: into the bodies
    except Exception:
        transactions.close(doc, abort=True)
        timeline_ops.recompute(doc)
        raise
    doc.commitTransaction()
    try:
        App.closeActiveTransaction()
    except Exception:
        pass
    if labels:
        pattern.say_deleted(labels)
    return made


# -- orphans (a step deleted from the timeline or the browser) ---------------------------------
def orphans(doc):
    """Bodies left behind by a deleted Split Body or copy step, and the hidden steps a deleted
    multi-body extrude drove in other bodies ((None, step))."""
    from . import extrude_bodies, move, split

    found = [(None, step) for step in extrude_bodies.orphan_followers(doc)]
    from . import modify_bodies

    found += [(None, step) for step in modify_bodies.orphans(doc)]  # Shell / Draft / Scale...
    for piece in split.orphan_pieces(doc):
        body = split.piece_body(piece)
        if body is not None:
            found.append((body, piece))
    for body in move.orphan_copies(doc):
        found.append((body, None))
    # A copied body deleted from the browser: its copy step goes too. One that something still stands on is no
    # leftover: Paste New of a component that refers to a copied body takes that body's steps along, in no body.
    for step in doc.Objects:
        if move.is_copy(step) and move.copy_body(step) is None and not bodies.stood_on(step):
            found.append((None, step))
    from . import derive

    found += [(None, holder) for holder in derive.orphan_solids(doc)]  # a derived body's solid
    return found


def remove_orphans(doc):
    from . import extrude_bodies

    for body, piece in orphans(doc):
        if body is not None:
            bodies.remove_body(body)
        if piece is not None and bodies.alive(piece):
            from . import modify_bodies

            if extrude_bodies.is_follower(piece) or modify_bodies.is_follower(piece):
                bodies.remove_step(piece)  # out of its body's history, the Tip shown again
                continue
            try:
                doc.removeObject(piece.Name)
            except Exception:
                pass
    return True


# -- Delete Face -------------------------------------------------------------------------------
class DeleteFaceFeature:
    """Removes faces and grows the faces around them to close the gap. Saved as
    "fission180.delete.DeleteFaceFeature"."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Faces" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSub", "Faces", "Delete Face", "The faces removed")
        if "Refine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Refine", "Delete Face", "Merge faces")
            obj.Refine = True
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)  # the faces stay (as before this step), the step red
            raise

    def _build(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise DeleteError(tr("There is no solid before this step."))
        link = obj.Faces
        if not link or not link[1]:
            raise DeleteError(tr("No faces to delete."))
        source, names = link[0], list(link[1])
        faces = []
        for name in names:
            try:
                faces.append(source.Shape.getElement(name))
            except Exception:
                raise DeleteError(
                    tr("The face {name} no longer exists (an earlier step changed the model).", name=name)
                )
        obj.Shape = _heal_for_step(base.Shape, faces, refine=bool(obj.Refine))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _neighbours_turn(shape, faces):
    """Whether a lone flat face has a flat neighbour that leans over it (its plane not
    along the face's normal: a chamfer's walls do, a box top's walls do not), so the
    refusal can say what really stops the healing."""
    if len(faces) != 1:
        return False
    try:
        import Part

        from . import edge_faces

        face = faces[0]
        if not isinstance(face.Surface, Part.Plane):
            return False
        normal = face.Surface.Axis
        sides = edge_faces.of(shape)
        for edge in face.Edges:
            for other in sides.faces(edge):
                if other.isSame(face) or not isinstance(other.Surface, Part.Plane):
                    continue
                if abs(other.Surface.Axis.dot(normal)) > 1e-3:
                    return True
    except Exception:
        return False
    return False


# A Delete Face is checked before its step is added (delete_faces, Edit Delete Face: heal
# refuses with the reason), then the step's build heals the very same shape and faces again:
# 0.4 s at 106 faces, 2 s at 231 faces, twice (S04-01). The check's solid is kept here for
# that build: given back only for the same question (the same shape and faces, isEqual: the
# same solid, place and orientation, kept with the entry so their memory cannot be reused
# by others; the same Refine), and let go once used. At most _MOST_CHECKED are kept, and
# delete.run lets go of any left when it ends.
_CHECKED = []  # [(key, shape, faces, healed)], newest last
_MOST_CHECKED = 8


def _heal_key(shape, faces, refine):
    return (shape.hashCode(), tuple(f.hashCode() for f in faces), bool(refine))


def heal(shape, faces, refine=True):
    """The solid without `faces`, the faces around them grown to close it (Fusion's Delete
    on faces heals the solid). Refused with the reason and what to try when OpenCASCADE's
    defeaturing cannot close the gap (it fails, or gives the solid back unchanged).
    The solid is kept for the step that the check is made for (see _CHECKED)."""
    healed = _heal(shape, faces, refine)
    try:
        faces = list(faces)
        _CHECKED.append((_heal_key(shape, faces, refine), shape, faces, healed))
        del _CHECKED[:-_MOST_CHECKED]
    except Exception:
        pass  # not kept: the step heals again
    return healed


def _heal_for_step(shape, faces, refine):
    """heal for a step's build: the solid its check made when it was the same question,
    else healed now (and not kept: nothing else asks for it)."""
    try:
        key = _heal_key(shape, faces, refine)
        for i, (k, kept, kept_faces, healed) in enumerate(_CHECKED):
            if (
                k == key
                and kept.isEqual(shape)
                and len(kept_faces) == len(faces)
                and all(a.isEqual(b) for a, b in zip(kept_faces, faces))
            ):
                del _CHECKED[i]
                return healed
    except Exception:
        pass
    return _heal(shape, faces, refine)


def groups(faces):
    """The faces in lists that touch each other (a hole's wall and its floor)."""
    beside = {}
    for i, face in enumerate(faces):
        for edge in face.Edges:
            beside.setdefault(edge.hashCode(), []).append(i)
    root = list(range(len(faces)))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i

    for touching in beside.values():
        for other in touching[1:]:
            root[find(other)] = find(touching[0])
    out = {}
    for i, face in enumerate(faces):
        out.setdefault(find(i), []).append(face)
    return list(out.values())


def _left_standing(shape, faces, healed):
    """True when some of `faces` are still on `healed`: OpenCASCADE takes off the groups of
    faces it can and says nothing of the others (a hole and an end face, deleted together:
    the hole went, the end face stayed, and the step said it had worked)."""
    import Part

    apart = groups(faces)
    if len(apart) < 2:
        return False
    now = [(f, type(f.Surface), f.BoundBox) for f in healed.Faces]
    for group in apart:
        face = group[0]
        kind, box = type(face.Surface), face.BoundBox
        box.enlarge(1e-4)
        points = [Part.Vertex(p) for p in _points_inside(face)]
        if not any(
            k is kind and box.intersect(b) and all(f.distToShape(p)[0] < 1e-5 for p in points)
            for f, k, b in now
        ):
            continue
        # it lies there still, or a neighbour in the same plane grew over it: asked alone
        try:
            alone = shape.defeaturing(group)
            if len(alone.Faces) == len(shape.Faces) and abs(alone.Volume - shape.Volume) < 1e-9:
                return True
        except Exception:
            return True
    return False


def _points_inside(face):
    """A few points inside a face."""
    u0, u1, v0, v1 = face.ParameterRange
    out = []
    for a, b in ((0.5, 0.5), (0.3, 0.4), (0.7, 0.6), (0.2, 0.8), (0.8, 0.2), (0.1, 0.1)):
        u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
        if face.isPartOfDomain(u, v):
            out.append(face.valueAt(u, v))
    return out[:3] or [face.CenterOfMass]


def _heal(shape, faces, refine=True):
    """_heal_here, with a time limit where the kernel may not come back: between the freeform
    faces of a loft or a finished form it can look for minutes for where they meet (the top of
    a loft, 2026-12-23). Raises DeleteError in plain words."""
    from . import kernel_limit, presspull_freeform

    faces = list(faces)
    if os.environ.get("FISSION180_KERNEL_JOB") or not presspull_freeform.corner(shape, faces):
        return _heal_here(shape, faces, refine)
    try:
        got = kernel_limit.run(
            "delete_faces",
            [shape] + faces,
            {"refine": bool(refine)},
            tr("Closing the gap. This shape takes the geometry kernel a while."),
        )
    except kernel_limit.Cancelled:
        raise DeleteError(tr("Cancelled: nothing was deleted."))
    except kernel_limit.TooLong:
        raise DeleteError(_too_long(kernel_limit.LIMIT_S[0]))
    except kernel_limit.Refused as exc:
        raise DeleteError(known_text(str(exc)) or _GAVE_UP)
    return _heal_here(shape, faces, refine) if got is None else got[1][0]


_WHAT_TO_DO = (
    tr("Pick all the faces of the feature together (a boss's sides and top, a pocket's walls and "
    "floor), delete the step that made them in the timeline, or use Replace Face.")
)
_GAVE_UP = tjoin(
    " ", [tr("The faces around this one could not be made to meet, so nothing was deleted."), _WHAT_TO_DO]
)


def _too_long(seconds):
    said = tr(
        "The faces around this one could not be made to meet within {seconds} seconds, so nothing was deleted.",
        seconds="%.0f" % seconds,
    )
    return tjoin(" ", [said, _WHAT_TO_DO])


def _heal_here(shape, faces, refine=True):
    from . import direct_core

    kinds = [type(f.Surface).__name__ for f in faces]

    def refusal():  # worked out only when refusing (the neighbour test walks the shape)
        turn = _neighbours_turn(shape, faces)
        return direct_core.delete_refusal(kinds, len(shape.Faces), neighbours_turn=turn)

    if len(faces) >= len(shape.Faces):
        raise DeleteError(refusal())

    def other_ways():
        # the neighbours cannot simply be extended: a round of a network of rounds, a dome's
        # ball, a slot's round end are healed the ways Fusion does (delete_heal.py); the
        # refusal stays where none of them gives a closed valid solid
        found = delete_heal.heal(shape, list(faces))
        if found is None:
            raise DeleteError(refusal())
        return found

    from . import delete_heal

    healed = delete_heal.carried_on(shape, list(faces))
    try:
        healed = healed or shape.defeaturing(faces)
    except Exception:
        healed = None
    if (
        healed is None
        or healed.isNull()
        or not healed.Solids
        or not healed.isValid()
        or len(healed.Solids) != len(shape.Solids)
        or (len(healed.Faces) == len(shape.Faces) and abs(healed.Volume - shape.Volume) < 1e-9)
    ):
        healed = other_ways()
    elif len(faces) > 1 and _left_standing(shape, faces, healed):
        raise DeleteError(refusal())
    if refine:
        try:
            healed = merge_faces.refined(healed)
        except Exception:
            pass
    return healed


def delete_faces(feature, names):
    """A Delete Face step at the end of the feature's body (no transaction of its own)."""
    body = bodies.body_of(feature)
    faces = [feature.Shape.getElement(n) for n in names]
    heal(feature.Shape, faces)  # refuse before anything is added
    obj = bodies.insert_after_tip(body, TYPE, "DeleteFace")
    DeleteFaceFeature(obj)
    obj.Faces = (feature, list(names))
    if App.GuiUp:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(obj.ViewObject)
        except Exception:
            pass
    return obj


def _open_body(feature):
    from . import surfmod

    return surfmod.is_open_shape(getattr(feature, "Shape", None))


def delete_faces_open(feature, names):
    """Fusion's SURFACE Delete: a "Delete Face" step that removes the faces without healing
    (a solid becomes a surface body). No transaction of its own (surface-4)."""
    from . import surfmod

    body = bodies.body_of(feature)
    try:
        return surfmod.make("surface_delete_face", body, feature, list(names), {})
    except surfmod.SurfaceModifyError as exc:
        raise DeleteError(str(exc))


def _face_failure(step):
    try:
        text = failed_steps.why(step)
    except Exception:
        text = ""
    return text or tr("These faces cannot be deleted.")
