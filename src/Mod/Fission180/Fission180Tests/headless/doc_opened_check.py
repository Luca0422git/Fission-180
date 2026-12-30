# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the work after opening a design leaves of the undo list (fission180/doc_opened.py), without a window.

2026-12-23, never released: that work ran with Undo switched off, which empties the list, and FreeCAD activates a NEW
design for the first time only when one comes back to it from another one. All its steps were gone from Undo.

And what is asked at every property of a file that is read (doc_epoch.reading: the same answer as the design's own
Restoring, asked once per object), and what an opening puts off (doc_epoch.held: done once, when it is over).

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
    while_reading(path)


class _Told:
    """Told of every property: what reading() says beside the design itself."""

    def __init__(self):
        self.count, self.true, self.wrong, self.done = 0, 0, [], []

    def slotChangedObject(self, obj, prop):
        from fission180 import doc_epoch

        said, is_so = doc_epoch.reading(obj), bool(obj.Document.Restoring)
        self.count, self.true = self.count + 1, self.true + is_so
        if said != is_so:
            self.wrong.append((obj.Name, prop, said))
        if is_so and doc_epoch.opening() and not doc_epoch.held(self.work):
            self.wrong.append("not put off")

    slotBeforeChangeObject = slotChangedObject

    def work(self):
        from fission180 import doc_epoch

        self.done.append((any(d.Restoring for d in App.listDocuments().values()), doc_epoch.opening()))


def while_reading(path):
    from fission180 import doc_epoch

    told = _Told()

    def says(what, reads):
        """Told since the last time, all of it while a file is read or none, and always the same answer."""
        ok = told.count and told.true == (told.count if reads else 0) and not told.wrong
        check(ok, what, (told.count, told.true, told.wrong[:5]))
        told.count, told.true, told.wrong = 0, 0, []

    App.addDocumentObserver(told)
    try:
        doc = App.openDocument(path)
        says("each property while a file is opened", True)
        # (FreeCAD shows the design before anything else has its turn: not at the end of the opening, but before that)
        check(told.done == [(False, True)], "what was to be done then is, once, when the file is read", told.done)
        check(doc_epoch.held(told.work) is False, "...and nothing is put off any more")
        del told.done[:]
        doc_epoch._OPENED.append(told.work)  # (of a design that is never the active one: a timer does it)
        doc_epoch.opened()
        doc_epoch.opened()
        check(told.done == [(False, False)], "...or a moment later, once", told.done)
        doc.Box.Length = 7
        doc.recompute()
        says("a change of an open design", False)
        doc.copyObject([doc.Box], True)
        says("copies read into it", True)
        doc.Box.Length = 8
        says("a change after them", False)
        doc.restore()
        says("a Revert", True)
        doc.Box.Length = 9
        says("a change after that", False)
        App.closeDocument(doc.Name)
    finally:
        App.removeDocumentObserver(told)
    check(not doc_epoch.held(told.work), "with no file being read nothing is put off")


def main():
    try:
        checks()
    except Exception:
        check(False, "ran", traceback.format_exc())
    print("opened done %d" % _count[0], flush=True)
