# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints in a subassembly with its component active (bug hunt, 2026-12-18: the assembly
context of 0.1.0-beta.4.5.1 lists a step in the timeline of the component that was active
when it was made). Only real input; the components are made through New Component.

Plate = 0..40 x 0..30 x 10 becomes component "Base" (at the root), the block 50..70 x 0..10
x 20 component "Arm" inside Base.

  H1 Base activated with its ring. J: the block's top onto the plate's top, Revolute, OK:
     Arm moves, Base stays active, "Revolute 1" is in Base's timeline (Fusion: a joint is
     made in the active component).
  H0 Ctrl+Z takes the joint back (Arm back beside the plate), Ctrl+Y brings it, still in
     Base's timeline.
  H2 The design's ring: the root's timeline shows it too.
  H3 Revolute 1 double-clicked in the timeline: Angle 90 turns the block; OK; Ctrl+Z / Ctrl+Y.
  H4 Drive Joints from the joint's browser row: 45.
  H5 Saved, closed, opened: the joint is there, in Base's timeline, and drives.
  H6 Arm deleted from its browser row: the joint goes with it; Ctrl+Z brings both back.
  H7 Joint Origin with Base active: the prompt (Drive Joints moved Arm), Capture Position
     ("Position 1" in Base's timeline); a corner of the plate's top (top view): the joint
     origin is Base's (the clicked part's), in the timeline; Ctrl+Z / Ctrl+Y.
  H8 Motion Study: Revolute 1's row; a point at step 100 = 60; the playhead at 50: 15
     degrees; OK: the block back at -30, the study kept; Ctrl+Z takes the study.
