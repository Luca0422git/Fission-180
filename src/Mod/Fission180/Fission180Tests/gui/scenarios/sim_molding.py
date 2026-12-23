# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injection Molding in the window: a plate of 80 x 50 x 2 mm from New Study to its results.

A  New Study > Injection Molding: Setup Summary opens by itself; no location yet: red, no Solve.
B  Its Edit opens Injection Locations; a click on the plate's top adds one; the middle is typed; OK. The
   glyph is drawn, the browser lists it and Process Settings; loads, constraints and contacts are greyed.
C  Process Settings: 0.6 s typed; OK; undo and redo.
D  Study Materials: a metal is greyed with why, ABS can be chosen.
E  Solve: Fill Time with the time slider; the verdict says it is an estimate; earlier, less is filled.
F  Results Details has the numbers of the estimate; Injection Pressure in MPa.
G  Edit from the browser: the location is deleted, two are clicked; OK; out of date; one Undo.
"""

from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import widget_input as w

state = {}


def new_plate():
    import FreeCAD as App
    import FreeCADGui as Gui

    from Fission180Tests.headless import sim_molding_check

    sim_molding_check.switch_on()
    Gui.activateWorkbench("Fission180Workbench")
    r.beam(App.newDocument("Molding"), "Plate", (80.0, 50.0, 2.0))
    h.fit()


def _plate():
    return s.body("Plate")


def _ui():
    from fission180 import simulation_molding_ui

    return simulation_molding_ui


def _panel():
    p = _ui().LocationsPanel.last
    return p if p is not None and not p._closed else None


def _button(label):
    name = "Fission180Big_" + label.replace(" ", "_")
    return next((b for b in h.ribbon_buttons() if b.objectName() == name), None)


# -- A ------------------------------------------------------------------------------------------
def a_enter():
    s.workspace("Simulation")


def a_type():
    dialog = s.new_study_dialog()
    if not h.check("New Study is open", dialog is not None):
        return
    types = dialog.types
    row = next(
        types.item(i) for i in range(types.count()) if types.item(i).text() == "Injection Molding"
    )
    types.scrollToItem(row)
    w.click(types.viewport(), types.visualItemRect(row).center())
    h.check("the text says it is an estimate", "estimate" in dialog.text.text(), dialog.text.text())
    h.shot("new-study")
    s.click_widget(dialog.create_button)


def a_summary():
    dialog = _ui().summary_dialog()
    if not h.check("Setup Summary opened by itself", dialog is not None):
        return
    rows = {row[0]: row for row in dialog.rows}
    h.check("no location: red", rows["Injection Locations"][3] == "error", rows)
    h.check("ABS for a plate of no known plastic", rows["Material"][1] == "ABS", rows["Material"])
    h.check("Solve greyed", not dialog.solve.isEnabled())
    h.shot("summary")
    s.click_widget(dialog.buttons["Injection Locations"])


# -- B ------------------------------------------------------------------------------------------
def b_pick():
    if h.check("Injection Locations opened", _panel() is not None):
        plate = _plate()
        s.click_face(plate, s.top_face(plate))


def b_typed():
    p = _panel()
    h.check("one place", p is not None and len(p.places) == 1, p and p.places)
    h.check("its glyph", s.preview_count() == 1, s.preview_count())
    s.type_in("Fission180Sim_px", "40 mm")
    s.type_in("Fission180Sim_py", "25")


def b_ok():
    p = _panel()
    at = p._point(p.places[0])
    h.check("in the middle", (at - type(at)(40, 25, 2)).Length < 1e-6, at)
    h.shot("locations")
    s.ok()


def b_check():
    from fission180 import simulation_ui

    items = s.items("load")
    h.check("one Injection Location", [i.Label for i in items] == ["Injection Location 1"], items)
    h.check("drawn", s.glyph_counts().get(items[0].Name) == 1, s.glyph_counts())
    labels = s.browser_labels()
    h.check(
        "in the browser", "Injection Location 1" in labels and "Process Settings" in labels, labels
    )
    h.check("no Contacts, no Constraints", not {"Contacts", "Constraints"} & set(labels), labels)
    for name in (
        "Loads",
        "Constraints",
        "ThermalLoads",
        "Gravity",
        "AutoContacts",
        "ManualContacts",
        "ContactManager",
    ):
        why = simulation_ui.refused("Fission180_Sim" + name)
        h.check("%s greyed with why" % name, "molten plastic" in why, why)
    button = _button("Structural Loads")
    h.check("its button greyed", button is not None and not button.isEnabled())
    h.check("ready", s.light() == "green", s.sim().precheck(s.active_study()))
    h.shot("ready")


# -- C ------------------------------------------------------------------------------------------
def c_open():
    s.double_click_row("Process Settings")


def c_values():
    p = s.task_panel()
    if not h.check("Process Settings opened", p is not None and p.title == "Process Settings"):
        return
    h.check("the plastic's own", p.temperatures["melt_temperature"][0].value() == 240.0)
    h.check("the time greyed while Automatic", not p.seconds.isEnabled())
    s.choose("Fission180SimInjectionTime", "Specified")
    p.seconds.setValue(0.6)
    h.shot("process")
    s.ok()


def _process():
    return s.sim().settings(s.active_study())["molding"]


def c_undo():
    h.check("kept", _process()["injection_time"] == 0.6, _process())
    h.check("the temperatures stay the plastic's own", _process()["melt_temperature"] == 0.0)
    s.undo()


def c_redo():
    h.check("undone", _process()["injection_time"] == 0.0, _process())
    s.redo()


# -- D ------------------------------------------------------------------------------------------
def d_open():
    h.check("and back", _process()["injection_time"] == 0.6, _process())
    h.ribbon("Study Materials")


def d_check():
    p = s.task_panel()
    if not h.check("Study Materials opened", p is not None and p.title == "Study Materials"):
        return
    combo = p.combos[0]
    steel, abs_ = combo.findData("steel"), combo.findData("abs")
    h.check("steel greyed", steel > 0 and not combo.model().item(steel).isEnabled(), steel)
    h.check("with why", "not known" in combo.model().item(steel).toolTip())
    h.check(
        "nothing about 3D printing", not p.prints.on.isVisible() and not p.prints.infill.isVisible()
    )
    h.check("ABS chosen", combo.currentIndex() == abs_ and combo.model().item(abs_).isEnabled())
    h.check("where its numbers come from", "From: " in p.props.text(), p.props.text())
    h.shot("materials")
    s.cancel()


# -- E ------------------------------------------------------------------------------------------
def e_solve():
    h.ribbon("Solve")


def e_go():
    dialog = s.solve_dialog()
    if h.check("the Solve dialog opened", dialog is not None):
        s.click_widget(dialog.go)


def e_close():
    status = s.status_dialog()
    if h.check("the solve's window says Done", status is not None):
        h.shot("solved")
        s.click_widget(status.close_button)


def e_results():
    session = r.session()
    if not h.check("results shown", session is not None):
        return
    h.shot("fill-time")
    h.check("Fill Time first", session.result == "fill_time", session.result)
    verdict = r.legend_text("Fission180SimLegendVerdict")
    h.check("the legend says Estimate", verdict == "Estimate: fills easily", verdict)
    bar = session.time_bar
    if not h.check("the time slider", bar is not None and bar.isVisible()):
        return
    h.check("no Heat Curve", not bar.curve_button.isVisible())
    bar.slider.setValue(8)


def e_earlier():
    import numpy as np

    session = r.session()
    values = session.data.values("fill_time")
    empty = float(np.isnan(values).mean())
    h.check("part of it is still empty", 0.2 < empty < 0.9, empty)
    h.check("the colours keep their range", abs(session.scale()[1] - 0.6) < 0.05, session.scale())
    h.shot("earlier")
    session.time_bar.slider.setValue(20)


# -- F ------------------------------------------------------------------------------------------
def f_results():
    session = r.session()
    for key in ("fill_confidence", "fill_pressure", "solidified", "eject_time", "weld_lines", "air_traps",
                "wall_thickness"):  # fmt: skip
        session.set_result(key)
        h.check("%s drawn" % key, session.result == key and session.legend_info is not None)
    session.set_result("fill_pressure")
    h.check("in MPa", session.unit() == "MPa", session.unit())
    r.click_widget(r.legend_widget("Fission180SimDetailsButton"))


def f_shot():
    h.shot("pressure")


def f_details():
    from fission180 import simulation_results_panels

    dialog = simulation_results_panels.OPEN.get("details")
    if not h.check("Results Details", dialog is not None and dialog.isVisible()):
        return
    names = [dialog.heat.item(k, 0).text() for k in range(dialog.heat.rowCount())]
    h.check("the numbers of the estimate", "Clamp Force" in names and "Weight" in names, names)
    h.check("the sentence starts with Estimate", dialog.headline.text().startswith("Estimate"))
    h.shot("details")
    dialog.close()


# -- G ------------------------------------------------------------------------------------------
def g_setup():
    s.click_tab("sim_setup")


def g_edit():
    s.double_click_row("Injection Location 1")


def g_delete():
    p = _panel()
    if h.check("Edit opens the list", p is not None and len(p.places) == 1):
        s.click_widget(p.remove)
        plate = _plate()
        s.click_face(plate, s.top_face(plate))


def g_second():
    p = _panel()
    h.check("a new one", len(p.places) == 1 and p.places[0]["item"] is None, p.places)
    s.type_in("Fission180Sim_px", "0")
    plate = _plate()
    s.click_face(plate, s.top_face(plate))


def g_ok():
    p = _panel()
    h.check("two on the same face", len(p.places) == 2, p.places)
    s.ok()


def g_check():
    h.check("two items", len(s.items("load")) == 2, [i.Label for i in s.items("load")])
    h.check("out of date", s.sim().out_of_date(s.active_study()))
    s.undo()


def g_undone():
    h.check("one step back", len(s.items("load")) == 1, [i.Label for i in s.items("load")])
    h.check("up to date again", not s.sim().out_of_date(s.active_study()))


h.run(
    "sim_molding",
    [
        new_plate, a_enter, a_type, a_summary, b_pick, b_typed, b_ok, b_check, c_open, c_values, c_undo,
        c_redo, d_open, d_check, e_solve, e_go, s.wait_solved("molding_solved"), e_close, e_results,
        e_earlier, f_results, f_shot, f_details, g_setup, g_edit, g_delete, g_second, g_ok, g_check, g_undone,
    ],
    paced_by="state",
)  # fmt: skip
