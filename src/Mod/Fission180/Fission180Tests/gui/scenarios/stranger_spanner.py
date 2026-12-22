# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a ring-and-open spanner, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  Two circles, two level lines between them: the lines are level and end on both circles.
B  A hexagon round the small end's middle: on that middle.
C  A rectangle for the mouth, trimmed: no scrap left behind.
D  A size too many: it is explained in words and offered as a driven one.
E  Extrude 5 of the one area that is the spanner.
"""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def geometry():
    return h.in_sketch().Geometry


def a_outline():
    b.start("stranger-spanner")
    b.new_design()
    p.begin("Spanner")
    p.plane("XY")
    p.frame(-25, -25, 145, 25)
    p.key("c")
    p.at(0, 0)
    p.typed("36\n")
    p.at(120, 0)
    p.typed("28\n")
    p.key("escape")
    for y in (10, -10):
        p.key("l")
        p.at(12, y)
        p.at(110, y)
        p.key("escape")
    p.state("A")
    lines = [g for g in geometry() if g.TypeId == "Part::GeomLineSegment"]
    level = [abs(g.StartPoint.y - g.EndPoint.y) < 1e-9 for g in lines]
    h.check("A two level lines", level == [True, True], lines)


def b_hexagon():
    p.menu("CREATE", "Circumscribed Polygon")
    p.at(120, 0)
    p.at(120, 8)
    p.key("escape")
    p.state("B")
    p.listed("B")
    h.shot("hexagon")


def c_mouth():
    p.key("r")
    p.at(-22, -7)
    p.at(4, 7)
    p.key("escape")
    p.state("C")
    p.listed("C")
    h.shot("mouth")


def d_trim():
    p.key("t")
    for spot in ((18, 0), (106, 0), (-18, 0), (-20, 5), (-19, 10), (-19, -10)):
        p.at(*spot)
    p.key("escape")
    p.state("D")
    p.listed("D")
    h.shot("trimmed")


def e_too_many():
    p.key("d")
    p.at(60, 10)
    p.at(60, -10)
    p.at(70, 0)
    p.tell("E")
    p.typed("\n")
    p.at(60, 10)
    p.at(0, 0)
    p.at(75, 5)
    p.tell("E2")
    p.state("E")
    h.shot("too-many")
    p.key("escape")
    p.key("escape")
    p.note("E window: %s" % b.dialog())


def f_part():
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(60, 0, 0)
    p.note("picked %d" % len(b.panel().profiles))
    b.finish_with("5")
    p.end()
    p.note("volume %.2f" % b.volume())
    b.say_nothing_wrong("F")
    h.shot("part")


h.run(
    "stranger_spanner",
    [a_outline, b_hexagon, c_mouth, d_trim, e_too_many, f_part],
    paced_by="state",
)
