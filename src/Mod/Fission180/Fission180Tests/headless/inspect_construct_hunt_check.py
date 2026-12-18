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
   redo; a new one gets the next number, never a deleted one's; a named dimension keeps its
   name; an old sketch (no names kept) shows the names it showed before; save and reopen;
   the explanation of a dimension that cannot be 0 uses the kept name.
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
    _print(N.keep(sk), "G names kept")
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
        labels() == [("d6", 30.0), ("d7", -30.0)] or labels() == [("d6", 30.0), ("d7", 30.0)],
        "G a new dimension: d7, not the deleted d5 (%s)" % labels(),
    )
    step("Name", lambda: sk.renameConstraint(4, "Height"))
    _print(
        [n for n, _v in labels()] == ["Height", "d7"],
        "G a named one keeps its name (%s)" % labels(),
    )
    path = os.path.join(tempfile.mkdtemp(prefix="f180-hunt-"), "g.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    sk = doc.getObject("Base")
    _print(
        [n for n, _v in labels()] == ["Height", "d7"],
        "G saved and opened: the same (%s)" % labels(),
    )
    step("Delete", lambda: sk.delConstraint(4))
    _print([n for n, _v in labels()] == ["d7"], "G the named one deleted: d7 stays (%s)" % labels())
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
    ):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("hunt check done %d" % _checks["n"], flush=True)
