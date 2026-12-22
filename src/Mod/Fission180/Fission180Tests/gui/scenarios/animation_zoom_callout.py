# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ruler of the ANIMATION TIMELINE zoomed, and a callout moved to another part, with real
input (report animation-depth).

A: Ctrl+wheel up over 1 s makes the ruler bigger with 1 s staying under the mouse; a bar is
   dragged there to a tenth of a second; Shift+wheel moves along; pressing "to the end" brings
   the playhead into sight; Ctrl+wheel down shows the whole ruler again and the scroll bar goes.
B: a callout on the Lid: Edit Start/End, a click on the Knob's top, another text: the pin is on
   the Knob and rides up with it; one Undo puts it back on the Lid.
C: the Knob dragged in the 3D view (Component Drag of the Design workspace) stays: Animation never
   changes the design."""

from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h

s = {}


def enter():
    a.enter()
    if a.ui_module().recording():
        h.ribbon("View")


def record():
    lid, knob = a.comp("Lid").Name, a.comp("Knob").Name

    def change(b):
        a.core().record_transform(b, knob, (0, 0, 30), (0, 0, 1), 0.0, (0, 0, 0), 2.0)
        a.core().record_transform(b, lid, (0, 0, 5), (0, 0, 1), 0.0, (0, 0, 0), 8.0)
        # in the Lid's own frame: the middle of a free part of its top
        a.core().record_callout(b, lid, (10, 10, 14), "Lid", 1.0 / 3.0)

    a.ui_module().edit("Transform Components", change)


record.done = lambda: len(a.actions()) == 3


def wheel(t, turns, keys):
    c = a.canvas()
    at = QtCore.QPointF(c.time_x(t), 40.0)
    for _ in range(abs(turns)):
        event = QtGui.QWheelEvent(
            at,
            QtCore.QPointF(c.mapToGlobal(at.toPoint())),
            QtCore.QPoint(0, 0),
            QtCore.QPoint(0, 120 if turns > 0 else -120),
            QtCore.Qt.NoButton,
            keys,
            QtCore.Qt.NoScrollPhase,
            False,
        )
        QtWidgets.QApplication.sendEvent(c, event)


def zoom():
    c = a.canvas()
    before, big = c.time_x(1.0), c.pixels_per_second()
    wheel(1.0, 6, QtCore.Qt.ControlModifier)
    h.check(
        "A: bigger (1.25 six times)",
        abs(c.pixels_per_second() / big - 1.25**6) < 1e-6,
        c.pixels_per_second() / big,
    )
    h.check("A: 1 s stays under the mouse", abs(c.time_x(1.0) - before) < 1.0, c.time_x(1.0))
    h.check("A: the scroll bar is there", a.timeline().along.isVisible())
    h.shot("A-zoomed")
    a.drag_bar(a.actions("transform", "Knob")[0]["id"], "end", 1.7)


zoom.done = lambda: a.spans("transform", "Knob") == [(0.0, 1.7)]
zoom.done_what = "the bar's end was dragged to 1.7 s"


def along():
    c = a.canvas()
    first = c.first
    wheel(1.0, -3, QtCore.Qt.ShiftModifier)
    h.check("A: Shift+wheel moves along", c.first > first, (first, c.first))
    h.shot("A-along")
    a.transport("end")


along.done = lambda: a.playhead() == 8.0


def whole():
    c = a.canvas()
    h.check(
        "A: the playhead is in sight",
        c.zero_x() <= c.playhead_x() <= c.width(),
        (c.playhead_x(), c.width()),
    )
    wheel(8.0, -8, QtCore.Qt.ControlModifier)
    h.check("A: the whole ruler again", (c.zoom, c.first) == (1.0, 0.0), (c.zoom, c.first))
    h.check("A: no scroll bar", not a.timeline().along.isVisible())
    a.click_time(0.0)
    s["callout"] = a.actions("callout")[0]["id"]
    a.double_click_bar(s["callout"])


whole.done = lambda: a.panel() is not None


def point():
    h.check("B: it is on the Lid", a.field("where").text() == "On Lid", a.field("where").text())
    a.click_part("Knob")


point.done = lambda: a.field("where").text() == "On Knob"
point.done_what = "the click on the Knob was taken"


def text():
    a.type_text("text", "Knob M4")
    a.ok()


text.done = a.panel_closed


def moved():
    act = a.actions("callout")[0]
    h.check("B: pinned on the Knob", act["target"] == a.comp("Knob").Name, act)
    # the Knob's top is at z 22 in its own frame (14 and 8 high)
    h.check("B: on its top", abs(act["point"][2] - 22.0) < 1e-3, act["point"])
    h.check("B: with its text", act["text"] == "Knob M4", act["text"])
    h.check("B: its start as it was, not rounded", act["start"] == 1.0 / 3.0, act["start"])
    a.click_time(3.0)
    h.shot("B-callout")
    a.undo()


moved.done = lambda: a.actions("callout")[0]["target"] == a.comp("Lid").Name
moved.done_what = "one Undo puts the callout back"


def drag():
    s["places"] = a.design_placements()
    s["steps"] = list(a.doc().UndoNames)
    start = a.top_point("Knob")
    h.drag(h.screen_point(start), h.screen_point(start + a.V(40, 0, 0)), steps=12)


def dragged():
    h.check("C: the design's parts stay where they are", a.design_placements() == s["places"])
    h.check("C: and no undo step", list(a.doc().UndoNames) == s["steps"], a.doc().UndoNames)


h.run(
    "animation_zoom_callout",
    [a.new_assembly(), enter, record, zoom, along, whole, point, text, moved, drag, dragged],
    paced_by="state",
)
