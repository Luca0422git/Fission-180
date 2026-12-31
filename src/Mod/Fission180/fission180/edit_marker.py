# SPDX-License-Identifier: LGPL-2.1-or-later
"""The history marker for as long as the dialog of a step is open (edit_rollback.py): it goes to the step as the
dialog opens and back as it closes.

No step is another one for that, only each body whose last step changes sides has the shape of its new last step:
these bodies are made, one by one, and their copies in linked components. FreeCAD's recompute computed all that uses
them with them, the components they are in, the joints, the copies, hundreds of objects of a large design, on opening
any step and again as it closed (2026-12-29). What stands on them comes after the marker, or waits with what does
(preview.hold)."""

import contextlib

import FreeCAD as App

from . import failed_steps
from . import timeline_ops as ops

_LEFT = {}  # design -> {body: _left(body) as it was before the marker went back}


def go(doc, tips, before=None):
    """The marker to the step a dialog opens for (timeline_ops.set_marker_untracked). True when Tips changed."""
    return _roll(doc, tips, before, (), False)


def back(doc, tips, before=None, computed=()):
    """The marker where it was: the dialog closes with OK. `computed`: the names of what its previews computed:
    those made from a body as it was at the marker are computed again."""
    from . import picks

    try:
        with picks.marker_back(doc):
            return _roll(doc, tips, before, set(computed), True)
    finally:
        _keep_known(doc, 1)


def forget(doc):
    """The dialog was cancelled: its undo step took all back."""
    _keep_known(doc, 0)


def _keep_known(doc, new):
    """What each copy was built from before the dialog opened stays known, for Undo, however many values were typed;
    after the `new` (0 or 1) last ones."""
    from . import instances

    for left in (_LEFT.pop(doc.Name, None) or {}).values():
        for name, (_shape, _built, _given, known) in left[4].items() if left is not None else ():
            copy = doc.getObject(name)
            if copy is not None and copy.Proxy._known is not known:
                copy.Proxy._known = (copy.Proxy._known[:new] + known)[: instances.KNOWN]


def _roll(doc, tips, before, computed, back):
    """What waits to be computed is computed, as ever."""
    from . import mesh_copies, undo_fast

    ops.install_marker_inserts()
    stood = {o.Name for o in doc.Objects if "Touched" in o.State}
    waited = {o.Name for o in _to_compute(doc)}
    was = ops.current_tips(doc)
    if not back:
        for closed in set(_LEFT) - set(App.listDocuments()):
            del _LEFT[closed]
        _LEFT[doc.Name] = {body.Name: _left(body) for body in map(doc.getObject, was) if body is not None}
    with ops.quiet():
        with _Moves(doc) as moves:
            ops._set_marker_note(doc, before)
            if tips:
                ops._set_tips(doc, tips)
            else:
                ops.show_marker_state(doc)
        now = ops.current_tips(doc)
        rolled = [doc.getObject(name) for name in now if now[name] != was.get(name)]
        marked = [obj for obj in _to_compute(doc) if obj.Name not in waited]
        # (the design's settings say where the marker is. A component's captured move: all is computed)
        if not any(moves.of.get(obj.Name) and "CaptureHistory" not in obj.PropertiesList for obj in marked):
            made = {body.Name for body in rolled}
            for obj in marked:
                if obj.Name not in made:
                    obj.purgeTouched()  # (something in it was hidden or shown)
            with ops.marker_stays(doc):
                again = _bodies_alone(doc, rolled, waited, computed, aside=not back)
            for obj in _to_compute(doc):
                # (FreeCAD names the faces picked on a body anew in all links to it as the body gets its shape: a joint
                # reads its own at once, and what else is on these bodies waits with the steps after the marker)
                if obj.Name not in waited and obj.Name not in again and (not back or undo_fast._joint(obj)):
                    obj.purgeTouched()
        for obj in doc.Objects:  # (the components with something hidden or shown: they compute nothing)
            if "Touched" in obj.State and obj.Name not in stood and undo_fast._only_shown(obj):
                obj.purgeTouched()
        copies = mesh_copies.sync(doc)
    if copies or _to_compute(doc):
        ops.recompute(doc)
    return bool(rolled)


class _Moves:
    """The properties that change in this block and that something is computed from: {object: their names}."""

    NOTHING = {
        "Tip", "Visibility", "_GroupTouched",
        ops.ROLLED_HIDDEN, ops.ROLLED_SHOWN, ops.ROLLED_BACK, ops.MARKER_PROP,
    }  # fmt: skip

    def __init__(self, doc):
        self.doc, self.of = doc, {}

    def __enter__(self):
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_exc):
        App.removeDocumentObserver(self)

    def slotChangedObject(self, obj, prop):
        try:
            if prop not in self.NOTHING and obj.Document.Name == self.doc.Name:
                self.of.setdefault(obj.Name, set()).add(prop)
        except Exception:
            pass


