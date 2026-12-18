# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes extrude_whole_sketches_v1.FCStd, a design saved by Fission 180 before the fixes of
2026-12-17 (touching whole sketches extruded together). Run in FreeCAD without a window, at
a commit before them (it was made at 1d2b2360e0):

    freecadcmd -c "exec(open('Fission180Tests/fixtures/make_old_whole_sketches.py').read())"

(FISSION180_FIXTURE_OUT: another folder to write it to.) Run with today's code it writes
what today's code builds, so the file in the repository is the one made then. Three bodies,
each extruded from two whole sketches that share a side (10 x 10 at x0 .. x0 + 10 and
15 x 10 beside it, y 0 .. 10), as a design step's more_profiles makes them:

  PadTwo     x0 = 0: New Body, 10 mm, no taper: FreeCAD's Pad of the hidden binder's face,
             whose outline ran up the shared side and back down (10 faces, self-intersecting;
             right: a 25 x 10 x 10 block, 2500 mm3, 6 faces)
  PocketTwo  x0 = 100: a 40 x 40 x 10 box (x 90 .. 130, y -10 .. 30) and the two sketches on
             its top cut 4 mm, no taper: the Pocket cut nothing (right: 16000 - 1000 = 15000)
  TaperTwo   x0 = 200: New Body, 10 mm, +5 degrees: failed ("taper angle too steep"; right:
             2816.416010668 mm3, 6 faces)
"""

import os
import sys

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
MODULE = os.path.dirname(os.path.dirname(HERE))
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)
OUT = os.environ.get("FISSION180_FIXTURE_OUT") or HERE
V = App.Vector


def rect_sketch(body, name, x0, y0, x1, y1, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    return sk


def make():
    from fission180 import extrude

    doc = App.newDocument("extrude_whole_sketches_v1")
    for name, x0, base, opts in (
        ("PadTwo", 0.0, False, {"operation": "new_body", "distance": 10}),
        ("PocketTwo", 100.0, True, {"operation": "cut", "distance": -4}),
        ("TaperTwo", 200.0, False, {"operation": "new_body", "distance": 10, "taper": 5}),
    ):
        body = doc.addObject("PartDesign::Body", name)
        z = 0.0
        if base:
            box = rect_sketch(body, name + "Base", x0 - 10, -10, x0 + 30, 30)
            doc.recompute()
            extrude.build([(box, "")], {"operation": "new_body", "distance": 10}, hide=False)
            doc.recompute()
            z = 10.0
        a = rect_sketch(body, name + "A", x0, 0, x0 + 10, 10, z)
        b = rect_sketch(body, name + "B", x0 + 10, 0, x0 + 25, 10, z)
        doc.recompute()
        feat = extrude.build([(a, ""), (b, "")], opts, hide=False)
        feat.Label = name + "Extrude"
        doc.recompute()
    path = os.path.join(OUT, "extrude_whole_sketches_v1.FCStd")
    doc.saveAs(path)
    print("[Fission 180] wrote %s" % path, flush=True)
    App.closeDocument(doc.Name)


make()
