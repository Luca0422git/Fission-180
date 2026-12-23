# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time in the window (track E, second version): a steel beam of 100 x 10 x 10 mm at 20 °C
whose one end is put at 120 °C.

A  Study Settings: Heat over Time ticked, 100 s typed, 10 moments; OK. One Undo takes it back,
   Redo brings it again.
B  Solved: the results open on the last moment with the time slider in the view; the legend's
   range is that of every moment, and stays when the slider is moved to another one.
C  Play goes on from there to the end and stops; Animate does the same as Play.
D  Heat Curve: two clicks on the top make two curves, the one nearer the hot end is hotter; a
   temperature typed: when each reaches it. The chart lists every line's value under the mouse.
E  Results Details name the moment; the report has the list of moments and the curve.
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
PATH = os.path.join(s.OUT, "simres_heat_over_time.html")


def setup():
    from fission180 import simulation

    if os.path.isfile(PATH):
        os.remove(PATH)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("HeatTime")
    bar = s.beam(doc)
    study = simulation.create_study(doc, "thermal")
    simulation.add_item(
        study, "load", "applied_temperature", [(bar, s.face_at_x(bar, 0.0))], {"temperature": 120.0}
    )
    h.fit()


def enter():
    s.workspace("Simulation")


def _settings():
    from fission180 import simulation

    return simulation.settings(s.study())


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    setup_steps.menu_item("MANAGE", "Settings")


