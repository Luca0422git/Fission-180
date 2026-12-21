# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z once too often in a sketch on another component's face.

Two blocks, one in the component Lid; the design itself is active, the Lid's body selected (its
browser row). Create Sketch, ONE click on the Lid's top face (it took two: FreeCAD took the first
for the whole component, "A sketch goes on a flat face or a plane"): the sketch opens (its face's edges projected through a Reference). Ctrl+Z three
times with nothing drawn: the sketch stays open, the same one, nothing blinks (it never closes)
and nothing is printed. A circle, Ctrl+Z: only the circle goes. Again Ctrl+Z: still open. Finish
Sketch: both blocks show."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

s = {"closed": 0}


class Watch:
    def slotResetEdit(self, _vp):
        s["closed"] += 1


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    sweep.build()


def start():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(t.doc().getObject(sweep.s["lid"]))
    h.ribbon("Create Sketch")


def pick():
    h.click(App.Vector(20, 60, 5))


pick.done = lambda: h.in_sketch() is not None


def undo_three():
    s["sketch"] = h.in_sketch().Name
    s["watch"] = Watch()
    Gui.addDocumentObserver(s["watch"])
    for _ in range(3):
        t.ctrl("Z")
        h.settle("the undo")
    still_open("Ctrl+Z three times with nothing drawn")


def still_open(when):
    open_ = h.in_sketch()
    h.check("%s: the sketch is still open" % when, open_ is not None and open_.Name == s["sketch"])
    h.check("%s: it never closed" % when, s["closed"] == 0, s["closed"])


def draw():
    s["curves"] = len(h.in_sketch().Geometry)
    doc = t.doc()
    doc.openTransaction("Add circle")
    h.draw_circle(h.in_sketch(), 20, 60, 4)
    doc.commitTransaction()


def undo_circle():
    h.check("the circle is there", len(h.in_sketch().Geometry) == s["curves"] + 1)
    t.ctrl("Z")
    h.settle("the undo")
    h.check("Ctrl+Z takes the circle back", len(h.in_sketch().Geometry) == s["curves"])
    t.ctrl("Z")
    h.settle("the undo")
    still_open("once more")


def finish():
    Gui.removeDocumentObserver(s["watch"])
    h.ribbon("Finish Sketch")


finish.done = lambda: h.in_sketch() is None


def on_a_face_selected_first():
    """The face selected before Create Sketch: the sketch opens at once, its own step still open
    (FreeCAD closes it with the next one); Ctrl+Z then."""
    s["closed"] = 0
    Gui.Selection.clearSelection()
    lid = t.doc().getObject(sweep.s["lid"])
    Gui.Selection.addSelection(lid.Tip, "Face6")
    h.ribbon("Create Sketch")


on_a_face_selected_first.done = lambda: h.in_sketch() is not None


def whole():
    doc = t.doc()
    for key in ("body", "lid"):
        body = doc.getObject(sweep.s[key])
        h.check("%s shows" % key, body.ViewObject.Visibility and body.Tip.ViewObject.Visibility)


def again(fn, name):
    def step():
        fn()

    step.__name__ = name
    step.done = getattr(fn, "done", lambda: True)
    return step


def whole_again():
    whole()


h.run(
    "sketch_undo_too_far",
    [setup, start, pick, undo_three, draw, undo_circle, finish, whole]
    + [on_a_face_selected_first, again(undo_three, "undo_three_again"), again(finish, "finish_again"), whole_again],
    paced_by="state",
)
