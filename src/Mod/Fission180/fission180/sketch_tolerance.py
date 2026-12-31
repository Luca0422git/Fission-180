# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design built again and again stays the same design.

FreeCAD's kernel works on the shapes it is given, not on copies: where a corner of one Extrude nearly meets one of
another, both are made looser (their tolerance is raised to reach), and the corner is still the sketch's own, which is
not computed again when only a distance changes. So the next build started from the looser sketch and made it looser
still, one round for each change, Undo and Redo. In the end the flat faces of a later step
were merged wrongly: a solid with a fault in it, and every step after it in error (2026-12-28).

Before a compute, each sketch that a step about to be computed is made from, and that is looser than its own compute
left it, is computed again too. A sketch never looked at (the design was just opened) counts as exact: if it is not, that
is known once it has been computed.

FreeCAD tells of a compute that is about to begin only with a window (Gui::Document sets the hook). Without one (an AI
app, a command line) the sketches are put right just after the compute that made them looser. No Qt."""

import contextlib

try:
    import FreeCAD as App
except ImportError:  # (undo_fast's ledger is tested without FreeCAD)
    App = None

from . import in_pieces

EXACT = 1e-6
_own = {}  # {(document, sketch): how loose its own compute left it}
_alone = []  # the sketches being computed without what is made from them (alone)
_mending = {}  # design -> names of the sketches before_compute had computed too, until that compute ends
_observer = {"app": None}


def looseness(sketch):
    """The largest tolerance in what the sketch gives to the steps."""
    out = 0.0
    for name in ("Shape", "InternalShape"):
        shape = getattr(sketch, name, None)
        if shape is not None and not shape.isNull():
            out = max(out, shape.getTolerance(1))
    return out


def loosened(sketch):
    own = _own.get((sketch.Document.Name, sketch.Name), 0.0)
    return looseness(sketch) > max(EXACT, own * 1.01)


@contextlib.contextmanager
def alone(sketch):
    """A compute in this block is of `sketch` and nothing made from it: whatever else those steps are made from
    is looked at when they are computed. (Touched already then, those sketches had their steps built again too.)"""
    _alone.append(sketch)
    try:
        yield
    finally:
        _alone.pop()


def to_compute(doc):
    """The design's objects that a recompute would compute now."""
    found = {s.Name: s for s in _alone if s.Document is doc}
    if found:
        return found
    for obj in doc.Objects:
        if "Touched" in obj.State and obj.Name not in found:
            for one in [obj] + list(obj.InListRecursive):
                if one.Document.Name == doc.Name:
                    found[one.Name] = one
    return found


def makes_from_it(obj):
    """True for what builds a shape from its sketches; a Body or a component only holds them."""
    return obj.isDerivedFrom("Part::Feature") and not obj.hasExtension("App::GroupExtension")


def _edited(doc):
    if not App.GuiUp:
        return None
    import FreeCADGui as Gui

    shown = Gui.getDocument(doc.Name)
    now = shown.getInEdit() if shown is not None else None
    return getattr(getattr(now, "Object", None), "Name", None)


def loosened_under(doc, objs):
    """The loosened sketches that the steps among `objs` are made from."""
    asked, out = set(), []
    for obj in filter(makes_from_it, objs):
        for sketch in obj.OutList:
            if sketch.Name in asked or not sketch.isDerivedFrom("Sketcher::SketchObject"):
                continue
            asked.add(sketch.Name)
            if sketch.Document.Name == doc.Name and sketch.isValid() and loosened(sketch):
                out.append(sketch)
    return out


def before_compute(doc):
    """Have the loosened sketches of the steps about to be computed computed too; returns them."""
    _mending.pop(doc.Name, None)
    computed = to_compute(doc)
    edited = _edited(doc) if computed else None
    out = [s for s in loosened_under(doc, computed.values()) if s.Name not in computed and s.Name != edited]
    for sketch in out:
        _mending.setdefault(doc.Name, set()).add(sketch.Name)
        sketch.touch()
    return out


def mending(obj):
    """True for a sketch that is computed only to be exact again: nothing about it changed."""
    names = _mending.get(obj.Document.Name)
    return bool(names) and obj.Name in names


def after_compute(doc, names):
    """Without a window: the sketches under the steps just computed (`names`) and under the steps those
    are built on (a corner of the first step reaches through all of them) are exact again."""
    under = {}
    for obj in filter(None, map(doc.getObject, names)):
        if makes_from_it(obj):
            under.update((one.Name, one) for one in [obj] + list(obj.OutListRecursive))
    for sketch in loosened_under(doc, under.values()):
        sketch.recompute()  # (it alone: what stands on it is right as it is)
        sketch.purgeTouched()


class _Watch:
    def __init__(self):
        self.computed = {}  # {document: names of what the running compute made}

    def slotBeforeRecomputeDocument(self, doc):
        try:
            if not in_pieces.later(doc):  # (the first piece looked at all that waits)
                before_compute(doc)
        except Exception as exc:
            from . import warn

            warn("sketches before a compute: %s" % exc)

    def slotRecomputedObject(self, obj):
        try:
            if obj.isDerivedFrom("Sketcher::SketchObject"):
                _own[obj.Document.Name, obj.Name] = looseness(obj)
                _mending.get(obj.Document.Name, set()).discard(obj.Name)
            elif not App.GuiUp:
                self.computed.setdefault(obj.Document.Name, set()).add(obj.Name)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        if in_pieces.unfinished(doc):
            return
        _mending.pop(doc.Name, None)
        try:
            names = self.computed.pop(doc.Name, None)
            if names:
                after_compute(doc, names)
        except Exception as exc:
            from . import warn

            warn("sketches after a compute: %s" % exc)

    def slotDeletedDocument(self, doc):
        for key in [k for k in _own if k[0] == doc.Name]:
            del _own[key]
        self.computed.pop(doc.Name, None)
        _mending.pop(doc.Name, None)


def install():
    """Watch every design (once)."""
    if _observer["app"] is None:
        _observer["app"] = _Watch()
        App.addDocumentObserver(_observer["app"])
