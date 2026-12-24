# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Quasi-Static Event Simulation in the window (track H2): a rigid pin, 1 mm above a springy steel arm,
is pushed 2 mm down and pulled back. A hand can follow it: the arm bends 1 mm, F = 3 E I d / L3.

A  Study Settings: 3 result intervals per step; no load curve, and the greyed rows say why. One Undo
   takes it back, Redo brings it again.
B  Rigid Bodies: the pin, clicked in the view; the browser lists it.
C  Structural Constraints: Fixed, Pin and Frictionless only; a click on the pin says it is held whole.
D  Prescribed Translation: a click takes the whole pin; velocity is greyed; a Multiplier Curve of two
   steps; Edit shows it again.
E  Global Contacts: the pair is there without Generate; the Contact Manager gives it its own friction.
F  Prescribed Rotation: only rigid bodies, about an edge clicked. The starting speeds are greyed.
G  Solve: the slider names the steps, true size; the arm touches after half of step 1.
H  Step Curve: the push-in force, against the formula. Results Details.
I  Save, close, reopen: the results and the setup came back.
J  The same windows in an Event Simulation: its duration and damping, a starting speed, a movement
   by velocity over the time. (Not solved here.)
K  The first study again with a finer mesh and more moments, solved in the window and cancelled on the
   way: the moments it has solved are kept, and the results say that the person stopped it.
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
from Fission180Tests.gui import widget_input as w

KIND = "quasi_static"
EVENT = "event"
LONG = 85.0  # mm from the wall to the pin
state = {}


def setup():
    from fission180 import material, simulation
    from fission180 import simulation_core as core

    # (these types are offered once they are finished: switched on here only)
    core.STUDY_TYPES = tuple((k, t, ok or k in (KIND, EVENT)) for k, t, ok in core.STUDY_TYPES)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SnapArm")
    arm = s.beam(doc, "Arm", (95.0, 10.0, 4.0))
    pin = doc.addObject("PartDesign::Body", "Body")
    pin.Label = "Pin"
    round_ = pin.newObject("PartDesign::AdditiveCylinder", "Round")
    round_.Radius, round_.Height = 3.0, 14.0
    round_.Placement = App.Placement(
        App.Vector(LONG, 12.0, 8.0), App.Rotation(App.Vector(1, 0, 0), 90)
    )
    pin.Tip = round_
    doc.recompute()
    for body in (arm, pin):
        material.assign(body, "steel")
    study = simulation.create_study(doc, KIND)
    simulation.set_settings(study, {"mesh": {"size_mm": 4.0}})
    simulation.add_item(study, "constraint", "fixed", [(arm, s.face_at_x(arm, 0.0))])
    h.fit()


def enter():
    s.workspace("Simulation")


def _settings():
    from fission180 import simulation

    return simulation.settings(s.study())


def _enabled(box, key):
    return box.model().item(box.findData(key)).isEnabled()


def _tip(box, key):
    return box.itemData(box.findData(key), QtCore.Qt.ToolTipRole) or ""


def _click_pin():
    """A click on the pin's round face, near its front end."""
    pin = s.body("Pin")
    faces = [
        "Face%d" % i for i, f in enumerate(pin.Shape.Faces, 1) if "Cylinder" in f.Surface.TypeId
    ]
    return setup_steps.click_face(pin, faces[0])


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    setup_steps.menu_item("MANAGE", "Settings")


def a_type():
    field = s.panel_field
    count = field("Fission180SimStepIntervals")
    if not h.check("Number of Result Intervals per Step is there", count is not None):
        return
    h.check("no load curve", field("Fission180SimLoadCurve") is None)
    ui.type_into(count, "3")
    kind = field("Fission180SimContactType")
    h.check(
        "contacts are not chosen here",
        not kind.isEnabled() and "every two bodies" in kind.toolTip(),
    )
    adaptive = field("Fission180SimAdaptive")
    h.check("no refinement", not adaptive.isEnabled())
    h.shot("settings")
    setup_steps.ok()


def a_check():
    h.check("3 intervals", _settings()["step_intervals"] == 3, _settings()["step_intervals"])
    setup_steps.undo()


def a_undone():
    h.check("one Undo takes it back", _settings()["step_intervals"] == 10)
    setup_steps.redo()


