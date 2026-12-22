# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled part (docs/fission180/core-patches.md #29 to #34), in
real FreeCAD without a window (Fission180Tests/unit/test_core_patches_freecad.py runs it).

Our tests also run on the plain FreeCAD 1.1.4, which has none of them. There every check says "SKIP
... stock program": two of them would end or freeze it. Which program this is, is asked without any
danger: a shape put back where it was is the same shape again only with #29 (they are all in the
same full build).

Prints "core patches OK|BAD|SKIP <what>" per check, "core patches start <what>" before each,
"core patches done <n>" at the end.
"""

import math

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("core patches %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def patched():
    """True when the running program was built with these patches."""
    one = Part.makeBox(1, 2, 3)
    other = Part.Shape(one)
    other.Placement = App.Placement(V(5, 0, 0), App.Rotation())
    other.Placement = App.Placement()
    return other.isSame(one)


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def _body(name, shape=None):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    if shape is not None:
        base = doc.addObject("Part::Feature", "Base")
        base.Shape = shape
        body.BaseFeature = base
        doc.recompute()
    return doc, body


# -- 29 ------------------------------------------------------------------------------------------
def _longest_chain(shape):
    """How many places one after the other the longest of a shape's locations is made of (the text
    of a shape lists them: "2  1 1 2 1 0" is place 1, then place 2)."""
    text = shape.exportBrepToString().split("Locations ")[1].split("Curve2ds")[0]
    chains = [line.split() for line in text.splitlines() if line.startswith("2 ")]
    return max([(len(c) - 2) // 2 for c in chains] or [0])


def identity():
    """The faces of a body do not gather "no move" entries, two with every step."""
    doc, body = _body("CoreIdentity")
    lengths = []
    for k in range(6):
        sketch = body.newObject("Sketcher::SketchObject", "S")
        sketch.addGeometry(Part.Circle(V(12.0 * k, 0, 0), V(0, 0, 1), 8.0 + 0.01 * k))
        pad = body.newObject("PartDesign::Pad", "P")
        pad.Profile, pad.Length = sketch, 10.0 + k
        doc.recompute()
        lengths.append(_longest_chain(pad.Shape))
    _print(max(lengths) <= 4, "#29 the longest chain of places, step by step: %s" % lengths)
    body.Placement = App.Placement(V(1, 2, 3), App.Rotation(V(0, 0, 1), 30))
    doc.recompute()
    centre = body.Shape.Solids[0].CenterOfMass
    wanted = body.Placement.multVec(pad.Shape.Solids[0].CenterOfMass)
    _print((centre - wanted).Length < 1e-9, "#29 a body that is moved is moved")
    App.closeDocument(doc.Name)


# -- 30 ------------------------------------------------------------------------------------------
def _project(edge, turned=False):
    doc = App.newDocument("CoreProject")
    try:
        holder = doc.addObject("Part::Feature", "Edge")
        holder.Shape = edge
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        if turned:
            sketch.Placement = App.Placement(V(), App.Rotation(V(1, 0, 0), 90))
        doc.recompute()
        sketch.addExternal("Edge", "Edge1")
        doc.recompute()
        return [g for g in sketch.ExternalGeo][2:]
    finally:
        App.closeDocument(doc.Name)


def _spline(points, degree=1):
    curve = Part.BSplineCurve()
    if degree == 1:
        curve.buildFromPolesMultsKnots(
            points, [2] + [1] * (len(points) - 2) + [2], list(range(len(points))), False, 1
        )
    else:
        curve.interpolate(points)
    return curve.toShape()


def straight_splines():
    a, b = V(1, 2, 5), V(21, 12, 9)
    third = a + (b - a) * 0.3
    for what, edge in (
        ("of two poles", _spline([a, b])),
        ("with a pole between", _spline([a, third, b])),
        ("cut from a longer one", _spline([a, b]).Curve.toShape(0.25, 0.75)),
    ):
        got = _project(edge)
        ends = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
        ok = len(got) == 1 and got[0].TypeId == "Part::GeomLineSegment"
        if ok:
            flat = [V(p.x, p.y, 0) for p in ends]
            ok = all(
                (p - q).Length < 1e-9 for p, q in zip(flat, (got[0].StartPoint, got[0].EndPoint))
            )
        _print(ok, "#30 a straight spline %s is projected as its line: %s" % (what, got))
    curved = _project(_spline([V(0, 0, 0), V(10, 1, 0), V(20, 0, 0)], 3))
    _print(
        [g.TypeId for g in curved] == ["Part::GeomBSplineCurve"],
        "#30 a curved one stays a spline: %s" % curved,
    )
    back = _project(_spline([V(0, 0, 0), V(20, 0, 0), V(10, 0, 0)]))
    _print(
        all(g.TypeId != "Part::GeomLineSegment" for g in back),
        "#30 one that turns back on itself is not taken for a line: %s" % back,
    )
    point = _project(_spline([V(3, 4, 0), V(3, 4, 20)]))
    _print(
        [g.TypeId for g in point] == ["Part::GeomPoint"],
        "#30 one that stands on the sketch is a point, as a line is: %s" % point,
    )


# -- 31 ------------------------------------------------------------------------------------------
def split_with_angle():
    import Sketcher

    for what, kind in (("between two lines", 0), ("of one line", 1), ("at a point", 2)):
        doc = App.newDocument("CoreSplit")
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        slope = math.radians(30)
        far = V(40 * math.cos(slope), 40 * math.sin(slope), 0)
        sketch.addGeometry([Part.LineSegment(V(), V(50, 0, 0)), Part.LineSegment(V(), far)])
        sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
        if kind == 0:
            sketch.addConstraint(Sketcher.Constraint("Angle", 0, 1, slope))
        elif kind == 1:
            sketch.addConstraint(Sketcher.Constraint("Angle", 1, slope))
        else:
            sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, 1, 1))
            sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
            sketch.addConstraint(Sketcher.Constraint("Angle", 0, 1, 1, 1, slope))
        doc.recompute()
        print("core patches start #31 %s" % what, flush=True)
        sketch.split(1, far * 0.5)
        solved = sketch.solve()
        turned = [
            math.degrees(math.atan2(d.y, d.x))
            for d in (g.EndPoint - g.StartPoint for g in sketch.Geometry[1:])
        ]
        length = sum(g.length() for g in sketch.Geometry[1:])
        _print(
            solved == 0 and len(turned) == 2 and all(near(t, 30, 1e-6) for t in turned)
            and near(length, 40),
            "#31 a line with an angle %s, split: both pieces lie as it did %s, solve %s"
            % (what, turned, solved),
        )
        App.closeDocument(doc.Name)


# -- 32 ------------------------------------------------------------------------------------------
def _thick(shape, value, inward=True, join="Intersection"):
    """(volume or None, what the step says) of FreeCAD's Thickness with the top open."""
    doc, body = _body("CoreThickness", shape)
    try:
        base = body.Tip
        high = base.Shape.BoundBox.ZMax
        top = [
            "Face%d" % i
            for i, f in enumerate(base.Shape.Faces, 1)
            if f.BoundBox.ZLength < 1e-6 and abs(f.BoundBox.ZMax - high) < 1e-6
        ]
        step = body.newObject("PartDesign::Thickness", "Thickness")
        step.Base = (base, top)
        step.Value, step.Reversed, step.Join = value, inward, join
        step.Refine = False
        print("core patches start #32 %g mm" % value, flush=True)
        doc.recompute()
        if "Invalid" in step.State:
            return None, step.getStatusString()
        return step.Shape.Volume, ""
    finally:
        App.closeDocument(doc.Name)


