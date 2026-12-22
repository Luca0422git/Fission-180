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
G  Export and Import Parameters: the file read by hand; into an empty design the same values and
   formulas (also when a line uses one further down); into the same design "Width_1" beside
   Width, with its formulas on the new ones; "change the one in the design" moves the part; a
   table program's semicolons, tabs, Windows letters and other column order; what is wrong said,
   the rest imported; no parameters, no folder, an Excel file: refused.
H  Insert DXF, files written by hand, each against its number of curves, length and box: blocks
   (they came in three times), turned, scaled, mirrored, one in another, with a base point, in
   rows and columns; parts of ellipses (they came in whole); arcs, circles, polylines and blocks
   AutoCAD mirrored (they lay on the wrong side); and lines, arcs, bulges, splines, units.
I  Derive: a sketch and a plane derived with their component (nested, moved, turned) stand where
   they are in the source, with Place Objects At Origin where they are in the component, after an
   update too; a derived parameter unticked while a box and another parameter use it: both keep
   their values, and work when changed again.
J  Curvature Map and Minimum Radius read a ball of radius 8 as 1/8 everywhere, its two poles too
   (flat there: a green dot), also imported as splines and as a hollow; a shaft and a hole.
K  A Tangent Plane and an axis square to a round face, made where the face was clicked, keep
   their side when the boss under them moves and grows (the plane swung round by 53 degrees);
   the same after Undo, Redo, OK in the dialog, and saved and opened.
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


def _g_parameter_files():
    from fission180 import parameters, parameters_core, parameters_file as files

    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "sizes.csv")

    def values(doc):
        doc.recompute()
        return {r["name"]: round(r["value"], 6) for r in parameters.user_rows(doc)}

    def refused(fn, what, word):
        try:
            fn()
            _print(False, "G %s: not refused" % what)
        except parameters_core.ParameterError as exc:
            _print(word in str(exc), "G %s: %s" % (what, exc))

    doc = App.newDocument("panelsG")
    refused(lambda: files.export_file(doc, path), "nothing to export", "no user parameters")
    parameters.add_user(doc, "Width", "mm", "40", 'the "long" side, outside')
    parameters.add_user(doc, "Inches", "in", "2", "gr\u00f6\u00dfe")
    parameters.add_user(doc, "Half", "mm", "Width / 2 + 1", favorite=False)
    parameters.add_user(doc, "Turn", "deg", "30")
    parameters.add_user(doc, "Count", "", "7")
    want = {"Width": 40, "Inches": 50.8, "Half": 21, "Turn": 30, "Count": 7}
    _print(values(doc) == want, "G the design's own %s" % values(doc))
    made, count = files.export_file(doc, path[:-4])
    _print(made == path and count == 5, "G five written, .csv added: %s" % made)
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig")
    lines = text.split("\r\n")
    _print(lines[0] == "Name,Unit,Expression,Value,Comments,Favorite", "G header %s" % lines[0])
    _print(
        lines[1] == 'Width,mm,40 mm,40,"the ""long"" side, outside",true', "G line %s" % lines[1]
    )
    _print(lines[3].endswith(",false"), "G no favourite: %s" % lines[3])

    rows = files.read_file(path)
    other = App.newDocument("panelsG2")
    done, wrong = files.import_rows(other, list(reversed(rows)))  # (Half before Width)
    _print(values(other) == want and not wrong, "G empty design: %s %s" % (values(other), wrong))
    shown = {r["name"]: r for r in parameters.user_rows(other)}
    _print("Width" in shown["Half"]["shown"], "G still a formula: %s" % shown["Half"]["shown"])
    _print(
        shown["Inches"]["comment"] == "gr\u00f6\u00dfe" and shown["Inches"]["unit"] == "in",
        "G comment and unit",
    )
    _print(not shown["Half"]["favorite"] and shown["Width"]["favorite"], "G the stars")

    rows[0]["expression"] = "100 mm"
    done, wrong = files.import_rows(doc, rows)
    got = values(doc)
    _print(got["Width"] == 40 and got["Width_1"] == 100, "G Width_1 beside Width: %s" % got)
    _print(got["Half"] == 21 and got["Half_1"] == 51, "G Half_1 follows Width_1: %s" % got)

    body = other.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    box.setExpression("Length", "Parameters.Width")
    done, wrong = files.import_rows(other, rows, files.CHANGE)
    got = values(other)
    _print(got["Width"] == 100 and got["Half"] == 51 and len(got) == 5, "G changed: %s" % got)
    _is(body.Shape.Volume, 10000.0, "G the part follows")

    for what, data in (
        ("semicolons, decimal commas", "Name;Unit;Expression\nA;mm;2,5\nB;mm;A * 2\n".encode()),
        ("tabs, other order, UTF-16", "Expression\tName\r\n2.5 mm\tA\r\nA * 2\tB".encode("utf-16")),
        ("Windows letters", "Name,Unit,Expression,Value,Comments\nA,mm,2.5,,\xe9\nB,mm,A*2,,".encode("cp1252")),
        ("no header", b"A,mm,2.5\nB,mm,A * 2"),
        ("values only", b"Name,Unit,Value\nA,mm,2.5\nB,mm,5"),
    ):
        with open(path, "wb") as handle:
            handle.write(data)
        fresh = App.newDocument("panelsG3")
        done, wrong = files.import_rows(fresh, files.read_file(path))
        got = values(fresh)
        _print(got == {"A": 2.5, "B": 5.0} and not wrong, "G %s: %s %s" % (what, got, wrong))
        App.closeDocument(fresh.Name)
    bad = files.rows_of(
        "Name,Unit,Expression\nGood,mm,3\nmm,mm,4\nLost,mm,Nobody * 2\nLoop,mm,Loop + 1\n"
        "Odd,parsec,1\nGood,mm,5\n2x,mm,1"
    )
    fresh = App.newDocument("panelsG4")
    done, wrong = files.import_rows(fresh, bad)
    _print(values(fresh) == {"Good": 3.0}, "G the good one comes in: %s" % values(fresh))
    _print(
        sorted(n for n, _w in wrong) == ["2x", "Good", "Loop", "Lost", "Odd", "mm"]
        and all(w for _n, w in wrong),
        "G the others are said: %s" % wrong,
    )
    refused(lambda: files.rows_of(" \n"), "empty file", "empty")
    refused(lambda: files.rows_of("hello"), "a letter", "no parameters")
    with open(path, "wb") as handle:
        handle.write(b"PK\x03\x04\x00\x00")
    refused(lambda: files.read_file(path), "an Excel file", "CSV")
    refused(lambda: files.read_file(path + "x"), "no such file", "could not be read")
    refused(
        lambda: files.export_file(doc, os.path.join(folder, "none", "a.csv")),
        "no such folder",
        "could not be written",
    )
    for d in (doc, other, fresh):
        App.closeDocument(d.Name)


