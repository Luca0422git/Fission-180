# SPDX-License-Identifier: LGPL-2.1-or-later
"""A first-time person's walk through SIMULATION, with real clicks: the bracket is open; choose the
study, a material, hold it, push on it, solve, read the result. Every step says what comes next,
nothing a person needs is out of sight, no word only a FreeCAD user knows, and the whole takes no
more clicks than it did on 2026-12-22 (counted from the press on the workspace button).

A  Workspace > Simulation, Create Study: "Next: CONSTRAINTS".
B  Study Materials: the Study Material column is in sight without scrolling; Aluminium; OK.
C  Structural Constraints, OK at once: it says to click a face first; the two holes; OK:
   "Next: LOADS".
D  Structural Loads: the arm's top, "50"; OK: "Ready: SOLVE".
E  Solve: the results show by themselves, the legend says in words whether it holds.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s

MOST_CLICKS = 14
FOREIGN = ("FreeCAD", "card", "pick.", "e5", "node set", "spc")
state = {}


class Presses(QtCore.QObject):
    """Counts the presses of the mouse (one press reaches several widgets: once each)."""

    def __init__(self):
        super().__init__()
        self.seen = set()

    def eventFilter(self, _obj, event):
        if event.type() == QtCore.QEvent.MouseButtonPress:
            self.seen.add(event.timestamp())
        return False


def words(widget):
    """Every text a widget shows."""
    out = []
    for child in widget.findChildren(QtWidgets.QWidget):
        if child.isVisible() and isinstance(child, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
            out.append(child.text())
    return " ".join(out)


def plain(name, widget):
    text = words(widget)
    found = [w for w in FOREIGN if w in text]
    h.check("%s: plain words" % name, not found, (found, text))


def setup():
    s.new_bracket("SimFirstWalk")()
    state["presses"] = Presses()
    QtWidgets.QApplication.instance().installEventFilter(state["presses"])


# -- A ------------------------------------------------------------------------------------------
def a_enter():
    s.workspace("Simulation")


def a_study():
    dialog = s.new_study_dialog()
    if h.check("New Study opens by itself", dialog is not None):
        plain("New Study", dialog)
        s.click_widget(dialog.create_button)


def a_next():
    h.check("it says to hold the part next", "Next: CONSTRAINTS" in s.told(), s.told())


# -- B ------------------------------------------------------------------------------------------
def b_materials():
    h.ribbon("Study Materials")


def b_choose():
    from fission180 import simulation_dialogs

    p = simulation_dialogs.MaterialsPanel.last
    if not h.check("Study Materials opened", p is not None and not p._closed):
        return
    plain("Study Materials", p.form)
    box, seen = p.combos[0], p.table.viewport().rect()
    corner = box.mapTo(p.table.viewport(), box.rect().bottomRight())
    h.check("the material's box is all in sight", seen.contains(corner), (corner, seen))
    h.shot("materials")
    ui.choose(box, "Aluminium")
    s.ok()


# -- C ------------------------------------------------------------------------------------------
def c_open():
    h.ribbon("Structural Constraints")


def c_too_soon():
    plain("Structural Constraints", s.item_panel().form)
    s.ok()


def c_said():
    text = s.message()
    h.check("OK at once: it says what to click", "a face, an edge or a corner" in text, text)
    s.click_face(s.body(), s.hole_faces(s.body())[0])


def c_second():
    s.click_face(s.body(), s.hole_faces(s.body())[1])


def c_ok():
    s.ok()


# -- D ------------------------------------------------------------------------------------------
def d_open():
    h.check("it says to push on it next", "Next: LOADS" in s.told(), s.told())
    h.ribbon("Structural Loads")


def d_pick():
    plain("Structural Loads", s.item_panel().form)
    s.click_face(s.body(), s.arm_top(s.body()))
    s.type_in("Fission180Sim_magnitude", "50")
    s.ok()


# -- E ------------------------------------------------------------------------------------------
def e_solve():
    h.check("it says to solve next", "Ready: SOLVE" in s.told(), s.told())
    h.ribbon("Solve")


def e_go():
    dialog = s.solve_dialog()
    if h.check("Solve dialog", dialog is not None):
        plain("Solve", dialog)
        s.click_widget(dialog.go)


def e_result():
    h.check("the results show by themselves", r.tab_visible("sim_results") and r.legend() is not None)
    text = words(r.legend())
    h.check("the legend says whether it holds", "target" in text or "strong" in text, text)
    clicks = len(state["presses"].seen)
    App.Console.PrintMessage("[Fission 180] sim_first_walk: %d clicks\n" % clicks)
    h.check("at most %d clicks" % MOST_CLICKS, 0 < clicks <= MOST_CLICKS, clicks)
    QtWidgets.QApplication.instance().removeEventFilter(state["presses"])


h.run(
    "sim_first_walk",
    [
        setup,
        a_enter,
        a_study,
        a_next,
        b_materials,
        b_choose,
        c_open,
        c_too_soon,
        c_said,
        c_second,
        c_ok,
        d_open,
        d_pick,
        e_solve,
        e_go,
        s.wait_solved(),
        e_result,
    ],
    paced_by="state",
)
