# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION TIMELINE edited the way a person goes at it (a bug hunt, ki-animation), with
real input.

The tool is exploded at 2 s and a callout added at 3 s. Its bar (it runs to the end of the
ruler: a callout has no end) is dragged to 3.5 s on its own (that drag used to fail on
float(None) and leave the bar where it was). A box selects the five explode bars, Ctrl+click
adds the callout's, and dragging the Lid's bar moves all six by a second; Del deletes all six,
one Undo brings them back. Playing at 0.25x and leaving the workspace stops the playback and
leaves the view at home. A trail line is turned on, the design saved, closed and reopened:
the storyboard, its trail line and its callout are as they were."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def enter():
    a.enter()


def explode():
    if a.ui_module().recording():
        h.ribbon("View")
    a.click_time(2.0)
    h.ribbon("Auto Explode: One Level")


explode.done = lambda: a.panel() is not None


def ok():
    a.ok()


ok.done = lambda: a.panel_closed() and len(a.actions("transform")) == 5


def _row_point(label, t):
    c = a.canvas()
    return QtCore.QPoint(int(round(c.time_x(t))), int(c.row_y(a.comp(label).Name) + 11))


def make_callout():
    # a callout at 3 s (scripted: its dialog is tested in book_animation_book_project)
    a.ui_module().edit(
        "Create Callout",
        lambda b: a.core().record_callout(b, "", (0, 0, 30), "note", 3.0),
    )


make_callout.done = lambda: len(a.actions("callout")) == 1


def callout():
    c = a.canvas()
    comps = [r for r in c.rows if not r.startswith("__")]
    top = QtCore.QPoint(int(c.time_x(2.6)), int(c.row_y(comps[0]) + 3))
    bottom = QtCore.QPoint(int(c.time_x(0.5)), int(c.row_y(comps[-1]) + 18))
    w.drag(c, top, c.mapToGlobal(bottom), steps=10)


callout.done = lambda: len(a.canvas().selected) == 5


def drag_callout_alone():
    a.click_time(2.0)
    a.drag_bar(a.actions("callout")[0]["id"], "body", 3.5)


drag_callout_alone.done = lambda: a.spans("callout") == [(3.5, None)]
drag_callout_alone.done_what = "the callout's bar moved to 3.5 s"


def add_callout():
    a.click_bar(a.actions("callout")[0]["id"], QtCore.Qt.ControlModifier)


add_callout.done = lambda: len(a.canvas().selected) == 6


def group_with_callout():
    h.check("the box's five bars and the callout are selected", len(a.canvas().selected) == 6, a.canvas().selected)
    lid = a.actions("transform", "Lid")[0]["id"]
    a.drag_bar(lid, "body", 1.0)


group_with_callout.done = lambda: a.spans("callout") == [(4.5, None)]


def moved():
    h.check("all moved by 1 s", all(sp == (1.0, 3.0) for sp in a.spans("transform")), a.spans())
    w.key(a.canvas(), QtCore.Qt.Key_Delete)


moved.done = lambda: a.actions() == []


def deleted():
    h.check("Del deleted all six", a.actions() == [], a.actions())
    a.undo()


deleted.done = lambda: len(a.actions()) == 6


def undone():
    h.check("one undo brings all six back", len(a.actions()) == 6, len(a.actions()))
    a.ui_module().STATE["speed"] = 0.25
    a.click_time(0.0)
    a.transport("play")


undone.done = lambda: a.ui_module().playing()


def leave_playing():
    a.leave()


leave_playing.done = lambda: not a.ui_module().in_workspace()


def left():
    h.check("leaving stops the playback", not a.ui_module().playing())
    h.check("the view is at home", a.view_at_home())
    a.ui_module().STATE["speed"] = 1.0
    # hide one trail line, show a hidden component, save, reopen
    d = a.doc()
    acts = a.actions("transform", "Lid")
    a.anim().change(d, "Trail Line", lambda data: a.core().set_trail_line(
        a.anim()._board(data, a.ui_module().current(d)), acts[0]["id"], True))
    s["path"] = a.out_path("anim_timeline_edits.FCStd")
    if os.path.exists(s["path"]):
        os.remove(s["path"])
    d.saveAs(s["path"])
    App.closeDocument(d.Name)
    App.openDocument(s["path"])


left.done = lambda: a.doc() is not None and a.comp("Lid") is not None


def reopened():
    board = a.anim().storyboard(a.doc(), a.anim().storyboards(a.doc())[0])
    h.check("the trail flag survived", board["trails"] != [], board["trails"])
    h.check("six actions", len(board["actions"]) == 6, len(board["actions"]))
    a.enter()


reopened.done = lambda: a.ui_module().in_workspace()


def back():
    a.click_time(2.5)
    h.check(
        "the trail line is drawn",
        a.view_module().drawn_trails(a.doc()) == 1,
        a.view_module().drawn_trails(a.doc()),
    )
    h.check("the callout is not shown before its time", a.view_module().drawn_callouts(a.doc()) == [])
    a.click_time(4.6)


back.done = lambda: len(a.view_module().drawn_callouts(a.doc())) == 1


def done():
    h.check("the callout shows from 4.5 s", len(a.view_module().drawn_callouts(a.doc())) == 1)
    a.leave()


h.run(
    "book_animation_timeline_edits",
    [
        a.new_assembly("AnimEdits"),
        enter,
        explode,
        ok,
        make_callout,
        drag_callout_alone,
        callout,
        add_callout,
        group_with_callout,
        moved,
        deleted,
        undone,
        leave_playing,
        left,
        reopened,
        back,
        done,
    ],
    paced_by="state",
)
