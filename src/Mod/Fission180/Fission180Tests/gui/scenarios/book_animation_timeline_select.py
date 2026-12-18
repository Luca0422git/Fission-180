# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION TIMELINE: several actions selected and moved together, as in Fusion, with
real input.

The tool is exploded at 2 s (five bars from 0 to 2 s). A box dragged over empty rows (from 3 s
on Lid's row to 1 s on Knob's row) selects the two bars it touches; dragging one of them moves
both (one undo step, Ctrl+Z takes it back); a click on one of the selected bars leaves it
alone selected; Ctrl and a box adds to the selection; a click on an empty part of the rows
moves the playhead there and drops the selection. Right-click a bar > Trail Line shows that
action's trail line, and hides it alone again (Fusion hides single trail lines)."""

from PySide import QtCore

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def enter():
    a.enter()


def view_off():
    if a.ui_module().recording():
        h.ribbon("View")
    a.click_time(2.0)


def explode():
    h.ribbon("Auto Explode: One Level")


explode.done = lambda: a.panel() is not None
explode.done_what = "the Auto Explode dialog is open"


def explode_ok():
    a.ok()


explode_ok.done = lambda: a.panel_closed() and len(a.actions("transform")) == 5
explode_ok.done_what = "five bars on the timeline"


def _row_point(label, t):
    c = a.canvas()
    y = c.row_y(a.comp(label).Name) + 11
    return QtCore.QPoint(int(round(c.time_x(t))), int(y))


def box():
    s["ids"] = {a.actions("transform", lab)[0]["id"]: lab for lab in ("Lid", "Knob", "Foot")}
    c = a.canvas()
    w.drag(c, _row_point("Lid", 3.0), c.mapToGlobal(_row_point("Knob", 1.0)), steps=10)


box.done = lambda: len(a.canvas().selected) == 2
box.done_what = "two bars selected"


def boxed():
    picked = sorted(s["ids"][i] for i in a.canvas().selected if i in s["ids"])
    h.check("the box selected Lid's and Knob's bars", picked == ["Knob", "Lid"], picked)
    h.check("the playhead did not move", abs(a.playhead() - 2.0) < 1e-6, a.playhead())
    s["undo"] = a.doc().UndoCount
    lid = a.actions("transform", "Lid")[0]["id"]
    a.drag_bar(lid, "body", 1.0)


boxed.done = lambda: a.spans("transform", "Knob") == [(1.0, 3.0)]
boxed.done_what = "Knob's bar moved with Lid's"


def moved_together():
    h.check("Lid's bar moved to 1-3 s", a.spans("transform", "Lid") == [(1.0, 3.0)], a.spans())
    h.check("Foot's (not selected) stayed", a.spans("transform", "Foot") == [(0.0, 2.0)])
    h.check("one undo step", a.doc().UndoCount == s["undo"] + 1, a.doc().UndoNames[:2])
    h.check("named Move Actions", a.doc().UndoNames[0].endswith("Move Actions"), a.doc().UndoNames[:2])
    a.undo()


moved_together.done = lambda: a.spans("transform", "Lid") == [(0.0, 2.0)]
moved_together.done_what = "the move is undone"


def undone():
    h.check("Ctrl+Z put both back", a.spans("transform", "Knob") == [(0.0, 2.0)], a.spans())
    c = a.canvas()
    lid = a.actions("transform", "Lid")[0]["id"]
    a.click_bar(lid)  # (one of the two selected: a click leaves it alone selected)
    h.check("a click on one of the selected bars selects it alone", c.selected == {lid}, c.selected)
    w.drag(c, _row_point("Foot", 3.0), c.mapToGlobal(_row_point("Foot", 1.5)), steps=8,
           modifiers=QtCore.Qt.ControlModifier)


undone.done = lambda: len(a.canvas().selected) == 2
undone.done_what = "Lid's and Foot's bars selected"


def added():
    picked = sorted(s["ids"][i] for i in a.canvas().selected if i in s["ids"])
    h.check("Ctrl and a box add to what was selected", picked == ["Foot", "Lid"], picked)
    w.click(a.canvas(), _row_point("Foot", 3.5))


added.done = lambda: abs(a.playhead() - 3.5) < 0.06
added.done_what = "the playhead at 3.5 s"


def clicked_empty():
    h.check("a click on an empty row drops the selection", not a.canvas().selected)
    a.right_click_bar(a.actions("transform", "Lid")[0]["id"], "Trail Line")


def drawn_trails():
    state = a.view_module()._STATE.get(a.doc().Name)
    return state.trails if state is not None else 0


clicked_empty.done = lambda: drawn_trails() == 1
clicked_empty.done_what = "one trail line drawn"


def trail_on():
    h.check("Trail Line on a bar turns on that line", a.board()["trails"] == [a.comp("Lid").Name])
    a.right_click_bar(a.actions("transform", "Lid")[0]["id"], "Trail Line")


trail_on.done = lambda: drawn_trails() == 0
trail_on.done_what = "no trail line drawn"


def trail_off():
    h.check(
        "Trail Line again hides that line alone (the component's trails stay on)",
        a.board()["trails"] == [a.comp("Lid").Name]
        and a.actions("transform", "Lid")[0].get("trail_hidden") is True,
        a.actions("transform", "Lid"),
    )


h.run(
    "book_animation_timeline_select",
    [
        a.new_assembly("AnimSelect"),
        enter,
        view_off,
        explode,
        explode_ok,
        box,
        boxed,
        moved_together,
        undone,
        added,
        clicked_empty,
        trail_on,
        trail_off,
    ],
    paced_by="state",
)
