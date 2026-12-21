# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's gear knob (hunt of 2026-12-21, first-hours). Real mouse and keyboard, a new
install's settings.

A  The half drawn too wide, over the axis; Revolve about Z: refused in words ("The axis goes
   through the profile"), also by OK; Esc.
B  The sketch again: the left line dragged onto the axis; Revolve: the knob.
C  Create Sketch on its top opens the right way up: the sketch's X is the design's X (it opened
   on its head: text on a knob came out upside down). A word on it, cut 1 deep.
D  A round on the top edge, far too big: held at what fits; Ctrl+Z; 3.
E  The hole for the lever: a sketch on the underside, a circle of 8, cut 15 (typed as -15).
F  Five times Ctrl+Z, five times Ctrl+Y; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s


def a_too_wide():
    b.start("knob")
    b.new_design()
    b.plane("XZ")
    b.key("l")
    h.settle()
    b.draw((-10, 0), (20, 0), (20, 30), (-10, 30), (-10, 0))
    b.end_tool()
    b.finish()
    si.menu_item("CREATE", "Revolve")
    h.settle()
    b.on_part(0, 0, 45)
    h.settle()
    h.check("A told that the axis goes through the profile", "axis goes through the profile" in b.said(), b.said())
    b.button("OK")
    h.settle()
    h.check("A OK makes nothing, the dialog stays", b.panel() is not None and "Revolve 1" not in b.titles(), b.titles())
    b.close_tool()


def b_dragged():
    b.step("Sketch 1", twice=True)
    b.drag_at((-10, 15), (0, 15))
    h.settle()
    b.finish()
    si.menu_item("CREATE", "Revolve")
    h.settle()
    b.on_part(0, 0, 45)
    h.settle()
    b.key("enter")


def b_made():
    box = b.solids()[0][2]
    s["top"] = box.ZMax
    want = math.pi * 400 * box.ZLength
    h.check("B the knob", b.near(b.volume(), want, 0.5) and 28 < box.ZLength < 32, (b.volume(), want, box))
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(0, 0, s["top"])


def c_upright():
    turn = h.in_sketch().getGlobalPlacement().Rotation
    x, y = turn.multVec(b.V(1, 0, 0)), turn.multVec(b.V(0, 1, 0))
    h.check("C the sketch on the top is the right way up", (x - b.V(1, 0, 0)).Length < 1e-9 and (y - b.V(0, 1, 0)).Length < 1e-9,
            (x, y))
    si.menu_item("CREATE", "Text")
    h.settle()
    b.type_text("135")
    b.draw((-10, -5), (10, 5))
    b.button("OK")
    h.settle()
    b.finish()
    b.key("e")
    h.settle()


def c_cut():
    h.check("C the word is picked", "(text)" in b.said(), b.said())
    s["plain"] = b.volume()
    b.type_text("-1\n")


def c_engraved():
    h.check("C the word is cut in", 5 < s["plain"] - b.volume() < 200, (s["plain"], b.volume()))
    b.say_nothing_wrong("C")
    s["engraved"] = b.volume()
    edge(100)


def edge(size):
    b.on_part(20 * math.sqrt(0.5), -20 * math.sqrt(0.5), s["top"])
    h.settle()
    b.key("f")
    h.settle()
    b.type_text("%d\n" % size)
    h.settle()


def d_held():
    h.check("D a round of 100 is held at what fits", "Fillet 1" in b.titles() and not b.broken(),
            (b.titles(), b.broken()))
    b.undo()
    h.check("D Ctrl+Z", b.near(b.volume(), s["engraved"]), (b.volume(), s["engraved"]))
    edge(3)


def d_round():
    h.check("D a round of 3", 100 < s["engraved"] - b.volume() < 300 and not b.broken(), b.volume())
    s["rounded"] = b.volume()
    h.view().viewBottom()
    h.settle()
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(8, 8, b.solids()[0][2].ZMin)


def e_hole():
    b.key("c")
    h.settle()
    b.at(0, 0)
    h.settle()
    b.type_text("8\n")
    h.settle()
    b.finish()
    b.key("e")
    h.settle()
    if len(b.panel().profiles) != 1:  # (the ring round it was taken along: only the circle)
        b.close_tool()
        b.key("e")
        h.settle()
    b.type_text("-15\n")


def e_drilled():
    h.check("E the lever's hole", b.near(s["rounded"] - b.volume(), math.pi * 16 * 15, 0.5),
            (s["rounded"] - b.volume(), math.pi * 16 * 15))
    b.say_nothing_wrong("E")
    s["volume"] = b.volume()
    b.undo(5)
    h.check("F five steps back: nothing in error", not b.broken(), b.broken())
    b.redo(5)
    h.check("F five steps on: the same knob", b.near(b.volume(), s["volume"]) and b.in_view() == {"Body1"},
            (b.volume(), s["volume"], b.in_view()))
    b.save_as_new("knob")
    b.close_front()


def f_open():
    b.open_from_home("knob")


def f_same():
    h.check("F opened again", b.near(b.volume(), s["volume"]) and not b.broken(), b.volume())
    b.export_stl("knob")
    h.shot("end")


h.run(
    "first_hours_knob",
    [a_too_wide, b_dragged, b_made, c_upright, c_cut, c_engraved, d_held, d_round, e_hole, e_drilled, f_open, f_same],
    paced_by="state",
)
