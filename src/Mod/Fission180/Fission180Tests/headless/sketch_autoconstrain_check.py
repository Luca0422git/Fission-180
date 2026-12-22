# SPDX-License-Identifier: LGPL-2.1-or-later
"""AutoConstrain in real FreeCAD without a window (sketch_autoconstrain.py). Run by
Fission180Tests/unit/test_sketch_autoconstrain_freecad.py. Prints "autoconstrain OK|BAD <what>" per
check and "autoconstrain done <n>" at the end.

1 Drawings with no constraint at all: every result put into the sketch leaves nothing to move,
  nothing conflicting or redundant, and every curve where it was; the number of dimensions of
  the best result, counted by hand.
2 What the sketch has stays (a named dimension, a formula, a Block); a join that becomes a
  Tangent goes.
3 A sketch on a face, tied to a projected edge: places are measured to what is there.
4 Modify Geometry: a crooked rectangle is put right within the tolerance, nothing farther.
5 Refusals: empty, fully constrained, conflicting; the sketch and the undo list untouched by a
  proposal; the result is one undo step.
6 The result survives save and reopen; a size changed afterwards moves what it should.
7 120 rectangles within the time a person waits.
8 Shapes drawn by Fission 180's own tools, with their hidden helper curves, through the AI's tools: a
  polygon, a slot, an ellipse, an offset, a mirror are fully constrained; a spline keeps its
  middle free and is named, its helper circles are not.
"""

import math
import os
import tempfile
import time

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
UP = V(0, 0, 1)
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "autoconstrain %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True
    )
    return ok


def poly(sk, points, closed=True):
    n = len(points)
    first = sk.GeometryCount
    for i in range(n if closed else n - 1):
        sk.addGeometry(Part.LineSegment(V(*points[i], 0), V(*points[(i + 1) % n], 0)))
    return first


def circle(sk, x, y, r):
    return sk.addGeometry(Part.Circle(V(x, y, 0), UP, r))


def arc(sk, x, y, r, a, b):
    return sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(x, y, 0), UP, r), math.radians(a), math.radians(b))
    )


def plate(sk):
    poly(sk, [(5, 5), (45, 5), (45, 25), (5, 25)])
    circle(sk, 15, 15, 3)


def centred_plate(sk):
    poly(sk, [(-20, -10), (20, -10), (20, 10), (-20, 10)])
    circle(sk, -15, 0, 2)
    circle(sk, 15, 0, 2)


def four_holes(sk):
    poly(sk, [(0, 0), (60, 0), (60, 40), (0, 40)])
    for x in (10, 50):
        for y in (10, 30):
            circle(sk, x, y, 3)


def bracket(sk):
    poly(sk, [(0, 0), (30, 0), (30, 10), (10, 10), (10, 25), (0, 25)])


def slot(sk):
    sk.addGeometry(Part.LineSegment(V(-10, 5, 0), V(10, 5, 0)))
    sk.addGeometry(Part.LineSegment(V(-10, -5, 0), V(10, -5, 0)))
    arc(sk, 10, 0, 5, -90, 90)
    arc(sk, -10, 0, 5, 90, 270)


def rounded(sk):
    # 40 x 20 with 4 mm rounds, its corner at (3, 2)
    x0, y0, x1, y1, r = 3, 2, 43, 22, 4
    for a, b in (
        ((x0 + r, y0), (x1 - r, y0)),
        ((x1, y0 + r), (x1, y1 - r)),
        ((x1 - r, y1), (x0 + r, y1)),
        ((x0, y1 - r), (x0, y0 + r)),
    ):
        sk.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
    arc(sk, x1 - r, y0 + r, r, 270, 360)
    arc(sk, x1 - r, y1 - r, r, 0, 90)
    arc(sk, x0 + r, y1 - r, r, 90, 180)
    arc(sk, x0 + r, y0 + r, r, 180, 270)


def triangle(sk):
    poly(sk, [(3, 4), (33, 4), (20, 24)])


def hexagon(sk):
    poly(
        sk,
        [
            (
                7 + 10 * math.cos(math.radians(60 * i + 20)),
                3 + 10 * math.sin(math.radians(60 * i + 20)),
            )
            for i in range(6)
        ],
    )


