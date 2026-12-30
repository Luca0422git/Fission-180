# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude > To Object on a point (fission180/extrude_to_point.py), in real FreeCAD without a
window. Run by Fission180Tests/unit/test_extrude_point_freecad.py. Prints "point OK|BAD <what>" per
check and "point done <n>" at the end. Volumes are area x height, worked out by hand.

1 A new body's square 10 x 10 up to the end of a 3D line 25 high; the line's height made 40:
  the extrude follows; the point dragged below the profile: it goes down.
2 Up to a corner of another part (a box made taller), and of a slanted one: level with it.
3 Join and Cut in the same body up to one of its own corners; an earlier step changes it.
4 With a taper (Fission 180's own feature) and with an Offset.
5 Edited: read() gives the point back, changed to a face and back to a point: one helper.
6 Two Sides, one side to a point below.
7 Saved and opened: still follows. The point gone: it says so.
8 The extruded part stands higher, or turned over, in the design: level with the corner all the same.
"""

import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def check(what, ok, detail=""):
    _count[0] += 1
    print("point %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail))


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def square(doc, body, x, y, side=10.0, z=0.0):
    sk = doc.addObject("Sketcher::SketchObject", "Square")
    body.addObject(sk)
    sk.Placement.Base = V(0, 0, z)
    p = [V(x, y), V(x + side, y), V(x + side, y + side), V(x, y + side)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(p[k], p[(k + 1) % 4]))
    doc.recompute()
    return sk


def corner(obj, *at):
    """The name of the vertex of `obj` at a point (its own coordinates)."""
    return "Vertex%d" % [
        n for n, v in enumerate(obj.Shape.Vertexes, 1) if (v.Point - V(*at)).Length < 1e-6
    ][0]


def changed(feature, new):
    """The extrude edited (options `new`); the feature it is now."""
    from fission180 import extrude

    profiles, options = extrude.read(feature)
    return extrude.update(feature, profiles, dict(options, **new))


def main():
    import traceback

    try:
        _main()
    except Exception:
        check("a step ended early", False, traceback.format_exc().replace("\n", " / "))
    print("point done %d" % _count[0])


def _main():
    from fission180 import extrude, extrude_to_point, sketch3d, sketch3d_constrain as con
    from fission180.sketch3d_solve_core import Constraint

    doc = App.newDocument("Point")
    guide = doc.addObject("Sketcher::SketchObject", "Guide")
    doc.recompute()
    line, _n = sketch3d.add_line(guide, (3, 3, 0), (9, -4, 25))
    con.add(line, Constraint("distance", ["p1", "XY", "+"]))
    body = doc.addObject("PartDesign::Body", "One")
    sk = square(doc, body, 50, 0)
    to = {"extent": "to_object", "extent_object": (line, corner(line, 9, -4, 25))}
    one = extrude.make(body, [(sk, "")], to)
    doc.recompute()
    check("1 up to the 3D line's end", near(body.Shape.Volume, 2500), body.Shape.Volume)
    con.set_value(line, 0, "40")
    doc.recompute()
    check("1 it follows", near(body.Shape.Volume, 4000) and one.isValid(), body.Shape.Volume)
    con.remove(line, [0])
    sketch3d.move_point(line, 1, (9, -4, -12))
    doc.recompute()
    low = body.Shape.BoundBox
    check("1 below: down to it", near(body.Shape.Volume, 1200) and near(low.ZMin, -12), (low, one.State))
    sketch3d.move_point(line, 1, (9, -4, 40))
    doc.recompute()
    check("1 and up again", near(body.Shape.BoundBox.ZMax, 40), body.Shape.BoundBox)

    box = doc.addObject("Part::Box", "Block")
    box.Placement.Base = V(100, 0, 0)
    doc.recompute()
    two = doc.addObject("PartDesign::Body", "Two")
    sk2 = square(doc, two, 80, 0)
    top = corner(box, 110, 10, 10)
    extrude.make(two, [(sk2, "")], {"extent": "to_object", "extent_object": (box, top)})
    doc.recompute()
    check("2 a corner of another part", near(two.Shape.Volume, 1000), two.Shape.Volume)
    box.Height = 17
    doc.recompute()
    check("2 made taller", near(two.Shape.Volume, 1700), two.Shape.Volume)
    box.Placement.Base = V(100, 0, 5)
    doc.recompute()
    check("2 moved up", near(two.Shape.Volume, 2200), two.Shape.Volume)

    three = doc.addObject("PartDesign::Body", "Three")
    base = extrude.make(three, [(square(doc, three, 0, 50), "")], {"distance": 8})
    doc.recompute()
    own = corner(base, 10, 60, 8)
    joined = extrude.make(
        three,
        [(square(doc, three, 10, 50), "")],
        {"extent": "to_object", "extent_object": (base, own), "operation": "join"},
    )
    doc.recompute()
    check("3 joined up to its own corner", near(three.Shape.Volume, 1600), three.Shape.Volume)
    hole = extrude.make(
        three,
        [(square(doc, three, 12, 52, 4), "")],
        {"extent": "to_object", "extent_object": (base, own), "operation": "cut"},
    )
    doc.recompute()
    check("3 cut up to it", near(three.Shape.Volume, 1600 - 128), three.Shape.Volume)
    base = changed(base, {"distance": 11})
    doc.recompute()
    check("3 the first step taller: all follow", near(three.Shape.Volume, 2200 - 176) and
          joined.isValid() and hole.isValid(), three.Shape.Volume)

    four = doc.addObject("PartDesign::Body", "Four")
    up = {"extent": "to_object", "extent_object": (line, corner(line, 9, -4, 40))}
    leaning = extrude.make(four, [(square(doc, four, 0, 100, 100), "")], dict(up, taper=-10))
    doc.recompute()
    import math

    top = 100 - 2 * 40 * math.tan(math.radians(10))
    want = 40 / 3.0 * (100 ** 2 + 100 * top + top ** 2)
    check("4 with a taper", near(four.Shape.Volume, want, 1e-4), (four.Shape.Volume, want))
    sketch3d.move_point(line, 1, (9, -4, 30))
    doc.recompute()
    top = 100 - 2 * 30 * math.tan(math.radians(10))
    want = 30 / 3.0 * (100 ** 2 + 100 * top + top ** 2)
    check("4 it follows", near(four.Shape.Volume, want, 1e-4) and leaning.isValid(), four.Shape.Volume)
    five = doc.addObject("PartDesign::Body", "Five")
    past = extrude.make(five, [(square(doc, five, 0, 250), "")], dict(up, object_offset=3))
    doc.recompute()
    check("4 3 past it", near(five.Shape.Volume, 3300), five.Shape.Volume)

    options = extrude.read(past)[1]
    check("5 read back", options["extent_object"][0] is line, options["extent_object"])
    past = changed(past, {"extent_object": (box, "Face6"), "object_offset": 0})
    doc.recompute()
    check("5 a face instead", near(five.Shape.Volume, 2200), five.Shape.Volume)
    past = changed(past, dict(up))
    doc.recompute()
    helpers = [o for o in five.Group if extrude_to_point.is_level(o)]
    refs = [o for o in five.Group if getattr(o, extrude.ROLE, "") == "ExtrudeRef"]
    check("5 a point again, one helper", near(five.Shape.Volume, 3000) and helpers == refs and
          len(refs) == 1, (five.Shape.Volume, [o.Name for o in refs]))

    six = doc.addObject("PartDesign::Body", "Six")
    extrude.make(six, [(square(doc, six, 0, 300, z=12), "")], {
        "direction": "two_sides", "distance": 5, "extent2": "to_object",
        "extent_object2": (line, corner(line, 3, 3, 0))})
    doc.recompute()
    check("6 side two down to a point", near(six.Shape.Volume, 1700), six.Shape.Volume)

    name = os.path.join(tempfile.mkdtemp(), "point.FCStd")
    doc.saveAs(name)
    App.closeDocument(doc.Name)
    doc = App.openDocument(name)
    line = [o for o in doc.Objects if o.Label == "3D Curves"][0]
    sketch3d.move_point(line, 1, (9, -4, 21))
    doc.recompute()
    body = doc.getObject("One")
    check("7 opened again, it follows", near(body.Shape.Volume, 2100), body.Shape.Volume)
    sketch3d.remove_curves(line, [("line", 0)], keep_empty=True)
    doc.recompute()
    check("7 the point gone: it says so", not body.Tip.isValid() or any(
        not o.isValid() for o in body.Group), [o.State for o in body.Group])
    App.closeDocument(doc.Name)
    _other_heights()


def _other_heights():
    from fission180 import extrude

    for name, place in (
        ("5 higher", App.Placement(V(40, 0, 5), App.Rotation())),
        ("7 lower", App.Placement(V(40, 0, -7), App.Rotation())),
        ("turned over, 70 up", App.Placement(V(40, 0, 70), App.Rotation(V(1, 0, 0), 180))),
    ):
        doc = App.newDocument("Point")
        box = doc.addObject("Part::Box", "Block")
        box.Height = 30
        body = doc.addObject("PartDesign::Body", "Eight")
        body.Placement = place
        sketch = square(doc, body, 0, 0)
        end = {"extent": "to_object", "extent_object": (box, corner(box, 10, 10, 30))}
        extrude.make(body, [(sketch, "")], end)
        doc.recompute()
        found = body.Shape.copy()
        height = abs(30 - place.Base.z)
        check("8 %s: up to the corner" % name, near(found.Volume, 100 * height), (found.Volume, 100 * height))
        App.closeDocument(doc.Name)
