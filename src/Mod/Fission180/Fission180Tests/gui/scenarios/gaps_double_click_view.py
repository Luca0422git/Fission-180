# SPDX-License-Identifier: LGPL-2.1-or-later
"""A double-click in the 3D view edits the step that made what is under the mouse, with the design
rolled back to it, as a double-click in the timeline does (G-07; fission180/view_edit_ui.py).

A 40 x 30 x 10 box (Extrude 1), a round hole through it (Extrude 2, r 2 at 8, 8), a boss on top
(Extrude 3, r 3 at 30, 22, 4 high).

A  Double-click the box's front face: Extrude 1's dialog, only the box is there (12000 mm3);
   Cancel: the hole and the boss are back.
B  Double-click the wall of the hole: Extrude 2's dialog, the box with its hole, no boss; OK.
C  Double-click the boss's top: Extrude 3's dialog; a second double-click on the box while it is
   open edits nothing else; Cancel.
D  Double-click beside the part: nothing opens. Ctrl held: nothing opens.
E  Right-click the front face: the list under the ring has Edit Feature; it opens Extrude 1's.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from fission180 import timeline_ops
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import rebuild_steps as r
from PySide6 import QtCore, QtTest

V = App.Vector
BOX = 12000.0
HOLED = BOX - 40.0 * math.pi
WHOLE = HOLED + 36.0 * math.pi
FRONT = V(25, 0, 3)


def double_click(point, modifiers=QtCore.Qt.NoModifier):
    """Press, release, double-click, release, as a mouse sends them (QTest.mouseDClick, which
    h.double_click uses, sends the double-click alone and never lets go)."""
    pos = h.screen_point(point)
    h.press_pace()
    h.move(pos)
    for send in ("mousePress", "mouseRelease", "mouseDClick", "mouseRelease"):
        getattr(QtTest.QTest, send)(h.gl_widget(), QtCore.Qt.LeftButton, modifiers, pos)


def edited():
    """The name of the extrude the open dialog edits, or None."""
    from fission180 import taskui

    panel = taskui.current()
    target = getattr(panel, "target", None) if getattr(panel, "editing", False) else None
    return target.Name if target is not None else None


def steps():
    doc = App.ActiveDocument
    return [i.name for i in timeline_ops.timeline(doc, deps=False).items if "Extrude" in i.name]


def expect(what, name, volume):
    v = h.solid_volume()
    h.check("%s: that step's dialog opens" % what, edited() == name, (edited(), name))
    h.check("%s: the design is as it was at that step" % what, abs(v - volume) < 1e-3, (v, volume))


def whole(what):
    v = h.solid_volume()
    h.check("%s: every step is back" % what, abs(v - WHOLE) < 1e-3 and edited() is None, v)


def a_click():
    h.fit()
    Gui.Selection.clearSelection()
    double_click(FRONT)


def a_open():
    expect("A, the front face", steps()[0], BOX)
    h.task_button("Cancel")


def b_click():
    whole("A, cancelled")
    # the far wall of the hole, seen from above through its mouth
    double_click(V(8 - 2 / math.sqrt(2), 8 + 2 / math.sqrt(2), 9.5))


def b_open():
    expect("B, the hole's wall", steps()[1], HOLED)
    h.task_button("OK")


def c_click():
    whole("B, OK")
    double_click(V(30, 22, 14))


def c_open():
    expect("C, the boss's top", steps()[2], WHOLE)
    double_click(FRONT)


def c_still():
    h.check("C: a double-click in an open dialog edits nothing else", edited() == steps()[2])
    h.task_button("Cancel")


def d_click():
    whole("C, cancelled")
    double_click(V(60, -30, 0))


def d_open():
    whole("D, beside the part")
    double_click(FRONT, QtCore.Qt.ControlModifier)


def e_click():
    whole("D, with Ctrl")
    Gui.Selection.clearSelection()
    menu = r.open_marking_menu(FRONT)
    if menu is not None:
        r.click_marking_row(menu, "Edit Feature")


def e_open():
    expect("E, Edit Feature", steps()[0], BOX)
    h.task_button("Cancel")


h.run(
    "gaps_double_click_view",
    b.box_steps("DoubleClick")
    + ps.make_cut("hole", (8, 8), 2.0)
    + ps.make_boss("boss", (30, 22), 3, 4, V(36, 27, 10))
    + [a_click, a_open, b_click, b_open, c_click, c_open, c_still, d_click, d_open]
    + [e_click, e_open],
    paced_by="state",
)
