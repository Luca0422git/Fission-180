# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z in an open sketch back to how it opened: Finish Sketch then has nothing to build.

An Undo in an open sketch computes the sketch alone, and what is made from it waits for Finish Sketch
(sketch_ui.compute_alone). Once the sketch is again as it was when it opened, it says what all that was
built from, and nothing has to wait: a line drawn in an early sketch of a big design, Ctrl+Z and Finish
Sketch built every step after it again.

That is so only when nothing else changed since. From the moment the sketch opens the documents are watched:
another object's property (but those that feed no shape), anything computed besides the sketch, an object
made or deleted, a property of the sketch that is not compared here. After any of these there is no more to
say about this sketch until it opens again, and what waits is computed as before.

No Qt."""

import FreeCAD as App

from . import undo_fast, warn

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
WORKED_OUT = ("Shape", "InternalShape", "FullyConstrained")

_watched = {}  # design name: (sketch name, {property: its saved form}, names of what was up to date)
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
        return _watched.get(obj.Document.Name, ("",))[0] == obj.Name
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
        doc = sketch.Document
        current = {o.Name for o in doc.Objects if "Touched" not in o.State and "Invalid" not in o.State}
        _watched[doc.Name] = (sketch.Name, _made_of(sketch), current)
    except Exception as exc:
        _watched.clear()
        warn("sketch: %s" % exc)


def watching(doc):
    return doc.Name in _watched


def as_opened(sketch):
    """True when `sketch` is made of what it was made of when it opened, and nothing else changed since."""
    from . import sketch_ui

    try:
        name, was, _current = _watched.get(sketch.Document.Name, ("", None, None))
        if name != sketch.Name:
            return False
        now = _made_of(sketch)
        return now.keys() == was.keys() and all(sketch_ui._same_but_noise(was[p], now[p]) for p in was)
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False


def settle(sketch):
    """The open sketch was computed after an Undo. True when it is again as it opened and nothing else
    changed: what waited for it alone is right as it stands and waits no more."""
    try:
        if "Touched" in sketch.State or not sketch.isValid() or not as_opened(sketch):
            return False
        current = _watched[sketch.Document.Name][2]
        for obj in sketch.Document.Objects:
            if obj.Name in current and "Touched" in obj.State and "Invalid" not in obj.State:
                obj.purgeTouched()
        return True
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False
