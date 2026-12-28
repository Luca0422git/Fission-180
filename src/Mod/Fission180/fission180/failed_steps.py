# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step in error is not built again before something about it changes.

FreeCAD leaves a step it could not compute "Touched", so every later recompute, of anything in the
design, tries it again (1 to 2 s for one pipe that OpenCASCADE cannot make), and everything that
stands on it with it. As in Fusion it is tried again when there is a reason: a value of its own
or something it is built on changed (FreeCAD marks it then), after an Undo or Redo, once the design
was saved and opened again, and by Compute All.

timeline_ops.settle puts the steps it has just worked out to rest (rest): they stay in error
("Invalid"), red, with their reason. FreeCAD forgets the reasons of all steps when a recompute
starts, so the reason is kept here (why); a saved file carries it in Document.Meta. No GUI code."""

import json

import FreeCAD as App

NOTE = "Fission180.FailedSteps"  # Document.Meta: {step: why it failed}
NO_REASON = ("", "Error")  # (what FreeCAD says of a step it did not try in this recompute)
RESULTS = ("Shape", "AddSubShape", "SuppressedShape", "PreviewShape")  # made, not chosen

_tried = {}  # design -> names of steps that failed with all they hold now
_resting = {}  # design -> {step: why it failed}


def _failed(obj):
    return "Invalid" in obj.State


def _said(obj):
    text = (obj.getStatusString() or "").strip()
    return "" if text in NO_REASON else text


def recomputed(doc):
    """FreeCAD recomputed `doc`: which steps it tried in vain just now. (One behind another failed
    step, or one left out, is in error from before, and has no reason.)"""
    names = set()
    for obj in doc.Objects:
        state = obj.State
        if "Invalid" in state and "Touched" in state and _said(obj):
            names.add(obj.Name)
    _tried[doc.Name] = names


def tried(obj):
    """`obj` was computed by itself just now and failed."""
    _tried.setdefault(obj.Document.Name, set()).add(obj.Name)


def was_tried(obj):
    """True when `obj` failed with all it holds now: no change of it waits to be computed."""
    return obj.Name in _tried.get(obj.Document.Name, ())


def changed(obj, prop):
    """A property of `obj` changed: it is to be tried again."""
    names = _tried.get(obj.Document.Name)
    if names and prop not in RESULTS and obj.Name in names and not obj.Document.Recomputing:
        names.discard(obj.Name)


def rest(objs):
    """The steps `objs` that failed with all they hold now wait for a change."""
    for obj in objs:
        try:
            if _failed(obj) and "Touched" in obj.State and was_tried(obj):
                kept = _resting.setdefault(obj.Document.Name, {})
                kept[obj.Name] = _said(obj) or kept.get(obj.Name, "")
                obj.purgeTouched()
        except Exception:
            continue


def why(obj):
    """obj.getStatusString(), and for a step at rest the reason it failed for."""
    text = obj.getStatusString() or ""
    if text.strip() in NO_REASON and _failed(obj):
        return _resting.get(obj.Document.Name, {}).get(obj.Name) or text
    return text


def wake(doc):
    """The steps at rest are tried again in the next recompute."""
    gui_doc = modified = None
    if App.GuiUp:
        import FreeCADGui as Gui

        gui_doc = Gui.getDocument(doc.Name)
        modified = gui_doc.Modified if gui_doc is not None else None
    woken = False
    for name in _resting.get(doc.Name, ()):
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and "Touched" not in obj.State:
            obj.touch()
            woken = True
    if woken and modified is False:
        gui_doc.Modified = False  # (to try a step again is no change of the design)


def saving(doc):
    """`doc` is about to be written to a file: the reasons go along."""
    kept = {}
    for name, reason in _resting.get(doc.Name, {}).items():
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and reason:
            kept[name] = reason
    said = json.dumps(kept, sort_keys=True) if kept else ""
    if doc.Meta.get(NOTE, "") != said:
        meta = {key: value for key, value in doc.Meta.items() if key != NOTE}
        if said:
            meta[NOTE] = said
        doc.Meta = meta


def opened(doc):
    """`doc` was read from its file: its steps in error are tried in its next recompute."""
    try:
        kept = json.loads(doc.Meta.get(NOTE, "") or "{}")
    except ValueError:
        kept = {}
    waiting = {obj.Name: str(kept.get(obj.Name, "")) for obj in doc.Objects if _failed(obj)}
    if waiting:
        _resting[doc.Name] = waiting
        wake(doc)


def forget(doc_name):
    """The design `doc_name` closed."""
    _tried.pop(doc_name, None)
    _resting.pop(doc_name, None)
