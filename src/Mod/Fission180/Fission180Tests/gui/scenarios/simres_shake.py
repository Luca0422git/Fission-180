# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much a part shakes, in the window (track E, second version): a steel beam of 100 x 10 x 10 mm held
at one end, 50 N swinging at the other.

A  Study Settings of a Modal Frequencies study: Shake at a Frequency ticked, 400 Hz and 4 % typed;
   What Shakes: How Hard is greyed for the loads, not for what holds it. OK.
B  Solved: the results open on the shaking, in mm, not on a mode; its list has both, the stress is
   there; Animate swings to both sides.
C  A mode chosen in the legend: Mode Shape; back to the shaking: Displacement again.
D  Shake Curve: a click on the end makes a line with its peak at the first vibration; another
   frequency typed: how far it swings there.
E  Two load cases in a Thermal study: the browser's New Load Case is there for it, and the legend
   lists both after the solve.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as s
from Fission180Tests.gui import simsetup_steps as setup_steps

state = {}
PATH = os.path.join(s.OUT, "simres_shake.html")


def setup():
    from fission180 import simulation

    if os.path.isfile(PATH):
        os.remove(PATH)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Shake")
    bar = s.beam(doc)
    study = simulation.create_study(doc, "modal")
    near, far = s.face_at_x(bar, 0.0), s.face_at_x(bar, 100.0)
    simulation.add_item(study, "constraint", "fixed", [(bar, near)])
    push = {"magnitude": 50.0, "direction": "vector", "vector": [0, 0, -1]}
    simulation.add_item(study, "load", "force", [(bar, far)], push)
    simulation.set_settings(study, {"modes": 3})
    h.fit()


def enter():
    s.workspace("Simulation")


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    setup_steps.menu_item("MANAGE", "Settings")


