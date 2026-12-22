# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Offset row of Box, Cylinder, Sphere and Torus, and their sizes in Change Parameters, with
real clicks and keys.

A  Cylinder on the XY plane: no Offset row while it is placed; placed, the row is there. `5`
   typed: it stands on z 5, its Height arrow too; `Lift=7`: a parameter that lifts it. OK.
B  Double-click it in the timeline: Offset says 7 (Lift). Cancel: nothing changed.
C  MODIFY > Change Parameters: the cylinder's Diameter (not its radius), Height and Offset are
   listed, a name each. Diameter typed 30; Height typed as the Diameter's name * 2; OK: a
   cylinder of 30 x 60. The formula says the name. Undo: one step takes the dialog's edits back.
D  Sphere and Torus have the row too; Cancel leaves nothing behind.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}


def panel():
    from fission180 import primitives_ui

    p = primitives_ui.PlacedPanel.last
    return p if p is not None and not p._closed else None


def step():
    found = pi.steps_of("AdditiveCylinder")
    return found[0] if found else None


def shape_box():
    return pi.bbox(step().Shape)


def offset_shown(p):
    return p.offset.widget.isVisible() and p.offset_label.isVisible()


# == A: the dialog ================================================================================
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Offsets")
    h.fit()


def a_cylinder():
    pi.menu("Cylinder")


def a_plane():
    pl.click_on_plane(V(15, -15, 0))


def a_centre():
    p = panel()
    h.check("A: placing", p is not None and p.state == "place", p and p.state)
    h.check("A: no Offset row while placing", p is not None and not offset_shown(p))
    pl.click_on_plane(V(0, 0, 0))


def a_circle():
    pl.click_on_plane(V(10, 0, 0))


def a_offset():
    p = panel()
    h.check("A: placed", p.state == "ready" and step() is not None, p.state)
    h.check("A: the Offset row is there, at 0", offset_shown(p) and p.offset.value() == 0)
    ui.type_into(p.diameter.widget, "20")
    ui.type_into(p.height.widget, "12")
    ui.type_into(p.offset.widget, "5")


def a_lifted():
    p = panel()
    h.check("A: it starts at z 5", shape_box() == [-10, -10, 5, 10, 10, 17], shape_box())
    arrow = p.handles.get("height")
    h.check("A: the Height arrow too", arrow is not None and abs(arrow.origin.z - 5) < 0.1, arrow)
    ui.type_into(p.offset.widget, "Lift=7")


def a_formula():
    p = panel()
    h.check("A: Lift lifts it", shape_box() == [-10, -10, 7, 10, 10, 19], shape_box())
    h.check("A: no complaint", p.message.text() == "", p.message.text())
    h.check("A: the formula is shown", "Offset = Lift" in p.formulas.text(), p.formulas.text())
    h.shot("A-offset")
    h.task_button("OK")


a_formula.done = pi.no_dialog
a_formula.done_what = "the Cylinder dialog to close"


# == B: edited ====================================================================================
def b_edit():
    title = [t for t in ui.timeline_titles() if t.startswith("Cylinder")][-1]
    h.check("B: double-click it", ui.double_click_timeline(title), title)


def b_reads():
    p = panel()
    h.check("B: the row is there at once", p is not None and p.editing and offset_shown(p))
    h.check("B: Offset 7", p is not None and abs(p.offset.value() - 7) < 1e-9, p.offset.value())
    h.check("B: from Lift", p.options["expressions"].get("offset") == "Lift", p.options)
    ui.type_into(p.offset.widget, "-3")


def b_cancel():
    h.check("B: under its plane", shape_box()[2] == -3, shape_box())
    h.task_button("Cancel")


b_cancel.done = pi.no_dialog
b_cancel.done_what = "the Cylinder dialog to close"


# == C: Change Parameters =========================================================================
def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def c_open():
    h.check("C: Cancel left it as it was", shape_box()[2] == 7, shape_box())
    si.menu_item("MODIFY", "Change Parameters")


c_open.done = lambda: dialog() is not None
c_open.done_what = "the Parameters dialog is open"


def items():
    """{the parameter's label: its row} of the cylinder's group."""
    d, found = dialog(), {}
    for i in range(d.model.topLevelItemCount()):
        group = d.model.topLevelItem(i)
        group.setExpanded(True)
        for j in range(group.childCount()):
            row = group.child(j).data(0, QtCore.Qt.UserRole) or {}
            if row.get("object") == step().Name:
                found[row["label"]] = group.child(j)
    return found


