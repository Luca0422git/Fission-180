# SPDX-License-Identifier: LGPL-2.1-or-later
"""Refine and a spline wall that is closed round: a loft, a sweep, a tapered ellipse (docs/fission180/core-patches.md #81), in
real FreeCAD without a window (Fission180Tests/unit/test_seam_walls_freecad.py runs it).

Such a wall lies on a surface with an end: once round it, its last line is its first (the seam), and it does not go on
from there as a cylinder does. A cut across the seam leaves the wall in two pieces. FreeCAD 1.1.4 merged them into one
face that ran over the end of the surface: some solids were inside out at once, others looked right and lost the next
cut without a word; and the steps before were spoilt with it.

Every part is made twice, with Refine and without. After each step: the same volume and area, a solid that is right, no
face over the end of its surface, and the same next cut. At the end every step is computed once more, and once more
without Refine. The last part is one whose pieces must still be merged.

The plain FreeCAD 1.1.4 and older builds of Fission 180 have the fault, and only the compiled part can cure it: there it is not
tried ("SKIP"). FISSION180_SEAM_WALLS=1 runs it all the same.

Prints "seam walls OK|BAD|SKIP <what>" per check and "seam walls done <n>, <failed> failed" at the end."""

import math
import os

import FreeCAD as App
import Part

from Fission180Tests.headless.core_patches_check import built, patched

V = App.Vector
SINCE = "2026/12/30 12:00"
_checks = {"n": 0, "bad": 0}


def _print(ok, what):
    _checks["n"] += 1
    _checks["bad"] += not ok
    print("seam walls %s %s" % ("OK" if ok else "BAD", what), flush=True)


# -- the steps ------------------------------------------------------------------------------------------------
def _sketch(body, plane, up=0.0):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    origin = [one for one in body.Origin.OriginFeatures if one.Role == plane]
    sketch.AttachmentSupport, sketch.MapMode = [(origin[0], "")], "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, up), App.Rotation())
    return sketch


def _oval(sketch, x, y, a, b):
    """An ellipse with its long axis along X (a > b), or a circle."""
    middle = V(x, y, 0)
    if a == b:
        sketch.addGeometry(Part.Circle(middle, V(0, 0, 1), a))
    else:
        sketch.addGeometry(Part.Ellipse(middle + V(a, 0, 0), middle + V(0, b, 0), middle))


def loft(body, *ovals):
    sketches = []
    for up, x, a, b in ovals:
        sketches.append(_sketch(body, "XY_Plane", up))
        _oval(sketches[-1], x, 0, a, b)
    step = body.newObject("PartDesign::AdditiveLoft", "Loft")
    step.Profile, step.Sections = sketches[0], sketches[1:]
    return step


def tapered(body, a, b, degrees):
    sketch = _sketch(body, "XY_Plane")
    _oval(sketch, 0, 0, a, b)
    step = body.newObject("PartDesign::Pad", "Pad")
    step.Profile, step.Length, step.TaperAngle = sketch, 20, degrees
    return step


def sweep(body, a, b, bend):
    sketch, path = _sketch(body, "XY_Plane"), _sketch(body, "XZ_Plane")
    _oval(sketch, 0, 0, a, b)
    curve = Part.BSplineCurve()
    points = [V(0, 0, 0), V(bend * 0.3, 10, 0), V(bend, 22, 0)]
    curve.interpolate(points, InitialTangent=V(0, 1, 0), FinalTangent=V(0.2, 1, 0))
    path.addGeometry(curve)
    step = body.newObject("PartDesign::AdditivePipe", "Sweep")
    step.Profile, step.Spine = sketch, path
    return step


def _round(body, kind, x, y, r, length):
    sketch = _sketch(body, "XY_Plane")
    _oval(sketch, x, y, r, r)
    step = body.newObject("PartDesign::" + kind, kind)
    step.Profile, step.Length, step.SideType = sketch, length, "Symmetric"
    return step


def pocket(body, x, y, r):
    return _round(body, "Pocket", x, y, r, 100)


def pad(body, x, y, r, length):
    return _round(body, "Pad", x, y, r, length)


