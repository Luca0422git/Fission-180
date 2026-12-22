# SPDX-License-Identifier: LGPL-2.1-or-later
"""Redefine Sketch Plane (fission180/redefine_plane_ui.py) with real clicks.

A 40 x 30 x 10 box with a round boss r 3, 4 high on its top at (30, 5), from Sketch 2.

A  Right-click Sketch 2 in the timeline > Redefine Sketch Plane: the boss is rolled away, the dialog
   waits for a plane. OK now is refused in words. Cancel: the boss is back on the top.
B  The same, the box's front face clicked, OK: the boss stands on the front face at x 30, z 5 (its
   curves keep their numbers), 4 long toward the viewer: y -4..0. One undo step; Undo: on the top;
   Redo: on the front.
C  From the browser's row: the XY origin square clicked: the boss starts at z 0, inside the box.
"""

import math

import FreeCAD as App

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as t

V = App.Vector
BOX = 12000.0
WHOLE = BOX + 36.0 * math.pi
s = {}


def panel():
    from fission180 import redefine_plane_ui, taskui

    found = taskui.current()
    return found if isinstance(found, redefine_plane_ui.RedefinePlanePanel) else None


def reach():
    box = h.body().Shape.optimalBoundingBox(False, False)
    return round(box.YMin, 4), round(box.ZMax, 4)


def expect(what, volume, y_min, z_max):
    h.check("%s: the volume" % what, abs(h.solid_volume() - volume) < 1e-3, h.solid_volume())
    h.check("%s: where the boss is" % what, reach() == (y_min, z_max), reach())


def a_open():
    expect("at the start", WHOLE, 0.0, 14.0)
    s["undo"] = App.ActiveDocument.UndoCount
    t.menu("Sketch 2", "Redefine Sketch Plane")


def a_waits():
    h.check("A: the dialog is open", panel() is not None)
    expect("A: the boss is rolled away", BOX, 0.0, 10.0)
    h.task_button("OK")


def a_refused():
    p = panel()
    h.check("A: OK without a plane is refused", p is not None and "Click a flat" in p.message.text())
    h.task_button("Cancel")


def b_open():
    expect("A, cancelled", WHOLE, 0.0, 14.0)
    h.check("A: Cancel leaves no undo step", App.ActiveDocument.UndoCount == s["undo"])
    t.menu("Sketch 2", "Redefine Sketch Plane")


def b_face():
    h.fit()
    h.click(V(10, 0, 4))


def b_ok():
    p = panel()
    h.check("B: the face is in the box", p is not None and p.plane is not None and p.plane[1])
    h.task_button("OK")


def b_made():
    expect("B: on the front face", WHOLE, -4.0, 10.0)
    h.check("B: one undo step", App.ActiveDocument.UndoCount == s["undo"] + 1)
    t.undo()


def b_undone():
    expect("B, undone", WHOLE, 0.0, 14.0)
    t.redo()


def c_open():
    expect("B, redone", WHOLE, -4.0, 10.0)
    from fission180 import browser_core

    h.check(
        "C: the browser's menu has it too",
        "Redefine Sketch Plane" in browser_core.menu_for({"kind": "sketch"}),
    )
    t.menu("Sketch 2", "Redefine Sketch Plane")


def c_square():
    pl.pick_in_browser("XY_Plane")


def c_ok():
    p = panel()
    h.check("C: the plane is in the box", p is not None and p.plane is not None)
    h.task_button("OK")


def c_made():
    expect("C: from the XY plane, inside the box", BOX, 0.0, 10.0)


h.run(
    "redefine_sketch_plane",
    b.box_steps("RedefinePlane")
    + ps.make_boss("boss", (30, 5), 3, 4, V(12, 20, 10))
    + [a_open, a_waits, a_refused, b_open, b_face, b_ok, b_made, b_undone]
    + [c_open, c_square, c_ok, c_made],
    paced_by="state",
)
