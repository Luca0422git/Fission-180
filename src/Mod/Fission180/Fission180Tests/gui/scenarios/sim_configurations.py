# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SOLVE > Solve Configurations in the window, with real input
(docs/fission180/dev/briefs/track-together.md, part 1).

The part: a block 20 wide (Y) and 10 high (Z), its length the user parameter width; configurations
Short (40, active), Long (60) and Flawed (0 long: it cannot be built). A static study: held at x = 0,
500 N down on the other end. The stress at the held end is 6 F L / (b h^2): 60 and 90 MPa.

A  Without a table the entry is greyed and says why. SOLVE > Solve Configurations: the window
   lists the three, all ticked, "Solve 3 Configurations", Short in bold. Solve, then Cancel at once:
   nothing is solved, the window stays.
B  Solve: Short and Long have their numbers, Flawed says which step fails, the answer says that
   Short is strong enough and Long is not; the design is still Short, with nothing new to undo.
C  A lower safety factor typed, Enter: both reach it, the lightest is named, nothing is solved.
D  Export CSV: the file has the table.
E  The row Long selected, Show: the window closes, the design is Long, its results show.
F  Short made 50 long in the table; the window opened again: only Short is out of date. Close.
"""

import csv
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w
from fission180.compat import QtCore

state = {"csv": os.path.join(tempfile.mkdtemp(), "sizes.csv")}
COMMAND = "Fission180_SimSolveConfigurations"


def window():
    from fission180 import simulation_configurations_ui as ui
    from fission180 import simulation_solve_dialog as solve

    for one in reversed(solve._KEPT):
        if solve._alive(one) and one.isVisible() and isinstance(one, ui.SolveConfigurationsDialog):
            return one
    return None


def idle():
    return window() is not None and window().run is None


def table():
    """{configuration: [the texts of its row]}"""
    grid = window().table
    rows = [[grid.item(r, c).text() for c in range(grid.columnCount())] for r in range(grid.rowCount())]
    return {row[0]: row[1:] for row in rows}


def design():
    return App.getDocument(state["doc"])


def active():
    from fission180 import configurations

    return configurations.load(design())["active"]


def said():
    """That a configuration cannot be built is logged: the point of the step, not a mistake."""
    fresh = h.new_errors()
    h.check("only what fails is logged", all("Flawed has a step that fails" in x for x in fresh), fresh)
    return True


def setup():
    from fission180 import configurations as conf
    from fission180 import simulation as sim

    Gui.activateWorkbench("Fission180Workbench")
    plain = App.newDocument("Plain")
    why = __import__("fission180.simulation_ui", fromlist=["x"]).refused(COMMAND)
    h.check("A: greyed without a table, with why", "Create Configured Design" in why, why)
    App.closeDocument(plain.Name)
    doc, ids = cs.bracket()
    (ids["bad"],) = conf.add_rows(doc)
    conf.rename_row(doc, ids["bad"], "Flawed")
    conf.set_cell(doc, ids["bad"], ids["width"], "0 mm")
    body = doc.Body
    study = sim.create_study(doc, study_bodies=[body])
    ends = {}
    for i, face in enumerate(body.Shape.Faces):
        box = face.BoundBox
        if box.XLength < 1e-6:
            ends["held" if box.XMax < 1e-6 else "pushed"] = "Face%d" % (i + 1)
    sim.add_item(study, "constraint", "fixed", [(body, ends["held"])])
    down = {"magnitude": 500.0, "direction": "vector", "vector": [0.0, 0.0, -1.0]}
    sim.add_item(study, "load", "force", [(body, ends["pushed"])], down)
    doc.clearUndos()
    state.update(doc=doc.Name, ids=ids, undo=doc.UndoCount)
    h.fit()


def a_enter():
    s.workspace("Simulation")


a_enter.done = lambda: s.current_tab() == "sim_setup"
a_enter.done_what = "the SETUP tab shows"


def a_open():
    si.menu_item("SOLVE", "Solve Configurations")


a_open.done = idle
a_open.done_what = "the window is open"


def a_cancel():
    dialog = window()
    h.check("A: the three of them", list(table()) == ["Short", "Long", "Flawed"], table())
    h.check("A: all ticked", dialog.go.text() == "Solve 3 Configurations", dialog.go.text())
    fonts = [dialog.table.item(r, 0).font().bold() for r in range(3)]
    h.check("A: the active one in bold", fonts == [True, False, False], fonts)
    h.check("A: not solved yet", all(t[-1] == "Not solved" for t in table().values()), table())
    h.check("A: nothing to export or show", not dialog.export.isEnabled() and not dialog.show_one.isEnabled())
    h.shot("A-open")
    w.click(dialog.go)
    h.check("A: Cancel is there", dialog.close_button.text() == "Cancel", dialog.close_button.text())
    h.check("A: the progress shows", dialog.bar.isVisible())
    w.click(dialog.close_button)


a_cancel.done = idle
a_cancel.done_what = "the solve stopped"


def b_solve():
    dialog = window()
    h.check("A: it says so", "Cancelled: 0 of 3" in dialog.message.text(), dialog.message.text())
    h.check("A: nothing solved", all(t[-1] == "Not solved" for t in table().values()), table())
    w.click(dialog.go)


b_solve.done = lambda: idle() and "Could not" in table()["Flawed"][-1] and said()
b_solve.done_what = "all three are done"
b_solve.timeout_s = 180


def b_check():
    dialog, rows = window(), table()
    h.shot("B-solved")
    for name, long in (("Short", 40.0), ("Long", 60.0)):
        stress = float(rows[name][2])
        h.check("B: %s, the stress" % name, abs(stress / (1.5 * long) - 1) < 0.12, rows[name])
        weight = long * 200 * 7.9e-6
        h.check("B: %s, the mass" % name, abs(float(rows[name][0]) / weight - 1) < 0.02, rows[name])
    h.check("B: Long is the weakest", "the weakest" in rows["Long"][-1], rows["Long"])
    answer = dialog.answer.text()
    h.check("B: which one is strong enough", "Short reaches a safety factor of 3." in answer, answer)
    h.check("B: and which is not", "Too weak: Long" in answer, answer)
    h.check("B: and what is not solved", "Not solved: Flawed." in answer, answer)
    h.check("B: the design is still Short", active() == state["ids"]["short"], active())
    h.check("B: 8000 mm3", abs(h.solid_volume() - 8000) < 1e-3, h.solid_volume())
    h.check("B: nothing to undo", design().UndoCount == state["undo"], design().UndoNames)
    h.check("B: no other design open", list(App.listDocuments()) == [state["doc"]], App.listDocuments())


def c_target():
    dialog, rows = window(), table()
    both = round(float(rows["Long"][1]) - 0.3, 1)
    box = dialog.box
    w.click(box.lineEdit())
    box.lineEdit().selectAll()
    w.type_text(box.lineEdit(), "%g" % both)
    w.key(box.lineEdit(), QtCore.Qt.Key_Return)


c_target.done = lambda: idle() and "lightest of them is Short" in window().answer.text()
c_target.done_what = "the answer follows"


def c_check():
    dialog = window()
    good = ["strong enough" in table()[name][-1] for name in ("Short", "Long")]
    h.check("C: both are strong enough", good == [True, True], table())
    h.check("C: the window is still there, nothing solves", dialog.run is None)
    h.shot("C-asked")


def d_export():
    from fission180 import export_ui

    export_ui.SAVE_DIALOG = lambda title, start, filters: state["csv"]
    try:
        w.click(window().export)
    finally:
        export_ui.SAVE_DIALOG = None
    with open(state["csv"], encoding="utf-8-sig", newline="") as handle:
        read = list(csv.reader(handle))
    h.check("D: three rows and a head", len(read) == 4 and read[0][:2] == ["Configuration", "width"], read)
    h.check("D: the same numbers", read[2][3] == table()["Long"][1], read[2])
    h.check("D: it says where", state["csv"] in window().message.text(), window().message.text())


def e_show():
    dialog = window()
    grid = dialog.table
    w.click(grid.viewport(), grid.visualItemRect(grid.item(1, 1)).center())
    h.check("E: Long is selected", dialog.selected() == state["ids"]["long"], dialog.selected())
    w.click(dialog.show_one)


e_show.done = lambda: window() is None and s.current_tab() == "sim_results" and r.session() is not None
e_show.done_what = "the results of Long show"
e_show.timeout_s = 180


def e_check():
    h.check("E: the design is Long", active() == state["ids"]["long"], active())
    found = s.sim().summary(r.study())["stats"]["von_mises"]["max"]
    from fission180 import simulation_configurations as sizes

    row = [x for x in sizes.rows(r.study()) if x["name"] == "Long"][0]
    h.check("E: the table's stress", abs(found / row["numbers"]["stress"] - 1) < 1e-3, (found, row))
    h.shot("E-results")
    status = s.status_dialog()
    if status is not None:
        s.click_widget(status.close_button)


def f_change():
    from fission180 import configurations as conf

    conf.set_cell(design(), state["ids"]["short"], state["ids"]["width"], "50 mm")
    s.workspace("Design")


def f_enter():
    s.workspace("Simulation")


f_enter.done = lambda: s.current_tab() in ("sim_setup", "sim_results")
f_enter.done_what = "SIMULATION again"


def f_open():
    Gui.runCommand(COMMAND)


f_open.done = lambda: idle() and "Out of date" in table()["Short"][-1] and said()
f_open.done_what = "it found out what is out of date"
f_open.timeout_s = 120


def f_check():
    rows = table()
    h.check("F: Long is still so", rows["Long"][-1].startswith("Solved"), rows["Long"])
    h.check("F: Flawed too", "Could not be solved" in rows["Flawed"][-1], rows["Flawed"])
    h.check("F: said", "Out of date: Short." in window().answer.text(), window().answer.text())
    h.shot("F-out-of-date")
    w.key(window(), QtCore.Qt.Key_Escape)


f_check.done = lambda: window() is None
f_check.done_what = "Esc closed it"


h.run(
    "sim_configurations",
    [setup, a_enter, a_open, a_cancel, b_solve, b_check, c_target, c_check, d_export, e_show, e_check,
     f_change, f_enter, f_open, f_check],
    paced_by="state",
)
