# SPDX-License-Identifier: LGPL-2.1-or-later
"""Redefine Sketch Plane, the document side (sketch_plane_ui.py waits for the click).

Fusion: right-click a sketch (browser or timeline) > Redefine Sketch Plane, then click the plane
or flat face it goes on. The sketch keeps its curves, dimensions and constraints; every feature
made from it follows to the new place. The new plane must be there before the sketch: Fusion
refuses a plane or face that comes later in the timeline (Autodesk forum: "you can not redefine
the plane to a plane that did not exist in the timeline before the Sketch was created"; the way
round is to drag the plane before the sketch).

Here the sketch stays in its body. A plane or face of another body or component is reached
through a hidden reference that stands before the sketch (as Create Sketch does across
components). The curves Auto project took from the old face are taken from the new one instead,
unless a constraint or dimension of the sketch holds on to them: then they stay, projected onto
the new plane."""

import FreeCAD as App

from . import log, transactions, warn
from .i18n import tr

TITLE = tr("Redefine Sketch Plane")


class PlaneRefused(ValueError):
    """The sketch cannot go there (the message says why)."""


def why_not(sketch):
    """Why this sketch's plane cannot be changed at all ("" when it can)."""
    from . import components, timeline_ops

    if sketch is None or sketch.TypeId != "Sketcher::SketchObject":
        return tr("Select a sketch first: its row in the browser, or its step in the timeline.")
    if timeline_ops.is_helper(sketch):
        return tr("This sketch belongs to another step: edit that step instead.")
    if not _attached(sketch):
        return (
            tr("{sketch} does not lie on a plane or face of this design (it came from another design), "
            "so there is no plane to change.", sketch=timeline_ops.shown_label(sketch))
        )
    body = timeline_ops.body_of(sketch)
    return components.why_not_moved(body) if body is not None else ""


def _attached(sketch):
    try:
        return bool(sketch.AttachmentSupport)
    except Exception:
        return False


def _comes_before(sketch, obj):
    """True when `obj` stands before the sketch in the timeline (an origin plane always)."""
    from . import timeline_ops

    if obj is sketch or sketch in obj.OutListRecursive:
        return False
    order = timeline_ops.step_order(sketch.Document)
    if sketch.Name not in order or obj.Name not in order:
        return True
    return order.index(obj.Name) < order.index(sketch.Name)


def _place_for(sketch, target):
    """(plane or step, "" or "FaceN") to hang the sketch on, (the face as it is now, a point
    of it) for Auto project. Refuses what comes after the sketch."""
    from . import components, instances, sketch_ui, timeline_ops

    body = timeline_ops.body_of(sketch)
    found = instances.original(target[0], target[1], components.component_of(body))
    if found[0] is not target[0]:
        instances.tell_original(target[0])
        target = found
    if target[0].TypeId in sketch_ui.PLANE_TYPES and not target[1] and body is not None:
        own = _own_twin(body, target[0])
        target = (own, "") if own is not None else target
    point = sketch_ui._face_point(target)
    hang, shown = sketch_ui._earliest_both(target, point)
    if not _comes_before(sketch, hang[0]):
        raise PlaneRefused(
            tr("{plane} comes after {sketch} in the timeline. Pick a plane or face that is there before the "
            "sketch, or drag its step to the left of the sketch first.", plane=timeline_ops.shown_label(hang[0]), sketch=timeline_ops.shown_label(sketch))
        )
    if not _comes_before(sketch, shown[0]):
        shown = hang  # (a later step reshaped the face: the sketch shows it as it was before)
    owner = timeline_ops.body_of(hang[0])
    if body is None or owner is None or owner is body:
        return hang, shown, point
    return _through_reference(body, sketch, hang), None, None


def _own_twin(body, plane):
    """The sketch's body's own origin plane when `plane`, an origin plane of the component or of
    another body, lies in the same place (the browser shows one Origin for all of them)."""
    from . import components

    if plane.TypeId != "App::Plane" or not getattr(plane, "Role", ""):
        return None
    own = components.same_role_plane(body, plane)
    if own is None or own is plane:
        return None
    here, there = own.getGlobalPlacement(), plane.getGlobalPlacement()
    normal = App.Vector(0, 0, 1)
    same_way = here.Rotation.multVec(normal).isEqual(there.Rotation.multVec(normal), 1e-9)
    off = there.Rotation.multVec(normal).dot(here.Base - there.Base)
    if components.is_component(components.origin_owner(plane)) or (same_way and abs(off) < 1e-9):
        return own
    return None


