# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes before_arc_midpoint.FCStd, a design whose sketch has a point put at the middle of an
arc by the Midpoint tool before 0.1.0-beta.4.5.x (a visible construction line from the arc's
centre to the point, four constraints). Made with the code of 1d2b2360e0, without a window:

    freecadcmd Fission180Tests/fixtures/make_old_arc_midpoint.py

(with that commit's src/Mod/Fission180 first on sys.path). Run with today's code it writes
today's form instead, so the file in the repository is the one made then. The design: a
Body, its Sketch on XY: an arc about the origin (radius 20, 30 to 150 degrees, its centre on
the origin, Radius 20) and a point held at its middle (0, 20). Scenario sketch_arc_middle J
opens it: the sketch, opened for editing, gets today's form (sketch_arc_middle.upgrade).
"""

import math
import os
import sys

import FreeCAD as App
import Part
import Sketcher

HERE = os.path.dirname(os.path.abspath(__file__))
V = App.Vector


def main():
    from fission180 import sketch_constrain_tools as ct
    from fission180.ai.actions import sketch_actions as sa

    doc = App.newDocument("before_arc_midpoint")
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(doc.getObject("XY_Plane"), "")]
    sk.MapMode = "FlatFace"
    circle = Part.Circle(V(0, 0, 0), V(0, 0, 1), 20)
    arc = sk.addGeometry(Part.ArcOfCircle(circle, math.radians(30), math.radians(150)))
    sk.addConstraint(Sketcher.Constraint("Coincident", arc, 3, -1, 1))
    sk.addConstraint(Sketcher.Constraint("Radius", arc, 20.0))
    point = sk.addGeometry(Part.Point(V(5, 25, 0)))
    doc.recompute()
    tool = sa._tool(ct.Midpoint, sk)
    doc.openTransaction("Midpoint")
    tool.constrain_one([(point, 1), (arc, 0)])
    doc.commitTransaction()
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "before_arc_midpoint.FCStd"))


main()
