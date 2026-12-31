# SPDX-License-Identifier: LGPL-2.1-or-later
"""TechDraw works out one view at a time, whoever asked for the views (fission180/techdraw_threads.py): of several at once
one came out without lines, or with some missing, on a big design (2026-12-30). That happens by chance; what is looked at
here is that no two jobs run at the same time. (In a program with core patch 84 they may: there only the lines count.)

A  A plate with many pins and holes and four views: made, computed again in one go as FreeCAD does it for a sheet in sight
   (one nobody sees waits: drawing_late), and opened from its file and looked at. Never more than one job, and each view has
   the lines it has when it is drawn alone.
B  A view deleted, and the design closed, while their jobs still wait for their turn: both end, and the next drawing works.
   With another design open that has a drawing the jobs go on one after the other; without one they run side by side while
   the design is closed (nobody sees their lines), and one after the other again after that. Its tab's x and Cancel in the
   question: it stays open, and nothing ran side by side; a close that comes to nothing leaves them one after the other too.
"""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h

state = {"most": 0}
folder = tempfile.mkdtemp()


def pool():
    return QtCore.QThreadPool.globalInstance()


def look():
    state["most"] = max(state["most"], pool().activeThreadCount())


class Watch:
    """Looks right after each view was asked for: its job has just begun, or waits."""

    closing = 0

    def slotRecomputedObject(self, _obj):
        look()

    def slotDeletedDocument(self, _doc):
        self.closing = pool().activeThreadCount()


def one_job(when, most):
    from fission180 import techdraw_threads

    if techdraw_threads.side_by_side():
        h.check("%s: jobs side by side" % when, most >= 1, most)
    else:
        h.check("%s: one job at a time" % when, most == 1, most)


def drawn(what):
    """Until TechDraw has nothing left to do, looking at its jobs all the while."""

    def rests():
        look()
        QtWidgets.QApplication.processEvents()
        look()
        return not pool().activeThreadCount() and not h.busy()

    h.wait_for(rests, what, timeout_s=120)
    most, state["most"] = state["most"], 0
    return most


def lines_of(view):
    found = []
    for edges in (view.getVisibleEdges(False), view.getHiddenEdges(False)):
        boxes = [e.BoundBox for e in edges]
        found.append(sorted(tuple(round(v, 4) + 0.0 for v in (b.XMin, b.YMin, b.XMax, b.YMax)) for b in boxes))
    return found


def views():
    from fission180 import drawing

    return drawing.all_views(drawing.all_pages(App.ActiveDocument)[0])


def many(name):
    """A plate with pins and holes and its sheet with four views."""
    import Part

    from fission180 import drawing

    doc = App.newDocument(name)
    pins, holes = [], []
    for i in range(10):
        for j in range(7):
            at = App.Vector(8.0 + 10.0 * i, 8.0 + 10.0 * j, 0.0)
            (pins if (i + j) % 2 else holes).append(Part.makeCylinder(2.0 + 0.1 * (i % 5), 8.0 + i, at))
    part = doc.addObject("Part::Feature", "Plate")
    part.Shape = Part.makeBox(108.0, 78.0, 8.0).cut(Part.makeCompound(holes)).fuse(pins)
    doc.recompute()
    page = drawing.create_drawing(doc, [part], label="Plate")
    for i, side in enumerate(("Front", "Top", "Right", "Isometric")):
        drawing.add_base_view(page, [part], 60.0 + 80.0 * i, 160.0, orientation=side, scale=0.5)
    doc.recompute()
    return doc


def a_made():
    state["watch"] = Watch()
    App.addDocumentObserver(state["watch"])
    many("Jobs")


def a_again():
    one_job("made", drawn("the four views"))
    state["lines"] = {}
    for view in views():  # what each view shows when nothing else is at work
        view.touch()
        view.recompute()
        drawn("a view alone")
        state["lines"][view.Name] = lines_of(view)
    h.check("four views with lines", len(state["lines"]) == 4 and all(v[0] for v in state["lines"].values()))
    to_sheet()


def to_sheet():
    from fission180 import drawing, drawing_ui

    drawing_ui.open_drawing(drawing.all_pages(App.ActiveDocument)[0])


