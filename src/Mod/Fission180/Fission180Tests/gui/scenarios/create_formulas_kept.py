# SPDX-License-Identifier: LGPL-2.1-or-later
"""A parameter typed in a CREATE dialog is followed, and a box keeps every digit (the bug hunt
of 2026-12-21, features-create).

F1 Rib, Thickness `rib_t` (3 mm): the dialog lists the formula; after OK rib_t = 5 makes the rib
   5 mm thick (it stayed 3: the box took the parameter's number and forgot its name). The edit
   dialog shows the formula again; 4 typed over it: rib_t moves it no more.
F2 Hole on a block, X 7.1235 typed, OK. Edited, only Y typed (15): X stays 7.1235 (it became
   7.12: FreeCAD's box reads back the two decimals it shows).
F4 A new hole, X `rib_t` and Y `rib_t + 5`: it stands there and moves with the parameter; dragged
   or clicked elsewhere it follows it no more. (X and Y took the number and forgot the name.)
F3 Extrude, Start Offset `rib_t`: the start follows the parameter.
F5 A design in inches, Extrude `10 mm`, then a taper typed and taken back: still 10 mm (it became
   9.906: the box shows "0.39 in" and read that back)."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
FRONT = App.Rotation(V(1, 0, 0), 90)
s = {}
CORNER = 9500.0  # the L-shaped part
RIB = 0.5 * 35 * 25  # the triangle under the rib's line


def dialog():
    from fission180 import taskui

    return taskui.current()


def new_sketch(points, rotation=None, closed=True):
    from fission180 import commands

    sketch = commands.ensure_body().newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 0), rotation or App.Rotation())
    st.add_lines(sketch, points, closed)
    return sketch


def start(command, sketch=None, sub=""):
    Gui.Selection.clearSelection()
    if sketch is not None:
        if sub:
            Gui.Selection.addSelection(sketch.Document.Name, sketch.Name, sub)
        else:
            Gui.Selection.addSelection(sketch)
    Gui.runCommand("Fission180_" + command)


def solid(points, rotation=None, **options):
    from fission180 import extrude

    sketch = new_sketch(points, rotation)
    extrude.make(sketch.getParentGeoFeatureGroup(), sketch, options)
    sketch.ViewObject.Visibility = False
    App.ActiveDocument.recompute()


def parameter(value, new=False):
    """Change Parameters: rib_t = value."""
    from fission180 import parameters

    doc = App.ActiveDocument
    if new:
        parameters.add_user(doc, "rib_t", "mm", value)
    else:
        parameters.set_user(doc, "rib_t", value)
    doc.recompute()


def f1_rib():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("FormulaRib")
    solid(
        [(0, 0), (60, 0), (60, 5), (5, 5), (5, 40), (0, 40)],
        FRONT,
        distance=20,
        direction="symmetric",
    )
    parameter("3", new=True)
    start("Rib", new_sketch([(5, 30), (40, 5)], FRONT, closed=False), "Edge1")


def f1_type():
    ui.type_into(dialog().thickness.widget, "rib_t")


def f1_shown():
    p = dialog()
    h.check("F1 3 mm thick", st.near(st.volume(), CORNER + RIB * 3), st.volume())
    h.check("F1 the formula is listed", "rib_t" in p.formula_label.text(), p.formula_label.text())
    h.task_button("OK")


def f1_follow():
    h.check("F1 made", dialog() is None)
    parameter("5")
    h.check("F1 rib_t = 5: 5 mm thick", st.near(st.volume(), CORNER + RIB * 5), st.volume())
    st.edit_in_timeline("Rib 1")


def f1_edit():
    p = dialog()
    if not h.check("F1 the rib opens", p is not None):
        return
    h.check("F1 5 mm and its formula", p.thickness.value() == 5.0, p.thickness.value())
    h.check("F1 the formula again", "rib_t" in p.formula_label.text(), p.formula_label.text())
    ui.type_into(p.thickness.widget, "4")


def f1_plain():
    h.check("F1 no formula any more", dialog().formula_label.text() == "")
    h.task_button("OK")


def f1_free():
    parameter("6")
    h.check("F1 rib_t moves it no more: 4 mm", st.near(st.volume(), CORNER + RIB * 4), st.volume())


def f2_hole():
    App.newDocument("HoleDigits")
    solid([(0, 0), (60, 0), (60, 40), (0, 40)], distance=20)
    h.fit()
    start("Hole")


def f2_place():
    h.click(V(30, 20, 20))


def f2_x():
    ui.type_into(dialog().pos_x.widget, "7.1235")


def f2_ok():
    h.task_button("OK")


def f2_edit():
    st.edit_in_timeline("Hole 1")


def f2_y():
    if h.check("F2 the hole opens", dialog() is not None):
        ui.type_into(dialog().pos_y.widget, "15")


def centre():
    for face in h.body().Shape.Faces:
        if "Cylinder" in face.Surface.TypeId:
            return face.Surface.Center
    return None


def f2_stays():
    c = centre()
    h.check(
        "F2 Y 15, X still 7.1235",
        c is not None and abs(c.x - 7.1235) < 1e-6 and abs(c.y - 15.0) < 1e-6,
        c,
    )
    h.task_button("OK")


def f4_hole():
    App.newDocument("HoleFormula")
    solid([(0, 0), (60, 0), (60, 40), (0, 40)], distance=20)
    parameter("12", new=True)
    h.fit()
    start("Hole")


def f4_x():
    ui.type_into(dialog().pos_x.widget, "rib_t")


def f4_y():
    ui.type_into(dialog().pos_y.widget, "rib_t + 5")


def f4_ok():
    c, listed = centre(), dialog().formulas.text()
    h.check("F4 at 12, 17", c is not None and (c - V(12, 17, c.z)).Length < 1e-6, c)
    h.check("F4 both listed", "X = rib_t" in listed and "Y = rib_t" in listed, listed)
    h.task_button("OK")


def f4_follows():
    parameter("20")
    c = centre()
    h.check("F4 rib_t = 20: at 20, 25", c is not None and (c - V(20, 25, c.z)).Length < 1e-6, c)
    st.edit_in_timeline("Hole 1")


def f4_edit():
    p = dialog()
    if not h.check("F4 the hole opens", p is not None):
        return
    h.check("F4 its formulas again", "X = rib_t" in p.formulas.text(), p.formulas.text())
    h.fit()
    s["to"] = V(45, 10, 20)
    h.click(s["to"])


def f4_clicked():
    h.check("F4 clicked elsewhere: no formulas", dialog().formulas.text() == "")
    h.task_button("OK")


def f4_free():
    c = centre()
    parameter("30")
    h.check("F4 it stays where it was clicked", (centre() - c).Length < 1e-6, (c, centre()))
    h.check("F4 ...near 45, 10", (c - V(45, 10, c.z)).Length < 1.0, c)


def f3_extrude():
    App.newDocument("StartFormula")
    parameter("3", new=True)
    start("Extrude", new_sketch([(0, 0), (40, 0), (40, 30), (0, 30)]))


def f3_type():
    p = dialog()
    ui.type_into(p.distance.widget, "10")
    ui.choose(p.start, "Offset")


def f3_offset():
    ui.type_into(dialog().start_offset.widget, "rib_t")


def f3_ok():
    h.check("F3 listed", "rib_t" in dialog().formulas.text(), dialog().formulas.text())
    h.task_button("OK")


def f3_follows():
    box = h.body().Shape.BoundBox
    h.check("F3 from 3 to 13", st.near(box.ZMin, 3) and st.near(box.ZMax, 13), (box.ZMin, box.ZMax))
    parameter("7")
    box = h.body().Shape.BoundBox
    h.check("F3 rib_t = 7: 7 to 17", st.near(box.ZMin, 7) and st.near(box.ZMax, 17), (box.ZMin, box.ZMax))


def f5_inches():
    from fission180 import browser_ui

    App.newDocument("InchDigits")
    browser_ui.set_units(App.ActiveDocument, 3)  # Imperial decimal: inches
    start("Extrude", new_sketch([(0, 0), (40, 0), (40, 30), (0, 30)]))


def f5_type():
    ui.type_into(dialog().distance.widget, "10 mm")


def f5_taper():
    ui.type_into(dialog().taper.widget, "1")


def f5_straight():
    ui.type_into(dialog().taper.widget, "0")


def f5_stays():
    h.check("F5 still 10 mm", st.near(st.volume(), 12000.0), st.volume())
    h.task_button("OK")


h.run(
    "create_formulas_kept",
    [
        f1_rib,
        f1_type,
        f1_shown,
        f1_follow,
        f1_edit,
        f1_plain,
        f1_free,
        f2_hole,
        f2_place,
        f2_x,
        f2_ok,
        f2_edit,
        f2_y,
        f2_stays,
        f4_hole,
        f2_place,
        f4_x,
        f4_y,
        f4_ok,
        f4_follows,
        f4_edit,
        f4_clicked,
        f4_free,
        f3_extrude,
        f3_type,
        f3_offset,
        f3_ok,
        f3_follows,
        f5_inches,
        f5_type,
        f5_taper,
        f5_straight,
        f5_stays,
    ],
    paced_by="state",
)
