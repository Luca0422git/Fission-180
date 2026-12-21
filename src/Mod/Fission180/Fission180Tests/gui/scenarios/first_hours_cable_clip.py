# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's cable clip (hunt of 2026-12-21, first-hours). Real mouse and keyboard, a new
install's settings.

A  On XZ a block 30 x 20, a circle on its top edge for the cable. E takes no area by itself;
   the wrong one is clicked (the half circle), 10: a sliver. The extrude is edited: the picked
   area clicked again drops it, the block clicked: the clip without the channel.
B  The sketch again: Trim, the wrong piece (a block's side), Ctrl+Z in the sketch, Esc; Finish
   Sketch: the clip as it was.
C  A screw hole through the block's floor from the channel; the hole's step dragged nowhere, the
   design saved in the middle of an open Extrude (Ctrl+S finishes it first or asks).
D  The channel made bigger at the end (a size on the circle, 10 becomes 12): the clip follows,
   the hole stays. Five times Ctrl+Z and Ctrl+Y.
E  Closed without saving, opened again: nothing lost. Exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si  # noqa: F401

b.beginner()
s = b.s


def half(r):
    return math.pi * r * r / 2


def a_draw():
    b.start("cable-clip")
    b.new_design()
    b.plane("XZ")
    b.key("r")
    h.settle()
    b.draw((-20, 0), (20, 20))
    b.key("c")
    h.settle()
    b.at(0, 20)
    h.settle()
    b.type_text("20\n")
    h.settle()
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()


def a_wrong_area():
    h.check("A two shapes that cross: nothing is picked for you", not b.panel().profiles, b.said())
    b.on_part(0, 0, 15)
    h.settle()
    b.finish_with("10")


def a_sliver():
    h.check("A only the half circle", b.near(b.volume(), half(10) * 10, 0.01), b.volume())
    b.step("Extrude 1", twice=True)
    y = b.solids()[0][2]
    b.on_part(0, y.YMin, 15)  # (the picked one again: dropped)
    h.settle()
    b.on_part(-15, 0, 5)
    h.settle()
    h.shot("edit")
    b.finish_with()


def a_clip():
    s["clip"] = (800 - half(10)) * 10
    h.check("A the clip", b.near(b.volume(), s["clip"], 0.01), (b.volume(), s["clip"]))
    b.say_nothing_wrong("A")


def b_trim():
    b.step("Sketch 1", twice=True)
    count = h.in_sketch().GeometryCount
    b.key("t")
    h.settle()
    b.at(20, 10)
    h.settle()
    h.check("B the wrong line is trimmed away", h.in_sketch().GeometryCount < count, h.in_sketch().GeometryCount)
    b.undo()
    h.check("B Ctrl+Z in the sketch puts it back", h.in_sketch().GeometryCount == count, h.in_sketch().GeometryCount)
    b.end_tool()
    h.check("B Esc left the tool, not the sketch", h.in_sketch() is not None)
    b.finish()


def b_same():
    h.check("B the clip is as it was", b.near(b.volume(), s["clip"], 0.01), b.volume())
    b.say_nothing_wrong("B")
    b.key("h")
    h.settle()
    y = b.solids()[0][2].Center.y
    b.on_part(-15, y, 20)
    h.settle()
    b.choice("All")
    b.finish_with()


def c_hole():
    s["hole"] = s["clip"] - b.volume()
    h.check("C a hole through", b.near(s["hole"], math.pi * 6.25 * 20, 0.01), s["hole"])
    b.save_as_new("clip")


def d_bigger():
    b.step("Sketch 1", twice=True)
    b.change_size(20, 24)
    b.finish()


def d_follows():
    want = (800 - half(12)) * 10 - s["hole"]
    h.check("D the channel is wider, the hole is kept", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.say_nothing_wrong("D")
    s["volume"] = b.volume()
    b.undo(5)
    h.check("D five steps back: nothing in error", not b.broken(), b.broken())
    b.redo(5)
    h.check("D five steps on", b.near(b.volume(), s["volume"]) and b.in_view() == {"Body1"}, (b.volume(), b.in_view()))
    b.close_front()


def e_open():
    b.open_from_home("clip")


def e_same():
    h.check("E nothing lost", b.near(b.volume(), s["volume"]) and not b.broken(), (b.volume(), s["volume"]))
    b.export_stl("clip")
    h.shot("end")


h.run(
    "first_hours_cable_clip",
    [a_draw, a_wrong_area, a_sliver, a_clip, b_trim, b_same, c_hole, d_bigger, d_follows, e_open, e_same],
    paced_by="state",
)