def in_sight():
    from fission180 import drawing, drawing_late

    return drawing_late.seen(drawing.all_pages(App.ActiveDocument)[0])


def a_at_once():
    drawn("the sheet in sight")
    h.check("the sheet is seen", in_sight())
    for view in views():
        view.touch()
    App.ActiveDocument.recompute()


def as_alone(when):
    one_job(when, drawn("the four views %s" % when))
    wrong = [view.Name for view in views() if lines_of(view) != state["lines"][view.Name]]
    h.check("%s: every view as it is alone" % when, not wrong, wrong)


def a_open():
    as_alone("computed in one go")
    doc = App.ActiveDocument
    path = os.path.join(folder, "jobs.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    state["most"] = 0
    App.openDocument(path)
    to_sheet()


def b_delete():
    from fission180 import drawing, drawing_late

    page = drawing.all_pages(App.ActiveDocument)[0]
    h.wait_for(lambda: look() or not (drawing_late.waiting(page) or drawing_late.being_drawn(page)), "the opened sheet drawn")
    as_alone("opened")
    doc = App.ActiveDocument
    for view in views():
        view.touch()
        view.recompute()
    h.check("jobs under way", pool().activeThreadCount() >= 1, pool().activeThreadCount())
    doc.removeObject(views()[-1].Name)
    h.check("a view whose job waits is deleted", len(views()) == 3)


def b_close():
    one_job("the views that are left", drawn("the views that are left"))
    doc = App.ActiveDocument
    for view in views():
        view.touch()
        view.recompute()
    h.check("jobs under way again", pool().activeThreadCount() >= 1, pool().activeThreadCount())
    App.closeDocument(doc.Name)
    h.check("a design whose jobs wait is closed", "jobs" not in App.listDocuments())
    closed("no other drawing", 2)
    many("After")


def closed(when, least):
    """What ran while the design was closed: `least` jobs or more, 1: never more."""
    from fission180 import techdraw_threads

    if techdraw_threads.side_by_side():
        return
    most = state["watch"].closing
    h.check("%s: jobs while it was closed" % when, most >= least if least > 1 else most == 1, most)
    h.wait_for(lambda: pool().maxThreadCount() == 1, "TechDraw's jobs to run one after the other again")


def b_other():
    """The same with another design open that has a drawing."""
    drawn("the next drawing")
    doc = App.ActiveDocument
    other = many("Other")
    drawn("the other drawing")
    for view in views():
        view.touch()
        view.recompute()
    App.closeDocument(other.Name)
    closed("another drawing is open", 1)
    App.setActiveDocument(doc.Name)


def b_cancel():
    """The tab's x while jobs wait, then Cancel."""
    for view in views():
        view.touch()
        view.recompute()
    b.close_front()
    h.wait_for(lambda: b.dialog() is not None, "the question before closing")
    b.button("Cancel")


def b_nothing():
    from fission180 import techdraw_threads

    one_job("Cancel", drawn("the drawing that stays open"))
    h.check("Cancel: still open", "After" in App.listDocuments(), list(App.listDocuments()))
    if not techdraw_threads.side_by_side():
        h.check("Cancel: the jobs still wait for each other", pool().maxThreadCount() == 1, pool().maxThreadCount())
        for view in views():
            view.touch()
            view.recompute()
        techdraw_threads._closing.slotDeletedDocument(App.ActiveDocument)  # (as if closing had begun and then failed)
        h.wait_for(lambda: pool().maxThreadCount() == 1, "the jobs to wait for each other after a close that failed")
        drawn("the drawing")
    for view in views():
        view.touch()
        view.recompute()


def b_after():
    drawn("the next drawing")
    lines = {view.Name: lines_of(view) for view in views()}
    h.check("the next drawing is right", lines == state["lines"], [n for n in lines if lines[n] != state["lines"].get(n)])
    App.removeDocumentObserver(state["watch"])
    App.closeDocument(App.ActiveDocument.Name)


h.run("techdraw_one_job", [a_made, a_again, a_at_once, a_open, b_delete, b_close, b_other, b_cancel, b_nothing, b_after], paced_by="state")
