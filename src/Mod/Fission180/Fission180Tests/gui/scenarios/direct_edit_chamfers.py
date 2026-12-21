# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct edits on a part with leaning faces, only real input after the import (the hunt of
2026-12-21): what comes out must be the solid it should be, in the preview, after OK, and after
Undo and Redo.

Input: a 40 x 40 x 20 box with 2 mm chamfers on its four top edges, as a STEP file.

  A  Q, the right chamfer, -0.5 (it was refused: "it gained material"), 0.5 (it filled another
     chamfer in), then 5: held where the chamfer is gone and the sharp edge is back (1.41 mm).
     0.5, OK; Undo, Redo.
  B  Q, the top face, -3: down past all the chamfers (it was refused); Esc: as it was.
  C  The right chamfer, Del: that edge is sharp again; Undo.
  D  M, Faces, the top (of the plain imported solid: the click was ignored), X Angle 10: the
     top leans, its chamfers trimmed or grown to meet it (they were left with steps). OK; Undo.
     The same again, Cancel: the imported solid shows again.
"""

import FreeCAD as App
import Part
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import direct_steps as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.headless import direct_edit_check as known

V = App.Vector
SIDE = 40.0
EDGE = 2.0 / 2 ** 0.5  # how far the chamfer moves until the sharp edge is back
CHAMFER = V(39, 30, 19)
TOP = V(30, 30, 20)
state = {}


def planes(top=20.0, right=0.0):
    """The part's planes: its top at `top`, its right chamfer moved out by `right`."""
    flat = [((1, 0, 0), SIDE), ((-1, 0, 0), 0), ((0, 1, 0), SIDE), ((0, -1, 0), 0),
            ((0, 0, 1), top), ((0, 0, -1), 0),
            ((-1, 0, 1), 18), ((0, 1, 1), 58), ((0, -1, 1), 18)]
    out = [(V(*n).normalize(), e / V(*n).Length) for n, e in flat]
    if right is not None:
        out.append((V(1, 0, 1).normalize(), 58 / 2 ** 0.5 + right))
    return out


def volume_of(some):
    return known.cut_out(some, 100.0).Volume


def vol():
    found = d.bodies()
    return d.volume(found[0]) if found else state["start"]


def near(what, wanted, tol=1e-3):
    h.check("%s: %.3f mm3" % (what, wanted), abs(vol() - wanted) < tol, vol())


def errors():
    return {k: v for k, v in t.states().items() if v[1] not in ("ok", "")}


def set_up():
    box = Part.makeBox(SIDE, SIDE, 20)
    part = box.makeChamfer(2, known.top_edges(box, 20))
    state["start"] = part.Volume
    d.import_step(d.step_file("chamfers", part))
    h.fit()


# -- A ------------------------------------------------------------------------------------------
def a_press_q():
    h.click_empty()
    h.press("q")


def a_pick():
    h.click(CHAMFER)


def a_push():
    p = d.press_pull_panel()
    h.check("the chamfer is picked", p is not None and len(p.names) == 1, p and p.names)
    d.type_distance("-0.5")


def a_pushed():
    near("-0.5", volume_of(planes(right=-0.5)))
    h.check("no complaint", d.press_pull_panel().message.text() == "",
            d.press_pull_panel().message.text())
    h.shot("A-pushed")
    d.type_distance("0.5")


def a_pulled():
    near("0.5", volume_of(planes(right=0.5)))
    d.type_distance("5")


def a_held():
    p = d.press_pull_panel()
    value = p.field.value()
    h.check("5 is held where the edge is sharp", EDGE - 0.05 < value <= EDGE + 1e-6, value)
    h.check("and said", p.limit_label.isVisible(), p.limit_label.text())
    near("held", volume_of(planes(right=value)), 0.05)
    d.type_distance("0.5")


def a_ok():
    h.task_button("OK")


def a_done():
    h.check("dialog closed", d.press_pull_panel() is None)
    near("after OK", volume_of(planes(right=0.5)))
    h.check("no step in error", not errors(), errors())


def undo():
    t.undo()


def redo():
    t.redo()


def undone():
    near("Undo", state["start"])


def a_redone():
    near("Redo", volume_of(planes(right=0.5)))


# -- B ------------------------------------------------------------------------------------------
def b_pick():
    h.fit()
    h.click(TOP)


def b_push():
    p = d.press_pull_panel()
    h.check("the top is picked", p is not None and len(p.names) == 1, p and p.names)
    d.type_distance("-3")


def b_pushed():
    near("past the chamfers", 1600.0 * 17)
    h.shot("B-past-the-chamfers")
    h.press(QtCore.Qt.Key_Escape)


def b_escaped():
    h.check("dialog closed", d.press_pull_panel() is None)
    near("Esc", state["start"])


# -- C ------------------------------------------------------------------------------------------
def c_pick():
    h.click_empty()
    h.fit()
    h.click(CHAMFER)


def c_delete():
    h.check("one face selected", len(d.selected()) == 1, d.selected())
    h.press(QtCore.Qt.Key_Delete)


def c_deleted():
    near("the chamfer deleted", volume_of(planes(right=None)))


# -- D ------------------------------------------------------------------------------------------
def d_press_m():
    h.click_empty()
    h.fit()
    h.press("m")


def d_faces():
    p = d.panel()
    if h.check("Move/Copy", p is not None and hasattr(p, "move_object")):
        b.choose(p.move_object, "Faces")


def d_pick():
    h.click(TOP)


def d_turn():
    p = d.panel()
    text = p.fields["objects"].button.text()
    h.check("1 face", text == "1 face", text)
    s.type_value(p.angle_fields[0].widget, "10")


def d_turned():
    turn = App.Rotation(V(1, 0, 0), 10)
    n = turn.multVec(V(0, 0, 1))
    leaning = [p for p in planes() if (p[0] - V(0, 0, 1)).Length > 1e-6]
    state["leaning"] = volume_of(leaning + [(n, n.dot(V(20, 20, 20)))])
    near("the top turned 10 degrees", state["leaning"])
    h.shot("D-turned")
    h.task_button("OK")


def d_done():
    h.check("dialog closed", d.panel() is None)
    near("after OK", state["leaning"])
    h.check("no step in error", not errors(), errors())


def d_cancel():
    h.task_button("Cancel")


def d_cancelled():
    h.check("no body is left", not d.bodies(), d.bodies())
    solids = d.plain_solids()
    h.check("the imported solid shows again", len(solids) == 1 and d.shown(solids[0]), solids)


h.run(
    "direct_edit_chamfers",
    t.watched(
        [
            s.new_design("Chamfers"),
            set_up,
            a_press_q,
            a_pick,
            a_push,
            a_pushed,
            a_pulled,
            a_held,
            a_ok,
            a_done,
            undo,
            undone,
            redo,
            a_redone,
            undo,
            undone,
            a_press_q,
            b_pick,
            b_push,
            b_pushed,
            b_escaped,
            c_pick,
            c_delete,
            c_deleted,
            undo,
            undone,
            d_press_m,
            d_faces,
            d_pick,
            d_turn,
            d_turned,
            d_done,
            undo,
            undone,
            d_press_m,
            d_faces,
            d_pick,
            d_cancel,
            d_cancelled,
        ]
    ),
    paced_by="state",
)
