# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z after Finish Sketch leaves the design in view (the bug hunt of 2026-12-21): the first
sketch of a design edited, finished, one Ctrl+Z, and every body was off the screen, its eye
shut.

Setup (in code): Body1 (a 40 x 30 block), Body2 made after it, and a linked copy of a component.

  A  the first sketch opened from the browser: what came later is hidden while it is open (as
     before); C, a circle; Finish Sketch: everything is back
  B  Ctrl+Z: the circle is gone, everything stays in view; Ctrl+Y: the same with the circle;
     Ctrl+Z
  C  Body2's eye shut by hand, then the sketch edited and finished, Ctrl+Z: Body2 stays hidden,
     the rest stays in view
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def setup():
    from fission180 import commands, components, extrude, instances, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("UndoShown")

    def block(body, x, y):
        base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
        h.draw_rectangle(base, x, y, x + 40, y + 30)
        doc().recompute()
        extrude.make(body, base, {"distance": 20.0})
        doc().recompute()
        return base

    first = commands.ensure_body()
    s["sketch"] = block(first, 0, 0)
    second = s["second"] = components.new_body_in(doc(), None)
    block(second, 0, 40)
    lid = components.new_component(doc(), "Lid")
    third = components.new_body_in(doc(), lid)
    block(third, 50, 0)
    copy = instances.make_instance(lid, placement=App.Placement(V(0, 40, 0), App.Rotation()))
    doc().recompute()
    components.activate_body(first)
    s["seen"] = [first, second, third] + components.bodies_in(doc(), copy)
    h.fit()


def seen():
    """Which of the four blocks the view draws (what is under a pixel of its top)."""
    out = []
    for x, y in ((30, 20), (30, 60), (80, 20), (80, 60)):
        point = h.view().getPointOnViewport(V(x, y, 20))
        info = h.view().getObjectInfo((int(point[0]), int(point[1]))) or {}
        out.append(str(info.get("Component", "")).startswith("Face"))
    return out


def all_there(name, wanted=(True, True, True, True)):
    h.check("%s: what is in view" % name, tuple(seen()) == tuple(wanted), seen())


def a_start():
    all_there("start")
    si.browser_double_click(s["sketch"].Label)


def a_open():
    h.check("A the first sketch is open", h.in_sketch() is s["sketch"])
    h.press("c")


def centre():
    si.click(V(15, 12, 0))


def radius():
    si.click(V(20, 12, 0))


def finish():
    h.press(QtCore.Qt.Key_Escape)
    s["with"] = len(s["sketch"].Geometry)
    h.ribbon("Finish Sketch")
    h.fit()


def a_check():
    h.check("A a circle was drawn", s["with"] == 5, s["with"])
    all_there("A finished")


def undo():
    Gui.runCommand("Std_Undo")


def redo():
    Gui.runCommand("Std_Redo")


def b_undone():
    h.check("B Undo: the circle is gone", len(s["sketch"].Geometry) == 4)
    all_there("B undone")


def b_redone():
    h.check("B Redo: the circle is back", len(s["sketch"].Geometry) == 5)
    all_there("B redone")


def c_hide():
    from fission180 import body_visibility

    s["second"].Tip.ViewObject.Visibility = False
    h.check("C Body2 is hidden", not body_visibility.body_shown(s["second"]))
    all_there("C Body2 hidden", (True, False, True, True))


def c_edit():
    from fission180 import sketch_ui

    sketch_ui.edit_sketch(s["sketch"])


def c_finished():
    all_there("C finished", (True, False, True, True))


def c_undone():
    h.check("C Undo: the circle is gone", len(s["sketch"].Geometry) == 4)
    all_there("C undone", (True, False, True, True))


h.run(
    "sketch_undo_shown",
    si.watched(
        [
            setup,
            a_start,
            a_open,
            centre,
            radius,
            finish,
            a_check,
            undo,
            b_undone,
            redo,
            b_redone,
            undo,
            b_undone,
            c_hide,
            c_edit,
            a_open,
            centre,
            radius,
            finish,
            c_finished,
            undo,
            c_undone,
        ]
    ),
    paced_by="state",
)