def ellipse(sk):
    i = sk.addGeometry(Part.Ellipse(V(4, 3, 0), 10, 6))
    sk.exposeInternalGeometry(i)


def points(sk):
    sk.addGeometry(Part.Point(V(4, 9, 0)))
    sk.addGeometry(Part.Point(V(14, 9, 0)))


def places(sk):
    return [g.toShape().BoundBox if g.TypeId != "Part::GeomPoint" else g for g in sk.Geometry]


def same_places(a, b, tol=1e-5):
    for p, q in zip(a, b):
        if hasattr(p, "XMin"):
            if any(
                abs(getattr(p, k) - getattr(q, k)) > tol for k in ("XMin", "XMax", "YMin", "YMax")
            ):
                return False
        elif abs(p.X - q.X) > tol or abs(p.Y - q.Y) > tol:
            return False
    return len(a) == len(b)


def clean(sk):
    code = sk.solve()
    bad = list(sk.ConflictingConstraints) + list(sk.RedundantConstraints)
    bad += list(sk.PartiallyRedundantConstraints)
    return code == 0 and not bad


def new(name="S", draw=None):
    doc = App.newDocument("AutoCon")
    doc.UndoMode = 1
    sk = doc.addObject("Sketcher::SketchObject", name)
    if draw is not None:
        draw(sk)
    doc.recompute()
    return doc, sk


def section_1():
    from fission180 import sketch_autoconstrain as A
    from fission180 import sketch_autoconstrain_core as C

    # (drawing, dimensions of the best result by hand)
    cases = [
        (plate, 7),  # 40, 20, its corner 5 and 5; the hole 15, 15 and its diameter
        (centred_plate, 5),  # symmetric: 40, 20, one diameter, the holes 30 apart... and 15
        (four_holes, 7),  # 60, 40; one diameter; two columns, two rows
        (bracket, 4),  # 30, 25, and the step's 20 and 15
        (slot, 2),  # symmetric: the radius and the length
        (rounded, None),
        (triangle, 5),
        (hexagon, None),
        (ellipse, 4),
        (points, 3),  # 4, 9 and 10 (they are level)
    ]
    for draw, wanted in cases:
        name = draw.__name__
        doc, sk = new(draw=draw)
        before = places(sk)
        undo = list(doc.UndoNames)
        results = A.propose(sk)
        _print(
            sk.ConstraintCount == (4 if draw is ellipse else 0),
            "1 %s: a proposal changes nothing" % name,
            sk.ConstraintCount,
        )
        _print(list(doc.UndoNames) == undo, "1 %s: no undo step" % name, doc.UndoNames)
        _print(
            App.ActiveDocument is doc or App.ActiveDocument.Name == doc.Name,
            "1 %s: the design stays active" % name,
        )
        if wanted is not None:
            n = C.counts(results[0].accepted)[1]
            _print(n == wanted, "1 %s: %d dimensions" % (name, wanted), n)
        for r in results:
            doc.openTransaction("AutoConstrain")
            A.apply(sk, r)
            doc.commitTransaction()
            _print(
                clean(sk) and sk.DoF == 0 and r.left == 0,
                "1 %s, %s: nothing left to move" % (name, r.style),
                (sk.solve(), sk.DoF, r.left, r.accepted),
            )
            _print(same_places(before, places(sk)), "1 %s, %s: no curve moved" % (name, r.style))
            doc.undo()
            doc.recompute()
        App.closeDocument(doc.Name)


