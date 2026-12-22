# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a cam: two circles of 40 and 16, a shaft hole of 10, two flanks between
them, quickly and carelessly (stranger_input). Report: hunt-reports/sketch-workflows.md.

A  Three circles, typed sizes.
B  L from near the side of the big circle to the side of the small one, twice: each flank ends
   where it was clicked (its far end was 25 pixels beside the click when FreeCAD made the line
   tangent), the circles stay where they were.
C  Tangent where it is not there yet: both flanks touch both circles.
D  Trim the two inner arcs: one outline. Its area by hand.
E  The small end dragged up by its middle: the flanks stay tangent, and Ctrl+Z puts it back.
F  Extrude 8.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def curve(i):
    return h.in_sketch().Geometry[i]


def flanks():
    return [i for i, g in enumerate(h.in_sketch().Geometry) if g.TypeId == "Part::GeomLineSegment"]


def middle_of(i):
    g = curve(i)
    return (g.StartPoint.x + g.EndPoint.x) / 2.0, (g.StartPoint.y + g.EndPoint.y) / 2.0


def small():
    return [g for g in h.in_sketch().Geometry if hasattr(g, "Radius") and b.near(g.Radius, 8)][0]


def off(i):
    """How far the line is from touching the big and the small circle."""
    g = curve(i)
    d = g.EndPoint - g.StartPoint
    d.normalize()
    out = []
    for centre, radius in ((curve(0).Center, 20.0), (small().Center, 8.0)):
        out.append(abs(abs((centre - g.StartPoint).cross(d).z) - radius))
    return out


def a_circles():
    b.start("stranger-cam")
    b.new_design()
    p.begin("Cam")
    p.plane("XY")
    p.frame(-35, -35, 35, 55)
    p.key("c")
    for y, size in ((0, "40"), (30, "16"), (0, "10")):
        p.at(0, y)
        p.typed(size + "\n")
    p.key("escape")
    radii = [round(g.Radius, 6) for g in h.in_sketch().Geometry]
    h.check("A 40, 16 and 10", radii == [20.0, 8.0, 5.0], radii)


def b_flanks():
    for side in (-1, 1):
        p.key("l")
        p.at(side * 19.5, 4)
        up = small().Center.y
        clicked = p.at(side * 8, up + 1.5)
        p.key("escape")
        end = curve(flanks()[-1]).EndPoint
        gap = math.hypot(end.x - clicked[0], end.y - clicked[1]) / p.one_pixel()
        h.check("B the flank ends within 12 pixels of its click", gap <= 12, "%.1f px" % gap)
        h.check(
            "B the small circle did not move",
            b.near(small().Center.y, up, 1e-3),
            small().Center,
        )
    p.state("B")
    h.shot("flanks")


def c_tangent():
    p.menu("CONSTRAINTS", "Tangent")
    for i in list(flanks()):
        side = -1 if middle_of(i)[0] < 0 else 1
        away = off(i)
        if away[0] > 1e-6:
            p.at(*middle_of(i))
            p.at(side * 14.14, -14.14)
        if away[1] > 1e-6:
            p.at(*middle_of(i))
            p.at(side * 3, small().Center.y + math.sqrt(64 - 9))
    p.key("escape")
    h.check(
        "C both flanks touch both circles",
        max(off(i)[k] for i in flanks() for k in (0, 1)) < 1e-6,
    )
    h.check("C nothing fights", not h.in_sketch().ConflictingConstraints)
    p.state("C")


def d_trim():
    up = small().Center.y
    p.key("t")
    p.at(0, 20)
    p.at(0, up - 8)
    p.key("escape")
    p.state("D")
    arcs = [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    h.check("D two arcs left", sorted(round(g.Radius, 6) for g in arcs) == [8.0, 20.0], arcs)
    h.shot("trimmed")


def area():
    """The outline of two circles and their outer tangents, less the shaft hole."""
    d = small().Center.y
    lean = math.asin((20 - 8) / d)
    straight = math.sqrt(d * d - 144)
    big, little = math.pi + 2 * lean, math.pi - 2 * lean
    return (20 + 8) * straight + 0.5 * 400 * big + 0.5 * 64 * little - math.pi * 25


def e_drag():
    up = small().Center.y
    p.drag((0, up), (0, up + 10))
    p.state("E")
    h.check("E the small end came along", small().Center.y > up + 5, small().Center)
    h.check("E still tangent", max(off(i)[k] for i in flanks() for k in (0, 1)) < 1e-6)
    p.key("z", "ctrl")
    h.check("E Ctrl+Z: back", b.near(small().Center.y, up, 1e-3), small().Center)


def f_part():
    want = 8 * area()
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(0, 15, 0)
    b.finish_with("8")
    p.end()
    h.check("F the cam", b.near(b.volume(), want, 1e-2), (b.volume(), want))
    b.say_nothing_wrong("F")
    h.shot("part")


h.run(
    "stranger_cam",
    [a_circles, b_flanks, c_tangent, d_trim, e_drag, f_part],
    paced_by="state",
)
