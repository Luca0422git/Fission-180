# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy and a pattern of components follow a parameter after OK, as in Fusion (known
issue: "The Move dialog and a pattern of components take a parameter's value once and do
not follow it later"). Only real input; the parameters are made by script.

Setup: a 20 x 10 x 10 block at x 20..40, y -5..5 made into the component "Spoke", and a root
body "Hub" (a 10 x 10 box at x -5..5, y 60..70). User parameters: Shift = 10 mm, Count = 3,
Gap = 30 mm.

  M  M (Move/Copy), the Hub clicked, X Distance typed `Shift`: the dialog lists
     "X Distance = Shift", the Hub moves 10 mm. OK.
  C  MODIFY > Change Parameters, Shift 25, OK: the Hub follows (x 20..30). Ctrl+Z: back at
     x 5..15 (Shift 10); Ctrl+Y: at 20 again.
  E  The Move double-clicked in the timeline: the dialog shows X Distance 25 and lists
     "X Distance = Shift"; `Shift * 2` typed, OK: x 45..55.
  P  Rectangular Pattern, Pattern Type Components, Spoke clicked, the X axis, Quantity typed
     `Count`, Distance `Gap`, Distance Type Spacing: copies at x 50 and 80 (it was refused:
     "A pattern of components takes a plain number as its quantity"). OK.
  Q  Change Parameters, Count 5: 4 copies (50, 80, 110, 140); Ctrl+Z: 2 again.
  S  Saved, closed, opened: Change Parameters, Gap 40 and Shift 5: the copies at 60 and 100,
     the Hub at x 5..15.
  U  The Hub made a component (Spoke, the first component, is grounded: it cannot be
     moved). M, Move Object Components, the Hub clicked, X Distance typed `Shift`: it moves
     5 mm, and no formula is listed (without Capture Position the move is no timeline step,
     so nothing could follow the parameter; Fusion keeps no feature for it either). Capture
     Position ticked: "X Distance = Shift" listed. OK: a Move step; Shift 9: the Hub goes
     8 mm (its own Move, Shift * 2) plus 9 mm (the component's Move).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
state = {}


def spoke():
    return c.part("Spoke")


def hub():
    return App.ActiveDocument.getObject(state["hub"])


def hub_x():
    box = hub().Shape.BoundBox
    return round(box.XMin, 6)


def copies_x():
    from fission180 import component_pattern

    step = App.ActiveDocument.getObject(state.get("pattern", ""))
    if step is None:
        return []
    return sorted(round(c.box_of(x)[0], 3) for x in component_pattern.copies(step))


# -- setup ----------------------------------------------------------------------------------------
def new_design():
    bs.new_design("FollowParameters")()


def setup_component():
    found = cs.bodies()
    h.check("two bodies", len(found) == 2, [x.Label for x in found])
    state["b1"], state["hub"] = found[0].Name, found[1].Name
    state["l1"] = found[0].Label
    t.row_menu(state["l1"], "Create Components from Bodies")


def setup_rename():
    cs.rename_row(state["l1"], "Spoke")


def setup_parameters():
    from fission180 import parameters

    doc = App.ActiveDocument
    h.check("Spoke exists", spoke() is not None, c.labels())
    parameters.add_user(doc, "Shift", "mm", "10")
    parameters.add_user(doc, "Count", "", "3")
    parameters.add_user(doc, "Gap", "mm", "30")
    doc.recompute()
    doc.clearUndos()
    h.check("the Hub at x -5", hub_x() == -5, hub_x())


# -- Change Parameters ----------------------------------------------------------------------------
def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def type_expression(name, text):
    """Double-click the parameter's Expression cell, type, Enter."""
    d = dialog()
    row = -1
    for r in range(d.user.rowCount()):
        if d.user.item(r, 0).data(QtCore.Qt.UserRole) == name:
            row = r
    if not h.check("%s is in the table" % name, row >= 0):
        return
    view = d.user
    rect = view.visualItemRect(view.item(row, 2))
    view.window().activateWindow()
    view.window().raise_()
    QtWidgets.QApplication.processEvents()
    w.double_click(view.viewport(), rect.center())
    editors = [e for e in view.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor opened in the cell", bool(editors)):
        return
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()


def change(tag, *pairs):
    def open_dialog():
        si.menu_item("MODIFY", "Change Parameters")

    open_dialog.done = lambda: dialog() is not None
    open_dialog.done_what = "the Parameters dialog is open"
    open_dialog.__name__ = "params_open_%s" % tag
    steps = [open_dialog]
    for i, (name, text) in enumerate(pairs):

        def typed(name=name, text=text):
            type_expression(name, text)

        typed.__name__ = "params_type_%s_%d" % (tag, i)
        steps.append(typed)

    def ok():
        d = dialog()
        h.check("%s: no complaint" % tag, d.message.text() == "", d.message.text())
        buttons = d.findChildren(QtWidgets.QPushButton)
        w.click([x for x in buttons if x.text().replace("&", "") == "OK"][0])

    ok.done = lambda: dialog() is None
    ok.done_what = "the Parameters dialog closed"
    ok.__name__ = "params_ok_%s" % tag
    steps.append(ok)
    return steps


# -- M --------------------------------------------------------------------------------------------
def m_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.press("m")


def m_click():
    h.click(V(0, 65, 10))


def m_type():
    p = bs.panel()
    h.check(
        "M: Move/Copy is open with the Hub",
        p is not None and [x.Name for x in p.options.get("bodies", [])] == [state["hub"]],
        p and p.options.get("bodies"),
    )
    if p is not None:
        bs.type_value(p.distance_fields[0].widget, "Shift")


def m_typed():
    p = bs.panel()
    if not h.check("M: dialog open", p is not None):
        return
    h.check("M: X Distance keeps the formula", p.options["expressions"] == {"dx": "Shift"}, p.options)
    h.check("M: it is 10 mm now", abs(p.options["dx"] - 10) < 1e-9, p.options["dx"])
    h.check("M: the dialog lists it", "X Distance = Shift" in p.formulas.text(), p.formulas.text())
    h.check("M: the Hub moves 10 mm", hub_x() == 5, hub_x())
    h.task_button("OK")


def m_done():
    h.check("M: dialog closed", bs.panel() is None)
    moves = bs.steps_of_kind("MoveCopy")
    h.check("M: one Move step", len(moves) == 1, moves)
    if moves:
        state["move"] = moves[0].Name
    h.check("M: the Hub at x 5", hub_x() == 5, hub_x())


# -- C --------------------------------------------------------------------------------------------
def c_followed():
    h.check("C: Shift 25: the Hub follows to x 20", hub_x() == 20, hub_x())


def c_undo():
    bs.undo()


def c_undone():
    h.check("C: Ctrl+Z: the Hub back at x 5", hub_x() == 5, hub_x())


def c_redo():
    bs.redo()


def c_redone():
    h.check("C: Ctrl+Y: at x 20 again", hub_x() == 20, hub_x())


# -- E --------------------------------------------------------------------------------------------
def e_edit():
    step = App.ActiveDocument.getObject(state["move"])
    b.timeline_double_click(bs.timeline_title_of(step))


def e_open():
    p = bs.panel()
    if not h.check("E: the Move dialog opened on the step", p is not None and p.editing):
        return
    h.check("E: X Distance shows 25", abs(p.distance_fields[0].value() - 25) < 1e-6, p.distance_fields[0].value())
    h.check("E: and keeps the formula", p.options["expressions"].get("dx") == "Shift", p.options)
    h.check("E: the dialog lists it", "X Distance = Shift" in p.formulas.text(), p.formulas.text())
    bs.type_value(p.distance_fields[0].widget, "Shift * 2")


def e_typed():
    p = bs.panel()
    h.check("E: X Distance 50", p is not None and abs(p.options["dx"] - 50) < 1e-9, p and p.options["dx"])
    h.task_button("OK")


def e_done():
    h.check("E: dialog closed", bs.panel() is None)
    h.check("E: the Hub at x 45", hub_x() == 45, hub_x())


# -- P --------------------------------------------------------------------------------------------
def p_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    ps.menu("Rectangular Pattern")


def p_type():
    p = ps.panel()
    if h.check("P: Rectangular Pattern open", p is not None and p.kind == "rectangular", p):
        b.choose(p.pattern_type, "Components")


def p_pick():
    pl.click_on_plane(V(30, 0, 10))


def p_direction_box():
    p = ps.panel()
    h.check("P: Spoke picked", p is not None and p.options["objects"] == [(spoke(), "")], p and p.options)
    ps.click_box("direction")


def p_click_x():
    h.fit()
    pl.click_on_plane(V(10, 0, 0))


def p_values():
    p = ps.panel()
    d = p.options["direction"] if p else None
    h.check("P: the X axis is direction 1", d is not None and d[0].Role == "X_Axis", d)
    b.choose(p.distribution, "Spacing")


def p_quantity():
    ps.type_quantity(ps.panel().quantity, "Count")


def p_distance():
    p = ps.panel()
    h.check("P: Quantity = Count taken (not refused)", p.formula_error == "", p.formula_error)
    ps.type_value(p.distance_field.widget, "Gap")


def p_preview():
    p = ps.panel()
    h.check(
        "P: both formulas kept",
        p.options["expressions"].get("quantity") == "Count"
        and p.options["expressions"].get("distance") == "Gap",
        p.options["expressions"],
    )
    h.check("P: the dialog lists them", "Quantity = Count" in p.formulas.text(), p.formulas.text())
    h.check("P: no warning", p.message.text() == "", p.message.text())
    if p.target is not None:
        state["pattern"] = p.target.Name
    h.check("P: copies at x 50 and 80", copies_x() == [50.0, 80.0], copies_x())
    h.task_button("OK")


def p_done():
    h.check("P: dialog closed", ps.panel() is None)
    h.check("P: copies at x 50 and 80", copies_x() == [50.0, 80.0], copies_x())


def q_followed():
    h.check("Q: Count 5: 4 copies", copies_x() == [50.0, 80.0, 110.0, 140.0], copies_x())


def q_undo():
    bs.undo()


def q_undone():
    h.check("Q: Ctrl+Z: 2 copies again", copies_x() == [50.0, 80.0], copies_x())


# -- S --------------------------------------------------------------------------------------------
def s_save_close():
    state["path"] = os.path.join(tempfile.mkdtemp(), "follow_parameters.FCStd")
    App.ActiveDocument.saveAs(state["path"])
    App.closeDocument(App.ActiveDocument.Name)


def s_open():
    App.openDocument(state["path"])
    h.fit()


def s_reopened():
    h.check("S: reopened, the Hub at x 45", hub_x() == 45, hub_x())
    h.check("S: the copies at 50 and 80", copies_x() == [50.0, 80.0], copies_x())


def s_followed():
    h.check("S: Gap 40: the copies at 60 and 100", copies_x() == [60.0, 100.0], copies_x())
    h.check("S: Shift 5: the Hub at x 5", hub_x() == 5, hub_x())


# -- U --------------------------------------------------------------------------------------------
def hub_part():
    from fission180 import components

    return components.container_of(hub())


def u_make():
    t.row_menu(hub().Label, "Create Components from Bodies")


def u_made():
    part = hub_part()
    h.check("U: the Hub is in a component", part is not None, part)
    if part is not None:
        state["hub_part"] = part.Name


def u_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.press("m")


def u_switch():
    p = c.panel()
    if h.check("U: Move/Copy open", p is not None and p.title == "Move/Copy", p):
        c.choose(p.move_object, "Components", closes=True)


u_switch.done = lambda: c.component_panel() is not None
u_switch.done_what = "the components Move dialog"


def u_click():
    h.click(V(10, 65, 10))  # the Hub's top (x 5..15 now)


def u_type():
    p = c.component_panel()
    part = hub_part()
    if not h.check("U: the Hub's component picked", p is not None and part is not None
                   and p.options.get("components") == [part], p and p.options):
        return
    state["part_x"] = c.box_of(part)[0]
    h.check("U: Capture Position off", not p.capture.isChecked())
    c.type_value(p, "dx", "Shift")


def u_typed():
    p = c.component_panel()
    if not h.check("U: dialog open", p is not None):
        return
    h.check("U: it moved 5 mm (Shift's value)", abs(c.box_of(hub_part())[0] - state["part_x"] - 5) < 1e-6,
            (c.box_of(hub_part()), state["part_x"]))
    h.check(
        "U: no formula listed without Capture Position",
        not p.formulas.isVisible() and p.formulas.text() == "",
        p.formulas.text(),
    )
    c.toggle(p.capture)


def u_captured():
    p = c.component_panel()
    if not h.check("U: dialog open", p is not None):
        return
    h.check("U: Capture Position ticked", p.capture.isChecked())
    h.check("U: the formula is listed now", "X Distance = Shift" in p.formulas.text(), p.formulas.text())
    h.task_button("OK")


def u_done():
    from fission180 import component_move

    h.check("U: dialog closed", c.panel() is None)
    found = [x for x in component_move.steps(App.ActiveDocument) if component_move._component(x) is hub_part()]
    h.check("U: a Move step for the Hub's component", len(found) == 1, found)


def u_followed():
    # Shift 5 -> 9: the Hub's own Move (Shift * 2, section E) takes the body 8 mm further,
    # and the component's captured Move (Shift) takes it 9 mm from where it stood
    h.check("U: Shift 9: the body's Move and the component's both follow (8 + 9 mm)",
            abs(c.box_of(hub_part())[0] - state["part_x"] - 17) < 1e-6, (c.box_of(hub_part()), state["part_x"]))


h.run(
    "follow_parameters",
    t.watched(
        [new_design]
        + bs.box_steps("spoke", (20, -5, 40, 5), 10, V(6, -6, 0))
        + bs.box_steps("hub", (-5, 60, 5, 70), 10, V(6, -6, 0), new_body=True)
        + [setup_component, setup_rename, setup_parameters]
        + [m_open, m_click, m_type, m_typed, m_done]
        + change("shift25", ("Shift", "25"))
        + [c_followed, c_undo, c_undone, c_redo, c_redone]
        + [e_edit, e_open, e_typed, e_done]
        + [p_open, p_type, p_pick, p_direction_box, p_click_x, p_values, p_quantity]
        + [p_distance, p_preview, p_done]
        + change("count5", ("Count", "5"))
        + [q_followed, q_undo, q_undone]
        + [s_save_close, s_open, s_reopened]
        + change("reopened", ("Gap", "40"), ("Shift", "5"))
        + [s_followed]
        + [u_make, u_made, u_open, u_switch, u_click, u_type, u_typed, u_captured, u_done]
        + change("shift9", ("Shift", "9"))
        + [u_followed]
    ),
    paced_by="state",
)
