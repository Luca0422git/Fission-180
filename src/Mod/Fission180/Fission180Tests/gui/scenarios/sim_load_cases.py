# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several load cases in one study (Fusion's Static Stress), with real clicks (known issue "one
set of loads per study", fixed in 0.1.0-beta.4.5.1).

A  A steel beam 100 x 10 x 10 mm with a study: Fixed at x = 0, 100 N down at x = 100 (Load Case
   1). Workspace > Simulation.
B  Right-click Load Case 1 > New Load Case: a Load Case 2 row, active (bold); Load Case 1's
   menu offers Activate Load Case, Load Case 2's does not; Undo takes it away, Redo brings it.
C  Structural Constraints on the beam's end at x = 100 and Structural Loads (300 N up) on its
   top face: both go into Load Case 2, Load Case 1 keeps its own.
D  Rename Load Case 2 to "Lifted" (right-click > Rename, typed in the row).
E  Solve: both cases solved on one mesh. The legend's Load Case selector lists both, shows
   Lifted (the active case); Load Case 1 chosen there: its results, and Load Case 1 is active
   in the browser. Beam theory: an even load over the length bends the tip F L^3 / 8EI, a load
   at the tip F L^3 / 3EI: Lifted's 300 N moves 300/8 : 100/3 = 1.125 times Load Case 1's.
E2 The report (as Save writes it): a part per load case, each with its own result pictures.
F  Double-click Lifted in the browser: active again, the results follow. Delete Load Case on
   it: its items go with it, the study is out of date.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as rs
from Fission180Tests.gui import simsetup_steps as s

state = {}


def setup():
    from fission180 import simulation

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SimLoadCases")
    body = rs.beam(doc)
    study = simulation.create_study(doc)
    simulation.add_item(study, "constraint", "fixed", [(body, rs.face_at_x(body, 0.0))])
    simulation.add_item(
        study,
        "load",
        "force",
        [(body, rs.face_at_x(body, 100.0))],
        {"magnitude": 100.0, "direction": "vector", "vector": [0.0, 0.0, -1.0]},
    )
    doc.recompute()
    h.fit()
    state["study"] = study.Name


def _study():
    return App.ActiveDocument.getObject(state["study"])


def _cases():
    return [c["label"] for c in s.sim().load_cases(_study())]


def enter():
    s.workspace("Simulation")


# -- B ------------------------------------------------------------------------------------------
def b_new():
    s.close_popup("Fission180SimNewStudy")
    s.right_click_row("Load Case 1", "New Load Case")


def b_check():
    h.check("B Load Case 2 made", _cases() == ["Load Case 1", "Load Case 2"], _cases())
    sim = s.sim()
    h.check("B it is active", sim.case_label(_study(), sim.active_case(_study())) == "Load Case 2")
    node = s.row_node("Load Case 2")
    h.check("B its row shows active", node is not None and node.get("active"), node)
    h.check("B Load Case 1 can be activated", "Activate Load Case" in s.menu_entries("Load Case 1"))
    h.check("B Load Case 2 not (it is)", "Activate Load Case" not in s.menu_entries("Load Case 2"))
    s.undo()


def b_undone():
    h.check("B Undo: one load case", _cases() == ["Load Case 1"], _cases())
    s.redo()


def b_redone():
    h.check("B Redo: two again", _cases() == ["Load Case 1", "Load Case 2"], _cases())
    h.ribbon("Structural Constraints")


# -- C ------------------------------------------------------------------------------------------
def c_fix():
    body = s.body("Beam")
    face = rs.face_at_x(body, 100.0)
    s.click_face(body, face)
    s.ok()


def c_load():
    h.ribbon("Structural Loads")


def c_pick():
    body = s.body("Beam")
    s.click_face(body, s.top_face(body))
    s.choose("Fission180Sim_direction", "Vector")
    s.type_in("Fission180Sim_fx", "0")
    s.type_in("Fission180Sim_fy", "0")
    s.type_in("Fission180Sim_fz", "300 N")  # (Vector: the components are the force)
    s.ok()


def c_check():
    sim = s.sim()
    study = _study()
    case2 = sim.load_cases(study)[1]["id"]
    first = [i.Label for i in sim.items(study, case="1")]
    second = [i.Label for i in sim.items(study, case=case2)]
    h.check("C Load Case 1 keeps its own", first == ["Fixed 1", "Force 1"], first)
    h.check("C the new ones in Load Case 2", second == ["Fixed 2", "Force 2"], second)
    picks = {
        i.Label: [sub for _o, sub in sim._picks(i.References)]
        for i in sim.items(study, case=case2)
    }
    h.check(
        "C held at the end, pushed on the top",
        picks.get("Fixed 2") == [rs.face_at_x(s.body("Beam"), 100.0)]
        and picks.get("Force 2") == [s.top_face(s.body("Beam"))],
        picks,
    )