def edit(label, text):
    d, item = dialog(), items()[label]
    d.model.scrollToItem(item)
    rect = d.model.visualItemRect(item)
    x = d.model.header().sectionPosition(2) + 20
    d.window().activateWindow()
    w.double_click(d.model.viewport(), QtCore.QPoint(x, rect.center().y()))
    editors = [e for e in d.model.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    h.check("C: an editor opened on %s" % label, bool(editors))
    if editors:
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(editors[0], text)
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)


def c_listed():
    found = items()
    shown = {label: item.text(2) for label, item in found.items()}
    h.check(
        "C: Diameter, Height and Offset are listed",
        shown == {"Diameter": "20 mm", "Height": "12 mm", "Offset": "Lift"},
        shown,
    )
    names = [item.data(0, QtCore.Qt.UserRole)["name"] for item in found.values()]
    h.check("C: a name each", len(set(names)) == 3 and all(names), names)
    s["name"] = found["Diameter"].data(0, QtCore.Qt.UserRole)["name"]
    h.shot("C-parameters")
    edit("Diameter", "30")


def c_height():
    h.check("C: the diameter, not the radius", abs(step().Radius.Value - 15) < 1e-9, step().Radius)
    edit("Height", s["name"] + " * 2")


def c_ok():
    d = dialog()
    h.check("C: no complaint", d.message.text() == "", d.message.text())
    h.check("C: a cylinder of 30 x 60", shape_box() == [-15, -15, 7, 15, 15, 67], shape_box())
    said = items()["Height"].text(2)
    h.check("C: the formula says the name", said == s["name"] + " * 2", said)
    buttons = [x for x in d.findChildren(QtWidgets.QPushButton) if x.text().strip("&") == "OK"]
    w.click(buttons[0])


c_ok.done = lambda: dialog() is None
c_ok.done_what = "the Parameters dialog closed"


def c_undo():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def c_undone():
    want = math.pi * 100 * 12
    h.check("C: one undo step", abs(step().Shape.Volume - want) < 1e-3, step().Shape.Volume)
    h.check("C: ... and nothing more", shape_box()[2] == 7, shape_box())


# == D: the other two =============================================================================
def d_sphere():
    s["count"] = len(App.ActiveDocument.Objects)
    h.fit()
    pi.menu("Sphere")


def d_sphere_plane():
    pl.click_on_plane(V(45, -45, 0))


def d_sphere_place():
    pl.click_on_plane(V(40, 0, 0))


def d_sphere_offset():
    p = panel()
    h.check("D: Sphere has the row", p.title == "Sphere" and offset_shown(p), p.title)
    ui.type_into(p.diameter.widget, "10")
    ui.type_into(p.offset.widget, "20")


def d_sphere_cancel():
    ball = pi.steps_of("AdditiveSphere")
    z = ball[0].Placement.Base.z if ball else None
    h.check("D: its centre is at z 20", z is not None and abs(z - 20) < 1e-6, z)
    h.task_button("Cancel")


d_sphere_cancel.done = pi.no_dialog
d_sphere_cancel.done_what = "the Sphere dialog to close"


def d_torus():
    h.check("D: Cancel left nothing", len(App.ActiveDocument.Objects) == s["count"])
    pi.menu("Torus")


def d_torus_plane():
    pl.click_on_plane(V(45, -45, 0))


def d_torus_centre():
    pl.click_on_plane(V(40, 0, 0))


def d_torus_circle():
    pl.click_on_plane(V(50, 0, 0))


def d_torus_offset():
    p = panel()
    h.check("D: Torus has the row", p.title == "Torus" and offset_shown(p), p.title)
    ui.type_into(p.offset.widget, "-9")


def d_torus_cancel():
    ring = pi.steps_of("AdditiveTorus")
    z = ring[0].Placement.Base.z if ring else None
    h.check("D: it lies at z -9", z is not None and abs(z + 9) < 1e-6, z)
    h.task_button("Cancel")


d_torus_cancel.done = pi.no_dialog
d_torus_cancel.done_what = "the Torus dialog to close"


def end():
    h.check("D: Cancel left nothing", len(App.ActiveDocument.Objects) == s["count"])


h.run(
    "primitives_parameters",
    [
        new_design,
        a_cylinder,
        a_plane,
        a_centre,
        a_circle,
        a_offset,
        a_lifted,
        a_formula,
        b_edit,
        b_reads,
        b_cancel,
        c_open,
        c_listed,
        c_height,
        c_ok,
        c_undo,
        c_undone,
        d_sphere,
        d_sphere_plane,
        d_sphere_place,
        d_sphere_offset,
        d_sphere_cancel,
        d_torus,
        d_torus_plane,
        d_torus_centre,
        d_torus_circle,
        d_torus_offset,
        d_torus_cancel,
        end,
    ],
    paced_by="state",
)
