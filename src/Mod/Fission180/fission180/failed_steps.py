# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step in error that stands in a design is not built again before something about it changes.

FreeCAD leaves a step it could not compute "Touched", so every later recompute, of anything in the
design, tries it again (1 to 2 s for one pipe that OpenCASCADE cannot make), and everything that
stands on it with it. As in Fusion it is tried again when there is a reason: a value of its own
or something it is built on changed (FreeCAD marks it then), after a Cancel that put such a thing back, and by
Compute All. Once more when the design was saved and opened again, where it could come out otherwise: in another
version of the program, after a change that was not computed before the design was saved, or for a step that is a
Python program (it may read more than the design holds). Any other one would fail for the same reason after the
same work, at every opening, so the file says that it was tried (_stays_as_it_is). A design that is opened and not
saved says it for another version for ever: this computer keeps in mind what came out at its first opening (remember).

timeline_ops.settle puts such steps to rest (rest): they stay in error ("Invalid"), red, with their
reason. Only once something else was done in the design since the step failed, and never while a
dialog or an undo step is open: until then FreeCAD tries it with every recompute, as it always did, which
the dialogs, the previews and the AI's steps count on. (A first version rested them at once: a
dialog looking for the largest angle that fits read "Error" for a reason, 2026-12-28.) One that was in error
when the design was opened, and is none of the open dialog's own, rests as soon as it was tried once: each
preview of the first dialog, and every Cancel after it, took a second longer for it (2026-12-29). So does one
that failed in an earlier undo step, once a dialog opens for something else (rest_beside), and one that an Undo,
a Redo or a Cancel puts back as it was when it had failed (stood).

