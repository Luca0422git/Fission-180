# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align a component that sits in a moved and turned subassembly, real input (bug hunt
2026-12-18: the movement was worked out in the design but applied inside the parent
component, so the component went the wrong way and missed the To face).

Built by script (the subject is Align): a Table component (60 x 40 x 10 from the origin)
and a Robot component placed at x 100, turned 90 degrees about Z, holding a Gripper
component with a 10 x 20 x 5 block: in the design the block is x 80..100, y 0..10, z 0..5
(the same place as modify_align's block).

  A  MODIFY > Align, Objects: Components; From: the block's top face; To: the table's top
     face: the Gripper lies upside down centred on the table (x 20..40, y 15..25, z 10..15),
     as modify_align's block does; the Robot stays where it is.
  B  OK: one Align step; the Gripper is still in the Robot. Undo: back (x 80..100, z 0..5);
     Redo: on the table again.
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import direct_steps as d
from Fission180Tests.gui import harness as h

V = App.Vector
state = {}


def box():
    from fission180 import bodies

    return bodies.global_shape(state["block"]).BoundBox


def at(bb, xmin, xmax, ymin, ymax, zmin, zmax):
    want = (xmin, xmax, ymin, ymax, zmin, zmax)
    got = (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)
    return all(abs(w - g) < 1e-6 for w, g in zip(want, got))


def aligns():
    return [o for o in d.doc().Objects if getattr(o, "Fission180Type", "") == "Align"]


def new_design():
    from fission180 import components

    s.new_design("AlignNested")()
    doc = App.ActiveDocument
    table = components.new_component(doc, "Table")
    tb = components.new_body_in(doc, table, "Body1")
    top = tb.newObject("PartDesign::AdditiveBox", "TableBox")
    top.Length, top.Width, top.Height = 60.0, 40.0, 10.0
    tb.Tip = top
    robot = components.new_component(doc, "Robot")
    robot.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    gripper = components.new_component(doc, "Gripper", robot)
    gb = components.new_body_in(doc, gripper, "Body1")
    block = gb.newObject("PartDesign::AdditiveBox", "GripperBox")
    block.Length, block.Width, block.Height = 10.0, 20.0, 5.0
    gb.Tip = block
    doc.recompute()
    state.update(robot=robot, gripper=gripper, block=gb, robot_at=App.Placement(robot.Placement))
    h.check("the Gripper is in the Robot", components.container_of(gripper) is robot)
    h.check("the block at x 80..100, y 0..10", at(box(), 80, 100, 0, 10, 0, 5), box())
    h.click_empty()
    h.fit()


# -- A ------------------------------------------------------------------------------------------
def a_start():
    d.ribbon_menu("MODIFY", "Align")


def a_components():
    p = d.panel()
    if h.check("Align dialog", p is not None and p.title == "Align", p):
        d.choose("objects", "Components")


def a_from():
    p = d.panel()
    h.check("Objects: Components", p.objects.currentData() == "components")
    h.click(V(95, 3, 5))


def a_to():
    p = d.panel()
    h.check("From taken", p is not None and p.options["from_pick"] and p.active == "to")
    h.check("the Gripper moves", p.moving is state["gripper"], p.moving)
    h.click(V(10, 30, 10))


def a_preview():
    bb = box()
    h.check("A the Gripper upside down on the table, centred", at(bb, 20, 40, 15, 25, 10, 15), bb)
    h.check("A the Robot stays", state["robot"].Placement.isSame(state["robot_at"], 1e-9))
    h.shot("A-preview")


# -- B ------------------------------------------------------------------------------------------
def b_ok():
    h.task_button("OK")


def b_done():
    from fission180 import components

    h.check("dialog closed", d.panel() is None)
    h.check("B one Align step", len(aligns()) == 1, aligns())
    h.check("B kept on the table", at(box(), 20, 40, 15, 25, 10, 15), box())
    h.check("B still in the Robot", components.container_of(state["gripper"]) is state["robot"])
    s.undo()


def b_undone():
    h.check("B Undo: back", at(box(), 80, 100, 0, 10, 0, 5), box())
    s.redo()


def b_redone():
    h.check("B Redo: on the table again", at(box(), 20, 40, 15, 25, 10, 15), box())
    h.check("no pop-ups", not h.popups(), h.popups())


h.run(
    "modify_align_nested",
    [new_design, a_start, a_components, a_from, a_to, a_preview]
    + [b_ok, b_done, b_undone, b_redone],
    paced_by="state",
)