def a_redone():
    h.check("Redo brings it again", _settings()["step_intervals"] == 3)
    setup_steps.menu_item("CONSTRAINTS", "Rigid Bodies")


# -- B ------------------------------------------------------------------------------------------
def _rigid():
    from fission180 import simulation_motion

    return simulation_motion.rigid_names(s.study())


def b_click():
    rows = s.panel_field("Fission180SimRigidList")
    if h.check("both bodies are listed", rows is not None and rows.count() == 2):
        _click_pin()


def b_clicked():
    chosen = [b.Label for b in s.task_panel().chosen()]
    h.check("the pin is ticked", chosen == ["Pin"], chosen)
    h.shot("rigid")
    setup_steps.ok()


def b_check():
    h.check("the pin is rigid", _rigid() == [s.body("Pin").Name], _rigid())
    row = setup_steps.row_node("Rigid Bodies")
    h.check("the browser has it", row is not None and row["study"] == s.study().Name, row)
    h.shot("browser")
    setup_steps.undo()


def b_undone():
    h.check("one Undo: none is rigid", _rigid() == [], _rigid())
    setup_steps.redo()


# -- C ------------------------------------------------------------------------------------------
def c_open():
    h.check("Redo: rigid again", len(_rigid()) == 1)
    setup_steps.menu_item("CONSTRAINTS", "Structural Constraints")


def c_types():
    panel = setup_steps.item_panel()
    if not h.check("Structural Constraints open", panel is not None):
        return
    box = panel.type_box
    offered = [box.itemText(k) for k in range(box.count()) if box.model().item(k).isEnabled()]
    h.check("three types", offered == ["Fixed", "Pin", "Frictionless"], offered)
    _click_pin()


def c_whole():
    said = setup_steps.message()
    h.check("it says the pin is held whole", "Pin is rigid" in said and "whole body" in said, said)
    h.shot("fixed-on-rigid")
    setup_steps.cancel()


# -- D ------------------------------------------------------------------------------------------
def d_open():
    setup_steps.menu_item("CONSTRAINTS", "Prescribed Translation")


def d_pick():
    box = s.panel_field("Fission180Sim_by", QtWidgets.QComboBox)
    if not h.check("Moves by is there", box is not None):
        return
    h.check("velocity is greyed", not _enabled(box, "velocity"))
    h.check("and says why", "no time" in _tip(box, "velocity"), _tip(box, "velocity"))
    _click_pin()


def d_type():
    panel = s.task_panel()
    h.check(
        "the whole pin",
        [(b.Label, sub) for b, sub in panel.picks["to"]] == [("Pin", "")],
        panel.picks,
    )
    setup_steps.type_in("Fission180Sim_z", "-2")
    ui.choose(s.panel_field("Fission180SimItemCurve", QtWidgets.QComboBox), "Own table")
    table = s.panel_field("Fission180SimItemCurveTable")
    titles = [table.horizontalHeaderItem(k).text() for k in range(2)]
    h.check("Step and Multiplier", titles == ["Step", "Multiplier"], titles)
    s.click_widget(s.panel_field("Fission180SimItemCurveTableAdd"))
    s.edit_cell(table, 2, 1, "x")


def d_wrong():
    h.check("a wrong table is explained", setup_steps.message() != "", setup_steps.message())
    h.shot("translation-wrong")
    s.edit_cell(s.panel_field("Fission180SimItemCurveTable"), 2, 1, "0")


def d_ok():
    h.check("arrows show the way", setup_steps.preview_count() > 0, setup_steps.preview_count())
    h.shot("translation")
    setup_steps.ok()


def _push():
    from fission180 import simulation

    found = [i for i in simulation.items(s.study(), "constraint") if "Translation" in i.Label]
    return found[0] if found else None


def d_check():
    from fission180 import simulation
    from fission180 import simulation_nonlinear as steps

    if not h.check("Prescribed Translation 1 is made", _push() is not None):
        return
    opts = simulation.item_data(_push())["options"]
    h.check("held in X and Y, 2 mm down", (opts["x"], opts["y"], opts["z"]) == (0, 0, -2), opts)
    curve = steps.item_curve(_push())
    h.check("there and back", curve == ((0, 0), (1, 1), (2, 0)), curve)
    h.shot("translation-kept")
    setup_steps.undo()