def a_type():
    field = s.panel_field
    on = field("Fission180SimShake", QtWidgets.QCheckBox)
    if not h.check("Shake at a Frequency is there", on is not None):
        return
    h.check("the rest greyed until it is on", not field("Fission180SimShakeHz").isEnabled())
    spot = QtCore.QPoint(10, on.height() // 2)
    QtTest.QTest.mouseClick(on, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    ui.type_into(field("Fission180SimShakeHz"), "400")
    ui.type_into(field("Fission180SimDamping"), "4")
    h.check("How Hard is not for loads", not field("Fission180SimShakeG").isEnabled())
    by = field("Fission180SimShakeBy", QtWidgets.QComboBox)
    ui.choose(by, "What holds it shakes")
    h.check("but for what holds it", field("Fission180SimShakeG").isEnabled())
    ui.choose(by, "The loads swing to and fro")
    h.shot("settings")
    setup_steps.ok()


def a_check():
    from fission180 import simulation

    found = simulation.settings(s.study())
    kept = [found[k] for k in ("shake", "shake_hz", "damping", "shake_by")]
    h.check("kept", kept == [True, 400.0, 4.0, "loads"], kept)
    s.solve(s.study())


# -- B ------------------------------------------------------------------------------------------
def b_open():
    from fission180 import simulation_ui

    h.check("the results opened", simulation_ui.open_results(s.study()))


def _case():
    return s.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)


def b_check():
    h.shot("shaking")
    h.check("the shaking first", _case().currentText() == "Shaking at 400 Hz", _case().currentText())
    session = s.session()
    h.check("in mm", session.result == "displacement" and session.unit() == "mm", session.unit())
    box = s.legend_widget("Fission180SimResultGroup", QtWidgets.QComboBox)
    names = [box.itemText(i) for i in range(box.count())]
    h.check("Displacement and Stress", names == ["Displacement", "Stress"], names)
    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("said in a few words", verdict.startswith("Swings ") and "400 Hz" in verdict, verdict)
    s.choose_result("Stress")


def b_stress():
    session = s.session()
    h.check("its stress", session.result == "von_mises" and s.stats("von_mises")["max"] > 1)
    s.big("Animate")
    state["factors"] = set()


def _both_ways():
    session = s.session()
    if session is not None and session.display is not None:
        state["factors"].add(session.display.factor)
    return min(state["factors"]) < 0.0 < max(state["factors"])


def b_swings():
    h.check("it swings to both sides", _both_ways())
    s.session().close_animation()


# -- C ------------------------------------------------------------------------------------------
def c_mode():
    from fission180 import simulation

    state["shaking"] = simulation.shown_case(s.study())
    ui.choose(_case(), simulation.case_label(s.study(), "m1"))


def c_mode_check():
    session = s.session()
    h.check("a mode's shape", session.kind == "modal" and session.result == "mode", session.result)
    h.check("Heat Curve is not for it", not Gui.Command.get("Fission180_SimResultsHeatCurve").isActive())
    ui.choose(_case(), "Shaking at 400 Hz")


def c_back():
    session = s.session()
    h.check("the shaking again", session.kind == "shake" and session.result == "displacement")


# -- D ------------------------------------------------------------------------------------------
def d_open():
    s.menu("INSPECT", "Shake Curve")


def _panel():
    panel = s.task_panel()
    return panel if panel is not None and panel.title == "Shake Curve" else None


def d_click():
    if h.check("Shake Curve opened", _panel() is not None):
        h.click(App.Vector(98, 5, 10))


def d_line():
    data = _panel().chart.data
    if not h.check("a line for the point", len(data["series"]) == 1, len(data["series"])):
        return
    values = data["series"][0]["values"]
    peak = data["x"][values.index(max(values))]
    first = s.summary()["modes"][0]["hz"]
    h.check("its peak at the first vibration", abs(peak - first) < 0.02 * first, (peak, first))
    ui.type_into(_panel().asked, "%.0f" % first)


def d_answer():
    said = _panel().answer.text()
    h.check("how far there", "the part swings up to" in said, said)
    first, point = s.summary()["modes"][0]["hz"], _panel().chart.data["marks"][0][1]
    h.check("many times as far as at 400 Hz", point > 5 * s.stats("displacement")["max"], (first, point))
    h.shot("curve")
    h.task_button("Close")


def d_report():
    from fission180 import simulation_results_panels as panels

    panels.write(s.session(), PATH)
    with open(PATH, encoding="utf-8") as handle:
        text = handle.read()
    for what in ("Shaking at 400 Hz, Displacement", "over the frequency", "<th>Frequency</th>"):
        h.check("the report has %s" % what, what in text)


# -- E ------------------------------------------------------------------------------------------
def e_study():
    from fission180 import simulation, simulation_browser, simulation_ui

    doc = App.ActiveDocument
    bar = s.body()
    study = simulation.create_study(doc, "thermal")
    near = s.face_at_x(bar, 0.0)
    simulation.add_item(study, "load", "applied_temperature", [(bar, near)], {"temperature": 90.0})
    simulation_browser.load_case(doc, study, "new")
    h.check("a second load case", len(simulation.load_cases(study)) == 2)
    simulation.add_item(study, "load", "applied_temperature", [(bar, near)], {"temperature": 40.0})
    s.solve(study)
    h.check("opened", simulation_ui.open_results(study))


def e_check():
    box = _case()
    names = [box.itemText(i) for i in range(box.count())]
    h.check("both in the legend", names == ["Load Case 1", "Load Case 2"], names)
    h.check("the second one shown", abs(s.stats("temperature")["max"] - 40) < 0.01)
    ui.choose(box, "Load Case 1")


def e_first():
    h.check("the first one's 90 °C", abs(s.stats("temperature")["max"] - 90) < 0.01)
    h.check("no slider: it is not over time", s.session().time_bar is None)


h.run(
    "simres_shake",
    [
        setup,
        enter,
        a_open,
        a_type,
        a_check,
        b_open,
        b_check,
        b_stress,
        s.wait_until(_both_ways, "swinging"),
        b_swings,
        c_mode,
        c_mode_check,
        c_back,
        d_open,
        d_click,
        d_line,
        d_answer,
        d_report,
        e_study,
        e_check,
        e_first,
    ],
    paced_by="state",
)
