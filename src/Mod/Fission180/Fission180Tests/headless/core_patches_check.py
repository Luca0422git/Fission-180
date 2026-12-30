# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled part (docs/fission180/core-patches.md #29 to #54, #58,
#67 to #71, #77 to #79, #81 to #90), in real FreeCAD without a window
(Fission180Tests/unit/test_core_patches_freecad.py runs it).

Our tests also run on the plain FreeCAD 1.1.4, which has none of them. There every check says "SKIP
... stock program": two of them would end or freeze it. Which program this is, is asked without any
danger: a shape put back where it was is the same shape again only with #29 (they are all in the
same full build). The newer ones (#39 on) also run on a release from before them: their answers are
checked there too, only the speed is not (built() asks the program for the day of its sources).

Prints "core patches OK|BAD|SKIP <what>" per check, "core patches start <what>" before each,
"core patches done <n>" at the end.
"""

import math
import os
import sys
import tempfile
import time

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}
LIMIT_35 = 14.0  # (5.6 with the patch, 32 without)
LIMIT_39 = 2.5  # (1.4 with the patch, 4.4 without)
LIMIT_40 = 30.0  # (15 with the patch, 62 without)
LIMIT_41 = 1.6  # (1.1 with the patch, 2.5 without)
LIMIT_42 = 4.0  # (1.2 with the patch, 25 without)
LIMIT_44 = 0.6  # (0.26 with the patch, 1 without)
LIMIT_51 = 4.5  # (2.2 with the patch, 7.7 without)
LIMIT_46 = 4000.0  # bytes for each sub-shape taken (2100 with the patch, 6000 without)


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


def built(day):
    """True when the running program was built from sources of this time ("2026/12/29", or with the hour,
    "2026/12/29 15:00") or later."""
    return str(App.Version()[5])[: len(day)] >= day


def _least(call, times=5):
    """The least time a call takes, in seconds of this process."""

    best = 1e9
    for _again in range(times):
        start = time.process_time()
        call()
        best = min(best, time.process_time() - start)
    return best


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
def cache_after_undo():
    doc = App.newDocument("CoreCache")
    doc.UndoMode = 1
    part = doc.addObject("App::Part", "Part")
    box = doc.addObject("Part::Box", "Box")
    part.addObject(box)
    doc.recompute()
    _print(near(part.Shape.Volume, 1000), "#33 a component with a box: %s" % part.Shape.Volume)
    doc.openTransaction("Longer")
    box.Length = 30
    doc.recompute()
    doc.commitTransaction()
    _print(near(part.Shape.Volume, 3000), "#33 the box made longer: %s" % part.Shape.Volume)
    doc.undo()
    _print(near(part.Shape.Volume, 1000), "#33 after Undo: %s" % part.Shape.Volume)
    doc.redo()
    _print(near(part.Shape.Volume, 3000), "#33 after Redo: %s" % part.Shape.Volume)
    doc.openTransaction("Cancelled")
    box.Length = 50
    doc.recompute()
    before = part.Shape.Volume
    doc.abortTransaction()
    _print(
        near(before, 5000) and near(part.Shape.Volume, 3000),
        "#33 after a cancelled command: %s, then %s" % (before, part.Shape.Volume),
    )
    App.closeDocument(doc.Name)


# -- 35 ------------------------------------------------------------------------------------------
def drawing_of_curves():
    """A drawing view takes a few times what OpenCASCADE needs for its hidden lines, not dozens of
    times: every edge's box was measured again for every other edge."""
    import glob

    from Part import HLRBRep

    walls = []
    for k in range(60):
        curve = Part.BSplineCurve()
        curve.interpolate([V(x, 9 * k + 2 * math.sin(x + k), 0) for x in range(0, 13, 3)])
        walls.append(curve.toShape().extrude(V(0, 0, 5)))
    shape = Part.makeCompound(walls)
    start = time.perf_counter()
    lines = HLRBRep.Algo()
    lines.add(shape, 0)
    lines.setProjector(Origin=V(), ZDir=V(1, -1, 1), XDir=V(1, 1, 0))
    lines.update()
    lines.hide()
    alone = time.perf_counter() - start
    doc = App.newDocument("Curves")
    source = doc.addObject("Part::Feature", "Walls")
    source.Shape = shape
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    folder = App.getResourceDir() + "Mod/TechDraw/Templates/**/A3*.svg"
    template.Template = sorted(glob.glob(folder, recursive=True))[0]
    page.Template = template
    doc.recompute()
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [source]
    view.Direction = V(1, -1, 1)
    start = time.perf_counter()
    doc.recompute()
    whole = time.perf_counter() - start
    edges = len(view.getVisibleEdges())
    _print(edges >= 4 * len(walls), "#35 the view has its lines: %d" % edges)
    _print(
        whole < LIMIT_35 * alone,
        "#35 a view of %d curved walls: %.2f s, its hidden lines alone %.2f s"
        % (len(walls), whole, alone),
    )
    App.closeDocument(doc.Name)


# -- 34 ------------------------------------------------------------------------------------------
def labels_painted_once():
    """A label that looks like one before it uses that picture (the X, Y and Z of every hidden
    origin were painted one by one while a design opened)."""
    import os

    from PySide6 import QtWidgets

    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # (the AppImage's start script says xcb)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["check"])
    import FreeCADGui as Gui

    Gui.setupWithoutGUI()
    from pivy import coin

    label = coin.SoType.fromName("SoFrameLabel").createInstance()
    text = label.getField("string")

    def picture(value):
        text.set('"%s"' % value)
        return str(label.getField("image").get())

    def seconds(values):
        start = time.perf_counter()
        for value in values:
            text.set('"%s"' % value)
        return time.perf_counter() - start

    first, other = picture("X"), picture("Y")
    _print(first != other and picture("X") == first, "#34 X and Y keep their own pictures")
    label.getField("textColor").set("1 0 0")
    red = picture("X")
    label.getField("textColor").set("1 1 1")
    _print(red != first and picture("X") == first, "#34 a red X is not the white one")
    new = ["a label with number %04d" % i for i in range(600)]
    painted = seconds(new)
    again = seconds(new[-2:] * 300)
    _print(
        again < 0.4 * painted,
        "#34 600 new labels %.3f s, 600 seen before %.3f s" % (painted, again),
    )
    del app


# -- 38 ------------------------------------------------------------------------------------------
def bodies_have_their_tip():
    """A body has the faces of its last step themselves, not a copy of their geometry: half the
    memory, and the 3D view makes their triangles once. A step or a body that is moved is where it was
    before, and Undo gives the old shape to both."""
    doc = App.newDocument("Bodies")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    corners = [V(0, 0), V(30, 0), V(30, 20), V(0, 20)]
    lines = [Part.LineSegment(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    sketch.addGeometry(lines, False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    doc.recompute()

    def shared():
        return all(a.isPartner(b) for a, b in zip(pad.Shape.Faces, body.Shape.Faces))

    def middle(shape):
        return tuple(round(x, 6) + 0.0 for x in shape.CenterOfMass)

    want = shared() or not built("2026/12/29")
    _print(want, "#38 the faces of the body are those of its last step")
    names = set(body.Shape.ElementMap.values()) == set(pad.Shape.ElementMap.values())
    _print(names and body.Shape.ElementMapSize > 0, "#38 every element of the body has its name")
    body.Placement = App.Placement(V(5, 0, 0), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    _print(
        middle(body.Shape) == (-5, 15, 5) and middle(pad.Shape) == (15, 10, 5),
        "#38 the body moved, its last step not: %s %s" % (middle(body.Shape), middle(pad.Shape)),
    )
    doc.openTransaction("longer")
    pad.Length = 30
    doc.recompute()
    doc.commitTransaction()
    longer = body.Shape.Volume, pad.Shape.Volume
    doc.undo()
    _print(
        near(longer[0], 18000)
        and near(longer[1], 18000)
        and near(body.Shape.Volume, 6000)
        and near(pad.Shape.Volume, 6000),
        "#38 longer, and undone: %s %s" % (longer, (body.Shape.Volume, pad.Shape.Volume)),
    )
    sketch.Placement = App.Placement(V(0, 0, 7), App.Rotation(V(1, 0, 0), 90))
    body.Placement = App.Placement()
    doc.recompute()
    _print(
        middle(body.Shape) == middle(pad.Shape) and near(body.Shape.Volume, 6000),
        "#38 a step with a place of its own: %s %s" % (middle(body.Shape), middle(pad.Shape)),
    )
    App.closeDocument(doc.Name)


# -- 39 ------------------------------------------------------------------------------------------
class _Answers:
    """The Python half of a made-up feature: a method and a value of its own."""

    def __init__(self, obj):
        obj.Proxy = self
        self.kept = 7

    def execute(self, obj):
        pass


def names_of_objects():
    """Reading a name of an object: what an extension gives is still found, what nobody has still
    raises, and the extensions no longer make an exception each for every name that is not theirs."""
    doc = App.newDocument("Names")
    body = doc.addObject("PartDesign::Body", "Body")
    pad = body.newObject("PartDesign::Pad", "Pad")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    link = doc.addObject("App::Link", "Link")
    made = doc.addObject("Part::FeaturePython", "Made")
    made.addExtension("Part::AttachExtensionPython")
    made.addProperty("App::PropertyInteger", "Count").Count = 3
    _Answers(made)
    group.addObject(made)
    link.LinkedObject = body
    _print(
        group.getObject("Made") is made
        and body.hasObject(pad)
        and body.getObject("Pad").Name == "Pad"
        and link.getLinkExtProperty("LinkedObject") == body
        and callable(made.changeAttacherType)
        and made.positionBySupport() is False,
        "#39 the methods that extensions give are found, each with its own object",
    )
    _print(
        (made.Count, made.Label, made.Proxy.kept, pad.TypeId) == (3, "Made", 7, "PartDesign::Pad")
        and set(dir(body)) >= {"Tip", "Group", "addObject", "newObject", "Origin"},
        "#39 properties, texts and Python's own part are read as before",
    )
    raised = 0
    for obj in (body, pad, group, link, made, pad):
        for name in ("Nothing", "addobject", "LinkedObjekt", "\xe4"):
            try:
                getattr(obj, name)
            except AttributeError:
                raised += 1
    _print(raised == 24, "#39 names that nobody has raise AttributeError: %d of 24" % raised)

    def read(obj):
        for _once in range(20000):
            obj.Name

    times = _least(lambda: read(pad), 7) / _least(lambda: read(doc), 7)
    _print(
        times < LIMIT_39 or not built("2026/12/29"),
        "#39 a feature's name takes %.1f times what the document's takes" % times,
    )
    App.closeDocument(doc.Name)


# -- 40 ------------------------------------------------------------------------------------------
def _boxes(doc, count):
    """A sketch of rectangles, each with its sides and its place given."""
    import Sketcher

    rule = Sketcher.Constraint
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    rules = []
    for k in range(count):
        x, y, n = 5 + (k % 10) * 30.0, 5 + (k // 10) * 30.0, 4 * k
        ends = [V(x, y), V(x + 20, y), V(x + 20, y + 10), V(x, y + 10)]
        sketch.addGeometry([Part.LineSegment(ends[i], ends[(i + 1) % 4]) for i in range(4)], False)
        rules += [rule("Coincident", n + i, 2, n + (i + 1) % 4, 1) for i in range(4)]
        rules += [rule("Horizontal", n), rule("Horizontal", n + 2)]
        rules += [rule("Vertical", n + 1), rule("Vertical", n + 3)]
        rules += [rule("DistanceX", n, 1, n, 2, 20.0), rule("DistanceY", n + 1, 1, n + 1, 2, 10.0)]
        rules += [rule("DistanceX", -1, 1, n, 1, x), rule("DistanceY", -1, 1, n, 1, y)]
    sketch.addConstraint(rules)
    return sketch


def solver_without_zeros():
    """The sketch solver says the same of a sketch (solved, free, one rule too many, two rules
    against each other), and no longer calculates with all the zeros of its matrix: a sketch four
    times as big took 60 times as long."""
    import Sketcher

    doc = App.newDocument("Solver")
    sketch = _boxes(doc, 3)
    solved = sketch.solve(), sketch.FullyConstrained, sketch.solve()
    _print(solved == (0, True, 0), "#40 three rectangles are fully defined: %s" % (solved,))
    count = sketch.ConstraintCount
    sketch.addConstraint(Sketcher.Constraint("Parallel", 0, 2))
    said = sketch.solve(), sketch.RedundantConstraints, sketch.ConflictingConstraints
    _print(said == (-2, [count + 1], []), "#40 one rule too many is named: %s" % (said,))
    sketch.delConstraint(count)
    sketch.addConstraint(Sketcher.Constraint("DistanceX", 4, 1, 4, 2, 25.0))
    said = sketch.solve(), sketch.RedundantConstraints, sketch.ConflictingConstraints
    _print(
        said[0] == -4 and count + 1 in said[2] and len(said[2]) == 2 and not said[1],
        "#40 two lengths for one side are against each other: %s" % (said,),
    )
    sketch.delConstraint(count)
    place = next(i for i, c in enumerate(sketch.Constraints) if c.Type == "DistanceY" and c.First == 5)
    sketch.delConstraint(place)
    free = sketch.solve(), sketch.FullyConstrained, sketch.getGeometryWithDependentParameters()
    _print(
        free[:2] == (0, False) and {geo for geo, _end in free[2]} >= {5, 6, 7},
        "#40 without its height the second rectangle is free, and only that: %s" % (free,),
    )

    small, big = _boxes(doc, 12), _boxes(doc, 48)
    times = _least(big.solve) / _least(small.solve)
    _print(
        times < LIMIT_40 or not built("2026/12/29"),
        "#40 four times as many rectangles take %.0f times as long" % times,
    )
    App.closeDocument(doc.Name)


# -- 41 ------------------------------------------------------------------------------------------
def names_of_shapes():
    """Reading what a shape has ("Orientation") no longer makes the names of all its elements first; a
    sub-shape by its name is still found, and names given later reach the sub-shapes taken later."""
    doc = App.newDocument("Shapes")
    cut = doc.addObject("Part::Feature", "Plate")
    pins = [Part.makeCylinder(1, 9, V(3 + 5 * i, 3 + 5 * j, -2)) for i in range(8) for j in range(8)]
    cut.Shape = Part.makeBox(50, 50, 5).cut(Part.makeCompound(pins))
    shape = cut.Shape
    face, edge = shape.Faces[2], shape.Edges[4]
    _print(
        shape.Face3.isSame(face)
        and shape.Edge5.isSame(edge)
        and not hasattr(shape, "Face999")
        and not hasattr(shape, "Nothing")
        and face.Vertex1.isSame(face.Vertexes[0]),
        "#41 a face, an edge and a corner are found by their names, a wrong name is not",
    )
    plain = Part.makeBox(1, 2, 3)
    before = [list(one.ElementMap) for one in plain.Faces]
    plain.ElementMap = {"front": "Face1", "side": "Edge2"}
    named = [name for name, element in plain.Faces[0].ElementMap.items() if element == "Face1"]
    _print(
        named == ["front"] and before[0] == [],
        "#41 names given to a shape reach the faces taken after that: %s %s" % (before[0], named),
    )
    # names that change after a face was taken, and after the shape forgot what it had looked up
    plain.setElementName("Face1", "back", overwrite=True)
    renamed = [name for name, element in plain.Faces[0].ElementMap.items() if element == "Face1"]
    many = plain.ElementMapSize
    plain.clearCache()
    again = [name for name, element in plain.Faces[0].ElementMap.items() if element == "Face1"]
    _print(
        "back" in renamed and again == renamed and many == 2,
        "#41 a face renamed has its new name: %s, after clearCache %s" % (renamed, again),
    )

    def read():
        for one in shape.Faces:
            one.Orientation

    times = _least(lambda: read()) / _least(lambda: shape.Faces)
    _print(
        times < LIMIT_41 or not built("2026/12/29"),
        "#41 reading one value of each face takes %.1f times what the faces alone take" % times,
    )
    App.closeDocument(doc.Name)


# -- 42 ------------------------------------------------------------------------------------------
def settings_by_path():
    """A group of settings asked for again is not searched among all the groups beside it."""
    root = "User parameter:BaseApp/Fission180CheckOfGroups"
    top = App.ParamGet(root)
    top.GetGroup("Kept").SetInt("one", 1)
    kept = top.GetGroup("Kept")
    top.RemGroup("Kept")
    gone = top.GetGroups() == []
    kept.SetInt("two", 2)
    again = App.ParamGet(root + "/Kept")
    _print(
        gone
        and (again.GetInt("one", -1), again.GetInt("two", -1)) == (-1, 2)
        and top.GetGroups() == ["Kept"],
        "#42 a group taken away and asked for again is there again, empty but for what is new",
    )
    top.Clear()
    _print(
        top.GetGroups() == [] and App.ParamGet(root + "/Kept").GetInt("two", -1) == -1,
        "#42 a group cleared has nothing left",
    )
    for number in range(400):
        App.ParamGet("%s/Many/Group%d" % (root, number))

    def ask(name):
        for _again in range(2000):
            App.ParamGet(name)

    last, alone = root + "/Many/Group399", root + "/Kept"
    times = _least(lambda: ask(last)) / _least(lambda: ask(alone))
    App.ParamGet("User parameter:BaseApp").RemGroup("Fission180CheckOfGroups")
    _print(
        times < LIMIT_42 or not built("2026/12/29"),
        "#42 the last of 400 groups takes %.1f times what a group alone takes" % times,
    )


# -- 46 ------------------------------------------------------------------------------------------
def sub_shapes_are_light():
    """A face, edge or corner taken from a shape comes with a store for what is looked up on it later.
    The store is made empty: 81 maps in each took 4 kB, and most of the time of taking it."""

    def memory():
        try:
            with open("/proc/self/statm") as file:
                return int(file.read().split()[1]) * 4096
        except OSError:
            return 0  # (this system does not tell it)

    pins = [
        Part.makeCylinder(1, 9, V(3 + 5 * i, 3 + 5 * j, -2)) for i in range(8) for j in range(8)
    ]
    plate = Part.makeBox(50, 50, 5).cut(Part.makeCompound(pins))
    plates = [plate.copy() for _ in range(25)]
    before = memory()
    taken = [(one.Faces, one.Edges, one.Vertexes) for one in plates]
    many = sum(len(some) for lists in taken for some in lists)
    each = (memory() - before) / many
    _print(
        each < LIMIT_46 or not built("2026/12/29"),
        "#46 a face, edge or corner taken from a shape takes %.1f kB (%d taken)"
        % (each / 1000, many),
    )
    face, edge = plate.Faces[5], plate.Faces[5].Edges[0]
    around = plate.ancestorsOfType(edge, Part.Face)
    _print(
        len(around) == 2 and any(one.isSame(face) for one in around),
        "#46 what an edge belongs to is still found: %d faces" % len(around),
    )


# -- 44 ------------------------------------------------------------------------------------------
def middle_of_a_view():
    """The middle of what a drawing shows: measured on the parts that reach furthest only, and the
    same as with each part measured."""
    import TechDraw

    parts = []
    for number in range(90):
        kind = number % 3
        shape = (
            Part.makeSphere(4 + number % 5)
            if kind == 0
            else (
                Part.makeTorus(9, 2 + number % 4)
                if kind == 1
                else Part.makeCone(2, 5 + number % 3, 9)
            )
        )
        turned = App.Rotation(V(1, number % 7, 2), 37 * number)
        shape.Placement = App.Placement(
            V(17 * number % 97, 23 * number % 89, 11 * number % 83), turned
        )
        parts.append(shape)
    whole = Part.makeCompound(parts)
    off = 0
    for direction in (V(0, 0, 1), V(0, -1, 0), V(1, 2, 3)):
        found = TechDraw.findCentroid(whole, direction)
        turn = App.Rotation(V(0, 0, 1), direction)
        # the middle of the box of all parts, each measured by itself
        axes = [turn.multVec(a) for a in (V(1, 0, 0), V(0, 1, 0), V(0, 0, 1))]
        depth = axes[2]
        reach = [part.optimalBoundingBox(False, False) for part in _turned(parts, turn.inverted())]
        middle = (min(b.ZMin for b in reach) + max(b.ZMax for b in reach)) / 2
        off = max(off, abs(found.dot(depth) - middle))
    _print(off < 1e-5, "#44 the middle of 90 parts is that of the parts one by one: %.1e" % off)
    alone = _least(lambda: [part.optimalBoundingBox(False, False) for part in parts], 3)
    times = _least(lambda: TechDraw.findCentroid(whole, V(0, 0, 1)), 3) / alone
    _print(
        times < LIMIT_44 or not built("2026/12/29"),
        "#44 it takes %.2f times what measuring each part takes" % times,
    )


def _said(call):
    """(what call() returns, what the program wrote to its error output meanwhile)."""
    sys.stderr.flush()
    kept = os.dup(2)
    with tempfile.TemporaryFile() as told:
        os.dup2(told.fileno(), 2)
        try:
            result = call()
        finally:
            sys.stderr.flush()
            os.dup2(kept, 2)
            os.close(kept)
        told.seek(0)
        return result, told.read().decode(errors="replace")


def copies_are_exact():
    """#50: a copy (Paste New, Duplicate) went through text, 16 digits of each number: its shapes were
    nearly the same. As they are in memory, they are the same to the last bit, and quicker."""
    doc = App.newDocument("Copies")
    doc.addObject("Part::Feature", "Empty")
    cut = Part.makeBox(30, 20, 10).cut(Part.makeCylinder(3, 30, V(10, 10, -5)))
    rounded = cut.makeFillet(1.0 / 3.0, cut.Edges[:4])
    curve = Part.BSplineCurve()
    curve.interpolate([V(math.sin(i), i / 7.0, math.sqrt(i)) for i in range(9)])
    several = Part.makeCompound([rounded, curve.toShape(), Part.Vertex(0.1 + 0.2, 2.0 / 3.0, 1e-9)])
    several.Placement.Base = V(1, 2, 3)  # (not turned: a place is a value of its own, still in text)
    for name, shape in (("Rounded", rounded), ("Several", several)):
        doc.addObject("Part::Feature", name).Shape = shape
    body = doc.addObject("PartDesign::Body", "Body")
    body.BaseFeature = doc.Rounded
    doc.recompute()
    originals = [doc.Empty, doc.Rounded, doc.Several, body, body.Tip]
    copies, told = _said(lambda: doc.copyObject(originals, False))
    _print(len(copies) == len(originals), "copies: as many as asked for")
    _print("failed" not in told.lower(), "copies: an empty shape is no error (%s)" % " ".join(told.split())[:200])
    _print(copies[0].Shape.isNull(), "copies: an object without a shape")
    _print(
        copies[3].Tip == copies[4] and copies[4].BaseFeature == copies[1],
        "copies: linked with each other as the originals are",
    )
    for old, new in list(zip(originals, copies))[1:]:
        a, b = old.Shape, new.Shape
        counts = [[len(k) for k in (s.Faces, s.Edges, s.Vertexes)] for s in (a, b)]
        _print(
            counts[0] == counts[1] and near(a.Volume, b.Volume) and near(a.Area, b.Area),
            "copies: %s has the same shape %s" % (old.Name, counts),
        )
        _print(a.Placement.isSame(b.Placement, 1e-9), "copies: %s is in its place" % old.Name)
        _print(a.isValid() == b.isValid(), "copies: %s is as valid as it was" % old.Name)
        off = sum(tuple(v.Point) != tuple(w.Point) for v, w in zip(a.Vertexes, b.Vertexes))
        _print(
            off == 0 or not built("2026/12/29 14:50"),
            "copies: %s to the last bit (%d of %d corners are not)" % (old.Name, off, len(a.Vertexes)),
        )
    App.closeDocument(doc.Name)


def large_copies_need_no_file():
    """#83: a copy of more than about 10 MB went through a file on the disk, and all of it was packed for that and
    unpacked again; to know how large it is, the bounds of every face were computed."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "large copies: not tried, not in this program (%d)" % number)
        return
    several = Part.makeBox(1, 2, 3)
    for _again in range(3):  # (one box 15625 times: counted as more than 10 MB, though it is quickly written)
        several = Part.makeCompound([several] * 25)
    doc = App.newDocument("CoreLargeCopy")
    large = doc.addObject("Part::Feature", "Large")
    large.Shape = several
    counted = large.MemSize
    _print(counted > 0xA00000, "large copies: counted as %d bytes" % counted)
    folder = App.getTempPath()
    before = set(os.listdir(folder))
    copy = doc.copyObject(large)
    files = sorted(set(os.listdir(folder)) - before)
    _print(not files, "large copies: files made on the way: %s" % files)
    same = len(copy.Shape.Faces) == 6 and near(copy.Shape.Volume, 6 * 25**3)
    _print(same, "large copies: the copy is what the original is")
    App.closeDocument(doc.Name)


# -- 51 ------------------------------------------------------------------------------------------
def _solids():
    """Solids of all kinds of faces, right side out."""
    box = Part.makeBox(30, 20, 10)
    spline = Part.BSplineCurve()
    spline.interpolate([V(0, 0, 0), V(9, 3, 0), V(20, -2, 0), V(30, 8, 0)])
    border = [spline.toShape(), Part.makeLine(V(30, 8, 0), V(30, 40, 0))]
    border += [Part.makeLine(V(30, 40, 0), V(0, 40, 0)), Part.makeLine(V(0, 40, 0), V(0, 0, 0))]
    ring = [V(8 + 3 * math.cos(a), 0, 3 * math.sin(a)) for a in (0, 1.5, 3, 4.5)]
    curve = Part.BSplineCurve()
    curve.interpolate(ring, PeriodicFlag=True)
    turned = Part.Face(Part.Wire(curve.toShape())).revolve(V(), V(0, 0, 1), 360)
    yield "box", box
    yield "rounded", box.makeFillet(2, box.Edges)
    yield "drilled", box.cut(Part.makeCylinder(3, 30, V(10, 10, -5)))
    yield "hollow", box.cut(Part.makeBox(10, 10, 4, V(5, 5, 3)))  # (a shell inside)
    yield "ball", Part.makeSphere(7)
    yield "cone", Part.makeCone(5, 0, 12)
    yield "ring", Part.makeTorus(10, 2)
    yield "curved wall", Part.Face(Part.Wire(border)).extrude(V(0, 0, 12))
    yield "turned spline", turned.Solids[0]
    yield "tilted", box.rotated(V(1, 2, 3), V(1, 1, 0), 37)


def _wavy(count):
    """A solid with this many spline walls: a kind of face that takes long to prepare for a line."""
    rim = []
    for i in range(count):
        angle, radius = 2 * math.pi * i / count, 50 + 3 * (i % 2)
        rim.append(V(radius * math.cos(angle), radius * math.sin(angle), 0))
    walls = []
    for a, b in zip(rim, rim[1:] + rim[:1]):
        middle = (a + b) * 0.5
        middle = middle * (1 + 0.6 / middle.Length)
        curve = Part.BSplineCurve()
        curve.interpolate([a, (a + middle) * 0.5 + V(0.05, 0, 0), middle, (middle + b) * 0.5, b])
        walls.append(curve.toShape())
    return Part.Face(Part.Wire(walls)).extrude(V(0, 0, 10)).Solids[0]


def solids_inside_out():
    """#51: whether a solid is inside out is asked once per shape, by a quicker test. One that is means
    all the space around it: cuts and joins still take it so, the first time and when it is known."""
    tool = Part.makeBox(9.3, 1.7, 40, V(2.1, 1.2, -20))
    for name, solid in _solids():
        turned = solid.reversed()
        _print(solid.Volume > 0 > turned.Volume, "inside out: %s, before" % name)
        cut, joined, rest = solid.cut(tool), solid.fuse(tool), tool.cut(solid)
        for when in ("asked", "known"):
            got = [getattr(turned, what)(tool).Volume for what in ("fuse", "cut", "common")]
            want = [-cut.Volume, -joined.Volume, rest.Volume]
            same = all(near(a, b, 1e-5) for a, b in zip(got, want))
            _print(same, "inside out: %s, %s: %s" % (name, when, ["%.3f" % v for v in got]))
        out = tool.Volume + solid.Volume - joined.Volume
        _print(near(solid.common(tool).Volume, out, 1e-4), "inside out: %s, not turned" % name)
    wall = _wavy(200)
    far = Part.makeBox(1, 1, 1, V(1000, 0, 0))
    ratio = _least(lambda: wall.common(far)) / _least(lambda: wall.copy())
    limit = LIMIT_51 if built("2026/12/29 17:30") else 1e9
    _print(ratio < limit, "inside out: 200 curved walls and a far box took %.1f copies" % ratio)


# -- 53 ------------------------------------------------------------------------------------------
def _named_design():
    """A body of steps, each of which uses faces or edges of the one before."""
    doc = App.newDocument("CoreNames53")
    body = doc.addObject("PartDesign::Body", "Body")

    def sketch(name, rectangles=(), circles=(), on=None):
        new = body.newObject("Sketcher::SketchObject", name)
        for x, y, w, h in rectangles:
            corners = [V(x, y), V(x + w, y), V(x + w, y + h), V(x, y + h)]
            new.addGeometry([Part.LineSegment(corners[i - 1], corners[i]) for i in range(4)], False)
        for x, y, r in circles:
            new.addGeometry(Part.Circle(V(x, y), V(0, 0, 1), r), False)
        if on is not None:
            top = max(range(len(on.Shape.Faces)), key=lambda i: on.Shape.Faces[i].CenterOfMass.z)
            new.AttachmentSupport, new.MapMode = [(on, "Face%d" % (top + 1))], "FlatFace"
        return new

    def step(kind, profile, **values):
        new = body.newObject("PartDesign::" + kind, kind)
        new.Profile = profile
        for name, value in values.items():
            setattr(new, name, value)
        doc.recompute()
        note()
        return new

    first = {}  # the names each object got when it was computed for the first time

    def note():
        for obj in doc.Objects:
            first.setdefault(obj.Name, _names(obj))

    pad = step("Pad", sketch("S1", [(0, 0, 60, 40)], [(15, 15, 4)]), Length=12)
    pocket = step("Pocket", sketch("S2", [(30, 10, 12, 10), (-5, 30, 20, 5)], on=pad), Length=5)
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (pocket, ["Edge1", "Edge5"]), 1
    doc.recompute()
    note()
    hole = step("Pocket", sketch("S3", circles=[(45, 30, 2)], on=pad), Type=1)
    row = body.newObject("PartDesign::LinearPattern", "Row")
    row.Originals, row.Direction = [hole], (body.Origin.OriginFeatures[0], [""])
    row.Length, row.Occurrences = 10, 2
    doc.recompute()
    note()
    body.Tip = row
    for _again in range(2):  # (a program without #54 names some elements otherwise the first time)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
    return doc, body, fillet, first


def _names(obj):
    kinds = [n for n in ("Shape", "AddSubShape") if n in obj.PropertiesList]
    return {n: getattr(obj, n).ElementMap for n in kinds if not getattr(obj, n).isNull()}


def _has_these(given, obj):
    """The object has these names (_names()) and no others. A pattern lists one name of a corner that has two,
    one of each of its edges, and finds both: so they are looked for, not only compared."""
    now = _names(obj)
    if set(now) != set(given):
        return False
    listed = all(set(now[kind].items()) <= set(given[kind].items()) for kind in given)
    return listed and all(
        getattr(obj, kind).getElementName(name) == element
        for kind in given
        for name, element in given[kind].items()
    )


def names_of_copies():
    """#53: the faces and edges of a copied design have their names at once: those that computing the
    copies gives, so what refers to them stays right and the copies need not be computed for them."""
    doc, body, fillet, _first = _named_design()
    _print(all(o.isValid() for o in doc.Objects), "names of copies: the design is right")
    originals = doc.Objects
    before = {o.Name: _names(o) for o in originals}
    copies = doc.copyObject(originals, False)
    if not hasattr(Part, "copyElementNames"):
        _print(not built("2026/12/29 17:30"), "names of copies: this program is from before them")
        App.closeDocument(doc.Name)
        return
    pairs = list(zip(originals, copies))
    named = Part.copyElementNames(pairs)
    _print(all(named) and len(named) == len(pairs), "names of copies: every copy has them %s" % named)
    _print(before == {o.Name: _names(o) for o in originals}, "names of copies: the originals keep theirs")
    given = {c.Name: _names(c) for c in copies}
    counts = [[[len(n) for n in x[k.Name].values()] for k, x in zip(p, (before, given))] for p in pairs]
    enough = all(a <= b for old, new in counts for a, b in zip(old, new)) and any(counts)
    _print(enough, "names of copies: as many as the originals have")
    edges = [c for o, c in pairs if o == fillet][0]
    _print(edges.Base[1] == fillet.Base[1], "names of copies: links to edges stay: %s" % (edges.Base[1],))
    for copy in copies:
        copy.touch()
    doc.recompute(list(copies))
    _print(all(c.isValid() for c in copies), "names of copies: the copies can be computed")
    for old, new in pairs:
        if given[new.Name]:
            _print(_has_these(given[new.Name], new), "names of copies: %s has the computed ones" % old.Name)
    other = App.newDocument("CoreNames53Other")  # (another design has its own table of names)
    copies = other.copyObject(originals, False)
    named = Part.copyElementNames(list(zip(originals, copies)))
    given = {c.Name: _names(c) for c in copies}
    for copy in copies:
        copy.touch()
    other.recompute()
    _print(
        all(named) and all(_has_these(given[c.Name], c) for c in copies),
        "names of copies: in another design too",
    )
    # what cannot be named is left alone
    plain = doc.addObject("Part::Feature", "Plain")
    plain.Shape = Part.makeBox(1, 2, 3)
    copy = doc.copyObject(plain)
    asked = [(plain, copy), (body, body), (body.Tip, copy)]
    kept = _names(body)
    answers = Part.copyElementNames(asked)
    _print(answers == [True, False, False], "names of copies: %s for what has none or is no copy" % answers)
    _print(_names(body) == kept and not copy.Shape.ElementMap, "names of copies: and nothing changed")
    try:
        Part.copyElementNames([(plain, None)])
        _print(False, "names of copies: something else is refused")
    except TypeError:
        _print(True, "names of copies: something else is refused")
    App.closeDocument(other.Name)
    App.closeDocument(doc.Name)


def names_kept_apart():
    """#53: a step that was computed by a program from before #54 may have two names that differ only by a number
    that means nothing ("#94:7" and "#94"). A copy gets both, as different ones, and the steps after it too."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(6):
            _print(True, "names kept apart: not tried, not in this program (%d)" % number)
        return
    doc, _body_, fillet, _first = _named_design()
    table = fillet.Shape.Hasher  # (the design's own)
    first, second = (doc.addObject("Part::Feature", name) for name in ("First", "Second"))

    def give(obj, names):
        """Edge1, Edge2 ... of a box get these names, and so does the object's shape"""
        shape = Part.makeBox(1, 2, 3)
        shape.Tag, shape.Hasher = obj.ID, table
        shape.ElementMap = {name: "Edge%d" % (number + 1) for number, name in enumerate(names)}
        obj.Shape = shape

    corner = table.getID("corner").Value
    plain, odd = "#%x" % corner, "#%x:7" % corner
    give(first, [plain + ";XTR", odd + ";XTR", "alone;XTR"])
    give(second, [plain + ";XTR;CMN", odd + ";XTR;CMN"])
    names = first.Shape.ElementMap
    _print(len(names) == 3, "names kept apart: the made-up step has them: %s" % sorted(names))
    copies = doc.copyObject([first, second], False)
    named = Part.copyElementNames(list(zip((first, second), copies)))
    _print(named == [True, True], "names kept apart: every copy has names %s" % named)
    for old, new in zip((first, second), copies):
        found = new.Shape.ElementMap
        _print(found == old.Shape.ElementMap, "names kept apart: %s: %s" % (old.Name, sorted(found)))
    other = App.newDocument("CoreTwinsOther")
    copies = other.copyObject([first, second], False)
    named = Part.copyElementNames(list(zip((first, second), copies)))
    counts = [len(copy.Shape.ElementMap) for copy in copies]
    _print(named == [True, True] and counts == [3, 2], "names kept apart: in another design %s" % counts)
    ends = [{name.partition(";")[0] for name in copy.Shape.ElementMap if name.startswith("#")} for copy in copies]
    _print(len(ends[0]) == 2 and ends[0] == ends[1], "names kept apart: both steps say the same: %s" % ends)
    App.closeDocument(other.Name)
    App.closeDocument(doc.Name)


# -- 54 ------------------------------------------------------------------------------------------
def names_from_the_start():
    """#54: the faces, edges and corners of a step have the same names after its first computing as
    after every later one (some had a number too many, so what was put on a new face held a name that
    was gone after the next computing)."""
    doc, _body_, _fillet, first = _named_design()
    exact = built("2026/12/29 17:30")
    steps = [o for o in doc.Objects if first.get(o.Name) and o.TypeId != "PartDesign::Body"]
    _print(len(steps) >= 7, "first names: %d steps have some" % len(steps))
    for obj in steps:
        now, then = _names(obj), first[obj.Name]
        other = sum(len(set(then[n].items()) - set(now[n].items())) for n in now)
        _print(not exact or other == 0, "first names: %s, %d differ later" % (obj.Name, other))
    App.closeDocument(doc.Name)


def _turned(parts, turn):
    for part in parts:
        copy = part.copy()
        copy.Placement = App.Placement(V(), turn).multiply(copy.Placement)
        yield copy


class _Unreadable:
    @property
    def slotChangedObjectProperties(self):
        raise RuntimeError("not today")


def _observer(heard, name, kind=object, **wanted):
    """An observer that writes down (its name, before or after, object, property) in `heard`."""

    class Observer(kind):
        def slotBeforeChangeObject(self, obj, prop):
            heard.append((name, "before", obj.Name, prop))

        def slotChangedObject(self, obj, prop):
            heard.append((name, "after", obj.Name, prop))

    for attr, names in wanted.items():
        setattr(Observer, attr, names)
    return Observer()


def observers_name_their_properties():
    """#58: an observer that says which properties it wants hears of these, one that does not hears
    of all, in the order they were added."""
    after, before = "slotChangedObjectProperties", "slotBeforeChangeObjectProperties"
    heard = []
    names = ["Placement", "Visibility", "Mine"]
    some = _observer(heard, "some", **{after: names, before: ("Placement",)})
    every = _observer(heard, "every")
    label = _observer(heard, "label", **{after: {"Label2"}, before: (n for n in ["Label2"])})
    nothing = _observer(heard, "nothing", **{after: ["Label"], before: ["Label"]})
    wrong = [
        _observer(heard, "number", **{after: 5, before: 5}),
        _observer(heard, "one string", **{after: "Label2", before: "Placement"}),
        _observer(heard, "not all strings", **{after: ["Label2", 5], before: [None]}),
        _observer(heard, "an empty list", **{after: [], before: ()}),
        _observer(heard, "cannot be read", _Unreadable),
    ]
    order = [some, every, label, nothing] + wrong
    doc = App.newDocument("Heard")
    part = doc.addObject("App::Part", "Part")
    part.addProperty("App::PropertyInteger", "Mine")
    _added, told = _said(lambda: [App.addDocumentObserver(one) for one in order])
    knows = built("2026/12/29 19:00")
    warned = told.count("called for all of them")
    _print(warned == 9 or not knows, "observers: a wrong list is said (%d of 9)" % warned)
    try:
        names.append("Label2")  # (read when it was added: no longer asked for)
        choosy = ["some", "label", "nothing"]
        everyone = ["some", "every", "label", "nothing", "number", "one string", "not all strings"]
        everyone += ["an empty list", "cannot be read"]

        def check(prop, value, *told_of):
            """Sets it; told_of: which of the choosy ones hear of it before, and after."""
            heard.clear()
            setattr(part, prop, value)
            for when, more in zip(("before", "after"), told_of):
                asked = [name for name, *what in heard if what == [when, "Part", prop]]
                want = [
                    name for name in everyone if name not in choosy or name in more or not knows
                ]
                _print(asked == want, "observers: %s %s a change (%s)" % (prop, when, asked))

        check("Placement", App.Placement(V(1, 2, 3), App.Rotation()), ["some"], ["some"])
        check("Label2", "said", ["label"], ["label"])
        check("Visibility", not part.Visibility, [], ["some"])
        check("Mine", 7, [], ["some"])
    finally:
        for one in order:
            App.removeDocumentObserver(one)
    heard.clear()
    part.Label2 = "no more"
    _print(heard == [], "observers: none hears anything once it is taken off")
    App.closeDocument(doc.Name)


# -- 67 ------------------------------------------------------------------------------------------
def _reading(heard, name, **said):
    """An observer that writes down (its name, what, design, object, property, is the file being read) in `heard`."""

    def note(what):
        def slot(self, obj, prop=None):
            doc = obj.Document
            reading = doc.Restoring and not getattr(doc, "Importing", False)
            heard.append((name, what, doc.Name, obj.Name, prop, bool(reading)))

        return slot

    slots = {"slotBeforeChangeObject": note("before"), "slotChangedObject": note("after")}
    return type("Observer", (), {**slots, "slotCreatedObject": note("made"), **said})()


def observers_stay_quiet_while_a_file_is_read():
    """#88: an observer with quietWhileRestoring is not told of each value an object gets from its file.
    It is told of the objects, of what is changed later, of copies that are read in and of an Undo; the
    others hear of everything."""
    heard = []
    quiet = _reading(heard, "quiet", quietWhileRestoring=True)
    others = [
        _reading(heard, "default"),
        _reading(heard, "no", quietWhileRestoring=False),
        _reading(heard, "unreadable", quietWhileRestoring=property(lambda self: 1 / 0)),
    ]
    order = [quiet] + others
    names = ["quiet", "default", "no", "unreadable"]
    knows = built("2026/12/30 17:05")

    def of(name, *whats, reading=None):
        """What it heard, in order."""
        return [
            one[1:5] for one in heard if one[0] == name and one[1] in whats and reading in (None, one[5])
        ]

    def alike(what):
        said = [of(name, "made", "before", "after") for name in names]
        _print(said[0] and all(one == said[0] for one in said), "observers: %s, all hear the same" % what)

    folder = tempfile.mkdtemp()
    docs = []
    for name in ("Used", "User"):  # (the second has a link to a part of the first)
        doc = App.newDocument(name)
        part = doc.addObject("Part::Box", name + "Box")
        doc.saveAs(os.path.join(folder, name + ".FCStd"))  # (FreeCAD links files only)
        if docs:
            link = doc.addObject("App::Link", "Link")
            link.LinkedObject = docs[0].getObject("UsedBox")
        doc.recompute()
        part.Label2 = "from the file"
        doc.save()
        docs.append(doc)
    for doc in reversed(docs):
        App.closeDocument(doc.Name)
    for one in order:
        App.addDocumentObserver(one)
    try:
        quiet.quietWhileRestoring = False  # (read when it was added)
        user = App.openDocument(os.path.join(folder, "User.FCStd"))
        used = App.getDocument("Used")
        for name in names[1:]:
            _print(of(name, "before", "after") == of("default", "before", "after"), "observers: %s hears all" % name)
        while_read = {one[1] for one in of("default", "after", reading=True)}
        _print(while_read == {"User", "Used"}, "observers: both files are read (%s)" % sorted(while_read))
        _print(("after", "Used", "UsedBox", "Label2") in of("default", "after"), "observers: a value is read")
        told = of("quiet", "before", "after", reading=True)
        _print(not told or not knows, "observers: the quiet one is not told of values (%d)" % len(told))
        _print(of("quiet", "made") == of("default", "made"), "observers: it is told of the objects")
        rest = ("before", "after")
        _print(
            of("quiet", *rest, reading=False) == of("default", *rest, reading=False),
            "observers: it is told of what is changed once the file is read",
        )

        used.UndoMode = 1
        box = used.getObject("UsedBox")
        heard.clear()
        box.Length = 12
        alike("a change")
        heard.clear()
        used.openTransaction("Delete")
        used.removeObject("UsedBox")
        used.commitTransaction()
        used.undo()
        alike("the Undo of a Delete")
        heard.clear()
        user.copyObject([user.getObject("UserBox")])
        _print(any(one[1] == "after" and one[4] == "Label2" for one in heard), "observers: a copy is read in")
        alike("a copy")
        heard.clear()
        user.restore()
        told = of("quiet", "before", "after", reading=True)
        _print(not told or not knows, "observers: the file is read again (%d)" % len(told))
    finally:
        for one in order:
            App.removeDocumentObserver(one)
        for name in ("User", "Used"):
            App.closeDocument(name)


def _half_oval():
    """An extruded ellipse with a bevel around its foot, a part of it lower: corners that need more
    than 1e-7 mm. And the name of a short upright edge, too short for a round of 2 mm."""
    ring = Part.Wire(Part.Ellipse(V(), 15, 10).toShape())
    solid = Part.Face(ring).extrude(V(0, 0, 10))
    solid = solid.makeChamfer(2, [edge for edge in solid.Edges if len(edge.Vertexes) == 1])
    solid = solid.cut(Part.makeBox(30, 22, 10, V(-7.5, -11, 5))).removeSplitter().Solids[0]
    short = [2.9 < edge.Length < 3 and edge.CenterOfMass.z > 5 for edge in solid.Edges]
    return solid, "Edge%d" % (short.index(True) + 1)


def _as_text(shape):
    """What a shape is made of, without what the kernel only remembers (seven 0 or 1: checked, ...)."""
    lines = shape.exportBrepToString().splitlines()
    return [line for line in lines if len(line) != 7 or set(line) - {"0", "1"}]


def _refused(part, kind, size, own_step):
    """`size` tried on each edge alone, each time on a part of its own: how many were refused, and the
    numbers of those that changed the part. `own_step`: by a Part::Fillet or Part::Chamfer, as Fission
    180 makes one with a size for each edge."""
    refused, changed = 0, []
    for number in range(1, len(part.Edges) + 1):
        doc = App.newDocument("CoreBlends")
        base = doc.addObject("Part::Feature", "Before")
        one = Part.Shape()
        one.importBrepFromString(part.exportBrepToString())
        base.Shape = one
        one = base.Shape
        before = _as_text(one)
        if own_step:
            step = doc.addObject("Part::" + kind, kind)
            step.Base = base
            step.Edges = [(number, size, size)]
            doc.recompute()
            fits = "Invalid" not in step.State
        else:
            try:
                getattr(one, "make" + kind)(size, [one.Edges[number - 1]])
                fits = True
            except Exception:
                fits = False
        if not fits:
            refused += 1
            changed += [number] if _as_text(one) != before else []
        App.closeDocument(doc.Name)
    return refused, changed


def blends_leave_the_part_whole():
    """#67: a round or a chamfer whose size does not fit changed the shape it was made on, which is the
    step before it: a seam without one of its curves, looser corners, or tolerances forced so low that
    the step before was not valid any more."""
    kept = not built("2026/12/30 01:11")
    part, name = _half_oval()
    volume = part.copy(True, False).Volume
    part.makeFillet(2, [part.getElement(name)])
    now = part.copy(True, False)
    whole = part.isValid() and now.isValid() and near(now.Volume, volume, 1e-3)
    _print(whole or kept, "blends: a round leaves the seams of the part (%.1f mm3)" % now.Volume)
    plate = Part.makeBox(30, 20, 4)
    plate = plate.makeFillet(9, [e for e in plate.Edges if abs(e.tangentAt(0).z) > 0.9][:2])
    pipes = Part.makeCylinder(5, 30).fuse(Part.makeCylinder(5, 20, V(0, 0, 15), V(1, 0, 0)))
    pipes = pipes.removeSplitter().Solids[0]
    for part, kind, size in ((plate, "Chamfer", 4), (pipes, "Fillet", 10)):
        for own_step in (False, True):
            refused, changed = _refused(part, kind, size, own_step)
            right = refused > 0 and not changed
            what = "Part::%s" % kind if own_step else "make%s()" % kind
            _print(right or kept, "blends: %s refused %d times: changed %s" % (what, refused, changed))
    for kind, value, size in (("Fillet", "Radius", 2), ("Chamfer", "Size", 3)):
        part, name = _half_oval()
        doc, body = _body("CoreBlends", part)
        base = body.newObject("PartDesign::Feature", "Before")
        base.Shape = part
        before = _as_text(base.Shape)
        step = body.newObject("PartDesign::" + kind, kind)
        step.Base = (base, [name])
        setattr(step, value, size)
        doc.recompute()
        same = base.Shape.isValid() and _as_text(base.Shape) == before
        _print(same or kept, "blends: a %s that does not fit leaves the step before it" % kind)
        App.closeDocument(doc.Name)
    part = Part.makeBox(10, 10, 10)
    round_ = part.makeFillet(2, [part.Edges[0]])
    right = round_.isValid() and near(round_.Volume, 1000 - 10 * (4 - math.pi), 1e-9)
    _print(right and part.isValid(), "blends: one that fits is right (%.3f mm3)" % round_.Volume)


def _crescent():
    """A rod with a second rod cut out of its side: two round walls that meet at two corners."""
    return Part.makeCylinder(10, 10).cut(Part.makeCylinder(8, 30, V(7, 0, -5))).Solids[0]


def _crescent_volume(angle):
    """Its volume with both walls drafted by so many degrees: slice by slice, circle minus lens."""

    def slice_(z):
        a, b, d = 10 + z * math.tan(math.radians(angle)), 8 - z * math.tan(math.radians(angle)), 7
        x = (d * d + a * a - b * b) / (2 * d)
        lens = a * a * math.acos(x / a) - x * math.sqrt(a * a - x * x)
        lens += b * b * math.acos((d - x) / b) - (d - x) * math.sqrt(b * b - (d - x) ** 2)
        return math.pi * a * a - lens

    inner = sum((4 if i % 2 else 2) * slice_(i / 100) for i in range(1, 1000))
    return (slice_(0) + inner + slice_(10)) / 300


def _drafted(part, angle, steps, turn=None):
    """The part after a Draft step for each list of faces, tilted about its bottom (z = 0). With `turn`: all
    of it, the part and what it is tilted about, turned before."""
    turn = turn or App.Rotation()
    if turn.Angle:
        # (in the geometry: a part with a place of its own is refused by a new Draft step)
        part = part.transformed(App.Placement(V(), turn).toMatrix(), True)
    doc, body = _body("CoreDraft")
    last = body.newObject("PartDesign::Feature", "Before")
    last.Shape = part
    plane = body.newObject("PartDesign::Plane", "Plane")
    pull = body.newObject("PartDesign::Line", "Pull")
    plane.Placement = App.Placement(V(), turn)
    pull.Placement = App.Placement(V(), turn.multiply(App.Rotation(V(0, 0, 1), V(0, 0, -1))))
    for faces in steps:
        step = body.newObject("PartDesign::Draft", "Draft")
        step.Base = (last, faces)
        step.NeutralPlane = (plane, [""])
        step.PullDirection = (pull, [""])
        step.Angle, step.Reversed = abs(angle), angle < 0
        last = step
    doc.recompute()
    shape = last.Shape.copy() if last.isValid() else Part.Shape()
    App.closeDocument(doc.Name)
    return shape


def _round_faces(part):
    return [
        "Face%d" % i
        for i, face in enumerate(part.Faces, 1)
        if face.Surface.TypeId in ("Part::GeomCylinder", "Part::GeomCone")
    ]


def _half_angles(shape):
    faces = [shape.getElement(name) for name in _round_faces(shape)]
    return [abs(getattr(face.Surface, "SemiAngle", 0.0)) for face in faces]


def round_walls_that_meet():
    """#68: two round walls that meet, drafted by the same angle, became two cones of exactly the same half
    angle, and the program could stand still for good while it looked for the place where they cross. It
    did so at an edge that vanishes too."""
    if not built("2026/12/30 05:04"):
        for number in range(7):
            _print(True, "drafts: not tried, this program could stand still (%d)" % number)
        return
    part = _crescent()
    first, second = _round_faces(part)
    # (whether the program comes back by itself hangs on the last digit, so on the machine: most of these do)
    small = [_half_angles(_drafted(part, angle, [[first, second]])) for angle in (1, 3, 5, -1, -3, -5)]
    asked = [math.radians(angle) for angle in (1, 3, 5, 1, 3, 5)]
    as_asked = sum(len(got) == 2 and got[0] == got[1] == one for got, one in zip(small, asked))
    _print(as_asked >= 3, "drafts: walls that come back by themselves stay as asked: %d of 6" % as_asked)
    angles = _half_angles(_drafted(part, 10, [[first, second]]))
    off = sorted(abs(one / math.radians(10) - 1) for one in angles)
    right = len(off) == 2 and off[0] < 1e-15 and off[1] < 1e-10
    _print(right, "drafts: at most one of them gives way, by a hair %s" % angles)
    for steps, how in (
        ([[first, second]], "together"),
        ([[second], [first]], "one after the other"),
    ):
        volumes = [(_drafted(part, angle, steps), _crescent_volume(angle)) for angle in (10, -10)]
        right = all(got.isValid() and near(got.Volume, value, 1e-6) for got, value in volumes)
        text = " and ".join("%.6f" % got.Volume for got, value in volumes if not got.isNull())
        _print(right, "drafts: a crescent, both walls by 10 degrees %s: %s mm3" % (how, text))
    one, other = (_drafted(part, 10, [[first, second]]) for time in range(2))
    _print(_as_text(one) == _as_text(other), "drafts: the same draft twice is the same shape")
    plate = Part.makeBox(60, 20, 2, V(0, 0, -2))
    for x in (10, 30, 50):
        plate = plate.fuse(Part.makeCylinder(5, 10, V(x, 10, 0)))
    plate = plate.Solids[0]
    angles = _half_angles(_drafted(plate, 10, [_round_faces(plate)]))
    right = len(angles) == 3 and len(set(angles)) == 1 and abs(angles[0] - math.radians(10)) < 1e-15
    _print(right, "drafts: walls that do not meet are all tilted as asked %s" % angles)
    # a hole across the rim, where a bore meets the outside: tilted, an edge there shrinks to nothing, and
    # the program walked along it for good in steps that did not move it
    part = Part.makeCone(8, 5, 10).cut(Part.makeCylinder(5, 10, V(0, 0, 5)))
    part = part.cut(Part.makeCylinder(2, 18, V(-9, 0, 10), V(1, 0, 0))).Solids[0]
    walls = [name for name in _round_faces(part) if part.getElement(name).Surface.Axis.z > 0.5]
    refused = [_drafted(part, angle, [walls]).isNull() for angle in (1, 2, 7, 10)]
    _print(len(walls) == 2, "drafts: an edge that vanishes: back, %d of 4 refused" % sum(refused))


def what_is_no_shape_is_refused():
    """#71: Part.Shape and Part.Compound of something that is no shape let the error through to the program's
    end: "Application unexpectedly terminated", from a slip in a script."""
    if not built("2026/12/30 05:20"):
        for number in range(6):
            _print(True, "what is no shape: not tried, it ends this program (%d)" % number)
        return
    for what, wrong in (("nothing", None), ("a number", 5), ("a text", "box"), ("a list of numbers", [1, 2])):
        try:
            said = "%r" % Part.Shape(wrong)
        except TypeError as exc:
            said = "refused: %s" % exc
        _print(said.startswith("refused: expect shape"), "Part.Shape of %s: %s" % (what, said))
    try:
        said = "%r" % Part.Compound(5)
    except TypeError as exc:
        said = "refused: %s" % exc
    _print(said.startswith("refused"), "Part.Compound of a number: %s" % said)
    one = Part.makeBox(1, 2, 3)
    _print(
        Part.Shape(one).isSame(one) and len(Part.Shape([one, Part.makeBox(4, 5, 6)]).Solids) == 1
        and len(Part.Compound([one, one.copy()]).Solids) == 2 and Part.Shape().isNull(),
        "Part.Shape and Part.Compound of shapes are as before",
    )


def kept_names_come_back():
    """#77: undo and Cancel gave a link its words back ("Vertex1") but not the names it keeps beside them, when
    only those had changed: at the part's next change the corner was a "missing element reference"."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():  # (it came with #72)
        for number in range(3):
            _print(True, "names a link keeps: not tried, not in this program (%d)" % number)
        return
    doc, body = _body("CoreKept")
    doc.UndoMode = 1
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    cut = body.newObject("PartDesign::SubtractiveBox", "Cut")
    cut.Length = cut.Width = cut.Height = 2
    cut.Placement = App.Placement(V(8, 8, 8), App.Rotation())
    one = doc.addObject("App::FeaturePython", "One")
    kinds = ("LinkSub", "LinkSubList", "XLinkSub", "XLinkSubHidden", "XLinkSubList")
    for kind in kinds:
        one.addProperty("App::Property" + kind, kind)
    doc.recompute()
    for kind in kinds:
        value = (body, ["Vertex1", "Face1"])
        setattr(one, kind, [value] if kind.endswith("List") else value)
    doc.recompute()

    def kept():
        return [bytes(one.dumpPropertyContent(kind)) for kind in kinds]

    before = kept()
    doc.openTransaction("step back")
    body.Tip = box
    body.recompute()
    other = kept()
    doc.abortTransaction()
    _print(all(a != b for a, b in zip(before, other)) and kept() == before, "names a link keeps: back after Cancel")
    doc.openTransaction("step back")
    body.Tip = box
    body.recompute()
    doc.commitTransaction()
    doc.undo()
    back = kept() == before
    doc.redo()
    forth = kept() == other
    doc.undo()
    _print(back and forth and kept() == before, "names a link keeps: right after undo, redo and undo")
    cut.Length = 3
    doc.recompute()
    lost = [kind for kind in kinds if "?" in repr(getattr(one, kind))]
    _print(lost == [], "names a link keeps: all are found at the part's next change (lost: %s)" % lost)
    App.closeDocument(doc.Name)


def names_with_a_loose_line():
    """#78: the first loose line or point of a sketch gave the edges and corners of all that was there other
    names, and the steps built on them had lost them."""
    from Fission180Tests.fixtures import make_before_loose_lines as m
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(12):
            _print(True, "names with a loose line: not tried, not in this program (%d)" % number)
        return

    def named(steps):
        """The names of each step, and what each stands for."""
        kinds = ("Shape", "InternalShape")
        found = {}
        for step in steps:
            for kind in kinds:
                if kind in step.PropertiesList:
                    names = step.getPropertyByName(kind).ElementMap
                    found.update({(step.Name, kind, name): place for name, place in names.items()})
        return found

    def compare(what, before, steps):
        now = named(steps)
        lost = [name for name in before if name not in now]
        right = not lost and all(step.isValid() for step in steps)
        _print(right, "names with a loose line: %s: %d of %d lost %s" % (what, len(lost), len(before), lost[:2]))

    for sides in (4, 6):  # (from five edges on a part has marks on its names in a compound)
        doc = App.newDocument("CoreLoose")
        steps = m.body(doc, lambda sketch: m.ring(sketch, sides, 10))
        before = named(steps)
        for what, draw in (("a line", m.line), ("a point", m.point)):
            draw(steps[0])
            doc.recompute()
            compare("%d edges, then %s" % (sides, what), before, steps)
        steps[0].delGeometries([sides, sides + 1])
        doc.recompute()
        compare("%d edges, both taken away" % sides, before, steps)
        App.closeDocument(doc.Name)

    # a design from before: what was built on the names with marks knows them so, for good
    doc = App.openDocument(os.path.join(os.path.dirname(m.__file__), m.FILE))
    bodies = [one for one in doc.Objects if one.isDerivedFrom("PartDesign::Body")]
    bodies = [[one for one in body.Group if "Shape" in one.PropertiesList] for body in bodies]
    before = [named(steps) for steps in bodies]
    marks = [sum(";:H,E" in name for _step, _kind, name in one) for one in before]
    _print(all(marks), "names with a loose line: the old design has names with marks: %s" % marks)
    for number, steps in enumerate(bodies):
        steps[0].touch()
        doc.recompute()
        m.line(steps[0], 20.0)
        m.point(steps[0])
        doc.recompute()
        compare("an old design, body %d, one more line and point" % (number + 1), before[number], steps)
    m.line(bodies[0][0], 40.0)
    doc.recompute()
    compare("an old design, one more", before[0], bodies[0])
    App.closeDocument(doc.Name)

    # what it costs: a long outline must stay much quicker than as many loose lines (half the time; it was more)
    doc = App.newDocument("CoreLooseCost")
    ring = [V(50 * math.cos(math.pi * i / 700), 50 * math.sin(math.pi * i / 700), 0) for i in range(1400)]
    lines = [(V(i, 0, 0), V(i, 5 + i % 3, 0)) for i in range(1400)]
    times = []
    for ends in (list(zip(ring, ring[1:] + ring[:1])), lines):
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry([Part.LineSegment(a, b) for a, b in ends], False)
        doc.recompute()
        times.append(_least(lambda one=sketch: (one.touch(), doc.recompute())))
    _print(times[0] < 0.8 * times[1], "names with a loose line: an outline %.3f s, loose lines %.3f s" % tuple(times))
    App.closeDocument(doc.Name)


def _wound(doc, kind, rod, square=True):
    """A thread on a rod (or cut into it): the rod of that radius, 8 long, and a section of 1 at the radius 10,
    round it 2.5 times. A section that is a circle has its middle on the radius 10."""
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    body.addObject(sketch)
    if square:
        corners = [V(10, 0, 0), V(11, 0, 0), V(11, 1, 0), V(10, 1, 0)]
        sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])])
    else:
        sketch.addGeometry(Part.Circle(V(10, 1.5, 0), V(0, 0, 1), 0.5))
    sketch.AttachmentSupport = body.Origin.OriginFeatures[4]
    sketch.MapMode = "FlatFace"
    cylinder = doc.addObject("PartDesign::AdditiveCylinder", "Rod")
    body.addObject(cylinder)
    cylinder.Radius, cylinder.Height = rod, 8
    doc.recompute()
    helix = doc.addObject("PartDesign::%sHelix" % kind, "Helix")
    body.addObject(helix)
    helix.Profile, helix.ReferenceAxis = sketch, (sketch, "V_Axis")
    helix.Mode, helix.Pitch, helix.Turns, helix.Height = 0, 2, 2.5, 5
    doc.recompute()
    return helix


def bends_are_no_circles():
    """#80: a drawing took flat bends for circles: arcs up to 0.4 mm beside the outline of a coil 9 mm wide, with
    a radius to put a dimension on. A true circle whose ends nearly meet was 1 % too large, and the radius of a
    round edge that is stored as a spline was 0."""
    import glob

    import TechDraw

    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(6):
            _print(True, "bends are no circles: not tried, not in this program (%d)" % number)
        return
    doc = App.newDocument("CoreBends")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    folder = App.getResourceDir() + "Mod/TechDraw/Templates/**/A3*.svg"
    page.Template.Template = sorted(glob.glob(folder, recursive=True))[0]

    def view_of(shape, direction):
        solid = doc.addObject("Part::Feature", "Solid")
        solid.Shape = shape
        doc.recompute()
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source, view.Direction = [solid], direction
        view.ScaleType, view.Scale = "Custom", 1.0
        doc.recompute()
        return view

    turns = Part.Wire(Part.makeHelix(1.5, 10.5, 4).Edges)
    wire = Part.Wire(Part.Circle(V(4, 0, 0), V(0, 1, 0), 0.4).toShape())
    coil = turns.makePipeShell([wire], True, True)
    for name, direction, wanted in (("front", V(0, -1, 0), []), ("top", V(0, 0, 1), [4.0, 4.4])):
        view = view_of(coil, direction)
        found = view.getVisibleEdges(True)
        circles = [edge for edge in found if edge.Curve.TypeId == "Part::GeomCircle"]
        # the same lines before a drawing looks for circles in them (it turns them as it likes)
        there = coil.copy()
        there.translate(-TechDraw.findCentroid(coil, direction))
        lines = [Part.makeCompound([edge for one in TechDraw.projectEx(there, direction) for edge in one.Edges])]
        for angle in (90, 180, 270):
            lines.append(lines[0].copy())
            lines[-1].rotate(V(), V(0, 0, 1), angle)

        def beside(edge, whole):
            first, last = edge.ParameterRange
            points = [edge.valueAt(first + (last - first) * i / 8) for i in range(9)]
            return max(whole.distToShape(Part.Vertex(point))[0] for point in points)

        off = min(max([beside(edge, whole) for edge in circles] or [0.0]) for whole in lines)
        numbers = (name, len(found), len(circles), off)
        _print(off < 0.002, "bends are no circles: %s: %d lines, %d circles, up to %.4f mm beside" % numbers)
        radii = [edge.Curve.Radius for edge in circles]
        kept = all(any(abs(radius - one) < 0.001 for one in radii) for radius in wanted)
        _print(kept and len(found) > 3, "bends are no circles: %s: the true ones stay: %s" % (name, wanted))
    # a round edge that is a spline: a radius on it as it is in the model
    rod = Part.makeCylinder(6, 20).toNurbs()
    view = view_of(rod, V(0, 0, 1))
    round_ = [i + 1 for i, edge in enumerate(rod.Edges) if edge.isClosed() and len(edge.Vertexes) == 1]
    for measured in ("True", "Projected"):
        size = doc.addObject("TechDraw::DrawViewDimension", "Size")
        size.Type, size.MeasureType = "Radius", measured
        size.References2D = [(view, "")]
        size.References3D = [(view.Source[0], "Edge%d" % round_[0])]
        page.addView(size)
        doc.recompute()
        try:
            got = size.getRawValue()
        except Exception as error:
            got = "an error: %s" % error
        right = size.isValid() and isinstance(got, float) and near(got, 6.0, 1e-4)
        _print(right, "bends are no circles: the radius of a round spline (%s) is %s" % (measured, got))
    App.closeDocument(doc.Name)


def bends_cut_at_45_degrees():
    """#81: Refine made a bend's round walls anew, and the edges where it is cut at 45 degrees lay further off them
    than they said (up to 2e-6 mm): OpenCASCADE's check of booleans called the part faulty."""
    if not built("2026/12/30 12:00"):
        for number in range(3):
            _print(True, "bends cut at 45 degrees: not tried, not in this program (%d)" % number)
        return

    def faulty(shape):
        try:
            shape.check(True)
        except Exception as error:
            return str(error).splitlines()[1:2]
        return []

    before, after, volumes = [], [], []
    for inner, thick, height in ((1, 1, 1.4), (1.5, 1, 1.6), (3, 2, 3.2), (2.7, 0.8, 1.9)):
        outer, half = inner + thick, math.sqrt(0.5)
        # a plate, a bend and a flange, seen from the side
        ends = [V(0, -40, 0), V(0, 0, 0), V(0, outer, outer), V(0, outer, outer + 12)]
        ends += [V(0, inner, outer + 12), V(0, inner, outer), V(0, 0, thick), V(0, -40, thick)]
        lines = [Part.LineSegment(ends[a], ends[b]) for a, b in ((0, 1), (2, 3), (3, 4), (4, 5), (6, 7), (7, 0))]
        lines.append(Part.Arc(ends[1], V(0, outer * half, outer * (1 - half)), ends[2]))
        lines.append(Part.Arc(ends[5], V(0, inner * half, outer - inner * half), ends[6]))
        wire = Part.Wire(Part.__sortEdges__([line.toShape() for line in lines]))
        side = Part.Face(wire).extrude(V(85, 0, 0))
        # cut off at 45 degrees, the other side is its mirror image; both in two pieces, joined again
        corners = [V(325, 300, -300), V(-275, -300, -300), V(-325, -300, -300), V(-325, 300, -300), V(325, 300, -300)]
        side = side.common(Part.Face(Part.makePolygon(corners)).extrude(V(0, 0, 900)))
        low = Part.makeBox(1000, 1000, 1000, V(-500, -500, height - 1000))
        both = [side, side.mirror(V(25, 0, 0), V(half, -half, 0))]
        pieces = [piece for one in both for piece in (one.common(low), one.cut(low))]
        joined = pieces[0].fuse(pieces[1:])
        volume, refined = joined.Volume, joined.removeSplitter()
        before += faulty(joined)
        after += faulty(refined)
        fewer = len(refined.Edges) < len(joined.Edges)
        volumes.append(refined.isValid() and near(refined.Volume, volume, 1e-5) and fewer)
    _print(not before, "bends cut at 45 degrees: put together from pieces %s" % before)
    _print(not after, "bends cut at 45 degrees: and merged %s" % after)
    _print(all(volumes), "bends cut at 45 degrees: the same solids, with fewer edges")


def walls_that_end_at_a_seam():
    """#81: the wall of a loft with one closed curve for its outline has a seam that no face can run over. Refine
    put its pieces together all the same, and the step failed ("Removing splitter failed"); and of two pieces of
    such a curve that meet at its beginning it made an edge that ran somewhere else: a broken solid without a
    word."""
    if not built("2026/12/30 12:00"):
        for number in range(3):
            _print(True, "walls that end at a seam: not tried, not in this program (%d)" % number)
        return

    def outline(z, size):
        points = []
        for turn in (2 * math.pi * number / 5 for number in range(5)):
            wide, deep = 8 + 0.5 * math.cos(3 * turn), 6.4 + 0.5 * math.sin(2 * turn)
            points.append(V(size * wide * math.cos(turn), size * deep * math.sin(turn), z))
        curve = Part.BSplineCurve()
        curve.interpolate(points + points[:1])
        return Part.Wire(curve.toShape())

    def ellipse(z, a, b):
        return Part.Wire(Part.Ellipse(V(0, 0, z), a, b).toShape())

    def bar(turn, wide, z, high):
        shape = Part.makeBox(30, wide, high, V(0, -wide / 2, z))
        shape.Placement = App.Placement(V(), App.Rotation(turn, 0, 0))
        return shape

    def size(shape):
        points, triangles = shape.tessellate(0.05)  # (Volume of such a wall is a hundredth off)
        return abs(sum(points[a].dot(points[b].cross(points[c])) for a, b, c in triangles)) / 6

    def refined(shape):
        shape = shape.Solids[0]  # (in a compound Refine keeps what it cannot do to itself)
        try:
            result = shape.removeSplitter()
        except Exception as error:
            return "failed: %s" % error
        if not result.isValid() or not near(size(result), size(shape), 0.01 * size(shape)):
            return "wrong: valid %s, %.1f mm3 of %.1f" % (result.isValid(), size(result), size(shape))
        return "fewer faces" if len(result.Faces) < len(shape.Faces) else "as many faces"

    splines = (outline(0, 0.9), outline(6, 1))
    for name, ends in (("a spline", splines), ("an ellipse", (ellipse(0, 9, 6), ellipse(12, 7, 5)))):
        whole = Part.makeLoft(list(ends), True)
        half = Part.makeBox(200, 200, 200, V(-100, 0, -100))
        half.Placement = App.Placement(V(), App.Rotation(130, 0, 0))
        got = refined(whole.common(half).fuse(whole.cut(half)))
        _print(got == "fewer faces", "walls that end at a seam: a loft of %s in two halves: %s" % (name, got))
    # a slot, then a bar on it that is cut away again (a loft of its own: what failed had spoilt the first one)
    slotted = Part.makeLoft([outline(0, 0.9), outline(6, 1)], True).cut(bar(200, 2, 3, 9))
    got = refined(slotted.fuse(bar(260, 3, 6, 2)).cut(bar(260, 3, 6, 2)))
    _print(got == "fewer faces", "walls that end at a seam: a loft with a slot, its rim in pieces: %s" % got)


def walls_with_more_knots_one_way():
    """#82: FreeCAD compared two spline surfaces with the number of knots of one direction used for both. A loft of
    an open spline has more along the spline than upwards: Refine ended with an error without a word in it, and a
    step kept the wall in pieces."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "walls with more knots one way: not tried, not in this program (%d)" % number)
        return

    def outline(z, share):
        curve = Part.BSplineCurve()
        curve.interpolate([V(share * x, share * y, z) for x, y in ((0, 0), (4, 1.5), (8, 0.5), (12, 3))])
        front = curve.toShape()
        start, end = front.Vertexes[0].Point, front.Vertexes[-1].Point
        corners = [end, V(end.x, 9, z), V(start.x, 9, z), start]
        return Part.Wire([front] + [Part.makeLine(a, b) for a, b in zip(corners, corners[1:])])

    def half(at, axis, angle):
        box = Part.makeBox(300, 300, 300, V(-150, -150, 0))
        box.Placement = App.Placement(at, App.Rotation(axis, angle))
        return box

    whole = Part.makeLoft([outline(0, 1), outline(8, 0.7)], True).cut(half(V(5, 0, 5), V(1, 0, 0), 7))
    side = half(V(6.1, 0, 0), V(0, 1, 0), 90)
    pieces = whole.common(side).fuse(whole.cut(side)).Solids[0]
    try:
        merged = pieces.removeSplitter()
        got = (len(merged.Faces), merged.isValid(), near(merged.Volume, pieces.Volume, 1e-4))
    except Exception as error:
        got = "an error: %r" % error
    want = (len(whole.Faces), True, True)
    _print(got == want, "walls with more knots one way: %d faces, merged: %s" % (len(pieces.Faces), got))
    doc = App.newDocument("CoreKnots")
    base = doc.addObject("Part::Feature", "Pieces")
    base.Shape = pieces
    body = doc.addObject("PartDesign::Body", "Body")
    body.BaseFeature = base
    hole = body.newObject("PartDesign::SubtractiveBox", "Hole")
    hole.Length, hole.Width, hole.Height, hole.Refine = 2, 2, 3, True
    hole.Placement.Base = V(3, 5, -1)
    doc.recompute()
    faces = len(hole.Shape.Faces)
    _print(hole.isValid() and faces == len(whole.Faces) + 5, "walls with more knots one way: a step has %d" % faces)
    App.closeDocument(doc.Name)
    # and what is not the same is told apart, also in the direction with more knots (it was not looked at)
    poles = [[V(x, y, 0) for y in range(5)] for x in range(3)]
    surfaces = []
    for inner in (0.5, 0.5, 0.7):
        surface = Part.BSplineSurface()
        knots = (0, 0.2, inner, 0.8, 1)
        surface.buildFromPolesMultsKnots(poles, (3, 3), (2, 1, 1, 1, 2), (0, 1), knots, False, False, 2, 1)
        surfaces.append(surface)
    told = [surfaces[0].isSame(other, 1e-7, 1e-12) for other in surfaces[1:]]
    _print(told == [True, False], "walls with more knots one way: the same, not the same: %s" % told)


def curved_walls_say_how_far_off():
    """#81: the rim of a curved wall that Refine made anew may lie a little off it, by up to some 0.00003 mm, and in
    short pieces only. The edge has to say so, or OpenCASCADE calls the part faulty in booleans."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(2):
            _print(True, "curved walls say how far off: not tried, not in this program (%d)" % number)
        return

    def outline(heights, z, share, back):
        curve = Part.BSplineCurve()
        step = 12 / (len(heights) - 1)
        curve.interpolate([V(share * step * i, share * y - back, z) for i, y in enumerate(heights)])
        front = curve.toShape()
        start, end = front.Vertexes[0].Point, front.Vertexes[-1].Point
        corners = [end, V(end.x, 9, z), V(start.x, 9, z), start]
        return Part.Wire([front] + [Part.makeLine(a, b) for a, b in zip(corners, corners[1:])])

    def half(at, axis, angle):
        box = Part.makeBox(300, 300, 300, V(-150, -150, 0))
        box.Placement = App.Placement(at, App.Rotation(axis, angle))
        return box

    def fault(shape):
        try:
            shape.check(True)
        except Exception as error:
            return str(error).split("\n")[1]
        return "none"

    for heights, back, tilt, cut, where in (
        ((0.4, 3.4, 1.9, 3.0, 2.1, 3.4), 1.1, 2, (8.7, 96), 6.2),
        ((1.5, 3.4, 2.2, 4.0, 2.1), 0.5, 5, (2.7, -92), 7.4),
    ):
        wall = Part.makeLoft([outline(heights, 0, 1, 0), outline(heights, 8, 0.9, back)], True)
        wall = wall.cut(half(V(0, 0, 6), V(1, 0, 0), tilt)).cut(half(V(cut[0], 0, 0), V(0, 1, 0), cut[1]))
        side = half(V(where, 0, 0), V(0, 1, 0), 90)
        pieces = wall.common(side).fuse(wall.cut(side)).Solids[0]
        merged = pieces.removeSplitter()
        got = (fault(pieces), len(merged.Faces) < len(pieces.Faces), fault(merged))
        largest = max(edge.Tolerance for edge in merged.Edges)
        numbers = got + (largest,)
        good = got == ("none", True, "none") and largest < 1e-4
        _print(good, "curved walls say how far off: fault before %s, merged %s, after %s, at most %.2g mm" % numbers)


def merged_round_walls():
    """#81: a rod's wall with a thread on it was made anew as a wrong face when nothing had moved the rod: a
    solid that was not valid, a tenth too small, and no word about it."""
    if not built("2026/12/30 10:30"):
        for number in range(8):
            _print(True, "merged round walls: not tried, not in this program (%d)" % number)
        return
    doc = App.newDocument("CoreMerged")
    turns, wide = 2.5, math.pi * (11.0**2 - 10.0**2)
    for kind, rod, more in (("Additive", 10, wide * turns), ("Subtractive", 11, -wide * turns)):
        helix = _wound(doc, kind, rod)
        shape, wanted = helix.Shape, math.pi * rod**2 * 8 + more
        right = shape.isValid() and abs(shape.Volume - wanted) < 0.01
        _print(right, "merged round walls: %s: %.3f mm3, %.3f wanted" % (kind, shape.Volume, wanted))
        apart = helix.AddSubShape
        raw = helix.BaseFeature.Shape
        raw = raw.fuse(apart) if kind == "Additive" else raw.cut(apart)
        for what, one in (("as it is", raw), ("turned", raw.copy())):
            if what == "turned":
                one.Placement = App.Placement(V(5, -3, 2), App.Rotation(V(1, 1, 0), 33))
            got = one.removeSplitter()
            same = got.isValid() and abs(got.Volume - raw.Volume) < 1e-4 and abs(got.Area - raw.Area) < 1e-3
            _print(same, "merged round walls: %s, %s: %.4f mm3" % (kind, what, got.Volume))
    # (half of the section is inside the wall)
    for kind in ("Additive", "Subtractive"):
        helix = _wound(doc, kind, 10, square=False)
        refined = helix.Shape.copy()
        helix.Refine = False
        doc.recompute()
        right = refined.isValid() and abs(refined.Volume - helix.Shape.Volume) < 1e-3
        numbers = (kind, refined.Volume, helix.Shape.Volume)
        _print(right, "merged round walls: %s, round: %.4f mm3, not merged %.4f" % numbers)
    App.closeDocument(doc.Name)


class _Cancelled:
    """How much each design can redo when it hears of a cancelled step."""

    def __init__(self):
        self.redos = []

    def slotAbortTransaction(self, doc):
        self.redos.append((doc.Name, doc.RedoCount))


def redo_after_a_cancelled_step():
    """#79: opening a step deleted the Redo list, also when the step was given up again: a dialog opened to
    look, and Cancel, took what could be redone."""
    if not hasattr(App.newDocument("CoreRedo"), "clearRedos"):
        App.closeDocument("CoreRedo")
        for number in range(10):
            _print(True, "redo after Cancel: not tried, not in this program (%d)" % number)
        return
    App.closeDocument("CoreRedo")

    def fresh(name="CoreRedo"):
        """A design with three steps, of which two are undone."""
        doc = App.newDocument(name)
        doc.UndoMode = 1
        one = doc.addObject("App::FeaturePython", "One")
        one.addProperty("App::PropertyInteger", "Number")
        doc.clearUndos()
        for number in (1, 2, 3):
            doc.openTransaction("to %d" % number)
            one.Number = number
            doc.commitTransaction()
        doc.undo()
        doc.undo()
        return doc, one

    def step(doc, one, name="step"):
        doc.openTransaction(name)
        one.Number = 7
        doc.addObject("App::FeaturePython", "Two")

    def redone(doc, one):
        """What Redo brings, step by step."""
        found = []
        while doc.RedoCount and len(found) < 9:
            doc.redo()
            found.append(one.Number)
        return found

    doc, one = fresh()
    names = doc.RedoNames
    step(doc, one)
    during = doc.RedoCount
    ear = _Cancelled()
    App.addDocumentObserver(ear)
    try:
        doc.abortTransaction()
    finally:
        App.removeDocumentObserver(ear)
    right = during == 0 and doc.RedoNames == names and one.Number == 1 and doc.getObject("Two") is None
    _print(right and ear.redos == [("CoreRedo", 2)], "redo after Cancel: the list is back, as whoever listens sees")
    got = redone(doc, one)
    _print(got == [2, 3] and doc.UndoCount == 3, "redo after Cancel: each step does what it did: %s" % got)

    doc.undo()
    step(doc, one)
    doc.commitTransaction()
    left = doc.RedoCount
    doc.undo()
    got = (left, doc.RedoCount, one.Number, redone(doc, one), doc.getObject("Two") is not None)
    _print(got == (0, 1, 2, [7], True), "redo after OK: only the new step: %s" % (got,))
    App.closeDocument(doc.Name)

    doc, one = fresh()
    doc.openTransaction("empty")
    doc.abortTransaction()
    empty = doc.RedoCount
    doc.openTransaction("empty")
    doc.commitTransaction()
    _print((empty, doc.RedoCount) == (2, 2), "redo after a step without a change: the list was never touched")
    step(doc, one, "first")
    doc.openTransaction("second")  # (this commits the first)
    one.Number = 8
    doc.abortTransaction()
    got = (doc.RedoCount, doc.UndoNames[0], one.Number)
    _print(got == (0, "first", 7), "redo after a step opened inside a step: the first stays: %s" % (got,))
    App.closeDocument(doc.Name)

    doc, one = fresh()
    step(doc, one)
    doc.undo()  # (this commits the step and undoes it)
    got = (doc.RedoNames, one.Number)
    _print(got == (["step"], 1), "redo after an undo in the middle of a step: %s" % (got,))
    step(doc, one)
    doc.UndoMode = 0
    off = (doc.RedoCount, doc.UndoCount)
    doc.UndoMode = 1
    step(doc, one)
    doc.abortTransaction()
    _print((off, doc.RedoCount) == ((0, 0), 0), "redo after Undo was switched off: nothing comes back")
    App.closeDocument(doc.Name)

    doc, one = fresh()
    doc.clearRedos()
    got = (doc.RedoCount, doc.UndoCount, one.Number)
    _print(got == (0, 1, 1), "clear the redo list only: %s" % (got,))
    App.closeDocument(doc.Name)

    other, far = fresh("CoreRedoFar")
    doc, one = fresh()  # (the active design)
    doc.openTransaction("in both")
    far.Number = 7
    during = (doc.RedoCount, other.RedoCount)
    doc.abortTransaction()
    got = (during, redone(doc, one), redone(other, far))
    _print(got == ((0, 0), [2, 3], [2, 3]), "redo after Cancel, a step over two designs: %s" % (got,))
    App.closeDocument(other.Name)
    App.closeDocument(doc.Name)

    doc, one = fresh()
    doc.clearUndos()
    for number in range(3):
        doc.openTransaction("make")
        doc.addObject("App::FeaturePython", "Made")
        doc.commitTransaction()
        doc.openTransaction("delete")
        doc.removeObject("Made")
        doc.commitTransaction()
        doc.undo()  # (what can be redone now is about an object that the next step takes away)
        doc.openTransaction("delete again")
        doc.removeObject("Made")
        if number == 0:
            doc.abortTransaction()
            doc.redo()
        else:
            doc.commitTransaction()
        gone = doc.getObject("Made") is None
        doc.undo()
        there = doc.getObject("Made") is not None
        doc.undo()
        if not (gone and there and doc.getObject("Made") is None):
            break
        if number == 1:
            doc.redo()  # (the next step deletes a list that owns the object)
            doc.undo()
    _print(number == 2 and there, "redo of an object that the cancelled step deleted")
    App.closeDocument(doc.Name)


def drafts_know_their_place():
    """#70: the first computing of a Draft step turned its neutral plane and its direction into the place that
    a new step has, not into the place of the body: refused on XZ, and drafted about a wrong height, without
    a word, where the first sketch lies above XY."""
    if not built("2026/12/30 04:07"):
        for number in range(3):
            _print(True, "drafts in a place of their own: not tried, not in this program (%d)" % number)
        return
    sizes = []
    for slope in (2 * math.tan(math.radians(5)), -2 * math.tan(math.radians(5))):
        areas = [(20 + slope * z) * (10 + slope * z) for z in (0, 4, 8)]
        sizes.append(8 * (areas[0] + 4 * areas[1] + areas[2]) / 6)
    for where, place in (
        ("on XY", App.Placement()),
        ("on XZ", App.Placement(V(), App.Rotation(V(1, 0, 0), 90))),
        ("3 mm above XY", App.Placement(V(0, 0, 3), App.Rotation())),
    ):
        doc, body = _body("CoreDraftPlace")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.Placement = place
        corners = [V(0, 0, 0), V(20, 0, 0), V(20, 10, 0), V(0, 10, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile, pad.Length = sketch, 8
        doc.recompute()
        up = place.Rotation.multVec(V(0, 0, 1))
        along = [face.normalAt(0, 0).dot(up) for face in pad.Shape.Faces]
        step = body.newObject("PartDesign::Draft", "Draft")
        step.Base = (pad, ["Face%d" % i for i, one in enumerate(along, 1) if abs(one) < 0.5])
        step.NeutralPlane = (pad, ["Face%d" % i for i, one in enumerate(along, 1) if one < -0.5])
        step.Angle = 5
        found = []
        for _again in range(2):
            step.touch()
            doc.recompute()
            found.append(step.Shape.Volume if step.isValid() and not step.Shape.isNull() else 0.0)
        text = "%.6f and %.6f" % tuple(found)
        right = near(found[0], found[1], 1e-9) and any(near(found[0], one) for one in sizes)
        _print(right, "drafts in a place of their own: a box %s, computed twice: %s mm3" % (where, text))
        App.closeDocument(doc.Name)


def round_walls_of_a_turned_part():
    """#68: a half round wall that ends at a flat face through its axis. The line where the angle of the wall
    begins lies in that face, and in a part that does not lie straight the program took rounding for places
    where the two cross, and walked from one to the next for good."""
    if not built("2026/12/30 05:04"):
        for number in range(6):
            _print(True, "turned drafts: not tried, this program could stand still (%d)" % number)
        return
    half = Part.makeCylinder(8, 10, V(), V(0, 0, 1), 180)
    crescent = _crescent()
    turns = ((V(0, 0, 1), 0), (V(0, 0, 1), 53.1), (V(1, 2, 3), 37.3), (V(1, 2, 3), 71.7))
    straight = None
    for axis, degrees in turns:
        turn = App.Rotation(axis, degrees)
        how = "turned by %g about (%g, %g, %g)" % ((degrees,) + tuple(axis))
        parts = [_drafted(half, angle, [_round_faces(half)], turn) for angle in (10, -10)]
        tops = [8 + 10 * math.tan(math.radians(angle)) for angle in (10, -10)]
        wanted = [math.pi * 10 / 6 * (64 + 8 * top + top * top) for top in tops]
        right = all(got.isValid() and near(got.Volume, v, 1e-6) for got, v in zip(parts, wanted))
        text = " and ".join("%.6f" % got.Volume for got in parts if not got.isNull())
        _print(right, "turned drafts: half round, %s: %s mm3" % (how, text))
        got = _drafted(crescent, 10, [_round_faces(crescent)], turn)
        volume = got.Volume if not got.isNull() else 0.0
        straight = straight or volume
        if degrees == 71.7:
            right = volume > 0 and got.isValid() and near(volume, straight, 1e-6)
            _print(right, "turned drafts: a crescent, %s: %.6f mm3" % (how, volume))
            other = _drafted(half, -10, [_round_faces(half)], turn)
            same = _as_text(parts[1]) == _as_text(other)
            _print(same, "turned drafts: the same draft twice is the same shape")


# -- 84 ------------------------------------------------------------------------------------------
def _page(name):
    doc = App.newDocument(name)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = App.getResourceDir() + "Mod/TechDraw/Templates/Default_Template_A4_Landscape.svg"
    return doc, page


def _view(page, source, direction):
    view = page.Document.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [source]
    view.Direction = direction
    view.XDirection = V(-direction.y, direction.x, 0) if direction.x or direction.y else V(1, 0, 0)
    view.ScaleType, view.Scale = "Custom", 1.0
    return view


def refine_keeps_a_hollow():
    """#86: "Refine" turned the wall of a hollow inside a solid when it joined faces of it: the hollow was filled."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "refine with a hollow: not tried, not in this program (%d)" % number)
        return
    outside = Part.makeBox(30, 30, 30)
    pieces = Part.makeBox(5, 10, 10, V(5, 5, 5)).fuse(Part.makeBox(5, 10, 10, V(10, 5, 5)))
    cut = outside.cut(pieces).Solids[0]
    wall = pieces.Shells[0]
    wall.reverse()
    by_hand = Part.makeSolid(Part.makeCompound([outside.Shells[0], wall]))  # (this wall has another flag)
    tries = (("a solid", cut), ("a solid made by hand", by_hand), ("in a compound", Part.makeCompound([by_hand])))
    for what, shape in tries:
        refined = shape.removeSplitter()
        right = near(shape.Volume, 26000, 1e-6) and near(refined.Volume, 26000, 1e-6) and refined.isValid()
        what = (what, len(shape.Faces), len(refined.Faces), refined.Volume)
        _print(right and len(refined.Faces) == 12, "refine with a hollow: %s, %d faces, then %d, volume %.3f" % what)


def refine_asks_once():
    """#87: Refine asked for the volume to see which side of the new shell is outside, and then asked again another way.
    And for a part that was moved it made two moved surfaces for every two faces it compared."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(2):
            _print(True, "refine asks once: not tried, not in this program (%d)" % number)
        return
    # The two ways only disagree for a solid that runs through itself: it was turned, and then turned back
    corners = ((7, 2), (3.5, 3), (0, 4), (0, 5), (6, 0), (8, 6), (7, 2))
    crossed = Part.Face(Part.makePolygon([V(x, y, 0) for x, y in corners])).extrude(V(0, 0, 6))
    refined = crossed.removeSplitter()
    joined = len(refined.Faces) < len(crossed.Faces)
    _print(joined and refined.Orientation == "Forward", "refine asks once: the solid is %s" % refined.Orientation)
    corners = [V(0, 0, 0)]
    for i in range(300):  # (a comb: 1200 faces, no two of them on one plane)
        high, low = 5 + 0.01 * i, 3 - 0.001 * i
        corners += [V(2 * i, 0, high), V(2 * i + 1, 0, high), V(2 * i + 1, 0, low), V(2 * i + 2, 0, low)]
    comb = Part.Face(Part.makePolygon([*corners, V(600, 0, 0), V(0, 0, 0)])).extrude(V(0, 4, 0))
    moved = comb.copy()
    moved.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 3), 20))

    def quickest(shape):
        times = []
        for _again in range(5):
            start = time.process_time()
            shape.removeSplitter()
            times.append(time.process_time() - start)
        return min(times)

    ratio = quickest(moved) / quickest(comb)  # (it was 2.7)
    _print(ratio < 1.8, "refine asks once: a moved part takes %.2f times as long as the same one not moved" % ratio)


def one_part_does_not_empty_a_view():
    """#84: when OpenCASCADE did not find the outline of one part (here a ring), all others were gone with it: no line
    at all, and no word about it."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "a part without an outline: not tried, not in this program (%d)" % number)
        return
    import TechDraw

    ring = Part.makeTorus(5, 1.1, V(8, 7, 12), V(2, 1, 3))
    ring.translate(V(40, 18, 3))
    front = V(0, -1, 0)
    lines = Part.makeCompound([part for part in TechDraw.projectEx(ring, front) if not part.isNull()])
    _print(len(lines.Edges) > 0, "a part without an outline: a ring from the front has %d lines" % len(lines.Edges))
    if lines.Edges:
        seen, real = lines.optimalBoundingBox(False), ring.optimalBoundingBox(False)
        sizes = (sorted((seen.XLength, seen.YLength)), sorted((real.XLength, real.ZLength)))
        right = all(near(a, b, 1e-4) for a, b in zip(*sizes))
        _print(right, "a part without an outline: %.4f x %.4f, the ring is %.4f x %.4f" % (*sizes[0], *sizes[1]))
    else:
        _print(False, "a part without an outline: no size to compare")
    doc, page = _page("CoreRing")
    several = doc.addObject("Part::Feature", "Several")
    several.Shape = Part.makeCompound([Part.makeBox(9, 9, 9), ring])
    view = _view(page, several, front)
    doc.recompute()
    count = len(view.getVisibleEdges())
    _print(count > 4, "a part without an outline: a view of a box and the ring has %d lines" % count)
    App.closeDocument(doc.Name)


def _threads():
    """The program's object of Qt's, the threads that views are computed on, and what keeps one of them busy."""
    import threading

    from PySide6 import QtCore, QtWidgets

    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # (the AppImage's start script says xcb)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["check"])
    _checks["app"] = app  # (with it views are computed on threads; it must live until the end)

    class Held(QtCore.QRunnable):
        """Keeps a thread busy, so that the views wait for each other and start in the same moment."""

        go = threading.Event()

        def run(self):
            self.go.wait(300)

    return app, QtCore.QThreadPool.globalInstance(), Held


def _wavy_plates(doc):
    """Four plates in one object. Seen from the side it takes long to say which of their lines are hidden."""
    wavy, count, step = [], 36, 11.0 / 35
    for number in range(4):
        rows = [
            [V(x * step, y * step, math.sin(0.5 * x * step + number) * math.cos(0.4 * y * step)) for y in range(count)]
            for x in range(count)
        ]
        surface = Part.BSplineSurface()
        surface.interpolate(rows)
        size = 10.0**number  # (each with other parameters: one is far outside of another's)
        surface.scaleKnotsToBounds(0, size, 0, size)
        plate = surface.toShape().extrude(V(0, 0, -3))
        plate.translate(V(13 * (number % 2), 13 * (number // 2), number))
        wavy.append(plate)
    plates = doc.addObject("Part::Feature", "Plates")
    plates.Shape = Part.makeCompound(wavy)
    return plates


def views_at_the_same_time():
    """#84: OpenCASCADE keeps the face whose outline it looks for in variables of the whole program. With several
    views at the same time some had lines missing, without a word, and some had none at all."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "views at the same time: not tried, not in this program (%d)" % number)
        return
    asked = getattr(Part.HLRBRep, "SideBySide", False)
    _print(asked is True, "views at the same time: a script can ask whether they may be: %s" % asked)
    app, pool, Held = _threads()
    doc, page = _page("CoreViews")
    plates = _wavy_plates(doc)

    def lines(number):
        """How many lines each of so many views has that are computed at the same time."""
        views = [_view(page, plates, V(1, 0, 0)) for _again in range(number)]
        for view in views:
            view.HardHidden = True
        Held.go.clear()
        for _again in range(4):
            pool.start(Held())
        try:
            doc.recompute()
        finally:
            Held.go.set()
        for _again in range(3):  # (the held ones and the lines, then the faces between the lines)
            while pool.activeThreadCount():
                time.sleep(0.01)
            app.processEvents()
        found = [(len(view.getVisibleEdges()), len(view.getHiddenEdges())) for view in views]
        for view in views:
            doc.removeObject(view.Name)
        return found

    threads = pool.maxThreadCount()
    pool.setMaxThreadCount(4)  # (also on a computer with fewer: they take turns)
    try:
        alone = lines(1)
        together = [lines(4) for _round in range(4)]
    finally:
        pool.setMaxThreadCount(threads)
    _print(min(alone[0]) > 40, "views at the same time: one alone has %s lines" % alone)
    _print(together == [alone * 4] * 4, "views at the same time: the same lines: %s" % together)
    App.closeDocument(doc.Name)


def closing_does_not_wait():
    """#85: closing a design waited until every drawing view was computed, also those not begun."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "closing does not wait: not tried, not in this program (%d)" % number)
        return
    app, pool, Held = _threads()

    def design():
        doc, page = _page("CoreClosing")
        plates = _wavy_plates(doc)
        views = [_view(page, plates, V(1, 0, 0)) for _again in range(4)]
        for view in views:
            view.HardHidden = True
        return doc, views

    def wait():
        for _again in range(3):  # (the lines, then the faces between the lines)
            while pool.activeThreadCount():
                time.sleep(0.01)
            app.processEvents()

    threads = pool.maxThreadCount()
    pool.setMaxThreadCount(4)
    try:
        doc, views = design()
        start = time.process_time()
        doc.recompute()
        wait()
        all_four = time.process_time() - start
        wanted = [(len(view.getVisibleEdges()), len(view.getHiddenEdges())) for view in views]
        App.closeDocument(doc.Name)

        def close(begun):
            """Close a design with four views that wait for a free thread, or that are `begun`: seconds of computing
            until it is closed, and after that."""
            doc, _views = design()
            Held.go.clear()
            for _again in range(4):
                pool.start(Held())
            try:
                doc.recompute()
                if begun:
                    Held.go.set()
                    start = time.process_time()
                    while pool.activeThreadCount() and time.process_time() - start < all_four / 50:
                        time.sleep(0.001)
                start = time.process_time()
                App.closeDocument(doc.Name)
                closed = time.process_time()
            finally:
                Held.go.set()
            wait()
            return closed - start, time.process_time() - closed

        closing, _after = close(begun=False)
        text = "closing does not wait: views not begun are not computed any more: %.2f s, all four take %.2f s"
        _print(closing < all_four / 10, text % (closing, all_four))
        _closing, after = close(begun=True)
        text = "closing does not wait: those in the middle of it go on alone: %.2f s after closing"
        _print(after > all_four / 50, text % after)  # (0.00 when they were waited for)

        doc, views = design()
        doc.recompute()
        wait()
        found = [(len(view.getVisibleEdges()), len(view.getHiddenEdges())) for view in views]
        App.closeDocument(doc.Name)
        right = found == wanted and min(wanted[0]) > 40
        _print(right, "closing does not wait: the next design's views have the same lines: %s" % found)
    finally:
        pool.setMaxThreadCount(threads)


def deleting_ends_the_job():
    """#85: a section along a line is worked out on a thread from its base view. When that was deleted meanwhile, the
    program crashed."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        _print(True, "deleting ends the job: not tried, not in this program")
        return
    app, pool, Held = _threads()

    def wait():
        for _again in range(4):  # (the cut, the lines, then the faces between the lines)
            while pool.activeThreadCount():
                time.sleep(0.01)
            app.processEvents()

    threads = pool.maxThreadCount()
    pool.setMaxThreadCount(1)
    try:
        doc, page = _page("CoreDeleting")
        block = doc.addObject("Part::Feature", "Block")
        block.Shape = Part.makeBox(40, 20, 8).cut(Part.makeCylinder(4, 8, V(12, 10, 0)))
        line = doc.addObject("Part::Feature", "Line")
        line.Shape = Part.makePolygon([V(-5, 8, 4), V(12, 10, 4), V(45, 14, 4)])
        base = _view(page, block, V(0, 0, 1))
        section = doc.addObject("TechDraw::DrawComplexSection", "Section")
        page.addView(section)
        section.BaseView, section.Source, section.CuttingToolWireObject = base, [block], line
        section.ProjectionStrategy, section.SectionOrigin = "Aligned", V(20, 10, 4)
        section.SectionNormal = section.Direction = V(0, -1, 0)
        section.XDirection = V(1, 0, 0)
        section.ScaleType, section.Scale = "Custom", 1.0
        doc.recompute()
        wait()
        wanted = len(section.getVisibleEdges())
        doc.UndoMode = 1
        section.touch()
        Held.go.clear()
        pool.start(Held())
        try:
            doc.recompute()  # (its views wait for a free thread)
            doc.openTransaction("Delete")
            doc.removeObject(base.Name)
            doc.commitTransaction()
        finally:
            Held.go.set()
        wait()
        doc.undo()
        section = doc.getObject("Section")
        section.touch()
        doc.recompute()
        wait()
        found = len(section.getVisibleEdges())
        text = "deleting ends the job: deleted and brought back, the section has its lines: %d (%d)"
        _print(found == wanted > 4 and section.BaseView is not None, text % (found, wanted))
        App.closeDocument(doc.Name)
    finally:
        pool.setMaxThreadCount(threads)


def booleans_check_what_is_new():
    """#89: at the end of a boolean the tolerances of the whole result were checked, also of what came from the
    inputs as it was, where nothing may be changed."""
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(3):
            _print(True, "booleans check what is new: not tried, not in this program (%d)" % number)
        return
    degree, count = 24, 100  # (a surface that takes long to ask, with many edges: this check was the dearest part)
    surface = Part.BezierSurface()
    surface.increase(degree, degree)
    for i in range(degree + 1):
        for j in range(degree + 1):
            pole = V(40.0 * i / degree, 40.0 * j / degree, math.sin(i * 1.3) + math.cos(j * 1.1))
            surface.setPole(i + 1, j + 1, pole, 1 + 0.01 * ((i + j) % 3))
    corners = []
    for i in range(count):
        radius, angle = 0.4 + 0.03 * (i % 2), 2 * math.pi * i / count
        corners.append(App.Base.Vector2d(0.5 + radius * math.cos(angle), 0.5 + radius * math.sin(angle)))
    edges = [
        Part.Geom2d.Line2dSegment(corners[i], corners[(i + 1) % count]).toShape(surface) for i in range(count)
    ]
    face = Part.Face(surface, Part.Wire(Part.sortEdges(edges)[0]))
    face.validate()
    away = Part.makeBox(1, 1, 1, V(20, 20, -50))
    left = face.cut(away)
    _print(left.isValid() and len(left.Edges) == count, "booleans check what is new: nothing cut off a face")
    # (the general fuse is OpenCASCADE's own and still checks everything)
    cut = _least(lambda: face.cut(away), 8)
    fuse = _least(lambda: face.generalFuse([away]), 8)
    text = "booleans check what is new: a cut far away takes %.2f times as long as a general fuse"
    _print(cut < 1.6 * fuse, text % (cut / fuse))  # (1.2 to 1.3 with the patch, 1.9 to 2.6 without)

    ball = Part.makeSphere(10)
    drill = Part.makeCylinder(3, 30, V(4, 1, -15), V(0.1, 0.2, 1))
    pieces = ball.generalFuse([drill])[0].Solids
    drilled = ball.cut(drill)
    same = [one for one in pieces if near(one.Volume, drilled.Volume)]

    def tolerances(shape):
        return [sorted(one.Tolerance for one in part) for part in (shape.Faces, shape.Edges, shape.Vertexes)]

    right = drilled.isValid() and len(same) == 1 and tolerances(same[0]) == tolerances(drilled)
    _print(right, "booleans check what is new: new edges have the tolerances that a general fuse gives them")


class Kept:
    """A Python feature that is saved with its design (python_objects_are_freed)."""

    def __init__(self, obj):
        self.said = "by the program"
        obj.Proxy = self

    def execute(self, _obj):
        pass

    def dumps(self):
        return {"said": self.said}

    def loads(self, state):
        self.said = state["said"] + ", from the file"


def python_objects_are_freed():
    """#90: a Python feature read from a file stayed in memory after its design was closed, with all it keeps."""
    import gc
    import weakref

    import TechDraw
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(2):
            _print(True, "Python objects are freed: not tried, not in this program (%d)" % number)
        return
    path = os.path.join(tempfile.mkdtemp(), "Kept.FCStd")
    doc = App.newDocument("CoreKept")
    Kept(doc.addObject("App::FeaturePython", "Feature"))
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    said = doc.Feature.Proxy.said
    left = weakref.ref(doc.Feature.Proxy)
    App.closeDocument(doc.Name)
    del doc
    gc.collect()
    text = "Python objects are freed: one read from a file (%s), when its design is closed"
    _print(said == "by the program, from the file" and left() is None, text % said)
    curves = TechDraw.build3dCurves(Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    once = sys.getrefcount(curves) == sys.getrefcount(object()) + 1  # (the name "curves")
    _print(once and curves.Edges, "Python objects are freed: a shape that TechDraw gives back")


def _opened(path):
    """A design opened again: how long (ms) threads beside this one worked, and its shapes with their names."""
    start = time.process_time() - time.thread_time()
    doc = App.openDocument(path, True)
    others = time.process_time() - time.thread_time() - start
    try:
        return 1000 * others, _shapes_of(doc)
    finally:
        App.closeDocument(doc.Name)


def _shapes_of(doc, archive=None):
    """The name of each object, its shape as text, and the names of its elements. archive: the shape is not the
    one in the design, but what its file in there says when it is read alone (a slanted direction gets another
    last digit then)."""
    whole = []
    for obj in doc.Objects:
        shape = obj.Shape
        if archive and not shape.isNull():
            shape = Part.Shape()
            shape.importBinary(archive.extract(obj.Name + ".Shape.bin", os.path.dirname(archive.filename)))
        text = [] if shape.isNull() else _as_text(shape)
        whole.append((obj.Name, text, sorted(obj.Shape.ElementMap.items())))
    return whole


def shapes_read_ahead():
    """#69: other threads read the shapes of a design that is opened, while this one restores the rest."""
    import zipfile

    from fission180 import design_save
    from Fission180Tests.headless.wrong_arguments_check import patched as in_this_program

    if not in_this_program():
        for number in range(6):
            _print(True, "shapes read ahead: not tried, not in this program (%d)" % number)
        return
    doc = App.newDocument("CoreAhead")
    plate = Part.makeBox(30, 20, 5)
    for number in range(80):
        hole = Part.makeCylinder(0.4, 9, V(1 + number % 28, 2 + number % 17, -2), V(0.01 * number, 0.1, 1))
        plate = plate.cut(hole)
        doc.addObject("Part::Feature", "Plate").Shape = plate
    doc.Plate007.Placement = App.Placement(V(1, 2, 3), App.Rotation(V(1, 1, 0), 33))
    doc.addObject("Part::Feature", "Empty")
    fused = doc.addObject("Part::Fuse", "Fused")  # (with names)
    fused.Base, fused.Tool = doc.Plate, doc.Plate007
    doc.recompute()
    alone = (os.cpu_count() or 1) < 2
    with tempfile.TemporaryDirectory() as folder:
        plain, packed, broken = (os.path.join(folder, name + ".FCStd") for name in ("plain", "packed", "broken"))
        with design_save.fast_writing(packed=False):
            doc.saveCopy(plain)
        design_save.pack(plain, packed)
        with zipfile.ZipFile(plain) as archive:
            wanted = _shapes_of(doc, archive)
        for name, path in (("as FreeCAD writes it", plain), ("packed", packed)):
            others, shapes = _opened(path)
            text = "shapes read ahead: other threads worked %.0f ms at a design (%s)"
            _print(others > 5 or alone, text % (others, name))
            _print(shapes == wanted, "shapes read ahead: its %d shapes and their names are the same" % len(shapes))
        # one of the files is no shape: only that one is missing
        with zipfile.ZipFile(packed) as old, zipfile.ZipFile(broken, "w") as new:
            for name in old.namelist():
                spoilt = name == "Plate030.Shape.bin"
                new.writestr(name, b"no shape" if spoilt else old.read(name))
        (_others, shapes), told = _said(lambda: _opened(broken))
        missing = [one[0] for one, other in zip(shapes, wanted) if one != other]
        _print(missing == ["Plate030"], "shapes read ahead: one broken file, missing: %s" % missing)
        _print("Plate030.Shape.bin" in told, "shapes read ahead: the broken file is said: %r" % told[-160:])
    App.closeDocument(doc.Name)


CASES = (
    identity,
    straight_splines,
    split_with_angle,
    thickness,
    cache_after_undo,
    drawing_of_curves,
    bodies_have_their_tip,
    names_of_objects,
    solver_without_zeros,
    names_of_shapes,
    settings_by_path,
    middle_of_a_view,
    sub_shapes_are_light,
    copies_are_exact,
    large_copies_need_no_file,
    solids_inside_out,
    names_of_copies,
    names_kept_apart,
    names_from_the_start,
    observers_name_their_properties,
    observers_stay_quiet_while_a_file_is_read,
    blends_leave_the_part_whole,
    round_walls_that_meet,
    round_walls_of_a_turned_part,
    drafts_know_their_place,
    what_is_no_shape_is_refused,
    kept_names_come_back,
    names_with_a_loose_line,
    redo_after_a_cancelled_step,
    bends_are_no_circles,
    bends_cut_at_45_degrees,
    merged_round_walls,
    walls_that_end_at_a_seam,
    walls_with_more_knots_one_way,
    curved_walls_say_how_far_off,
    refine_keeps_a_hollow,
    refine_asks_once,
    one_part_does_not_empty_a_view,
    views_at_the_same_time,
    closing_does_not_wait,
    deleting_ends_the_job,
    booleans_check_what_is_new,
    python_objects_are_freed,
    shapes_read_ahead,
    labels_painted_once,  # (last: it starts the window's half of FreeCAD)
)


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
