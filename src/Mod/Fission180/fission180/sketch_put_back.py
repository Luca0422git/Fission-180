# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is made from an open sketch waits for Finish Sketch, and only what the sketch changed is built then.

An Undo in an open sketch computes the sketch alone, and what is made from it waits for Finish Sketch
(sketch_ui.compute_alone). Two things need not wait:

- all of it, once the sketch is again as it was when it opened: it says what all that was built from. A line
  drawn in an early sketch of a big design, Ctrl+Z and Finish Sketch built every step after it again;
- a step made from areas that are the same as before (sketch_same_areas), whatever else was drawn beside
  them. FreeCAD marks every step made from a sketch that changed, and all that comes after those.

That is so only when nothing else changed since. From the moment the sketch opens the documents are watched:
another object's property (but those that feed no shape), anything computed besides the sketch, an object
made or deleted, a property of the sketch that is not compared here. After any of these there is no more to
say about this sketch until it opens again, and what waits is computed as before.

No Qt."""

import FreeCAD as App

from . import sketch_same_areas, undo_fast, warn

# What the sketch is made of, compared with how it was; what is worked out from it need not be.
COMPARED = (
    "Geometry",
    "Constraints",
    "ExternalGeometry",
    "ExternalGeo",
    "ExternalTypes",
    "Placement",
    "AttachmentSupport",
    "MapMode",
    "AttachmentOffset",
    "ExpressionEngine",
)
# Written as the sketch is computed, and read by no step: Partdown's note of what it drew the sketch from, and what
# the sketch remembers of what it stands on and projects (picks). A second Finish Sketch built every step again.
NOTES = ("Fission180PartdownSketch", "Fission180Picks", "Fission180PickedCurves")
WORKED_OUT = ("Shape", "InternalShape", "FullyConstrained") + NOTES

RECOMPUTE_STEP = "Sketch recompute"  # FreeCAD's undo step as a sketch closes (sketch_mode takes it back with the change)


class _Watch:
    """A sketch as it opened."""

    def __init__(self, sketch):
        self.name = sketch.Name
        self.made_of = _made_of(sketch)
        doc = sketch.Document
        self.current = {o.Name for o in doc.Objects if "Touched" not in o.State and "Invalid" not in o.State}
        self.areas = sketch_same_areas.Areas(sketch)
        self.steps = {}  # name of a step made only from areas of the sketch: those areas
        for step in sketch.InList:
            subs = sketch_same_areas.areas(step, sketch) if step.Name in self.current else None
            if subs:
                self.steps[step.Name] = subs


_watched = {}  # design name: _Watch
_observer = []
ended = {"by": ""}  # what ended the last watch (tests, and for finding out)


def _end(why):
    if _watched:
        ended["by"] = why
        _watched.clear()


class _Observer:
    def slotChangedObject(self, obj, prop):
        if not _watched or prop in undo_fast.NOT_GEOMETRY:
            return
        if _is_watched(obj) and (prop in COMPARED or prop in WORKED_OUT):
            return
        if _follows(obj, prop):
            return
        _end("changed: %s %s" % (_kind(obj), prop))

    def slotRecomputedObject(self, obj):
        if _watched and not _is_watched(obj):
            _end("computed: %s" % _kind(obj))

    def slotCreatedObject(self, _obj):
        _end("an object made")

    def slotDeletedObject(self, _obj):
        _end("an object deleted")

    def slotDeletedDocument(self, _doc):
        _end("a design closed")


def _kind(obj):
    return getattr(obj, "TypeId", type(obj).__name__)


def _is_watched(obj):
    try:
        return _watched[obj.Document.Name].name == obj.Name
    except Exception:
        return False


def _follows(obj, prop):
    """A step is told the numbers its areas of the sketch have now, by FreeCAD or by sketch_area_id, which
    writes its notes as well. Which areas these are is compared (settle)."""
    from . import sketch_area_id

    try:
        if obj.Name not in _watched[obj.Document.Name].steps:
            return False
        if prop == sketch_same_areas.profile(obj):
            return True
        follower = sketch_area_id._follower["observer"]
        return follower is not None and follower.busy and (prop == sketch_area_id.PROP or prop in sketch_area_id.METAS)
    except Exception:
        return False


def _made_of(sketch):
    from . import sketch_ui

    return {p: sketch_ui._content(sketch, p) for p in COMPARED if p in sketch.PropertiesList}


def watch(sketch):
    """`sketch` has just opened, up to date and as it was before: what is made from it was built from this."""
    try:
        _watched.clear()
        if "Touched" in sketch.State or not sketch.isValid():
            return
        if not _observer:
            _observer.append(_Observer())
            App.addDocumentObserver(_observer[0])
        _watched[sketch.Document.Name] = _Watch(sketch)
    except Exception as exc:
        _watched.clear()
        warn("sketch: %s" % exc)


def watching(doc):
    return doc.Name in _watched


def as_opened(sketch):
    """True when `sketch` is made of what it was made of when it opened, and nothing else changed since."""
    from . import sketch_ui

    try:
        if not _is_watched(sketch):
            return False
        was = _watched[sketch.Document.Name].made_of
        there = [p for p in COMPARED if p in sketch.PropertiesList]
        # (one after the other: the first that differs says it)
        return there == list(was) and all(sketch_ui._same_but_noise(was[p], sketch_ui._content(sketch, p)) for p in there)
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False


def settle(sketch):
    """The open sketch was computed. What waited for it alone and is right as it stands waits no more:
    everything when the sketch is again as it opened (True then), else the steps whose areas are the same."""
    try:
        if not _is_watched(sketch) or "Touched" in sketch.State or not sketch.isValid():
            return False
        seen = _watched[sketch.Document.Name]
        waiting = [o for o in sketch.Document.Objects if o.Name in seen.current and "Touched" in o.State]
        steps = [o for o in waiting if o.Name in seen.steps]
        same = _same_steps(sketch, seen, steps)
        back = len(same) == len(steps) and as_opened(sketch)
        if not back:
            waiting = same
        for obj in waiting:
            if "Invalid" not in obj.State:
                obj.purgeTouched()
        return back
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False


def _same_steps(sketch, seen, steps):
    """Those of `steps` whose areas of the sketch are the ones they were made from."""
    from . import sketch_ui

    if not steps or sketch_ui._content(sketch, "Placement") != seen.made_of["Placement"]:
        return []
    now = sketch_same_areas.Areas(sketch)
    kept = all(
        sketch_same_areas.curves_kept(seen.made_of[p], sketch_ui._content(sketch, p)) for p in ("Geometry", "ExternalGeo")
    )
    areas, same = sketch_same_areas.areas, sketch_same_areas.same
    return [o for o in steps if same(seen.areas, seen.steps[o.Name], now, areas(o, sketch), rounded=kept)]


def finish(sketch):
    """The open sketch is about to close: computed alone first, so that the recompute FreeCAD makes then
    builds only what the change reaches. In an undo step named as FreeCAD names that recompute."""
    from . import sketch_ui, transactions

    doc = sketch.Document
    if not _is_watched(sketch) or not _watched[doc.Name].steps or "Touched" not in sketch.State:
        return
    if doc.HasPendingTransaction:  # (a step of something still going on: not ours to end)
        return
    doc.openTransaction(RECOMPUTE_STEP)
    try:
        # (FreeCAD opens the step at the first value that changes; the sketch says "Shape" before that)
        with undo_fast.uncounted(sketch):
            sketch_ui.compute_alone(sketch, rest_waits=True)
    except Exception as exc:
        warn("sketch: %s" % exc)
    finally:
        transactions.close(doc)
