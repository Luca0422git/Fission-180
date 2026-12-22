# SPDX-License-Identifier: LGPL-2.1-or-later
"""The crank arm exercise, real mouse and keyboard, a new install's settings.

A  Two circles (40 and 24), two lines tangent to both, 100 between the centres.
B  The three areas extruded, Symmetric, 12 each way.
C  The pin's hole: Hole, a click on the arm, then on the round edge of its end: the hole is
   concentric with it (only straight edges could be clicked), 12, through.
D  A hub of 34 x 6 on the big end; the shaft's bore of 20 with its key slot, cut through all.
E  The exercise goes on: 120 between the centres and an end of 30 (step 1): the pin's hole stays in
   the middle of the end. Press Pull takes 4 off the end's face.
F  Undo, redo, saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
PI = math.pi


def arm(big, small, apart):
    """The area of two circles and their outer tangents."""
    lean = math.asin((big - small) / apart)
    side = math.sqrt(apart**2 - (big - small) ** 2)
    return (big + small) * side + big**2 * (PI / 2 + lean) + small**2 * (PI / 2 - lean)


def pin():
    """Where the pin's hole is on the arm: (x, y, radius) of its wall."""
    from fission180 import hole

    found = [o for o in h.App.ActiveDocument.Objects if hole.is_hole(o)]
    return hole.hole_point(found[0]) if found else None


def a_circles():
    b.start("crank")
    b.new_design()
    b.plane("XY")
    e.zoom_out((-60, 0), (140, 0))
    e.circle(0, 0, 40)
    e.circle(100, 0, 24)


def a_tangents():
    for side in (1, -1):
        b.key("l")
        h.settle()
        b.at(0, 20 * side)
        h.settle()
        b.at(100, 12 * side)
        h.settle()
        b.end_tool()
        e.menu("CONSTRAINTS", "Tangent")
        line = si.lines(h.in_sketch())[-1][1]
        middle = (line.StartPoint + line.EndPoint) * 0.5
        b.at(middle.x, middle.y)
        h.settle()
        b.at(112, 0)
        h.settle()
        b.end_tool()


def a_apart():
    end = si.circles(h.in_sketch())[1][1].Center
    e.dimension((0, 0), (end.x, end.y), (50, -40), "100")
    h.check("A nothing is left to define", h.in_sketch().FullyConstrained, si.constraint_types(h.in_sketch()))
    b.finish()
    b.key("f6")
    h.settle()


def b_solid():
    b.key("e")
    h.settle()
    for px in (-10, 50, 102):
        b.on_part(px, 0, 0)
        h.settle()
    e.choose("Direction", "Symmetric")
    e.value("Distance", "12")
    e.ok()


def c_pin():
    want = arm(20, 12, 100) * 24
    h.check("B the arm", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.ribbon("Hole")
    h.settle()
    b.on_part(96, -2, 12)
    h.settle()
    e.round_edge(12, 12, cx=100, angle=-0.4, up=0)
    h.check("C the hole is concentric with the end", e.row("Reference").text() == "Concentric", b.said())
    e.value("Diameter", "12")
    e.choose("Extents", "All")
    e.ok()


def d_hub():
    want = arm(20, 12, 100) * 24 - PI * 36 * 24
    at = pin()
    h.check("C the pin's hole, right in the middle", b.near(b.volume(), want, 0.01) and b.near(at.x, 100, 1e-6)
            and b.near(at.y, 0, 1e-6), (b.volume(), want, at))
    e.sketch_on(40, 0, 12)
    e.circle(0, 0, 34)
    b.finish()
    b.key("e")
    h.settle()
    b.finish_with("6")


def d_slot():
    s["hub"] = b.volume()
    want = arm(20, 12, 100) * 24 - PI * 36 * 24 + PI * 17**2 * 6
    h.check("D the hub", b.near(s["hub"], want, 0.01), (s["hub"], want))
    e.sketch_on(-12, 0, 18)
    e.circle(0, 0, 20)
    x.wheel(3, b.pixel(0, 8))
    h.settle()
    b.key("r")
    h.settle()
    b.at(-4, 4)
    h.settle()
    b.type_text("6\t9\n")  # (4 to 13: 3 deep into the hub; beside the middle, as clicked)
    h.settle()
    b.end_tool()
    s["slot"] = [g for _i, g in si.lines(h.in_sketch())]
    b.finish()


def d_cut():
    b.key("f6")
    h.settle()
    b.key("e")
    h.settle()
    b.on_part(3, -5, 18)  # (the bore)
    h.settle()
    xs = [p.x for g in s["slot"] for p in (g.StartPoint, g.EndPoint)]
    for py in (7, 11.5):  # (the slot, inside the bore's circle and outside it)
        b.on_part((min(xs) + max(xs)) / 2, py, 18)
        h.settle()
    h.check("D bore and slot are picked", len(b.panel().profiles) == 3, b.said())
    e.choose("Extent Type", "All")
    e.choose("Operation", "Cut")
    b.button("Flip")
    h.settle()
    s["x"] = (min(xs), max(xs))
    e.ok()


def e_longer():
    def under(px):  # (the integral of the bore's half circle)
        return (px * math.sqrt(100 - px * px) + 100 * math.asin(px / 10)) / 2

    left, right = s["x"]
    area = PI * 100 + 13 * (right - left) - (under(right) - under(left))
    want = s["hub"] - area * 30
    h.check("D bored, with its key slot", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.edit("Sketch 1")
    b.change_size(100, 120)
    b.change_size(24, 30)
    b.finish()


def e_follows():
    s["cut"] = s["hub"] - (arm(20, 12, 100) - arm(20, 15, 120)) * 24
    at = pin()
    h.check("E the pin's hole stays in the middle of the end", b.near(at.x, 120, 1e-6) and b.near(at.y, 0, 1e-6), at)
    b.say_nothing_wrong("E")
    h.check("E 120 long, an end of 30", b.near(e.box().XMax, 135, 1e-4), e.box())
    b.key("f6")
    h.settle()
    s["before"] = b.volume()
    b.key("q")
    h.settle()
    b.on_part(60, 0, 12)
    h.settle()
    b.finish_with("-4")


def f_undo():
    top = arm(20, 15, 120) - PI * 36 - PI * 17**2  # (the arm's top round the hub)
    h.check("E Press Pull took 4 off", b.near(s["before"] - b.volume(), top * 4, 0.01),
            (s["before"] - b.volume(), top * 4))
    e.back_and_on(4)


def f_file():
    s["volume"] = b.volume()
    b.save_as_new("crank")
    b.close_front()
    b.open_from_home("crank")


def f_same():
    h.check("F opened again: the same arm", b.near(b.volume(), s["volume"], 0.01), b.volume())
    b.say_nothing_wrong("F")
    e.edit("Hole 1")
    h.check("F the hole still says Concentric", e.row("Reference").text() == "Concentric", b.said())
    b.close_tool()
    b.export_stl("crank")
    h.shot("end")


h.run(
    "replay_solid_crank_arm",
    [a_circles, a_tangents, a_apart, b_solid, c_pin, d_hub, d_slot, d_cut, e_longer, e_follows, f_undo, f_file, f_same],
    paced_by="state",
)
