# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RESULTS tab with the study types besides Static Stress (track E): one steel bar of
200 x 20 x 10 mm, held at one end, as four solved studies.

A  Modal Frequencies: the shape coloured; Animate swings it to both sides; Results Details lists
   the modes; Reaction Force and Load Case Attributes are not there for it.
B  Structural Buckling under twice what it can carry: the legend says that it buckles, in the
   colour of a failed target.
C  Thermal: no deformation scales and no animation, Temperature and Heat Flux in the drop-down.
D  Thermal Stress: Temperature beside Stress and Safety Factor, and the safety factor's verdict.
E  Report of the modal study with the three others, with pictures: every type says its own
   numbers.
F  Compare of the modal and the thermal study: said that they have no result in common.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as s

state = {}
PATH = os.path.join(s.OUT, "simres_study_types.html")
END, TOP = (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)


def _add(study, category, kind, name, options=None):
    from fission180 import simulation

    simulation.add_item(study, category, kind, [(s.body(), name)], options or {})


def setup():
    from fission180 import simulation

    if os.path.isfile(PATH):
        os.remove(PATH)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SimResTypes")
    bar = s.beam(doc, size=(200.0, 20.0, 10.0))
    near, far = s.face_at_x(bar, 0.0), s.face_at_x(bar, 200.0)
    # Euler: pi^2 E I / (2 L)^2 is about 21 kN for a steel of 210 GPa
    push = {"magnitude": 42000.0, "direction": "vector", "vector": list(END)}
    for kind in ("modal", "buckling", "thermal", "thermal_stress"):
        study = simulation.create_study(doc, kind)
        state[kind] = study.Name
        if kind != "thermal":
            _add(study, "constraint", "fixed", near)
        if kind == "buckling":
            _add(study, "load", "force", far, push)
        if kind.startswith("thermal"):
            _add(study, "load", "applied_temperature", near, {"temperature": 120.0})
            _add(study, "load", "convection", far, {"film": 200.0, "ambient": 20.0})
        s.solve(study)
    h.fit()


def enter():
    s.workspace("Simulation")


def _open(kind):
    def open_results():
        from fission180 import simulation_ui

        s.close_new_study_dialog()
        study = App.ActiveDocument.getObject(state[kind])
        h.check("%s opened" % kind, simulation_ui.open_results(study))

    open_results.__name__ = "open_" + kind
    return open_results


def _shown(kind):
    session = s.session()
    good = session is not None and session.study.Name == state[kind]
    h.check("the %s study's results show" % kind, good)
    h.shot(kind)
    return session if good else None


def _off(name):
    """A command of the RESULTS tab that is greyed now."""
    command = Gui.Command.get("Fission180_SimResults" + name)
    return command is not None and not command.isActive()


def _groups():
    box = s.legend_widget("Fission180SimResultGroup", QtWidgets.QComboBox)
    return [box.itemText(i) for i in range(box.count())] if box is not None else []


# -- A ------------------------------------------------------------------------------------------
def a_check():
    if _shown("modal") is None:
        return
    h.check("only its shape", _groups() == ["Mode Shape"], _groups())
    h.check("no Reaction Force", _off("Reactions"))
    h.check("Animate offered", not _off("Animate"))


def a_animate():
    s.big("Animate")
    state["factors"] = set()


def _both_ways():
    """The shape has been seen bent to both sides."""
    session = s.session()
    if session is not None and session.display is not None:
        state["factors"].add(session.display.factor)
    return min(state["factors"]) < 0.0 < max(state["factors"])


def a_swings():
    h.check("it swings to both sides", _both_ways(), sorted(state["factors"])[:3])
    session = s.session()
    h.check("back and forth", session.anim["mode"] == "mirror", session.anim["mode"])
    session.close_animation()


def a_details():
    s.big("Results Details")


def a_details_check():
    h.shot("modal-details")
    texts = [
        w.text()
        for d in QtWidgets.QApplication.topLevelWidgets()
        if d.isVisible()
        for w in d.findChildren(QtWidgets.QLabel)
    ]
    h.check("the details name the frequencies", any("Hz" in t for t in texts), texts[-12:])
    s.click_widget(_button("Close"))