def _h_dxf():
    from fission180 import insert

    circle = 2 * math.pi
    path = os.path.join(tempfile.mkdtemp(), "curves.dxf")

    def entity(kind, *pairs):
        return "0\n%s\n8\n0\n" % kind + "".join("%s\n%s\n" % pair for pair in pairs)

    def line(a, b, c, d):
        return entity("LINE", (10, a), (20, b), (30, 0), (11, c), (21, d), (31, 0))

    def arc(start, end, *more):
        at = ((10, 0), (20, 0), (30, 0), (40, 10), (50, start), (51, end))
        return entity("ARC", *at, *more)

    def oval(x, y, start, end, *more):
        at = ((10, 0), (20, 0), (30, 0), (11, x), (21, y), (31, 0), (40, 0.375))
        return entity("ELLIPSE", *at, (41, start), (42, end), *more)

    def poly(closed, points, *more):
        pairs = [(90, len(points)), (70, closed)]
        for x, y, bulge in points:
            pairs += [(10, x), (20, y), (42, bulge)]
        return entity("LWPOLYLINE", *pairs, *more)

    def block(name, base, inside):
        head = entity("BLOCK", (2, name), (70, 0), (10, base[0]), (20, base[1]), (30, 0))
        return head + inside + entity("ENDBLK")

    def placed(name, x, y, *more):
        return entity("INSERT", (2, name), (10, x), (20, y), (30, 0), *more)

    def round_(a, b, n=20000):  # an ellipse's length, summed up
        steps = (circle * i / n for i in range(n))
        return sum(math.hypot(a * math.sin(t), b * math.cos(t)) for t in steps) * circle / n

    back = ((210, 0), (220, 0), (230, -1))  # what AutoCAD's MIRROR leaves
    part = block("B", (0, 0), entity("CIRCLE", (10, 2), (20, 0), (30, 0), (40, 1)) + line(0, 0, 2, 0))
    outer = part + block("O", (1, 0), placed("B", 5, 0))
    bar = block("P", (3, 1), line(3, 1, 5, 1))
    one, quarter, turned = circle + 2, round_(8, 3) / 4, 4 * math.cos(math.pi / 6)
    eighth = math.tan(math.pi / 8)  # the bulge of a quarter circle
    vertices = (
        entity("VERTEX", (10, 0), (20, 0), (30, 0), (42, eighth))
        + entity("VERTEX", (10, 10), (20, 10), (30, 0))
        + entity("SEQEND")
    )
    cases = (
        # what, entities, blocks, unit, (curves, length, left, low, right, high)
        ("line", line(0, 0, 3, 4), "", 4, (1, 5, 0, 0, 3, 4)),
        ("line in inches", line(0, 0, 3, 4), "", 1, (1, 127, 0, 0, 76.2, 101.6)),
        ("arc", arc(270, 90), "", 4, (1, circle * 5, 0, -10, 10, 10)),
        ("slot", poly(1, [(0, 0, 0), (10, 0, 1), (10, 4, 0), (0, 4, 1)]), "", 4, (4, 20 + 2 * circle, -2, 0, 12, 4)),
        ("ellipse", oval(8, 0, 0, circle), "", 4, (1, 4 * quarter, -8, -3, 8, 3)),
        ("quarter ellipse", oval(8, 0, 0, circle / 4), "", 4, (1, quarter, 0, 0, 8, 3)),
        ("upright quarter", oval(0, 8, 0, circle / 4), "", 4, (1, quarter, -3, 0, 0, 8)),
        ("three quarters", oval(8, 0, circle / 4, circle), "", 4, (1, 3 * quarter, -8, -3, 8, 3)),
        ("mirrored quarter", oval(8, 0, 0, circle / 4, *back), "", 4, (1, quarter, 0, -3, 8, 0)),
        ("mirrored arc", arc(0, 90, *back), "", 4, (1, circle * 2.5, -10, 0, 0, 10)),
        ("mirrored circle", entity("CIRCLE", (10, 5), (20, 6), (30, 0), (40, 2), *back), "", 4, (1, circle * 2, -7, 4, -3, 8)),
        ("mirrored polyline", poly(0, [(0, 0, eighth), (10, 10, 0)], *back), "", 4, (1, circle * 2.5, -10, 0, 0, 10)),
        ("mirrored old polyline", entity("POLYLINE", (66, 1), (70, 0), *back) + vertices + line(0, 0, 1, 0), "", 4, (2, circle * 2.5 + 1, -10, 0, 1, 10)),
        ("block", placed("B", 10, 10), part, 4, (2, one, 10, 9, 13, 11)),
        ("block twice", placed("B", 10, 10) + placed("b", 20, 10), part, 4, (4, 2 * one, 10, 9, 23, 11)),
        ("block turned and scaled", placed("B", 10, 10, (41, 2), (42, 2), (43, 2), (50, 90)), part, 4, (2, 2 * one, 8, 10, 12, 16)),
        ("block flipped", placed("B", 10, 10, (41, -1), (42, 1), (43, 1)), part, 4, (2, one, 7, 9, 10, 11)),
        ("block pulled long", placed("B", 0, 0, (41, 2), (42, 1), (43, 1)), part, 4, (2, round_(2, 1) + 4, 0, -1, 6, 1)),
        ("block in a block, base point", placed("O", 10, 0), outer, 4, (2, one, 14, -1, 17, 1)),
        ("block in rows and columns", placed("B", 0, 0, (70, 3), (71, 2), (44, 10), (45, 10)), part, 4, (12, 6 * one, 0, -1, 23, 11)),
        ("the same turned, base point", placed("P", 7, 7, (50, 90), (41, 2), (42, 2), (43, 2), (70, 2), (71, 1), (44, 10)), bar, 4, (2, 8, 7, 7, 7, 21)),
        ("mirrored block", placed("B", 0, 0, (41, 2), (42, 2), (43, 2), (50, 30), *back), part, 4, (2, 2 * one, -turned - 2, 0, 0, 4)),
    )
    for what, entities, blocks, unit, want in cases:
        text = "0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1015\n9\n$INSUNITS\n70\n%d\n0\nENDSEC\n" % unit
        if blocks:
            text += "0\nSECTION\n2\nBLOCKS\n%s0\nENDSEC\n" % blocks
        text += "0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n" % entities
        with open(path, "w") as handle:
            handle.write(text)
        edges = [e for _layer, some in insert.read_curves(path) for e in some]
        made = insert.curves_to_geometry(edges)
        low, high = insert.curves_bounds(edges)
        got = (len(made), sum(g.toShape().Length for g in made)) + tuple(low) + tuple(high)
        got = tuple(round(x, 3) + 0.0 for x in got)
        fits = all(abs(a - b) < 2e-3 * max(1, abs(b)) for a, b in zip(got, want))
        _print(fits, "H %s: %s, by hand %s" % (what, got, tuple(round(x, 3) for x in want)))


