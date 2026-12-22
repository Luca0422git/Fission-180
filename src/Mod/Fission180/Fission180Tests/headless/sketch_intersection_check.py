# SPDX-License-Identifier: LGPL-2.1-or-later
"""Intersection Curve (sketch_intersection.py) in real FreeCAD without a window. Run by
Fission180Tests/unit/test_sketch_intersection_freecad.py. Prints "intersection OK|BAD <what>" per
check and "intersection done <n>" at the end.

1 A line z = x / 2 seen from the front (XZ) and a line y = x seen from the top (XY), x 0 to 20:
  the straight line (0, 0, 0) to (20, 20, 10), 30 long (20, 20, 10 in a 2 : 2 : 1 box).
2 Two half circles, radius 10, front and top: z = sqrt(100 - x2) and y = +-sqrt(100 - x2) meet in
  y = z, x2 + z2 = 100: half an ellipse with half axes 10 and 10 sqrt 2 in the plane y = z.
3 A level line 5 above the axis of a cylinder r 10 along Y, and the cylinder's round face: two
  lines along it, 30 long, at x = +-sqrt(100 - 25) = +-8.660254.
4 It follows both sketches; one curve deleted stays deleted; Break Link; save and reopen; undo.
5 Refusals in words: one sketch for both, two sketches that face the same way, curves that
  never meet (nothing is left behind).
6 In a moved and turned component the curve is where the two walls meet in space.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("intersection %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True)
    return ok


def sketch(doc, name, plane, curves, holder=None):
    sk = (holder or doc).addObject("Sketcher::SketchObject", name) if holder is None else None
    if sk is None:
        sk = holder.newObject("Sketcher::SketchObject", name)
    turn = {
        "XY": App.Rotation(),
        "XZ": App.Rotation(V(1, 0, 0), 90),  # its x is X, its y is Z, it faces -Y
        "YZ": App.Rotation(V(1, 1, 1), 120),
    }[plane]
    sk.Placement = App.Placement(V(), turn)
    for c in curves:
        sk.addGeometry(c, False)
    return sk


def line(x0, y0, x1, y1):
    return Part.LineSegment(V(x0, y0, 0), V(x1, y1, 0))


def half(r):
    return Part.ArcOfCircle(Part.Circle(V(), V(0, 0, 1), r), 0, math.pi)


def two_lines(name="Isect"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    front = sketch(doc, "Front", "XZ", [line(0, 0, 20, 10)])
    top = sketch(doc, "Top", "XY", [line(0, 0, 20, 20)])
    out = sketch(doc, "Out", "XY", [])
    doc.recompute()
    return doc, front, top, out


def ends(edge):
    return sorted(tuple(round(c, 6) for c in v.Point) for v in edge.Vertexes)


def section_1():
    from fission180 import sketch_intersection as I

    doc, front, top, out = two_lines()
    doc.openTransaction("Intersection Curve")
    obj = I.make(out, [(front, "Edge1")], [(top, "Edge1")])
    doc.commitTransaction()
    edges = obj.Shape.Edges
    _print(len(edges) == 1, "1 one curve", len(edges))
    _print(abs(edges[0].Length - 30) < 1e-6, "1 30 long", edges[0].Length)
    _print(
        ends(edges[0]) == [(0, 0, 0), (20, 20, 10)],
        "1 from the origin to (20, 20, 10)",
        ends(edges[0]),
    )
    _print(obj.Fission180Sketch is out, "1 it belongs to the open sketch")
    return doc, front, top, out, obj


def section_2():
    from fission180 import sketch_intersection as I

    doc = App.newDocument("Isect2")
    front = sketch(doc, "Front", "XZ", [half(10)])
    top = sketch(doc, "Top", "XY", [half(10)])
    out = sketch(doc, "Out", "XY", [])
    doc.recompute()
    obj = I.make(out, [(front, "Edge1")], [(top, "Edge1")])
    a, b = 10.0, 10.0 * math.sqrt(2)
    h = ((a - b) / (a + b)) ** 2
    whole = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))  # (Ramanujan)
    length = sum(e.Length for e in obj.Shape.Edges)
    _print(abs(length - whole / 2) < 1e-2, "2 half the ellipse's length", (length, whole / 2))
    worst = 0.0
    for e in obj.Shape.Edges:
        for p in e.discretize(40):
            worst = max(worst, abs(p.y - p.z), abs(p.x**2 + p.z**2 - 100) / 20)
    _print(worst < 1e-3, "2 every point on both", worst)
    App.closeDocument(doc.Name)


def section_3():
    from fission180 import sketch_intersection as I

    doc = App.newDocument("Isect3")
    tube = doc.addObject("Part::Cylinder", "Tube")
    tube.Radius, tube.Height = 10, 30
    tube.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), -90))  # along +Y
    front = sketch(doc, "Front", "XZ", [line(-20, 5, 20, 5)])
    out = sketch(doc, "Out", "XY", [])
    doc.recompute()
    face = [
        "Face%d" % (i + 1)
        for i, f in enumerate(tube.Shape.Faces)
        if f.Surface.TypeId == "Part::GeomCylinder"
    ][0]
    obj = I.make(out, [(front, "Edge1")], [(tube, face)])
    edges = obj.Shape.Edges
    _print(len(edges) == 2, "3 two curves on the cylinder", len(edges))
    _print(all(abs(e.Length - 30) < 1e-6 for e in edges), "3 30 long", [e.Length for e in edges])
    xs = sorted(e.CenterOfMass.x for e in edges)
    _print(
        abs(xs[0] + math.sqrt(75)) < 1e-6 and abs(xs[-1] - math.sqrt(75)) < 1e-6, "3 at +-8.66", xs
    )
    tube.Radius = 13  # sqrt(169 - 25) = 12
    doc.recompute()
    xs = sorted(e.CenterOfMass.x for e in obj.Shape.Edges)
    _print(len(xs) == 2 and abs(xs[-1] - 12) < 1e-6, "3 it follows the face: at 12", xs)
    from fission180 import sketch_surface_curves as sc

    _print(sc.is_surface_curves(obj), "3 taken one curve at a time")
    sc.remove(out, obj, [0])
    tube.Radius = 13.5
    doc.recompute()
    _print(len(obj.Shape.Edges) == 1, "3 a deleted curve stays out", len(obj.Shape.Edges))
    App.closeDocument(doc.Name)


def section_4(doc, front, top, out, obj):
    import Sketcher

    from fission180 import sketch_intersection as I
    from fission180 import sketch3d

    name = obj.Name
    doc.undo()
    _print(doc.getObject(name) is None, "4 one undo step")
    doc.redo()
    obj = doc.getObject(name)
    front.addConstraint(Sketcher.Constraint("Coincident", -1, 1, 0, 1))
    front.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 20.0))
    i = front.addConstraint(Sketcher.Constraint("DistanceY", 0, 1, 0, 2, 10.0))
    front.setDatum(i, App.Units.Quantity("20 mm"))
    doc.recompute()
    _print(
        ends(obj.Shape.Edges[0])[-1] == (20, 20, 20),
        "4 it follows the first sketch",
        ends(obj.Shape.Edges[0]),
    )
    path = os.path.join(tempfile.mkdtemp(), "isect.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    obj, top, out, front = [doc.getObject(n) for n in (name, "Top", "Out", "Front")]
    _print(I.is_intersection(obj), "4 saved and opened: the same feature")
    top.moveGeometry(0, 2, V(20, 40, 0), False)
    doc.recompute()
    _print(
        ends(obj.Shape.Edges[0])[-1] == (20, 40, 20),
        "4 and follows the second sketch",
        ends(obj.Shape.Edges[0]),
    )
    # Edit: the same object, other picks
    top.addGeometry(line(0, 5, 20, 5), False)
    doc.recompute()
    again = I.make(out, [(front, "Edge1")], [(top, "Edge2")], obj)
    _print(
        again is obj and ends(obj.Shape.Edges[0]) == [(0, 5, 0), (20, 5, 20)],
        "4 edited",
        ends(obj.Shape.Edges[0]),
    )
    from fission180 import sketch_surface_curves as sc

    made = sc.break_links(out, obj, [0])
    _print(
        made == 1 and sketch3d.curves_of(out) is not None,
        "4 Break Link: the sketch's own curve",
        made,
    )
    _print(doc.getObject(name) is None, "4 the last curve gone: the object goes")
    App.closeDocument(doc.Name)


def section_5():
    from fission180 import sketch_intersection as I

    doc, front, top, out = two_lines("Isect5")
    level = sketch(doc, "Level", "XY", [line(0, 3, 9, 3)])
    far = sketch(doc, "Far", "XZ", [line(100, 0, 120, 5)])
    doc.recompute()
    count = len(doc.Objects)
    for what, words, first, second in (
        ("one sketch for both", "another sketch", [(top, "Edge1")], [(top, "Edge1")]),
        ("sketches that face the same way", "same way", [(top, "Edge1")], [(level, "Edge1")]),
        ("curves that never meet", "do not cross", [(far, "Edge1")], [(top, "Edge1")]),
        ("nothing picked", "first", [], [(top, "Edge1")]),
    ):
        try:
            I.make(out, first, second)
            _print(False, "5 " + what, "not refused")
        except I.IntersectionError as exc:
            _print(words in str(exc), "5 " + what, str(exc))
    _print(len(doc.Objects) == count, "5 nothing left behind", len(doc.Objects) - count)
    App.closeDocument(doc.Name)


def section_6():
    from fission180 import sketch_intersection as I

    doc = App.newDocument("Isect6")
    part = doc.addObject("App::Part", "Part")
    front = sketch(doc, "Front", "XZ", [line(0, 0, 20, 10)])
    top = sketch(doc, "Top", "XY", [line(0, 0, 20, 20)])
    out = sketch(doc, "Out", "XY", [])
    for o in (front, top, out):
        part.addObject(o)
    part.Placement = App.Placement(V(7, -3, 5), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    obj = I.make(out, [(front, "Edge1")], [(top, "Edge1")])
    inside = ends(obj.Shape.Edges[0])
    _print(inside == [(0, 0, 0), (20, 20, 10)], "6 right in its component", inside)
    _print(obj.getParentGeoFeatureGroup() is part, "6 it is in the sketch's component")
    App.closeDocument(doc.Name)


def main():
    try:
        section_4(*section_1())
    except Exception as exc:
        import traceback

        _print(False, "sections 1, 4", "%s %s" % (exc, traceback.format_exc()))
    for section in (section_2, section_3, section_5, section_6):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("intersection done %d" % _count[0], flush=True)