def d_undone():
    h.check("one Undo takes it away", _push() is None)
    setup_steps.redo()


def d_edit():
    h.check("Redo brings it again", _push() is not None)
    setup_steps.double_click_row("Prescribed Translation 1")


def d_edited():
    field = s.panel_field("Fission180Sim_z", QtWidgets.QLineEdit)
    h.check("Edit shows it", field is not None and field.text() == "-2 mm", field and field.text())
    table = s.panel_field("Fission180SimItemCurveTable")
    h.check("and its curve", table is not None and table.isVisible() and table.rowCount() == 3)
    setup_steps.cancel()


# -- E ------------------------------------------------------------------------------------------
def e_open():
    setup_steps.menu_item("CONTACTS", "Automatic Contacts")


def e_global():
    table = s.panel_field("Fission180SimGlobalContactsTable")
    if not h.check("Global Contacts open", table is not None):
        return
    said = [table.item(0, k).text() for k in range(4)]
    h.check("the pair is there", said == ["Arm", "Pin", "Separation", "0.1"], said)
    ui.type_into(s.panel_field("Fission180SimGlobalFriction"), "0.2")
    h.shot("contacts")
    setup_steps.ok()


def e_check():
    h.check("one friction for all", _settings()["friction"] == 0.2, _settings()["friction"])
    setup_steps.menu_item("CONTACTS", "Contact Manager")


def e_manager():
    from fission180 import simulation_dialogs as dialogs

    dialog = dialogs.ContactManager.last
    if not h.check("the Contact Manager opens", dialog is not None and dialog.isVisible()):
        return
    box = dialog.kinds[0]
    h.check("Bonded is greyed: they do not touch", not _enabled(box, "bonded"), _tip(box, "bonded"))
    ui.choose(box, "Separation")
    ui.type_into(dialog.frictions[0], "0")
    h.shot("manager")
    s.click_widget(
        dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    )


def e_kept():
    from fission180 import simulation_motion

    opts = simulation_motion.pairs(s.study())[0][2]
    h.check("its own friction", opts == {"type": "separation", "friction": 0.0}, opts)
    setup_steps.menu_item("CONSTRAINTS", "Prescribed Rotation")


# -- F ------------------------------------------------------------------------------------------
def f_pick():
    if h.check("Prescribed Rotation opens", s.panel_field("Fission180Sim_angle") is not None):
        _click_pin()


def f_axis():
    setup_steps.type_in("Fission180Sim_angle", "30")
    ui.choose(s.panel_field("Fission180Sim_axis", QtWidgets.QComboBox), "Edge or round face")
    _click_pin()


def f_about():
    panel = s.task_panel()
    opts, wrong = panel.read_options()
    h.check("nothing wrong", not wrong and not panel.problems(opts), (wrong, panel.problems(opts)))
    h.check("about the pin's axis", abs(abs(opts["axis"][1]) - 1.0) < 1e-6, opts)
    h.check("which goes through its middle", abs(opts["point"][2] - 8.0) < 1e-6, opts)
    h.shot("rotation")
    setup_steps.cancel()


def f_greyed():
    from fission180 import simulation_ui

    for name in ("LinearVelocity", "AngularVelocity", "RigidConnector", "ManualContacts"):
        why = simulation_ui.refused("Fission180_Sim" + name)
        h.check("%s is greyed, with a reason" % name, bool(why), why)
    h.check("Pressure and Force are not", not simulation_ui.refused("Fission180_SimLoads"))
    s.solve(s.study())


# -- G ------------------------------------------------------------------------------------------
def g_open():
    from fission180 import simulation_ui

    found = [r.get("label") for r in s.summary().get("moments") or []]
    state["labels"] = found
    h.check("two steps of 3", len(found) == 7 and found[-1] == "Step 2", found)
    h.check("the results opened", simulation_ui.open_results(s.study()))


def _bar():
    session = s.session()
    return session.time_bar if session is not None else None


def g_check():
    session, bar = s.session(), _bar()
    h.shot("results")
    if not h.check("the slider is in the view", bar is not None and bar.isVisible()):
        return
    h.check("true size", session.deformation == "actual" and session.factor() == 1.0)
    h.check("at the last step", bar.said.text() == "Step 2", bar.said.text())
    bar.slider.setFocus()
    for _press in range(3):
        QtTest.QTest.keyClick(bar.slider, QtCore.Qt.Key_Left)