def _i_derive():
    from fission180 import bodies, components, construct, derive, parameters

    folder = tempfile.mkdtemp()

    def box(body, length, width, height):
        step = body.newObject("PartDesign::AdditiveBox", "Box")
        step.Length, step.Width, step.Height = length, width, height
        return step

    source = App.newDocument("panelsI")
    parameters.add_user(source, "Wide", "mm", "12")
    outer = components.new_component(source, "Outer")
    outer.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    inner = components.new_component(source, "Inner", outer)
    inner.Placement = App.Placement(V(0, 20, 5), App.Rotation(V(1, 0, 0), 90))
    box(components.new_body_in(source, outer, "Plate"), 30, 20, 5)
    pin = components.new_body_in(source, inner, "Pin")
    box(pin, 3, 4, 8)
    source.recompute()
    sketch = pin.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(1, 2, 0), V(0, 0, 1), 2))
    top = next("Face%d" % i for i, f in enumerate(pin.Shape.Faces, 1) if f.normalAt(0, 0).z > 0.9)
    construct.make(pin, "OffsetPlane", [(pin.Tip, top)], {"distance": 4})
    source.recompute()
    path = os.path.join(folder, "Source.FCStd")
    source.saveAs(path)
    data = derive.read_source(path)
    # Inner's x, y, z in the design: x -> +y, y -> +z, z -> +x (turned 90 about X, then about Z)
    # and its origin (0, 20, 5) of Outer: (100 - 20, 0, 5)
    design = {"Sketcher::SketchObject": V(80, 0, 5), "PartDesign::Plane": V(80 + 12, 0, 5)}
    in_outer = {"Sketcher::SketchObject": V(0, 20, 5), "PartDesign::Plane": V(0, 20 - 12, 5)}

    def stand(master, want, normal, what):
        doc = master.Document
        doc.recompute()
        steps = derive.result_steps(master)
        _is(len(steps), 2, "I %s, two steps" % what)
        for step in steps:
            place = step.getGlobalPlacement()
            # (a plane on a face lies at the face's own middle or corner: along its normal)
            flat = (place.Base - want[step.TypeId]).dot(normal)
            _is(flat, 0.0, "I %s, %s" % (what, step.TypeId))
            _is(place.Rotation.multVec(V(0, 0, 1)).dot(normal), 1.0, "I %s, its direction" % what)

    target = App.newDocument("panelsI2")
    keys = [k for k in data["items"] if not k.startswith(("body", "parameter"))]
    master = derive.derive(target, data, keys)
    stand(master, design, V(1, 0, 0), "with its component")
    derive.update(master)
    stand(master, design, V(1, 0, 0), "updated")
    derive.set_place_at_origin(master, True, data)
    stand(master, in_outer, V(0, -1, 0), "put at the origin")
    steps_only = [k for k in keys if not k.startswith("component")]
    stand(derive.derive(target, data, steps_only), design, V(1, 0, 0), "on their own")

    user = App.newDocument("panelsI3")
    master = derive.derive(user, data, ["parameter:Wide"])
    body = bodies.new_body(user)
    step = box(body, 5, 5, 5)
    step.setExpression("Length", "Parameters.Wide")
    parameters.add_user(user, "Double", "mm", "Wide * 2")
    user.recompute()
    _is(body.Shape.Volume, 300.0, "I a box on the derived parameter")
    derive.remove_items(master, ["parameter:Wide"])
    user.recompute(None, True)
    _is(body.Shape.Volume, 300.0, "I unticked: the box keeps its size")
    _print(not step.ExpressionEngine, "I no formula with a parameter that is gone")
    rows = {r["name"]: r["value"] for r in parameters.user_rows(user)}
    _print(rows == {"Double": 24.0}, "I the other parameter keeps its value: %s" % rows)
    parameters.set_user(user, "Double", "30")
    step.Length = 6
    user.recompute()
    _is(body.Shape.Volume, 150.0, "I both can be changed again")
    for doc in (source, target, user):
        App.closeDocument(doc.Name)