FreeCAD forgets the reasons of all steps when a recompute starts, so the last one is kept here: read
it with why(), not getStatusString(). A saved file carries them in Document.Meta. No GUI code."""

import hashlib
import itertools
import json
import os

import FreeCAD as App

NOTE = "Fission180.FailedSteps"  # Document.Meta: {step: why it failed}
TRIED = "Fission180.FailedStepsTried"  # Document.Meta: {"by": _maker(), "steps": those that failed with all they hold}
NO_REASON = ("", "Error")  # (what FreeCAD says of a step it did not try in this recompute)
RESULTS = ("Shape", "AddSubShape", "SuppressedShape", "PreviewShape", "_ElementMapVersion")  # made, not chosen
LOOKS = ("Visibility", "Label", "Label2", "ShapeMaterial")  # nothing to compute

_tried = {}  # design -> names of steps that failed with all they hold now
_reasons = {}  # design -> {step: why it failed}
_resting = {}  # design -> names of the steps at rest
_woken = {}  # design -> names of the steps the last wake() took from their rest, nothing done since
_done = {}  # design -> how many undo steps were made, undone or redone in it
_since = {}  # design -> {step: _done when the undo step it failed in is closed}
_moved = {}  # design -> names of all that changed since its last undo step was closed (while a step is in error)
_places = {}  # design -> {step: where it was when it failed}
_NUMBERS = itertools.count(1)
_last = {}  # design -> {object: when it changed last} (while a step is in error)
_tried_at = {}  # design -> {step: when it was tried last}
FROM_FILE = -1  # (in _since) it failed before the design was saved
_not_tried = {}  # design -> {step: why FreeCAD was not let try it}, where it says something else (blend_beside)


def _failed(obj):
    return "Invalid" in obj.State


def not_tried(obj, why):
    """FreeCAD is not let compute `obj` now (blend_beside), and says something of its own about that. "": it is."""
    kept = _not_tried.setdefault(obj.Document.Name, {})
    if why:
        kept[obj.Name] = why
    else:
        kept.pop(obj.Name, None)


def _status(obj):
    """What FreeCAD says of a step in error, or in its place why it was not let try it. (One of NO_REASON: it did not
    come to it this time, so what was not tried once says nothing of what the step holds now.)"""
    text = (obj.getStatusString() or "").strip()
    return text if text in NO_REASON else _not_tried.get(obj.Document.Name, {}).get(obj.Name) or text


def _said(obj):
    text = _status(obj)
    return "" if text in NO_REASON else text


def _busy(doc):
    """A dialog or an undo step is open (an open sketch is none: it builds no step)."""
    if doc.HasPendingTransaction or App.getActiveTransaction():
        return True
    if not App.GuiUp:
        return False
    import FreeCADGui as Gui

    gui_doc = Gui.getDocument(doc.Name)
    edited = gui_doc.getInEdit() if gui_doc is not None else None
    if edited is not None and edited.Object.isDerivedFrom("Sketcher::SketchObject"):
        return False
    return bool(Gui.Control.activeDialog())


def _note(obj):
    """`obj` was computed just now and failed."""
    name, doc = obj.Name, obj.Document
    _tried.setdefault(doc.Name, set()).add(name)
    _tried_at.setdefault(doc.Name, {})[name] = next(_NUMBERS)
    said = _said(obj)
    if said:
        _reasons.setdefault(doc.Name, {})[name] = said
    since = _since.setdefault(doc.Name, {})
    resting = _resting.setdefault(doc.Name, set())
    if name in resting:  # (there was a reason to try it: it failed anew)
        resting.discard(name)
        if since.get(name, 0) < _done.get(doc.Name, 0):  # (else only a dialog let it rest: rest_beside)
            since.pop(name, None)
    open_ = 1 if doc.HasPendingTransaction else 0
    since.setdefault(name, _done.get(doc.Name, 0) + open_)
    _places.setdefault(doc.Name, {})[name] = getattr(obj, "Placement", None)


def recomputed(doc):
    """FreeCAD recomputed `doc`: which steps it tried in vain just now. (One behind another failed
    step, or one left out, is in error from before, and has no reason. It was tried with all it holds only when
    nothing it is built on changed since: the previews of a dialog leave out what comes after its step.)"""
    before, _tried[doc.Name] = _tried.get(doc.Name, ()), set()
    _woken.pop(doc.Name, None)
    for obj in doc.Objects:
        state = obj.State
        if "Invalid" in state and "Touched" in state and _said(obj):
            _note(obj)
    for name in set(before) - _tried[doc.Name]:
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and _built_on_the_same(obj):
            _tried[doc.Name].add(name)


def _built_on_the_same(obj):
    """Nothing the step in error `obj` is built on changed since it was tried last."""
    last, tried = _last.get(obj.Document.Name, {}), _tried_at.get(obj.Document.Name, {}).get(obj.Name, 0)
    return all(last.get(other.Name, 0) < tried for other in obj.OutListRecursive)


def tried(obj):
    """`obj` was computed by itself just now and failed."""
    _note(obj)


def was_tried(obj):
    """True when `obj` failed with all it holds now: no change of it waits to be computed."""
    return obj.Name in _tried.get(obj.Document.Name, ())


def from_file(obj):
    """`obj` was in error when its design was opened, and nothing about it changed since."""
    return _since.get(obj.Document.Name, {}).get(obj.Name) == FROM_FILE


def done(doc):
    """An undo step of `doc` was closed, undone or redone."""
    _done[doc.Name] = _done.get(doc.Name, 0) + 1
    _moved.pop(doc.Name, None)


def undone(doc):
    """An undo step of `doc` was undone or redone. A step in error that was tried in it, for nothing that changed
    in it, has back what that trial made (its Placement, what it adds): FreeCAD takes that for a change, tried the
    step in the next undo step, and so on: every second command of a design with a red step computed it again."""
    moved = _moved.get(doc.Name, set())
    for name in list(_since.get(doc.Name, ())):
        obj = doc.getObject(name)
        if obj is None or name in moved or not (_failed(obj) and "Touched" in obj.State):
            continue
        if moved.isdisjoint(o.Name for o in obj.OutListRecursive):
            _resting.setdefault(doc.Name, set()).add(name)
            obj.purgeTouched()
    done(doc)


def changed(obj, prop):
    """A property of `obj` changed: it is to be tried again."""
    if prop in LOOKS:
        return
    doc = obj.Document
    since = _since.get(doc.Name)
    if since and obj.Name in since:
        if prop in RESULTS:
            return
        if prop == "Placement" and obj.Placement == _places.get(doc.Name, {}).get(obj.Name):
            return  # (it is worked out each time the step is tried, and a Cancel puts it back)
    if since:
        _moved.setdefault(doc.Name, set()).add(obj.Name)
        _last.setdefault(doc.Name, {})[obj.Name] = next(_NUMBERS)
    if prop in RESULTS:
        return
    if since and obj.Name in since and not doc.Recomputing:
        since.pop(obj.Name)
        _tried.get(doc.Name, set()).discard(obj.Name)
        _woken.get(doc.Name, set()).discard(obj.Name)


def rest(objs):
    """The steps `objs` that failed with all they hold now, and before the last thing done in the
    design, wait for a change."""
    for obj in objs:
        try:
            doc = obj.Document
            since = _since.get(doc.Name, {}).get(obj.Name)
            if since is None or _done.get(doc.Name, 0) <= since:
                continue
            if _busy(doc) and not (since == FROM_FILE and _beside_the_dialog(obj)):
                continue
            if _failed(obj) and "Touched" in obj.State and was_tried(obj):
                _resting.setdefault(doc.Name, set()).add(obj.Name)
                obj.purgeTouched()
        except Exception:
            continue


def rest_beside(doc, step):
    """A dialog opens for `step` (None: a new one, or an operation of the timeline), before its undo step: the steps
    that failed in an earlier one, with all they hold now, wait for a change, but for `step` and what it is built on.
    (An OK that changed something under one tried it, and the next OK, of another part, tried it again.)"""
    own = set() if step is None else {step.Name} | {obj.Name for obj in step.OutListRecursive}
    for name, since in _since.get(doc.Name, {}).items():
        obj = doc.getObject(name)
        if obj is None or name in own or since > _done.get(doc.Name, 0) or not was_tried(obj):
            continue
        if _failed(obj) and "Touched" in obj.State:
            _resting.setdefault(doc.Name, set()).add(name)
            obj.purgeTouched()


def standing(doc, names):
    """{step: why it failed, or None when a change of it, or of what it is built on, was not computed yet} of the
    steps in error `names`."""
    said = _reasons.get(doc.Name, {})
    return {name: said.get(name, "") if was_tried(doc.getObject(name)) else None for name in names}


def stood(obj, reason):
    """An Undo, a Redo or a Cancel put `obj` and all it is built on back as they were when it had failed for `reason`:
    it would only fail again."""
    name, doc = obj.Name, obj.Document
    since = _since.setdefault(doc.Name, {})
    since[name] = min(since.get(name, 0), _done.get(doc.Name, 0))
    _tried.setdefault(doc.Name, set()).add(name)
    _tried_at.setdefault(doc.Name, {})[name] = next(_NUMBERS)
    _reasons.setdefault(doc.Name, {})[name] = reason
    _places.setdefault(doc.Name, {})[name] = getattr(obj, "Placement", None)
    _resting.setdefault(doc.Name, set()).add(name)
    obj.purgeTouched()


def _beside_the_dialog(obj):
    """A dialog of ours is open, and `obj` is neither its step nor one it is built on."""
    if not App.GuiUp:
        return False
    from . import preview

    own = preview.dialog_steps(obj.Document)
    return own is not None and obj.Name not in own


def rest_again(doc):
    """A dialog that changed nothing was cancelled: the steps its Cancel woke rest as before it opened,
    also while the dialog is still on its way out."""
    for name in _woken.pop(doc.Name, ()):
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and "Touched" in obj.State:
            _resting.setdefault(doc.Name, set()).add(name)
            obj.purgeTouched()


def at_rest(obj):
    return (
        obj.Name in _resting.get(obj.Document.Name, ()) and _failed(obj) and "Touched" not in obj.State
    )


def why(obj):
    """obj.getStatusString(), and the reason a step in error failed for when FreeCAD did not try it
    this time (or tried it with a change that was undone since: stood)."""
    text = _status(obj) if _failed(obj) else obj.getStatusString() or ""
    if at_rest(obj):
        return _reasons.get(obj.Document.Name, {}).get(obj.Name) or text
    if text.strip() in NO_REASON and _failed(obj):
        return _reasons.get(obj.Document.Name, {}).get(obj.Name) or text
    return text


def wake(doc):
    """The steps at rest are tried again in the next recompute (once: they rest again after it)."""
    _wake(doc, set(_resting.pop(doc.Name, ())))


def cancelled(doc):
    """An undo step was given up. What it changed is as it was, so a step in error is tried again only
    when it, or something it is built on, was changed in it: one that was tried in it for nothing else
    has its shape put back, which FreeCAD takes for a change."""
    moved, now = _moved.pop(doc.Name, set()), _done.get(doc.Name, 0)
    since, resting = _since.get(doc.Name, {}), _resting.get(doc.Name, set())
    again = set()
    for name in resting | set(since):
        obj = doc.getObject(name)
        if name in since:
            since[name] = min(since[name], now)  # (the undo step it failed in is none after all)
        if obj is None or name in moved or not moved.isdisjoint(o.Name for o in obj.OutListRecursive):
            again.add(name)
        elif _failed(obj) and "Touched" in obj.State and since.get(name) == FROM_FILE:
            resting.add(name)
            _resting[doc.Name] = resting
            obj.purgeTouched()
    resting -= again
    _wake(doc, again)


def _wake(doc, names):
    gui_doc = modified = None
    if App.GuiUp:
        import FreeCADGui as Gui

        gui_doc = Gui.getDocument(doc.Name)
        modified = gui_doc.Modified if gui_doc is not None else None
    woken = _woken[doc.Name] = set()
    for name in names:
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and "Touched" not in obj.State:
            obj.touch()
            woken.add(name)
    if woken and modified is False:
        gui_doc.Modified = False  # (to try a step again is no change of the design)


def _maker():
    """What a compiled step comes out of beside what the design holds: this program, FreeCAD's compiled part,
    OpenCASCADE and the kind of computer."""
    import sys

    import Part

    from . import __version__

    return " | ".join([__version__, " ".join(App.Version()), Part.OCC_VERSION, sys.platform])


def saving(doc):
    """`doc` is about to be written to a file: the reasons go along, and which steps were tried with all they hold."""
    kept, sure = {}, []
    for name, reason in _reasons.get(doc.Name, {}).items():
        obj = doc.getObject(name)
        if obj is not None and _failed(obj) and reason:
            kept[name] = reason
            if (at_rest(obj) or was_tried(obj)) and not hasattr(obj, "Proxy"):
                sure.append(name)
    notes = {
        NOTE: json.dumps(kept, sort_keys=True) if kept else "",
        TRIED: json.dumps({"by": _maker(), "steps": sorted(sure)}, sort_keys=True) if sure else "",
    }
    if any(doc.Meta.get(key, "") != said for key, said in notes.items()):
        meta = {key: value for key, value in doc.Meta.items() if key not in notes}
        meta.update((key, said) for key, said in notes.items() if said)
        doc.Meta = meta


def _note_of(doc, key):
    try:
        found = json.loads(doc.Meta.get(key, "") or "{}")
        return found if isinstance(found, dict) else {}
    except ValueError:
        return {}


KEPT = 40  # so many designs are kept in mind on this computer, the last ones opened


def _mind():
    return os.path.join(App.getUserAppDataDir(), "Fission180", "failed-steps.json")


def _in_mind():
    """[{"file": which one, "is": its size and time, "by": _maker(), "steps": {step: why it failed}}]"""
    try:
        with open(_mind(), "r", encoding="utf-8") as handle:
            found = json.load(handle)
        return [one for one in found if isinstance(one, dict) and isinstance(one.get("steps"), dict)]
    except (OSError, ValueError, TypeError):
        return []


def _file_of(doc):
    """{"file", "is", "by"} of the file `doc` was read from. None without one, and where the design is not what the
    file holds (a recovered one has the name of a file it was not read from; FreeCAD marks it as changed)."""
    if App.GuiUp:
        import FreeCADGui as Gui

        gui_doc = Gui.getDocument(doc.Name)
        if gui_doc is None or gui_doc.Modified:
            return None
    try:
        found = os.stat(doc.FileName)
    except (OSError, ValueError):
        return None
    name = hashlib.sha256(os.path.abspath(doc.FileName).encode("utf-8", "surrogatepass")).hexdigest()
    return {"file": name, "is": [found.st_size, found.st_mtime_ns], "by": _maker()}


def _tried_here(doc):
    """{step: why it failed} of the steps this version tried in vain on this computer, in this very file."""
    which = _file_of(doc)
    for one in _in_mind() if which else ():
        if all(one.get(key) == said for key, said in which.items()):
            return one["steps"]
    return {}


def remember(doc):
    """`doc` was opened just now and what waited in it was computed, nothing else was done. The next opening of the
    same file does not try the steps that failed: they hold the same, and would fail again."""
    since, said = _since.get(doc.Name, {}), _reasons.get(doc.Name, {})
    steps = {}
    for name in since:
        obj = doc.getObject(name)
        if since[name] == FROM_FILE and obj is not None and at_rest(obj) and not hasattr(obj, "Proxy"):
            steps[name] = said.get(name, "")
    note = _note_of(doc, TRIED)
    if not steps or note.get("by") == _maker() and set(steps) <= set(note.get("steps", ())):
        return
    which = _file_of(doc)
    if which is None:
        return
    before = _tried_here(doc)
    if set(steps) <= set(before):
        return
    from . import versions

    others = [one for one in _in_mind() if one.get("file") != which["file"]]
    kept = [dict(which, steps={**before, **steps})] + others[: KEPT - 1]
    versions.atomic_write_text(_mind(), json.dumps(kept, sort_keys=True))


def _stays_as_it_is(doc, waiting):
    """{step: why it failed} of those of the steps in error `waiting` that would only fail again: this same version
    tried them in vain with all they hold. (Where something they are built on still waits to be computed, FreeCAD
    marks them once it was.)"""
    note = _note_of(doc, TRIED)
    if note.get("by") == _maker():
        tried_ = dict.fromkeys(note.get("steps", ()), "")
    else:
        tried_ = _tried_here(doc)
    sure = {name: str(tried_[name] or waiting[name]) for name in waiting if name in tried_}
    before = _since.get(doc.Name)
    if before is not None:  # (opened() ran before: a change takes a step out)
        sure = {name: said for name, said in sure.items() if name in before}
    return sure


def opened(doc):
    """`doc` was read from its file: its steps in error are tried in its next recompute, but for those that would
    only fail again."""
    kept = _note_of(doc, NOTE)
    waiting = {obj.Name: str(kept.get(obj.Name, "")) for obj in doc.Objects if _failed(obj)}
    if waiting:
        sure = _stays_as_it_is(doc, waiting)
        _reasons[doc.Name] = {**waiting, **sure}
        _resting[doc.Name] = set(sure)
        _since[doc.Name] = dict.fromkeys(waiting, FROM_FILE)
        for name in sure:
            doc.getObject(name).purgeTouched()
        _wake(doc, set(waiting) - set(sure))


def forget(doc_name):
    """The design `doc_name` closed."""
    for kept in (_tried, _reasons, _resting, _woken, _done, _since, _moved, _places, _last, _tried_at, _not_tried):
        kept.pop(doc_name, None)