def section_2():
    from fission180 import sketch_autoconstrain as A

    doc, sk = new(draw=plate)
    w = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.renameConstraint(w, "Width")
    r = sk.addConstraint(Sketcher.Constraint("Radius", 4, 3.0))
    sk.setExpression(".Constraints[%d]" % r, "Constraints.Width / 40 * 3")
    doc.recompute()
    result = A.propose(sk)[0]
    _print(result.dropped == [], "2 what is there stays", result.dropped)
    A.apply(sk, result)
    doc.recompute()
    _print(clean(sk) and sk.DoF == 0, "2 fully constrained", sk.DoF)
    _print(sk.Constraints[w].Name == "Width", "2 the name stays")
    _print(
        not [a for a in result.accepted if a[0] == "Diameter"],
        "2 the hole's size is not given twice",
    )
    sk.setDatum("Width", App.Units.Quantity("80 mm"))
    doc.recompute()
    _print(abs(sk.Geometry[4].Radius - 6) < 1e-6, "2 the formula works on", sk.Geometry[4].Radius)
    App.closeDocument(doc.Name)

    doc, sk = new(draw=slot)
    ties = [(0, 1, 3, 1), (0, 2, 2, 2), (1, 1, 3, 2), (1, 2, 2, 1)]
    sk.addConstraint([Sketcher.Constraint("Coincident", *t) for t in ties])
    doc.recompute()
    result = A.propose(sk)[0]
    A.apply(sk, result)
    kinds = [c.Type for c in sk.Constraints]
    _print(kinds.count("Tangent") == 4, "2 the slot's four joints are tangent", kinds)
    _print("Coincident" not in kinds, "2 and their old joins are gone", kinds)
    _print(clean(sk) and sk.DoF == 0, "2 the slot is fully constrained", sk.DoF)
    App.closeDocument(doc.Name)

    doc, sk = new(draw=plate)
    sk.addConstraint(Sketcher.Constraint("Block", 4))
    doc.recompute()
    result = A.propose(sk)[0]
    A.apply(sk, result)
    _print(clean(sk) and sk.DoF == 0, "2 with a fixed circle", (sk.solve(), sk.DoF))
    App.closeDocument(doc.Name)


def section_3():
    from fission180 import sketch_autoconstrain as A

    doc = App.newDocument("AutoCon")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("Sketcher::SketchObject", "Base")
    poly(base, [(2, 3), (42, 3), (42, 33), (2, 33)])
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = base
    pad.Length = 10
    doc.recompute()
    top = ["Face%d" % (i + 1) for i, f in enumerate(pad.Shape.Faces) if f.CenterOfMass.z > 9.999][0]
    sk = body.newObject("Sketcher::SketchObject", "OnTop")
    sk.AttachmentSupport = [(pad, top)]
    sk.MapMode = "FlatFace"
    doc.recompute()
    edge = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(pad.Shape.Edges)
        if e.CenterOfMass.z > 9.999 and abs(e.BoundBox.YMax - 3) < 1e-6
    ][0]
    sk.addExternal("Pad", edge)
    doc.recompute()
    g = sk.ExternalGeo[2]
    x, y = g.StartPoint.x, g.StartPoint.y
    # a line from the edge's end, a circle whose centre lies on the edge
    sk.addGeometry(Part.LineSegment(V(x, y, 0), V(x + 9, y + 14, 0)))
    circle(sk, (g.StartPoint.x + g.EndPoint.x) / 2, y, 2)
    doc.recompute()
    result = A.propose(sk)[0]
    _print(
        ("Coincident", -3, 1, 0, 1) in result.accepted,
        "3 the line starts on the projected edge",
        result.accepted,
    )
    _print(
        ("PointOnObject", 1, 3, -3) in result.accepted, "3 the circle lies on it", result.accepted
    )
    A.apply(sk, result)
    doc.recompute()
    _print(clean(sk) and sk.DoF == 0, "3 fully constrained", (sk.solve(), sk.DoF))
    App.closeDocument(doc.Name)


def crooked(sk):
    poly(sk, [(0.02, 0.03), (30, 0.0), (30.05, 20), (0, 20.04)])


def section_4():
    from fission180 import sketch_autoconstrain as A
    from fission180 import sketch_autoconstrain_core as C

    doc, sk = new(draw=crooked)
    plain = A.propose(sk)[0]
    _print(not plain.moved, "4 without it nothing moves")
    result = A.propose(sk, tolerance=0.1)[0]
    _print(C.counts(result.accepted)[1] == 2, "4 two sizes", result.text)
    _print(len(result.moved) == 4, "4 it says which curves move", sorted(result.moved))
    A.apply(sk, result)
    _print(clean(sk) and sk.DoF == 0, "4 fully constrained", sk.DoF)
    a, b = sk.Geometry[0], sk.Geometry[2]
    _print(
        a.StartPoint.Length < 1e-6 and abs(a.EndPoint.y) < 1e-6, "4 the bottom is on the axis", a
    )
    _print(abs(b.StartPoint.x - 30) < 0.1 and abs(b.StartPoint.y - 20) < 0.1, "4 30 x 20", b)
    App.closeDocument(doc.Name)
    doc, sk = new(draw=crooked)
    tight = A.propose(sk, tolerance=0.01)[0]
    _print(not any(a[0] == "Horizontal" for a in tight.accepted), "4 a tolerance too small for it")
    App.closeDocument(doc.Name)


