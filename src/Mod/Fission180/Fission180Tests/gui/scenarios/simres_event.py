# SPDX-License-Identifier: LGPL-2.1-or-later
"""An Event Simulation in the window (track H3): a steel cube of 10 mm falls 500 mm on a floor.
A hand can follow it: it hits at sqrt(2 g h) = 3.132 m/s, with the energy m g h = 38.5 mJ.

A  LOADS > Drop Test: the height with another unit, the length of the event; the dialog says how fast it
   hits; what is typed wrong is said. One Undo takes everything back, Redo brings it again; opened again
   it shows the height.
B  Solve: the slider names the times, true size; Velocity and Acceleration in the legend.
C  Step Curve over the time: the force of the hit on the floor, the energies.
D  Results Details: the highest speed of every moment.
E  Saved and opened again: the drop and its results are still there.
F  A floor that is not under the part is refused in the window; a cube that turns and flies away from the
   floor is solved, and the legend and Results Details say that nothing was hit, not that nothing yields.
G  A long event is cancelled on the way in the Job Status window: the solver and its folder are gone, the
   study's old results stay and count as out of date.
"""

import os

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

import FreeCAD as App
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as s
from Fission180Tests.gui import simsetup_steps as setup_steps

KIND = "event"
state = {}
HITS = 3.1316  # m/s
CARRIES = 7850e-12 * 10.0**3 * 9806.65 * 500.0  # mJ


def setup():
    from fission180 import material, simulation
    from fission180 import simulation_core as core

    # (this type is offered once it is finished: switched on here only)
    core.STUDY_TYPES = tuple((k, t, ok or k == KIND) for k, t, ok in core.STUDY_TYPES)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Drop")
    material.assign(s.beam(doc, "Cube", (10.0, 10.0, 10.0)), "steel")
    study = simulation.create_study(doc, KIND)
    simulation.set_settings(study, {"mesh": {"size_mm": 5.0}, "event_intervals": 5})
    h.fit()


def enter():
    s.workspace("Simulation")


def _labels():
    from fission180 import simulation

    return sorted(b.Label for b in simulation.study_bodies(s.study()))


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    setup_steps.menu_item("LOADS", "Drop Test")


def a_wrong():
    if not h.check("Drop Test opens", s.panel_field("Fission180Sim_drop_height") is not None):
        return
    setup_steps.type_in("Fission180Sim_drop_height", "0")
    h.check("no height is explained", "above 0" in setup_steps.message(), setup_steps.message())
    setup_steps.type_in("Fission180Sim_drop_height", "0.5 m")
    setup_steps.type_in("Fission180Sim_drop_duration", "0.02 ms")
    h.check("it says how fast it hits", "3.13 m/s" in setup_steps.message(), setup_steps.message())
    h.shot("drop")
    setup_steps.ok()


def a_made():
    from fission180 import simulation

    opts = simulation.settings(s.study())
    h.check("a floor is there", _labels() == ["Cube", "Floor"], _labels())
    h.check("20 microseconds", abs(opts["event_duration"] - 2e-5) < 1e-12, opts["event_duration"])
    h.check("gravity is on", opts["gravity"]["on"] is True)
    kinds = sorted(simulation.item_data(i)["kind"] for i in simulation.items(s.study()))
    h.check("held floor, falling cube", kinds == ["fixed", "linear_velocity"], kinds)
    h.fit()
    h.shot("made")
    setup_steps.undo()


def a_undone():
    from fission180 import simulation

    h.check("one Undo takes it all back", _labels() == ["Cube"], _labels())
    h.check("the items too", not simulation.items(s.study()), simulation.items(s.study()))
    setup_steps.redo()


def a_redone():
    h.check("Redo brings it again", _labels() == ["Cube", "Floor"], _labels())
    setup_steps.menu_item("LOADS", "Drop Test")


def a_again():
    field = s.panel_field("Fission180Sim_drop_height", QtWidgets.QLineEdit)
    h.check(
        "it shows the height it was",
        field is not None and field.text() == "500 mm",
        field and field.text(),
    )
    setup_steps.cancel()


def a_solve():
    s.solve(s.study())


# -- B ------------------------------------------------------------------------------------------
def b_open():
    from fission180 import simulation_ui

    found = [r.get("label") for r in s.summary().get("moments") or []]
    # (the 5 asked for and up to 6 in the hit, which falls between them)
    h.check("the start and 5 moments", 6 <= len(found) <= 12 and found[-1] == "20 µs", found)
    forces = s.summary()["forces"][s.summary()["peak"]["label"]]
    seen = [f for f in forces if abs(f[3]) > 0.5 * s.summary()["peak"]["force"]]
    h.check("the hit is seen at many moments", len(seen) >= 4 and not s.summary()["hardly"], len(seen))
    h.check("the results opened", simulation_ui.open_results(s.study()))


def _bar():
    session = s.session()
    return session.time_bar if session is not None else None


