# SPDX-License-Identifier: LGPL-2.1-or-later
"""The panels every tab of Design shares (CONSTRUCT, INSPECT, INSERT, UTILITIES), tried with careless
designs on 2026-12-22, without a window (Fission180Tests/unit/test_panels_hunt_freecad.py runs it).
Every number is worked out here by hand, never with the code under test.

A  CONSTRUCT between two walls of an imported part that are out of parallel by a millionth: the
   Midplane stands between them (it stood 20 km away); Plane Through Two Edges takes their
   edges; Axis Through Two Planes says that they are parallel (an axis 20 km away).
B  An angle of 400 degrees is 40, typed and in Change Parameters (it became 360, so
   the plane stood at 0), and by formula; -400 is -40; saved and opened: the same.
C  Interference of two bodies in one place, one of them a hair aside as a move or a joint leaves
   it: the whole volume ("the bodies do not overlap"); two that only touch: none.
D  Measure between a free-form face and a curve: never longer than between two points of theirs
   (up to 0.6 mm too long in one pair of sixty).
E  Insert SVG / DXF: ellipses and their arcs of a mirrored file lie where the file has them, a
   circle drawn as a rational spline keeps its size, the size of a picture is that of its curves.
F  Canvas and Save As DXF on the slanted wall of a loft (flat, but a spline surface).
Prints "panels check OK|BAD <what>" per check and "panels check done <n>".
"""

import math
import os
import random
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("panels check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _is(got, want, what, tol=1e-6):
    _print(got is not None and abs(got - want) < tol, "%s: %r, by hand %r" % (what, got, want))


def _at(got, want, what, tol=1e-4):
    _print((V(got) - V(want)).Length < tol, "%s: %s, by hand %s" % (what, got, want))


def _body(doc, shape):
    """A body that holds `shape` as an imported part does."""
    from fission180 import bodies

    body = bodies.new_body(doc)
    holder = doc.addObject("Part::Feature", "Imported")
    holder.Shape = bodies.baked(shape)
    body.BaseFeature = holder
    doc.recompute()
    return body


def _normal(datum):
    return datum.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))


def _a_nearly_parallel():
    from fission180 import construct

    for lean in (3e-7, 1e-6):  # the sine of the angle: how exact a STEP file's directions are
        doc = App.newDocument("panelsA")
        d = 40 * lean
        outline = [V(0, 0, 0), V(20, 0, 0), V(20 + d, 0, 40), V(0, 0, 40), V(0, 0, 0)]
        body = _body(doc, Part.Face(Part.makePolygon(outline)).extrude(V(0, 30, 0)))
        tip = body.Tip
        walls = [
            (tip, "Face%d" % i)
            for i, f in enumerate(tip.Shape.Faces, 1)
            if abs(f.normalAt(0, 0).x) > 0.9
        ]
        mid = construct.make(body, "Midplane", walls)
        doc.recompute()
        _at(mid.getGlobalPlacement().Base, V(10, 15, 20), "A midplane, walls %g out" % lean)
        _is(abs(_normal(mid).x), 1.0, "A its direction")
        near = {}
        for i, e in enumerate(tip.Shape.Edges, 1):
            c = e.CenterOfMass
            if abs(c.z - 20) < 1e-3:
                near[(round(c.x), round(c.y))] = (tip, "Edge%d" % i)
        plane = construct.make(body, "PlaneTwoEdges", [near[(0, 0)], near[(20, 30)]])
        doc.recompute()
        want = V(30, -20, 0).normalize()  # upright, through (0, 0) and (20, 30)
        _is(abs(_normal(plane).dot(want)), 1.0, "A plane through opposite edges")
        try:
            construct.make(body, "AxisTwoPlanes", walls)
            _print(False, "A axis through parallel walls: refused")
        except construct.ConstructError as exc:
            _print("parallel" in str(exc), "A axis through parallel walls: %s" % exc)
        App.closeDocument(doc.Name)