def g_pushed():
    h.shot("pushed")
    h.check("pushed in", _bar().said.text() == "Step 1", _bar().said.text())
    s.choose_result("Contact Pressure", None)


def g_pressure():
    h.shot("contact-pressure")
    most = s.session().data.stats("contact_pressure")["max"]
    h.check(
        "the pin presses on the arm", s.session().result == "contact_pressure" and most > 1, most
    )
    s.choose_result("Displacement", "Total")
    s.click_widget(_bar().curve_button)


# -- H ------------------------------------------------------------------------------------------
def h_choose():
    panel = s.task_panel()
    if h.check("Step Curve opened", panel is not None and panel.title == "Step Curve"):
        ui.choose(panel.what, "Force of Prescribed Translation 1")


def h_force():
    from fission180 import simulation

    panel = s.task_panel()
    h.shot("push-in-force")
    young = simulation.study_material(s.study(), s.body("Arm"))[1]["youngs_mpa"]
    wanted = 3.0 * young * (10.0 * 4.0**3 / 12.0) * 1.0 / LONG**3
    rows = panel.chart.data["series"]
    names = [r["name"] for r in rows]
    h.check("its size and its shares", names == ["Total", "X", "Z"], names)
    values = rows[-1]["values"]  # (the arm slopes a little, so a small share is along X)
    state["force"] = max(abs(v) for v in values)
    h.check(
        "the push-in force", abs(state["force"] - wanted) < 0.05 * wanted, (state["force"], wanted)
    )
    h.check("at step 1", abs(values[3]) == state["force"], values)
    h.check("none before it touches", abs(values[1]) < 0.01 * wanted, values)
    h.check("none when it is back", abs(values[6]) < 0.01 * wanted, values)
    h.check("in words", "step 1" in panel.answer.text(), panel.answer.text())
    h.task_button("Close")


def h_details():
    s.big("Results Details")


def h_steps():
    dialog = s.dialog("Fission180SimDetails")
    if h.check("Results Details open", dialog is not None):
        h.shot("details")
        h.check("a row for every moment", dialog.steps.rowCount() == 6, dialog.steps.rowCount())
        dialog.close()


# -- I ------------------------------------------------------------------------------------------
def i_save():
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-quasi-"), "simres_quasi.FCStd")
    state["path"] = path
    s.doc().saveAs(path)
    App.closeDocument(s.doc().Name)


def i_reopen():
    App.openDocument(state["path"])
    h.fit()


def i_enter():
    s.workspace("Simulation")


def i_results():
    from fission180 import simulation_ui

    s.close_new_study_dialog()
    h.check("the results came back", simulation_ui.open_results(s.study()))


def i_check():
    session = s.session()
    h.shot("reopened")
    h.check("not out of date", not session.out_of_date)
    h.check("7 places again", _bar() is not None and _bar().slider.maximum() == 6)
    h.check("the pin is rigid", len(_rigid()) == 1)
    h.check("the settings too", _settings()["step_intervals"] == 3)


# -- J ------------------------------------------------------------------------------------------
def j_leave():
    s.big("Finish Results")


def j_make():
    from fission180 import simulation, simulation_motion, simulation_ui

    study = simulation.create_study(s.doc(), EVENT)
    simulation_motion.set_rigid(study, [s.body("Pin")])
    simulation_ui.set_active_study(study)
    setup_steps.menu_item("MANAGE", "Settings")


