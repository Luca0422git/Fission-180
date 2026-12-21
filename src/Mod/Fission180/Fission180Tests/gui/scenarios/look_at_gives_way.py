# SPDX-License-Identifier: LGPL-2.1-or-later
"""Look At with nothing selected waits for a click, and gives that wait up (hunt 2026-12-21):

  A  Esc on the keyboard (it goes to the widget with the keyboard focus, the view's viewer,
     not its drawing area) ends it
  B  a command started meanwhile (Fillet) gets the next click: the edge is picked and the view
     does not turn (Look At kept the click, and the first pick of the command was lost)

A box 40 x 30 x 10 from the origin.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}


def waiting():
    from fission180 import look_at_ui

    return look_at_ui.waiting()


def design():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("LookAtGivesWay")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    h.fit()
    Gui.Selection.clearSelection()


def a_start():
    h.gl_widget().window().activateWindow()
    h.view()
    h.click_empty()  # (the 3D view has the keyboard, as after any click in it)
    Gui.runCommand("Fission180_LookAt")


def a_esc():
    h.check("A Look At waits for a click", waiting())
    h.keyboard(QtCore.Qt.Key_Escape)


def a_ended():
    h.check("A Esc gives it up", not waiting())
    from fission180 import look_at_ui

    look_at_ui.stop()


def b_start():
    Gui.runCommand("Fission180_LookAt")


def b_fillet():
    h.check("B Look At waits for a click", waiting())
    h.ribbon("Fillet")


b_fillet.done = lambda: b.blend_panel() is not None
b_fillet.done_what = "the Fillet dialog"


def b_click():
    s["camera"] = tuple(h.view().getCameraOrientation().Q)
    h.click_edge(V(40, 15, 10))


def b_picked():
    h.check("B the first click picks the edge for Fillet", len(b.blend_panel().refs) == 1,
            b.blend_panel().refs)
    now = tuple(h.view().getCameraOrientation().Q)
    h.check("B ...the view did not turn", max(abs(x - y) for x, y in zip(now, s["camera"])) < 1e-9,
            (s["camera"], now))
    h.check("B ...and Look At has ended", not waiting())
    b.blend_panel().reject()


h.run("look_at_gives_way", [design, a_start, a_esc, a_ended, b_start, b_fillet, b_click, b_picked],
      paced_by="state")
