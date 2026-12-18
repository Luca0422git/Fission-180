# SPDX-License-Identifier: LGPL-2.1-or-later
"""Motion Link with its ratio typed as a parameter, and a Motion Study saved as a video (bug
hunt, joints round 2, 2026-12-18). Only real input; the parameter is made by script.

The pinion and its rack of joints2_motion (gui/rack_pinion_steps.py); user parameter Lead =
62.832 mm (one turn of the 10 mm pinion).

  M1 ASSEMBLE > Motion Link: Revolute 1's row, Slider 1's row; Joint 2's Distance typed
     `Lead`: the dialog lists "Joint 2 = Lead"; OK.
  M2 Drive Joints on the Revolute: 90 slides the rack Lead / 4 (15.71 mm); OK.
  M3 Change Parameters, Lead 40: nothing moves; Drive Joints to 180: the rack goes 10 mm more
     (a quarter turn of the new lead, from where it stood: Guess, as an edit of the link
     keeps the joints where they stand); Cancel. Ctrl+Z: Lead 62.832 again.
  M4 Saved, closed, opened: the link keeps "Lead"; Lead 20, Drive Joints to 180: 5 mm more.
  M5 ASSEMBLE > Motion Study: Revolute 1's row, a point at step 100 = 180; Save Video...
     (the file chosen): an MP4 is written, one frame per 1/24 s of one play (Fusion renders
     motion studies to video); the parts stand where the playhead says; OK.
"""

import math
import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import params_steps as ps
from Fission180Tests.gui import rack_pinion_steps as rp
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui.rack_pinion_steps import angle_now, doc, jm, rack_x, revolute

state = rp.state
LEAD = 2 * math.pi * 10.0
TOL = 0.01


def link():
    found = jm().motion_links(doc())
    return found[0] if found else None


def moved():
    return (rack_x() - state["rack_x"]) * state.get("sign", 1.0)


def setup_parameter():
    from fission180 import parameters

    parameters.add_user(doc(), "Lead", "mm", "%.4f" % LEAD)
    doc().recompute()
    doc().clearUndos()


# -- M1 ----------------------------------------------------------------------------------------------
def m1_menu():
    h.fit()
    j.menu("Motion Link")


def m1_first():
    p = j.panel()
    h.check("Motion Link open", p is not None and p.title == "Motion Link", p and p.title)
    t.click_row("Revolute 1")


def m1_second():
    t.click_row("Slider 1")


def m1_value():
    p = j.panel()
    h.check("both joints taken", [x.Label for x in p.picked] == ["Revolute 1", "Slider 1"])
    s.type_value(p.rows[1]["field"].widget, "Lead")


def m1_typed():
    p = j.panel()
    h.check("Joint 2 shows Lead's 62.83", abs(p.rows[1]["field"].value() - LEAD) < 0.01,
            p.rows[1]["field"].value())
    h.check("the dialog lists Joint 2 = Lead", "Joint 2 = Lead" in p.formulas.text(), p.formulas.text())
    j.ok()


def m1_made():
    j.no_dialog("Motion Link OK")
    h.check("Motion Link 1 made", link() is not None)
    h.check("it keeps Joint 2 = Lead", jm().link_formulas(link()) == {"value2": "Lead"},
            link() and jm().link_formulas(link()))


# -- M2 ----------------------------------------------------------------------------------------------
def drive_to(tag, value):
    def open_drive():
        j.browser_menu("Revolute 1", "Drive Joints")

    def typed():
        p = j.panel()
        if h.check("%s: Drive Joints on Revolute 1" % tag, p is not None and p.joint is revolute()):
            s.type_value(p.angle.widget, "%g" % value)

    open_drive.__name__ = "%s_drive" % tag
    typed.__name__ = "%s_type" % tag
    return [open_drive, typed]


def m2_turned():
    raw = rack_x() - state["rack_x"]
    state["sign"] = 1.0 if raw > 0 else -1.0
    h.check("90 slides the rack Lead / 4", abs(moved() - LEAD / 4) < TOL, moved())
    j.ok()


# -- M3 ----------------------------------------------------------------------------------------------
def m3_still():
    j.no_dialog("Drive OK")
    h.check("Lead 40: nothing moved", abs(moved() - LEAD / 4) < TOL, moved())
    h.check("still at 90", abs(angle_now() - 90) < 1e-4, angle_now())


def m3_turned():
    h.check("to 180: a quarter of the new lead more (10 mm)", abs(moved() - (LEAD / 4 + 10)) < TOL,
            moved())
    j.cancel()