def j_settings():
    length = s.panel_field("Fission180Sim_event_duration")
    if not h.check("Total Event Duration is there", length is not None, s.study().Label):
        return
    ui.type_into(length, "2 ms")
    ui.type_into(s.panel_field("Fission180SimEventIntervals"), "8")
    h.check("no damping: no numbers", not s.panel_field("Fission180Sim_rayleigh_alpha").isEnabled())
    box = s.panel_field("Fission180SimRayleigh")
    w.click(box, QtCore.QPoint(8, box.height() // 2))
    h.check("with damping: they open", s.panel_field("Fission180Sim_rayleigh_alpha").isEnabled())
    h.shot("event-settings")
    setup_steps.ok()


def j_kept():
    now = _settings()
    h.check("2 ms, 8 moments", (now["event_duration"], now["event_intervals"]) == (0.002, 8), now)
    h.check("damping on", now["rayleigh"] is True, now)
    setup_steps.menu_item("LOADS", "Initial Linear Velocity")


def j_speed():
    if h.check("Initial Linear Velocity opens", s.panel_field("Fission180Sim_vz") is not None):
        _click_pin()


def j_typed():
    setup_steps.type_in("Fission180Sim_vz", "-500")
    h.shot("linear-velocity")
    setup_steps.ok()


def j_made():
    from fission180 import simulation

    made = [simulation.item_data(i) for i in simulation.items(s.study())]
    found = [d["options"]["vector"] for d in made if d["kind"] == "linear_velocity"]
    h.check("500 mm/s down", found == [[0, 0, -500]], found)
    setup_steps.menu_item("CONSTRAINTS", "Prescribed Translation")


def j_by():
    box = s.panel_field("Fission180Sim_by", QtWidgets.QComboBox)
    if h.check("Moves by Velocity can be chosen", box is not None and _enabled(box, "velocity")):
        _click_pin()
        ui.choose(box, "Velocity")
        ui.choose(s.panel_field("Fission180SimItemCurve", QtWidgets.QComboBox), "Own table")


def j_curve():
    h.shot("by-velocity")
    table = s.panel_field("Fission180SimItemCurveTable")
    title = table.horizontalHeaderItem(0).text() if table is not None else None
    h.check("the curve runs over the time", title == "Time (s)", title)
    setup_steps.cancel()


# -- K ------------------------------------------------------------------------------------------
def k_solve():
    from fission180 import simulation, simulation_solve_dialog, simulation_ui

    study = next(x for x in simulation.studies(s.doc()) if simulation.study_data(x)["type"] == KIND)
    simulation_ui.set_active_study(study)
    simulation.set_settings(study, {"mesh": {"size_mm": 2.0}, "step_intervals": 40})
    state["study"] = study
    simulation_solve_dialog.start([study])


def _on_the_way():
    from fission180 import simulation_solve_dialog as sd

    job = sd.RUN["job"]
    return job is None or (job.stage == "solve" and job._side._sta()[0] > 0.1)


k_on_the_way = s.wait_until(_on_the_way, "k_on_the_way", 240)


def k_cancel():
    status = setup_steps.status_dialog()
    if h.check("it still solves", setup_steps.solving() and status is not None):
        s.click_widget(status.cancel_button)


k_ended = setup_steps.wait_solved("k_ended", 120)


def k_kept():
    from fission180 import simulation
    from fission180 import simulation_nonlinear_core as nl
    from fission180 import simulation_solve_dialog as sd

    h.shot("cancelled")
    states = [row[0] for row in sd.last_results().values()]
    h.check("it counts as solved", states == ["done"], sd.last_results())
    done = simulation.summary(state["study"]) or {}
    rows = done.get("moments") or []
    h.check("some moments, not all", 1 < len(rows) < 81 and done["reached"] < done["end"], len(rows))
    h.check("it says who stopped it", "You stopped the solve" in " ".join(nl.sentences(KIND, done)))


h.run(
    "simres_quasi_static",
    [
        setup,
        enter,
        a_open,
        a_type,
        a_check,
        a_undone,
        a_redone,
        b_click,
        b_clicked,
        b_check,
        b_undone,
        c_open,
        c_types,
        c_whole,
        d_open,
        d_pick,
        d_type,
        d_wrong,
        d_ok,
        d_check,
        d_undone,
        d_edit,
        d_edited,
        e_open,
        e_global,
        e_check,
        e_manager,
        e_kept,
        f_pick,
        f_axis,
        f_about,
        f_greyed,
        g_open,
        g_check,
        g_pushed,
        g_pressure,
        h_choose,
        h_force,
        h_details,
        h_steps,
        i_save,
        i_reopen,
        i_enter,
        i_results,
        i_check,
        j_leave,
        j_make,
        j_settings,
        j_kept,
        j_speed,
        j_typed,
        j_made,
        j_by,
        j_curve,
        k_solve,
        k_on_the_way,
        k_cancel,
        k_ended,
        k_kept,
    ],
    paced_by="state",
)