def _rounded(which):
    box = Part.makeBox(60, 40, 10)
    if which == "top":
        edges = [e for e in box.Edges if e.BoundBox.ZMin > 9.9]
    else:
        edges = [e for e in box.Edges if e.BoundBox.ZLength > 9.9]
    return box.makeFillet(3, edges).Solids[0]


def _half_round():
    line = Part.makeLine(V(-10, 0, 0), V(10, 0, 0))
    arc = Part.Arc(V(10, 0, 0), V(0, 10, 0), V(-10, 0, 0)).toShape()
    return Part.Face(Part.Wire([line, arc])).extrude(V(0, 0, 20))


def thickness():
    for value in (3.0, 2.999999, 3.000001):
        volume, said = _thick(_rounded("top"), value)
        _print(
            volume is None and "radius of rounds" in said,
            "#32 a wall as thick as rounds that meet at a corner (%r mm): refused: %s"
            % (value, said),
        )
    ribbed = Part.makeBox(60, 40, 20).fuse(Part.makeCylinder(5, 30, V(15, 20, 0), V(1, 0, 0)))
    ribbed = ribbed.removeSplitter().Solids[0]  # (under the block: the top is taken away)
    for what, shape, value in (
        ("block, radius 10", _half_round(), 5.99),
        ("block, radius 10", _half_round(), 8.05),
        ("rib, radius 5", ribbed, 1.2),
        ("rib, radius 5", ribbed, 3.0),
    ):
        volume, said = _thick(shape, value, inward=value != 5.99)
        _print(
            volume is None and "fifth of the radius" in said,
            "#32 a half-round %s, %g mm: refused: %s" % (what, value, said),
        )
    for what, shape, value in (("block", _half_round(), 2.0), ("rib", ribbed, 1.0)):
        volume, said = _thick(shape, value)
        _print(
            volume is not None and not said and (what == "block" or volume < 0.5 * ribbed.Volume),
            "#32 a half-round %s, %g mm: left to OpenCASCADE, as before: %s" % (what, value, volume),
        )
    # what works goes on working
    volume, said = _thick(Part.makeBox(60, 40, 10), 2.0)
    _print(volume and near(volume, 24000 - 56 * 36 * 8), "#32 a plain box: %s %s" % (volume, said))
    corner = 4 * 9 - math.pi * 9  # (four 3 mm rounds, seen from above)
    volume, said = _thick(_rounded("upright"), 2.0)
    want = (2400 - corner) * 10 - (56 * 36 - (4 - math.pi)) * 8
    _print(volume and near(volume, want), "#32 rounded corners, 2 mm: %s, %s %s" % (volume, want, said))
    volume, said = _thick(_rounded("upright"), 3.0)
    want = (2400 - corner) * 10 - 54 * 34 * 7
    _print(
        "radius of rounds" not in said and (volume is None or near(volume, want)),
        "#32 rounds that meet only flat faces, their radius thick: left to OpenCASCADE: %s, %s %s"
        % (volume, want, said),
    )
    volume, said = _thick(_half_round(), 2.0, inward=False, join="Arc")
    _print(volume and volume > 100, "#32 the half-round block with round corners: %s %s" % (volume, said))


