# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo, a dialog that is cancelled, and Ctrl+Y still brings back what was undone.

Two blocks; the second one's height is changed twice, and Ctrl+Z (the real key) takes both back. Then, each with Esc:
the first block's Extrude is opened from the timeline and nothing is done in it; opened again and another distance is
typed, so that there was a preview; and Fillet is started, with an edge and a radius. After each of them the design,
the undo list and the Redo list are as they were, and the saved design is not marked as changed. Ctrl+Y twice gives
both heights back. A dialog that is closed with OK after a change empties the Redo list, as after any other step.
Last in the first block's sketch, for both kinds of spline: one is drawn and taken back with Ctrl+Z, two points of
another are clicked (an undo step of their own while it is drawn) and given up with Esc; Ctrl+Y brings the first back.

FreeCAD empties the Redo list with the first change of a step, also when Cancel takes the step back. A core patch of
Fission 180 gives it back (transactions.keeps_redo: asked of the program that runs). Without the patch the list is
empty after the first dialog, and all else must hold just the same."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui.saved_steps import quiet
from Fission180Tests.gui import timeline_input as t

V = App.Vector
s = {}


def volumes():
    return [round(t.volume(s[x]), 3) for x in "ab"]


def lists():
    return list(t.doc().UndoNames), list(t.doc().RedoNames)


def setup():
    from fission180 import transactions

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("DialogLook")
    s["a"] = k.add_box(None, (0, 0, 40, 30), 10)
    s["b"] = k.add_box(None, (0, 50, 20, 70), 5)
    t.doc().UndoMode = 1
    k.settle_design()
    h.settle("the design")
    s["patched"] = transactions.keeps_redo(t.doc())
    s["heights"] = [volumes()]
    for name, height in (("Higher", 8), ("Highest", 12)):
        t.doc().openTransaction(name)
        s["b"].Tip.Length = height
        t.doc().recompute()
        t.doc().commitTransaction()
        s["heights"].append(volumes())
    s["made"] = lists()


def key(letter):
    def press():
        t.ctrl(letter)

    press.__name__ = "ctrl_" + letter
    return press


def undone():
    h.check("both heights are undone", volumes() == s["heights"][0], volumes())
    t.doc().saveAs(os.path.join(tempfile.mkdtemp(prefix="dialog-look-"), "look.FCStd"))
    Gui.ActiveDocument.Modified = False  # (saved from Python, the window does not take its mark off)
    s["undone"] = lists()
    h.check("both can be redone", s["undone"][1] == ["Higher", "Highest"], s["undone"])
    s["marker"] = t.states()


undone.done = quiet


def nothing_unsaved():
    """(a design that is marked before a dialog opens is not watched: the checks after it would say nothing)"""
    h.check("the design starts without the mark", not Gui.ActiveDocument.Modified)


def opened():
    from fission180 import taskui

    return taskui.current() is not None


def open_extrude():
    t.double_click("Extrude 1")


open_extrude.done = opened


def other_distance():
    from fission180 import taskui

    ui.type_into(taskui.current().distance.widget, "25")
    h.settle("the preview")
    h.check("the preview shows another height", volumes()[0] == 40 * 30 * 25, volumes())


def start_fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


start_fillet.done = opened


def an_edge():
    h.click_edge(V(20, 0, 10))
    h.settle("the preview")
    h.check("the preview is a rounded edge", volumes()[0] < s["heights"][0][0] - 0.1, volumes())


def esc():
    h.keyboard(QtCore.Qt.Key_Escape)


esc.done = quiet  # (also whether the dialog changed anything is looked at a moment after it closed)


def as_before(what):
    def look():
        h.check("%s: the design is as before" % what, volumes() == s["heights"][0], volumes())
        h.check("%s: the steps too" % what, t.states() == s["marker"], t.states())
        h.check("%s: nothing new to undo" % what, lists()[0] == s["undone"][0], lists())
        wanted = s["undone"][1] if s["patched"] else []
        h.check("%s: what can be redone (core patch: %s)" % (what, s["patched"]), lists()[1] == wanted, lists())
        h.check("%s: no step is left open" % what, App.getActiveTransaction() is None, App.getActiveTransaction())
        h.check("%s: the design is as it was saved" % what, not Gui.ActiveDocument.Modified)

    look.__name__ = "after_" + what.replace(" ", "_")
    return look


