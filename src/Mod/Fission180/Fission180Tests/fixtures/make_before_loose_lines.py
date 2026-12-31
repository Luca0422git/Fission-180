# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes before_loose_lines.FCStd, a design saved by a program without core patch 78: three bodies, each
with a sketch of several parts, a pad on it and a fillet. There the edges of a part with five lines or more
have a mark on their names (";:H,E") that they do not have alone. Run in a program without that patch:

    freecadcmd -c "import sys; sys.path.insert(0, '<module>');
                   from Fission180Tests.fixtures import make_before_loose_lines as m; m.main()"

headless/core_patches_check.py (names_with_a_loose_line) opens it, and draws the same with today's program.
"""

import math
import os

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = "before_loose_lines.FCStd"
V = App.Vector


def ring(sketch, sides, radius, x=0.0):
    points = [2 * math.pi * i / sides for i in range(sides)]
    points = [V(x + radius * math.cos(a), radius * math.sin(a), 0) for a in points]
    for i in range(sides):
        sketch.addGeometry(Part.LineSegment(points[i], points[(i + 1) % sides]))


def line(sketch, y=0.0):
    sketch.addGeometry(Part.LineSegment(V(100, y, 0), V(110, y, 0)))


def point(sketch):
    sketch.addGeometry(Part.Point(V(50, 50, 0)))


def body(doc, *drawn):
    """A body: a sketch of what `drawn` draws, a pad of its first area, a fillet at an upright edge."""
    made = doc.addObject("PartDesign::Body", "Body")
    sketch = made.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    for draw in drawn:
        draw(sketch)
    doc.recompute()
    pad = made.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, ["InternalFace1"]), 5
    doc.recompute()
    fillet = made.newObject("PartDesign::Fillet", "Fillet")
    upright = [i for i, e in enumerate(pad.Shape.Edges, 1) if abs(e.tangentAt(e.FirstParameter).z) > 0.5]
    fillet.Base, fillet.Radius = (pad, ["Edge%d" % upright[0]]), 0.5
    doc.recompute()
    return sketch, pad, fillet


def main():
    doc = App.newDocument("before_loose_lines")
    body(doc, lambda s: ring(s, 6, 10), line)
    body(doc, lambda s: ring(s, 6, 10), lambda s: ring(s, 6, 4), point)
    body(doc, lambda s: ring(s, 6, 10), lambda s: ring(s, 4, 4, 40))
    print("before loose lines:", [one.Name for one in doc.Objects if not one.isValid()])
    doc.saveAs(os.path.join(HERE, FILE))
