# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design of an earlier version whose part was moved after a step that uses it, and saved before anything was
computed (other_than_saved.py), in real FreeCAD without a window. For every kind of step of stood_check:

  untouched  opened and computed twice: nothing is said
  moved      opened: nothing is said yet. Computed: the steps that came out otherwise say so, the others do not;
             timeline_ops.problem has the words, and they stay with the next Compute All
  undo       the old shape back: nothing more is said; Redo: said again
  changed    a value of the step was changed as well, or the part it uses: nothing is said (that may be why)
  cured      what the words tell to do gives the old shape, and nothing is said any more

Prints "other ok|BAD <what>", then "other done <n>"."""

import os
import tempfile

import FreeCAD as App

from . import stood_check

V = App.Vector
BY = (3, -2, 4)
_count = [0]
_said = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("other %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _saved(kind, folder, moved):
    """The design as an earlier version left it: no notes. -> the world, open again from its file."""
    from fission180 import doc_opened, stood

    w = stood_check.World(kind)
    names = [obj.Name for obj in (w.holder, w.block, w.lid, w.plate, w.watched, w.moves)]
    if moved:
        with stood.stays_put():
            w.moves.Placement = App.Placement(V(*BY), App.Rotation()).multiply(w.moves.Placement)
        stood._pending.pop(w.doc.Name, None)
    path = os.path.join(folder, "%s %s.FCStd" % (kind, moved))
    w.doc.saveAs(path)
    w.close()
    w.doc = App.openDocument(path)
    doc_opened._run(w.doc)  # (as the window does a moment after the opening)
    w.holder, w.block, w.lid, w.plate, w.watched, w.moves = (w.doc.getObject(name) for name in names)
    w.doc.UndoMode = 1
    return w


def _words(w):
    from fission180 import other_than_saved

    return {obj.Name: other_than_saved.words(obj) for obj in w.doc.Objects if other_than_saved.words(obj)}


def _shapes(w):
    from fission180 import other_than_saved

    return {step.Name: step.Shape.copy() for step in other_than_saved._using(w.doc)}


def _others(w, before):
    """The steps whose shape is another one now."""
    from fission180 import other_than_saved

    return {n for n, s in before.items() if not s.isNull() and not other_than_saved._alike(s, w.doc.getObject(n).Shape)}


def untouched(kind, folder):
    w = _saved(kind, folder, False)
    for turn in ("computed", "computed again"):
        w.compute(all_of_it=True)
        check(not _words(w), "%s, not moved, %s" % (kind, turn), _words(w))
    w.close()


def moved(kind, folder):
    from fission180 import other_than_saved, timeline_ops

    w = _saved(kind, folder, True)
    before, look = _shapes(w), w.look()
    check(not _words(w), "%s, moved: nothing is said before anything is computed" % kind, _words(w))
    w.doc.openTransaction("Compute")
    w.compute(all_of_it=True)
    w.doc.commitTransaction()
    other, said = _others(w, before), _words(w)
    good = {w.doc.getObject(name) for name in other if w.doc.getObject(name).isValid()}
    first = {step for step in good if not good & set(other_than_saved._given(step))}
    good = {other_than_saved._shown(step).Name for step in first}  # (a boss's screw goes where the boss is now)
    check(set(said) == good, "... said of what came out otherwise", (sorted(said), sorted(good)))
    _said[0] += bool(said)
    for name, words in said.items():
        step = w.doc.getObject(name)
        check(timeline_ops.problem(step)[1] != "", "... in yellow", timeline_ops.problem(step))
        named = any(part.Label in words for part in (w.holder, w.lid, w.block, w.plate))
        check(named, "... with the part's name", words)
    if said:
        w.compute(all_of_it=True)
        check(_words(w) == said, "... and still with the next Compute All", (_words(w), said))
        w.doc.undo()
        while w.look() != look and w.doc.UndoCount:
            w.doc.undo()
        if w.look() == look:
            check(not _words(w), "... Undo: nothing", _words(w))
    w.close()


def changed(kind, folder):
    """The part a step uses was given another size as well: that may be why it came out otherwise."""
    from fission180 import other_than_saved

    w = _saved(kind, folder, True)
    w.grow()
    w.compute(all_of_it=True)
    tip = w.other().Tip
    wrong = [name for name in _words(w) if tip in other_than_saved._given(w.doc.getObject(name))]
    check(not wrong, "%s, moved and the other part made smaller" % kind, wrong)
    w.close()


def cured(kind, folder):
    from fission180 import stood

    w = _saved(kind, folder, True)
    look = w.look()
    w.compute(all_of_it=True)
    said = _words(w)
    if said and w.look() != look:
        w.move([-v for v in BY])
        for name in said:
            stood.use_now(w.doc.getObject(name))
        w.compute(all_of_it=True)
        check(w.look() == look, "%s: moved back, Use where it stands now" % kind, (look, w.look()))
        check(not _words(w), "... nothing more is said", _words(w))
        w.move(BY)
        w.compute(all_of_it=True)
        check(w.look() == look and not _words(w), "... and moved again", (look, w.look(), _words(w)))
    w.close()


PARTS = "untouched moved changed cured".split()


def main(*only):
    parts = [part for part in PARTS if part in only] or PARTS
    kinds = [kind for kind in only if kind in stood_check.KINDS] or list(stood_check.KINDS)
    folder = tempfile.mkdtemp()
    for part in parts:
        for kind in kinds:
            try:
                globals()[part](kind, folder)
            except Exception as exc:
                import traceback

                told = "%s %s" % (exc, traceback.format_exc()[-900:])
                check(False, "%s, %s did not get through" % (kind, part), told)
                for name in list(App.listDocuments()):
                    App.closeDocument(name)
    print("other said %d" % _said[0], flush=True)
    print("other done %d" % _count[0], flush=True)
