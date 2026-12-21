# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch opened from its right-click menu and finished without a change, then Undo.

Design: a 40 x 30 x 10 block, then a second block and a fillet after it. The first sketch is
opened (the design rolls back to it), Finish Sketch, everything is back. That look changed
nothing: Undo (the real Ctrl+Z) takes back the step before it, once, and nothing disappears
(every body was hidden: an empty window). Then the same with a change in the sketch: one Undo
takes back the change, all the bodies stay. A body hidden by hand after Finish stays hidden."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

s = {}


def setup():
    from fission180 import blend

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("FinishUndo")
    s["a"] = k.add_box(None, (0, 0, 40, 30), 10)
    s["b"] = k.add_box(None, (0, 50, 20, 70), 5)
    doc = t.doc()
    doc.UndoMode = 1
    doc.openTransaction("Fillet")
    blend.make_best(s["a"], s["a"].Tip, ["Edge1"], "fillet", {"radius": 2.0})
    doc.commitTransaction()
    doc.openTransaction("Color")
    s["b"].Label = "Second"
    doc.commitTransaction()
    k.settle_design()
    h.settle("the design")
    s["steps"] = t.doc().UndoCount
    s["names"] = list(t.doc().UndoNames)
    s["volume"] = t.volume(s["a"])


def state():
    return {
        "undo": list(t.doc().UndoNames),
        "redo": list(t.doc().RedoNames),
        "shown": [bool(x.ViewObject.Visibility) for x in (s["a"], s["b"])],
        "tips": [bool(x.Tip.ViewObject.Visibility) for x in (s["a"], s["b"])],
        "at end": t.tl()._timeline.at_end,
    }


def whole(when):
    now = state()
    h.check("%s: both bodies show" % when, all(now["shown"]) and all(now["tips"]), now)
    h.check("%s: the history marker is at the end" % when, now["at end"], now)


def open_it():
    t.menu("Sketch 1", "Edit Sketch")


open_it.done = lambda: h.in_sketch() is not None


def finish_it():
    h.ribbon("Finish Sketch")


finish_it.done = lambda: h.in_sketch() is None


def after_finish():
    whole("Finish Sketch")
    s["after"] = state()["undo"]


def undo_once():
    t.ctrl("Z")


def after_undo():
    h.shot("after-undo")
    print("[Fission 180] state after undo: %s" % state(), flush=True)
    h.check("Undo took back one step", len(state()["undo"]) == len(s["names"]) - 1, state())
    whole("Undo")


def redo_once():
    t.ctrl("Y")


def after_redo():
    h.check("Redo brings it back", state()["undo"] == s["after"], state())
    whole("Redo")


def change_it():
    """A real change this time: a circle in the open sketch."""
    doc = t.doc()
    doc.openTransaction("Add circle")
    h.draw_circle(h.in_sketch(), 20, 15, 4)
    doc.commitTransaction()


def after_change():
    whole("Finish Sketch after a change")
    s["cut"] = t.volume(s["a"])
    h.check("the circle is a hole", s["cut"] < s["volume"] - 100, (s["cut"], s["volume"]))


def after_change_undo():
    whole("Undo of the change")
    h.check("the hole is gone", t.near(t.volume(s["a"]), s["volume"]), t.volume(s["a"]))


def hide_second():
    t.click_eye("Second")


def after_hidden_undo():
    now = state()
    h.check("a body hidden by hand after Finish Sketch stays hidden", not (now["shown"][1] and now["tips"][1]), now)
    h.check("...and the other one shows", now["shown"][0] and now["tips"][0], now)


def again(step):
    def fn():
        step()

    fn.__name__ = step.__name__ + "_again"
    if getattr(step, "done", None):
        fn.done = step.done
    return fn


h.run(
    "sketch_finish_undo",
    [setup, open_it, finish_it, after_finish, undo_once, after_undo, redo_once, after_redo]
    + [again(open_it), change_it, again(finish_it), after_change, again(undo_once)]
    + [after_change_undo, again(open_it), again(finish_it), hide_second, again(undo_once)]
    + [after_hidden_undo],
    paced_by="state",
)
