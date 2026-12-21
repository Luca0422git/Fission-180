# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's bracket with two screw holes (hunt of 2026-12-21, first-hours). Real mouse and
keyboard, a new install's settings.

A  The L drawn with lines on XZ, extruded symmetric, 40 to each side.
B  H and a number typed before a face is clicked: it goes into the Depth, the view stays; then
   a click on the foot, Extents All, Enter; H again on the other side (it remembers All).
C  The first sketch at the end: no size was ever put on it; D on the foot's lower line, 50
   becomes 20: only the foot gets shorter (it used to shrink the whole outline to 40 %).
D  The holes are beside the part now: both steps are yellow in the timeline and say why (they
   were simply gone, without a word). Ctrl+Z: holes and all as before.
E  F on the inside corner, 100: held at the largest that fits, never an error; undone; 5.
F  Hole 1 deleted: Hole 2 and the round stay; Ctrl+Z. Saved, closed, opened, exported.
"""

import math

import FreeCADGui as Gui

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s
HOLE = math.pi * 2.5**2 * 10  # through the 10 mm foot
PLAIN = 80 * (500 + 400)


def camera():
    return tuple(round(q, 4) for q in Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)


def warnings():
    found = {}
    for title in b.titles():
        button = di.timeline_button(title)
        if button is not None and button.property("status") != "ok":
            found[title] = button.toolTip()
    return found


def a_draw():
    b.start("bracket")
    b.new_design()
    b.plane("XZ")
    b.key("l")
    h.settle()
    b.draw((0, 0), (50, 0), (50, 10), (10, 10), (10, 50), (0, 50), (0, 0))
    b.key("escape")
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    b.choice("Symmetric")
    b.type_text("40\n")


def a_made():
    h.check("A the L", b.near(b.volume(), PLAIN), b.volume())


def b_size_first():
    before = camera()
    b.key("h")
    h.settle()
    b.type_text("7")
    h.settle()
    p = b.panel()
    h.check("B a number typed before a face is picked goes into the Depth",
            p is not None and b.near(p.depth.value(), 7), p and p.depth.value())
    h.check("B the view did not turn", camera() == before, camera())
    b.on_part(30, -20, 10)
    h.settle()
    b.choice("All")
    b.key("enter")


def b_second():
    h.check("B the first hole goes through", b.near(b.volume(), PLAIN - HOLE, 0.01), b.volume())
    b.key("h")
    h.settle()
    b.on_part(30, 20, 10)
    h.settle()
    b.key("enter")


def b_both():
    h.check("B two holes", b.near(b.volume(), PLAIN - 2 * HOLE, 0.01), b.volume())
    h.check("B nothing to warn about", not warnings(), warnings())


def c_shorter():
    b.step("Sketch 1", twice=True)
    b.key("d")
    h.settle()
    b.at(25, 0)
    h.settle()
    b.at(25, -10)
    h.settle()
    b.type_text("20\n")
    h.settle()
    b.key("escape")
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")


def c_only_the_foot():
    box = b.solids()[0][2]
    h.check("C only the foot is shorter, the back stays 50 high and 10 thick",
            b.near(box.XLength, 20) and b.near(box.ZLength, 50) and b.near(b.volume(), 80 * (200 + 400)),
            (box, b.volume()))


def d_warned():
    got = warnings()
    h.check("D both holes are yellow and say why",
            set(got) == {"Hole 1", "Hole 2"} and all("cuts nothing" in t for t in got.values()), got)
    h.shot("holes-in-the-air")
    b.undo()
    h.check("D Ctrl+Z: the holes are back", b.near(b.volume(), PLAIN - 2 * HOLE, 0.01), b.volume())


def d_calm():
    h.check("D nothing to warn about any more", not warnings(), warnings())


def e_too_big():
    b.on_part(10, -20, 10)
    h.settle()
    b.key("f")
    h.settle()
    b.type_text("100\n")


def e_held():
    h.check("E a round of 100 is held at what fits", "Fillet 1" in b.titles() and not b.broken(),
            (b.titles(), b.broken()))
    b.undo()
    h.check("E undone", "Fillet 1" not in b.titles(), b.titles())
    b.on_part(10, -20, 10)
    h.settle()
    b.key("f")
    h.settle()
    b.type_text("5\n")


def e_round():
    s["volume"] = b.volume()
    want = PLAIN - 2 * HOLE + 80 * (25 - math.pi * 25 / 4)
    h.check("E a round of 5", b.near(s["volume"], want, 0.05), (s["volume"], want))


def f_delete():
    b.step("Hole 1")
    b.key("delete")


def f_deleted():
    h.check("F one hole less, the rest stays", b.near(b.volume(), s["volume"] + HOLE, 0.05) and not b.broken(),
            (b.volume(), b.broken()))
    b.undo()
    h.check("F Ctrl+Z", b.near(b.volume(), s["volume"]) and not b.broken(), (b.volume(), b.broken()))
    b.save_as_new("bracket")
    b.close_front()


def f_open():
    b.open_from_home("bracket")


def f_same():
    h.check("F opened again: the same bracket", b.near(b.volume(), s["volume"]) and not b.broken(), b.volume())
    b.export_stl("bracket")
    h.shot("end")


h.run(
    "first_hours_bracket",
    [a_draw, a_made, b_size_first, b_second, b_both, c_shorter, c_only_the_foot, d_warned, d_calm, e_too_big,
     e_held, e_round, f_delete, f_deleted, f_open, f_same],
    paced_by="state",
)
