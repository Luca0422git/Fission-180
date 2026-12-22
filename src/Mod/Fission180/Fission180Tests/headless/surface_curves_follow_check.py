# SPDX-License-Identifier: LGPL-2.1-or-later
"""Curves a sketch makes from the part (Project to Surface, Isoparametric Curve) stay on the part
when it moves or is changed, in real FreeCAD without a window. Run by
Fission180Tests/unit/test_surface_curves_follow_freecad.py. Prints "follow OK|BAD <what>" per check and
"follow done <n>" at the end.

A plate x 0..40, y 0..40, z 0..10 in a component "Comp"; a sketch in the design's root, 30 up,
with a line from (10, 10) to (30, 10).

1 The component stands at (0, 0, 5): the curve is on its top where it is seen (z 15).
2 The component is moved to (0, 0, 8), then turned: the curves stay, as in Fusion (a projection is
  worked out where the parts stood at the sketch: sketch_places.py).
3 The plate made 16 high: z 21 (5 + 16), still where it stood.
4 The plate's outline gets a corner cut off (its faces get other numbers): still on the top.
5 A curve of the part projected (an edge of the plate), the component moved.
6 Isoparametric curves of the plate's top: the same moves and changes.
7 Saved and opened, then changed: still follows.
8 Included curves: the same all along; picked again after the move: where the part is now.
9 A sketch in the component itself: its curves move with it, and are the same for the part.
10 Along Vector along a picked line, which is turned later; a corner gives no direction.
11 Intersection Curve (sketch_intersection.py): with a face, with a line of another sketch; everything it
   is made from changed; what cannot be; one curve deleted; saved and opened.
12 A 3D line held on the plate by a constraint: the same rule.
"""