def _b_angles():
    from fission180 import construct, parameters

    doc = App.newDocument("panelsB")
    body = _body(doc, Part.makeCylinder(5, 20))
    face = next(
        "Face%d" % i
        for i, f in enumerate(body.Shape.Faces, 1)
        if type(f.Surface).__name__ == "Cylinder"
    )

    def stands(datum, degrees, what):
        a = math.radians(degrees)
        want = V(5 * math.cos(a), 5 * math.sin(a), 3)
        _at(datum.getGlobalPlacement().Base, want, "B " + what)
        _is(_normal(datum).dot(V(math.cos(a), math.sin(a), 0)), 1.0, "B %s, its direction" % what)

    def make(angle):
        datum = construct.make(
            body, "TangentPlane", [(body.Tip, face)], {"angle": angle}, [V(5, 0, 3)]
        )
        doc.recompute()
        return datum

    for typed, want in ((400, 40), (-400, -40), (360, 0), (720, 0), (359.5, 359.5)):
        stands(make(typed), want, "angle %s" % typed)
    parameters.add_user(doc, "turn", "deg", "30")
    follows = make(0)
    key, refs, points, values, _f = construct.read(follows)
    read = parameters.read(doc, "turn * 2", "angle")
    construct.update(follows, key, refs, values, points, {"angle": read.freecad})
    doc.recompute()
    stands(follows, 60, "formula")
    parameters.set_user(doc, "turn", "200")
    doc.recompute()
    stands(follows, 40, "formula that grew to 400")
    parameters.set_user(doc, "turn", "205")
    doc.recompute()
    stands(follows, 50, "formula at 410")
    changed = make(10)
    row = next(
        r
        for r in parameters.model_parameters(doc)
        if r["object"] == construct.helper_of(changed).Name
    )
    parameters.set_model(doc, row, "400")
    doc.recompute()
    stands(changed, 40, "Change Parameters 400")
    path = os.path.join(tempfile.mkdtemp(), "angles.FCStd")
    names = follows.Name, changed.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute(None, True)
    stands(doc.getObject(names[0]), 50, "formula, opened again")
    stands(doc.getObject(names[1]), 40, "Change Parameters 400, opened again")
    App.closeDocument(doc.Name)


def _c_interference():
    from fission180 import analysis

    rng = random.Random(7)
    place = App.Placement(V(12.3, -7.7, 4.4), App.Rotation(V(1, 2, 3), 50))
    kinds = {
        "block": (Part.makeBox(9, 8, 7), 504.0, False),
        "ball": (Part.makeSphere(8), 4 / 3 * math.pi * 512, True),
        "shaft": (Part.makeCylinder(5, 10), 250 * math.pi, True),
        "ring": (Part.makeTorus(12, 3), 2 * math.pi**2 * 12 * 9, True),
    }
    for name, (solid, volume, turns) in kinds.items():
        first = solid.transformed(place.toMatrix(), True)
        wrong = []
        for i in range(20):
            hair = 10.0 ** -(4 + i % 3)
            aside = V(*[rng.uniform(-hair, hair) for _ in range(3)])
            turn = App.Rotation(V(0, 0, 1), rng.uniform(0, 360) if turns else 0)
            there = App.Placement(place.Base + aside, place.Rotation.multiply(turn))
            found = analysis.interference(
                [("a", first), ("b", solid.transformed(there.toMatrix(), True))]
            )
            got = found[0][2] if found else 0.0
            if abs(got - volume) > 3e-3 * solid.Area:  # (moved by up to 0.0014 mm)
                wrong.append(round(got, 3))
        _print(not wrong, "C %s twice, a hair aside: %.3f mm3 (wrong: %s)" % (name, volume, wrong))
    hole = Part.makeBox(30, 30, 10, V(-15, -15, 0)).cut(Part.makeCylinder(5, 10))
    for what, a, b, want in (
        ("shaft in its hole", hole, Part.makeCylinder(5, 30, V(0, 0, -10)), 0.0),
        ("blocks side by side", Part.makeBox(5, 5, 5), Part.makeBox(5, 5, 5, V(5, 1, 1)), 0.0),
        ("blocks on one edge", Part.makeBox(5, 5, 5), Part.makeBox(5, 5, 5, V(5, 5, 0)), 0.0),
        ("a small one inside", Part.makeBox(9, 9, 9), Part.makeBox(1, 2, 3, V(4, 4, 4)), 6.0),
        ("tiny ones", Part.makeBox(0.1, 0.1, 0.1), Part.makeBox(1, 1, 1, V(0.05, 0.05, 0.05)), 1.25e-4),
    ):
        found = analysis.interference([("a", a), ("b", b)])
        _is(found[0][2] if found else 0.0, want, "C " + what, 1e-7)


