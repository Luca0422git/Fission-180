# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo, a look at another sketch, and Ctrl+Y still brings back what was undone.

Two blocks. A circle is drawn in the first one's sketch: a hole. Ctrl+Z (the real key) takes it back. The second
block's sketch is opened and finished without a change: nothing was made, so there is no new undo step and the Redo
list is as it was; Ctrl+Y brings the hole back. The same with a circle drawn in that second sketch: that is a step,
and the Redo list is empty, as after any other. Every body shows as before all the time."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

s = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LookKeepsRedo")
    s["a"] = k.add_box(None, (0, 0, 40, 30), 10)
    s["b"] = k.add_box(None, (0, 50, 20, 70), 5)
    t.doc().UndoMode = 1
    k.settle_design()
    h.settle("the design")
    s["volumes"] = volumes()


def volumes():
    return [round(t.volume(s[x]), 3) for x in "ab"]


def lists():
    return list(t.doc().UndoNames), list(t.doc().RedoNames)


def all_shown(when):
    shown = [bool(o.ViewObject.Visibility) for x in "ab" for o in (s[x], s[x].Tip)]
    h.check("%s: both blocks show" % when, all(shown), shown)
    sketches = [o for o in t.doc().Objects if o.TypeId == "Sketcher::SketchObject"]
    h.check("%s: their sketches do not" % when, not any(o.Visibility for o in sketches), [o.Visibility for o in sketches])


def opener(label, block):
    def open_it():
        t.menu(label, "Edit Sketch")

    open_it.done = lambda: h.in_sketch() == s[block].Tip.Profile[0]
    open_it.__name__ = "open_" + label.replace(" ", "_")
    return open_it


def circle(x, y, r):
    def draw():
        t.doc().openTransaction("Add circle")
        h.draw_circle(h.in_sketch(), x, y, r)
        t.doc().commitTransaction()

    return draw


def finisher():
    def finish_it():
        h.ribbon("Finish Sketch")

    finish_it.done = lambda: h.in_sketch() is None
    return finish_it


def key(letter):
    def press():
        t.ctrl(letter)

    press.__name__ = "ctrl_" + letter
    return press


def a_hole():
    s["hole"] = volumes()
    h.check("the circle is a hole", s["hole"][0] < s["volumes"][0] - 100, s["hole"])
    s["made"] = lists()


def undone():
    s["undone"] = lists()
    h.check("Ctrl+Z took the hole back", volumes() == s["volumes"], volumes())
    h.check("there is something to redo", len(s["undone"][1]) > 0, s["undone"])


def looked():
    h.check("a look at the other sketch is no undo step", lists()[0] == s["undone"][0], lists())
    h.check("the Redo list is as it was", lists()[1] == s["undone"][1], lists())
    h.check("no step is left open", App.getActiveTransaction() is None, App.getActiveTransaction())
    all_shown("after the look")


def redone():
    h.check("Ctrl+Y brings the hole back", volumes() == s["hole"], volumes())
    h.check("the undo list is that of before", lists() == s["made"], lists())
    all_shown("after Ctrl+Y")


def changed():
    s["other"] = volumes()
    h.check("a circle in the other sketch is a hole there", s["other"][1] < s["volumes"][1] - 10, s["other"])
    h.check("a real change empties the Redo list", lists()[1] == [], lists())
    all_shown("after the change")


def nothing_to_redo():
    h.check("Ctrl+Y does nothing then", volumes() == s["other"], volumes())


def second_undone():
    h.check("Ctrl+Z takes that change back", volumes() == s["volumes"], volumes())
    all_shown("after its undo")


h.run(
    "sketch_look_keeps_redo",
    [setup, opener("Sketch 1", "a"), circle(20, 15, 4), finisher(), a_hole, key("Z"), undone]
    + [opener("Sketch 2", "b"), finisher(), looked, key("Y"), redone, key("Z")]
    + [opener("Sketch 2", "b"), circle(10, 60, 3), finisher(), changed, key("Y"), nothing_to_redo, key("Z"), second_undone],
    paced_by="state",
)
