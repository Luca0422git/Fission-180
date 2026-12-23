# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Nonlinear Static Stress study in the window (track H1): a steel strip of 100 x 10 x 4 mm, held at one
end, that bends far, yields and is let go.

A  Study Settings: a table for the load curve; a wrong time greys OK and says why; then "Comes on, then
   off again" with 4 steps. One Undo takes it back, Redo brings it again.
B  Study Materials: Advanced Properties, "Elastic, then yields" with a yield strength typed.
C  The force's dialog: a table of its own, and back to the study's curve.
D  Solve: the results open on Displacement at the last step, true size, with the slider naming the steps
   and the verdict in amber (it yields); an earlier step moves further in the same colours; Play.
E  Step Curve: the movement of a clicked point over the steps, then the force that holds the strip.
F  Results Details lists the steps (a click shows one); the report has the settings, steps and curves.
G  Save, close, reopen: the results and the choices came back.
H  In an inch design Study Materials says it in psi.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as s
from Fission180Tests.gui import simsetup_steps as setup_steps

KIND = "nonlinear_static"
state = {}
PATH = os.path.join(s.OUT, "simres_nonlinear.html")


def setup():
    from fission180 import material, simulation
    from fission180 import simulation_core as core

    if os.path.isfile(PATH):
        os.remove(PATH)
    # (this type is offered once it is finished: switched on here only)
    core.STUDY_TYPES = tuple((k, t, ok or k == KIND) for k, t, ok in core.STUDY_TYPES)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Nonlinear")
    bar = s.beam(doc, "Strip", (100.0, 10.0, 4.0))
    material.assign(bar, "steel")
    study = simulation.create_study(doc, KIND)
    simulation.set_settings(study, {"mesh": {"size_mm": 4.0}})
    simulation.add_item(study, "constraint", "fixed", [(bar, s.face_at_x(bar, 0.0))])
    simulation.add_item(
        study,
        "load",
        "force",
        [(bar, s.face_at_x(bar, 100.0))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 78.0},
    )
    h.fit()


def enter():
    s.workspace("Simulation")


def _settings():
    from fission180 import simulation

    return simulation.settings(s.study())


def _ok_button():
    from fission180 import taskui

    return taskui.dialog_button("accept", enabled_only=False)


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    setup_steps.menu_item("MANAGE", "Settings")


def a_table():
    field = s.panel_field
    if not h.check("Number of Steps is there", field("Fission180SimSteps") is not None):
        return
    ui.type_into(field("Fission180SimSteps"), "4")
    table = field("Fission180SimLoadTable")
    h.check("no table yet", not table.isVisible())
    ui.choose(field("Fission180SimLoadCurve", QtWidgets.QComboBox), "Table")
    h.check("the table shows", table.isVisible())
    s.edit_cell(table, 1, 0, "0")
    wrong = field("Fission180SimLoadTableProblem").text()
    h.check("a wrong table is explained", "go up from row to row" in wrong, wrong)
    h.check("OK is grey", not _ok_button().isEnabled())
    h.shot("settings-wrong")
    s.edit_cell(table, 1, 0, "0,4")
    h.check("nothing wrong", not field("Fission180SimLoadTableProblem").isVisible())
    h.check("OK can be pressed", _ok_button().isEnabled())
    ui.click(field("Fission180SimLoadTableAdd"))
    h.check("a fourth row", table.rowCount() == 4)
    ui.click(field("Fission180SimLoadTableRemove"))
    h.shot("settings-table")
    ui.choose(field("Fission180SimLoadCurve", QtWidgets.QComboBox), "Comes on, then off again")
    h.shot("settings")
    setup_steps.ok()


def a_check():
    found = _settings()
    h.check("4 steps", found["steps"] == 4, found["steps"])
    h.check("on and off again", found["load_curve"] == "unload", found["load_curve"])
    h.check("the table is remembered", found["load_table"][1] == [0.4, 1.0], found["load_table"])
    setup_steps.undo()


def a_undone():
    h.check("one Undo takes it back", _settings()["steps"] == 10)
    setup_steps.redo()


def a_redone():
    h.check("Redo brings it again", _settings()["steps"] == 4)
    setup_steps.menu_item("MATERIALS", "Study Materials")


# -- B ------------------------------------------------------------------------------------------
def _choice():
    from fission180 import simulation_nonlinear as steps

    return steps.choice_of(s.study(), s.body("Strip"))


