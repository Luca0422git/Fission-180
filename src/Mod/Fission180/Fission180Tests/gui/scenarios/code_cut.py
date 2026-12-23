# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > CREATE > Code beyond a new body: an inch design starts in inches; four separate pins are refused as a new
body and cut a block as Cut; a slow program leaves the window alive, Esc in its progress window stops it and
the dialog stays; the program lost by Cancel can be had back.

By hand: the first program of an inch design is 2.5 x 1.5 x 0.5 in, its corners rounded with 1/4, a hole of 3/8; the
block 40 x 40 x 10 mm loses four holes of 4 mm: 16000 - 160 pi."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from fission180 import bodies, code_step, code_ui, design_units, mass_exact

s = {"escapes": 0}
FIRST = (2.5 * 1.5 - (4 - math.pi) / 16 - math.pi * 0.1875**2) * 0.5 * 25.4**3
PINS = "make(cylinder(4, 10).move(x=10).repeat_round(4))"
SLOW = "make(box(9, 9, 9) - union([cylinder(3, 9).move(x=i / 900) for i in range(900)]))"  # (a minute or more)


def panel():
    p = code_ui.CodePanel.last
    return p if p is not None and not p._closed else None


def quiet():
    p = panel()
    return p is not None and p.job is None and not p._typed_timer.isActive() and not p.dirty \
        and not p._timer.isActive()


def block():
    return mass_exact.volume(s["block"].Shape)


def near(value, wanted):
    return abs(value - wanted) < 1e-6 * wanted


def type_program(text):
    box = panel().editor
    box.setFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    for number, line in enumerate(text.split("\n")):
        if number:
            QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        QtTest.QTest.keyClicks(box, line)


def start():
    s["doc"] = App.newDocument("CodeCut")
    design_units.set_units(s["doc"], 3)
    step = code_step.build(s["doc"], "make(box(40, 40, 10))")
    s["doc"].recompute()
    s["block"] = bodies.body_of(step)
    Gui.runCommand("Fission180_Code")


start.done = lambda: quiet() and panel().target is not None


def inches():
    p = panel()
    h.check("a program in an inch design starts in inches", near(mass_exact.volume(p.target.Shape), FIRST),
            (mass_exact.volume(p.target.Shape), FIRST))
    said = p.rows["width"][1].widget.text()
    h.check("its values too", said.replace(" ", "").startswith("2.5") and ("in" in said or '"' in said), said)
    h.shot("a-inches")
    type_program(PINS)


inches.done = lambda: quiet() and bool(panel().message.text())


def pieces():
    p = panel()
    h.check("four pins are no body", "4 separate pieces" in p.message.text() and "line 1" in p.message.text(),
            p.message.text())
    h.shot("b-pieces")
    b.choose(p.operation, "Cut")


pieces.done = lambda: quiet() and not panel().message.text()


def cut():
    h.check("Cut takes them all", near(block(), 16000 - 160 * math.pi), block())
    h.fit()
    h.shot("c-cut")
    h.task_button("OK")


cut.done = lambda: panel() is None


def again():
    h.check("the cut is a step of the block", len(bodies.solid_bodies(s["doc"])) == 1 and near(
        block(), 16000 - 160 * math.pi), block())
    Gui.runCommand("Std_Undo")


again.done = lambda: near(block(), 16000)


def slow():
    Gui.runCommand("Fission180_Code")


slow.done = lambda: quiet() and panel().target is not None


def typed():
    type_program(SLOW)


typed.done = lambda: panel().job is not None and panel().info.text().startswith("Working")


def alive():
    h.check("the window lives while it runs", panel().job is not None and panel().job.poll() is None)
    h.shot("d-working")
    s["timer"] = QtCore.QTimer()
    s["timer"].timeout.connect(watch)
    s["timer"].start(20)
    h.task_button("OK")


def watch():
    """Esc into the progress window as soon as it shows."""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "Fission180CodeProgress" and w.isVisible():
            s["escapes"] += 1
            QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape)
            s["timer"].stop()


alive.done = lambda: s["escapes"] > 0 and quiet()


def stopped():
    p = panel()
    h.check("Esc stops it and the dialog stays", p is not None and "Stopped" in p.message.text(),
            p and p.message.text())
    h.shot("e-stopped")
    h.task_button("Cancel")


stopped.done = lambda: panel() is None


def back():
    h.check("Cancel leaves the design as it was", near(block(), 16000) and len(
        bodies.solid_bodies(s["doc"])) == 1, block())
    Gui.runCommand("Fission180_Code")


back.done = lambda: quiet() and panel().target is not None


def lost():
    p = panel()
    found = p.examples.findText(code_ui.DROPPED)
    h.check("the program lost by Cancel is offered", found > 0, found)
    type_program(PINS)
    p.examples.setCurrentIndex(found)
    p.examples.activated.emit(found)  # (the list goes back to its first line, so it is no b.choose)


lost.done = lambda: "range(900)" in panel().editor.toPlainText()


def last():
    h.check("and comes back", panel().editor.toPlainText() == SLOW,
            panel().editor.toPlainText())
    h.task_button("Cancel")


last.done = lambda: panel() is None


h.run("code_cut", [start, inches, pieces, cut, again, slow, typed, alive, stopped, back, lost, last],
      paced_by="state")
