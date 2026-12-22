# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2026-12-18 hunt through INSPECT, CONSTRUCT and Change Parameters, without a window
(Fission180Tests/unit/test_inspect_construct_hunt_freecad.py runs it).

A  Every CONSTRUCT plane, axis and point (Offset Plane, Plane at Angle, Tangent Plane,
   Midplane, Plane Through Two Edges / Three Points, Plane Tangent at Point, Plane Along
   Path; Axis Through Cylinder / Normal at Point / Two Planes / Two Points / Edge; Point at
   Vertex / Through Two Edges / Three Planes / Center of Circle / Edge and Plane / Along
   Path) built on a block with a round boss: where Fusion puts it; the block made taller:
   each follows; saved and opened: the same; read() gives back what it was built from.
B  Change Parameters: a parameter's unit changed to another kind (a length made an angle or
   a number) while a step uses it is refused, naming the step (it broke the Extrude without
   a word); a parameter nothing uses still changes kind; a change within the kind (mm to
   in) keeps the size.
C  Measure: a cylinder face's radius; distances and angles between faces, planes and axes.
D  A starred sketch dimension (a model parameter in Favorites) keeps its star when a
   constraint before it is deleted (it went to the next number: lost its star, and a new
   dimension made at the old number got it); undo puts it back; a deleted dimension's star
   goes; saved and opened: the same.
E  A parameter that turns a Plane at Angle: what uses it is named as the timeline names the
   plane ("Plane1"), not by its hidden helper ("Plane1 frame"), in the refusals of Delete and
   of a unit change.
F  Measure on round faces: a whole ball shows its radius and diameter and no "Perimeter 0";
   a cone's side its half angle and the radius at each end (one end for a cone to a point);
   a half ball (cut) keeps its perimeter.
G  Sketch dimensions keep their names (d5, d6) when an earlier one is deleted; undo and
   redo; a new one gets the design's next number (after the Extrude's), never a deleted
   one's; a named dimension keeps its name; an old sketch (no names kept, in a design as it
   is opened) shows the names it showed before; save and reopen;
   the explanation of a dimension that cannot be 0 uses the kept name.
