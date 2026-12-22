# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a ring-and-open spanner, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  Two circles, two level lines between them: the lines are level and end on both circles.
B  A hexagon round the small end's middle: on that middle.
C  A rectangle for the mouth, trimmed: no scrap left behind.
D  A size too many: it is explained in words and offered as a driven one.
E  Extrude 5 of the one area that is the spanner.
"""

import math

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
    hexagon = [g for g in geometry() if g.TypeId == "Part::GeomLineSegment"][2:]
    sides = [round((g.EndPoint - g.StartPoint).Length, 6) for g in hexagon if g.length() > 1]
    h.check("B six equal sides", len(set(sides[:6])) == 1 and len(sides) >= 6, sides)
    middle = [g for g in geometry() if hasattr(g, "Radius") and b.near(g.Radius, 14)][0].Center
    corner = hexagon[0].StartPoint
    s["flats"] = (corner - middle).Length * math.cos(math.radians(30))
    h.check(
        "B round the small end's middle",
        b.near((corner - middle).Length, sides[0], 1e-4),
    )
    h.shot("hexagon")


def c_mouth():
    p.key("r")
    p.at(-22, -7)
    p.at(4, 7)
    p.key("escape")
    p.state("C")
    h.shot("mouth")


def d_trim():
    """The big circle inside the handle and the mouth, the small one inside the handle, what
    sticks out: six clicks, six pieces."""
    p.key("t")
    for spot in ((18, 0), (106, 0), (-18, 0), (-20, 5), (-19, 10), (-19, -10)):
        before = _signature()
        p.at(*spot)
        h.check("D the click at (%g, %g) trimmed something" % spot, _signature() != before)
    p.key("escape")
    p.state("D")
    left = min(
        q.x
        for g in geometry()
        if g.TypeId == "Part::GeomLineSegment"
        for q in (g.StartPoint, g.EndPoint)
    )
    h.check("D nothing sticks out of the mouth", left > -18, left)
    h.shot("trimmed")


def _signature():
    return [(g.TypeId, round(g.length(), 6)) for g in geometry() if hasattr(g, "length")]


def e_too_many():
    """The width of the handle, twice: the second is said to be one too many."""
    from fission180 import commands

    for x in (60, 80):
        p.key("d")
        p.at(x, 10)
        p.at(x, -10)
        p.at(x + 8, 0)
        p.tell("E at %g" % x)
        p.key("enter")
        p.key("escape")
    sk = h.in_sketch()
    sizes = [c for c in sk.Constraints if c.Type == "Distance"]
    h.check("E one drives, one shows", [c.Driving for c in sizes] == [True, False], sizes)
    h.check(
        "E said in words",
        "driven" in (commands._TOLD["msg"] or ""),
        commands._TOLD["msg"],
    )
    h.check(
        "E nothing fights",
        not sk.ConflictingConstraints and not sk.RedundantConstraints,
    )
    h.shot("too-many")


def f_part():
    """Every area but the hexagon's: a click on each."""
    from fission180 import sketch_regions

    areas = sorted(sketch_regions.sketch_regions(h.in_sketch()), key=lambda f: -f.Area)
    p.note("F areas %s" % [round(f.Area, 2) for f in areas])
    p.finish()
    p.key("e")
    want = 0.0
    for face in areas:
        spot = sketch_regions.inner_point(face)
        if math.hypot(spot.x - 120, spot.y) < 0.8 * s["flats"] and face.Area < 400:
            continue  # (the hole for the nut)
        p.on_part(spot.x, spot.y, 0)
        want += 5 * face.Area
    b.finish_with("5")
    p.end()
    h.check("F the spanner", b.near(b.volume(), want, 1e-1), (b.volume(), want))
    b.say_nothing_wrong("F")
    h.shot("part")


h.run(
    "stranger_spanner",
    [a_outline, b_hexagon, c_mouth, d_trim, e_too_many, f_part],
    paced_by="state",
)