def refused(what, words, call):
    from fission180 import sketch_autoconstrain as A

    try:
        call()
        _print(False, what, "not refused")
    except A.AutoConstrainError as exc:
        _print(words in str(exc), what, str(exc))


def section_5():
    from fission180 import sketch_autoconstrain as A

    doc, sk = new()
    refused("5 an empty sketch", "empty", lambda: A.propose(sk))
    plate(sk)
    A.apply(sk, A.propose(sk)[0])
    refused("5 nothing missing", "already", lambda: A.propose(sk))
    refused("5 a datum that is not there", "datum", lambda: A.propose(sk, (77, 1)))
    refused("5 a tolerance too big", "tolerance", lambda: A.propose(sk, tolerance=50))
    App.closeDocument(doc.Name)
    doc, sk = new(draw=plate)
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 50.0))
    refused("5 a sketch that conflicts", "do not fit together", lambda: A.propose(sk))
    names = [d for d in App.listDocuments() if "AutoConstrain" in d]
    _print(not names, "5 no hidden document is left", names)
    App.closeDocument(doc.Name)

    def spline(sk):
        curve = Part.BSplineCurve()
        curve.interpolate([V(0, 0, 0), V(10, 5, 0), V(20, 0, 0)])
        sk.addGeometry(curve)
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)))

    doc, sk = new(draw=spline)
    r = A.propose(sk)[0]
    _print(r.left > 0 and 0 in r.loose, "5 a spline stays free and is named", (r.left, r.loose))
    said = A.curve_words(sk, r.loose)
    _print("Spline 1" in said, "5 by its name", said)
    _print("Fully" not in r.text, "5 and the text does not say fully constrained", r.text)
    r = A.propose(sk, fix_splines=True)[0]
    _print(
        r.left == 0 and ("Block", 0) in r.accepted, "5 fixed in place: fully constrained", r.text
    )
    before = [tuple(p) for p in sk.Geometry[0].getPoles()]
    A.apply(sk, r)
    now = [tuple(p) for p in sk.Geometry[0].getPoles()]
    _print(before == now and clean(sk) and sk.DoF == 0, "5 and the spline did not move", sk.DoF)
    App.closeDocument(doc.Name)

    def ellipse(sk):  # (as a DXF brings it: no axis lines to measure)
        sk.addGeometry(Part.Ellipse(V(22, 14, 0), V(10, 13, 0), V(10, 10, 0)))
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)))

    doc, sk = new(draw=ellipse)
    r = A.propose(sk)[0]
    _print(A.free_spline(sk, r), "5 an ellipse without axes: the box is offered", r.loose)
    r = A.propose(sk, fix_splines=True)[0]
    _print(r.left == 0 and ("Block", 0) in r.accepted, "5 fixed in place too", r.text)
    A.apply(sk, r)
    _print(clean(sk) and sk.DoF == 0, "5 and fully constrained", sk.DoF)
    App.closeDocument(doc.Name)


