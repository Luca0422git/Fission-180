# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch Dimension on projected (purple) curves (G-02), in real FreeCAD without a window. Run by
Fission180Tests/unit/test_projected_dimensions_freecad.py. Prints "projected-dimensions OK|BAD
<what>" per check and "projected-dimensions done <n>" at the end.

A 40 x 30 block; a sketch on its top with three edges of the top projected (front y 0, back
y 30, left x 0) and a circle, r 4, at (20, 15). Fusion: a size between things that cannot move
is a driven dimension (it shows the size); one from the sketch's own circle to a projected edge
drives.

  the front edge alone: 40; front and back edge (parallel): 30; front and left edge: 90 degrees;
  two corners: 50 (3 : 4 : 5): all driven. The circle to the front edge: 15, driving.
  The block made 60 x 45: 60, 45, 90 degrees, 75 (3 : 4 : 5 again) and the circle still 15 from the edge.
"""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "projected-dimensions %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )
    return ok


def near(a, b, tol=1e-6):
    return abs(a - b) < tol


def block():
    doc = App.newDocument("ProjectedDimensions")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("Sketcher::SketchObject", "Base")
    p = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for i in range(4):
        base.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
        base.addConstraint(Sketcher.Constraint("Horizontal" if i % 2 == 0 else "Vertical", i))
    for i in range(4):
        base.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    base.addConstraint(Sketcher.Constraint("Coincident", -1, 1, 0, 1))
    w = base.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    h = base.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    pad = body.newObject("PartDesign::Pad", "Block")
    pad.Profile, pad.Length = base, 10
    doc.recompute()
    top = ["Face%d" % (i + 1) for i, f in enumerate(pad.Shape.Faces) if near(f.CenterOfMass.z, 10)][
        0
    ]
    sk = body.newObject("Sketcher::SketchObject", "OnTop")
    sk.AttachmentSupport = [(pad, top)]
    sk.MapMode = "FlatFace"
    doc.recompute()
    for test in (lambda c: near(c.y, 0), lambda c: near(c.y, 30), lambda c: near(c.x, 0)):
        name = [
            "Edge%d" % (i + 1)
            for i, e in enumerate(pad.Shape.Edges)
            if near(e.CenterOfMass.z, 10) and test(e.CenterOfMass)
        ][0]
        sk.addExternal("Block", name)
    sk.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 4), False)
    doc.recompute()
    return doc, base, (w, h), sk


def corner(sk, x, y):
    for geo in (-3, -4, -5):
        g = sk.ExternalGeo[-geo - 1]
        for pos, p in ((1, g.StartPoint), (2, g.EndPoint)):
            if near(p.x, x) and near(p.y, y):
                return geo, pos
    raise ValueError((x, y))


def main():
    try:
        run()
    except Exception as exc:
        import traceback

        _print(False, "ran", "%s %s" % (exc, traceback.format_exc()))
    print("projected-dimensions done %d" % _count[0], flush=True)


def run():
    from fission180 import sketch_constrain_tools as ctools
    from fission180 import sketch_dimension_tool as dimension
    from fission180.ai.actions.sketch_actions import _tool

    doc, base, sizes, sk = block()
    cases = (
        ("the front edge", [(-3, 0)], (20, -5), 40, False),
        ("two parallel edges", [(-3, 0), (-4, 0)], (20, 15), 30, False),
        ("two edges at a corner", [(-3, 0), (-5, 0)], (5, 5), math.pi / 2, False),
        ("two corners", [corner(sk, 0, 0), corner(sk, 40, 30)], (18, 17), 50, False),
        ("the circle and an edge", [(0, 0), (-3, 0)], (22, 7), 15, True),
    )
    for what, picks, cursor, value, driving in cases:
        tool = _tool(dimension.Dimension, sk)
        tool.picks, tool.forced = picks, None
        spec = tool._spec(cursor)
        if not _print(isinstance(spec, dimension.Spec), what + ": can be dimensioned", spec):
            continue
        fits = ctools.add_forms(sk, "Sketch Dimension", [[spec.build()]]).ok
        if not fits:  # (as Dimension.place does)
            sk.setDriving(sk.addConstraint(spec.build()), False)
        c = sk.Constraints[-1]
        _print(near(c.Value, value), "%s: %.4g" % (what, value), c.Value)
        _print(c.Driving == driving, what + (": drives" if driving else ": driven"), c.Driving)
        _print(sk.solve() == 0, what + ": the sketch solves")
    base.setDatum(sizes[0], App.Units.Quantity("60 mm"))
    base.setDatum(sizes[1], App.Units.Quantity("45 mm"))
    doc.recompute()
    now = [c.Value for c in sk.Constraints]
    wanted = [60, 45, math.pi / 2, 75, 15]
    _print(
        len(now) == 5 and all(near(a, b) for a, b in zip(now, wanted)), "60 x 45: they follow", now
    )
    _print(not {"Invalid", "Error"} & set(sk.State), "the sketch is sound", sk.State)
    App.closeDocument(doc.Name)
