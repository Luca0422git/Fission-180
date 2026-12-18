# SPDX-License-Identifier: LGPL-2.1-or-later
"""A three-level assembly used end to end (bug hunt round 7, 2026-12-18): a sub-sub-assembly.
Setup through the modules; everything tested with real input.

"Robot" holds "Arm", which holds "Gripper" (a 10 x 10 x 10 block at x 0..10, y 0..10); the Arm
also holds "Link" (a 30 x 10 x 5 block at x 20..50); "Base" (a 40 x 40 x 5 plate at x 60..100,
y 0..40) at the root.

  A  the ring of the Gripper's row (level 3): the Gripper is active; F, an edge of its top, OK:
     the round is in the Gripper's body (the Link and the Base unchanged)
  B  J, the Gripper's top, the Base's top centre: the Gripper (level 3) lands on the Base (its
     top face, 9 deep after the round, centred on the Base's: y 20.5), the
     Arm's Link and the Robot stay; Revolute; OK
  C  ASSEMBLE > Drive Joints, the joint's row, 90, OK: the Gripper turns, the rest stays
  R  ASSEMBLE > Capture Position (the drive moved the Gripper: Rigid Group would ask first);
     ASSEMBLE > Rigid Group, a click on the Link (level 3) and on the Base (the root), OK: one
     rigid group of the two
  D  the Robot's row, Ctrl+C, Ctrl+V, Y 100, OK: "Robot:2" with its Arm, Gripper and Link
  E  File > New Drawing, Full Assembly, Top view; TABLES > Table: the parts list counts each
     part of the nested copies: Gripper 2, Link 2, Base 1
  F  (also after reopening: the rigid group) with the Table dialog still open, save and close the design: the dialog goes with it, no
     warning (it was "finished" and recomputed the closed design: "Cannot access attribute
     'Label' of deleted object"); reopen: the joint, the round and the copy are there
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import replay_f_steps as rf
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
ROUND = 10.0 * (1.0 - math.pi / 4.0)  # a radius 1 round along a 10 mm edge


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("AssemblyThreeLevels")
    robot = k.new_component("Robot")
    arm = k.new_component("Arm", parent=robot)
    gripper = k.new_component("Gripper", parent=arm)
    k.add_box(gripper, (0, 0, 10, 10), 10)
    link = k.new_component("Link", parent=arm)
    k.add_box(link, (20, 0, 50, 10), 5)
    base = k.new_component("Base")
    k.add_box(base, (60, 0, 100, 40), 5)
    k.settle_design()


def vol(label):
    return sum(k.volume(x) for x in k.bodies_of(label))


# -- A ------------------------------------------------------------------------------------
def a_check():
    h.check("A the Gripper (level 3) is active", k.active_label() == "Gripper", k.active_label())
    h.fit()
    h.press("f")


def a_edge():
    h.click_edge(V(5, 0, 10))  # the Gripper's top front edge


def a_ok():
    p = b.blend_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


a_ok.done = lambda: b.blend_panel() is None
a_ok.done_what = "the Fillet dialog closed"


def a_made():
    h.check("A the round is on the Gripper", k.close(vol("Gripper"), 1000.0 - ROUND, 1e-3), vol("Gripper"))
    h.check("A the Link unchanged", k.close(vol("Link"), 1500.0, 1e-6), vol("Link"))
    h.check("A the Base unchanged", k.close(vol("Base"), 8000.0, 1e-6), vol("Base"))
    state["link_box"] = k.box(k.part("Link"))


# -- B ------------------------------------------------------------------------------------
def b_j():
    j.press_j()


def b_gripper():
    h.click(V(5, 6, 10))  # the Gripper's top, near its centre


def b_base():
    h.click(V(80, 20, 5))  # the Base's top centre


def b_landed():
    h.wait_for(lambda: abs(k.box(k.part("Gripper"))[2] - 5.0) < 1e-3, "the Gripper on the Base")
    g = k.box(k.part("Gripper"))
    h.check("B the Gripper (level 3) lands on the Base, centred on its top face's centre: (80, 20.5)",
            abs((g[0] + g[3]) / 2 - 80) < 1e-3 and abs((g[1] + g[4]) / 2 - 20.5) < 1e-3 and abs(g[2] - 5) < 1e-3, g)
    h.check("B the Link stayed", all(abs(a - b_) < 1e-6 for a, b_ in zip(k.box(k.part("Link")), state["link_box"])),
            k.box(k.part("Link")))
    p = j.joint_panel()
    if p is not None:
        j.choose_type(p, "Revolute")


def b_ok():
    j.ok()


def b_made():
    js = j.joint_list()
    h.check("B one joint", len(js) == 1, [x.Label for x in js])
    if js:
        state["joint"] = js[0].Label
        h.check("B ...on the Gripper", j.joints_module().part1(js[0]) is k.part("Gripper"),
                getattr(j.joints_module().part1(js[0]), "Label", None))
    state["gripper_box"] = k.box(k.part("Gripper"))


# -- C ------------------------------------------------------------------------------------
def c_drive():
    h.fit()
    j.menu("Drive Joints")


def c_row():
    t.click_row(state.get("joint", "Revolute 1"))


def c_type():
    p = j.panel()
    h.check("C Drive Joints took the joint", p is not None and p.joint is not None)
    from Fission180Tests.gui import bodies_steps as bs

    bs.type_value(p.angle.widget, "90")


def c_ok():
    j.ok()


def c_driven():
    js = j.joint_list()
    angle = j.joint_value(js[0])[0] if js else None
    h.check("C the joint is at 90", angle is not None and abs(abs(angle) - 90) < 1e-6, angle)
    h.check("C the Link stayed", all(abs(a - b_) < 1e-6 for a, b_ in zip(k.box(k.part("Link")), state["link_box"])))
    k.box_is("C the Base stayed", k.part("Base"), [60, 0, 0, 100, 40, 5])
    state["driven_box"] = k.box(k.part("Gripper"))


# -- R ------------------------------------------------------------------------------------
def r_capture():
    h.fit()
    j.menu("Capture Position")


def r_command():
    h.fit()
    j.menu("Rigid Group")


def r_link():
    p = j.panel()
    h.check("R Rigid Group dialog open", p is not None and p.title == "Rigid Group", p and p.title)
    h.click(V(40, 5, 5))  # the Link's top


def r_base():
    h.click(V(95, 35, 5))  # the Base's top, away from the Gripper


def r_members():
    p = j.panel()
    got = [m.Label for m in (p.members if p is not None else [])]
    h.check("R the Link (level 3) and the Base taken", got == ["Link", "Base"], got)
    j.ok()


def r_done():
    groups = j.joints_module().rigid_groups(App.ActiveDocument)
    h.check("R one rigid group", len(groups) == 1, groups)


# -- D ------------------------------------------------------------------------------------
def d_select():
    h.click_empty()
    t.click_row("Robot")


def d_copy():
    t.ctrl("c")


def d_paste():
    t.ctrl("v")


d_paste.done = lambda: c.component_panel() is not None
d_paste.done_what = "Move/Copy opened on the paste"


def d_along():
    p = c.component_panel()
    c.type_value(p, "dy", "100")


def d_ok():
    p = c.component_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


d_ok.done = lambda: c.panel() is None
d_ok.done_what = "Move/Copy closed"


def d_made():
    copy = k.part("Robot:2")
    h.check("D a copy Robot:2", copy is not None, k.labels())


# -- E ------------------------------------------------------------------------------------
def e_table():
    h.ribbon("Table")


def e_move():
    p = d.panel_of("TablePanel")
    if h.check("E the Table dialog", p is not None, d.panel()):
        d.move_to(295, 115)


def e_place():
    d.click_at(290, 120)


def e_rows():
    from fission180 import drawing

    h.wait_for(lambda: drawing.parts_list_of(d.page()) is not None, "the parts list")
    rows = [(r["PartNumber"], r["Qty"]) for r in drawing.table_rows(drawing.parts_list_of(d.page()))]
    print("[Fission 180] three levels: parts list %s" % rows, flush=True)
    got = {name: qty for name, qty in rows}
    for name, want in (("Gripper", 2), ("Link", 2), ("Base", 1)):
        h.check("E the parts list counts %s %d" % (name, want), str(got.get(name)) == str(want), rows)


# -- F ------------------------------------------------------------------------------------
def f_reopen():
    d.workspace("Design")
    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(), "three_levels.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute()


def f_check():
    import FreeCADGui

    h.check("F no dialog left from the closed design", FreeCADGui.Control.activeDialog() is False
            or not FreeCADGui.Control.activeDialog(), FreeCADGui.Control.activeDialog())
    h.check("F the joint", len(j.joint_list()) == 1, j.joint_list())
    h.check("F the rigid group", len(j.joints_module().rigid_groups(App.ActiveDocument)) == 1)
    h.check("F the round", k.close(vol("Gripper"), 1000.0 - ROUND, 1e-3), vol("Gripper"))
    h.check("F the copy", k.part("Robot:2") is not None, k.labels())
    g = k.box(k.part("Gripper"))
    h.check("F the Gripper where it was driven",
            all(abs(a - b_) < 1e-3 for a, b_ in zip(g, state["driven_box"])), (g, state["driven_box"]))


h.run(
    "assembly_three_levels",
    [new_design, rf.activate("Gripper"), a_check, a_edge, a_ok, a_made, rf.activate(""),
     b_j, b_gripper, b_base, b_landed, b_ok, b_made,
     c_drive, c_row, c_type, c_ok, c_driven,
     r_capture, r_command, r_link, r_base, r_members, r_done,
     d_select, d_copy, d_paste, d_along, d_ok, d_made]
    + d.drawing_steps("asm", base_at=(150.0, 180.0), scale="1:2", orientation="Top")
    + [e_table, e_move, e_place, e_rows, f_reopen, f_check],
    paced_by="state",
)
