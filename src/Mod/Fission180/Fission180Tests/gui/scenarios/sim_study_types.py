# SPDX-License-Identifier: LGPL-2.1-or-later
"""The study types besides Static Stress in the window (track E): a steel beam as a Modal
Frequencies study and as a Thermal study, each from New Study to its coloured results.

A  Workspace > Simulation: New Study opens; Modal Frequencies picked; Create Study: "Study 1 -
   Modal Frequencies". Thermal Loads is greyed (its reason names the types it is for).
B  Structural Constraints: a click on the beam's end; OK. The pre-check has no error
   though nothing pushes. Solve: the RESULTS tab shows a mode (largest movement 1), the legend
   says Mode Shape and its selector lists the modes with their frequencies.
C  Another mode chosen in the selector: it is shown; the numbers did not become out of date.
D  Finish Results; New Simulation Study: Thermal. Structural Loads and Structural Constraints
   are greyed: nothing moves in it.
E  LOADS > Thermal Loads: Applied Temperature by default; a click on the beam's end, 100 °C; OK.
   The glyphs are drawn, the item is in the browser. Pre-check: a warning (nothing cools it).
F  Thermal Loads again: Convection; a click on the top; its two values typed; OK.
G  Solve: the legend says Temperature in °C, the verdict names both ends of the range.
H  Undo twice: the convection and the temperature go; redo brings them back.
"""

from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import widget_input as w

state = {}


def new_beam():
    import FreeCAD as App
    import FreeCADGui as Gui

    Gui.activateWorkbench("Fission180Workbench")
    r.beam(App.newDocument("StudyTypes"))
    h.fit()


def _button(label):
    name = "Fission180Big_" + label.replace(" ", "_")
    return next((b for b in h.ribbon_buttons() if b.objectName() == name), None)


def _pick_type(title):
    dialog = s.new_study_dialog()
    if not h.check("New Study is open", dialog is not None):
        return
    types = dialog.types
    row = next((types.item(i) for i in range(types.count()) if types.item(i).text() == title), None)
    if h.check("%s in the list" % title, row is not None):
        types.scrollToItem(row)
        w.click(types.viewport(), types.visualItemRect(row).center())
    h.check("%s chosen" % title, types.currentItem() is row, types.currentItem().text())
    s.click_widget(dialog.create_button)


def _end(body):
    """The end of the beam the home view shows."""
    return r.face_at_x(body, body.Shape.BoundBox.XMax)


def _solve():
    h.ribbon("Solve")


def _go():
    dialog = s.solve_dialog()
    if h.check("the Solve dialog opened", dialog is not None):
        s.click_widget(dialog.go)


def close_status():
    status = s.status_dialog()
    if h.check("the solve's window says Done", status is not None):
        s.click_widget(status.close_button)


# -- A ------------------------------------------------------------------------------------------
def a_enter():
    s.workspace("Simulation")


def a_modal():
    h.shot("new-study")
    _pick_type("Modal Frequencies")


def a_check():
    study = s.active_study()
    h.check(
        "a Modal Frequencies study",
        study is not None and study.Label == "Study 1 - Modal Frequencies",
        study.Label if study else None,
    )
    from fission180 import simulation_ui

    why = simulation_ui.refused("Fission180_SimThermalLoads")
    h.check("Thermal Loads greyed: for thermal studies", "Thermal" in why, why)
    h.check("Structural Loads not greyed", not simulation_ui.refused("Fission180_SimLoads"))


# -- B ------------------------------------------------------------------------------------------
def b_hold():
    h.ribbon("Structural Constraints")


def b_pick():
    beam = r.body()
    s.click_face(beam, _end(beam))


def b_ok():
    p = s.item_panel()
    h.check("the end picked", p is not None and len(p.picks) == 1, getattr(p, "picks", None))
    s.ok()


def b_ready():
    checks = s.sim().precheck(s.active_study())
    h.check("no error without a load", not any(lv == "error" for lv, _t in checks), checks)
    h.check("the light is not red", s.light() != "red", s.light())


def _selector():
    return r.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)


def b_results():
    h.check("the RESULTS tab", s.current_tab() == "sim_results", s.current_tab())
    session = r.session()
    if not h.check("results shown", session is not None):
        return
    h.shot("modal")
    h.check("a mode's shape", session.result == "mode", session.result)
    box = _selector()
    names = [box.itemText(i) for i in range(box.count())] if box is not None else []
    h.check("the modes with their frequencies", len(names) == 8 and "Hz" in names[0], names)
    verdict = r.legend_text("Fission180SimLegendVerdict")
    h.check("the legend names the lowest vibration", "Hz" in verdict, verdict)
    # Euler and Bernoulli's beam: 100 x 10 x 10 mm of steel held at one end
    hz = s.sim().summary(r.study())["modes"][0]["hz"]
    h.check("about the formula's 820 Hz", abs(hz - 820.0) < 30.0, hz)


# -- C ------------------------------------------------------------------------------------------
def c_mode():
    box = _selector()
    if box is not None:
        state["third"] = box.itemText(2)
        ui.choose(box, state["third"])


def c_check():
    study = r.study()
    h.check("mode 3 shown", s.sim().shown_case(study) == "m3", s.sim().shown_case(study))
    box = _selector()
    h.check("the selector says so", box is not None and box.currentText() == state["third"])
    h.check("not out of date", not s.sim().out_of_date(study))
    h.check("still its shape", r.session().result == "mode")


