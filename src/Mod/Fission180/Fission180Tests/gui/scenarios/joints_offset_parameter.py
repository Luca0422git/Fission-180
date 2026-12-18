# SPDX-License-Identifier: LGPL-2.1-or-later
"""A joint's Offset and Angle follow a parameter, as in Fusion (bug hunt, 2026-12-18; before,
"Joint offsets ... take a parameter's value when it is typed and do not follow it
afterwards", parity/parameters.md). Only real input; the parameters are made by script.

The plate (0..40 x 0..30 x 10) and the block (50..70 x 0..10 x 20); user parameters Gap = 5 mm
and Turn = 90 deg.

  P1 J: the block's top onto the plate's top; Offset Z typed `Gap`, Angle `Turn`: the block
     5 above the plate, turned 90; the dialog lists both formulas. OK.
  P2 Change Parameters, Gap 8: the block goes 3 higher (no pending move: Joint Origin later
     does not ask to Capture Position); Turn 0: it turns back. Ctrl+Z: Turn 90 again, the
     block turned; Ctrl+Y.
  P3 The joint double-clicked in the timeline: the dialog shows Offset Z 8 and lists
     "Offset Z = Gap"; 2 typed in Offset Z: a number from now on (the list says only the
     Angle); OK; Gap 20: the block stays 2 above the plate.
  P4 Saved, closed, opened: Turn 45: the block turns to 45.
  P5 Joint Origin on a corner of the plate's top (top view), Offset Z typed `Gap` (20): 20
     above the corner, the dialog lists it; OK; Gap 25: the joint origin goes to 25 above.
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import params_steps as ps
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}


def jm():
    return j.joints_module()


def doc():
    return App.ActiveDocument


def joint():
    found = j.joint_list()
    return found[0] if found else None


def block_box():
    return j.block().Shape.BoundBox


def lifted(z, turned=True):
    """The block upside down on the plate's top centre, `z` above it, turned 90 or not."""
    if turned:
        return [15, 5, 10 + z, 25, 25, 30 + z]
    return [10, 10, 10 + z, 30, 20, 30 + z]


def setup_parameters():
    from fission180 import parameters

    parameters.add_user(doc(), "Gap", "mm", "5")
    parameters.add_user(doc(), "Turn", "deg", "90")
    doc().recompute()
    doc().clearUndos()


# -- P1 ----------------------------------------------------------------------------------------------
def p1_offset():
    p = j.panel()
    if not h.check("Joint dialog open with both picks", p is not None and p.picks.get("comp2") is not None):
        return
    j.box_is("the block landed on the plate", block_box(), j.ON_PLATE, 1e-4)
    s.type_value(p.offset_fields["z"].widget, "Gap")


def p1_angle():
    p = j.panel()
    j.box_is("Offset Z = Gap: 5 above the plate", block_box(), lifted(5, False), 1e-4)
    s.type_value(p.angle.widget, "Turn")


def p1_typed():
    p = j.panel()
    j.box_is("Angle = Turn: turned 90", block_box(), lifted(5), 1e-4)
    text = p.formulas.text()
    h.check("the dialog lists Offset Z = Gap", "Offset Z = Gap" in text, text)
    h.check("and Angle = Turn", "Angle = Turn" in text, text)
    j.ok()


def p1_done():
    j.no_dialog("Joint OK")
    jt = joint()
    h.check("one joint", jt is not None, j.joint_list())
    h.check(
        "the joint keeps both formulas",
        jt is not None and jm().offset_formulas(jt) == {"z": "Gap", "angle": "Turn"},
        jt and jm().offset_formulas(jt),
    )
    j.box_is("the block 5 above, turned", block_box(), lifted(5), 1e-4)


# -- P2 ----------------------------------------------------------------------------------------------
def p2_gap():
    j.box_is("Gap 8: the block 8 above the plate", block_box(), lifted(8), 1e-4)
    h.check("the joint is satisfied", jm().satisfied(joint()))
    # a parameter change is a change of the model, not a pending move (a later Joint or Joint
    # Origin must not ask to Capture Position)
    h.check("no pending move", not jm().positions_dirty(doc()))


def p2_turn():
    j.box_is("Turn 0: turned back", block_box(), lifted(8, False), 1e-4)
    s.undo()


def p2_undone():
    j.box_is("Ctrl+Z: Turn 90 again, turned", block_box(), lifted(8), 1e-4)
    s.redo()


def p2_redone():
    j.box_is("Ctrl+Y: turned back again", block_box(), lifted(8, False), 1e-4)


# -- P3 ----------------------------------------------------------------------------------------------
def p3_edit():
    h.fit()
    t.double_click(joint().Label)


