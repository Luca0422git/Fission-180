# SPDX-License-Identifier: LGPL-2.1-or-later
"""A joint's limits follow a parameter, as in Fusion (Autodesk help, "Joint Motion Limits":
each change to joint limits has a parameter associated with it). Before, the limits took the
parameter's value once (parity/parameters.md). Only real input; the parameters are made by
script.

The plate (0..40 x 0..30 x 10) and the block (50..70 x 0..10 x 20); user parameters Stop = 60
deg and Home = 30 deg.

  L1 J: the block's top onto the plate's top, Revolute; Motion tab: Maximum typed `Stop`,
     Rest `Home`: the dialog lists both; OK: the block goes to its rest, 30.
  L2 Drive Joints: 55 (inside the limit). Change Parameters, Stop 40: the block, now outside,
     goes to the nearest limit, 40 (Guess: Fusion keeps a joint inside its limits); no
     pending move. Ctrl+Z: the limit 60 again; Ctrl+Y: 40.
  L3 Home 10: the Rest follows (10).
  L4 The joint double-clicked in the timeline: Maximum shows 40 and the dialog lists
     "Maximum = Stop"; 50 typed: a number from now on; OK; Stop 20: the limit stays 50.
  L5 Saved, closed, opened: Home 15: the Rest follows (15).
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import params_steps as ps
from Fission180Tests.gui import timeline_input as t

state = {}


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


def lim():
    return jm().limits(joint())["angle"]


def setup_parameters():
    from fission180 import parameters

    parameters.add_user(doc(), "Stop", "deg", "60")
    parameters.add_user(doc(), "Home", "deg", "30")
    doc().recompute()
    doc().clearUndos()


# -- L1 ----------------------------------------------------------------------------------------------
def l1_type():
    p = j.panel()
    if not h.check("Joint dialog open with both picks", p is not None and p.picks.get("comp2") is not None):
        return
    j.click_tab(p, "Motion")
    j.choose_type(p, "Revolute")


def l1_max():
    p = j.panel()
    rows = p.angle_limits.rows
    s.toggle(rows["max"][0])
    s.type_value(rows["max"][1].widget, "Stop")


def l1_rest():
    p = j.panel()
    rows = p.angle_limits.rows
    h.check("Maximum shows Stop's 60", abs(rows["max"][1].value() - 60) < 1e-6, rows["max"][1].value())
    s.toggle(rows["rest"][0])
    s.type_value(rows["rest"][1].widget, "Home")


def l1_typed():
    p = j.panel()
    text = p.angle_limits.formula_label.text()
    h.check("the dialog lists Maximum = Stop", "Maximum = Stop" in text, text)
    h.check("and Rest = Home", "Rest = Home" in text, text)
    h.check("no warning", not p.message.text(), p.message.text())
    j.ok()


def l1_done():
    j.no_dialog("Joint OK")
    h.check("limits stored: max 60, rest 30", lim()["max"] == 60 and lim()["rest"] == 30, lim())
    h.check(
        "the joint keeps both formulas",
        jm().limit_formulas(joint())["angle"] == {"max": "Stop", "rest": "Home"},
        jm().limit_formulas(joint()),
    )
    h.check("OK put the block at its rest, 30", abs(angle_now() - 30) < 1e-4, angle_now())


# -- L2 ----------------------------------------------------------------------------------------------
def l2_drive():
    j.browser_menu(joint().Label, "Drive Joints")


def l2_type():
    p = j.panel()
    if h.check("Drive Joints open", p is not None and getattr(p, "angle", None) is not None, p):
        s.type_value(p.angle.widget, "55")


def l2_driven():
    h.check("driven to 55", abs(angle_now() - 55) < 1e-4, angle_now())
    j.ok()


def l2_capture():
    # Fusion: a drive is a pending move; Capture Position keeps it (ASSEMBLE menu)
    j.no_dialog("Drive OK")
    j.menu("Capture Position")


def l2_followed():
    h.check("Stop 40: the limit follows", abs(lim()["max"] - 40) < 1e-6, lim())
    h.check("the block, outside, goes to the nearest limit, 40", abs(angle_now() - 40) < 1e-4, angle_now())
    h.check("no pending move", not jm().positions_dirty(doc()))
    h.check("the joint is satisfied", jm().satisfied(joint()))
    s.undo()


def l2_undone():
    h.check("Ctrl+Z: the limit 60 again", abs(lim()["max"] - 60) < 1e-6, lim())
    s.redo()


def l2_redone():
    h.check("Ctrl+Y: 40", abs(lim()["max"] - 40) < 1e-6, lim())
    h.check("inside it", angle_now() <= 40 + 1e-4, angle_now())


# -- L3 ----------------------------------------------------------------------------------------------
def l3_rest():
    h.check("Home 10: the Rest follows", abs(lim()["rest"] - 10) < 1e-6, lim())


# -- L4 ----------------------------------------------------------------------------------------------
def l4_edit():
    h.fit()
    t.double_click(joint().Label)


def l4_dialog():
    p = j.panel()
    if not h.check("Edit Joint dialog", p is not None and p.editing, p):
        return
    j.click_tab(p, "Motion")
    rows = p.angle_limits.rows
    h.check("Maximum shows 40", abs(rows["max"][1].value() - 40) < 1e-6, rows["max"][1].value())
    text = p.angle_limits.formula_label.text()
    h.check("the dialog lists Maximum = Stop", "Maximum = Stop" in text, text)
    s.type_value(rows["max"][1].widget, "50")


def l4_plain():
    p = j.panel()
    text = p.angle_limits.formula_label.text()
    h.check("Maximum is a number now", "Maximum" not in text and "Rest = Home" in text, text)
    j.ok()


def l4_done():
    j.no_dialog("Edit OK")
    h.check("the joint keeps only Rest = Home", jm().limit_formulas(joint())["angle"] == {"rest": "Home"},
            jm().limit_formulas(joint()))


def l4_stop20():
    h.check("Stop 20: the limit stays 50", abs(lim()["max"] - 50) < 1e-6, lim())


# -- L5 ----------------------------------------------------------------------------------------------
def l5_save_close():
    state["path"] = os.path.join(tempfile.mkdtemp(), "joints_limits_parameter.FCStd")
    doc().saveAs(state["path"])
    App.closeDocument(doc().Name)


def l5_open():
    App.openDocument(state["path"])
    h.fit()


def l5_reopened():
    h.check("reopened: Rest = Home kept", jm().limit_formulas(joint())["angle"] == {"rest": "Home"},
            jm().limit_formulas(joint()))


def l5_rest():
    h.check("Home 15: the Rest follows", abs(lim()["rest"] - 15) < 1e-6, lim())


steps = [s.new_design("JointsLimitsParameter")] + j.two_boxes()
steps += [setup_parameters]
steps += j.pick_pair("l1") + [l1_type, l1_max, l1_rest, l1_typed, l1_done]
steps += [l2_drive, l2_type, l2_driven, l2_capture]
steps += ps.change("stop40", ("Stop", "40")) + [l2_followed, l2_undone, l2_redone]
steps += ps.change("home10", ("Home", "10")) + [l3_rest]
steps += [l4_edit, l4_dialog, l4_plain, l4_done]
steps += ps.change("stop20", ("Stop", "20")) + [l4_stop20]
steps += [l5_save_close, l5_open, l5_reopened]
steps += ps.change("home15", ("Home", "15")) + [l5_rest]

h.run("joints_limits_parameter", steps, paced_by="state")