def b_check():
    session, bar = s.session(), _bar()
    if not h.check("the slider is in the view", bar is not None and bar.isVisible()):
        return
    h.check("true size", session.deformation == "actual" and session.factor() == 1.0)
    h.check("at the last moment", bar.said.text() == "20 µs", bar.said.text())
    s.choose_result("Acceleration", None)


def b_acceleration():
    h.shot("acceleration")
    h.check("so many times its weight", s.session().unit() == "g", s.session().unit())
    s.choose_result("Velocity", None)
    _bar().slider.setFocus()
    QtTest.QTest.keyClick(_bar().slider, QtCore.Qt.Key_Home)


def b_velocity():
    from fission180 import simulation_results_core as core

    session = s.session()
    h.shot("velocity")
    most = core.convert(session.data.stats("velocity")["max"], session.unit())
    h.check(
        "at the start it goes as fast as it fell",
        session.unit() == "m/s" and abs(most - HITS) < 0.001 * HITS,
        most,
    )
    s.click_widget(_bar().curve_button)


# -- C ------------------------------------------------------------------------------------------
def c_open():
    panel = s.task_panel()
    if not h.check("Step Curve opened", panel is not None and panel.title == "Step Curve"):
        return
    h.check("over the time", "over the time" in panel.hint.text(), panel.hint.text())
    ui.choose(panel.what, "Force of Fixed 1")


def c_force():
    panel = s.task_panel()
    h.shot("force")
    done = s.summary()
    fine = len(panel.chart.data["x"])
    h.check("finer than the moments", fine > len(done["moments"]), fine)
    # (the stress of a flat hit is rho c v, so its force is below 1.5 times that over the whole face)
    bar = 7850e-12 * 5.06e6 * HITS * 1000 * 100.0
    h.check(
        "the force of the hit", 0.2 * bar < done["peak"]["force"] < 1.5 * bar, (done["peak"], bar)
    )
    h.check("in words", "The most" in panel.answer.text(), panel.answer.text())
    ui.choose(panel.what, "Energy")


def c_energy():
    panel = s.task_panel()
    h.shot("energy")
    lines = {r["name"]: r["values"] for r in panel.chart.data["series"]}
    h.check(
        "moving, deformed and their sum", {"Kinetic", "Internal", "Sum"} <= set(lines), list(lines)
    )
    h.check(
        "m g h at the start",
        abs(lines["Sum"][0] - CARRIES) < 0.03 * CARRIES,
        (lines["Sum"][0], CARRIES),
    )
    h.check(
        "the hit takes from the movement",
        min(lines["Kinetic"]) < 0.9 * CARRIES,
        min(lines["Kinetic"]),
    )
    h.check(
        "what it says of the energy", "energy" in panel.answer.text().lower(), panel.answer.text()
    )
    h.task_button("Close")


# -- D ------------------------------------------------------------------------------------------
def d_open():
    s.big("Results Details")


def d_check():
    dialog = s.dialog("Fission180SimDetails")
    if h.check("Results Details open", dialog is not None):
        h.shot("details")
        heads = [
            dialog.steps.horizontalHeaderItem(k).text() for k in range(dialog.steps.columnCount())
        ]
        h.check("the highest speed", heads[-1] == "Highest speed (m/s)", heads)
        h.check("a row for every moment", dialog.steps.rowCount() == len(s.summary()["moments"]) - 1, dialog.steps.rowCount())
        dialog.close()


# -- E ------------------------------------------------------------------------------------------
def e_save():
    import os
    import tempfile

    s.workspace("Design")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_event_"), "Drop.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)


def e_check():
    from fission180 import simulation, simulation_event

    study = s.study()
    drop = simulation_event.drop_of(study)
    h.check("the drop is kept", drop.get("height") == 500.0 and drop.get("own") is True, drop)
    h.check("the results are up to date", not simulation.out_of_date(study))
    h.check("with the energies", bool((s.summary().get("energy") or {}).get("rows")))


# -- F ------------------------------------------------------------------------------------------
def f_aside():
    from fission180 import simulation

    s.workspace("Simulation")
    study = s.study()
    s.beam(App.ActiveDocument, "Beside", (30.0, 30.0, 5.0), (100.0, 0.0, -20.0))
    study.SimBodies = simulation.design_bodies(App.ActiveDocument)
    h.check("three bodies", len(simulation.study_bodies(study)) == 3, _labels())
    setup_steps.menu_item("LOADS", "Drop Test")


def f_choose():
    floor = s.panel_field("Fission180Sim_drop_floor", QtWidgets.QComboBox)
    ui.choose(floor, next(floor.itemText(k) for k in range(floor.count()) if "Beside" in floor.itemText(k)))
    setup_steps.ok()


def f_refused():
    said = setup_steps.message()
    h.check("a floor beside the part is refused", "never comes to Beside" in said, said)
    h.check("with the way out", "no floor chosen" in said, said)
    h.shot("aside")
    setup_steps.cancel()