def a_type():
    field = s.panel_field
    on = field("Fission180SimOverTime", QtWidgets.QCheckBox)
    if not h.check("Heat over Time is there", on is not None):
        return
    h.check("the time is greyed until it is on", not field("Fission180SimDuration").isEnabled())
    spot = QtCore.QPoint(10, on.height() // 2)  # (its box: the row is wider than its words)
    QtTest.QTest.mouseClick(on, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    ui.choose(field("Fission180SimDurationUnit", QtWidgets.QComboBox), "s")
    ui.type_into(field("Fission180SimDuration"), "100")
    ui.type_into(field("Fission180SimMoments"), "10")
    h.shot("settings")
    setup_steps.ok()


def a_check():
    found = _settings()
    h.check(
        "kept: 100 s, 10 moments",
        found["over_time"] and found["duration"] == 100.0 and found["moments"] == 10,
        {k: found[k] for k in ("over_time", "duration", "moments")},
    )
    setup_steps.undo()


def a_undone():
    h.check("one Undo takes it back", not _settings()["over_time"])
    setup_steps.redo()


def a_redone():
    h.check("Redo brings it again", _settings()["over_time"] and _settings()["duration"] == 100.0)
    s.solve(s.study())


# -- B ------------------------------------------------------------------------------------------
def b_open():
    from fission180 import simulation_ui

    h.check("the results opened", simulation_ui.open_results(s.study()))


def _bar():
    session = s.session()
    return session.time_bar if session is not None else None


def _span():
    lo, hi, _reverse = s.session().scale()
    return round(lo, 3), round(hi, 3)


def b_check():
    h.shot("last-moment")
    bar = _bar()
    if not h.check("the time slider is in the view", bar is not None and bar.isVisible()):
        return
    h.check("at the end", bar.said.text() == "1 min 40 s", bar.said.text())
    h.check("11 places: the start and 10 moments", bar.slider.maximum() == 10)
    state["span"] = _span()
    h.check("the colours run over every moment", state["span"][0] < 20.5, state["span"])
    state["hot"] = s.stats("temperature")["min"]
    bar.slider.setFocus()
    for _press in range(8):  # (the arrow keys, as a person who wants one moment)
        QtTest.QTest.keyClick(bar.slider, QtCore.Qt.Key_Left)


def b_moved():
    from fission180 import simulation

    h.shot("early-moment")
    bar, session = _bar(), s.session()
    h.check("20 s", bar.said.text() == "20 s", bar.said.text())
    h.check("the study remembers it", simulation.shown_case(s.study()) == "t2")
    h.check("not out of date", not session.out_of_date)
    h.check("the same colours", _span() == state["span"], _span())
    cold = float(session.data.values("temperature").min())
    h.check("the far end is colder than later", cold < state["hot"] - 5, (cold, state["hot"]))
    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("the legend names the time", verdict.startswith("20 s:"), verdict)
    case = s.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)
    h.check("and its list follows", case.currentText() == "20 s", case.currentText())


# -- C ------------------------------------------------------------------------------------------
def c_play():
    s.click_widget(_bar().play_button)
    h.check("it plays", _bar().playing() and _bar().play_button.text() == "Stop")


def _ended():
    return not _bar().playing()


def c_end():
    h.check("to the end", _bar().slider.value() == 10, _bar().slider.value())
    s.big("Animate")


def c_again():
    h.check("Animate plays it from the start", _bar().playing())
    s.click_widget(_bar().play_button)


def c_stopped():
    h.check("Stop stops it", not _bar().playing())
    h.check("somewhere", 0 <= _bar().slider.value() <= 10)


# -- D ------------------------------------------------------------------------------------------
def d_open():
    s.click_widget(_bar().curve_button)


def _panel():
    panel = s.task_panel()
    return panel if panel is not None and panel.title == "Heat Curve" else None


def d_near():
    if h.check("Heat Curve opened", _panel() is not None):
        h.click(App.Vector(20, 5, 10))


def d_far():
    h.check("one curve", len(_panel().chart.data["series"]) == 1)
    h.click(App.Vector(80, 5, 10))


def d_ask():
    series = _panel().chart.data["series"]
    if not h.check("two curves", len(series) == 2, len(series)):
        return
    near, far = (row["values"] for row in series)
    h.check("both from the start's 20 °C", abs(near[0] - 20) < 0.01 and abs(far[0] - 20) < 0.01)
    h.check("nearer the hot end is hotter", all(a > b for a, b in zip(near[1:], far[1:])))
    h.check("two colours", series[0]["colour"] != series[1]["colour"])
    ui.type_into(_panel().asked, "40")


def d_answer():
    panel = _panel()
    said = panel.answer.text()
    h.check("when each reaches 40 °C", "P1 reaches 40 °C after" in said and "P2" in said, said)
    chart = panel.chart
    at = chart.place(50.0, 40.0).toPoint()
    QtTest.QTest.mouseMove(chart, at)
    chart.mouseMoveEvent(_Move(at))
    h.check("the chart reads the moment under the mouse", chart.hover == 5, chart.hover)
    h.check("every line there, and the part", len(chart.readout_rows(5)) == 3)
    h.shot("curve")
    h.task_button("Close")


class _Move:
    def __init__(self, at):
        self.at = at

    def pos(self):
        return self.at


# -- E ------------------------------------------------------------------------------------------
def e_details():
    h.check("the probes stay", len(s.session().probes) == 2)
    s.big("Results Details")


def e_details_check():
    dialog = s.dialog("Fission180SimDetails")
    if h.check("Results Details open", dialog is not None):
        text = dialog.headline.text()
        h.check("it names the time", "the temperatures go from" in text, text)
        h.shot("details")
        dialog.close()
    _bar().slider.setFocus()
    QtTest.QTest.keyClick(_bar().slider, QtCore.Qt.Key_End)


def e_report():
    from fission180 import simulation_results_panels as panels

    panels.write(s.session(), PATH)
    with open(PATH, encoding="utf-8") as handle:
        text = handle.read()
    for what in ("<th>Moment</th>", "Start temperature", "The model itself", "over the time"):
        h.check("the report has %s" % what, what in text)
    h.check("pictures of one moment and the curve", 3 <= text.count("<img ") <= 5)


h.run(
    "simres_heat_over_time",
    [
        setup,
        enter,
        a_open,
        a_type,
        a_check,
        a_undone,
        a_redone,
        b_open,
        b_check,
        b_moved,
        c_play,
        s.wait_until(_ended, "the end"),
        c_end,
        c_again,
        c_stopped,
        d_open,
        d_near,
        d_far,
        d_ask,
        d_answer,
        e_details,
        e_details_check,
        e_report,
    ],
    paced_by="state",
)
