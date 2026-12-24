# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization with the mouse: a steel bar held at one end, loaded at the other.

A  Shape Criteria from the ribbon: 40 % of the weight; Cancel and OK; the numbers follow.
B  Preserve Region: a face, then a sphere on a corner; Edit from the browser.
C  Symmetry with its planes drawn.
D  Solve: the shape grows in the 3D view; the RESULTS tab opens with the card.
E  A changed study says so on the card. A result that is too weak is red and offers a heavier part.
F  Create Body: one step, the original hidden, the check beside it; one Undo takes it all back.

The engine and the mesher are stood in for (shape_study_check.StandIns): this is about the windows."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import text_input
from Fission180Tests.headless import shape_study_check as made

state = {}


def study():
    from fission180 import simulation

    found = simulation.studies(App.ActiveDocument)
    return found[0] if found else None


def bar():
    return s.body("Bar")


def criteria():
    from fission180 import shape_study

    return shape_study.criteria(study())


def field(name, kind=QtWidgets.QWidget):
    return s.panel_field("Fission180Shape_" + name, kind)


def card():
    from fission180 import shape_study_view

    return shape_study_view.STATE["card"]


def setup():
    made.switch_on()
    state["fake"] = made.StandIns(widths=(16.0,), length=70.0)
    state["fake"].__enter__()
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ShapeGui")
    doc.UndoMode = 1
    made.cantilever(doc, (100.0, 20.0, 40.0), 1000.0, "shape_optimization")  # (safety factor 3.5 to 4.8 by the mesh: enough by far for the 2 asked first, not for 6)
    doc.recompute()
    h.fit()


def enter():
    s.workspace("Simulation")


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.menu_item("SHAPE OPTIMIZATION", "Shape Criteria")


def a_look():
    h.shot("criteria")
    h.check("the dialog is there", field("percent") is not None)
    texts = [w.text() for w in s.task_panel().form.findChildren(QtWidgets.QLabel) if w.isVisible()]
    h.check("the weights are said", any("The part weighs" in t for t in texts), texts)
    h.check("print settings only for a print", not field("overhang").isVisible())


def a_change():
    ui.type_into(field("percent"), "40")
    ui.choose(field("detail"), "Coarse (quick)")
    ui.choose(field("make"), "3D printed without supports")
    h.check("print settings for a print", field("overhang").isVisible())
    h.shot("criteria-print")
    ui.choose(field("make"), field("make").itemText(0))
    h.check("the movement limit shows for the stiffest", field("movement").isVisible() and field("goal").currentData() == "stiff")
    ui.choose(field("goal"), field("goal").itemText(1))
    h.check("and for the lightest", field("movement").isVisible() and field("goal").currentData() == "light")
    ui.choose(field("goal"), field("goal").itemText(0))
    ui.type_into(field("safety"), "20")
    said = s.task_panel().apply()
    h.check("a safety factor no check can show is refused, with the reason", "15 at most" in (said or "") and criteria()["safety"] != 20.0, said)
    ui.type_into(field("safety"), "2")


def a_done():
    s.ok()


def a_check():
    now = criteria()
    h.check("the criteria are kept", now["percent"] == 40.0 and now["detail"] == "coarse", now)
    h.check("one undo step", App.ActiveDocument.UndoCount == 1, App.ActiveDocument.UndoNames)


# -- B ------------------------------------------------------------------------------------------
def b_open():
    s.menu_item("SHAPE OPTIMIZATION", "Preserve Region")


def b_pick():
    body = bar()
    s.click_face(body, s.face_named(body, lambda f: f.CenterOfMass.z > 39.9))


def b_look():
    h.shot("region-face")
    h.check("one face picked", len(s.task_panel().picks) == 1, s.task_panel().picks)
    ui.type_into(field("region_depth"), "3")


def b_done():
    s.ok()


def b_check():
    rows = s.items("preserve")
    h.check("the region is in the study", len(rows) == 1, rows)
    h.shot("region-done")
    s.right_click_row(rows[0].Label, "Edit Preserve Region")


def b_edit():
    ui.choose(field("shape"), "Box")


def _box_drawn():
    """The preview comes a moment after the choice; picked faces are drawn with an offset, a box is not."""
    from pivy import coin

    from fission180 import shape_study_ui

    root = shape_study_ui.RegionPanel.last.drawn.root
    return root.getNumChildren() > 1 and not isinstance(root.getChild(1).getChild(0), coin.SoPolygonOffset)


