# SPDX-License-Identifier: LGPL-2.1-or-later
"""One click on an origin square is one pick, however long what it starts takes. Real mouse.

A block, 25 above and 20 below the XY plane, so the XY square lies over its top face.

  A  Split Body, a click on the block, a quick click on the XY square, while the work that the
     square's click starts keeps the window busy for longer than any clock (1 s here; the
     preview of a pulley took 3 s on GitHub, replay_solid_belt_pulley): the plane is the one
     tool. (The release was read 1 s later, FreeCAD selected the top face with it, and that
     came as a second tool: "2 tools".)
  B  The button held on the square: no Select Other is on its way (it opened behind the
     preview, and the next click, OK, only closed it). A pull with the button down is no box.
     The release picks nothing. OK works at the first click: two halves.
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import x_input as x

BUSY_S = 1.0  # longer than every "was that the square's click?" clock (0.6 and 0.8 s)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Square")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 200, 200, 45
    body.addObject(box)
    box.Placement.Base = App.Vector(-100, -100, -20)
    doc.recompute()
    h.settle()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    h.fit()


def tools():
    return [t[0].Label + t[1] for t in b.panel().options["tools"]]


def start():
    e.menu("MODIFY", "Split Body")
    b.on_part(95, -95, 25)
    h.settle()
    h.check("the block is the body to split", b.panel().options["body"] is not None, b.said())


def aim():
    """The view's pixel of the XY square, over the block's top face."""
    point = pl.square_point("XY_Plane")
    if not h.check("the XY square over the top face takes the mouse", point is not None):
        return None
    return h.screen_point(point)


def a_quick():
    start()
    at = aim()
    panel = b.panel()
    take = panel._take_tool

    def busy(ref):
        take(ref)
        time.sleep(BUSY_S)  # input pace: the window reads nothing meanwhile, as in a long preview

    panel._take_tool = busy
    x.click(at)
    h.settle()
    h.check("A the plane alone is the tool", len(tools()) == 1 and "XY" in tools()[0], tools())
    b.button("Cancel")


a_quick.done = lambda: b.panel() is None
a_quick.done_what = "the dialog closed"


def b_held():
    from fission180 import selection_ui

    start()
    at = aim()
    h.press_pace()
    x.move_to(at)
    h.view_drawn()
    x.button(True)
    watch = selection_ui._state["filter"]
    h.check("B no Select Other is on its way", not watch.timer.isActive())
    x.move_to(at + h.QtCore.QPoint(60, 40))
    h.check("B a pull there is no box", watch.press is None or not watch.press.boxing)
    x.button(False)
    h.settle()
    h.check("B the plane alone is the tool", len(tools()) == 1 and "XY" in tools()[0], tools())
    e.ok()


def b_halves():
    found = sorted((round(o[2].ZMin, 3), round(o[2].ZMax, 3)) for o in b.solids())
    h.check("B two halves", found == [(-20.0, 0.0), (0.0, 25.0)], found)
    x.click(aim_top())
    h.settle()
    picked = [name for sel in Gui.Selection.getSelectionEx() for name in sel.SubElementNames]
    h.check("B FreeCAD's mouse is free again: a click picks a face", picked and "Face" in picked[0], picked)


def aim_top():
    return h.screen_point(App.Vector(60, -60, 25))


h.run("square_click_once", [setup, a_quick, b_held, b_halves], paced_by="state")
