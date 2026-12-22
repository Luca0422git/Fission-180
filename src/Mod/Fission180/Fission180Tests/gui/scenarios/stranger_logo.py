# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger traces a logo over a canvas, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  INSERT > Canvas, the picture on the XY plane.
B  A line and a spline of seven points along the logo's edge, closed by a click near the start.
C  Extrude 4.
"""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def a_canvas():
    b.start("stranger-logo")
    b.new_design()
    p.begin("Logo traced over a canvas")
    i.use_file(i.fixture("canvas.png"))
    p.count["clicks"] += 1
    h.ribbon("Canvas")
    h.settle()
    from Fission180Tests.gui import plane_input as pl

    p.count["clicks"] += 2
    pl.click_on_plane(i.XY_CLICK)
    h.settle()
    p.note("A " + b.said())
    h.task_button("OK")
    h.settle()
    found = i.canvases()
    h.check("A the picture lies there", len(found) == 1, found)
    s["w"], s["h"] = found[0].XSize.Value, found[0].YSize.Value
    p.note("A %g x %g at %s" % (s["w"], s["h"], found[0].Placement.Base))


def b_trace():
    w, t = s["w"] / 2.0, s["h"] / 2.0
    p.plane("XY")
    p.frame(-w * 1.1, -t * 1.1, w * 1.1, t * 1.1)
    h.shot("canvas")
    p.key("l")
    p.at(-0.8 * w, -0.7 * t)
    p.at(0.8 * w, -0.7 * t)
    p.key("escape")
    p.menu("CREATE", "Fit Point Spline")
    for x, y in (
        (0.8, -0.7),
        (0.9, 0.1),
        (0.4, 0.7),
        (0, 0.3),
        (-0.5, 0.75),
        (-0.9, 0.0),
        (-0.8, -0.7),
    ):
        p.at(x * w, y * t)
    p.key("enter")
    p.key("escape")
    p.state("B")
    from fission180 import sketch_regions

    found = sketch_regions.sketch_regions(h.in_sketch())
    h.check("B one closed area", len(found) == 1, len(found))
    h.shot("traced")


def c_part():
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(0, -0.3 * s["h"] / 2, 0)
    b.finish_with("4")
    p.end()
    h.check(
        "C one solid, 4 high",
        [round(x[2].ZLength, 6) for x in b.solids()] == [4.0],
        b.solids(),
    )
    b.say_nothing_wrong("C")
    h.shot("part")


h.run("stranger_logo", [a_canvas, b_trace, c_part], paced_by="state")
