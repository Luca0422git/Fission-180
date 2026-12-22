# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shared progress window (fission180/progress_window.py) while a design is worked out: real
keys and clicks, sent while a step of the design is being recomputed (FreeCAD's own progress bar
then watches every key: it asked "Do you really wish to abort the current operation?").

A  Esc stops the work; B  a click on Cancel does; C  a window without Cancel stays up on Esc and
the work goes on to its end. In all three no question of FreeCAD's shows, no window is left, the
main window has the keys again."""

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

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


h.run(
    "progress_windows",
    [i.new_design("Progress"), work("esc"), check(True), work("click"), check(True),
     work("esc, no Cancel"), check(False)],
    paced_by="state",
)