def b_material():
    field = s.panel_field
    box = field("Fission180SimBehaviour", QtWidgets.QComboBox)
    if not h.check("Advanced Properties are there", box is not None):
        return
    said = field("Fission180SimBehaviourSaid")
    h.check("what its data gives, in words", "yields at" in said.text(), said.text())
    h.shot("materials-auto")
    ui.choose(box, "Stress-strain table")
    table = field("Fission180SimStressTable")
    h.check("its table shows", table.isVisible() and table.rowCount() == 2)
    s.edit_cell(table, 0, 1, "0.01")
    h.check("a wrong one is explained", "starts at plastic strain 0" in said.text(), said.text())
    h.check("OK is grey", not _ok_button().isEnabled())
    h.shot("materials-table")
    ui.choose(box, "Elastic, then yields")
    h.check("OK again", _ok_button().isEnabled())
    ui.type_into(field("Fission180SimBehaviour_yield"), "200")
    h.check("said", "yields at 200 MPa" in said.text(), said.text())
    h.shot("materials")
    setup_steps.ok()


def b_check():
    found = _choice()
    h.check("kept", found == {"model": "plastic", "numbers": {"yield": 200.0}}, found)
    setup_steps.undo()


def b_undone():
    h.check("one Undo takes it back", _choice() == {}, _choice())
    setup_steps.redo()


def b_redone():
    h.check("Redo brings it again", _choice().get("model") == "plastic", _choice())
    setup_steps.double_click_row("Force 1")


# -- C ------------------------------------------------------------------------------------------
def _curve():
    from fission180 import simulation
    from fission180 import simulation_nonlinear as steps

    return steps.item_curve(simulation.items(s.study(), "load")[0])


def c_own():
    field = s.panel_field
    box = field("Fission180SimItemCurve", QtWidgets.QComboBox)
    if not h.check("the force has a Load Curve", box is not None):
        return
    h.check("it follows the study", box.currentText() == "Follows the study")
    ui.choose(box, "Own table")
    table = field("Fission180SimItemCurveTable")
    h.check("its table starts as the study's curve", table.isVisible() and table.rowCount() == 3)
    s.edit_cell(table, 1, 1, "0.5")
    h.shot("force")
    setup_steps.ok()


def c_check():
    h.check("kept", _curve() == ((0.0, 0.0), (0.5, 0.5), (1.0, 0.0)), _curve())
    text = setup_steps.browser_row("Force 1").toolTip(1)
    h.check("the browser says so", "own load curve" in text, text)
    h.shot("browser")
    setup_steps.undo()


def c_undone():
    h.check("one Undo: the study's again", _curve() is None, _curve())
    s.solve(s.study())


# -- D ------------------------------------------------------------------------------------------
def d_open():
    from fission180 import simulation_ui

    found = s.summary()
    h.check("solved over 4 steps", len(found.get("moments") or []) == 5, found.get("moments"))
    h.check("the results opened", simulation_ui.open_results(s.study()))


def _bar():
    session = s.session()
    return session.time_bar if session is not None else None


def _span():
    lo, hi, _reverse = s.session().scale()
    return round(lo, 4), round(hi, 4)


def _moved():
    """How far the free end is drawn from its place."""
    session = s.session()
    return session.factor() * float(abs(session.data.values("dz")).max())


def d_check():
    h.shot("results")
    session, bar = s.session(), _bar()
    if not h.check("the slider is in the view", bar is not None and bar.isVisible()):
        return
    h.check("it opens on Displacement", session.result == "displacement", session.result)
    h.check("true size", session.deformation == "actual" and session.factor() == 1.0)
    h.check("at the last step", bar.said.text() == "Load off", bar.said.text())
    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("the verdict: it yields", "yield" in verdict.lower(), verdict)
    h.check("in amber", session.legend_info["verdict"][0] == "meets", session.legend_info["verdict"])
    state["span"], state["left"] = _span(), _moved()
    h.check("something stays bent", state["left"] > 0.05, state["left"])
    bar.slider.setFocus()
    for _press in range(2):
        QtTest.QTest.keyClick(bar.slider, QtCore.Qt.Key_Left)


def d_full():
    bar = _bar()
    h.shot("full-load")
    h.check("its name", bar.said.text() == "100 % of the load", bar.said.text())
    h.check("the same colours", _span() == state["span"], _span())
    h.check("bent further than after", _moved() > state["left"] + 1, (_moved(), state["left"]))
    strain = [name for _key, name in _components("strain")]
    h.check("only the strains there are", strain == ["Equivalent", "Equivalent Plastic"], strain)
    s.choose_result("Strain", "Equivalent Plastic")


def _components(group):
    from fission180 import simulation_results_core as core

    return core.components(group, s.session().kind)


def d_plastic():
    from fission180 import simulation_nonlinear_core as nl

    h.shot("plastic-strain")
    most = s.session().data.stats("plastic_strain")["max"]
    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("the permanent strain the verdict names", nl.strain_text(most) in verdict, (most, verdict))
    h.check("more than rounding", most > nl.PERMANENT, most)
    s.choose_result("Displacement", "Total")
    s.click_widget(_bar().play_button)


def d_playing():
    h.check("it plays", _bar().playing())


def _ended():
    return not _bar().playing()


