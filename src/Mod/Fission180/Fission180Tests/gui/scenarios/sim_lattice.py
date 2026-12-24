# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice in SIMULATION with real input (docs/fission180/dev/briefs/track-together.md, part 4).

The part: a steel block 30 x 12 x 12 mm filled with a gyroid (cells 8 mm, 30 % solid, skin 1.5 mm). A
lattice is triangles: nothing of it can be picked as a face. So the workspace shows the solid it is in.

A  Workspace > Simulation: the solid is drawn, the lattice is not; the study has the block; nothing new
   to undo and both eyes as they were.
B  Structural Constraints on one end, Structural Loads on the other, with clicks on the faces.
C  Its eye off in the browser: nothing is drawn; on again: the solid.
D  Solve: the results show in colour; the legend says that they are not of the lattice itself. Its eye
   off and on takes the results away and brings them back.
E  Finish Results: the solid is there again. Workspace > Design: the lattice is, and the solid is not.
F  The lattice's skin made too thin for a study: the lattice is what SIMULATION draws, and Generate Mesh and
   Study Materials say why the block cannot be in the study.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import timeline_input as ti
from fission180 import commands, simulation_dialogs
from fission180.compat import QtWidgets

SIZE = (30.0, 12.0, 12.0)
state = {}


def design():
    return App.getDocument(state["doc"])


def step():
    return design().getObject(state["step"])


def solid():
    return design().getObject(state["body"])


def drawn(obj):
    """Whether the view draws an object now (its switch, not its eye)."""
    return int(obj.ViewObject.SwitchNode.whichChild.getValue()) >= 0


def picture():
    """(the solid is drawn, the lattice is drawn)"""
    return drawn(solid()) and drawn(solid().Tip), drawn(step())


def untouched(what):
    now = (design().UndoCount, solid().ViewObject.Visibility, step().ViewObject.Visibility)
    h.check("%s: nothing new to undo, the eyes as they were" % what, now == state["before"], (now, state["before"]))


def end(x):
    return r.face_at_x(solid(), x)


def words(widget):
    return " ".join(c.text() for c in widget.findChildren(QtWidgets.QLabel) if c.isVisible())


def setup():
    import Part

    from fission180 import bodies, lattice, mesh

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Light")
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = "Block"
    inner = doc.addObject("Part::Feature", "Solid")
    inner.Shape = Part.makeBox(*SIZE)
    inner.Visibility = False
    body.BaseFeature = inner
    doc.recompute()
    one = mesh.new_step(doc, lattice.KIND, body)
    one.CellSize, one.Solidity, one.Skin, one.Refinement = 8, 30, 1.5, "Low"
    doc.recompute()
    bodies.sync_consumed(doc)
    doc.clearUndos()
    state.update(doc=doc.Name, step=one.Name, body=body.Name)
    state["before"] = (doc.UndoCount, body.ViewObject.Visibility, one.ViewObject.Visibility)
    h.fit()
    h.check("DESIGN draws the lattice", picture() == (False, True), picture())


# -- A ------------------------------------------------------------------------------------------
def a_enter():
    s.workspace("Simulation")


a_enter.done = lambda: s.new_study_dialog() is not None and picture() == (True, False)
a_enter.done_what = "New Study is open and the solid is drawn"


def a_study():
    untouched("A")
    s.click_widget(s.new_study_dialog().create_button)


a_study.done = lambda: s.active_study() is not None
a_study.done_what = "the study is there"


def a_check():
    found = s.sim().study_bodies(s.active_study())
    h.check("A: the study has the block", found == [solid()], found)
    h.check("A: still the solid", picture() == (True, False), picture())
    h.shot("A-solid")
    h.ribbon("Structural Constraints")


a_check.done = lambda: s.item_panel() is not None
a_check.done_what = "Structural Constraints is open"


# -- B ------------------------------------------------------------------------------------------
def b_hold():
    state["held"] = end(0.0)
    view = Gui.activeDocument().activeView()
    view.viewIsometric()
    h.fit()
    visible = s.visible_face(solid(), ["Face%d" % n for n in range(1, 7)])
    h.check("B: a face can be aimed at", bool(visible), visible)
    top = [n for n in range(1, 7) if solid().Shape.Faces[n - 1].CenterOfMass.z > 12 - 1e-6][0]
    state["held"] = "Face%d" % top
    s.click_face(solid(), state["held"])
    s.ok()


b_hold.done = lambda: len(s.items("constraint")) == 1
b_hold.done_what = "the constraint is there"


def b_load():
    item = s.items("constraint")[0]
    picks = s.sim()._picks(item.References)
    h.check("B: it holds the face of the block", picks == [(solid(), state["held"])], picks)
    h.ribbon("Structural Loads")


b_load.done = lambda: s.item_panel() is not None
b_load.done_what = "Structural Loads is open"


def b_push():
    s.click_face(solid(), end(30.0))
    s.type_in("Fission180Sim_magnitude", "100")
    s.ok()


b_push.done = lambda: len(s.items("load")) == 1
b_push.done_what = "the load is there"


# -- C ------------------------------------------------------------------------------------------
def c_off():
    h.check("C: a row for the block", s.browser_row("Block") is not None, s.browser_labels())
    ti.click_eye("Block")