def _to_compute(doc):
    """The objects the next recompute would work on, but for the steps in error that failed with all they hold now
    and the components marked only because something in them was shown or hidden."""
    from . import undo_fast

    return [
        obj for obj in doc.Objects
        if "Touched" in obj.State and not undo_fast._only_shown(obj) and not undo_fast.derived(obj)
        and not (failed_steps.was_tried(obj) and not obj.isValid())
    ]  # fmt: skip


def _bodies_alone(doc, rolled, waited, computed, aside=False):
    """Make the bodies `rolled` (their Tip is another one now), nothing else. One built on something of `waited` is
    made in the recompute that follows. The names of what is left for it."""
    names, behind = {body.Name for body in rolled}, set(waited)
    for obj in filter(None, map(doc.getObject, waited)):
        behind.update(user.Name for user in obj.InListRecursive)
    for body in rolled:
        if computed:
            for user in body.InListRecursive:
                if user.Name in computed and user.Name not in names:
                    behind.add(user.Name)
                    user.touch()
        if body.Name not in behind:
            body.purgeTouched()
            body_alone(body, aside)
            _copies_alone(body, behind, aside)
    return behind


def body_alone(body, aside=False):
    """`body` takes the shape of its last step, without the steps and what is built on the body. It waits to be
    computed afterwards only if it did before (FreeCAD marks what is computed by itself). `aside`: a dialog shows it as
    it was at the marker: what stands on it from outside is left alone until OK (picks.put_aside)."""
    from . import picks, preview, undo_fast

    waited = "Touched" in body.State
    if aside:
        picks.put_aside(body)
    with picks.by_itself(body.Document), picks.paused() if aside else contextlib.nullcontext():
        if ops._nothing_left(body):  # (FreeCAD would say "Tip shape is empty")
            if not body.Shape.isNull():
                import Part

                body.Shape = Part.Shape()
        else:
            body.recompute()
    if not waited and body.isValid():
        body.purgeTouched()
    undo_fast.forget_whole_shapes([body])
    preview.shows_its_tip(body)


# -- the copies in linked components ---------------------------------------------------------------
def _copies(body):
    from . import instances

    return [obj for obj in body.InList if instances.is_copy_feature(obj)]


def _left(body):
    """What tells later that `body` has the same shape again: its last step with its shape, where it is; and its
    copies that are up to date, each with its shape, what that was built from, the shape it was given
    and what is known of the ones before."""
    from . import instances

    tip = body.Tip
    if tip is None:
        return None
    copies = {}
    for copy in _copies(body):
        if instances._up_to_date(copy):
            inputs = instances._copy_inputs(copy)
            found = instances._known_from(copy, inputs)
            copies[copy.Name] = copy.Shape, inputs, found[2], copy.Proxy._known
    return tip.Name, tip.Shape, str(tip.Placement), str(body.Placement), copies


def _copies_alone(body, behind, aside=False):
    """The other occurrences of a component show what it shows: the copies of `body` in them, made one by one too.
    (One of a body that is empty at the marker keeps its shape: InstanceCopy.execute.)"""
    from . import instances

    if body.Shape.isNull() or not body.Shape.Solids:
        return
    left, tip = _LEFT.get(body.Document.Name, {}).get(body.Name), body.Tip
    same = left is not None and tip is not None and instances._same_shape(left[1], tip.Shape) and (
        left[0] == tip.Name and left[2:4] == (str(tip.Placement), str(body.Placement))
    )  # fmt: skip
    for feature in _copies(body):
        if feature.Name in behind or instances._up_to_date(feature):
            continue
        if same and feature.Name in left[4]:
            # (built from this shape before the dialog opened: the body only took it from its step anew)
            now, (shape, built, given, _known) = instances._copy_inputs(feature), left[4][feature.Name]
            if now is not None and now[1] == built[1]:
                feature.Proxy._known = [(shape, now, given)] + feature.Proxy._known
                if instances._same_shape(feature.Shape, shape):
                    continue  # (else its recompute gives it that shape)
        copy = instances.copy_body(feature)
        for step in [feature] + [s for s in (copy.Group if copy is not None else ()) if _computes(s)]:
            step.recompute()
            step.purgeTouched()
        if copy is not None and copy.Name not in behind:
            body_alone(copy, aside)
            _copies_alone(copy, behind, aside)


def _computes(step):
    return step.isDerivedFrom("PartDesign::Feature")
