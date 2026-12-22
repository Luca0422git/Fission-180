# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger sketches on a tilted face with projected edges, quickly and carelessly
(stranger_input). Report: hunt-reports/sketch-workflows.md.

A  A wedge: a triangle of 60 x 30 on XZ, 40 deep.
B  Create Sketch on its slope: the face's own edges are there; a circle 10 from one of them.
C  P on the bottom edge; a line from corner to corner snaps to the projected ends.
D  The hole cut through the slope; the wedge made deeper later: the hole keeps its place.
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
    p.note("external %d" % (len(sk.ExternalGeo) - 2))
    for i, g in enumerate(list(sk.ExternalGeo)[2:]):
        p.note("  ext %d %s" % (i, g))
    h.shot("slope")


h.run("stranger_tilted", [a_wedge, b_slope], paced_by="state")