c_off.done = lambda: picture() == (False, False)
c_off.done_what = "nothing is drawn"


def c_on():
    h.check("C: the lattice's eye is off", not step().ViewObject.Visibility)
    ti.click_eye("Block")


c_on.done = lambda: picture() == (True, False)
c_on.done_what = "the solid is drawn again"


# -- D ------------------------------------------------------------------------------------------
def d_solve():
    h.ribbon("Solve")


d_solve.done = lambda: s.solve_dialog() is not None
d_solve.done_what = "Solve is open"


def d_go():
    text = " ".join(row[1] for row in s.sim().precheck(s.active_study()))
    h.check("D: the pre-check says how far it goes", "softer solid" in text, text)
    h.shot("D-solve")
    s.click_widget(s.solve_dialog().go)


d_go.done = lambda: not s.solving() and s.current_tab() == "sim_results" and r.legend() is not None
d_go.done_what = "the results show"
d_go.timeout_s = 240


def d_check():
    text = words(r.legend())
    h.check("D: not of the lattice itself", "Not of the lattice" in text, text)
    h.check("D: neither is drawn", picture() == (False, False), picture())
    session = r.session()
    h.check("D: the results of the block are", session.shown_bodies is None and session.element_count() > 1000,
            (session.shown_bodies, session.element_count()))
    ends = r.colours_where(lambda x, y, z: x > 30 - 1e-6)
    h.check("D: its colours", len(ends) > 20, len(ends))
    status = s.status_dialog()
    if status is not None:
        s.click_widget(status.close_button)


d_check.done = lambda: s.status_dialog() is None or not s.status_dialog().isVisible()
d_check.done_what = "Job Status is closed"


def d_eye():
    h.shot("D-results")
    ti.click_eye("Block")


d_eye.done = lambda: r.session().shown_bodies == []
d_eye.done_what = "its eye off: no results of it"


def d_eye_again():
    ti.click_eye("Block")


d_eye_again.done = lambda: r.session().shown_bodies is None
d_eye_again.done_what = "its eye on: its results again"


def d_slice():
    h.ribbon("Slice Plane")


d_slice.done = lambda: r.session().slice is not None and r.session().display.clipped()
d_slice.done_what = "the part is cut"


def d_flip():
    s.click_widget(s.panel_field("Fission180SimSliceFlip", QtWidgets.QCheckBox))


d_flip.done = lambda: r.session().slice["flip"] is True
d_flip.done_what = "the other half is kept: the cut looks at us"


def d_inside():
    """The cut face: the lattice's inside in grey (no value), the skin round it in its colour."""
    h.shot("D-slice")
    values = r.session().data.values("safety")
    points = r.session().data.points
    deep = [k for k in range(len(points)) if all(1.6 < points[k][i] < SIZE[i] - 1.6 for i in range(3))]
    h.check("D: no safety factor inside", deep and all(values[k] != values[k] for k in deep), len(deep))
    s.ok()


d_inside.done = lambda: s.task_panel() is None
d_inside.done_what = "Slice Plane is closed"


def d_finish():
    h.ribbon("Finish Results")


d_finish.done = lambda: s.current_tab() == "sim_setup" and picture() == (True, False)
d_finish.done_what = "SETUP again, with the solid"


# -- E ------------------------------------------------------------------------------------------
def e_leave():
    s.workspace("Design")


e_leave.done = lambda: picture() == (False, True)
e_leave.done_what = "the lattice is drawn again"


def e_check():
    h.check("E: the eyes as they were", (solid().ViewObject.Visibility, step().ViewObject.Visibility)
            == state["before"][1:], state["before"])
    h.shot("E-design")


# -- F ------------------------------------------------------------------------------------------
WHY = "thinner than a tenth of a cell"


def f_thin():
    step().Skin = 0.5
    design().recompute()
    s.workspace("Simulation")


f_thin.done = lambda: s.current_tab() == "sim_setup" and picture() == (False, True)
f_thin.done_what = "SIMULATION, with the lattice"


def f_mesh():
    tell, heard = commands.tell, []
    commands.tell = lambda text: (heard.append(text), tell(text))
    try:
        s.menu_item("SOLVE", "Generate Mesh")
    finally:
        commands.tell = tell
    h.check("F: Generate Mesh says why not", WHY in " ".join(heard), heard)


def f_materials():
    h.ribbon("Study Materials")


def materials():
    """Study Materials while it is open, or None."""
    p = simulation_dialogs.MaterialsPanel.last
    return p if p is not None and not p._closed else None


f_materials.done = lambda: materials() is not None
f_materials.done_what = "Study Materials is open"


def f_check():
    text = materials().message.text()
    h.check("F: Study Materials says why not", WHY in text, text)
    h.shot("F-materials")
    h.task_button("Cancel")


f_check.done = lambda: materials() is None
f_check.done_what = "closed"


h.run(
    "sim_lattice",
    [setup, a_enter, a_study, a_check, b_hold, b_load, b_push, c_off, c_on, d_solve, d_go, d_check, d_eye,
     d_eye_again, d_slice, d_flip, d_inside, d_finish, e_leave, e_check, f_thin, f_mesh, f_materials, f_check],
    paced_by="state",
)