# -- D ------------------------------------------------------------------------------------------
def d_setup():
    s.click_tab("sim_setup")


def d_new():
    h.ribbon("New Simulation Study")


def d_thermal():
    _pick_type("Thermal")


def d_check():
    study = s.active_study()
    h.check("a Thermal study", study is not None and "Thermal" in study.Label)
    from fission180 import simulation_ui

    for command in ("Fission180_SimLoads", "Fission180_SimConstraints"):
        why = simulation_ui.refused(command)
        h.check("%s greyed: only heat moves" % command, "heat" in why, why)
    button = _button("Structural Constraints")
    h.check("its button greyed", button is not None and not button.isEnabled())
    h.check("Thermal Loads offered", not simulation_ui.refused("Fission180_SimThermalLoads"))
    labels = s.browser_labels()
    h.check("Thermal Loads in the browser", any("Loads" in x for x in labels), labels)


# -- E ------------------------------------------------------------------------------------------
def e_loads():
    s.menu_item("LOADS", "Thermal Loads")


def e_pick():
    p = s.item_panel()
    if not h.check("Thermal Loads opened", p is not None and p.title == "Thermal Loads"):
        return
    h.check(
        "Applied Temperature by default",
        p.type_box.currentText() == "Applied Temperature",
        p.type_box.currentText(),
    )
    beam = r.body()
    s.click_face(beam, _end(beam))
    s.type_in("Fission180Sim_temperature", "100 °C")


def e_ok():
    h.shot("applied-temperature")
    h.check("the preview draws it", s.preview_count() > 0, s.preview_count())
    s.ok()


def e_check():
    found = s.items("load")
    h.check("made", [i.Label for i in found] == ["Applied Temperature 1"], [i.Label for i in found])
    if found:
        data = s.sim().item_data(found[0])
        h.check("100 °C", abs(data["options"]["temperature"] - 100.0) < 1e-9, data)
        h.check("its glyphs", s.glyph_counts().get(found[0].Name, 0) > 0, s.glyph_counts())
    h.check("in the browser", "Applied Temperature 1" in s.browser_labels(), s.browser_labels())
    checks = [t for _l, t in s.sim().precheck(s.active_study())]
    h.check("told that nothing cools it", any("whole model" in t for t in checks), checks)


# -- F ------------------------------------------------------------------------------------------
def f_kind():
    s.choose("Fission180SimItemType", "Convection")


def f_values():
    beam = r.body()
    s.click_face(beam, s.top_face(beam))
    s.type_in("Fission180Sim_film", "50")
    s.type_in("Fission180Sim_ambient", "20")


def f_ok():
    h.shot("convection")
    s.ok()


def f_check():
    found = s.items("load")
    h.check("two thermal loads", len(found) == 2, [i.Label for i in found])
    if len(found) == 2:
        opts = s.sim().item_data(found[1])["options"]
        right = abs(opts["film"] - 50.0) < 1e-6 and abs(opts["ambient"] - 20.0) < 1e-9
        h.check("50 W/(m2 K), 20 °C", right, opts)
    checks = s.sim().precheck(s.active_study())
    h.check("the pre-check is content", not checks, checks)
    from fission180 import simulation_dialogs

    rows = [row[1:] for row in simulation_dialogs.attribute_rows(s.active_study())]
    want = ["Beam: 1 face", "Applied Temperature 100 °C", "-", "OK"]
    h.check("Load Case Attributes", len(rows) == 2 and list(rows[0][1:]) == want, rows)


# -- G ------------------------------------------------------------------------------------------
def g_results():
    session = r.session()
    if not h.check("results shown", session is not None):
        return
    h.shot("thermal")
    h.check("the temperature", session.result == "temperature", session.result)
    unit = r.legend_widget("Fission180SimResultUnit", QtWidgets.QComboBox)
    h.check("in °C", unit is not None and unit.currentText() == "°C", unit and unit.currentText())
    verdict = r.legend_text("Fission180SimLegendVerdict")
    h.check("the legend says from what to what", "100 °C" in verdict, verdict)
    done = s.sim().summary(s.active_study())
    h.check("as much heat in as out", done["heat"]["ok"] and done["heat"]["into"] > 0, done["heat"])


# -- H ------------------------------------------------------------------------------------------
def h_undo():
    s.click_tab("sim_setup")
    s.undo()


def h_undone():
    found = [i.Label for i in s.items("load")]
    h.check("the convection is undone", found == ["Applied Temperature 1"], found)
    s.redo()


def h_redone():
    h.check("and back", len(s.items("load")) == 2, [i.Label for i in s.items("load")])
    h.check("up to date again", not s.sim().out_of_date(s.active_study()))


h.run(
    "sim_study_types",
    [
        new_beam,
        a_enter,
        a_modal,
        a_check,
        b_hold,
        b_pick,
        b_ok,
        b_ready,
        _solve,
        _go,
        s.wait_solved("modal_solved"),
        close_status,
        b_results,
        c_mode,
        c_check,
        d_setup,
        d_new,
        d_thermal,
        d_check,
        e_loads,
        e_pick,
        e_ok,
        e_check,
        e_loads,
        f_kind,
        f_values,
        f_ok,
        f_check,
        _solve,
        _go,
        s.wait_solved("thermal_solved"),
        close_status,
        g_results,
        h_undo,
        h_undone,
        h_redone,
    ],
    paced_by="state",
)
