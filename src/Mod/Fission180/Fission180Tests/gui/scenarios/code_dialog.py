# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > CREATE > Code with real keys: the first program, a program typed line by line (the box keeps the
indentation), a mistake said with its line, a value typed in its row, OK, a later fillet, the step opened again
and its value tied to a formula, Undo.

By hand: the plate 60 x 40 x 5 with a row of n holes d 6 weighs 12000 - n 45 pi."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input
from fission180 import bodies, code_ui, mass_exact, parameters, taskui

s = {}
HOLE = 45 * math.pi
LINES = ['wide = param("wide", 60, "mm")', "part = box(wide, 40, 5)", "for i in range(3):",
         "part -= cylinder(6, 5).move(x=i * 15 - 15)", None, "make(part)"]


def panel():
    p = code_ui.CodePanel.last
    return p if p is not None and not p._closed else None


def quiet():
    p = panel()
    return p is not None and p.job is None and not p._typed_timer.isActive() and not p.dirty \
        and not p._timer.isActive()


def volume():
    p = panel()
    step = p.target if p is not None else s["step"]
    return mass_exact.volume(step.Shape)


def near(value, wanted):
    return abs(value - wanted) < 1e-6 * wanted


def start():
    s["doc"] = App.newDocument("CodeDialog")
    parameters.add_user(s["doc"], "board", "mm", "50 mm")
    Gui.runCommand("Fission180_Code")


start.done = lambda: quiet() and panel().target is not None


def first():
    h.check("the first program shows a block with a hole", near(volume(), 23360.0), volume())
    h.fit()
    h.shot("a-first")


def type_it():
    box = panel().editor
    box.setFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    for number, line in enumerate(LINES):
        if line is None:  # (out of the loop again)
            QtTest.QTest.keyClick(box, QtCore.Qt.Key_Backspace)
            continue
        QtTest.QTest.keyClicks(box, line)
        if number < len(LINES) - 1:
            QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)


type_it.done = quiet


def typed():
    said = panel().editor.toPlainText().split("\n")
    h.check("the loop's line was moved in by itself", said[3].startswith("    part"), said)
    h.check("and the last one back out", said[4] == "make(part)", said)
    h.check("the part follows what is typed", near(volume(), 12000 - 3 * HOLE), volume())
    h.shot("b-typed")


def mistake():
    box = panel().editor
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Backspace)
    QtTest.QTest.keyClicks(box, ".fillet(1, \"tpo\"))")


mistake.done = lambda: quiet() and panel().wrong is not None


def said():
    p = panel()
    h.check("the mistake is said with its line", p.message.text().startswith("⚠ line 5: "), p.message.text())
    h.check("the line is marked", p.editor.wrong == 5, p.editor.wrong)
    h.check("the last part stays", near(volume(), 12000 - 3 * HOLE), volume())
    h.shot("c-mistake")
    h.task_button("OK")


said.done = quiet


def still_open():
    h.check("OK is refused", panel() is not None)
    box = panel().editor
    for _ in range(len('.fillet(1, "tpo"))')):
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Backspace)
    QtTest.QTest.keyClicks(box, ")")


still_open.ready = lambda: panel() is not None
still_open.done = lambda: quiet() and panel().wrong is None


def esc():
    """(a real key: QtTest's goes past the dialog's shortcut, which took the first Esc and threw the program away)"""
    h.check("real input can be sent", x_input.available())
    box = panel().editor
    x_input.click(box.viewport().rect().center(), widget=box.viewport())
    x_input.tap("escape")


esc.done = lambda: panel() is None or not panel().editor.hasFocus()


def esc_left():
    h.check("the first Esc leaves the box, the program stays", panel() is not None)
    message, under = panel().message, panel().editor.mapToGlobal(panel().editor.rect().bottomLeft())
    row = panel().rows["wide"][1].widget
    h.check("what is wrong is said between the program and its values",
            under.y() < message.mapToGlobal(message.rect().topLeft()).y() <= row.mapToGlobal(row.rect().topLeft()).y())


def value():
    b.type_into(panel().rows["wide"][1].widget, "80")


value.done = lambda: quiet() and near(volume(), 16000 - 3 * HOLE)


def ok():
    h.check("a value typed in its row", near(volume(), 16000 - 3 * HOLE), volume())
    h.shot("d-value")
    s["step"] = panel().target
    h.task_button("OK")


ok.done = lambda: panel() is None


def later():
    step = s["step"]
    body = bodies.body_of(step)
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    edges = [i + 1 for i, e in enumerate(step.Shape.Edges)
             if abs(e.Length - 5) < 1e-9 and abs(e.CenterOfMass.x) > 30]
    fillet.Base = (step, ["Edge%d" % i for i in edges])
    fillet.Radius = 2
    s["doc"].recompute()
    s["fillet"] = fillet
    h.check("a fillet goes on from it", len(edges) == 4 and "Invalid" not in fillet.State, edges)
    taskui.edit_object(step)


later.done = lambda: quiet()


def formula():
    h.check("it opens with its program and its value",
            panel().editor.toPlainText().endswith("make(part)") and panel().values == {"wide": 80.0}, panel().values)
    h.shot("e-edit")
    box = panel().rows["wide"][1].widget
    b.type_into(box, "2 * board")
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)


formula.done = lambda: quiet() and near(volume(), 20000 - 3 * HOLE)


def ok_again():
    h.check("the row takes a formula", panel().formulas == {"wide": "2 * board"}, panel().formulas)
    h.task_button("OK")


ok_again.done = lambda: panel() is None


def rebuilt():
    want = 20000 - 3 * HOLE - 4 * (4 - math.pi) * 5
    h.check("the fillet kept its four edges", near(mass_exact.volume(s["fillet"].Shape), want),
            (s["fillet"].Shape.Volume, want))
    h.fit()
    h.shot("f-done")
    Gui.runCommand("Std_Undo")


rebuilt.done = lambda: near(mass_exact.volume(s["step"].Shape), 16000 - 3 * HOLE)


def undone():
    h.check("Undo takes the edit back", near(volume(), 16000 - 3 * HOLE), volume())


def windows():
    taskui.edit_object(s["step"])


windows.done = quiet


def larger():
    QtTest.QTest.mouseClick(panel().larger, QtCore.Qt.LeftButton)
    QtTest.QTest.mouseClick(panel().help, QtCore.Qt.LeftButton)


larger.done = lambda: panel().window is not None and panel().words is not None and panel().words.isVisible()


def shown():
    p = panel()
    p.words.move(20, 60)
    h.settle()
    h.check("the program has its window", p.editor.window() is p.window)
    h.shot("g-window")
    p.words.grab().save(h.os.path.join(h.OUT_DIR, "code_dialog-words.png"))
    p.window.grab().save(h.os.path.join(h.OUT_DIR, "code_dialog-window.png"))
    p.window.close()
    h.settle()
    h.check("and goes back into the panel", p.window is None and p.editor.isVisible())
    h.task_button("Cancel")


shown.done = lambda: panel() is None


def cancelled():
    left = [w for w in QtWidgets.QApplication.topLevelWidgets()
            if w.objectName().startswith("Fission180Code") and w.isVisible()]
    h.check("no window stays behind", not left, left)
    h.check("nothing changed", near(volume(), 16000 - 3 * HOLE), volume())


h.run("code_dialog", [start, first, type_it, typed, mistake, said, still_open, esc, esc_left, value, ok, later, formula, ok_again,
                      rebuilt, undone, windows, larger, shown, cancelled], paced_by="state")
