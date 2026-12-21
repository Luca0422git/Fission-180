# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's mug (hunt of 2026-12-21, first-hours). Real mouse and keyboard, a new
install's settings.

A  A circle (80 typed), 90 high, Shell: 4 typed before the top is clicked is kept.
B  Create Sketch for the handle: the origin squares are drawn over the round wall, all of them
   inside the mug; the XZ square lights up under the mouse and a click on it takes it (it was
   answered "A sketch goes on a flat face or a plane: click one of those"). Beside the squares
   the round wall is still refused with those words.
C  The handle's three lines; Pipe with 8 typed before its path is picked; the three lines
   clicked; a new body, because the ends only touch the wall.
D  The handle's sketch again: its ends 38 from the middle (D, from the origin): the handle now
   reaches into the wall. Combine joins the two bodies into one mug.
E  Ctrl+Z five times, Ctrl+Y five times; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
CUP = math.pi * (40**2 * 90 - 36**2 * 86)


def a_cup():
    b.start("mug")
    b.new_design()
    b.plane("XY")
    b.key("c")
    h.settle()
    b.at(0, 0)
    h.settle()
    b.type_text("80\n")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    b.type_text("90\n")


def a_hollow():
    si.menu_item("MODIFY", "Shell")
    h.settle()
    b.on_part(0, 0, 90)
    h.settle()
    b.type_text("4\n")


def a_made():
    h.check("A the cup", b.near(b.volume(), CUP, 0.1), (b.volume(), CUP))


def b_beside():
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(-28.0, -28.5, 45)  # (the round wall, away from the squares)
    h.settle()
    h.check("B the round wall is refused in words", h.in_sketch() is None and "flat face or a plane" in b.said(),
            b.said())


def b_square():
    from Fission180Tests.gui import plane_input as pl

    point = pl.square_point("XZ_Plane")
    if h.check("B the XZ square on the wall takes the mouse", point is not None):
        x.click(h.screen_point(point))


def b_open():
    sketch = h.in_sketch()
    normal = sketch and sketch.getGlobalPlacement().Rotation.multVec(b.V(0, 0, 1))
    h.check("B the sketch lies on XZ", normal is not None and abs(abs(normal.y) - 1) < 1e-9, normal)


def c_lines():
    b.key("f6")
    h.settle()
    b.key("l")
    h.settle()
    b.draw((40, 20), (60, 20), (60, 70), (40, 70))
    b.key("escape")
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")
    si.menu_item("CREATE", "Pipe")
    h.settle()
    b.type_text("8")
    h.settle()
    h.check("C the 8 typed before a path is picked is the pipe's size", b.near(b.panel().size.value(), 8),
            b.panel().size.value())
    for spot in ((60, 0, 45), (50, 0, 70), (42, 0, 20)):
        b.on_part(*spot)
        h.settle()
    h.check("C the three lines are the path", len(b.panel().path) == 3, b.panel().path)
    b.key("enter")


def c_two_bodies():
    h.check("C the handle only touches the cup: a body of its own", len(b.solids()) == 2 and not b.broken(),
            (b.solids(), b.broken()))


def d_into_the_wall():
    b.step("Sketch 2", twice=True)
    b.key("d")
    h.settle()
    for y in (20, 70):  # each end from the upright axis
        b.at(40, y)
        h.settle()
        b.at(0, 0)
        h.settle()
        b.at(20, 10 if y == 20 else 80)  # (below and above: level sizes)
        h.settle()
        b.type_text("38\n")
        h.settle()
    b.key("escape")
    b.key("escape")
    h.settle()


def d_finish():
    ends = sorted(round(p.x, 6) for _i, g in si.lines(h.in_sketch()) for p in (g.StartPoint, g.EndPoint))
    h.check("D both ends are 38 from the middle", ends[:2] == [38.0, 38.0], (ends, b.sizes()))
    b.button("Finish Sketch")


def d_combine():
    si.menu_item("MODIFY", "Combine")
    h.settle()
    b.on_part(-28.0, -28.5, 45)
    h.settle()
    b.on_part(60, -4, 45)
    h.settle()
    b.key("enter")


def d_one():
    s["volume"] = b.volume()
    shown = [o for o in b.solids() if o[1] > 1]
    h.check("D one mug", not b.broken() and abs(s["volume"] - CUP - 4400) < 200, (shown, s["volume"], b.broken()))


def e_undo():
    b.undo(5)
    h.check("E five steps back: nothing in error", not b.broken(), b.broken())
    b.redo(5)
    h.check("E five steps on: the same mug", b.near(b.volume(), s["volume"]) and not b.broken(),
            (b.volume(), s["volume"]))
    b.save_as_new("mug")
    b.close_front()


def e_open():
    b.open_from_home("mug")


def e_same():
    h.check("E opened again: the same mug", b.near(b.volume(), s["volume"], 0.01) and not b.broken(), b.volume())
    b.export_stl("mug")
    h.shot("end")


h.run(
    "first_hours_mug",
    [a_cup, a_hollow, a_made, b_beside, b_square, b_open, c_lines, c_two_bodies, d_into_the_wall, d_finish,
     d_combine, d_one, e_undo, e_open, e_same],
    paced_by="state",
)