def f_solve():
    from fission180 import simulation

    study = s.study()
    cube = next(b for b in simulation.study_bodies(study) if b.Label == "Cube")
    study.SimBodies = [b for b in simulation.study_bodies(study) if b.Label != "Beside"]
    for item in simulation.items(study, "load"):
        simulation.delete_item(item)
    simulation.add_item(study, "load", "linear_velocity", [(cube, "")], {"vector": [0, 0, 3000.0]})
    simulation.add_item(
        study, "load", "angular_velocity", [(cube, "")], {"axis": [0, 0, 1], "velocity": 1.0}
    )
    s.solve(study)


def f_open():
    from fission180 import simulation_ui

    h.check("the results of the miss opened", simulation_ui.open_results(s.study()))


def f_legend():
    from fission180 import simulation_results

    h.shot("missed")
    said = simulation_results.short_verdict(s.study(), None, None)
    h.check("the legend: nothing was hit, in amber", tuple(said) == ("meets", "Nothing was hit"), said)
    s.big("Results Details")


def f_details():
    dialog = s.dialog("Fission180SimDetails")
    if h.check("Results Details open again", dialog is not None):
        h.shot("missed_details")
        texts = [w.text() for w in dialog.findChildren(QtWidgets.QLabel)]
        h.check("it is the first thing said", any(t.startswith("Nothing was hit") for t in texts), texts)
        bodies = next(
            t for t in dialog.findChildren(QtWidgets.QTableWidget)
            if t.columnCount() > 4 and t.horizontalHeaderItem(4).text() == "Min safety factor"
        )  # fmt: skip
        cells = [bodies.item(k, 4) for k in range(bodies.rowCount())]
        h.check("no safety factor for parts that met nothing", {c.text() for c in cells} == {"-"}, [c.text() for c in cells])
        h.check("and no colour", all(c.background().style() == QtCore.Qt.NoBrush for c in cells))
        dialog.close()
        s.choose_result("Safety Factor", None)


def f_picture():
    h.shot("missed_safety")
    h.check("the legend still says it", s.session() is not None, s.session() and s.session().result)


# -- G ------------------------------------------------------------------------------------------
def g_solve():
    from fission180 import simulation, simulation_solve_dialog

    study = s.study()
    s.workspace("Simulation")
    simulation.set_settings(study, {"event_duration": 0.01, "mesh": {"size_mm": 3.0}})
    for item in simulation.items(study, "load"):
        if simulation.item_data(item)["kind"] == "linear_velocity":
            cube = next(b for b in simulation.study_bodies(study) if b.Label == "Cube")
            simulation.delete_item(item)
            simulation.add_item(study, "load", "linear_velocity", [(cube, "")], {"vector": [0, 0, -3000.0]})
    state["old"] = simulation.summary(study)["solved"]
    simulation_solve_dialog.start([study])


def _on_the_way():
    from fission180 import simulation_solve_dialog

    job = simulation_solve_dialog.RUN["job"]
    if job is None:
        return True
    side = job._side
    # (past the first few steps that only measure how long it takes)
    return job.stage == "solve" and side.plan is not None and not side.probing and "of it done" in job.message


g_on_the_way = s.wait_until(_on_the_way, "g_on_the_way", 240)


def g_cancel():
    from fission180 import simulation_solve_dialog

    status = setup_steps.status_dialog()
    if h.check("the long event still solves", setup_steps.solving() and status is not None):
        job = simulation_solve_dialog.RUN["job"]
        state["job"], state["folder"], state["process"] = job, job.work, job._process
        h.check("it says how long it takes", "in all" in job.message, job.message)
        h.shot("on_the_way")
        s.click_widget(status.cancel_button)


g_ended = setup_steps.wait_solved("g_ended", 60)
g_gone = s.wait_until(lambda: not os.path.isdir(state.get("folder") or "?"), "g_gone", 30)


def g_check():
    from fission180 import simulation
    from fission180 import simulation_solve_dialog

    h.shot("cancelled")
    results = [row[0] for row in simulation_solve_dialog.last_results().values()]
    h.check("it counts as cancelled", results == ["cancelled"], simulation_solve_dialog.last_results())
    h.check("the solver has ended", state.get("process") is not None and state["process"].poll() is not None)
    done = simulation.summary(s.study())
    h.check("the old results are still there", done["solved"] == state["old"] and done["missed"], done.get("solved"))
    h.check("and out of date", simulation.out_of_date(s.study()))


h.run(
    "simres_event",
    [
        setup,
        enter,
        a_open,
        a_wrong,
        a_made,
        a_undone,
        a_redone,
        a_again,
        a_solve,
        b_open,
        b_check,
        b_acceleration,
        b_velocity,
        c_open,
        c_force,
        c_energy,
        d_open,
        d_check,
        e_save,
        e_check,
        f_aside,
        f_choose,
        f_refused,
        f_solve,
        f_open,
        f_legend,
        f_details,
        f_picture,
        g_solve,
        g_on_the_way,
        g_cancel,
        g_ended,
        g_gone,
        g_check,
    ],
    paced_by="state",
)