"""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
DESIGN = "JointsHuntContext"
TURNED = [15, 5, 10, 25, 25, 30]  # the block's footprint turned 90 on the plate


def jm():
    return j.joints_module()


def doc():
    return App.ActiveDocument


def joint():
    found = j.joint_list()
    return found[0] if found else None


def angle_now():
    jt = joint()
    return jm().value(jt)[0] if jt is not None else None


def base():
    return cs.component("Base")


def arm():
    return cs.component("Arm")


def block_box():
    body = j.block()
    shape = body.Shape.copy()
    parent = body.getParentGeoFeatureGroup()
    if parent is not None:
        shape.Placement = parent.getGlobalPlacement().multiply(shape.Placement)
    return shape.BoundBox


# -- the components -----------------------------------------------------------------------------
def base_select():
    t.click_row(j.plate().Label)


def base_command():
    j.menu("New Component")


def base_name():
    p = cs.new_component_panel()
    h.check("From Bodies took the selected body", p is not None and p.from_bodies.isChecked())
    cs.type_name("Base")
    if p.activate.isChecked():
        cs.toggle(p.activate)


def base_ok():
    h.task_button("OK")


def arm_select():
    h.check("Base made", base() is not None, [c.Label for c in cs.components()])
    t.click_row(j.block().Label)


def arm_command():
    j.menu("New Component")


def arm_name():
    p = cs.new_component_panel()
    h.check("From Bodies took the block", p is not None and p.from_bodies.isChecked())
    cs.type_name("Arm")
    b.choose(p.parent_box, "Base")
    if p.activate.isChecked():
        cs.toggle(p.activate)


def arm_ok():
    h.task_button("OK")


def nested():
    h.check("Arm made", arm() is not None, [c.Label for c in cs.components()])
    h.check("Arm sits in Base", arm() is not None and arm().getParentGeoFeatureGroup() is base())
    state["base"] = App.Placement(base().Placement)


def activate_base():
    cs.click_radio("Base")


def base_active():
    h.check("Base is the active component", cs.active_label() == "Base", cs.active_label())


# -- H1 ----------------------------------------------------------------------------------------------
def h1_type():
    p = j.panel()
    if not h.check("Joint dialog open with both picks", p is not None and p.picks.get("comp2") is not None):
        return
    h.check(
        "component 1 is Arm, component 2 Base",
        p.picks["comp1"].part is arm() and p.picks["comp2"].part is base(),
        (p.picks["comp1"].part.Label, p.picks["comp2"].part.Label),
    )
    j.click_tab(p, "Motion")
    j.choose_type(p, "Revolute")


def h1_ok():
    j.ok()


def h1_done():
    j.no_dialog("Joint OK")
    jt = joint()
    h.check("Revolute 1 made", jt is not None and jt.Label == "Revolute 1", jt and jt.Label)
    h.check("Base stays the active component", cs.active_label() == "Base", cs.active_label())
    h.check("Base did not move", base().Placement.isSame(state["base"], 1e-9))
    j.box_is("the block landed on the plate", block_box(), j.ON_PLATE, 1e-4)
    h.check("the joint is satisfied", jt is not None and jm().satisfied(jt))
    titles = cs.timeline_titles()
    h.check("Revolute 1 is in Base's timeline", "Revolute 1" in titles, titles)


# -- H0 ----------------------------------------------------------------------------------------------
def h0_undo():
    state["landed"] = App.Placement(arm().Placement)
    s.undo()


def h0_undone():
    h.check("Ctrl+Z: no joint", not j.joint_list(), j.joint_list())
    j.box_is("Ctrl+Z: the block back beside the plate", block_box(), [50, 0, 0, 70, 10, 20], 1e-4)
    s.redo()


def h0_redone():
    jt = joint()
    h.check("Ctrl+Y: Revolute 1 back", jt is not None and jt.Label == "Revolute 1", jt and jt.Label)
    j.box_is("Ctrl+Y: the block on the plate", block_box(), j.ON_PLATE, 1e-4)
    titles = cs.timeline_titles()
    h.check("Ctrl+Y: in Base's timeline", "Revolute 1" in titles, titles)
    h.check("Base still active", cs.active_label() == "Base", cs.active_label())


# -- H2 ----------------------------------------------------------------------------------------------
def h2_root():
    cs.click_radio(doc().Label)


def h2_listed():
    h.check("the design is active", cs.active_label() in (None, "", doc().Label), cs.active_label())
    titles = cs.timeline_titles()
    h.check("the root's timeline shows Revolute 1", "Revolute 1" in titles, titles)


# -- H3 ----------------------------------------------------------------------------------------------
def h3_edit():
    h.fit()
    t.double_click("Revolute 1")


def h3_dialog():
    p = j.panel()
    if not h.check("Edit Joint dialog", p is not None and p.title == "Joint" and p.editing, p):
        return
    h.check("type shows Revolute", p.type_box.currentData() == "revolute", p.type_box.currentData())
    s.type_value(p.angle.widget, "90")


def h3_turned():
    j.box_is("Angle 90 turned the block", block_box(), TURNED, 1e-4)
    j.ok()


def h3_done():
    j.no_dialog("Edit OK")
    h.check("still one joint", len(j.joint_list()) == 1, j.joint_list())
    j.box_is("the block stays turned", block_box(), TURNED, 1e-4)
    s.undo()


def h3_undone():
    j.box_is("Ctrl+Z: the edit taken back", block_box(), j.ON_PLATE, 1e-4)
    s.redo()


def h3_redone():
    j.box_is("Ctrl+Y: turned again", block_box(), TURNED, 1e-4)
    h.check("the joint is satisfied", jm().satisfied(joint()))


# -- H4 ----------------------------------------------------------------------------------------------
def h4_drive():
    j.browser_menu("Revolute 1", "Drive Joints")


def h4_type():
    p = j.panel()
    if h.check("Drive Joints open", p is not None and getattr(p, "angle", None) is not None, p):
        s.type_value(p.angle.widget, "45")


def h4_driven():
    h.check("at 45", angle_now() is not None and abs(angle_now() - 45) < 1e-6, angle_now())
    h.check("Base stayed", base().Placement.isSame(state["base"], 1e-9))
    j.ok()


def h4_done():
    j.no_dialog("Drive OK")
    h.check("still at 45", abs(angle_now() - 45) < 1e-6, angle_now())


# -- H5 ----------------------------------------------------------------------------------------------
def h5_save_close():
    state["path"] = os.path.join(tempfile.mkdtemp(), "joints_hunt_context.FCStd")
    doc().saveAs(state["path"])
    App.closeDocument(doc().Name)


def h5_open():
    App.openDocument(state["path"])
    h.fit()


def h5_reopened():
    jt = joint()
    h.check("reopened: the joint is there", jt is not None and jt.Label == "Revolute 1")
    h.check("still at 45", angle_now() is not None and abs(angle_now() - 45) < 1e-4, angle_now())
    h.check("the joint is satisfied", jt is not None and jm().satisfied(jt))
    cs.click_radio("Base")


def h5_base_timeline():
    titles = cs.timeline_titles()
    h.check("reopened: Revolute 1 in Base's timeline", "Revolute 1" in titles, titles)
    j.browser_menu("Revolute 1", "Drive Joints")


def h5_drive():
    p = j.panel()
    if h.check("Drive Joints open", p is not None and getattr(p, "angle", None) is not None, p):
        s.type_value(p.angle.widget, "-30")


def h5_driven():
    h.check("reopened: drives to -30", angle_now() is not None and abs(angle_now() + 30) < 1e-6, angle_now())
    j.ok()


# -- H6 ----------------------------------------------------------------------------------------------
def h6_delete_arm():
    j.no_dialog("Drive OK")
    state["count"] = len(j.joint_list())
    t.row_menu("Arm", "Delete")


def h6_deleted():
    h.check("Arm deleted", arm() is None, [c.Label for c in cs.components()])
    h.check("its joint went with it", not j.joint_list(), j.joint_list())
    s.undo()


def h6_undone():
    h.check("Ctrl+Z: Arm back", arm() is not None)
    jt = joint()
    h.check("Ctrl+Z: the joint back", jt is not None and jt.Label == "Revolute 1", jt and jt.Label)
    h.check("the joint is satisfied", jt is not None and jm().satisfied(jt))
    h.check("at -30", angle_now() is not None and abs(angle_now() + 30) < 1e-4, angle_now())
    titles = cs.timeline_titles()
    h.check("Revolute 1 back in Base's timeline", "Revolute 1" in titles, titles)


# -- H7 ----------------------------------------------------------------------------------------------
def h7_command():
    h.check("Base active", cs.active_label() == "Base", cs.active_label())
    h.view().viewTop()
    h.fit(iso=False)
    j.menu("Joint Origin")


def h7_prompt():
    # Drive Joints moved Arm (H4, H5): Joint Origin first asks (Fusion's POSITION prompt)
    from fission180 import joints_ui

    box = joints_ui.prompt()
    if not h.check("the Capture Position prompt is shown", box is not None and box.isVisible()):
        return
    for button in box.buttons():
        if button.text() == "Capture Position":
            QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
            QtWidgets.QApplication.processEvents()
            return
    h.check("the prompt has Capture Position", False, [x.text() for x in box.buttons()])


def h7_hover():
    titles = cs.timeline_titles()
    h.check("Position 1 in Base's timeline", "Position 1" in titles, titles)
    p = j.panel()
    h.check("Joint Origin dialog open", p is not None and p.title == "Joint Origin", p and p.title)
    j.hover(V(1.5, 28.5, 10))  # the plate's top, near its corner (0, 30)


def h7_click():
    h.click(V(1.5, 28.5, 10))


def h7_taken():
    p = j.panel()
    h.check("a corner taken", p is not None and p.snap is not None and p.snap["kind"] == "vertex", p and p.snap)
    j.ok()


def h7_done():
    j.no_dialog("Joint Origin OK")
    origins = jm().joint_origins(doc())
    h.check("one joint origin", len(origins) == 1, origins)
    if origins:
        g = origins[0].getGlobalPlacement()
        h.check("on the plate's corner", (g.Base - V(0, 30, 10)).Length < 1e-6, g)
        from fission180 import components

        h.check(
            "it is Base's (the clicked part's component)",
            components.container_of(origins[0]) is base(),
            components.container_of(origins[0]),
        )
    titles = cs.timeline_titles()
    h.check("Joint Origin 1 in Base's timeline", "Joint Origin 1" in titles, titles)
    h.fit()
    s.undo()


def h7_undone():
    h.check("Ctrl+Z: no joint origin", not jm().joint_origins(doc()))
    s.redo()


def h7_redone():
    h.check("Ctrl+Y: the joint origin back", len(jm().joint_origins(doc())) == 1)
    h.check("the joint still satisfied", jm().satisfied(joint()))


# -- H8 ----------------------------------------------------------------------------------------------
def h8_menu():
    state["arm_before"] = App.Placement(arm().Placement)
    j.menu("Motion Study")


def h8_pick():
    p = j.panel()
    h.check("Motion Study open", p is not None and p.title == "Motion Study", p and p.title)
    t.click_row("Revolute 1")


def h8_point():
    p = j.panel()
    jt = joint()
    h.check("the joint is in the study", p.data["joints"] == [jt.Name], p.data["joints"])
    keys = p.data["keys"].get(jt.Name)
    h.check("a point at step 0 where it stands (-30)", keys and abs(keys[0][1] + 30) < 1e-4, keys)
    p.step.setFocus()
    p.step.selectAll()
    QtTest.QTest.keyClicks(p.step, "100")
    QtTest.QTest.keyClick(p.step, QtCore.Qt.Key_Tab)
    s.type_value(p.value_field.widget, "60")
    QtTest.QTest.mouseClick(p.set_point, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()


def h8_scrub():
    p = j.panel()
    h.check("two points", p.table.rowCount() == 2, p.table.rowCount())
    p.slider.setFocus()
    p.slider.setValue(50)
    QtWidgets.QApplication.processEvents()


def h8_half():
    h.check("step 50: at 15", angle_now() is not None and abs(angle_now() - 15) < 1e-4, angle_now())
    h.check("Base stayed", base().Placement.isSame(state["base"], 1e-9))
    h.check("the joint is satisfied", jm().satisfied(joint()))
    j.ok()


def h8_done():
    j.no_dialog("Motion Study OK")
    studies = jm().motion_studies(doc())
    h.check("Motion Study 1 kept", len(studies) == 1, studies)
    h.check("the block back at -30", abs(angle_now() + 30) < 1e-4, angle_now())
    h.check("Arm back where it stood", arm().Placement.isSame(state["arm_before"], 1e-7))
    s.undo()


def h8_undone():
    h.check("Ctrl+Z: no study", not jm().motion_studies(doc()))
    h.check("the joint still at -30", abs(angle_now() + 30) < 1e-4, angle_now())


steps = [s.new_design(DESIGN)] + j.two_boxes()
steps += [base_select, base_command, base_name, base_ok]
steps += [arm_select, arm_command, arm_name, arm_ok, nested]
steps += [activate_base, base_active]
steps += j.pick_pair("h1") + [h1_type, h1_ok, h1_done]
steps += [h0_undo, h0_undone, h0_redone]
steps += [h2_root, h2_listed]
steps += [h3_edit, h3_dialog, h3_turned, h3_done, h3_undone, h3_redone]
steps += [h4_drive, h4_type, h4_driven, h4_done]
steps += [h5_save_close, h5_open, h5_reopened, h5_base_timeline, h5_drive, h5_driven]
steps += [h6_delete_arm, h6_deleted, h6_undone]
steps += [h7_command, h7_prompt, h7_hover, h7_click, h7_taken, h7_done, h7_undone, h7_redone]
steps += [h8_menu, h8_pick, h8_point, h8_scrub, h8_half, h8_done, h8_undone]

h.run("joints_hunt_context", steps, paced_by="state")
