# SPDX-License-Identifier: LGPL-2.1-or-later
"""No command by the keyboard, and no closing, in the middle of a recompute (hands_off.py, 2026-12-29).

FreeCAD lets the window live while it computes a design. Real keys are sent there from a timer: Ctrl+N made a new
design inside the recompute, Ctrl+O asked for a file, and a design closed there ends the program. The same keys
work once the design is computed."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

S = {"inside": 0, "asked": []}


def design():
    doc = App.newDocument("Slow")
    for i in range(12):
        ring, bar = doc.addObject("Part::Torus", "Ring%d" % i), doc.addObject("Part::Cylinder", "Bar%d" % i)
        bar.Radius, bar.Height = 1, 60
        cut = doc.addObject("Part::Cut", "Cut%d" % i)
        cut.Base, cut.Tool = ring, bar
    doc.recompute()
    Gui.getMainWindow().activateWindow()


def key(name):
    QtTest.QTest.keyClick(Gui.getMainWindow().windowHandle(), name, QtCore.Qt.ControlModifier)


def answer():
    """A question that should not have come is written down and closed."""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        S["asked"].append(box.windowTitle())
        box.close()


def computed():
    doc = App.getDocument("Slow")
    for obj in doc.Objects:
        obj.touch()
    S["before"] = sorted(App.listDocuments())
    closer, timer = QtCore.QTimer(), QtCore.QTimer()

    def keys():
        if S["inside"] or not doc.Recomputing:
            return
        S["inside"] += 1
        for name in (QtCore.Qt.Key_N, QtCore.Qt.Key_O, QtCore.Qt.Key_W, QtCore.Qt.Key_F4):
            key(name)
        S["after"] = sorted(App.listDocuments())

    closer.timeout.connect(answer)
    timer.timeout.connect(keys)
    closer.start(50)
    timer.start(0)
    try:
        doc.recompute()
    finally:
        timer.stop()
        closer.stop()
    h.check("the keys came in the middle of the recompute", S["inside"] == 1, S)
    h.check("no design was made or closed there", S.get("after") == S["before"], S)
    h.check("nothing was asked there", not S["asked"], S["asked"])


def let_go():
    from fission180 import hands_off

    h.check("the filter is gone", not hands_off._state["on"])
    key(QtCore.Qt.Key_N)


let_go.ready = lambda: not __import__("fission180.hands_off").hands_off._state["on"]


def new_design():
    now = sorted(App.listDocuments())
    h.check("Ctrl+N makes a design again", len(now) == len(S["before"]) + 1, now)


h.run("keys_while_computing", [design, computed, let_go, new_design], paced_by="state")