# -- 33 ------------------------------------------------------------------------------------------
def primitives():
    doc, body = _body("CorePrimitives")
    longest = []
    for k in range(14):
        kind = "PartDesign::AdditiveCylinder" if k % 2 else "PartDesign::AdditiveBox"
        step = body.newObject(kind, "Step")
        step.Placement = App.Placement(V(8.0 * k, 0, 0), App.Rotation())
        doc.recompute()
        shape = step.Shape
        longest.append(
            max(len(shape.getElementMappedName("Face%d" % i)) for i in range(1, len(shape.Faces) + 1))
        )
    _print(max(longest) < 400, "#33 the longest name of a face, step by step: %s" % longest)
    App.closeDocument(doc.Name)


# -- 34 ------------------------------------------------------------------------------------------
def cache_after_undo():
    doc = App.newDocument("CoreCache")
    doc.UndoMode = 1
    part = doc.addObject("App::Part", "Part")
    box = doc.addObject("Part::Box", "Box")
    part.addObject(box)
    doc.recompute()
    _print(near(part.Shape.Volume, 1000), "#34 a component with a box: %s" % part.Shape.Volume)
    doc.openTransaction("Longer")
    box.Length = 30
    doc.recompute()
    doc.commitTransaction()
    _print(near(part.Shape.Volume, 3000), "#34 the box made longer: %s" % part.Shape.Volume)
    doc.undo()
    _print(near(part.Shape.Volume, 1000), "#34 after Undo: %s" % part.Shape.Volume)
    doc.redo()
    _print(near(part.Shape.Volume, 3000), "#34 after Redo: %s" % part.Shape.Volume)
    doc.openTransaction("Cancelled")
    box.Length = 50
    doc.recompute()
    before = part.Shape.Volume
    doc.abortTransaction()
    _print(
        near(before, 5000) and near(part.Shape.Volume, 3000),
        "#34 after a cancelled command: %s, then %s" % (before, part.Shape.Volume),
    )
    App.closeDocument(doc.Name)


CASES = (identity, straight_splines, split_with_angle, thickness, primitives, cache_after_undo)


def main():
    import traceback

    if not patched():
        for case in CASES:
            print("core patches SKIP %s: stock program" % case.__name__, flush=True)
        print("core patches done 0", flush=True)
        return
    for case in CASES:
        print("core patches start %s" % case.__name__, flush=True)
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("core patches done %d" % _checks["n"], flush=True)