def section_6():
    from fission180 import sketch_autoconstrain as A

    doc, sk = new(draw=plate)
    doc.openTransaction("AutoConstrain")
    A.apply(sk, A.propose(sk)[0])
    doc.commitTransaction()
    doc.undo()
    _print(sk.ConstraintCount == 0, "6 one undo step")
    doc.redo()
    _print(sk.ConstraintCount == 15, "6 redo", sk.ConstraintCount)
    path = os.path.join(tempfile.mkdtemp(), "auto.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    sk = doc.getObject("S")
    doc.recompute()
    _print(clean(sk) and sk.DoF == 0, "6 saved and opened: still fully constrained", sk.DoF)
    i = [i for i, c in enumerate(sk.Constraints) if c.Type == "DistanceX" and c.Value == 40][0]
    sk.setDatum(i, App.Units.Quantity("60 mm"))
    doc.recompute()
    box = sk.Shape.BoundBox
    _print(abs(box.XMin - 5) < 1e-6 and abs(box.XMax - 65) < 1e-6, "6 40 made 60: 5 to 65", box)
    App.closeDocument(doc.Name)


def section_7():
    from fission180 import sketch_autoconstrain as A

    def many(sk):
        for i in range(12):
            for j in range(10):
                x, y = 20 * i + 3, 15 * j + 2
                poly(sk, [(x, y), (x + 10, y), (x + 10, y + 7), (x, y + 7)])

    doc, sk = new(draw=many)
    # (its own working time, and no limit on the clock: a busy machine must not change the answer)
    budget, A.BUDGET = A.BUDGET, 600.0
    t = time.process_time()
    try:
        results = A.propose(sk)
    finally:
        A.BUDGET = budget
    took = time.process_time() - t
    _print(
        results[0].left == 0 and results[0].whole, "7 480 lines: fully constrained", results[0].text
    )
    _print(took < 30, "7 in reasonable time", took)
    print("autoconstrain: 480 lines took %.1f s" % took, flush=True)
    App.closeDocument(doc.Name)


def section_8():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import executor, headless

    host = headless.HeadlessHost(allow_overwrite=False)

    def call(tool, **args):
        return executor.run(tool, args, host)

    def drawn(kind, **args):
        return lambda: call("sketch_draw", sketch="Sketch1", kind=kind, **args)

    corner = [{"line": [5, 5, 25, 5]}, {"line": [25, 5, 25, 20]}]
    cases = (
        ("polygon", drawn("edge_polygon", points=[[10, 2], [20, 2], [15, 12]], sides=6), True),
        ("slot", drawn("slot_center_to_center", points=[[0, -5], [30, -5]], width=8), True),
        ("ellipse", drawn("ellipse", points=[[3, 4], [23, 4], [3, 14]]), True),
        (
            "offset",
            lambda: call(
                "sketch_modify", sketch="Sketch1", kind="offset", curves=[0, 1], distance=3
            ),
            True,
        ),
        (
            "mirror",
            lambda: call("sketch_pattern", sketch="Sketch1", kind="mirror", curves=[0, 1], line=-2),
            True,
        ),
        ("spline", drawn("fit_point_spline", points=[[0, 0], [10, 6], [20, 0], [30, 9]]), False),
    )
    for name, draw, whole in cases:
        call("new_design", name="AutoCon")
        call("create_curve_sketch", plane="XY", curves=corner)
        made = draw()
        _print(
            not made.is_error if hasattr(made, "is_error") else not made["is_error"],
            "8 %s drawn" % name,
            made,
        )
        sk = App.ActiveDocument.getObject("Sketch1")
        # (create_curve_sketch gives the two lines their sizes: loose again)
        for i in reversed(range(sk.ConstraintCount)):
            c = sk.Constraints[i]
            if c.Type in ("DistanceX", "DistanceY", "Distance") and c.First in (0, 1, -1):
                if c.Second in (0, 1) or c.Second < -100:
                    sk.delConstraint(i)
        sk.solve()
        answer = call("sketch_autoconstrain", sketch="Sketch1")
        text = answer["text"] if isinstance(answer, dict) else answer.text
        sk = App.ActiveDocument.getObject("Sketch1")
        _print(clean(sk), "8 %s: the sketch is sound" % name, text)
        if whole:
            _print(
                # (an offset and a mirror hold already: the tool then says so)
                sk.DoF == 0 and "ully constrained" in text,
                "8 %s: fully constrained" % name,
                text,
            )
        else:
            _print(
                "Still free to move: Spline 1." in text, "8 %s: it says what is free" % name, text
            )
        App.closeDocument(App.ActiveDocument.Name)


def main():
    sections = (section_1, section_2, section_3, section_4, section_5, section_6, section_7)
    for section in sections + (section_8,):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("autoconstrain done %d" % _count[0], flush=True)
