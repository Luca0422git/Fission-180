# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger sketches on a tilted face with projected edges, quickly and carelessly
(stranger_input). Report: hunt-reports/sketch-workflows.md.

A  A wedge: a triangle of 60 x 30 on XZ, 40 deep.
B  Create Sketch on its slope: the face's own four edges are there.
C  A construction line from corner to corner, a hole on its middle: both exact, fully defined.
   A size too many (the line's length): said in words, kept as a driven one.
D  A pocket of 5 into the slope.
E  The wedge made deeper later: the hole keeps to the middle.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def a_wedge():
    b.start("stranger-tilted")
    b.new_design()
    p.begin("Sketch on a tilted face")
    p.plane("XZ")
    p.frame(-10, -10, 70, 40)
    p.key("l")
    for spot in ((0, 0), (60, 0), (0, 30), (0, 0)):
        p.at(*spot)
    p.key("escape")
    p.state("A")
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(15, 0, 10)
    b.finish_with("40")
    h.check("A the wedge", b.near(b.volume(), 36000, 1e-2), b.volume())
    s["box"] = b.solids()[0][2]
    p.note("box %s" % s["box"])


def b_slope():
    y = s["box"].Center.y
    h.fit()
    p.count["clicks"] += 1
    b.ribbon("Create Sketch")
    h.settle()
    p.on_part(30, y, 15)
    h.settle()
    sk = h.in_sketch()
    h.check("B a sketch on the slope", sk is not None, b.said())
    p.state("B")
    ends = [g for g in list(sk.ExternalGeo)[2:] if hasattr(g, "StartPoint")]
    h.check("B the face's four edges are there", len(ends) == 4, ends)
    xs = [q.x for g in ends for q in (g.StartPoint, g.EndPoint)]
    ys = [q.y for g in ends for q in (g.StartPoint, g.EndPoint)]
    s["face"] = min(xs), min(ys), max(xs), max(ys)


def c_curves():
    """A line from corner to corner on the projected edges, then a hole on its middle."""
    x0, y0, x1, y1 = s["face"]
    p.key("x")
    p.key("l")
    p.at(x0, y0)
    p.at(x1, y1)
    p.key("escape")
    p.key("x")
    sk = h.in_sketch()
    line = sk.Geometry[0]
    ends = [(line.StartPoint.x, line.StartPoint.y), (line.EndPoint.x, line.EndPoint.y)]
    h.check(
        "C the line goes from corner to corner",
        max(
            abs(ends[0][0] - x0),
            abs(ends[0][1] - y0),
            abs(ends[1][0] - x1),
            abs(ends[1][1] - y1),
        )
        < 1e-6,
        ends,
    )
    h.check("C as construction", sk.getConstruction(0))
    p.key("c")
    p.at((x0 + x1) / 2, (y0 + y1) / 2)
    p.typed("12\n")
    p.key("escape")
    hole = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"][0]
    middle = ((x0 + x1) / 2, (y0 + y1) / 2)
    off = math.hypot(hole.Center.x - middle[0], hole.Center.y - middle[1])
    h.check("C the hole sits on the line's middle", off < 1e-6, off)
    p.state("C")
    h.check("C fully defined", sk.DoF == 0, sk.DoF)
    h.shot("curves")


def c_too_many():
    """One size more than the sketch can take: said in words, kept as a driven one."""
    x0, y0, x1, y1 = s["face"]
    p.key("d")
    p.at(x0 + 0.25 * (x1 - x0), y0 + 0.25 * (y1 - y0))
    p.at(x0 + 0.4 * (x1 - x0), y0 + 0.1 * (y1 - y0))
    p.tell("C one size too many")
    from fission180 import commands

    sk = h.in_sketch()
    last = sk.Constraints[-1]
    h.check("C it is a driven size", last.Type == "Distance" and not last.Driving, last)
    h.check(
        "C and says so",
        "driven" in (commands._TOLD["msg"] or ""),
        commands._TOLD["msg"],
    )
    h.check(
        "C nothing fights",
        not sk.ConflictingConstraints and not sk.RedundantConstraints,
    )
    p.key("escape")


def d_cut():
    p.finish()
    y = s["box"].Center.y
    before = b.volume()
    p.key("e")
    p.note("D %s" % b.said())
    if not b.panel().profiles:
        p.on_part(30, y, 15)
    b.finish_with("-5")
    p.end()
    lost = before - b.volume()
    h.check(
        "D a pocket of 5",
        b.near(lost, 5 * math.pi * 36, 1e-2),
        (lost, 5 * math.pi * 36),
    )
    h.shot("part")


def e_longer():
    """The wedge 40 -> 60 deep: the sketch stays on its face, the hole on the middle."""
    b.step("Extrude 1", twice=True)
    h.settle()
    b.finish_with("60")
    want = 54000 - 5 * math.pi * 36
    h.check(
        "E the pocket is still there",
        b.near(b.volume(), want, 1e-2),
        (b.volume(), want),
    )
    b.say_nothing_wrong("E")
    import FreeCAD as App

    sk = [o for o in App.ActiveDocument.Objects if o.isDerivedFrom("Sketcher::SketchObject")][-1]
    hole = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"][0]
    where = sk.getGlobalPlacement().multVec(hole.Center)
    middle = b.solids()[0][2].Center
    h.check("E on the slope's new middle", abs(where.y - middle.y) < 1e-3, (where, middle))
    h.shot("longer")


h.run(
    "stranger_tilted",
    [a_wedge, b_slope, c_curves, c_too_many, d_cut, e_longer],
    paced_by="state",
)