import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def check(what, ok, detail=""):
    _count[0] += 1
    print("follow %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail))


def outline(sk, points):
    sk.deleteAllGeometry()
    for k, p in enumerate(points):
        sk.addGeometry(Part.LineSegment(V(*p), V(*points[(k + 1) % len(points)])))


def top_face(shape, z):
    return "Face%d" % [
        n for n, f in enumerate(shape.Faces, 1)
        if abs(f.BoundBox.ZMin - z) < 1e-6 and abs(f.BoundBox.ZMax - z) < 1e-6
    ][0]


def heights(obj):
    """(lowest, highest) of its curves as seen in the design."""
    from fission180 import sketch_surface_curves as ssc

    boxes = [p.BoundBox for p in ssc.curves(obj)]
    return (round(min(b.ZMin for b in boxes), 5), round(max(b.ZMax for b in boxes), 5)) if boxes else None


def at(obj, z):
    got = heights(obj)
    return got is not None and abs(got[0] - z) < 1e-4 and abs(got[1] - z) < 1e-4


def design():
    from fission180 import components, extrude

    doc = App.newDocument("Follow")
    comp = components.new_component(doc, "Comp")
    comp.Placement.Base = V(0, 0, 5)
    body = components.new_body_in(doc, comp)
    base = doc.addObject("Sketcher::SketchObject", "Base")
    body.addObject(base)
    outline(base, [(0, 0), (40, 0), (40, 40), (0, 40)])
    doc.recompute()
    plate = extrude.make(body, [(base, "")], {"distance": 10})
    above = doc.addObject("Sketcher::SketchObject", "Above")
    above.Placement.Base = V(0, 0, 30)
    above.addGeometry(Part.LineSegment(V(10, 10), V(30, 10)))
    doc.recompute()
    return doc, comp, body, base, plate, above


def main():
    import traceback

    try:
        _main()
    except Exception:
        check("a step ended early", False, traceback.format_exc().replace("\n", " / "))
    print("follow done %d" % _count[0])


def _main():
    from fission180 import extrude, sketch_include3d, sketch_project, surface_iso

    doc, comp, body, base, plate, above = design()
    top = top_face(plate.Shape, 10)
    closest = sketch_project.make(above, [(plate, [top])], [(above, ["Edge1"])])
    along = sketch_project.make(
        above, [(plate, [top])], [(above, ["Edge1"])], sketch_project.TYPES[1], V(0, 0, -1)
    )
    edge = "Edge%d" % [
        n for n, e in enumerate(plate.Shape.Edges, 1)
        if e.BoundBox.ZMin > 9.9 and e.BoundBox.YMax < 0.1
    ][0]
    from_part = sketch_project.make(above, [(plate, [top])], [(plate, [edge])])
    iso = surface_iso.make(above, (plate, top), "U", "Distributed", 0.0, 3)
    sketch_include3d.include(above, plate, edge)
    included = sketch_include3d.curves_of(above)
    made = [
        ("Closest Point", closest), ("Along Vector", along), ("an edge of the part", from_part),
        ("Isoparametric", iso), ("Included", included),
    ]

    def all_at(step, z):
        for what, obj in made:
            check("%s: %s" % (step, what), at(obj, z), (heights(obj), obj.State))

    all_at("1 a component 5 up", 15)
    comp.Placement.Base = V(0, 0, 8)
    doc.recompute()
    all_at("2 moved to 8", 15)
    comp.Placement = App.Placement(V(0, 0, 8), App.Rotation(V(1, 0, 0), 180))
    doc.recompute()
    all_at("2 upside down", 15)
    comp.Placement = App.Placement(V(0, 0, 8), App.Rotation())
    doc.recompute()
    plate = extrude.update(plate, extrude.read(plate)[0], dict(extrude.read(plate)[1], distance=16))
    doc.recompute()
    all_at("3 made 16 high", 21)
    outline(base, [(0, 0), (30, 0), (40, 10), (40, 40), (5, 40), (0, 35)])
    doc.recompute()
    all_at("4 corners cut off", 21)
    path = os.path.join(tempfile.mkdtemp(), "follow.FCStd")
    names = [(what, obj.Name) for what, obj in made]
    comp_name, plate_name = comp.Name, plate.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    made = [(what, doc.getObject(name)) for what, name in names]
    doc.getObject(comp_name).Placement.Base = V(0, 0, 0)
    plate = doc.getObject(plate_name)
    extrude.update(plate, extrude.read(plate)[0], dict(extrude.read(plate)[1], distance=12))
    doc.recompute()
    all_at("7 saved, opened, moved, made 12 high", 17)
    above = doc.getObject("Above")
    included = sketch_include3d.curves_of(above)
    linked, sub = [(o, s) for _k, o, s in sketch_include3d.links(included)][0]
    sketch_include3d.include(above, linked, sub)
    check("8 picked again: where it is now", at(included, 12), heights(included))

    inner = doc.addObject("Sketcher::SketchObject", "Inner")
    doc.getObject(comp_name).addObject(inner)
    inner.Placement.Base = V(0, 0, 30)
    inner.addGeometry(Part.LineSegment(V(10, 10), V(30, 10)))
    doc.recompute()
    plate = doc.getObject(plate_name)
    top = top_face(plate.Shape, 12)
    mine = [
        ("Closest Point", sketch_project.make(inner, [(plate, [top])], [(inner, ["Edge1"])])),
        ("Along Vector", sketch_project.make(
            inner, [(plate, [top])], [(inner, ["Edge1"])], sketch_project.TYPES[1], V(0, 0, -1))),
        ("Isoparametric", surface_iso.make(inner, (plate, top), "U", "Distributed", 0.0, 3)),
    ]
    doc.getObject(comp_name).Placement = App.Placement(V(0, 0, 40), App.Rotation(V(1, 0, 0), 180))
    doc.recompute()
    for step in ("moved", "and computed again"):
        for what, obj in mine:
            check("9 %s: %s" % (step, what), at(obj, 28), (heights(obj), obj.State))
            obj.touch()
        doc.recompute()
    App.closeDocument(doc.Name)
    directions()
    crossing()
    held_in_3d()


def held_in_3d():
    """12 A 3D line's end held on the plate's top."""
    from fission180 import extrude, sketch3d, sketch3d_constrain as con
    from fission180.sketch3d_solve_core import Constraint

    doc, comp, _body, _base, plate, above = design()
    line, _n = sketch3d.add_line(above, (0, 0, 0), (12, 12, -8))
    ref = con.reference(line, plate, top_face(plate.Shape, 10))
    con.add(line, Constraint("coincident", ["p1", ref]))
    high = lambda: sketch3d.resolved_points(line, above)[1][2] + 30
    check("12 on the top", abs(high() - 15) < 1e-6, high())
    comp.Placement = App.Placement(V(0, 0, 9), App.Rotation(V(1, 0, 0), 30))
    line.touch()
    doc.recompute()
    check("12 the component moved: as it was", abs(high() - 15) < 1e-6, high())
    extrude.update(plate, extrude.read(plate)[0], dict(extrude.read(plate)[1], distance=16))
    doc.recompute()
    check("12 the plate made higher", abs(high() - 21) < 1e-6, high())
    App.closeDocument(doc.Name)


def ends(obj):
    from fission180 import sketch_surface_curves as ssc

    points = [v.Point for p in ssc.curves(obj) for v in p.Vertexes]
    return sorted((round(p.x, 5) + 0.0, round(p.y, 5) + 0.0, round(p.z, 5) + 0.0) for p in points)


def directions():
    """10 Along Vector along a picked slanted line, a face, in a component that is turned."""
    from fission180 import sketch_project

    doc, comp, _body, _base, plate, above = design()
    top = top_face(plate.Shape, 10)
    way = doc.addObject("Sketcher::SketchObject", "Way")  # on XZ: 1 along x for 1 down
    way.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    way.addGeometry(Part.LineSegment(V(0, 0), V(5, 5)))
    doc.recompute()
    slant = sketch_project.make(
        above, [(plate, [top])], [(above, ["Edge1"])], sketch_project.TYPES[1], along=(way, "Edge1")
    )
    # 30 down to 15: x 10..30 becomes -5..15, cut at the plate's edge x 0
    check("10 along a slanted line", ends(slant) == [(0, 10, 15), (15, 10, 15)], ends(slant))
    way.moveGeometry(0, 2, V(0, 9))
    doc.recompute()
    check("10 the line turned upright", ends(slant) == [(10, 10, 15), (30, 10, 15)], ends(slant))
    try:
        sketch_project.make(
            above, [(plate, [top])], [(above, ["Edge1"])], sketch_project.TYPES[1],
            along=(plate, "Vertex1"),
        )
        check("10 a corner gives no direction", False)
    except ValueError as exc:
        check("10 a corner gives no direction", "straight edge" in str(exc), exc)
    App.closeDocument(doc.Name)


def crossing():
    """11 Intersection Curve."""
    from math import pi

    from fission180 import extrude, sketch_intersection, sketch_companions, sketch_surface_curves as ssc

    doc, comp, _body, _base, plate, above = design()
    length = lambda o: sum(e.Length for e in o.Shape.Edges)
    top = top_face(plate.Shape, 10)
    front = doc.addObject("Sketcher::SketchObject", "Front")  # on XZ
    front.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    front.addGeometry(Part.LineSegment(V(0, 20), V(40, 20)))
    flat = doc.addObject("Sketcher::SketchObject", "Flat")
    flat.addGeometry(Part.Circle(V(20, 20), V(0, 0, 1), 8))
    doc.recompute()
    above = doc.addObject("Sketcher::SketchObject", "Over")
    above.Placement.Base = V(0, 0, 30)
    above.addGeometry(Part.LineSegment(V(10, 10), V(30, 10)))
    above.addGeometry(Part.Circle(V(20, 20), V(0, 0, 1), 5))
    doc.recompute()
    on_face = sketch_intersection.make(above, [(above, "Edge2")], [(plate, top)])
    check("11 a circle on the plate's top", at(on_face, 15) and abs(length(on_face) - 10 * pi) < 1e-5,
          (heights(on_face), length(on_face)))
    check("11 it belongs to the sketch", sketch_companions.owner(on_face) is above)
    both = sketch_intersection.make(above, [(above, "Edge2")], [(front, "Edge1")])
    check("11 a circle and a line of another sketch", at(both, 20) and abs(length(both) - 10 * pi) < 1e-5,
          (heights(both), length(both)))
    comp.Placement.Base = V(0, 0, 9)
    plate = extrude.update(plate, extrude.read(plate)[0], dict(extrude.read(plate)[1], distance=16))
    front.moveGeometry(0, 2, V(40, 60))  # 1 up for 1 along: the circle becomes an ellipse
    doc.recompute()
    check("11 the plate made higher (moving it changes nothing)", at(on_face, 21), heights(on_face))
    low, high = heights(both)
    check("11 the line made slanted", abs(low - 35) < 1e-3 and abs(high - 45) < 1e-3, (low, high))
    for what, curves, targets, words in (
        ("both of one sketch", [(above, "Edge1")], [(above, "Edge2")], "both curves are in"),
        ("nothing there", [(front, "Edge1")], [(plate, top_face(plate.Shape, 0))], "do not cross"),
    ):
        before = len(doc.Objects)
        try:
            sketch_intersection.make(above, curves, targets)
            check("11 refused: " + what, False)
        except ValueError as exc:
            check("11 refused: " + what, words in str(exc) and len(doc.Objects) == before, exc)
    try:
        sketch_intersection.make(above, [(above, "Edge2")], [(flat, "Edge1")])
        check("11 refused: parallel planes", False)
    except ValueError as exc:
        check("11 refused: parallel planes", "face the same way" in str(exc), exc)
    tilted = doc.addObject("Part::DatumPlane", "Tilted")
    tilted.Placement = App.Placement(V(20, 0, 40), App.Rotation(V(0, 1, 0), 45))
    doc.recompute()
    on_plane = sketch_intersection.make(above, [(above, "Edge2")], [(tilted, "Plane")])
    low, high = heights(on_plane)
    check("11 a circle on a tilted plane", abs(low - 35) < 1e-3 and abs(high - 45) < 1e-3, (low, high))
    tilted.Placement.Base = V(20, 0, 50)
    doc.recompute()
    check("11 the plane moved up", abs(heights(on_plane)[0] - 45) < 1e-3, (heights(on_plane), on_plane.State))
    two = sketch_intersection.make(above, [(above, "Edge1"), (above, "Edge2")], [(front, "Edge1")])
    ssc.remove(above, two, [0])
    check("11 one of two deleted", len(two.Shape.Edges) == 1 and two.isValid(), len(two.Shape.Edges))
    path = os.path.join(tempfile.mkdtemp(), "cross.FCStd")
    names = both.Name, two.Name, front.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    both, two, front = (doc.getObject(n) for n in names)
    front.moveGeometry(0, 2, V(40, 20))
    doc.recompute()
    check("11 saved, opened, changed", at(both, 20) and at(two, 20) and len(two.Shape.Edges) == 1,
          (heights(both), heights(two)))
    App.closeDocument(doc.Name)
