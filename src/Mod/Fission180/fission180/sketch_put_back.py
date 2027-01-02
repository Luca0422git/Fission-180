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
say about this sketch until it opens again, and what waits is computed as before. One kind of object may come and
go: the hidden copy of what the sketch takes from another component (components.reference_binder), as long as only
the sketch uses it. A line begun on the edge of another part built everything on the sketch again.

No Qt."""

import contextlib

import FreeCAD as App

from . import built_from, sketch_same_areas, undo_fast, warn
from .i18n import tr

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
    "MakeInternals",  # (who makes its areas: sketch_area_fill)
)
# What a sketch writes down for itself as it is drawn and computed, read by its own tools and by no step (one that is
# read by a step does not belong here): what Partdown drew it from, what it stands on, projects and lost of that, its
# center lines, named sizes and patterns, and that Fission 180 makes its areas (with MakeInternals above). A second
# Finish Sketch built every step again.
NOTES = (
    "Fission180PartdownSketch",
    "Fission180Picks",
    "Fission180PickedCurves",
    "Fission180SizedCurves",
    "Fission180LostSizes",
    "Fission180AutoProjected",
    "Fission180AutoProjectedAt",
    "Fission180AutoProjectedGone",
    "Fission180AutoProjectedOn",
    "Fission180Centerlines",
    "Fission180NamedDimensions",
    "Fission180SketchPatterns",
    "Fission180Areas",
)
WORKED_OUT = ("Shape", "InternalShape", "FullyConstrained") + NOTES

RECOMPUTE_STEP = "Sketch recompute"  # no-tr: FreeCAD's undo step as a sketch closes (sketch_mode takes it back with the change)


def up_to_date(doc):
    """Names of the design's objects that have nothing to compute."""
    if doc.isTouched():
        return {o.Name for o in doc.Objects if "Touched" not in o.State and "Invalid" not in o.State}
    return {o.Name for o in doc.Objects if o.isValid()}  # (the words of every object's State took as long as the rest)


class _Watch:
    """A sketch as it opened."""

    def __init__(self, sketch):
        self.name = sketch.Name
        self.made_of = _made_of(sketch)
        doc = sketch.Document
        self.current = up_to_date(doc)
        self.areas = sketch_same_areas.Areas(sketch)
        self.taken = set()  # names of the copies of other components' edges made since
        self.body = sketch.getParentGeoFeatureGroup()
        self.body = self.body and self.body.Name
        self.beside = self.in_body(doc)  # names of what is in the body of the sketch
        self.steps = {}  # name of a step made only from areas of the sketch: those areas
        for step in sketch.InList:
            subs = sketch_same_areas.areas(step, sketch) if step.Name in self.current else None
            if subs:
                self.steps[step.Name] = subs

    def in_body(self, doc):
        """Names of what is in the body of the sketch, in order, without the copies made since."""
        body = doc.getObject(self.body) if self.body else None
        return [o.Name for o in getattr(body, "Group", ()) if o.Name not in self.taken]

    def only_here(self, doc):
        """True when each copy made since is one, and only the sketch uses it."""
        from . import components

        copies = [o for o in map(doc.getObject, self.taken) if o is not None]
        return all(components.is_reference(c) and {o.Name for o in c.InList} <= {self.name, self.body} for c in copies)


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
        if _follows(obj, prop) or _taken(obj) or _only_taken_in(obj, prop):
            return
        _end("changed: %s %s" % (_kind(obj), prop))  # no-tr

    def slotRecomputedObject(self, obj):
        if _watched and not _is_watched(obj) and not _taken(obj):
            _end("computed: %s" % _kind(obj))  # no-tr

    def slotCreatedObject(self, obj):
        if _watched and not _take(obj):
            _end("an object made")  # no-tr

    def slotDeletedObject(self, obj):
        if _watched and not _taken(obj):
            _end("an object deleted")  # no-tr

    def slotDeletedDocument(self, _doc):
        _end("a design closed")  # no-tr


def _kind(obj):
    return getattr(obj, "TypeId", type(obj).__name__)


def _is_watched(obj):
    try:
        return _watched[obj.Document.Name].name == obj.Name
    except Exception:
        return False


def _take(obj):
    """An object was made: True when it can be a copy of something of another component (what it is, is written
    after this: only_here)."""
    from . import components

    try:
        if obj.TypeId != components.REF_OBJECT:
            return False
        _watched[obj.Document.Name].taken.add(obj.Name)
        return True
    except Exception:
        return False


def _taken(obj):
    try:
        return obj.Name in _watched[obj.Document.Name].taken
    except Exception:
        return False


def _only_taken_in(obj, prop):
    """The body of the sketch has what it had, in the same order, and the copies made since."""
    try:
        seen = _watched[obj.Document.Name]
        return prop == "Group" and obj.Name == seen.body and seen.in_body(obj.Document) == seen.beside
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
        if not seen.only_here(sketch.Document):
            _end("an object made")  # no-tr
            return False
        waiting = [o for o in sketch.Document.Objects if o.Name in seen.current and "Touched" in o.State]
        steps = [o for o in waiting if o.Name in seen.steps]
        same = _same_steps(sketch, seen, steps)
        back = len(same) == len(steps) and as_opened(sketch)
        if not back:
            # (its body is marked for the copies that came into it: a step computed there marks it again)
            waiting = same + [o for o in waiting if seen.taken and o.Name == seen.body]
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
    now, read = sketch_same_areas.Areas(sketch), {}
    kept = all(
        sketch_same_areas.curves_kept(seen.made_of[p], sketch_ui._content(sketch, p)) for p in ("Geometry", "ExternalGeo")
    )
    areas, same = sketch_same_areas.areas, sketch_same_areas.same
    # (a line drawn beside them has the solver look at every curve, and one it touches comes out with another last
    # digit. The areas are then compared with those the step was built from, not with the last ones: built_from)
    return [
        o
        for o in steps
        if same(seen.areas, seen.steps[o.Name], now, areas(o, sketch), rounded=kept) or built_from.same(o, sketch, read)
    ]


def finish(sketch):
    """The open sketch is about to close: computed alone first, so that then only what the change reaches is built. When
    that is much it is built here, a few steps at a time with the window alive (in_pieces_ui), else by the recompute
    FreeCAD makes as the sketch closes. In an undo step named as FreeCAD names that recompute. False: the person
    stopped it, and what is not built waits (left_waiting)."""
    from . import in_pieces, in_pieces_ui, sketch_ui, transactions

    doc = sketch.Document
    if doc.HasPendingTransaction or not doc.isTouched():  # (a step of something still going on: not ours to end)
        return True
    doc.openTransaction(RECOMPUTE_STEP)
    try:
        if _is_watched(sketch) and _watched[doc.Name].steps and "Touched" in sketch.State:
            # (FreeCAD opens the step at the first value that changes; the sketch says "Shape" before that)
            with undo_fast.uncounted(sketch):
                sketch_ui.compute_alone(sketch, rest_waits=True)
        return not in_pieces.many(doc) or in_pieces_ui.recompute(doc, tr("Finishing the sketch"))
    except Exception as exc:
        warn("sketch: %s" % exc)
        return True
    finally:
        transactions.close(doc)


@contextlib.contextmanager
def left_waiting(doc, stopped):
    """A sketch closes. `stopped`: the person has just stopped what is computed for that, and nothing is computed."""
    was = doc.RecomputesFrozen
    doc.RecomputesFrozen = was or stopped
    try:
        yield
    finally:
        doc.RecomputesFrozen = was