def _button(text):
    for dialog in QtWidgets.QApplication.topLevelWidgets():
        if dialog.isVisible() and isinstance(dialog, QtWidgets.QDialog):
            for button in dialog.findChildren(QtWidgets.QPushButton):
                if button.text() == text and button.isVisible():
                    return button
    return None


# -- B ------------------------------------------------------------------------------------------
def b_check():
    session = _shown("buckling")
    if session is None:
        return
    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("said that it buckles", "Buckles at 0.49" in verdict, verdict)
    box = s.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)
    first = box.itemText(0) if box is not None else ""
    h.check("a factor near a half", "0.4" in first or "0.5" in first, first)


# -- C ------------------------------------------------------------------------------------------
def c_check():
    if _shown("thermal") is None:
        return
    h.check("Temperature and Heat Flux", _groups()[:2] == ["Temperature", "Heat Flux"], _groups())
    h.check("no stress", not any(g in ("Stress", "Safety Factor") for g in _groups()), _groups())
    h.check("nothing bends: no scales", _off("Actual") and _off("Adjusted"))
    h.check("nor an animation", _off("Animate"))
    s.choose_result("Heat Flux")


def c_flux():
    session = s.session()
    h.shot("heat-flux")
    h.check("the heat flux", session.result.startswith("heat_flux"), session.result)


# -- D ------------------------------------------------------------------------------------------
def d_check():
    session = _shown("thermal_stress")
    if session is None:
        return
    groups = _groups()
    h.check("stress and heat", {"Safety Factor", "Stress", "Temperature"} <= set(groups), groups)
    h.check("Reaction Force offered", not _off("Reactions"))
    s.choose_result("Temperature")


def d_temperature():
    session = s.session()
    h.check("its temperatures", session.result == "temperature", session.result)
    h.check("from 120 down", abs(s.stats("temperature")["max"] - 120.0) < 0.01)


# -- E ------------------------------------------------------------------------------------------
def e_report():
    s.big("Report")


def e_save():
    dialog = s.dialog("Fission180SimReport")
    if not h.check("Report opened", dialog is not None):
        return
    for row in range(dialog.studies.count()):
        item = dialog.studies.item(row)
        item.setCheckState(type(item.checkState()).Checked)
    ui.type_into(dialog.findChild(QtWidgets.QLineEdit, "Fission180SimReportPath"), PATH)
    h.shot("report")
    s.click_widget(dialog.findChild(QtWidgets.QPushButton, "Fission180SimReportSave"))


def e_check():
    if not h.check("written", os.path.isfile(PATH), PATH):
        return
    with open(PATH, encoding="utf-8") as handle:
        text = handle.read()
    for what in (
        "Modal Frequencies",
        "Structural Buckling",
        "Thermal Stress",
        "<th>Frequency</th>",
        "<th>Load Factor</th>",
        "BUCKLES",
        "Conductivity",
        "Temperature",
        "<h3>Heat</h3>",
    ):
        h.check("the report has %s" % what, what in text)
    h.check("with pictures of all", text.count("<img ") >= 12, text.count("<img "))


# -- F ------------------------------------------------------------------------------------------
def f_compare():
    from fission180 import commands

    said, before = [], commands.tell
    commands.tell = lambda text, *a, **k: said.append(text)
    try:
        doc = App.ActiveDocument
        done = s.results_ui().start_compare(
            [doc.getObject(state["modal"]), doc.getObject(state["thermal"])]
        )
    finally:
        commands.tell = before
    h.check("a shape and a temperature are not compared", not done and len(said) == 1, said)


h.run(
    "simres_study_types",
    [
        setup,
        enter,
        _open("modal"),
        a_check,
        a_animate,
        s.wait_until(_both_ways, "swinging"),
        a_swings,
        a_details,
        a_details_check,
        _open("buckling"),
        b_check,
        _open("thermal"),
        c_check,
        c_flux,
        _open("thermal_stress"),
        d_check,
        d_temperature,
        e_report,
        e_save,
        e_check,
        f_compare,
    ],
    paced_by="state",
)
