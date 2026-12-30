# SPDX-License-Identifier: LGPL-2.1-or-later
"""The watchers of ours that FreeCAD does not call for each value it reads from a file (`quietWhileRestoring`, core patch
88) leave a design as they do when they are called for each: right after the opening, after everything was computed
again, and after an edit and its Undo (real FreeCAD, no window; Fission180Tests/unit/test_core_patches_freecad.py runs
it). A program without that patch calls them: there the calls are held back here, so it checks the same.

The designs: some fixtures (main(every=True): all), a design that takes from another file (both are opened together), one
with a step in error, one with nothing left of its body, a pattern with a step on one of its copies, and one that is
read again (Revert).

Prints "quiet check BAD <what>" for every failed check and "quiet check done <n>".
"""

import gc
import glob
import os
import sys
import tempfile

import FreeCAD as App

from Fission180Tests.headless.core_patches_check import built

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(os.path.dirname(HERE), "fixtures")
SLOTS = ("slotChangedObject", "slotBeforeChangeObject")
QUICK = ("beta5", "beta6_0_1", "pattern_bodies", "arc_midpoint")
KNOWS = built("2026/12/30 17:00")
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nquiet check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _reading(obj):
    doc = obj.Document
    return doc.Restoring and not getattr(doc, "Importing", False)


class Calls:
    """Our quiet watchers, told of what is read (`told`) or not. Counts what they are told while a file is read."""

    def __init__(self, told):
        self.told, self.count = told, 0
        self.watchers = [one for one in gc.get_objects() if getattr(type(one), "quietWhileRestoring", False) is True]

    def _slot(self, slot):
        def call(obj, prop):
            if _reading(obj):
                if not self.told and not KNOWS:
                    return None  # (what the patch does)
                self.count += 1
            return slot(obj, prop)

        return call

    def __enter__(self):
        for one in self.watchers:
            App.removeDocumentObserver(one)
            one.quietWhileRestoring = not self.told
            for name in SLOTS:
                if hasattr(type(one), name):
                    setattr(one, name, self._slot(getattr(one, name)))
            App.addDocumentObserver(one)
        return self

    def __exit__(self, *exc):
        for one in self.watchers:
            App.removeDocumentObserver(one)
            for name in ("quietWhileRestoring",) + SLOTS:
                vars(one).pop(name, None)
            App.addDocumentObserver(one)
        return False