# -- D ------------------------------------------------------------------------------------------
def d_type():
    from Fission180Tests.gui import component_steps

    component_steps.rename_row("Load Case 2", "Lifted")


def d_check():
    h.check("D renamed", _cases() == ["Load Case 1", "Lifted"], _cases())
    h.ribbon("Solve")


# -- E ------------------------------------------------------------------------------------------
def e_go():
    dialog = s.solve_dialog()
    if h.check("E the Solve dialog", dialog is not None):
        s.click_widget(dialog.go)


def e_shown():
    sim = s.sim()
    study = _study()
    done = sim.summary(study)
    h.check(
        "E solved, both cases",
        sorted((done.get("cases") or {}).values()) == ["Lifted", "Load Case 1"],
        done.get("cases"),
    )
    s.close_popup("Fission180SimJobStatus")
    box = rs.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)
    if not h.check("E the legend's Load Case selector", box is not None and box.isVisible()):
        return
    items = [box.itemText(i) for i in range(box.count())]
    h.check("E it lists both", items == ["Load Case 1", "Lifted"], items)
    h.check("E it shows the active one", box.currentText() == "Lifted", box.currentText())
    group = rs.legend_widget("Fission180SimResultGroup", QtWidgets.QComboBox)
    groups = [group.itemText(i) for i in range(group.count())] if group is not None else []
    h.check("E no Contact Pressure without a contact", groups and "Contact Pressure" not in groups, groups)
    state["lifted"] = rs.stats("displacement").get("max")
    ui.choose(box, "Load Case 1")


def e_case1():
    sim = s.sim()
    study = _study()
    first = rs.stats("displacement").get("max")
    lifted = state.get("lifted")
    h.check(
        "E Load Case 1's results: Lifted's / 1.125, beam theory (%s, %s)" % (first, lifted),
        first and lifted and abs(lifted / first / 1.125 - 1.0) < 0.05,
        (first, lifted),
    )
    h.check("E Load Case 1 active", sim.active_case(study) == "1")
    session = rs.session()
    want = rs.results_ui().results_data.stamp(study)
    h.check(
        "E the drawing is Load Case 1's",
        session is not None
        and session.data is not None
        and session.data.stamp == want,
        (session and session.data and session.data.stamp, want),
    )
    h.check("E still up to date", not sim.out_of_date(study))


def e_report():
    """RESULT TOOLS > Report's writing (simulation_results_panels.write, as its Save does): a
    part per load case, each with its own result pictures (not only the case on screen)."""
    import re
    import tempfile

    from fission180 import simulation_results_panels as panels

    with tempfile.TemporaryDirectory() as work:
        path = panels.write(rs.session(), os.path.join(work, "report.html"))
        text = open(path, encoding="utf-8").read()
    one = text.find('<h1 class="study">Study 1 - Static Stress, Load Case 1')
    two = text.find('<h1 class="study">Study 1 - Static Stress, Lifted')
    h.check("E2 a part per load case, the one shown first", 0 <= one < two, (one, two))
    first, rest = text[one:two], text[two:]
    pictures = lambda part: len(re.findall(r"<img [^>]*src=\"data:image", part))  # noqa: E731
    h.check(
        "E2 result pictures in both parts (%d, %d)" % (pictures(first), pictures(rest)),
        pictures(first) >= 3 and pictures(rest) >= 3,
        (pictures(first), pictures(rest)),
    )
    results_of = lambda part: set(re.findall(r'src="(data:image/png[^"]+)"', part))  # noqa: E731
    h.check(
        "E2 Lifted's pictures are its own (none the same as Load Case 1's)",
        results_of(rest) and results_of(first).isdisjoint(results_of(rest)),
    )
    s.double_click_row("Lifted")


# -- F ------------------------------------------------------------------------------------------
def f_check():
    sim = s.sim()
    study = _study()
    h.check("F Lifted active again", sim.case_label(study, sim.active_case(study)) == "Lifted")
    box = rs.legend_widget("Fission180SimResultCase", QtWidgets.QComboBox)
    h.check("F the selector follows", box is not None and box.currentText() == "Lifted", box and box.currentText())
    s.click_tab("sim_setup")
    s.right_click_row("Lifted", "Delete Load Case")


def f_deleted():
    sim = s.sim()
    study = _study()
    h.check("F one case left", _cases() == ["Load Case 1"], _cases())
    h.check("F its items went with it", [i.Label for i in sim.items(study)] == ["Fixed 1", "Force 1"])
    h.check("F the study is out of date", sim.out_of_date(study))


h.run(
    "sim_load_cases",
    [
        setup,
        enter,
        b_new,
        b_check,
        b_undone,
        b_redone,
        c_fix,
        c_load,
        c_pick,
        c_check,
        d_type,
        d_check,
        e_go,
        s.wait_solved(),
        e_shown,
        e_case1,
        e_report,
        f_check,
        f_deleted,
    ],
    paced_by="state",
)
