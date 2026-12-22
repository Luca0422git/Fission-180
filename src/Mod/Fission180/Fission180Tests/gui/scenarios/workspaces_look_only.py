# SPDX-License-Identifier: LGPL-2.1-or-later
"""Animation, Simulation, Manufacture and View never change the design, whatever is pressed (real
input; report animation-depth). The design has one step of its own to undo, and the person has put
Extrude on Ctrl+E and Animation's Transform Components on M.

In each workspace: a part dragged in the 3D view, a click on it and then Del, Backspace, M, Q, E,
F, H, J, Ctrl+E, Ctrl+C with Ctrl+V, Ctrl+B, and Ctrl+Z: every part is where it was, no undo
step came or went, no dialog of the design opened (M opens Transform Components in Animation).
On a drawing's sheet the same keys do not reach the design behind it: Ctrl+Z takes the drawing's
own steps back, then stops. Back in Design Ctrl+Z takes the step back, and Ctrl+E opens Extrude."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st

s = {}
TOP = App.Vector(10, 10, 14)  # on the Lid, free of the Knob
KEYS = ("Del", "Backspace", "M", "Q", "E", "F", "H", "J", "Ctrl+E", "Ctrl+C", "Ctrl+V", "Ctrl+B")
KEYS += ("Ctrl+Z", "Ctrl+Z")
NAMES = {"Del": "Delete"}


def setup():
    from fission180 import shortcuts

    folder = os.path.join(App.getUserAppDataDir(), "Fission180")
    os.makedirs(folder, exist_ok=True)
    s["file"] = os.path.join(folder, "shortcuts.json")
    with open(s["file"], "w", encoding="utf-8") as handle:
        json.dump(
            {
                "Fission180_Extrude": "Ctrl+E",
                "Fission180_AnimTransform": "M",
                "Std_TransformManip": "",
            },
            handle,
        )
    shortcuts.forget_overrides()
    shortcuts.restore()
    shortcuts.apply()
    doc = a.doc()
    doc.openTransaction("Lower the Foot")
    a.comp("Foot").Placement.Base = App.Vector(0, 0, -20)
    doc.commitTransaction()
    doc.recompute()
    s["before"] = state()


def state():
    return a.design_placements(), len(a.doc().Objects), list(a.doc().UndoNames)


def dialog():
    from fission180 import taskui

    open_ = taskui.current()
    return type(open_).__name__ if open_ is not None else bool(Gui.Control.activeDialog())


def press(text):
    *held, key = text.split("+")
    gl = h.gl_widget()
    keys = QtCore.Qt.ControlModifier if held else QtCore.Qt.NoModifier
    QtTest.QTest.keyClick(gl, getattr(QtCore.Qt, "Key_" + NAMES.get(key, key)), keys)
    h.settle()


def enter(name):
    def step():
        st.workspace(name)
        h.settle()
        for widget in QtWidgets.QApplication.topLevelWidgets():  # (New Study)
            if isinstance(widget, QtWidgets.QDialog) and widget.isVisible():
                QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Escape)

    step.__name__ = "enter_" + name
    from_module = {"Animation": "animation", "Simulation": "simulation"}.get(name, name.lower())

    def done():
        from fission180 import workspace_switch

        return workspace_switch.current() == from_module

    step.done, step.done_what = done, "the %s workspace is in front" % name
    return step


def look(name):
    def step():
        h.drag(h.screen_point(TOP), h.screen_point(TOP + App.Vector(40, 0, 0)), steps=10)
        h.settle()
        h.check("%s: a drag on a part" % name, state() == s["before"], state()[2])
        for key in KEYS:
            if name != "View":
                h.click(TOP)
                h.settle()
            press(key)
            opened = dialog()
            wanted = "TransformPanel" if (name, key) == ("Animation", "M") else False
            h.check("%s: %s opens %s" % (name, key, wanted or "nothing"), opened == wanted, opened)
            if opened:
                Gui.Control.closeDialog() if wanted is False else a.cancel()
                h.settle()
            h.check(
                "%s: %s leaves the design alone" % (name, key), state() == s["before"], state()[2]
            )

    step.__name__ = "look_" + name
    return step


def new_drawing():
    st.workspace("Design")
    h.settle()
    d.file_menu("New Drawing")


new_drawing.done = lambda: d.panel_of("CreateDrawingPanel") is not None


def base_view():
    d.ok()


base_view.done = lambda: d.panel_of("BaseViewPanel") is not None


def placed():
    d.click_at(150, 120)
    d.ok()


placed.done = lambda: d.panel() is None


def on_the_sheet():
    from fission180 import drawing_ui

    places = a.design_placements()
    for key in KEYS[2:9]:  # (Del deletes the view picked: the drawing's own)
        d.click_at(40, 270)
        d.key(
            getattr(QtCore.Qt, "Key_" + key.split("+")[-1]),
            QtCore.Qt.ControlModifier if "+" in key else QtCore.Qt.NoModifier,
        )
        h.settle()
        h.check("Drawing: %s opens nothing" % key, dialog() is False, dialog())
        if dialog():
            Gui.Control.closeDialog()
            h.settle()
    h.check("Drawing: still on the sheet", drawing_ui.is_on())
    count = len(a.doc().UndoNames)
    for _ in range(count + 1):
        if drawing_ui.is_on():
            d.key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
            h.settle()
    h.check(
        "Drawing: Ctrl+Z takes its own steps back",
        len(a.doc().UndoNames) < count,
        a.doc().UndoNames,
    )
    h.check(
        "Drawing: and none of the design",
        a.design_placements() == places and "Lower the Foot" in a.doc().UndoNames,
        a.doc().UndoNames,
    )


def design():
    st.workspace("Design")


def design_undo():
    h.click(TOP)
    press("Ctrl+Z")


design_undo.done = lambda: a.comp("Foot").Placement.Base.z == 0
design_undo.done_what = "in Design Ctrl+Z takes the step back"


def design_extrude():
    press("Ctrl+E")


design_extrude.done = lambda: dialog() == "ExtrudePanel"
design_extrude.done_what = "in Design Ctrl+E opens Extrude"


def end():
    from fission180 import shortcuts

    Gui.Control.closeDialog()
    os.remove(s["file"])
    shortcuts.forget_overrides()
    shortcuts.restore()
    shortcuts.apply()


STEPS = [a.new_assembly(), setup]
for each in ("Animation", "Simulation", "Manufacture", "View"):
    STEPS += [enter(each), look(each)]
h.run(
    "workspaces_look_only",
    STEPS
    + [new_drawing, base_view, placed, on_the_sheet, design, design_undo, design_extrude, end],
    paced_by="state",
)