def m3_undo():
    j.no_dialog("Drive Cancel")
    s.undo()


def m3_undone():
    data = jm().link_data(link())
    h.check("Ctrl+Z: the link's value back at 62.83", abs(data["value2"] - LEAD) < 1e-3, data)


# -- M4 ----------------------------------------------------------------------------------------------
def m4_save_close():
    state["path"] = os.path.join(tempfile.mkdtemp(), "joints_motion_hunt.FCStd")
    doc().saveAs(state["path"])
    App.closeDocument(doc().Name)


def m4_open():
    App.openDocument(state["path"])
    h.fit()


def m4_reopened():
    h.check("reopened: the link keeps Joint 2 = Lead", jm().link_formulas(link()) == {"value2": "Lead"},
            link() and jm().link_formulas(link()))
    h.check("still at 90", abs(angle_now() - 90) < 1e-4, angle_now())
    state["at90"] = moved()


def m4_turned():
    h.check("Lead 20, to 180: 5 mm more", abs(moved() - (state["at90"] + 5)) < TOL, moved())
    j.ok()


# -- M5 ----------------------------------------------------------------------------------------------
def m5_menu():
    j.no_dialog("Drive OK")
    h.fit()
    j.menu("Motion Study")


def m5_pick():
    p = j.panel()
    h.check("Motion Study open", p is not None and p.title == "Motion Study", p and p.title)
    t.click_row("Revolute 1")


def m5_point():
    p = j.panel()
    p.step.setFocus()
    p.step.selectAll()
    QtTest.QTest.keyClicks(p.step, "100")
    QtTest.QTest.keyClick(p.step, QtCore.Qt.Key_Tab)
    s.type_value(p.value_field.widget, "270")
    QtTest.QTest.mouseClick(p.set_point, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()


def m5_save():
    from fission180 import joints_motion_ui

    p = j.panel()
    h.check("two points", p.table.rowCount() == 2, p.table.rowCount())
    state["video"] = os.path.join(h.OUT_DIR, "joints_motion_hunt_study.mp4")
    if os.path.exists(state["video"]):
        os.remove(state["video"])
    state["angle_before"] = angle_now()
    joints_motion_ui.SAVE_PICKER[0] = lambda start: state["video"]
    w = p.save_video
    h.pointer_to(w, w.rect().center())
    QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()


# Save Video starts writing the frames: the app is busy until it ends (the next step waits)
m5_save.while_busy = True


def m5_saved():
    from fission180 import joints_motion_ui

    p = j.panel()
    h.wait_for(lambda: p.video_job is not None and p.video_job.finished, "the video to be written",
               timeout_s=240)
    joints_motion_ui.SAVE_PICKER[0] = None
    h.check("the dialog says it was saved", p.video_note.text().startswith("Saved"), p.video_note.text())
    path = state["video"]
    ok = os.path.isfile(path) and os.path.getsize(path) > 1000
    h.check("an MP4 was written", ok, path)
    if ok:
        with open(path, "rb") as handle:
            head = handle.read(12)
        h.check("it is an MP4 (ftyp)", head[4:8] == b"ftyp", head)
    frames = getattr(p.video_job, "done", 0)
    h.check("one frame per 1/24 s of one play (4 s: 97 frames)", frames == 97, frames)
    h.check("the parts back where the playhead says (step 100: 270)",
            abs(angle_now() - state["angle_before"]) < 1e-4, (angle_now(), state["angle_before"]))
    j.ok()


m5_saved.while_busy = True  # (it waits for the writing to end)


def m5_done():
    j.no_dialog("Motion Study OK")
    h.check("Motion Study 1 kept", len(jm().motion_studies(doc())) == 1)


steps = rp.design_steps("JointsMotionHunt")
steps += [setup_parameter]
steps += [m1_menu, m1_first, m1_second, m1_value, m1_typed, m1_made]
steps += drive_to("m2", 90) + [m2_turned]
steps += ps.change("lead40", ("Lead", "40")) + [m3_still]
steps += drive_to("m3", 180) + [m3_turned, m3_undo, m3_undone]
steps += [m4_save_close, m4_open, m4_reopened]
steps += ps.change("lead20", ("Lead", "20"))
steps += drive_to("m4", 180) + [m4_turned]
steps += [m5_menu, m5_pick, m5_point, m5_save, m5_saved, m5_done]

h.run("joints_motion_hunt", steps, paced_by="state")