def _through_reference(body, sketch, target):
    """A hidden stand-in, in the sketch's body and before the sketch, for a plane or face of
    another body."""
    from . import components, construct, timeline_ops

    obj, name = target
    if name:
        ref = components.reference_binder(body, obj, [name], before=sketch)
        body.Document.recompute()
        if ref.Shape.isNull() or not ref.Shape.Faces:
            raise PlaneRefused(tr("This face of {step} could not be used. Try another one.", step=obj.Label))
        return ref, "Face1"
    plane = construct.make(body, "OffsetPlane", [(obj, "")], {"distance": 0.0})
    plane.Label = "Reference to %s" % obj.Label
    if timeline_ops.ROLE not in plane.PropertiesList:
        plane.addProperty("App::PropertyString", timeline_ops.ROLE, "Fission180", "Helper of", 0)
        plane.setEditorMode(timeline_ops.ROLE, 2)
    setattr(plane, timeline_ops.ROLE, components.REF_ROLE)
    if plane.ViewObject is not None:
        plane.ViewObject.Visibility = False
    group = list(body.Group)
    if group.index(plane) > group.index(sketch):
        body.removeObject(plane)
        body.insertObject(plane, sketch, False)
    return plane, ""


def _held_by_constraints(sketch, ids):
    """True when a constraint or dimension of the sketch uses one of the projected curves."""
    from . import sketch_auto_project

    held = {-(index + 1) for index, ident, _ref in sketch_auto_project._rows(sketch) if ident in ids}
    if not held:
        return False
    for constraint in sketch.Constraints:
        if held & {constraint.First, constraint.Second, constraint.Third}:
            return True
    return False


def place(sketch, target):
    """Put the sketch on `target` inside the caller's undo step (redefine; the AI connector's
    edit_step). Returns what it hangs on: (plane or step, "" or "FaceN")."""
    from . import sketch_auto_project, sketch_kept, sketch_ui, timeline_ops

    why = why_not(sketch)
    if why:
        raise PlaneRefused(why)
    doc = sketch.Document
    body = timeline_ops.body_of(sketch)
    hang, shown, point = _place_for(sketch, target)
    lain, was = timeline_ops.frames(doc), App.Placement(sketch.Placement)
    auto = sketch_auto_project.auto_ids(sketch)
    held = bool(auto) and _held_by_constraints(sketch, auto)
    if auto and not held:
        sketch_auto_project.delete_projected(sketch, auto)
        sketch_auto_project.forget_curves(sketch)
    sketch_kept.forget(sketch)  # (its old face was gone: no warning any more)
    sketch.AttachmentSupport = [hang]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement()
    sketch.recompute()
    if hang[1] and body is not None:
        sketch_ui._set_upright(sketch, body, sketch.recompute)
    if auto and not held and shown is not None and sketch_auto_project.enabled():
        sketch_auto_project.auto_project(sketch, shown, at=point)
    timeline_ops.goes_along(doc, sketch, lain, sketch.Placement.multiply(was.inverse()))
    return hang


def redefine(sketch, target):
    """Put the sketch on `target` = (plane or step, "" or "FaceN"), one undo step. Returns the
    labels of the steps that failed there and did not before ([]: everything followed)."""
    from . import timeline_ops

    why = why_not(sketch)
    if why:
        raise PlaneRefused(why)
    doc = sketch.Document
    broken = timeline_ops._errors(doc)
    doc.openTransaction(TITLE)
    try:
        hang = place(sketch, target)
    except Exception:
        transactions.close(doc, abort=True)
        doc.recompute()
        raise
    transactions.close(doc)
    failed = sorted(timeline_ops._errors(doc) - broken)
    where = hang[0].Label + ("." + hang[1] if hang[1] else "")
    log("%s: %s is on %s now" % (TITLE, timeline_ops.shown_label(sketch), where))
    if failed:
        warn("%s: failed there: %s" % (TITLE, ", ".join(failed)))
    return [timeline_ops.shown_label(doc.getObject(n)) for n in failed]