def d_end():
    h.check("to the last step", _bar().slider.value() == 4, _bar().slider.value())
    s.click_widget(_bar().curve_button)


# -- E ------------------------------------------------------------------------------------------
def _panel():
    panel = s.task_panel()
    return panel if panel is not None and panel.title == "Step Curve" else None


def e_point():
    if h.check("Step Curve opened", _panel() is not None):
        h.click(App.Vector(60, 5, 4))


def e_curve():
    chart = _panel().chart
    h.shot("curve")
    if not h.check("one curve", len(chart.data["series"]) == 1, chart.data["series"]):
        return
    values = chart.data["series"][0]["values"]
    h.check("it rises and comes back part of the way", values[2] > values[4] > values[0] == 0, values)
    whole = chart.data["band"][1]
    h.check("below the whole part's most", all(a <= b + 1e-6 for a, b in zip(values, whole)))
    ui.choose(_panel().what, "Force of Fixed 1")


def e_reaction():
    panel = _panel()
    h.shot("reaction")
    total = panel.chart.data["series"][0]["values"]
    held = _near(total[2], 78, 0.5) and _near(total[4], 0, 0.5)
    h.check("78 N at the full load, none after", held, total)
    said = panel.answer.text()
    h.check("in words", said.startswith("The most: 78 N ("), said)
    h.task_button("Close")


def _near(value, wanted, within):
    return abs(value - wanted) <= within


# -- F ------------------------------------------------------------------------------------------
def f_details():
    s.big("Results Details")


def f_details_check():
    dialog = s.dialog("Fission180SimDetails")
    if not h.check("Results Details open", dialog is not None):
        return
    h.shot("details")
    h.check("a row for every step", dialog.steps.rowCount() == 4, dialog.steps.rowCount())
    item = dialog.steps.item(0, 0)
    QtTest.QTest.mouseClick(
        dialog.steps.viewport(),
        QtCore.Qt.LeftButton,
        QtCore.Qt.NoModifier,
        dialog.steps.visualItemRect(item).center(),
    )


def f_stepped():
    h.check("a click shows the part there", _bar().said.text() == "50 % of the load", _bar().said.text())
    s.dialog("Fission180SimDetails").close()


def f_report():
    from fission180 import simulation_results_panels as panels

    panels.write(s.session(), PATH)
    with open(PATH, encoding="utf-8") as handle:
        text = handle.read()
    for what in ("<th>Moment</th>", "Number of steps", "Comes on, then off again", "over the steps"):
        h.check("the report has %s" % what, what in text)


# -- G ------------------------------------------------------------------------------------------
def g_save():
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-steps-"), "simres_nonlinear.FCStd")
    state["path"], state["most"] = path, s.summary()["spans"]["displacement"][1]
    s.doc().saveAs(path)
    App.closeDocument(s.doc().Name)


def g_reopen():
    App.openDocument(state["path"])
    h.fit()


def g_enter():
    s.workspace("Simulation")


def g_results():
    from fission180 import simulation_ui

    s.close_new_study_dialog()
    h.check("the results came back", simulation_ui.open_results(s.study()))


def g_check():
    session = s.session()
    h.shot("reopened")
    h.check("not out of date", not session.out_of_date)
    h.check("5 places again", _bar() is not None and _bar().slider.maximum() == 4)
    h.check("the same numbers", s.summary()["spans"]["displacement"][1] == state["most"])
    h.check("and the choices", _choice().get("model") == "plastic" and _settings()["steps"] == 4)


# -- H ------------------------------------------------------------------------------------------
def h_inch():
    from fission180 import browser_core, design_units

    design_units.set_units(s.doc(), {row[0]: row[2] for row in browser_core.UNITS}["in"])
    setup_steps.click_tab("sim_setup")
    setup_steps.menu_item("MATERIALS", "Study Materials")


def h_check():
    said = s.panel_field("Fission180SimBehaviourSaid")
    h.shot("inch")
    if h.check("Study Materials open", said is not None):
        h.check("psi in an inch design", "psi" in said.text(), said.text())
        given = s.panel_field("Fission180SimBehaviour_yield").text()
        h.check("the number too", given.startswith("29007"), given)
    s.esc()


h.run(
    "simres_nonlinear",
    [
        setup,
        enter,
        a_open,
        a_table,
        a_check,
        a_undone,
        a_redone,
        b_material,
        b_check,
        b_undone,
        b_redone,
        c_own,
        c_check,
        c_undone,
        d_open,
        d_check,
        d_full,
        d_plastic,
        d_playing,
        s.wait_until(_ended, "the end"),
        d_end,
        e_point,
        e_curve,
        e_reaction,
        f_details,
        f_details_check,
        f_stepped,
        f_report,
        g_save,
        g_reopen,
        g_enter,
        g_results,
        g_check,
        h_inch,
        h_check,
    ],
    paced_by="state",
)
