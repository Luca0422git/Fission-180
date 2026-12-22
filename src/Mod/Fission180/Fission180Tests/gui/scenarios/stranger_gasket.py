# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a gasket with 14 holes, quickly and carelessly (every click up to four
pixels beside what was meant: stranger_input). Report: hunt-reports/sketch-workflows.md.

A  R, two clicks; D on the bottom edge where the Y axis crosses it: the edge is measured, not
   the axis. 120 and 80 typed: the plate is 120 x 80.
B  Fillet 10 on the four corners: four equal arcs.
C  C, fourteen clicks, 6 typed after each: fourteen holes of 6, none of another size.
D  Halfway through a circle Ctrl+Z takes back its centre only; Esc ends the tool.
E  Extrude 2: the volume worked out by hand.
F  Press Pull 1 more, then the width in the sketch from 120 to 140: the part follows.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s
HOLES = 14 * math.pi * 9.0


def curves(kind):
    return [g for g in h.in_sketch().Geometry if g.TypeId == "Part::Geom" + kind]


def box():
    ends = [q for g in curves("LineSegment") for q in (g.StartPoint, g.EndPoint)]
    xs, ys = [q.x for q in ends], [q.y for q in ends]
    return min(xs), min(ys), max(xs), max(ys)


def a_plate():
    b.start("stranger-gasket")
    b.new_design()
    p.begin("Gasket with 14 holes")
    p.plane("XY")
    p.key("r")
    p.at(-60, -40)
    p.at(55, 38)
    p.key("escape")
    p.key("d")
    p.at(-20, 10)
    p.typed("1")
    from fission180 import sketch_mode

    said = sketch_mode.current().tool.hint_text() or ""
    h.check("A a size typed for nothing: told what to click", "click a line" in said, said)
    p.at(0, -40)
    p.at(0, -55)
    p.typed("120\n")
    p.at(box()[2], 5)
    p.at(box()[2] + 15, 5)
    p.typed("80\n")
    p.key("escape")
    x0, y0, x1, y1 = box()
    h.check("A 120 x 80", b.near(x1 - x0, 120) and b.near(y1 - y0, 80), box())
    h.check("A two sizes, no more", len(b.sizes()) == 2, b.sizes())


def b_corners():
    x0, y0, x1, y1 = s["box"] = box()
    p.frame(x0 - 15, y0 - 15, x1 + 15, y1 + 15)
    p.menu("MODIFY", "Fillet")
    for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        p.at(*q)
    p.typed("10\n")
    p.key("escape")
    arcs = curves("ArcOfCircle")
    h.check("B four corners of 10", [round(g.Radius, 6) for g in arcs] == [10.0] * 4, arcs)


def c_holes():
    x0, y0, x1, y1 = s["box"]
    across = [x0 + 10 + i * (x1 - x0 - 20) / 4.0 for i in range(5)]
    spots = [(x, y) for y in (y0 + 10, y1 - 10) for x in across]
    spots += [(x, y0 + 10 + k * (y1 - y0 - 20) / 3.0) for x in (x0 + 10, x1 - 10) for k in (1, 2)]
    p.key("c")
    for spot in spots:
        p.at(*spot)
        p.typed("6\n")
    radii = [round(g.Radius, 6) for g in curves("Circle")]
    h.check("C fourteen holes of 6", radii == [3.0] * 14, radii)
    apart = [
        (i, k)
        for i, g in enumerate(curves("Circle"))
        for k, other in enumerate(curves("Circle"))
        if i < k and (g.Center - other.Center).Length < 6
    ]
    h.check("C no two on one spot", not apart, apart)


def d_undo_in_the_middle():
    before, sizes = len(h.in_sketch().Geometry), len(b.sizes())
    p.at(20, 10)
    p.key("z", "ctrl")
    p.tell("D Ctrl+Z after a circle's centre")
    h.check("D the holes are all there", len(h.in_sketch().Geometry) == before)
    h.check("D with their sizes", len(b.sizes()) == sizes, (len(b.sizes()), sizes))
    p.at(s["box"][0] + 60, 0)
    p.typed("35\n")
    p.key("escape")
    p.key("escape")
    big = [g for g in curves("Circle") if b.near(g.Radius, 17.5)]
    h.check(
        "D the middle hole",
        len(big) == 1 and len(curves("Circle")) == 15,
        len(curves("Circle")),
    )


def flat(width):
    return width * 80 - (4 - math.pi) * 100 - HOLES - math.pi * 17.5**2


def e_part():
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(s["box"][0] + 60 - 25, 0, 0)
    b.finish_with("2")
    p.end()
    h.check(
        "E the plate",
        b.near(b.volume(), 2 * flat(120), 1e-2),
        (b.volume(), 2 * flat(120)),
    )
    p.note("timeline %s" % b.titles())


def f_later_steps():
    p.key("q")
    p.on_part(s["box"][0] + 60 - 25, 0, 2)
    b.finish_with("1")
    h.check("F 3 thick", b.near(b.volume(), 3 * flat(120), 1e-2), b.volume())
    p.note("timeline %s" % b.titles())
    b.step("Sketch 1", twice=True)
    h.settle()
    b.change_size(120, 140)
    b.finish()
    h.check(
        "F 140 wide",
        b.near(b.volume(), 3 * flat(140), 1e-2),
        (b.volume(), 3 * flat(140)),
    )
    b.say_nothing_wrong("F after the edit")
    h.shot("part")


h.run(
    "stranger_gasket",
    [a_plate, b_corners, c_holes, d_undo_in_the_middle, e_part, f_later_steps],
    paced_by="state",
)