def redone():
    wanted = s["heights"][2 if s["patched"] else 0]
    h.check("Ctrl+Y twice brings both heights back", volumes() == wanted, (volumes(), wanted))
    if s["patched"]:
        h.check("the undo list is that of before", lists() == s["made"], lists())


def undone_again():
    s["before"] = lists()


def ok():
    h.task_button("OK")


ok.done = lambda: not opened()


def changed():
    h.check("OK keeps the other height", volumes()[0] == 40 * 30 * 25, volumes())
    h.check("a real change empties the Redo list", lists()[1] == [], lists())
    h.check("and is a step to undo", len(lists()[0]) == len(s["before"][0]) + 1, (lists(), s["before"]))


def last_undone():
    h.check("Ctrl+Z takes it back", volumes()[0] == s["heights"][0][0], volumes())
    s["last"] = volumes()


# == a spline that is given up ====================================================================
def edit_sketch():
    t.menu("Sketch 1", "Edit Sketch")


edit_sketch.done = lambda: h.in_sketch() is not None


def curves():
    """What the open sketch holds: (the kind of each curve, the ends of the splines)."""
    kinds, ends = [], []
    for g in h.in_sketch().Geometry:
        kinds.append(g.TypeId.replace("Part::Geom", ""))
        if kinds[-1] == "BSplineCurve":
            ends.append([round(c, 6) for p in (g.StartPoint, g.EndPoint) for c in (p.x, p.y)])
    return kinds, ends


def spline_steps(name):
    def start():
        s["empty"] = curves()
        si.menu_item("CREATE", name)

    def point(x, y):
        def click():
            st.click(V(x, y, 0))

        return click

    def enter():
        st.enter()

    def made():
        s["spline"] = curves()
        h.check("%s: one spline" % name, len(s["spline"][1]) == 1, s["spline"])

    def taken_back():
        s["to_redo"] = lists()[1]
        h.check("%s: Ctrl+Z took it back" % name, curves() == s["empty"], curves())
        h.check("%s: there is something to redo" % name, len(s["to_redo"]) > 0, lists())

    def half_drawn():
        h.check("%s: another one is begun" % name, len(curves()[0]) > len(s["empty"][0]), curves())

    def leave():
        st.esc()

    def given_up():
        h.check("%s: Esc leaves nothing of it" % name, curves() == s["empty"], curves())
        if s["patched"]:
            h.check("%s: what can be redone is as it was" % name, lists()[1] == s["to_redo"], (lists(), s["to_redo"]))

    def back():
        if s["patched"]:
            h.check("%s: Ctrl+Y brings the first one back" % name, curves() == s["spline"], (curves(), s["spline"]))
            h.check("%s: nothing is left to redo" % name, lists()[1] == [], lists())
        h.check("%s: the sketch solves" % name, h.in_sketch().solve() == 0)

    def away():
        if s["patched"]:  # (without the core patch Ctrl+Y brought nothing)
            t.ctrl("Z")

    def cleared():
        h.check("%s: the sketch is as it was" % name, curves() == s["empty"], curves())

    first, second = [(11, 9), (18, 21), (29, 8)], [(8, 23), (24, 19)]
    return (
        [start] + [point(*p) for p in first] + [enter, made, key("Z"), taken_back, start]
        + [point(*p) for p in second] + [half_drawn, leave, given_up, key("Y"), back, leave, away, cleared]
    )


def finish_sketch():
    h.ribbon("Finish Sketch")


finish_sketch.done = lambda: h.in_sketch() is None


def the_end():
    h.check("the blocks are as they were", volumes() == s["last"], volumes())


h.run(
    "dialog_look_keeps_redo",
    [setup, key("Z"), key("Z"), undone, nothing_unsaved]
    + [open_extrude, esc, as_before("a look")]
    + [open_extrude, other_distance, esc, as_before("a preview")]
    + [start_fillet, an_edge, esc, as_before("a new step")]
    + [key("Y"), key("Y"), redone, key("Z"), undone_again]
    + [open_extrude, other_distance, ok, changed, key("Z"), last_undone]
    + [edit_sketch, st.sketch_open]
    + spline_steps("Fit Point Spline")
    + spline_steps("Control Point Spline")
    + [finish_sketch, the_end],
    paced_by="state",
)