H  Sketch dimensions named in formulas, as in Fusion (d6 * 2): a value box and a user
   parameter take d6 (FreeCAD's Base.Constraints[5]) and show d6 again; the Extrude follows
   the height; a dimension of the same sketch takes one too; a dimension in its own formula
   is refused; deleting a used dimension is refused, naming what uses it (also the AI's
   delete of the line it is on); a constraint
   before it deleted: FreeCAD renumbers, the formula still reads d6; a named dimension is
   named by its name; a second old sketch with its own d6: both shown "d6 (Sketch ...)",
   bare d6 refused with the choices, the qualified form taken; a new dimension gets the
   design's next number; saved and opened: the same.
I  Every step size has a d-name from the design's counter, as in Fusion: an older design
   opened keeps its sketch's d5, d6 and gives the Extrude d7, d8 (Change Parameters'
   Parameter column says what each is: Distance, Vertical Dimension); a new Fillet gets d9;
   d7 typed in a formula is the Extrude's distance, Pad.Length typed the old way still works
   and shows d7; renamed (Extrude's d7 -> Depth, the sketch's d6 -> Height) every formula
   shows the new name, a name in use / a user parameter's / a unit is refused (and a user
   parameter may not take a model parameter's name), saved and
   opened: the same; the Fillet deleted: its number is not given again; a change that
   takes away a used dimension (an arc deleted with its radius; the dimension itself:
   FreeCAD would point the formula at the next dimension) is refused with Delete's words,
   also the AI's delete; a change after which FreeCAD keeps the dimension on the curves
   left (a side deleted, the AI's Break, a Trim that makes a circle an arc) is fine and the
   dimension keeps its name; the AI's list_parameters gives the names.
Prints "hunt check OK|BAD <what>" per check and "hunt check done <n>".
"""

import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("hunt check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _block(name, length=10.0):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Base")
    sk.AttachmentSupport = [(doc.getObject("XY_Plane"), "")]
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    sk.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = length
    doc.recompute()
    return doc, body, sk, pad


def _reopened(doc):
    """`doc` saved, closed and opened again (as a person opens a saved design)."""
    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "%s.FCStd" % doc.Name)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    App.setActiveDocument(doc.Name)
    doc.recompute()
    return doc


# -- A --------------------------------------------------------------------------------------------
def check_constructions():
    from fission180 import construct as c

    doc, body, _sk, pad = _block("HuntA")
    top = [i for i, f in enumerate(pad.Shape.Faces, 1) if abs(f.CenterOfMass.z - 10) < 1e-6][0]
    sk2 = body.newObject("Sketcher::SketchObject", "Boss")
    sk2.AttachmentSupport = [(pad, "Face%d" % top)]
    sk2.MapMode = "FlatFace"
    sk2.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 5))
    boss = body.newObject("PartDesign::Pad", "BossPad")
    boss.Profile = sk2
    boss.Length = 8
    doc.recompute()
    shape = boss.Shape

    def face(pred):
        return [("Face%d" % i) for i, f in enumerate(shape.Faces, 1) if pred(f)][0]

    def edge(a, b=None, circle_z=None):
        for i, e in enumerate(shape.Edges, 1):
            if circle_z is not None:
                if hasattr(e.Curve, "Radius") and abs(e.Curve.Center.z - circle_z) < 1e-6:
                    return "Edge%d" % i
                continue
            q = [v.Point for v in e.Vertexes]
            if len(q) == 2 and {tuple(round(x, 6) for x in p) for p in q} == {a, b}:
                return "Edge%d" % i
        return None

    def vert(x, y, z):
        for i, v in enumerate(shape.Vertexes, 1):
            if (v.Point - V(x, y, z)).Length < 1e-6:
                return "Vertex%d" % i
        return None

    def plane(z):
        return lambda f: f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - z) < 1e-6

    top = face(plane(10))
    bottom = face(plane(0))
    side = face(
        lambda f: f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.x - 40) < 1e-6
    )
    cylinder = face(lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    front_top = edge((0.0, 0.0, 10.0), (40.0, 0.0, 10.0))
    back_top = edge((0.0, 30.0, 10.0), (40.0, 30.0, 10.0))
    upright = edge((40.0, 0.0, 0.0), (40.0, 0.0, 10.0))
    rim = edge(None, circle_z=18.0)
    xy, xz = doc.getObject("XY_Plane"), doc.getObject("XZ_Plane")

    def near(p, q):
        return (p - q).Length < 1e-6

    cases = [
        ("OffsetPlane", [(boss, top)], {"distance": 5}, lambda p, L: abs(p.z - (L + 5)) < 1e-6),
        ("PlaneAtAngle", [(boss, front_top)], {"angle": 45}, lambda p, L: near(p, V(20, 0, L))),
        ("TangentPlane", [(boss, cylinder)], {}, lambda p, L: abs(p.z - (L + 4)) < 1e-6),
        ("Midplane", [(boss, top), (boss, bottom)], {}, lambda p, L: abs(p.z - L / 2) < 1e-6),
        (
            "PlaneTwoEdges",
            [(boss, front_top), (boss, back_top)],
            {},
            lambda p, L: abs(p.z - L) < 1e-6,
        ),
        (
            "PlaneThreePoints",
            [(boss, vert(0, 0, 10)), (boss, vert(40, 0, 10)), (boss, vert(40, 30, 0))],
            {},
            lambda p, L: abs(p.z - (2 * L) / 3) < 1e-6,
        ),
        (
            "PlaneAtPoint",
            [(boss, top), (boss, vert(40, 30, 10))],
            {},
            lambda p, L: near(p, V(40, 30, L)),
        ),
        (
            "PlaneAlongPath",
            [(boss, upright)],
            {"fraction": 0.5},
            lambda p, L: near(p, V(40, 0, L / 2)),
        ),
        ("AxisCylinder", [(boss, cylinder)], {}, lambda p, L: abs(p.x - 20) + abs(p.y - 15) < 1e-6),
        ("AxisNormal", [(boss, top), (boss, vert(0, 0, 10))], {}, lambda p, L: near(p, V(0, 0, L))),
        (
            "AxisTwoPlanes",
            [(boss, top), (boss, side)],
            {},
            lambda p, L: abs(p.z - L) + abs(p.x - 40) < 1e-6,
        ),
        (
            "AxisTwoPoints",
            [(boss, vert(0, 0, 0)), (boss, vert(0, 0, 10))],
            {},
            lambda p, L: near(p, V(0, 0, L / 2)),
        ),
        ("AxisEdge", [(boss, upright)], {}, lambda p, L: near(p, V(40, 0, L / 2))),
        ("PointVertex", [(boss, vert(40, 30, 10))], {}, lambda p, L: near(p, V(40, 30, L))),
        (
            "PointTwoEdges",
            [(boss, front_top), (boss, upright)],
            {},
            lambda p, L: near(p, V(40, 0, L)),
        ),
        (
            "PointThreePlanes",
            [(boss, top), (boss, side), (xz, "")],
            {},
            lambda p, L: near(p, V(40, 0, L)),
        ),
        ("PointCenter", [(boss, rim)], {}, lambda p, L: near(p, V(20, 15, L + 8))),
        ("PointEdgePlane", [(boss, upright), (xy, "")], {}, lambda p, L: near(p, V(40, 0, 0))),
        (
            "PointAlongPath",
            [(boss, upright)],
            {"fraction": 0.25},
            lambda p, L: near(p, V(40, 0, L / 4)),
        ),
    ]
    made = {}
    for key, refs, values, check in cases:
        try:
            datum = c.make(body, key, refs, values)
            doc.recompute()
            made[key] = (datum, check)
            _print(
                check(datum.Placement.Base, 10.0),
                "A %s where Fusion puts it (%s)" % (key, datum.Placement.Base),
            )
        except Exception as exc:
            _print(False, "A %s raised %s" % (key, exc))
    pad.Length = 14
    doc.recompute()
    for key, (datum, check) in made.items():
        _print(
            check(datum.Placement.Base, 14.0) and "Invalid" not in datum.State,
            "A %s follows a taller block (%s)" % (key, datum.Placement.Base),
        )
    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "a.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    for key, (_datum, check) in made.items():
        found = [o for o in doc.Objects if getattr(o, c.PROP_KEY, None) == key]
        ok = len(found) == 1 and check(found[0].Placement.Base, 14.0)
        if ok:
            got = c.read(found[0])
            ok = got[0] == key and len(got[1]) == len([r for r in dict(cases_by_key(cases))[key]])
        _print(ok, "A %s saved and opened: the same, read() gives it back" % key)
    App.closeDocument(doc.Name)


def cases_by_key(cases):
    return [(key, refs) for key, refs, _values, _check in cases]


# -- B --------------------------------------------------------------------------------------------
def check_parameter_units():
    from fission180 import parameters as P
    from fission180 import parameters_core as core

    doc, _body, _sk, pad = _block("HuntB")
    P.add_user(doc, "depth", "mm", "12")
    P.add_user(doc, "spare", "mm", "5")
    P._set(pad, "Length", "depth", P.user_names(doc))
    doc.recompute()
    _print(abs(pad.Length.Value - 12) < 1e-9, "B the Extrude follows depth (12)")
    for unit, words in (("deg", "an angle"), ("", "a number")):
        try:
            P.set_unit(doc, "depth", unit)
            refused = ""
        except core.ParameterError as exc:
            refused = str(exc)
        doc.recompute()
        _print(
            "Extrude" in refused and words in refused,
            "B depth made %s while the Extrude uses it: refused, naming it (%r)" % (words, refused),
        )
        _print(
            P.unit_of_parameter(doc, "depth") == "mm" and abs(pad.Length.Value - 12) < 1e-9,
            "B ...depth still 12 mm, the Extrude as it was",
        )
        _print(
            "Invalid" not in pad.State and "Touched" not in pad.State,
            "B ...the Extrude is fine (%s)" % list(pad.State),
        )
    P.set_unit(doc, "depth", "in")
    doc.recompute()
    row = [r for r in P.user_rows(doc) if r["name"] == "depth"][0]
    _print(
        P.unit_of_parameter(doc, "depth") == "in" and abs(pad.Length.Value - 12) < 1e-9,
        "B depth shown in inches: the size stays (%s)" % row["display"],
    )
    P.set_unit(doc, "spare", "deg")
    _print(
        P.unit_of_parameter(doc, "spare") == "deg", "B a parameter nothing uses becomes an angle"
    )
    App.closeDocument(doc.Name)


# -- C --------------------------------------------------------------------------------------------
def check_measure():
    from fission180 import measure as M

    doc = App.newDocument("HuntC")
    body = doc.addObject("PartDesign::Body", "Body")
    cyl = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
    cyl.Radius = 6
    cyl.Height = 20
    doc.recompute()
    faces = cyl.Shape.Faces
    side = (
        "Face%d"
        % [i for i, f in enumerate(faces, 1) if f.Surface.TypeId == "Part::GeomCylinder"][0]
    )
    top = (
        "Face%d"
        % [
            i
            for i, f in enumerate(faces, 1)
            if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - 20) < 1e-6
        ][0]
    )
    rows = dict((n, v) for n, v, _q in M.properties(M.entity(cyl, side)))
    _print(abs(rows.get("Radius", 0) - 6) < 1e-9, "C the round face's radius 6 (%s)" % rows)
    rows, _r = M.results(M.entity(cyl, top), M.entity(doc.getObject("XY_Plane")))
    got = dict((n, v) for n, v, _q in rows)
    _print(
        abs(got["Distance"] - 20) < 1e-9 and abs(got["Angle"]) < 1e-9,
        "C top face to XY: 20, 0 deg (%s)" % got,
    )
    rows, _r = M.results(M.entity(cyl, side), M.entity(doc.getObject("Z_Axis")))
    got = dict((n, v) for n, v, _q in rows)
    _print(
        abs(got["Distance"] - 6) < 1e-9 and abs(got["Angle"]) < 1e-9,
        "C round face to the Z axis: 6, 0 deg (%s)" % got,
    )
    App.closeDocument(doc.Name)


# -- D --------------------------------------------------------------------------------------------
def check_starred_dimension():
    from fission180 import parameters as P

    doc, _body, sk, _pad = _block("HuntD")
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    doc.recompute()

    def rows():
        return [r for r in P.model_parameters(doc) if r["object"] == "Base"]

    height = [r for r in rows() if abs(r["value"] - 30) < 1e-9][0]
    P.set_favorite(doc, P.model_key(height), True)
    _print([r["value"] for r in rows() if r["favorite"]] == [30.0], "D the 30 mm height starred")
    doc.openTransaction("Delete")
    sk.delConstraint(4)  # (the 40 mm width, before it)
    doc.commitTransaction()
    doc.recompute()
    starred = [r["value"] for r in rows() if r["favorite"]]
    _print(starred == [30.0], "D the width deleted: the height keeps its star (%s)" % starred)
    _print(
        P.favorites(doc) == ["Base:.Constraints[4]"],
        "D ...under its new number (%s)" % P.favorites(doc),
    )
    sk.addConstraint(Sketcher.Constraint("Distance", 2, 12.0))  # (a new one, number 5)
    doc.recompute()
    starred = [r["value"] for r in rows() if r["favorite"]]
    _print(starred == [30.0], "D a new dimension at the old number is not starred (%s)" % starred)
    doc.undo()
    doc.recompute()
    starred = [r["value"] for r in rows() if r["favorite"]]
    _print(starred == [30.0], "D undo of the delete: still the height alone (%s)" % starred)
    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "d.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    sk = doc.getObject("Base")
    starred = [
        r["value"] for r in P.model_parameters(doc) if r["object"] == "Base" and r["favorite"]
    ]
    _print(starred == [30.0], "D saved and opened: the height starred (%s)" % starred)
    doc.openTransaction("Delete")
    sk.delConstraint(5)  # (the height itself)
    doc.commitTransaction()
    doc.recompute()
    starred = [r for r in P.model_parameters(doc) if r["object"] == "Base" and r["favorite"]]
    _print(starred == [], "D the height deleted: no star left on another (%s)" % starred)
    App.closeDocument(doc.Name)


# -- E --------------------------------------------------------------------------------------------
def check_construction_users():
    from fission180 import construct as c
    from fission180 import parameters as P
    from fission180 import parameters_core as core

    doc, body, _sk, pad = _block("HuntE")
    edge = [
        "Edge%d" % i
        for i, e in enumerate(pad.Shape.Edges, 1)
        if {tuple(round(x, 6) for x in v.Point) for v in e.Vertexes}
        == {(0.0, 0.0, 10.0), (40.0, 0.0, 10.0)}
    ][0]
    P.add_user(doc, "tilt", "deg", "30")
    plane = c.make(body, "PlaneAtAngle", [(pad, edge)], {"angle": 30})
    c.update(plane, "PlaneAtAngle", [(pad, edge)], {"angle": 30}, formulas={"angle": "tilt"})
    doc.recompute()
    P.set_user(doc, "tilt", "60")
    doc.recompute()
    n = plane.Placement.Rotation.multVec(V(0, 0, 1))
    _print(abs(abs(n.z) - 0.8660254) < 1e-6, "E the plane turns with tilt = 60 (%s)" % n)
    shown = P._step_names(doc).get(plane.Name) or plane.Label  # (the timeline's "Plane 1")
    users = P.users_of(doc, "tilt")
    _print(users == [shown], "E tilt is used by %s (%s)" % (shown, users))
    try:
        P.remove_user(doc, "tilt")
        said = ""
    except core.ParameterError as exc:
        said = str(exc)
    _print(shown in said and "frame" not in said, "E Delete refused naming the plane (%r)" % said)
    App.closeDocument(doc.Name)


# -- F --------------------------------------------------------------------------------------------
def check_round_faces():
    import math

    from fission180 import measure as M

    doc = App.newDocument("HuntF")
    body = doc.addObject("PartDesign::Body", "Body")
    ball = body.newObject("PartDesign::AdditiveSphere", "Sphere")
    ball.Radius = 7
    body2 = doc.addObject("PartDesign::Body", "Body001")
    cone = body2.newObject("PartDesign::AdditiveCone", "Cone")
    cone.Radius1, cone.Radius2, cone.Height = 5, 2, 10
    body3 = doc.addObject("PartDesign::Body", "Body002")
    point = body3.newObject("PartDesign::AdditiveCone", "Point")
    point.Radius1, point.Radius2, point.Height = 4, 0, 6
    body4 = doc.addObject("PartDesign::Body", "Body003")
    half = body4.newObject("PartDesign::AdditiveSphere", "Half")
    half.Radius = 3
    half.Angle1 = 0  # (from the equator up: a dome)
    doc.recompute()

    def rows(obj, kind):
        index = [i for i, f in enumerate(obj.Shape.Faces, 1) if f.Surface.TypeId == kind][0]
        return dict((n, v) for n, v, _q in M.properties(M.entity(obj, "Face%d" % index)))

    got = rows(ball, "Part::GeomSphere")
    _print(
        abs(got.get("Radius", 0) - 7) < 1e-9 and abs(got.get("Diameter", 0) - 14) < 1e-9,
        "F a ball: radius 7, diameter 14 (%s)" % got,
    )
    _print("Perimeter" not in got, "F ...no Perimeter 0 for a whole ball")
    got = rows(cone, "Part::GeomCone")
    half_angle = math.degrees(math.atan(3.0 / 10.0))
    _print(abs(got.get("Half Angle", 0) - half_angle) < 1e-9, "F a cone's half angle (%s)" % got)
    _print(
        abs(got.get("Small End Radius", 0) - 2) < 1e-9
        and abs(got.get("Large End Radius", 0) - 5) < 1e-9,
        "F ...the radius at each end, 2 and 5",
    )
    _print(abs(got.get("Perimeter", 0) - 14 * math.pi) < 1e-6, "F ...its perimeter, the circles")
    got = rows(point, "Part::GeomCone")
    _print(
        abs(got.get("End Radius", 0) - 4) < 1e-9 and "Small End Radius" not in got,
        "F a cone to a point: one end radius, 4 (%s)" % got,
    )
    got = rows(half, "Part::GeomSphere")
    _print(
        abs(got.get("Perimeter", 0) - 6 * math.pi) < 1e-6 and abs(got.get("Radius", 0) - 3) < 1e-9,
        "F a dome keeps its perimeter (its rim) and shows its radius (%s)" % got,
    )
    App.closeDocument(doc.Name)


# -- G --------------------------------------------------------------------------------------------
def check_dimension_names():
    from fission180 import parameters as P
    from fission180 import sketch_dimension_names as N
    from fission180 import sketch_explain, sketch_explain_core

    doc, _body, sk, _pad = _block("HuntG")
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    doc.recompute()
    doc = _reopened(doc)  # (a design saved before names were kept)
    sk = doc.getObject("Base")

    def labels():
        return [
            (r["label"], round(r["value"], 6))
            for r in P.model_parameters(doc)
            if r["object"] == "Base"
        ]

    def step(name, fn):
        doc.openTransaction(name)
        fn()
        doc.commitTransaction()
        doc.recompute()
        N.keep(sk)  # (as the open sketch does after each change)

    _print(labels() == [("d5", 40.0), ("d6", 30.0)], "G an old sketch: d5 and d6 (%s)" % labels())
    _print(
        sorted((N._stored(sk) or {}).values()) == ["d5", "d6"],
        "G names kept as the design was opened (%s)" % N._stored(sk),
    )
    step("Delete", lambda: sk.delConstraint(4))
    _print(labels() == [("d6", 30.0)], "G the width deleted: the height stays d6 (%s)" % labels())
    info = sketch_explain.constraint_info(sk, 4)
    said = sketch_explain_core.bad_size_reason(info, {})
    _print("d6" in said and "d5" not in said, "G the explanation says d6 (%r)" % said)
    doc.undo()
    doc.recompute()
    _print(
        labels() == [("d5", 40.0), ("d6", 30.0)],
        "G undo: the width is back as d5, the height d6 (%s)" % labels(),
    )
    doc.redo()
    doc.recompute()
    _print(labels() == [("d6", 30.0)], "G redo: the height d6 (%s)" % labels())
    step("Dimension", lambda: sk.addConstraint(Sketcher.Constraint("DistanceY", 3, 1, 3, 2, -30.0)))
    _print(
        labels() == [("d6", 30.0), ("d9", -30.0)] or labels() == [("d6", 30.0), ("d9", 30.0)],
        "G a new dimension: d9 (the Extrude has d7, d8), not the deleted d5 (%s)" % labels(),
    )
    step("Name", lambda: sk.renameConstraint(4, "Height"))
    _print(
        [n for n, _v in labels()] == ["Height", "d9"],
        "G a named one keeps its name (%s)" % labels(),
    )
    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "g.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    sk = doc.getObject("Base")
    _print(
        [n for n, _v in labels()] == ["Height", "d9"],
        "G saved and opened: the same (%s)" % labels(),
    )
    step("Delete", lambda: sk.delConstraint(4))
    _print([n for n, _v in labels()] == ["d9"], "G the named one deleted: d9 stays (%s)" % labels())
    App.closeDocument(doc.Name)


# -- H --------------------------------------------------------------------------------------------
def check_dimension_formulas():
    from fission180 import parameters as P
    from fission180 import parameters_core as core
    from fission180 import sketch_dimension_names as N

    doc, body, sk, pad = _block("HuntH")
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    doc.recompute()
    # a design saved before names were kept (none kept by the script): opened, its sketch
    # keeps the names it showed (d5, d6), the Extrude gets the next ones (d7, d8)
    doc = _reopened(doc)
    body, sk, pad = doc.getObject("Body"), doc.getObject("Base"), doc.getObject("Pad")

    def rows(name="Base"):
        return {r["label"]: r for r in P.model_parameters(doc) if r["object"] == name}

    def pad_row():
        return [r for r in P.model_parameters(doc) if r["object"] == "Pad"][0]

    def refused(fn):
        try:
            fn()
        except core.ParameterError as exc:
            return str(exc)
        return ""

    got = P.read(doc, "d6 / 3", "length")
    _print(
        got.freecad == "Base.Constraints[5] / 3" and abs(got.value - 10) < 1e-9,
        "H d6 / 3 is the height's constraint (%s = %s)" % (got.freecad, got.value),
    )
    _print(got.formula == "d6 / 3", "H ...shown as typed (%r)" % got.formula)
    _print(
        core.to_freecad("d6 * 2", P.user_names(doc)) == "Base.Constraints[5] * 2",
        "H to_freecad spells d6 too (%s)" % core.to_freecad("d6 * 2", P.user_names(doc)),
    )
    P.set_model(doc, pad_row(), "d6 / 3")
    doc.recompute()
    _print(
        abs(pad.Length.Value - 10) < 1e-9 and pad_row()["shown"] == "d6 / 3",
        "H the Extrude typed d6 / 3: 10 mm, listed as d6 / 3 (%s, %r)"
        % (pad.Length, pad_row()["shown"]),
    )
    P.add_user(doc, "Area_Side", "mm", "d6 * 2")
    doc.recompute()
    side = [r for r in P.user_parameters(doc) if r["name"] == "Area_Side"][0]
    _print(
        abs(side["value"] - 60) < 1e-9 and side["expression"] == "d6 * 2",
        "H a user parameter d6 * 2: 60 mm (%s)" % side,
    )
    sk.setDatum(5, App.Units.Quantity("36 mm"))
    doc.recompute()
    side = [r for r in P.user_parameters(doc) if r["name"] == "Area_Side"][0]
    _print(
        abs(pad.Length.Value - 12) < 1e-9 and abs(side["value"] - 72) < 1e-9,
        "H the height 36: the Extrude 12, Area_Side 72 (%s, %s)" % (pad.Length, side["value"]),
    )
    P.set_model(doc, rows()["d5"], "d6 + 4")
    doc.recompute()
    _print(
        abs(sk.Constraints[4].Value - 40) < 1e-9 and rows()["d5"]["shown"] == "d6 + 4 mm",
        "H the width typed d6 + 4 (same sketch): 40 (%s, %r)"
        % (sk.Constraints[4].Value, rows()["d5"]["shown"]),
    )
    said = refused(lambda: P.set_model(doc, rows()["d6"], "d6 * 2"))
    _print(
        "d6" in said and "itself" in said and abs(sk.Constraints[5].Value - 36) < 1e-9,
        "H d6 typed in its own formula: refused (%r)" % said,
    )
    said = P.refuse_dimension_delete(sk, [5])
    _print(
        said.startswith("d6 is used by: ")
        and "Area_Side" in said
        and "d5" not in said.split(":")[0]
        and any(w in said for w in ("Extrude", "Pad")),
        "H deleting d6 is refused with what uses it (%r)" % said,
    )
    _print(P.refuse_dimension_delete(sk, [0]) == "", "H a tie nothing names: no refusal")
    from fission180.ai import headless

    App.setActiveDocument(doc.Name)
    count = len(sk.Constraints)
    answer = headless.call(
        "sketch_delete", {"sketch": sk.Name, "curves": [1]}, headless.HeadlessHost()
    )
    _print(
        answer["is_error"] and "d6 is used by" in answer["text"] and len(sk.Constraints) == count,
        "H the AI deleting the line d6 is on: refused, nothing deleted (%s)" % answer["text"][:160],
    )
    P.set_model(doc, rows()["d5"], "40")
    doc.recompute()
    _print(P.refuse_dimension_delete(sk, [4]) == "", "H d5 used by nothing: deletable")
    N.keep(sk)
    doc.openTransaction("Delete")
    sk.delConstraint(0)  # (a tie before both dimensions)
    doc.commitTransaction()
    doc.recompute()
    N.keep(sk)
    _print(
        pad.ExpressionEngine == [("Length", "Base.Constraints[4] / 3")]
        and pad_row()["shown"] == "d6 / 3"
        and abs(pad.Length.Value - 12) < 1e-9,
        "H a constraint before d6 deleted: FreeCAD renumbered, still d6 / 3 (%s, %r)"
        % (pad.ExpressionEngine, pad_row()["shown"]),
    )
    doc.undo()
    doc.recompute()
    _print(
        pad.ExpressionEngine == [("Length", "Base.Constraints[5] / 3")],
        "H undo: back to its old place (%s)" % pad.ExpressionEngine,
    )
    sk.renameConstraint(4, "Width")
    doc.recompute()
    got = P.read(doc, "Width / 4", "length")
    _print(
        "Width" in rows()
        and got.freecad == "Base.Constraints[4] / 4"
        and got.formula == "Width / 4"
        and abs(got.value - 10) < 1e-9,
        "H a named dimension by its name: Width / 4 = 10 (%s, %r)" % (got.freecad, got.formula),
    )
    sk.renameConstraint(4, "")
    doc.recompute()

    other = body.newObject("Sketcher::SketchObject", "Other")
    other.AttachmentSupport = [(doc.getObject("XZ_Plane"), "")]
    other.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(20, 0, 0), V(20, 30, 0), V(0, 30, 0)]
    for k in range(4):
        other.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    other.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    other.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 20.0))
    other.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    if N.PROP in other.PropertiesList:
        other.removeProperty(N.PROP)
    doc.recompute()
    doc = _reopened(doc)  # (Other as a sketch of an older design: its names d5, d6 too)
    body, sk, pad = doc.getObject("Body"), doc.getObject("Base"), doc.getObject("Pad")
    entries = {(e["sketch"], e["name"]): e for e in P.dimension_entries(doc) if e["sketch"]}
    mine, theirs = entries.get(("Base", "d6")), entries.get(("Other", "d6"))
    _print(
        mine is not None and theirs is not None and mine["ambiguous"] and theirs["ambiguous"],
        "H a second old sketch with its own d6: both shared (%s)" % sorted(entries),
    )
    if mine is None or theirs is None:
        App.closeDocument(doc.Name)
        return
    base_step, other_step = mine["where"][0], theirs["where"][0]
    labels = set(rows()) | set(rows("Other"))
    _print(
        {"d6 (%s)" % base_step, "d6 (%s)" % other_step} <= labels,
        "H Change Parameters lists d6 (%s) and d6 (%s) (%s)" % (base_step, other_step, labels),
    )
    said = refused(lambda: P.read(doc, "d6 + 1", "length"))
    _print(
        "d6 (%s) or d6 (%s)" % (base_step, other_step) in said,
        "H bare d6 refused with the choices (%r)" % said,
    )
    got = P.read(doc, "d6 (%s) + 1" % other_step, "length")
    _print(
        got.freecad == "Other.Constraints[5] + 1 mm" and abs(got.value - 31) < 1e-9,
        "H d6 (%s) + 1 taken: 31 (%s)" % (other_step, got.freecad),
    )
    got = P.read(doc, "d6(%s)*2" % base_step, "length")
    _print(abs(got.value - 72) < 1e-9, "H written without spaces too (%s)" % got.value)
    _print(
        pad_row()["shown"] == "d6 (%s) / 3" % base_step,
        "H the Extrude's formula shows which d6 now (%r)" % pad_row()["shown"],
    )

    new = body.newObject("Sketcher::SketchObject", "Fresh")
    new.AttachmentSupport = [(doc.getObject("YZ_Plane"), "")]
    new.MapMode = "FlatFace"
    doc.recompute()
    N.keep(new)  # (opened: a sketch with no dimension yet gets the design's numbers)
    new.addGeometry(Part.LineSegment(V(0, 0, 0), V(15, 0, 0)))
    new.addConstraint(Sketcher.Constraint("Distance", 0, 15.0))
    doc.recompute()
    N.keep(new)
    fresh = rows("Fresh")
    _print(
        list(fresh) == ["d9"],
        "H a new sketch's first dimension: d9, the design's next after the Extrude's d7, d8 "
        "(%s)" % list(fresh),
    )
    got = P.read(doc, "d9 * 2", "length")
    _print(abs(got.value - 30) < 1e-9, "H d9 * 2 = 30 (%s)" % got.freecad)

    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "h.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    pad = doc.getObject("Pad")
    side = [r for r in P.user_parameters(doc) if r["name"] == "Area_Side"][0]
    _print(
        pad_row()["shown"] == "d6 (%s) / 3" % base_step
        and abs(pad.Length.Value - 12) < 1e-9
        and side["expression"] == "d6 (%s) * 2" % base_step
        and abs(side["value"] - 72) < 1e-9,
        "H saved and opened: the formulas read the same, the values too (%r, %s, %r)"
        % (pad_row()["shown"], pad.Length, side["expression"]),
    )
    _print(list(rows("Fresh")) == ["d9"], "H ...and the new sketch's d9 (%s)" % list(rows("Fresh")))
    App.closeDocument(doc.Name)


# -- I --------------------------------------------------------------------------------------------
def check_step_names():
    from fission180 import model_names as M
    from fission180 import parameters as P
    from fission180 import parameters_core as core
    from fission180 import sketch_dimension_names as N

    doc, _body, sk, _pad = _block("HuntI")
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    doc.recompute()
    doc = _reopened(doc)
    body, sk, pad = doc.getObject("Body"), doc.getObject("Base"), doc.getObject("Pad")

    def rows():
        return [r for r in P.model_parameters(doc)]

    def named(obj, path):
        found = [r for r in rows() if r["object"] == obj and r["path"] == path]
        return found[0] if found else {}

    listed = [(r["owner"], r["parameter"], r["name"]) for r in rows()]
    _print(
        listed
        == [
            ("Base", "Horizontal Dimension", "d5"),
            ("Base", "Vertical Dimension", "d6"),
            ("Pad", "Distance", "d7"),
            ("Pad", "Taper", "d8"),
        ],
        "I an older design opened: sketch d5, d6, the Extrude d7, d8 (%s)" % listed,
    )
    _print(
        M.stored(pad) == {"Length": "d7", "TaperAngle": "d8"},
        "I ...kept with the Extrude as it opened (%s)" % M.stored(pad),
    )
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (pad, ["Edge1"])
    fillet.Radius = 2
    doc.recompute()
    M.keep_all(doc)  # (as after the step that made it)
    _print(named("Fillet", "Radius").get("name") == "d9", "I a new Fillet's radius: d9")
    got = P.read(doc, "d9 * 2", "length")
    _print(
        got.freecad == "Fillet.Radius * 2"
        and abs(got.value - 4) < 1e-9
        and got.formula == "d9 * 2",
        "I d9 * 2 is the fillet's radius twice (%s = %s, %r)"
        % (got.freecad, got.value, got.formula),
    )
    P.add_user(doc, "Twice", "mm", "d7 * 2")
    doc.recompute()

    def user(name):
        return [r for r in P.user_parameters(doc) if r["name"] == name][0]

    _print(
        user("Twice")["expression"] == "d7 * 2" and abs(user("Twice")["value"] - 20) < 1e-9,
        "I a user parameter d7 * 2: 20 (%s)" % user("Twice"),
    )
    got = P.read(doc, "Pad.Length + 1", "length")
    _print(
        abs(got.value - 11) < 1e-9 and got.formula == "d7 + 1 mm",
        "I Pad.Length typed the old way: 11, shown d7 + 1 mm (%r)" % got.formula,
    )
    P.rename_model(doc, named("Pad", "Length"), "Depth")
    _print(
        named("Pad", "Length").get("name") == "Depth"
        and user("Twice")["expression"] == "Depth * 2",
        "I the Extrude's d7 renamed Depth: Twice reads Depth * 2 (%r)"
        % user("Twice")["expression"],
    )
    height = [r for r in rows() if r["object"] == "Base" and r["name"] == "d6"][0]
    P.rename_model(doc, height, "Height")
    P.set_model(doc, named("Pad", "Length"), "Height / 3")
    doc.recompute()
    _print(
        named("Pad", "Length")["shown"] == "Height / 3" and abs(pad.Length.Value - 10) < 1e-9,
        "I the sketch's d6 renamed Height: the Extrude typed Height / 3 = 10 (%r)"
        % named("Pad", "Length")["shown"],
    )
    for bad, why in (
        ("Depth", "another model parameter"),
        ("Twice", "user parameter"),
        ("mm", "unit"),
        ("h", "unit"),
        ("2x", "not a valid name"),
    ):
        said = ""
        try:
            P.rename_model(doc, named("Fillet", "Radius"), bad)
        except core.ParameterError as exc:
            said = str(exc)
        _print(why in said, "I renaming to %s refused: %r" % (bad, said))
    _print(named("Fillet", "Radius")["name"] == "d9", "I ...the radius is still d9")
    for what, fn in (
        ("a new user parameter d9", lambda: P.add_user(doc, "d9", "mm", "1")),
        ("Twice renamed Depth", lambda: P.rename_user(doc, "Twice", "Depth")),
    ):
        said = ""
        try:
            fn()
        except core.ParameterError as exc:
            said = str(exc)
        _print(
            "name of a model parameter" in said,
            "I %s: refused, a model parameter has the name (%r)" % (what, said),
        )
    doc = _reopened(doc)
    body, sk, pad = doc.getObject("Body"), doc.getObject("Base"), doc.getObject("Pad")
    _print(
        named("Pad", "Length").get("name") == "Depth"
        and named("Pad", "Length")["shown"] == "Height / 3"
        and user("Twice")["expression"] == "Depth * 2"
        and abs(pad.Length.Value - 10) < 1e-9,
        "I saved and opened: Depth, Height / 3, Depth * 2 (%r)" % user("Twice")["expression"],
    )

    # a step that takes away a dimension a formula uses (Trim, Break, a curve deleted...)
    uses = P.dimension_uses(sk)
    _print(
        sorted(uses) == ["Height"] and "Extrude" in " ".join(uses["Height"]["who"]),
        "I what formulas use of the sketch: Height, by the Extrude (%s)" % uses,
    )
    doc.openTransaction("Delete curve")
    sk.delGeometry(1)  # (the right side: FreeCAD keeps its height on the curves left)
    doc.commitTransaction()
    said = P.taken_away(sk, uses)
    carried = P.carry_names(sk, uses)
    _print(
        said == "" and carried == 1 and "Height" in N.names(sk).values(),
        "I the side Height is on deleted: FreeCAD kept the height, so it is fine and keeps "
        "its name (%r, %s)" % (said, N.names(sk)),
    )
    doc.undo()
    doc.recompute()
    width = [i for i, c in enumerate(sk.Constraints) if c.Type == "DistanceX"][0]
    P.set_model(doc, named("Pad", "Length"), "")  # (the Extrude a plain 10 again)
    holder = P.container(doc)
    P.set_user(doc, "Twice", "Height * 1")
    sk.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, -40.0))  # (a third one)
    doc.recompute()
    N.keep(sk)
    uses = P.dimension_uses(sk)
    value = holder.Twice.Value
    doc.openTransaction("Delete")
    sk.delConstraint(width)  # (a dimension before Height, nothing uses it)
    doc.commitTransaction()
    doc.recompute()
    _print(
        P.taken_away(sk, uses) == "" and abs(holder.Twice.Value - value) < 1e-9,
        "I a dimension nothing uses deleted: fine, Twice still %s" % holder.Twice,
    )
    doc.undo()
    doc.recompute()
    uses = P.dimension_uses(sk)
    index = [i for i, n in N.names(sk).items() if n == "Height"][0]
    doc.openTransaction("Delete")
    sk.delConstraint(index)
    doc.commitTransaction()
    doc.recompute()
    said = P.taken_away(sk, uses)
    _print(
        said.startswith("Height is used by: the parameter Twice"),
        "I Height itself taken away (FreeCAD pointed Twice at the next dimension: %s): "
        "refused (%r)" % (holder.Twice, said),
    )
    doc.undo()
    doc.recompute()

    circle = doc.addObject("Sketcher::SketchObject", "Round")
    circle.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10))
    circle.addConstraint(Sketcher.Constraint("Radius", 0, 10.0))
    circle.addGeometry(Part.LineSegment(V(-20, 0, 0), V(20, 0, 0)))
    doc.recompute()
    N.keep(circle)
    radius = N.names(circle)[0]
    P.set_user(doc, "Twice", "%s * 2" % radius)
    doc.recompute()
    uses = P.dimension_uses(circle)
    doc.openTransaction("Trim")
    circle.trim(0, V(0, 10, 0))
    doc.commitTransaction()
    doc.recompute()
    _print(
        P.taken_away(circle, uses) == "" and abs(holder.Twice.Value - 20) < 1e-9,
        "I a Trim that keeps the radius (the circle made an arc): fine (%s)" % holder.Twice,
    )
    uses = P.dimension_uses(circle)
    doc.openTransaction("Delete curve")
    circle.delGeometry(0)  # (the arc: its radius goes with it)
    doc.commitTransaction()
    said = P.taken_away(circle, uses)
    _print(
        said == "%s is used by: the parameter Twice. Change those first." % radius,
        "I the arc deleted with its radius: refused in Delete's words (%r)" % said,
    )
    doc.undo()
    doc.recompute()

    from fission180.ai import headless

    App.setActiveDocument(doc.Name)
    P.set_user(doc, "Twice", "Height * 1")
    sk.addGeometry(Part.LineSegment(V(30, 15, 0), V(50, 15, 0)))  # (across the right side)
    doc.recompute()
    answer = headless.call(
        "sketch_modify",
        {"sketch": sk.Name, "kind": "break", "points": [[40, 5]]},
        headless.HeadlessHost(),
    )
    _print(
        not answer["is_error"]
        and "Height" in N.names(sk).values()
        and abs(holder.Twice.Value - 30) < 1e-9,
        "I the AI's Break of the side Height is on: FreeCAD keeps the height on the pieces, "
        "it keeps its name, Twice 30 (%s; %s)" % (answer["text"][:80], N.names(sk)),
    )
    doc.undo()
    doc.recompute()
    App.setActiveDocument(doc.Name)
    P.set_user(doc, "Twice", "%s * 2" % radius)
    doc.recompute()
    answer = headless.call(
        "sketch_delete", {"sketch": circle.Name, "curves": [0]}, headless.HeadlessHost()
    )
    _print(
        answer["is_error"] and "%s is used by" % radius in answer["text"],
        "I the AI deleting the arc with the radius Twice uses: refused (%s)" % answer["text"][:120],
    )
    answer = headless.call("list_parameters", {}, headless.HeadlessHost())
    _print(
        '"name":"Depth"' in answer["text"] and '"name":"d9"' in answer["text"],
        "I the AI's list_parameters gives the names (Depth, d9)",
    )

    numbers = N.counter(doc)
    doc.removeObject("Fillet")
    doc.recompute()
    _print(N.counter(doc) >= 9 > numbers, "I the Fillet deleted: d9 is not given again")
    more = body.newObject("PartDesign::Fillet", "Fillet2")
    more.Base = (pad, ["Edge2"])
    more.Radius = 1
    doc.recompute()
    M.keep_all(doc)
    _print(
        named("Fillet2", "Radius").get("name") == "d12",
        "I ...a new Fillet gets d12 (d10: the third dimension, d11: the circle's radius), "
        "not d9 (%s)" % named("Fillet2", "Radius").get("name"),
    )
    App.closeDocument(doc.Name)


def main():
    for check in (
        check_constructions,
        check_parameter_units,
        check_measure,
        check_starred_dimension,
        check_construction_users,
        check_round_faces,
        check_dimension_names,
        check_dimension_formulas,
        check_step_names,
    ):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("hunt check done %d" % _checks["n"], flush=True)