def _d_measure():
    from fission180 import measure

    rng = random.Random(2)

    def put(shape):
        shape = shape.copy()
        axis = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
        at = V(*[rng.uniform(-30, 30) for _ in range(3)])
        shape.Placement = App.Placement(at, App.Rotation(axis, rng.uniform(0, 360)))
        return shape

    def cloth():
        surface = Part.BSplineSurface()
        surface.interpolate(
            [[V(i * 5, j * 5, rng.uniform(-4, 4)) for j in range(5)] for i in range(5)]
        )
        return surface.toShape()

    wrong, apart = [], 0
    for _ in range(200):
        face, curve = put(cloth()), put(Part.Ellipse(V(), 9, 3).toShape())
        got = measure.relation(
            measure.Entity("face", shape=face), measure.Entity("edge", shape=curve)
        )
        p, q = got["points"]
        apart += abs((p - q).Length - got["distance"]) > 1e-6
        # any point of the curve is at least as far from the face as the distance given
        nearest = min(face.distToShape(Part.Vertex(x))[0] for x in curve.discretize(60))
        if got["distance"] > nearest + 1e-6:
            wrong.append((round(got["distance"], 4), round(nearest, 4)))
    _print(not wrong, "D free-form face and ellipse, 200 places (too long: %s)" % wrong)
    _print(not apart, "D the two points lie that far apart (%d not)" % apart)


def _e_curves():
    from fission180 import insert

    def off(a, b):
        return max(b.distToShape(Part.Vertex(p))[0] for p in a.discretize(40))

    oval = Part.Ellipse(V(3, 4, 0), 9, 3)
    for mirrored in (False, True):
        for turn in (0, 40):
            place = App.Placement(V(), App.Rotation(V(0, 0, 1), turn))
            if mirrored:
                place = place.multiply(App.Placement(V(), App.Rotation(V(1, 0, 0), 180)))
            for what, shape in (
                ("ellipse", oval.toShape()),
                ("ellipse arc", Part.ArcOfEllipse(oval, 0.3, 2.5).toShape()),
                ("ellipse arc over its start", Part.ArcOfEllipse(oval, 5, 7).toShape()),
                ("arc", Part.makeCircle(5, V(1, 2, 0), V(0, 0, 1), 20, 250)),
            ):
                shape.Placement = place
                made = insert.sketch_geometry(shape).toShape()
                far = max(off(shape, made), off(made, shape))
                _is(far, 0.0, "E %s%s turned %d" % ("mirrored " * mirrored, what, turn), 1e-5)
    ring = Part.Circle(V(1, 2, 3e-7), V(0, 0, 1), 5).toNurbs().toShape()
    made = insert.sketch_geometry(ring).toShape()
    _is(made.Length, 10 * math.pi, "E a circle drawn as a spline", 1e-4)
    low, high = insert.curves_bounds([ring])
    _at(V(*low, 0), V(-4, -3, 0), "E its box, one corner", 1e-3)
    _at(V(*high, 0), V(6, 7, 0), "E its box, the other corner", 1e-3)


def _f_slanted_wall():
    from fission180 import exchange, insert

    def square(half, z):
        points = [(-half, -half), (half, -half), (half, half), (-half, half), (-half, -half)]
        return Part.makePolygon([V(x, y, z) for x, y in points])

    doc = App.newDocument("panelsF")
    body = _body(doc, Part.makeLoft([square(10, 0), square(6, 20)], True))
    lean = math.hypot(20, 4)
    seen = 0
    for i, face in enumerate(body.Tip.Shape.Faces, 1):
        if type(face.Surface).__name__ == "Plane":
            continue
        seen += 1
        frame = insert.plane_frame((body.Tip, "Face%d" % i))
        # the wall goes 4 in over 20 up: its normal is (20 out, 4 up) / lean
        z = frame.Rotation.multVec(V(0, 0, 1))
        out = V(face.CenterOfMass.x, face.CenterOfMass.y, 0).normalize()
        _is(z.dot(out), 20 / lean, "F canvas on wall %d, out" % i)
        _is(z.z, 4 / lean, "F canvas on wall %d, up" % i)
        flat = exchange.face_frame(face).inverse()
        moved = face.copy()
        moved.transformShape(flat.toMatrix())
        _is(moved.BoundBox.ZLength, 0.0, "F Save As DXF of wall %d lies flat" % i, 1e-6)
    _is(seen, 4, "F walls that are spline surfaces")
    App.closeDocument(doc.Name)


PARTS = (_a_nearly_parallel, _b_angles, _c_interference, _d_measure, _e_curves, _f_slanted_wall)


def main():
    import traceback

    for part in PARTS:
        try:
            part()
        except Exception:
            traceback.print_exc()
            _print(False, "%s stopped" % part.__name__)
    print("panels check done %d" % _checks["n"], flush=True)
