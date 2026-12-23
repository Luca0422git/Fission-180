# SPDX-License-Identifier: LGPL-2.1-or-later
"""Constraints, dimensions, fillets and spline handles of 3D sketch curves, in real FreeCAD
without a window. Run by Fission180Tests/unit/test_sketch3d_constrain_freecad.py. Prints
"sketch3d OK|BAD <what>" per check and "sketch3d done <n>" at the end.

1 A pipe path from the origin: up 20, along X 15, along Y 10, held by Parallel to the axes and
  three lengths. The first length made 30, then driven by a parameter: the rest goes along.
2 A dimension that says a size again is driven; a constraint said already or impossible is
  refused, names what is in the way and leaves nothing behind.
3 A fillet of 4 at the first corner: the arc touches both lines 4 from the corner, the
  corner stays as a point (the lengths are measured to it), its radius drives.
4 A sweep of a circle of radius 1 along it: volume pi times the path's length; it follows
  when a length changes. So does a sweep with Orientation
  Parallel along a slanted 3D line (Fusion's way to extrude in a direction).
5 Deleting a curve: the constraints on it go, the others keep their curves.
6 A point on a slanted face, a line's end on a cylinder and a line parallel to an edge of
  the part: they follow when the part changes.
7 A spline with a tangent handle: it runs straight up where the handle does; the handle
  goes with its point; taken away, the spline is as before.
8 Impossible later (a parameter): the 3D curves say why, and are right again after.
9 A flat line and a 3D line rounded: the flat one becomes a 3D line.
10 Saved and opened: everything there and still driven.
11 In a component that is moved and turned.
12 A design without 3D constraints gets no new property.
14 Symmetry about a plane, and a spline as round as the arc it joins (curvature measured on
  the finished edges), also after the arc's radius changes.
13 The AI tool sketch_in_space: a path drawn, held, rounded and dimensioned in one call and one undo
  step, swept (path by the sketch's id and by a point in space), a value changed, a
  constraint on a face of the part, refusals that change nothing, and get_sketch's listing.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def check(what, ok, detail=""):
    _count[0] += 1
    print("sketch3d %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail))


def near(p, q, tol=1e-6):
    return all(abs(getattr(a, "Value", a) - b) <= tol for a, b in zip(p, q))


def C(kind, *refs):
    from fission180.sketch3d_solve_core import Constraint

    return Constraint(kind, refs)


def pts(sketch):
    from fission180 import sketch3d

    return sketch3d.resolved_points(sketch3d.curves_of(sketch), sketch)


def refused(work, *args):
    try:
        work(*args)
    except ValueError as exc:
        return str(exc)
    return ""


def path(doc, name="Sketch", holder=None):
    """The pipe path of 1: (sketch, 3D curves)."""
    from fission180 import sketch3d, sketch3d_constrain as con

    sketch = doc.addObject("Sketcher::SketchObject", name)
    if holder is not None:
        holder.addObject(sketch)
    doc.recompute()
    sketch3d.add_line(sketch, (0, 0, 0), (0, 0, 20), sketch3d.ORIGIN_TIE)
    sketch3d.add_line(sketch, (0, 0, 20), (15, 0, 20))
    obj, _n = sketch3d.add_line(sketch, (15, 0, 20), (15, 10, 20))
    for k, axis in enumerate("ZXY"):
        con.add(obj, C("parallel", "l%d" % k, axis))
    for k in range(3):
        con.add(obj, C("length", "p%d" % k, "p%d" % (k + 1)))
    return sketch, obj


def one_to_five(doc):
    from fission180 import parameters, sketch3d, sketch3d_constrain as con

    sketch, obj = path(doc)
    check("1 lengths at the size drawn", near((obj.Length1, obj.Length2, obj.Length3), (20, 15, 10)))
    check("1 fully constrained", con.freedom(obj) == 0, con.freedom(obj))
    con.set_value(obj, 3, "30")
    want = [(0, 0, 0), (0, 0, 30), (15, 0, 30), (15, 10, 30)]
    check("1 a length typed: the rest goes along", all(map(near, pts(sketch), want)), pts(sketch))
    parameters.add_user(doc, "Rise", "mm", "12")
    con.set_value(obj, 3, "Rise * 2")
    check("1 a formula", near(pts(sketch)[3], (15, 10, 24)), pts(sketch))
    parameters.set_user(doc, "Rise", "20")
    doc.recompute()
    check("1 the parameter drives it", near(pts(sketch)[3], (15, 10, 40)), pts(sketch))
    rows = [r["label"] for r in parameters.model_parameters(doc) if r["object"] == obj.Name]
    check("1 Change Parameters lists them", rows == ["Length1", "Length2", "Length3"], rows)
    check("1 the box shows the formula", con.value_text(obj, 3) == "Rise * 2", con.value_text(obj, 3))

    n, note = con.add(obj, C("distance", "p0", "p3", "Z", "+"))
    cons = con.constraints(obj)
    check("2 a size set already is driven", cons[n].driven and "Length1" in note, (note, cons))
    check("2 it shows 40 mm", "40" in con.describe(obj, cons[n]), con.describe(obj, cons[n]))
    said = refused(con.set_value, obj, n, "5")
    check("2 a driven one takes no value", "driven" in said, said)
    before = (con.texts(obj), pts(sketch), list(obj.PropertiesList))
    said = refused(con.add, obj, C("parallel", "l0", "l1"))
    check("2 an impossible one is refused, naming why", "Parallel" in said and "axis" in said, said)
    said = refused(con.add, obj, C("perpendicular", "l0", "l1"))
    check("2 one said already is refused", "already" in said, said)
    check("2 nothing is left behind", before == (con.texts(obj), pts(sketch), list(obj.PropertiesList)))
    con.remove(obj, [n])
    said = refused(con.set_value, obj, 3, "0")
    check("2 no length of 0", "more than 0" in said, said)

    con.set_value(obj, 3, "20")
    arc = con.fillet(obj, 1, 4.0)
    p = pts(sketch)
    edges = obj.Shape.Edges
    total = 20 - 4 + 15 - 4 + 10 + 2 * math.pi
    check("3 four curves", len(edges) == 4 and arc == 0, len(edges))
    check("3 their length", abs(sum(e.Length for e in edges) - total) < 1e-6)
    a, m, b = (p[i] for i in map(int, obj.Arcs[0].split(",")))
    check("3 it touches 4 from the corner", near(a, (0, 0, 16)) and near(b, (4, 0, 20)), (a, b))
    check("3 the corner stays", any(near(q, (0, 0, 20)) for q in p) and len(obj.LonePoints) == 1)
    check("3 no way left to move", con.freedom(obj) == 0, con.freedom(obj))
    number = [n for n, c in enumerate(con.constraints(obj)) if c.kind == "radius"][0]
    con.set_value(obj, number, "6")
    a, m, b = (pts(sketch)[i] for i in map(int, obj.Arcs[0].split(",")))
    check("3 its radius drives", near(a, (0, 0, 14)) and near(b, (6, 0, 20)), (a, b))
    said = refused(con.set_value, obj, number, "16")  # (longer than the 15 line)
    check("3 too big a radius is refused, with the limit", "less than 15" in said, said)
    obj.Radius1 = 6
    doc.recompute()
    con.set_value(obj, 3, "50")
    a = pts(sketch)[int(obj.Arcs[0].split(",")[0])]
    check("3 the fillet goes with its corner", near(a, (0, 0, 44)), a)

    from fission180 import sweep

    body = doc.addObject("PartDesign::Body", "Body")
    profile = doc.addObject("Sketcher::SketchObject", "Profile")
    body.addObject(profile)
    profile.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.0))
    doc.recompute()
    feature = _swept(sweep, body, profile, obj)
    length = 50 - 6 + 15 - 6 + 10 + 3 * math.pi
    volume = body.Shape.Volume
    # (the sharp corner is mitred: the volume of a mitred round pipe is area x length)
    check("4 the sweep", abs(volume - math.pi * length) < 1e-3 * volume, (volume, math.pi * length))
    con.set_value(obj, 3, "35")
    doc.recompute()
    volume = body.Shape.Volume
    check(
        "4 it follows a length",
        abs(volume - math.pi * (length - 15)) < 1e-3 * volume and feature.isValid(),
        (volume, math.pi * (length - 15)),
    )

    _lean(doc)
    last = pts(sketch)
    doc.openTransaction("x")
    sketch3d.remove_curves(obj, [("line", 1)])
    doc.commitTransaction()
    left = [c.text() for c in con.constraints(obj)]
    check("5 its constraints went", len(obj.Shape.Edges) == 3 and "parallel|l1,Y" in left, left)
    check("5 the others stay", near(pts(sketch)[0], last[0]) and "Length3" in obj.PropertiesList)
    check("5 what named it is gone", "Length2" not in obj.PropertiesList or any(
        "Length2" in t for t in left), left)
    check("5 the fillet's corner stays on the other line", len(obj.LonePoints) == 1)
    doc.openTransaction("y")
    sketch3d.remove_curves(obj, [("line", 0), ("arc", 0)])
    doc.commitTransaction()
    check("5 it goes with the last of its lines", not list(obj.LonePoints), list(obj.LonePoints))
    check("5 one line and its two points are left", len(obj.Points) == 2, list(obj.Points))
    doc.undo()
    doc.undo()
    doc.recompute()
    check("5 undone", len(obj.Shape.Edges) == 4 and len(con.texts(obj)) > len(left))


def _lean(doc):
    """Fusion's Extrude always goes square to its profile; a sweep along the 3D line with
    Orientation Parallel is the extrude in its direction. Its volume is area x height."""
    from fission180 import sketch3d, sketch3d_constrain as con, sweep

    guide = doc.addObject("Sketcher::SketchObject", "Slant")
    doc.recompute()
    line, _n = sketch3d.add_line(guide, (100, 0, 0), (112, 0, 25))
    con.add(line, C("fix", "p0"))
    con.add(line, C("distance", "p1", "XY", "+"))
    body = doc.addObject("PartDesign::Body", "Leaning")
    sk = doc.addObject("Sketcher::SketchObject", "LeaningCircle")
    body.addObject(sk)
    sk.addGeometry(Part.Circle(V(100, 0, 0), V(0, 0, 1), 3.0))
    doc.recompute()
    sweep.make([(sk, "")], [(line, "Edge1")], {"orientation": "parallel"})
    for value in (25, 40):
        if value != 25:
            con.set_value(line, 1, str(value))
        doc.recompute()
        v, want = body.Shape.Volume, math.pi * 9 * value
        check("4 leaning, %d high" % value, abs(v - want) < 1e-3 * want, (v, want))


def _swept(sweep, body, profile, obj):
    refs = [(obj, "Edge%d" % (i + 1)) for i in range(len(obj.Shape.Edges))]
    feature = sweep.make([(profile, "")], refs, {})
    body.Document.recompute()
    return feature


def six(doc):
    from fission180 import sketch3d, sketch3d_constrain as con

    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 30, 20, 10
    tube = doc.addObject("Part::Cylinder", "Tube")
    tube.Radius, tube.Height = 5, 40
    tube.Placement.Base = V(60, 0, 0)
    doc.recompute()
    sketch = doc.addObject("Sketcher::SketchObject", "S6")
    doc.recompute()
    obj, _n = sketch3d.add_line(sketch, (5, 5, 14), (50, 1, 21))
    top = [n for n, f in enumerate(box.Shape.Faces, 1) if f.normalAt(0, 0).z > 0.9][0]
    wall = [n for n, f in enumerate(tube.Shape.Faces, 1) if "Cylinder" in str(f.Surface)][0]
    con.add(obj, C("coincident", "p0", con.reference(obj, box, "Face%d" % top)))
    con.add(obj, C("coincident", "p1", con.reference(obj, tube, "Face%d" % wall)))
    p = pts(sketch)
    check("6 on the flat face", abs(p[0][2] - 10) < 1e-6 and near(p[0][:2], (5, 5)), p)
    check("6 on the round face", abs(math.hypot(p[1][0] - 60, p[1][1]) - 5) < 1e-6, p)
    box.Height, tube.Radius = 18, 8
    doc.recompute()
    p = pts(sketch)
    check(
        "6 they follow the part",
        abs(p[0][2] - 18) < 1e-6 and abs(math.hypot(p[1][0] - 60, p[1][1]) - 8) < 1e-6,
        p,
    )
    sketch3d.add_line(sketch, (0, 0, 40), (3, 9, 44))
    edge = [n for n, e in enumerate(box.Shape.Edges, 1) if abs(e.tangentAt(0).y) > 0.9][0]
    con.add(obj, C("parallel", "l1", con.reference(obj, box, "Edge%d" % edge)))
    p = pts(sketch)
    check("6 parallel to an edge", near(p[2][::2], p[3][::2]) and abs(p[3][1]) > 5, p)
    box.Placement.Rotation = App.Rotation(V(0, 0, 1), 90)
    doc.recompute()
    p = pts(sketch)
    check("6 it turns with the edge", near(p[2][1:], p[3][1:]) and abs(p[3][0] - p[2][0]) > 5, p)
    from fission180 import sketch3d as s3

    s3.remove_curves(obj, [("line", 1)])
    check("6 a reference no one names goes", len(con.references(obj)) == 2, con.references(obj))
    user = doc.addObject("Part::Feature", "User")
    said = refused(con.reference, obj, user, "Face1")
    check("6 what is not there is refused", bool(said), said)


def seven(doc):
    from fission180 import sketch3d, sketch3d_constrain as con

    sketch = doc.addObject("Sketcher::SketchObject", "S7")
    doc.recompute()
    obj, _n = sketch3d.add_spline(sketch, [(0, 0, 0), (10, 0, 5), (20, 8, 0)])
    plain = obj.Shape.Edges[0].Length
    number = con.add_handle(obj, 0, 1)
    check("7 the shape hardly changes", abs(obj.Shape.Edges[0].Length - plain) < 0.05 * plain)
    con.add(obj, C("parallel", "h%d" % number, "Z"))
    edge = obj.Shape.Edges[0]
    u = edge.Curve.parameter(V(10, 0, 5))
    d = edge.tangentAt(u)
    check("7 straight up at the handle", abs(abs(d.z) - 1) < 1e-6, d)
    end = pts(sketch)[3]
    sketch3d.move_point(obj, 1, (12, 0, 9))
    check("7 the handle goes along", near(core_sub(pts(sketch)[3], end), (2, 0, 4)), pts(sketch))
    sketch3d.move_point(obj, 3, (12, 0, 30))
    check("7 longer: the curve follows it further", obj.Shape.Edges[0].Length > plain + 2)
    con.remove_handle(obj, 0)
    check(
        "7 taken away",
        len(obj.Points) == 3 and not con.texts(obj) and len(obj.Shape.Edges) == 1,
        (list(obj.Points), con.texts(obj)),
    )
    sketch3d.move_point(obj, 1, (10, 0, 5))
    check("7 as before", abs(obj.Shape.Edges[0].Length - plain) < 1e-6)


def core_sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def eight(doc):
    from fission180 import parameters, sketch3d, sketch3d_constrain as con

    sketch = doc.addObject("Sketcher::SketchObject", "S8")
    doc.recompute()
    sketch3d.add_line(sketch, (0, 0, 0), (0, 0, 10), sketch3d.ORIGIN_TIE)
    sketch3d.add_line(sketch, (0, 0, 10), (8, 0, 10))
    obj = sketch3d.curves_of(sketch)
    con.add(obj, C("fix", "p2"))
    for k in range(2):
        con.add(obj, C("length", "p%d" % k, "p%d" % (k + 1)))
    parameters.add_user(doc, "Reach", "mm", "10")
    con.set_value(obj, 1, "Reach")
    shape = obj.Shape.Length
    parameters.set_user(doc, "Reach", "1")  # 1 + 8 does not reach 12.8 away
    doc.recompute()
    check("8 it says so", not obj.isValid() and obj.Proxy.failed is not None, obj.State)
    check("8 the curves stay as they were", abs(obj.Shape.Length - shape) < 1e-9)
    parameters.set_user(doc, "Reach", "9")
    doc.recompute()
    check("8 right again", obj.isValid() and abs(obj.Shape.Edges[0].Length - 9) < 1e-6)
    row = [r for r in parameters.model_parameters(doc) if r["object"] == obj.Name][1]
    said = parameters.change_checked(
        doc, obj, row["path"], lambda: parameters.set_model(doc, row, "1"), "Length2 = 1 mm"
    )
    check("8 Change Parameters refuses and puts back", said and obj.isValid(), said)
    check("8 the value is back", abs(obj.Length2.Value - 8) < 1e-9, obj.Length2)


def nine(doc):
    import Sketcher

    from fission180 import sketch3d, sketch3d_constrain as con

    sketch = doc.addObject("Sketcher::SketchObject", "S9")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(30, 0, 0)))
    sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sketch.addConstraint(Sketcher.Constraint("Distance", 0, 30.0))
    doc.recompute()
    obj, _n = sketch3d.add_line(sketch, (30, 0, 0), (30, 0, 25), sketch3d.ref_of(sketch, 0, 2))
    line = con.take_flat_line(sketch, 0)
    check("9 the flat line is a 3D line", len(sketch.Geometry) == 0 and line == 1)
    check("9 its size and direction stay", near((obj.Length1,), (30,)) and con.freedom(obj) == 3)
    con.fillet(obj, 0, 5.0)
    check("9 rounded", len(obj.Shape.Edges) == 3, len(obj.Shape.Edges))
    con.set_value(obj, 1, "40")
    ends = [v.Point.x for v in obj.Shape.Vertexes]
    check("9 the length still drives", abs(max(ends) - 40) < 1e-6 and abs(min(ends)) < 1e-6, ends)


def ten(doc):
    from fission180 import sketch3d, sketch3d_constrain as con

    folder = tempfile.mkdtemp()
    name = os.path.join(folder, "three.FCStd")
    doc.saveAs(name)
    want = {s.Name: pts(s) for s in doc.Objects if sketch3d.curves_of(s) is not None}
    App.closeDocument(doc.Name)
    doc = App.openDocument(name)
    same = all(all(map(near, pts(doc.getObject(n)), p)) for n, p in want.items())
    check("10 every point where it was", len(want) >= 5 and same, want)
    sketch = doc.getObject("Sketch")
    obj = sketch3d.curves_of(sketch)
    con.set_value(obj, 3, "25")
    doc.recompute()
    check("10 still driven", obj.isValid() and any(near(p, (15, 10, 25)) for p in pts(sketch)))
    box = doc.getObject("Box")
    box.Height = 13
    doc.recompute()
    check("10 still on its face", abs(pts(doc.getObject("S6"))[0][2] - 13) < 1e-6)
    App.closeDocument(doc.Name)


def eleven():
    from fission180 import sketch3d_constrain as con

    doc = App.newDocument("Eleven")
    part = doc.addObject("App::Part", "Comp")
    part.Placement = App.Placement(V(100, 50, 7), App.Rotation(V(1, 1, 0), 35))
    box = doc.addObject("Part::Box", "Box")
    part.addObject(box)
    doc.recompute()
    sketch, obj = path(doc, "Sketch", part)
    con.remove(obj, [3, 4, 5])
    con.remove(obj, [0, 1, 2])
    top = [n for n, f in enumerate(box.Shape.Faces, 1) if f.normalAt(0, 0).z > 0.9][0]
    con.add(obj, C("coincident", "p3", con.reference(obj, box, "Face%d" % top)))
    check("11 on the face in the component", abs(pts(sketch)[3][2] - 10) < 1e-6, pts(sketch))
    box.Height = 33
    part.Placement.Base = V(0, 0, 0)
    doc.recompute()
    check("11 follows it", abs(pts(sketch)[3][2] - 33) < 1e-6, pts(sketch))
    App.closeDocument(doc.Name)


def twelve():
    from fission180 import sketch3d

    doc = App.newDocument("Twelve")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    obj, _n = sketch3d.add_line(sketch, (0, 0, 0), (1, 2, 3))
    sketch3d.add_arc(sketch, (1, 2, 3), (5, 5, 5), (2, 9, 1))
    sketch3d.move_point(obj, 1, (4, 4, 4))
    new = {"Constraints3D", "References", "SplineHandles"} & set(obj.PropertiesList)
    check("12 no new property", not new, new)
    check("12 the arc keeps the point it was drawn through", near(tuple(obj.Points[2]), (5, 5, 5)))
    App.closeDocument(doc.Name)


def off_by(obj, sketch):
    """How far the points as they are kept are from meeting the constraints (mm). Kept off them,
    the next recompute has to find the way again, and where it ends hangs on the processor
    (2026-12-22: Curvature was wrong on ordinary PCs, right on the machines of the tests)."""
    from fission180 import sketch3d_constrain as con, sketch3d_solve_core as solver

    m = con.model(obj, sketch, con.current_raw(obj))
    return max(abs(x) for e in solver._all_equations(m) for x in e.f([m.points[i] for i in e.ids]))


def fourteen():
    from fission180 import sketch3d, sketch3d_constrain as con

    doc = App.newDocument("Fourteen")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    sketch3d.add_line(sketch, (2, 1, 0), (6, 3, 9))
    obj, _n = sketch3d.add_line(sketch, (-7, 2, 8), (-1, 0, 1))
    con.add(obj, C("symmetric", "l0", "l1", "YZ", "x"))
    p = pts(sketch)
    check("14 mirrored", near(p[2], (-6, 3, 9)) and near(p[3], (-2, 1, 0)), p)
    sketch3d.move_point(obj, 1, (8, 4, 12))
    check("14 it follows", near(pts(sketch)[2], (-8, 4, 12)), pts(sketch))
    sketch3d.add_arc(sketch, (-10, 40, 0), (-7.5, 40, 2.5 * 3 ** 0.5 - 1), (0, 40, 5))
    obj, _n = sketch3d.add_spline(sketch, [(0, 40, 5), (12, 43, 9), (25, 40, 0)])
    con.add(obj, C("radius", "a0"))
    con.add(obj, C("curvature", *con.bend_refs(obj, sketch, ["a0", "s0"])))
    for radius in (None, "14", "drag"):
        if radius == "14":
            n = [k for k, c in enumerate(con.constraints(obj)) if c.kind == "radius"][0]
            con.set_value(obj, n, radius)
        elif radius:
            now = con.current(obj)
            corner = min(range(len(now)), key=lambda i: (V(*now[i]) - V(-3.47, 40.1, 4.25)).Length)
            check("14 dragged", con.move(obj, {corner: (-1.0, 41.0, 3.0)}))
            check("14 a drag leaves it met", off_by(obj, sketch) < 1e-6, off_by(obj, sketch))
            obj.recompute()
        check("14 kept as solved (%s)" % radius, off_by(obj, sketch) < 1e-6, off_by(obj, sketch))
        edges = {o[0]: e for e, o in sketch3d.built(obj, sketch)}
        bend, arc = edges["spline"], edges["arc"]
        u = bend.FirstParameter
        at = bend.valueAt(u)
        k = bend.curvatureAt(u)
        check("14 as round as its arc", abs(k - 1 / arc.Curve.Radius) < 1e-6, (k, arc.Curve.Radius))
        way = bend.centerOfCurvatureAt(u) - at
        check("14 to the same side", (way - (arc.Curve.Center - at)).Length < 1e-4, way)
        off = bend.distToShape(Part.Vertex(V(12, 43, 9)))[0]
        # (a drag may take the free neighbour along a little: the curve bends as its arc does)
        check("14 its points stay", off < (0.5 if radius == "drag" else 1e-6), off)
    App.closeDocument(doc.Name)


def thirteen():
    from fission180 import sketch3d, sketch3d_constrain as con
    from fission180.ai import headless

    def rename_last(name):
        made = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
        headless.call("rename", {"target": made.Name, "name": name})

    headless.call("new_design", {"name": "AI3D"})
    doc = App.ActiveDocument
    doc.UndoMode = 1
    headless.call("create_sketch", {"plane": "XY", "geometry": [{"rect": [30, 0, 60, 20]}]})
    rename_last("Block outline")
    headless.call("extrude", {"profile": "Sketch1", "distance": 10})
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    headless.call("rename", {"target": body.Name, "name": "Block"})
    headless.call("create_curve_sketch", {"plane": "XY", "curves": [{"point": [0, 0]}]})
    rename_last("Pipe path")
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    steps = len(doc.UndoNames)
    answer = str(headless.call("sketch_in_space", {
        "sketch": sketch.Name,
        "curves": [{"line": [[0, 0, 0], [0, 0, 28], [21, 0, 28]]}],
        "constraints": [{"kind": "parallel", "items": ["l0", "Z"]},
                        {"kind": "parallel", "items": ["l1", "X"]}],
        "dimensions": [{"items": ["l0"], "value": 30}, {"items": ["l1"], "value": "10 * 2"}],
    }))
    obj = sketch3d.curves_of(sketch)
    check("13 drawn and held", obj is not None and near(pts(sketch)[2], (20, 0, 30)), answer)
    check("13 the answer names the edges", "l0: Edge1" in answer and "0 way(s)" in answer, answer)
    check("13 one undo step", len(doc.UndoNames) == steps + 1, doc.UndoNames[:3])
    answer = str(headless.call("sketch_in_space", {
        "sketch": sketch.Name, "fillets": [{"at": [0, 0, 30], "radius": 6}]}))
    length = 38 + 3 * math.pi
    check("13 rounded", abs(obj.Shape.Length - length) < 1e-6, answer)
    headless.call("create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 2]}]})
    rename_last("Pipe section")
    circle = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    for path in (sketch.Name, {"sketch": sketch.Name, "at": [0, 0, 10]}):
        answer = str(headless.call(
            "sweep", {"profile": circle.Name, "path": path, "operation": "new_body"}))
        volume = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1].Shape.Volume
        check("13 swept along %s" % (path,), abs(volume - math.pi * 4 * length) < 0.05, (volume, answer))
        headless.call("undo", {})
    headless.call("sketch_in_space", {"sketch": sketch.Name, "values": {"Length1": 40}})
    check("13 a value changed", abs(obj.Shape.Length - length - 10) < 1e-6, obj.Shape.Length)
    answer = str(headless.call("sketch_in_space", {
        "sketch": sketch.Name,
        "curves": [{"line": [[32, 3, 20], [44, 9, 25]]}],
        "constraints": [{"kind": "coincident", "items": ["p%d" % len(obj.Points), {
            "face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "of": body.Name}]}],
    }))
    check("13 a point on the part's face", any(near(p, (32, 3, 10)) for p in pts(sketch)), answer)
    before = (con.texts(obj), pts(sketch), len(doc.UndoNames))
    for args, word in (
        ({"dimensions": [{"items": ["l0"], "value": 12}]}, "Length1"),
        ({"constraints": [{"kind": "parallel", "items": ["l0", "l1"]}]}, "Parallel"),
        ({"values": {"Nope": 3}}, "Nope"),
        ({"move": [{"point": "p0", "to": [1, 1, 1]}], "delete": ["l9"]}, "l9"),
    ):
        try:
            answer = str(headless.call("sketch_in_space", dict(args, sketch=sketch.Name)))
        except Exception as exc:
            answer = str(exc)
        check("13 refused: %s" % word, word in answer and "Done" not in answer, answer)
    check("13 the refusals changed nothing", before == (
        con.texts(obj), pts(sketch), len(doc.UndoNames)), con.texts(obj))
    answer = str(headless.call("get_sketch", {"sketch": sketch.Name}))
    check("13 get_sketch lists them", "curves_3d" in answer and "Length1" in answer, answer[:600])
    App.closeDocument(doc.Name)


def main():
    import traceback

    doc = App.newDocument("Three")
    doc.UndoMode = 1
    steps = [lambda f=f: f(doc) for f in (one_to_five, six, seven, eight, nine, ten)]
    for step in steps + [eleven, twelve, thirteen, fourteen]:
        try:
            step()
        except Exception:
            check("a step ended early", False, traceback.format_exc().replace("\n", " / "))
    print("sketch3d done %d" % _count[0])
