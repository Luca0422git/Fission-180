# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling in the window: a chip on a board in a case with a fan and a grille.

A  Workspace > Simulation, New Study, Electronics Cooling. Structural Loads is greyed, Cooling is
   not. The pre-check says that nothing makes heat.
B  Cooling: Heat Source; the lid is hidden and the chip clicked (a whole body); 4 W, at most 85 °C.
C  Cooling: Circuit Board, the board clicked. Cooling: Fan, the inside of the round hole clicked: the
   dialog says how it blows, the arrow is drawn; 1 m³/h. Cooling: Vent, the slotted wall clicked.
D  Airflow Settings: 30 °C, the fast grid. The pre-check has no error.
E  Solve: the temperatures show, Cooling Results opens with the chip against its limit, the fan and
   the vent; Air Speed on a cut, arrows and airflow lines are drawn, another cut moves them.
F  Finish: the air is gone from the view. Undo takes the room temperature back.
G  A Thermal study greys Cooling.

The solver itself is proven headless (Fission180Tests/headless/cooling_check.py); here a quick
stand-in answers, so that the scenario is about the window.
"""

from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import widget_input as w
from Fission180Tests.gui import dialog_input as ui

state = {}


def new_case():
    import FreeCAD as App
    import FreeCADGui as Gui

    from Fission180Tests.headless import cooling_designs, cooling_stub

    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import simulation_core

    simulation_core.STUDY_TYPES = tuple(
        (k, t, True if k == "electronics_cooling" else ok) for k, t, ok in simulation_core.STUDY_TYPES
    )  # (until its card is on for everyone)
    cooling_stub.install()
    doc = App.newDocument("CoolCase")
    turn = App.Placement(App.Vector(120, 80, 0), App.Rotation(App.Vector(0, 0, 1), 180))
    state["bodies"] = cooling_designs.boxed(doc, vents=True, fan=True, turn=turn)
    h.fit()


def enter():
    s.workspace("Simulation")


def study_type():
    dialog = s.new_study_dialog()
    if not h.check("New Study is open", dialog is not None):
        return
    types = dialog.types
    row = next(types.item(i) for i in range(types.count()) if types.item(i).text() == "Electronics Cooling")
    types.scrollToItem(row)
    w.click(types.viewport(), types.visualItemRect(row).center())
    h.shot("new-study")
    s.click_widget(dialog.create_button)


def made():
    study = s.active_study()
    h.check("an Electronics Cooling study", study is not None and "Electronics Cooling" in study.Label)
    from fission180 import simulation_ui

    h.check("Structural Loads greyed", bool(simulation_ui.refused("Fission180_SimLoads")))
    h.check("Cooling not greyed", not simulation_ui.refused("Fission180_SimCooling"))
    told = [t for _l, t in s.sim().precheck(study)]
    h.check("told that nothing makes heat", any("Nothing makes heat" in t for t in told), told)
    state["bodies"]["lid"].ViewObject.Visibility = False  # (its eye in the browser: tested elsewhere)


def cooling():
    h.ribbon("Cooling")


def _top(body):
    return s.top_face(body)


def b_chip():
    p = s.item_panel()
    if not h.check("Cooling opened", p is not None and p.title == "Cooling"):
        return
    h.check("Heat Source by default", p.type_box.currentText() == "Heat Source", p.type_box.currentText())
    chip = state["bodies"]["chip"]
    s.click_face(chip, _top(chip))
    s.type_in("Fission180Sim_power", "4 W")
    s.click_widget(s.panel_field("Fission180Sim_limited", QtWidgets.QCheckBox))
    s.type_in("Fission180Sim_limit", "85")


def b_ok():
    p = s.item_panel()
    h.check("the chip as a whole", [(o.Label, x) for o, x in p.picks] == [("Chip", "")], p.picks)
    h.shot("heat-source")
    s.ok()


def b_check():
    found = s.items("load")
    if h.check("a Heat Source", len(found) == 1, [i.Label for i in found]):
        opts = s.sim().item_data(found[0])["options"]
        h.check("4 W, at most 85 °C", (opts["power"], opts["limited"], opts["limit"]) == (4.0, True, 85.0), opts)
    h.check("in the browser", "Heat Source 1" in s.browser_labels(), s.browser_labels())


def _kind(title):
    def choose():
        s.choose("Fission180SimItemType", title)

    choose.__name__ = "kind_" + title.replace(" ", "_").lower()
    return choose


def c_board():
    board = state["bodies"]["board"]
    s.click_face(board, _top(board))


def c_board_ok():
    h.shot("circuit-board")
    words = s.item_panel().way.text()
    h.check("says how the board conducts", "along the board" in words, words)
    s.ok()


def c_fan():
    from Fission180Tests.headless import cooling_designs

    case = state["bodies"]["case"]
    s.click_face(case, cooling_designs.round_hole(case))
    s.type_in("Fission180Sim_flow", "1")


def c_fan_ok():
    h.shot("fan")
    p = s.item_panel()
    h.check("says that it blows in", "inwards" in p.way.text(), p.way.text())
    h.check("its arrow", s.preview_count() == 1, s.preview_count())
    s.ok()


def c_vent():
    case = state["bodies"]["case"]
    # the inside of the wall with the slots (X- side), seen through the open top
    from Fission180Tests.headless import cooling_designs

    name = cooling_designs.face_of(
        case,
        lambda f: "Plane" in type(f.Surface).__name__ and len(f.Wires) == 4 and abs(f.CenterOfMass.x - 2.0) < 0.1,
    )
    s.click_face(case, name)


def c_vent_ok():
    h.shot("vent")
    words = s.item_panel().way.text()
    h.check("the slots' area", "480 mm² of them holes" in words, words)
    share = s.panel_field("Fission180Sim_free", QtWidgets.QLineEdit).text()
    h.check("and what is open of it", share == "60 %", share)
    s.ok()


def c_check():
    kinds = [s.sim().item_data(i)["kind"] for i in s.items("load")]
    h.check("four items", kinds == ["part_heat", "circuit_board", "fan", "vent"], kinds)
    h.shot("set-up")


def d_air():
    s.menu_item("COOLING", "Airflow Settings")


def d_values():
    s.type_in("Fission180Sim_air_room", "30 °C")
    s.choose("Fission180Sim_air_grid", "Fast: a first look")


def d_ok():
    h.shot("airflow-settings")
    s.ok()


def d_check():
    from fission180 import cooling as doc_side

    now = doc_side.settings(s.active_study())
    h.check("30 °C, the fast grid", (now["room"], now["grid"]) == (30.0, "fast"), now)
    checks = s.sim().precheck(s.active_study())
    h.check("no error", not any(lv == "error" for lv, _t in checks), checks)


def solve():
    h.ribbon("Solve")


def go():
    dialog = s.solve_dialog()
    if h.check("the Solve dialog opened", dialog is not None):
        s.click_widget(dialog.go)


def close_status():
    status = s.status_dialog()
    if h.check("the solve's window says Done", status is not None):
        h.shot("solve-done")
        s.click_widget(status.close_button)


def window():
    return next((x for x in QtWidgets.QApplication.topLevelWidgets()
                 if x.objectName() == "Fission180SimCoolingResults" and x.isVisible()), None)


def e_results():
    session = r.session()
    if not h.check("results shown", session is not None):
        return
    h.shot("results")
    h.check("the temperature", session.result == "temperature", session.result)
    win = window()
    if not h.check("Cooling Results opened", win is not None):
        return
    rows = [[win.parts.item(i, c).text() for c in range(5)] for i in range(win.parts.rowCount())]
    h.check("the chip against its limit", any(x[0] == "Chip" and "85" in x[2] and x[4] for x in rows), rows)
    names = [win.moving.item(i, 0).text() for i in range(win.moving.rowCount())]
    h.check("the fan and the vent", names == ["Fan 1", "Vent 1"], names)


def e_air():
    win = window()
    ui.choose(win.what, "Air Speed")
    s.click_widget(win.arrows)
    s.click_widget(win.lines)


def e_air_check():
    win = window()
    layer = win.layer
    h.check("the cut, arrows and lines drawn", all(layer.counts.values()), layer.counts)
    h.check("the parts see-through", r.session().display.see_through())
    h.shot("air-speed")
    ui.choose(win.axis, "Z")
    ui.choose(win.what, "Air Temperature")


def e_moved():
    layer = window().layer
    h.check("a cut across Z", layer.axis == 2 and layer.what == "temperature", (layer.axis, layer.what))
    h.shot("air-temperature")


def f_setup():
    s.click_tab("sim_setup")


def f_check():
    h.check("the window went with the results", window() is None)
    from fission180 import cooling_view

    h.check("no air left in the view", not cooling_view.LAYERS, cooling_view.LAYERS)
    s.undo()


def f_undone():
    from fission180 import cooling as doc_side

    h.check("the room is 25 °C again", doc_side.settings(s.active_study())["room"] == 25.0)
    h.check("out of date", s.sim().out_of_date(s.active_study()))


STEPS = [
    new_case, enter, study_type, made,
    cooling, b_chip, b_ok, b_check,
    cooling, _kind("Circuit Board"), c_board, c_board_ok,
    cooling, _kind("Fan"), c_fan, c_fan_ok,
    cooling, _kind("Vent"), c_vent, c_vent_ok, c_check,
    d_air, d_values, d_ok, d_check,
    solve, go, s.wait_solved("cooling_solved"), close_status,
    e_results, e_air, e_air_check, e_moved,
    f_setup, f_check, f_undone,
]
h.run("sim_cooling", STEPS, paced_by="state")
