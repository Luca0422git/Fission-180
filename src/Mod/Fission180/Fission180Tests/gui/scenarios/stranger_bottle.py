# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws half a bottle and turns it, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  L along the X axis from the origin: the second point is on the axis AND on the grid (it was
   33.73 mm, where the next click beside the axis gave a round number); up; the neck; down the Y axis.
B  A fit point spline for the shoulder, clicked onto both ends: joined to both.
C  Revolve: the closed area is taken by a click, the Y axis' line by a second: a solid that
   goes from 0 to 160.
D  The base's size changed after a later step.
"""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def on_grid(value, grid=10.0):
    return abs(value - grid * round(value / grid)) < 1e-6


def a_lines():
    b.start("stranger-bottle")
    b.new_design()
    p.begin("Bottle profile")
    p.plane("XZ")
    p.frame(-20, -10, 60, 170)
    p.key("l")
    p.at(0, 0)
    p.at(35, 0)
    base = h.in_sketch().Geometry[0]
    h.check("A the bottom line ends on the grid", on_grid(base.EndPoint.x), base.EndPoint)
    h.check("A and on the X axis", abs(base.EndPoint.y) < 1e-9, base.EndPoint)
    wide = s["wide"] = base.EndPoint.x
    p.at(wide, 90)
    p.key("escape")
    p.key("l")
    p.at(12, 130)
    p.at(12, 160)
    p.at(0, 160)
    p.at(0, 0)
    p.key("escape")
    p.state("A")
    lines = h.in_sketch().Geometry
    h.check("A five lines", len(lines) == 5, len(lines))
    s["neck"] = lines[2].StartPoint
    h.check(
        "A every point on the grid",
        all(on_grid(q) for g in lines for q in (g.EndPoint.x, g.EndPoint.y)),
    )


def b_shoulder():
    neck = s["neck"]
    p.menu("CREATE", "Fit Point Spline")
    p.at(s["wide"], 90)
    p.at(s["wide"] - 3, 105)
    p.at(neck.x + 4, 118)
    p.at(neck.x, neck.y)
    p.key("enter")
    p.key("escape")
    p.state("B")
    from fission180 import sketch_regions

    regions = sketch_regions.sketch_regions(h.in_sketch())
    h.check("B one closed area", len(regions) == 1, len(regions))
    h.shot("spline")


def c_turn():
    p.finish()
    p.count["clicks"] += 1
    b.ribbon("Revolve")
    h.settle()
    if not b.panel().profiles:
        p.on_part(5, 0, 50)
    p.note("C after the area: " + b.said())
    p.on_part(0, 0, 80)
    p.note("C after the axis: " + b.said())
    p.typed("\n")
    p.end()
    found = b.solids()
    h.check("C one solid", len(found) == 1, found)
    if found:
        size = found[0][2]
        h.check(
            "C round, 160 tall",
            b.near(size.ZLength, 160, 1e-3) and size.XLength >= 2 * s["wide"] - 1e-3,
            size,
        )
    b.say_nothing_wrong("C")
    h.shot("part")


h.run("stranger_bottle", [a_lines, b_shoulder, c_turn], paced_by="state")
