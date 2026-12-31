# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shared progress window (fission180/progress_window.py) while a design is worked out: real
keys and clicks, sent while a step of the design is being recomputed (FreeCAD's own progress bar
then watches every key: it asked "Do you really wish to abort the current operation?").

A  Esc stops the work; B  a click on Cancel does; C  a window without Cancel stays up on Esc and
the work goes on to its end. In all three no question of FreeCAD's shows, no window is left, the
main window has the keys again. D  The same with a sketch open, when keys wait for the end of a
recompute (recompute_keys.py): Esc and Cancel of the window still work at once.

E  With a sketch open, a design whose recomputes take long (recompute_keys.LONG_S, here 0.5 s): the
first one keeps what is pressed; in the next one Esc brings FreeCAD's question, Yes stops it: the
steps after are not computed. F  The same for a dialog's preview.

G  A design whose first step numbers its edges anew is stopped that way, by the same question, after its second step:
the fillet, which was not computed, is on its own edge once MODIFY > Compute All has computed it (it went to the edge
that had its number by then, without a word)."""

import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import sketch_input as si

V = App.Vector
seen = {}


class Slow:
    """A step that works for 60 rounds, or until it is stopped."""

    def __init__(self, obj):
        obj.Proxy = self
        obj.addProperty("App::PropertyString", "Act")

    def execute(self, obj):
        from fission180.progress_window import ProgressWindow

        window = ProgressWindow("Working...", None if obj.Act == "esc, no Cancel" else "Cancel")
        seen.update(act=obj.Act, rounds=0, questions=0, stopped=False)
        timer = QtCore.QTimer()

        def press():
            seen["questions"] += sum(
                1 for w in QtWidgets.QApplication.topLevelWidgets()
                if isinstance(w, QtWidgets.QMessageBox) and w.isVisible())
            if seen["rounds"] != 20:
                return
            if obj.Act == "click":
                button = window.dialog.findChild(QtWidgets.QPushButton)
                QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
            else:
                QtTest.QTest.keyClick(window.dialog, QtCore.Qt.Key_Escape)

        timer.timeout.connect(press)
        timer.start(0)
        try:
            for turn in range(60):
                seen["rounds"] = turn + 1
                window.set(turn / 60.0)
                window.pump()
                seen["up"] = window.dialog.isVisible()
                if window.cancelled():
                    seen["stopped"] = True
                    break
        finally:
            timer.stop()
            window.close()


def work(act):
    def step():
        doc = App.ActiveDocument
        obj = doc.getObject("Slow") or doc.addObject("App::FeaturePython", "Slow")
        if getattr(obj, "Proxy", None) is None:
            Slow(obj)
        obj.Act = act
        obj.touch()
        doc.recompute()

    step.__name__ = "work_" + act.replace(" ", "_").replace(",", "")
    return step


def check(stopped):
    def step():
        h.check("%s: FreeCAD asked nothing" % seen["act"], seen["questions"] == 0, seen)
        if stopped:
            h.check("%s: stopped at once" % seen["act"], seen["stopped"] and seen["rounds"] <= 22, seen)
        else:
            h.check("no Cancel: up to the end, not stopped",
                    seen["rounds"] == 60 and seen["up"] and not seen["stopped"], seen)
        left = [w.objectName() for w in QtWidgets.QApplication.topLevelWidgets()
                if isinstance(w, QtWidgets.QProgressDialog) and w.isVisible()]
        h.check("no window left", not left, left)

    step.__name__ = "check_%s" % stopped
    return step


class Part:
    """A step of 0.7 s; presses Esc in the middle when asked."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        long["ran"].append(obj.Name)
        if long["esc"] and obj.Name == "First":
            QtWidgets.QApplication.postEvent(
                Gui.getMainWindow(),
                QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
        if obj.Name == "First":
            time.sleep(0.7)  # a slow part on purpose (the app under test)


long = {"ran": [], "esc": False, "asked": 0}


def sketch_open():
    from fission180 import sketch_mode

    doc = App.ActiveDocument
    sketch = doc.addObject("Sketcher::SketchObject", "Open")
    doc.recompute()
    Gui.ActiveDocument.setEdit(sketch.Name)
    h.wait_for(lambda: sketch_mode.current() is not None, "the sketch to open")


def long_parts():
    from fission180 import recompute_keys

    doc = App.ActiveDocument
    before = None
    for name in ("First", "Second", "Third"):
        obj = doc.addObject("App::FeaturePython", name)
        obj.addProperty("App::PropertyLink", "After")
        obj.After = before
        Part(obj)
        before = obj
    recompute_keys._took.clear()
    recompute_keys.LONG_S[0] = 0.5


def long_work(how, esc):
    def step():
        from fission180 import preview

        doc = App.ActiveDocument
        long.update(ran=[], esc=esc, asked=0)
        h.state["allow_native_dialogs"] = esc  # (FreeCAD's question is what is looked for)

        def answer():
            for w in QtWidgets.QApplication.topLevelWidgets():
                if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                    long["asked"] += 1
                    w.button(QtWidgets.QMessageBox.Yes).click()

        timer = QtCore.QTimer()
        timer.timeout.connect(answer)
        timer.start(20)
        try:
            doc.getObject("First").touch()
            preview.recompute(doc) if how == "preview" else doc.recompute()
        finally:
            timer.stop()
            long["esc"] = False
        if esc:
            h.check("%s: Esc asks, Yes stops a long recompute" % how,
                    long["asked"] == 1 and "Third" not in long["ran"], long)
            h.settle()  # (FreeCAD's line comes to the Report view a moment later)
            said = h.new_errors()
            h.check("%s: nothing else is said" % how, all("User aborted" in line for line in said), said)
        else:
            h.check("%s: worked out to the end, nothing asked" % how,
                    not long["asked"] and long["ran"] == ["First", "Second", "Third"], long)

    step.__name__ = "long_%s_%s" % (how, esc)
    return step


def long_done():
    from fission180 import recompute_keys

    h.state["allow_native_dialogs"] = False
    recompute_keys.LONG_S[0] = 5.0
    group = App.ParamGet(recompute_keys.PARAMS)
    h.check("FreeCAD's own setting is as before", group.GetBool(recompute_keys.KEY, True))
    h.check("the sketch is still open", h.in_sketch() is not None)


part = {}
CORNER = V(60, 0, 5)  # (the middle of the edge that is rounded)


def its_edge():
    """Where the edge is that the fillet picks now, or its lost name."""
    base, subs = App.ActiveDocument.Fillet.Base
    return subs[0] if subs[0].startswith("?") else base.Shape.getElement(subs[0]).CenterOfMass


def rounded_part():
    from fission180 import sketch_mode
    from Fission180Tests.headless import picks_renumbered_check as c

    Gui.ActiveDocument.resetEdit()  # (with a sketch open the keys wait for the end of a short recompute)
    h.wait_for(lambda: sketch_mode.current() is None, "the sketch to close")
    doc = App.newDocument("Aborted")
    body = doc.addObject("PartDesign::Body", "Body")
    block = body.newObject("PartDesign::FeaturePython", "Block")
    c.Block(block)
    block.Corners = [V(0, 5, 0), V(5, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)]
    body.Tip = block
    doc.recompute()
    for name, x in (("First", 30), ("Second", 40)):
        cut = body.newObject("PartDesign::SubtractiveBox", name)
        cut.Length, cut.Width, cut.Height = 4, 4, 20
        cut.Placement.Base = V(x, 15, -5)
        doc.recompute()
    edges = enumerate(cut.Shape.Edges, 1)
    name = next("Edge%d" % n for n, e in edges if (e.CenterOfMass - CORNER).Length < 1e-6)
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (cut, [name]), 2
    doc.recompute()
    h.fit()
    h.check("the edge at the corner is rounded", fillet.isValid() and its_edge() == CORNER, its_edge())


class EscAfter:
    """Presses Esc when `name` has been computed (a person who waits for a long recompute)."""

    def __init__(self, name):
        self.name = name

    def slotRecomputedObject(self, obj):
        if obj.Name == self.name:
            self.name = None
            QtTest.QTest.keyClick(Gui.getMainWindow(), QtCore.Qt.Key_Escape)


def stopped_by_the_question():
    from Fission180Tests.headless import picks_renumbered_check as c

    doc = App.ActiveDocument
    part["asked"] = 0
    h.state["allow_native_dialogs"] = True  # (FreeCAD's question is what is looked for)

    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                part["asked"] += 1
                part["waits"] = [name for name in ("Second", "Fillet") if "Touched" in doc.getObject(name).State]
                w.button(QtWidgets.QMessageBox.Yes).click()

    timer, esc = QtCore.QTimer(), EscAfter("First")
    timer.timeout.connect(answer)
    timer.start(20)
    App.addDocumentObserver(esc)
    try:
        doc.Block.Corners = [*c.NOTCHED, V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)]
        doc.recompute()
    finally:
        timer.stop()
        App.removeDocumentObserver(esc)
    h.check("Esc asks, Yes stops it before the second pocket", part["asked"] == 1 and "Second" in part["waits"], part)
    h.settle()  # (FreeCAD's line comes to the Report view a moment later)
    said = h.new_errors()
    h.check("nothing else is said", all("User aborted" in line for line in said), said)


def computed_later():
    h.state["allow_native_dialogs"] = False
    si.menu_item("MODIFY", "Compute All")


def on_its_edge():
    doc = App.ActiveDocument
    left = [o.Name for o in doc.Objects if "Touched" in o.State or not o.isValid()]
    h.check("Compute All computes the rest", not left, left)
    h.check("the fillet is on its own edge", its_edge() == CORNER, (doc.Fillet.Base[1], its_edge()))


h.run(
    "progress_windows",
    [i.new_design("Progress"), work("esc"), check(True), work("click"), check(True),
     work("esc, no Cancel"), check(False),
     sketch_open, work("esc"), check(True), work("click"), check(True),
     long_parts, long_work("sketch", False), long_work("sketch", True),
     long_work("preview", False), long_work("preview", True), long_done,
     rounded_part, stopped_by_the_question, computed_later, on_its_edge],
    paced_by="state",
)
