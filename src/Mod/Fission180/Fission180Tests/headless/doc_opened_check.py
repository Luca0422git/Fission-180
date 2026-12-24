# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the work after opening a design leaves of the undo list (fission180/doc_opened.py), without a window.

2026-12-23, never released: that work ran with Undo switched off, which empties the list, and FreeCAD activates a NEW
design for the first time only when one comes back to it from another one. All its steps were gone from Undo.

unit/test_doc_opened.py runs this; it prints "opened BAD ..." per failed check and "opened done <n>" at the end."""

import os
import tempfile
import traceback

import FreeCAD as App

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("opened %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True)


def box(doc):
    doc.openTransaction("Box")
    made = doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.commitTransaction()
    return made


def checks():
    from fission180 import doc_opened

    seen = []

    def after(doc):
        """Work after opening that changes the design, as the marks for old designs do."""
        seen.append((doc.Name, doc.UndoMode))
        doc.addObject("App::DocumentObjectGroup", "Mark")

    doc_opened.on_opened(after)
    one, two = App.newDocument("One"), App.newDocument("Two")
    for doc in (one, two):
        doc.UndoMode = 1
        box(doc)
    for turn in ("the first time", "again"):
        for doc in (one, two):
            App.setActiveDocument(doc.Name)
            check("Box" in doc.UndoNames, "%s keeps its step when one comes to it %s" % (doc.Name, turn), doc.UndoNames)
    one.undo()
    check(one.getObject("Box") is None and one.RedoNames == ["Box"], "and it can be undone", one.RedoNames)

    path = os.path.join(tempfile.mkdtemp(), "saved.FCStd")
    two.saveAs(path)
    App.closeDocument(two.Name)
    App.setActiveDocument(one.Name)
    one.openTransaction("Step in front")
    one.addObject("Part::Box", "Front")
    seen.clear()
    read = App.openDocument(path, True)  # (hidden, as Update Derive reads its source)
    App.setActiveDocument(read.Name)
    check((read.Name, 0) in seen, "a design just read: what is done to it is no step", seen)
    check(read.UndoNames == [], "and its undo list is empty", read.UndoNames)
    App.closeDocument(read.Name)
    App.setActiveDocument(one.Name)
    one.commitTransaction()
    check(one.UndoNames[:1] == ["Step in front"], "the step of the design in front is whole", one.UndoNames)
    one.undo()
    check(one.getObject("Front") is None, "and one Undo takes it back")
    doc_opened._callbacks.remove(after)


def main():
    try:
        checks()
    except Exception:
        check(False, "ran", traceback.format_exc())
    print("opened done %d" % _count[0], flush=True)