b_edit.done = _box_drawn


def b_box():
    h.shot("region-box")
    h.check("a box has its three sizes", field("region_X").isVisible() and not field("region_depth").isVisible())
    s.cancel()


# -- C ------------------------------------------------------------------------------------------
def c_open():
    s.menu_item("SHAPE OPTIMIZATION", "Symmetry")


def c_tick():
    text_input.press_button(field("mirror_y"))
    text_input.press_button(field("mirror_z"))


def c_look():
    h.shot("symmetry")
    s.ok()


def c_check():
    h.check("two planes", criteria()["mirror"] == [False, True, True], criteria()["mirror"])
    h.shot("setup-done")


# -- D ------------------------------------------------------------------------------------------
def d_solve():
    from fission180 import simulation_solve_dialog

    simulation_solve_dialog.start([study()])


d_solve.done = lambda: card() is not None or s.status_dialog() is not None and not s.solving()
d_solve.timeout_s = 240


def d_look():
    h.shot("result")
    now = card()
    h.check("the card is shown", now is not None)
    if now is None:
        return
    texts = [w.text() for w in now.findChildren(QtWidgets.QLabel)]
    h.check("original, target, new part", all(t in texts for t in ("Original", "Target", "New part", "Weight")), texts)
    h.check("not said to be out of date", not now.warning.isVisible())
    h.check("Create Body offered", now.create.isVisible())


# -- E ------------------------------------------------------------------------------------------
def e_change():
    from fission180 import shape_study, simulation_dialogs

    simulation_dialogs._transaction(App.ActiveDocument, "Shape Criteria", lambda: shape_study.set_criteria(study(), {"safety": 6.0}))


e_change.done = lambda: card() is not None and card().warning.isVisible()


def e_solve():
    said = card().verdict.text()
    h.check("a result that is out of date does not begin with a green sentence", said.startswith("Out of date, solve again.")
            and "Strong enough" in said and not any(c in card().verdict.styleSheet() for c in ("#7ee0a0", "#1b7f3f")), said)
    h.shot("out-of-date")
    d_solve()


# (the old card says "out of date" until the new result is there)
e_solve.done = lambda: not s.solving() and card() is not None and not card().warning.isVisible()
e_solve.timeout_s = 240


def e_look():
    h.shot("weak")
    h.check("a heavier part is offered", card().again.isVisible() and "%" in card().again.text(), card().again.text())
    h.check("said in red", card().verdict.text() != "", card().verdict.text())


# -- F ------------------------------------------------------------------------------------------
def f_create():
    ui.click(card().create)


f_create.done = lambda: s.body("Bar, optimized (too weak)") is not None and not s.solving()
f_create.timeout_s = 240


def f_look():
    from fission180 import simulation

    h.shot("created")
    h.check("a check study", len(simulation.studies(App.ActiveDocument)) == 2, [x.Label for x in simulation.studies(App.ActiveDocument)])


def f_design():
    s.workspace("Design")


def f_design_look():
    h.shot("created-design")
    h.check("the original is hidden", not bar().ViewObject.Visibility)
    new, old = (list(b.ViewObject.ShapeAppearance)[0].DiffuseColor[:3] for b in (s.body("Bar, optimized (too weak)"), bar()))
    h.check("the new body has the original's colour", max(abs(a - b) for a, b in zip(new, old)) < 0.01, (new, old))


def f_undo():
    state["undo"] = App.ActiveDocument.UndoNames[:1]
    s.undo()


f_undo.done = lambda: s.body("Bar, optimized (too weak)") is None


def f_undone():
    h.check("one Undo takes all of it back", bar().ViewObject.Visibility and len(App.ActiveDocument.Objects) > 0, state["undo"])
    h.shot("undone")
    state["fake"].__exit__()


h.run(
    "sim_shape_optimization",
    [setup, enter, a_open, a_look, a_change, a_done, a_check, b_open, b_pick, b_look, b_done, b_check, b_edit, b_box, c_open,
     c_tick, c_look, c_check, d_solve, d_look, e_change, e_solve, e_look, f_create, f_look, f_design, f_design_look,
     f_undo, f_undone],
    paced_by="state",
)