def _j_curvature():
    from fission180 import surface_analysis

    doc = App.newDocument("panelsJ")
    block = Part.makeBox(30, 30, 30, V(-15, -15, -15))
    for what, shape, kind, want in (
        ("ball", Part.makeSphere(8), "Sphere", (-0.125, -0.125)),
        ("ball of splines", Part.makeSphere(8).toNurbs(), "BSplineSurface", (-0.125, -0.125)),
        ("hollow ball", block.cut(Part.makeSphere(8)), "Sphere", (0.125, 0.125)),
        ("shaft", Part.makeCylinder(5, 20), "Cylinder", (-0.2, 0)),
        ("hole", block.cut(Part.makeCylinder(5, 60, V(0, 0, -30))), "Cylinder", (0, 0.2)),
    ):
        body = _body(doc, shape)
        names = [
            "Face%d" % i
            for i, f in enumerate(body.Shape.Faces, 1)
            if type(f.Surface).__name__ == kind
        ]
        found = surface_analysis.mesh(body, names, curvature=True).curvatures
        wrong = {
            tuple(round(k, 4) for k in sorted(pair))
            for pair in found
            if max(abs(a - b) for a, b in zip(sorted(pair), want)) > 1e-3
        }
        _print(found and not wrong, "J %s: %d points (wrong: %s)" % (what, len(found), wrong))
    App.closeDocument(doc.Name)