def groove(body, inner, low, high):
    sketch = _sketch(body, "XZ_Plane")
    corners = [V(inner, low, 0), V(30, low, 0), V(30, high, 0), V(inner, high, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    step = body.newObject("PartDesign::Groove", "Groove")
    axis = [one for one in body.Origin.OriginFeatures if one.Role == "Z_Axis"]
    step.Profile, step.ReferenceAxis, step.Angle = sketch, (axis[0], [""]), 360
    return step


def _halves(shape, turn):
    """The same part, cut by an upright plane through the middle and joined again, as a design has it that was built of
    halves: its walls are in pieces."""
    halves = []
    for side in (0, -80):
        half = Part.makeBox(160, 80, 160, V(-80, side, -80))
        half.Placement = App.Placement(V(), App.Rotation(V(0, 0, 1), turn))
        halves.append(shape.common(half))
    return halves[0].fuse(halves[1])


def _taper(low, high, start=0.0):
    """An oval, 15 by 10 mm at the height 0, that gets narrower by 10 degrees; its seam at the angle `start` (radians)."""
    rings = []
    for z in (low, high):
        less = z * math.tan(math.radians(10))
        oval = Part.Ellipse(V(15 - less, 0, z), V(0, 10 - less, z), V(0, 0, z))
        rings.append(Part.Wire(oval.toShape(start, start + 2 * math.pi)))
    return Part.makeLoft(rings, True, True)


def two_ovals(start, x, y, r):
    """One on the other, each on a surface of its own; the upper one's reaches past the part, has its seam elsewhere, and
    is in pieces that meet where the lower one's seam ends. A round notch from the height 2 on, near that place."""
    upper = _taper(1.4, 8.6, start).common(Part.makeBox(80, 80, 6, V(-40, -40, 2)))
    upper = upper.cut(Part.makeCylinder(r, 8, V(x, y, 1)))
    return _taper(0, 2).fuse(_halves(upper, 0)).Solids[0]


# -- what is looked at -------------------------------------------------------------------------------------------
def _over(shape):
    """How far a face of `shape` runs over the end of its surface."""
    far = 0.0
    for face in shape.Faces:
        surface = face.Surface
        if isinstance(surface, Part.BSplineSurface):
            u0, u1, v0, v1 = surface.bounds()
            a0, a1, b0, b1 = face.ParameterRange
            if not surface.isUPeriodic():
                far = max(far, u0 - a0, a1 - u1)
            if not surface.isVPeriodic():
                far = max(far, v0 - b0, b1 - v1)
    return far


def _near(one, other):
    return (
        one.isValid()
        and len(one.Solids) == len(other.Solids)
        and abs(one.Volume - other.Volume) < 1e-4 * abs(other.Volume)
        and abs(one.Area - other.Area) < 1e-4 * other.Area
    )


def _text(shape, right):
    if shape.isNull():
        return "nothing"
    return "%.3f mm3, right %.3f, valid %s" % (shape.Volume, right.Volume, shape.isValid())


def _part(name, *calls, base=None, faces=None):
    """A part of these steps, with Refine and beside it without."""
    doc = App.newDocument("SeamWalls")
    chains = []
    for refine in (True, False):
        body, chain = doc.addObject("PartDesign::Body", "Body"), []
        if base is not None:
            stands = doc.addObject("Part::Feature", "Base")
            stands.Shape = base()  # (made anew: a bad Refine spoils the base too, and the twin on it)
            body.BaseFeature = stands
        for call, *numbers in calls:
            step = call(body, *numbers)
            step.Refine = refine
            doc.recompute()
            chain.append(step)
        chains.append(chain)
    for number, (step, twin) in enumerate(zip(*chains), 1):
        got, right, what = step.Shape, twin.Shape, "%s: step %d, %s" % (name, number, step.Name.rstrip("0123456789"))
        _print("Invalid" not in twin.State and right.isValid() and right.Volume > 0, what + ": it can be made")
        far = _over(got)
        _print(_near(got, right) and far < 1e-6, "%s: %s, over its end %.4f" % (what, _text(got, right), far))
        cutter = Part.makeBox(80, 80, 80, V(-40, -40, right.BoundBox.Center.z + 0.37))
        cut, wanted = got.cut(cutter), right.cut(cutter)
        _print(_near(cut, wanted), "%s: the next cut: %s" % (what, _text(cut, wanted)))
    if faces is not None:
        found = [len(chain[-1].Shape.Faces) for chain in chains]
        _print(found == faces, "%s: faces merged and not merged %s, right %s" % (name, found, faces))
    for how in ("computed again", "without Refine"):
        for step in chains[0]:
            if how == "without Refine":
                step.Refine = False
            step.touch()
        doc.recompute()
        off = [step.Name for step, twin in zip(*chains) if not _near(step.Shape, twin.Shape)]
        _print(not off, "%s: %s: %s" % (name, how, off or "the same"))
    App.closeDocument(doc.Name)


def halved():
    """An oval that gets narrower, in halves that meet beside the seam."""
    doc = App.newDocument("SeamWallsBase")
    step = loft(doc.addObject("PartDesign::Body", "Body"), (0, 0, 11, 7), (20, 0, 9, 6))
    step.Refine = False
    doc.recompute()
    shape = step.Shape
    App.closeDocument(doc.Name)
    return _halves(shape, 60).Solids[0]


def main():
    if os.environ.get("FISSION180_SEAM_WALLS") != "1" and not (patched() and built(SINCE)):
        print("seam walls SKIP: a program without this part of #81", flush=True)
        print("seam walls done 0, 0 failed", flush=True)
        return
    for name, numbers in (("two ovals", (-0.39, 14.65, -3, 2)), ("two ovals, a quarter on", (-1.96, 15, -5, 4.99))):
        _part(name, (pocket, -5, 0, 2), (pocket, 5, 1, 2), base=lambda: two_ovals(*numbers))
        _part(name + ", a pad", (pad, -5, 0, 2, 24), base=lambda: two_ovals(*numbers))
    three = (0, 0, 11, 7), (10, 2, 9.5, 8), (20, 2, 10.5, 9)
    _part("a loft", (loft,) + three, (pocket, 9.5, -4.2, 3), (groove, 6, 7.2, 10.9))
    _part("a loft, two pockets", (loft, (0, 0, 13, 7.5), (20, 0, 11.4, 6.8)), (pocket, 10.8, -3, 1.6), (pocket, -8, 0, 3))
    _part("a tapered pad", (tapered, 12, 8, -5), (pocket, 11, 1, 3), (groove, 7, 7, 10))
    _part("a sweep", (sweep, 9, 7, 5), (pocket, 9, 1, 3), (groove, 6, 7, 10))
    _part("pieces that must be merged", (pocket, 11, 0, 3), base=halved, faces=[4, 8])
    print("seam walls done %d, %d failed" % (_checks["n"], _checks["bad"]), flush=True)
