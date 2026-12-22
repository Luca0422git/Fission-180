# SPDX-License-Identifier: LGPL-2.1-or-later
"""Something that is no value typed in a dialog's box, then OK clicked at once: the dialog stays
open and says why, in every dialog alike (2026-12-21: some closed, the step made with the number
from before). A 4 x 3 x 1 box with a sketch on it; each dialog is opened from its command, "7 5"
typed in its first number box that shows, OK clicked with the mouse, then Cancel."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

s = {}
DIALOGS = (
    "Fission180_Extrude",
    "Fission180_Revolve",
    "Fission180_Sweep",
    "Fission180_Loft",
    "Fission180_Pipe",
    "Fission180_Emboss",
    "Fission180_Move",
    "Fission180_Joint",
    "Fission180_Hole",
    "Fission180_Shell",
    "Fission180_Flange",
    "Fission180_Coil",
    "Fission180_Scale",
)


def panel():
    from fission180 import taskui

    return taskui.current()


def fields(p):
    """The dialog's number boxes that show, top to bottom."""
    from fission180 import taskui

    found, seen = [], set()

    def look(value, depth=0):
        if isinstance(value, taskui.DistanceField):
            if id(value) not in seen:
                seen.add(id(value))
                try:
                    if value.widget.isVisible() and value.widget.isEnabled():
                        found.append(value)
                except RuntimeError:
                    pass
        elif isinstance(value, dict) and depth < 3:
            for v in value.values():
                look(v, depth + 1)
        elif isinstance(value, (list, tuple)) and depth < 3:
            for v in value:
                look(v, depth + 1)

    for value in list(vars(p).values()):
        look(value)
    return sorted(found, key=lambda f: f.widget.mapToGlobal(QtCore.QPoint(0, 0)).y())


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("WrongThenOk")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    s["pad"] = extrude.make(body, sk, {"distance": 10.0})
    top = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    h.draw_rectangle(top, 60, 20, 70, 30)
    s["sketch"] = top
    App.ActiveDocument.recompute()
    h.fit()


def opened(command):
    def step():
        if panel() is not None:
            panel().reject()
        Gui.Selection.clearSelection()
        if command in ("Fission180_Move", "Fission180_Scale", "Fission180_Shell"):
            Gui.Selection.addSelection(h.body())
        elif command in ("Fission180_Extrude", "Fission180_Loft", "Fission180_Emboss"):
            Gui.Selection.addSelection(s["sketch"])
        Gui.runCommand(command)

    step.__name__ = "open_" + command.split("_")[1].lower()
    return step


def wrong(command):
    def step():
        p = panel()
        if p is None:
            print("NO PANEL", command)
            return
        found = fields(p)
        if not found:
            print("NO FIELD", command, type(p).__name__)
            return
        field = found[0]
        spot = QtCore.QPoint(10, field.widget.height() // 2)
        QtTest.QTest.mouseClick(field.widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
        QtTest.QTest.keyClick(field.widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(field.widget, "7 5")
        h.task_button("OK")
        name = type(p).__name__
        h.check("%s stays open" % name, panel() is p and not p._closed)
        h.check("%s says why" % name, "7 5" in p.message.text(), p.message.text())
        s.setdefault("tried", []).append(name)

    step.__name__ = "wrong_" + command.split("_")[1].lower()
    return step


def cancel():
    p = panel()
    if p is not None:
        h.task_button("Cancel")


def enough():
    h.check("most dialogs were tried", len(s["tried"]) >= 9, s["tried"])


steps = [setup]
for command in DIALOGS:
    steps += [opened(command), wrong(command), cancel]
h.run("value_box_wrong_then_ok", steps + [enough], paced_by="state")