def p3_dialog():
    p = j.panel()
    if not h.check("Edit Joint dialog", p is not None and p.editing, p):
        return
    h.check("Offset Z shows 8", abs(p.offset_fields["z"].value() - 8) < 1e-6, p.offset_fields["z"].value())
    h.check("the dialog lists Offset Z = Gap", "Offset Z = Gap" in p.formulas.text(), p.formulas.text())
    s.type_value(p.offset_fields["z"].widget, "2")


def p3_plain():
    p = j.panel()
    text = p.formulas.text()
    h.check("Offset Z is a number now", "Offset Z" not in text and "Angle = Turn" in text, text)
    j.box_is("2 above the plate", block_box(), lifted(2, False), 1e-4)
    j.ok()


def p3_done():
    j.no_dialog("Edit OK")
    h.check("the joint keeps only Angle = Turn", jm().offset_formulas(joint()) == {"angle": "Turn"},
            jm().offset_formulas(joint()))


def p3_gap20():
    j.box_is("Gap 20: the block stays 2 above", block_box(), lifted(2, False), 1e-4)


# -- P4 ----------------------------------------------------------------------------------------------
def p4_save_close():
    state["path"] = os.path.join(tempfile.mkdtemp(), "joints_offset_parameter.FCStd")
    doc().saveAs(state["path"])
    App.closeDocument(doc().Name)


def p4_open():
    App.openDocument(state["path"])
    h.fit()


def p4_reopened():
    j.box_is("reopened: where it was", block_box(), lifted(2, False), 1e-4)
    h.check("reopened: Angle = Turn kept", jm().offset_formulas(joint()) == {"angle": "Turn"},
            jm().offset_formulas(joint()))


def p4_turned():
    box = block_box()
    # turned 45 about the vertical axis through the plate's top centre (20, 15)
    half = (10 + 20) / 2.0 / 2 ** 0.5
    h.check(
        "Turn 45: the block turned 45",
        abs((box.XMax - box.XMin) - 2 * half) < 1e-4 and abs(box.ZMin - 12) < 1e-4,
        box,
    )
    h.check("the joint is satisfied", jm().satisfied(joint()))


# -- P5 ----------------------------------------------------------------------------------------------
def p5_command():
    h.view().viewTop()
    h.fit(iso=False)
    j.menu("Joint Origin")


def p5_hover():
    p = j.panel()
    h.check("Joint Origin dialog open", p is not None and p.title == "Joint Origin", p and p.title)
    j.hover(V(1.5, 28.5, 10))


def p5_click():
    h.click(V(1.5, 28.5, 10))


def p5_offset():
    p = j.panel()
    h.check("a corner taken", p is not None and p.snap is not None and p.snap["kind"] == "vertex",
            p and p.snap)
    s.type_value(p.offset_fields["z"].widget, "Gap")


def origin_z():
    origins = jm().joint_origins(doc())
    return origins[0].getGlobalPlacement().Base.z if origins else None


def p5_typed():
    p = j.panel()
    h.check("the dialog lists Offset Z = Gap", "Offset Z = Gap" in p.formulas.text(), p.formulas.text())
    h.check("20 above the corner", origin_z() is not None and abs(origin_z() - 30) < 1e-6, origin_z())
    j.ok()


def p5_done():
    j.no_dialog("Joint Origin OK")
    origins = jm().joint_origins(doc())
    h.check("one joint origin", len(origins) == 1, origins)
    h.check("it keeps Offset Z = Gap", origins and jm().offset_formulas(origins[0]) == {"z": "Gap"},
            origins and jm().offset_formulas(origins[0]))
    h.fit()


def p5_followed():
    h.check("Gap 25: the joint origin 25 above the corner", origin_z() is not None
            and abs(origin_z() - 35) < 1e-6, origin_z())


steps = [s.new_design("JointsOffsetParameter")] + j.two_boxes()
steps += [setup_parameters]
steps += j.pick_pair("p1") + [p1_offset, p1_angle, p1_typed, p1_done]
steps += ps.change("gap8", ("Gap", "8")) + [p2_gap]
steps += ps.change("turn0", ("Turn", "0")) + [p2_turn, p2_undone, p2_redone]
steps += [p3_edit, p3_dialog, p3_plain, p3_done]
steps += ps.change("gap20", ("Gap", "20")) + [p3_gap20]
steps += [p4_save_close, p4_open, p4_reopened]
steps += ps.change("turn45", ("Turn", "45")) + [p4_turned]
steps += [p5_command, p5_hover, p5_click, p5_offset, p5_typed, p5_done]
steps += ps.change("gap25", ("Gap", "25")) + [p5_followed]

h.run("joints_offset_parameter", steps, paced_by="state")