# -- what a design is ------------------------------------------------------------------------------
def _short(value):
    if hasattr(value, "ShapeType") or hasattr(value, "isNull") and hasattr(value, "Faces"):
        if value.isNull():
            return "no shape"
        box = value.BoundBox
        size = [round(x, 4) for x in (value.Area, box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]
        return [value.ShapeType, len(value.Faces), len(value.Edges), len(value.Vertexes)] + size
    if hasattr(value, "Name") and hasattr(value, "Document"):
        return value.Name
    if isinstance(value, (list, tuple)):
        return [_short(one) for one in value]
    if isinstance(value, (set, frozenset)):
        return sorted(str(_short(one)) for one in value)
    if isinstance(value, dict):
        return sorted((str(key), _short(one)) for key, one in value.items())
    text = repr(value)
    return "an object" if " at 0x" in text or "object at" in text else text


def _design(doc):
    """{(object, property): value} and what FreeCAD says of each object."""
    all_ = {}
    for obj in doc.Objects:
        all_[obj.Name, "State"] = [sorted(obj.State), obj.isValid(), obj.getStatusString()]
        for prop in obj.PropertiesList:
            try:
                all_[obj.Name, prop] = _short(getattr(obj, prop))
            except Exception as exc:
                all_[obj.Name, prop] = "not readable: %s" % type(exc).__name__
    all_["steps", ""] = [doc.UndoCount, doc.RedoCount, sorted(o.Name for o in doc.Objects)]
    return all_


def _kept(doc):
    """What the watchers keep of a design."""
    from fission180 import failed_steps, pattern_copies, picks, undo_fast

    name = doc.Name
    ledger = undo_fast._ledgers.get(name)
    ledger = {} if ledger is None else {"undo, %s" % key: _short(value) for key, value in vars(ledger).items()}
    failed = (failed_steps._tried, failed_steps._since, failed_steps._moved, failed_steps._resting, failed_steps._woken)
    return {
        **ledger,
        "failed": [_short(kept.get(name)) for kept in failed],
        "picked again": sorted(key for key in pattern_copies._PICKED_AGAIN if key[0] == name),
        "chosen": sorted(key for key in picks._CHOSEN if key[0] == name),
        "earlier": sorted(key for key in picks._EARLIER if key[0] == name),
    }


def _compute(doc):
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()


def _edit(doc):
    """The first plain length there is, a tenth longer."""
    for obj in doc.Objects:
        for prop in ("Length", "Radius", "Size", "Height"):
            if prop in obj.PropertiesList and not getattr(obj, "ExpressionEngine", None):
                value = getattr(obj, prop)
                if hasattr(value, "Value") and value.Value > 0:
                    doc.openTransaction("Edit")
                    setattr(obj, prop, value.Value * 1.1)
                    doc.recompute()
                    doc.commitTransaction()
                    return True
    return False


def _story(path, told, again=False):
    """[(when, the design, what is kept of it)], how often the watchers were told while a file was read, and of how many
    objects."""
    with Calls(told) as calls:
        doc = App.openDocument(path)
        doc.UndoMode = 1
        if again:
            _edit(doc)
            doc.restore()
        others = [one for one in App.listDocuments().values() if one is not doc]
        count, found = calls.count, []

        def look(when):
            found.append((when, [_design(one) for one in [doc] + others], [_kept(one) for one in [doc] + others]))

        look("opened")
        if _edit(doc):
            look("edited")
            doc.undo()
            doc.recompute()
            look("undone")
        for one in [doc] + others:
            _compute(one)
        look("computed")
        for one in [doc] + others:
            App.closeDocument(one.Name)
    return found, count, len(calls.watchers)


def _compare(name, path, again=False):
    told, calls, watchers = _story(path, True, again)
    quiet, few, _same = _story(path, False, again)
    _print(watchers >= 3 and calls > 0 and few == 0, "%s: not told of what is read" % name, (watchers, calls, few))
    for (when, was, kept), (_when, now, kept_now) in zip(told, quiet):
        apart = [
            (key, one.get(key), other.get(key))
            for one, other in zip(was, now)
            for key in {**one, **other}
            if one.get(key) != other.get(key)
        ]
        _print(not apart and len(was) == len(now), "%s, %s: the same design" % (name, when), str(apart[:3])[:600])
        apart = [
            (key, one.get(key), other.get(key))
            for one, other in zip(kept, kept_now)
            for key in {**one, **other}
            if one.get(key) != other.get(key)
        ]
        _print(not apart, "%s, %s: the same is kept of it" % (name, when), str(apart)[:1200])


# -- designs made here -----------------------------------------------------------------------------
def _saved(doc, folder):
    path = os.path.join(folder, doc.Name + ".FCStd")
    doc.saveAs(path)
    return path


def _made(folder):
    from Fission180Tests.headless.copy_picks_reopened_check import Design

    one = Design(4, 3, [(3, 2), (0, 1)], False, "OnACopy")
    yield "a step on a pattern's copy", _saved(one.doc, folder)
    one.set(Quantity=2)
    yield "the same without that copy", _saved(one.doc, folder)
    one.chamfer.Size = 30
    one.doc.recompute()
    yield "a step in error", _saved(one.doc, folder)
    one.close()

    doc = App.newDocument("NothingLeft")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    box.Suppressed = True
    doc.recompute()
    body.touch()
    yield "nothing left of a body", _saved(doc, folder)
    App.closeDocument(doc.Name)

    source = App.newDocument("Source")
    body = source.addObject("PartDesign::Body", "Body")
    body.newObject("PartDesign::AdditiveBox", "Box")
    source.recompute()
    _saved(source, folder)
    user = App.newDocument("User")
    _saved(user, folder)  # (FreeCAD links files only)
    link = user.addObject("App::Link", "Link")
    link.LinkedObject = body
    binder = user.addObject("PartDesign::SubShapeBinder", "Binder")
    binder.Support = [(body, ("Face6",))]
    user.recompute()
    yield "a design that takes from another file", _saved(user, folder)
    App.closeDocument("User")
    App.closeDocument("Source")


def main(every=False):
    """`every`: all the fixtures (some minutes)."""
    from fission180.ai import headless

    headless.HeadlessHost()  # (the watchers, as in the program)
    folder = tempfile.mkdtemp()
    designs = list(_made(folder))
    designs += [
        (os.path.basename(path), path) for path in sorted(glob.glob(os.path.join(FIXTURES, "*.FCStd")))
        if "damaged" not in path and (every or any(word in path for word in QUICK))
    ]
    for name, path in designs:
        try:
            _compare(name, path)
        except Exception:
            import traceback

            _print(False, "%s ran" % name, " | ".join(traceback.format_exc().split("\n")[-8:]))
            for open_ in list(App.listDocuments()):
                App.closeDocument(open_)
    _compare("read again", designs[0][1], again=True)
    print("\nquiet check done %d" % _count[0], flush=True)
    sys.stdout.flush()
