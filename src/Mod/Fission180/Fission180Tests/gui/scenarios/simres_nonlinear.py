# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Nonlinear Static Stress study in the window (track H1): a steel strip of 100 x 10 x 4 mm, held at one
end, that bends far, yields and is let go.

A  Study Settings: a table for the load curve; a wrong time greys OK and says why; then "Comes on, then
   off again" with 4 steps. One Undo takes it back, Redo brings it again.
B  Study Materials: Advanced Properties, "Elastic, then yields" with a yield strength typed.
C  The force's dialog: a table of its own, and back to the study's curve.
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
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 120.0},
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
    ui.choose(box, "Elastic, then a stress-strain table")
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
    text = " ".join(setup_steps.browser_labels())
    h.check("the browser says so", "own load curve" in text, text)
    h.shot("browser")
    setup_steps.undo()


def c_undone():
    h.check("one Undo: the study's again", _curve() is None, _curve())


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
    ],
    paced_by="state",
)