def _k_sides():
    from fission180 import bodies, construct

    doc = App.newDocument("panelsK")
    doc.UndoMode = 1
    body = bodies.new_body(doc)
    sketch = body.newObject("Sketcher::SketchObject", "Round")
    sketch.addGeometry(Part.Circle(V(12, 14, 0), V(0, 0, 1), 5))
    pad = body.newObject("PartDesign::Pad", "Boss")
    pad.Profile, pad.Length = sketch, 20
    doc.recompute()
    side = next(
        "Face%d" % i
        for i, f in enumerate(pad.Shape.Faces, 1)
        if type(f.Surface).__name__ == "Cylinder"
    )
    picks = [(pad, side)]
    made = [
        construct.make(body, "TangentPlane", picks, {"angle": 0}, [V(17, 14, 6)]).Name,
        construct.make(body, "AxisNormal", picks, None, [V(12, 19, 6)]).Name,
    ]
    doc.recompute()

    def stand(x, y, r, what):
        plane, axis = (App.ActiveDocument.getObject(n) for n in made)
        _at(plane.getGlobalPlacement().Base, V(x + r, y, 6), "K %s, the plane" % what)
        _is(_normal(plane).x, 1.0, "K %s, its direction" % what)
        _at(axis.getGlobalPlacement().Base, V(x, y + r, 6), "K %s, the axis" % what)
        _is(_normal(axis).y, 1.0, "K %s, its direction" % what)

    stand(12, 14, 5, "as made")
    doc.openTransaction("Move the boss")
    sketch.delGeometries([0])
    sketch.addGeometry(Part.Circle(V(20, 8, 0), V(0, 0, 1), 7))
    pad.Length = 30
    doc.recompute()
    doc.commitTransaction()
    stand(20, 8, 7, "moved and wider")
    doc.undo()
    doc.recompute()
    stand(12, 14, 5, "Undo")
    doc.redo()
    doc.recompute()
    stand(20, 8, 7, "Redo")
    plane = doc.getObject(made[0])
    key, refs, points, values, formulas = construct.read(plane)
    construct.update(plane, key, refs, values, points, formulas)  # (OK in its dialog)
    doc.recompute(None, True)
    stand(20, 8, 7, "OK in the dialog")
    path = os.path.join(tempfile.mkdtemp(), "sides.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    doc.recompute(None, True)
    stand(20, 8, 7, "opened again")
    App.closeDocument(doc.Name)


PARTS = (_a_nearly_parallel, _b_angles, _c_interference, _d_measure, _e_curves, _f_slanted_wall, _g_parameter_files, _h_dxf, _i_derive, _j_curvature, _k_sides)


def main():
    import traceback

    for part in PARTS:
        try:
            part()
        except Exception:
            traceback.print_exc()
            _print(False, "%s stopped" % part.__name__)
    print("panels check done %d" % _checks["n"], flush=True)
