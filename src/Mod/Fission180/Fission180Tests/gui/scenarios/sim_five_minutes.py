# SPDX-License-Identifier: LGPL-2.1-or-later
"""The "Look at it in five minutes" steps of docs/fission180/dev/tracks/e.md, click by click, then the
same bar as a Structural Buckling and a Thermal Stress study: Box 200 x 20 x 10 mm, New Study, the
constraint, Solve, modes and Animate; Thermal with 100 °C at one end and a small fan on top. The
numbers are held against the formulas, and the words of a part that buckles and of a symmetry
plane are read."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import widget_input as w

V = App.Vector
LONG, WIDE, HIGH = 200.0, 20.0, 10.0
SOFT = WIDE * HIGH**3 / 12.0


def bar():
    from fission180 import bodies

    return bodies.solid_bodies(App.ActiveDocument)[0]


def end(where=LONG):
    return r.face_at_x(bar(), where)


def props():
    return s.sim().study_material(s.active_study(), bar())[1]


def near(what, want, found, percent):
    h.check(what, abs(found - want) <= percent / 100.0 * abs(want), "%s, paper %s" % (found, want))


def verdict():
    return r.legend_text("Fission180SimLegendVerdict")


# -- 1: the bar ---------------------------------------------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("FiveMinutes")
    h.fit()


def box():
    pi.menu("Box")


def on_the_floor():
    pl.click_on_plane(V(15, -15, 0))


def first_corner():
    pl.click_on_plane(V(0, 0, 0))


def second_corner():
    pl.click_on_plane(V(40, 20, 0))


def sizes():
    p = pi.panel("BoxPanel")
    if h.check("the Box dialog", p is not None):
        for field, value in ((p.length, LONG), (p.width, WIDE), (p.height, HIGH)):
            ui.type_into(field.widget, "%g" % value)


def box_ok():
    h.task_button("OK")


def bar_made():
    h.check("200 x 20 x 10", abs(bar().Shape.Volume - LONG * WIDE * HIGH) < 1e-3)
    h.fit()


# -- studies --------------------------------------------------------------------------------------
def enter():
    s.workspace("Simulation")


def new_study():
    s.click_tab("sim_setup")
    h.ribbon("New Simulation Study")


def pick(title):
    def step():
        dialog = s.new_study_dialog()
        if not h.check("New Study is open", dialog is not None):
            return
        types = dialog.types
        row = next(types.item(i) for i in range(types.count()) if types.item(i).text() == title)
        types.scrollToItem(row)
        w.click(types.viewport(), types.visualItemRect(row).center())
        h.shot("new-" + title.split()[-1].lower())
        s.click_widget(dialog.create_button)

    step.__name__ = "pick_" + title.replace(" ", "_").lower()
    return step


def constraints():
    h.ribbon("Structural Constraints")


def loads():
    h.ribbon("Structural Loads")


def heat_loads():
    s.menu_item("LOADS", "Thermal Loads")


def click_end():
    s.click_face(bar(), end())


def click_top():
    s.click_face(bar(), s.top_face(bar()))


def ok(name):
    def step():
        h.shot(name)
        s.ok()

    step.__name__ = "ok_" + name.replace("-", "_")
    return step


def solve():
    h.ribbon("Solve")


def go():
    dialog = s.solve_dialog()
    if h.check("the Solve dialog opened", dialog is not None):
        h.shot("solve-dialog")
        s.click_widget(dialog.go)


def close_status():
    status = s.status_dialog()
    if h.check("the solve's window says Done", status is not None):
        h.shot("solved")
        s.click_widget(status.close_button)


def solving(name):
    return [solve, go, s.wait_solved(name), close_status]


# -- 5: vibration ---------------------------------------------------------------------------------
def modal_results():
    h.shot("modal")
    m = props()
    swing = math.sqrt(m["youngs_mpa"] * SOFT / (m["density"] * 1e-12 * WIDE * HIGH))
    found = r.summary()["modes"][0]["hz"]
    near("the first mode (Hz)", 1.8751**2 / (2 * math.pi * LONG**2) * swing, found, 2.0)
    selector = r.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)
    if h.check("a list of modes", selector is not None):
        h.check("Mode 1: 204.4 Hz", selector.itemText(0) == "Mode 1: 204.4 Hz", selector.itemText(0))
        ui.choose(selector, selector.itemText(2))


def animate():
    h.shot("mode-3")
    r.big("Animate")


def animated():
    h.shot("animate")
    session = r.session()
    h.check("it moves", session is not None and session.anim is not None)
    if session is not None:
        session.close_animation()


def details():
    r.big("Results Details")


def details_read():
    h.shot("mode-list")
    for dialog in QtWidgets.QApplication.topLevelWidgets():
        if dialog.isVisible() and isinstance(dialog, QtWidgets.QDialog):
            for button in dialog.findChildren(QtWidgets.QPushButton):
                if button.text() == "Close" and button.isVisible():
                    s.click_widget(button)
                    return


# -- 7, 8: heat -----------------------------------------------------------------------------------
def hot():
    s.type_in("Fission180Sim_temperature", "100 °C")


def fan():
    s.choose("Fission180SimItemType", "Convection")


def fan_values():
    s.type_in("Fission180Sim_film", "50")


def thermal_results():
    h.shot("thermal")
    done = r.summary()
    low = done["stats"]["temperature"]["min"]
    # a fin cooled on its top only: cosh(m L), m = sqrt(h / (k t)), its far end closed
    m = math.sqrt(50.0 / (props()["conductivity"] * HIGH * 1e-3))
    near("the cold end (deg C)", 20 + 80 / math.cosh(m * LONG * 1e-3), low, 1.0)
    h.check("41.26 °C to 100 °C", "41.26 °C to 100 °C" in verdict(), verdict())


# -- buckling -------------------------------------------------------------------------------------
def push():
    s.type_in("Fission180Sim_magnitude", "50 kN")


def buckling_results():
    h.shot("buckling")
    factor = r.summary()["modes"][0]["factor"]
    near("Euler", math.pi**2 * props()["youngs_mpa"] * SOFT / (2 * LONG) ** 2 / 5e4, factor, 2.0)
    h.check("said in red", "too weak" in verdict(), verdict())


# -- thermal stress -------------------------------------------------------------------------------
def fixed_far_end():
    # (the far end is out of sight: by the engine, as the pick itself is not what is looked at)
    s.sim().add_item(s.active_study(), "constraint", "fixed", [(bar(), end(0.0))])


def stress_results():
    h.shot("thermal-stress")
    done = r.summary()
    h.check("stresses and temperatures", {"von_mises", "temperature"} <= set(done["stats"]))
    grows = props()["expansion"] * 1e-6 * 75.0 * LONG
    h.check(
        "it grows less than when hot all over",
        0 < done["stats"]["dx"]["max"] < grows,
        (done["stats"]["dx"]["max"], grows),
    )


# -- half a model ---------------------------------------------------------------------------------
def frictionless():
    s.choose("Fission180SimItemType", "Frictionless")


def half_model():
    checks = [t for _l, t in s.sim().precheck(s.active_study())]
    h.check("a symmetry plane is said", any("whole part" in t for t in checks), checks)
    h.check("the light is amber", s.light() == "yellow", s.light())
    h.ribbon("Pre-check")


def half_model_said():
    h.shot("precheck")
    h.close_modals()


STEPS = (
    [new_design, box, on_the_floor, first_corner, second_corner, sizes, box_ok, bar_made, enter]
    + [pick("Modal Frequencies"), constraints, click_end, ok("fixed")]
    + solving("modal_solved")
    + [modal_results, animate, animated, details, details_read]
    + [new_study, pick("Thermal"), heat_loads, click_end, hot, ok("temperature")]
    + [heat_loads, fan, click_top, fan_values, ok("convection")]
    + solving("thermal_solved")
    + [thermal_results]
    + [new_study, pick("Structural Buckling"), fixed_far_end, loads, click_end, push, ok("force")]
    + solving("buckling_solved")
    + [buckling_results]
    + [new_study, pick("Thermal Stress"), fixed_far_end, heat_loads, click_end, hot, ok("hot-end")]
    + [heat_loads, fan, click_top, fan_values, ok("fan")]
    + solving("stress_solved")
    + [stress_results]
    + [new_study, pick("Modal Frequencies"), constraints, frictionless, click_top]
    + [ok("frictionless"), half_model, half_model_said]
)

h.run("sim_five_minutes", STEPS, paced_by="state")
