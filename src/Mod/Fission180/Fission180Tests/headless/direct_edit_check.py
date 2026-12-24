# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct edits against solids worked out another way (the hunt of 2026-12-21), in real FreeCAD
without a window; run by Fission180Tests/unit/test_direct_edit_freecad.py.

  random   parts made of flat faces, cut out of a cube by random planes: a face pressed or
           pulled, some faces or all of them, a face turned onto a leaning plane, a face
           deleted. What must come out is the part cut out by the planes where they go. Before,
           about one in four of the pushes and one in three of the turns came out as another
           solid without a word (a chamfer filled in, a step left).
  named    what a person meets: chamfered boxes, with a hole or a boss; a pocket's floor pushed
           into a slot; a spline wall next to flat ones; tilted ends of rods and rounded boxes;
           a target curved the other way; holes, pockets and bosses moved; Split Face's kinds of tool;
           a plain solid that stands away from the origin.

Every result must have the volume and the number of faces it should have, be valid, and pass
OpenCASCADE's check for faces that cross. Prints "[Fission 180] direct edit OK|BAD <what>" per
check, and "... done <n>".
"""

import math
import random

import FreeCAD as App
import Part

from fission180 import delete, direct, move_face, replace_face, split_face
from fission180 import presspull_core as core

V = App.Vector
PI = math.pi
_count = [0]
AXES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def _print(ok, what):
    _count[0] += 1
    print("[Fission 180] direct edit %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def clean(shape):
    try:
        shape.check(True)
        return True
    except Exception:
        return False


def result(what, make, volume, faces=None):
    """make() gives a solid of this volume and number of faces; volume None: it is refused."""
    try:
        shape = make()
    except ValueError as exc:  # (every direct edit's refusal is one)
        return _print(volume is None, "%s: refused: %s" % (what, exc))
    except Exception as exc:
        return _print(False, "%s: %r" % (what, exc))
    if volume is None:
        return _print(False, "%s: not refused, %.4f mm3" % (what, shape.Volume))
    ok = (
        abs(shape.Volume - volume) < 1e-5 * max(1.0, volume)
        and (faces is None or len(shape.Faces) == faces)
        and shape.isValid()
        and clean(shape)
    )
    return _print(ok, "%s: %.4f mm3 (%.4f), %d faces (%s)" % (
        what, shape.Volume, volume, len(shape.Faces), faces))


def normal(face):
    return core.face_normal(face)


def face(shape, n, at=None):
    found = [
        f for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomPlane"
        and (normal(f) - V(*n).normalize()).Length < 1e-6
        and (at is None or f.distToShape(Part.Vertex(V(*at)))[0] < 1e-6)
    ]
    assert len(found) == 1, (n, at, len(found))
    return found[0]


def press(shape, faces, distance):
    notes = []
    out = core.press_pull(shape, faces, distance, report=notes)
    if notes:
        raise RuntimeError(notes[0])
    return out


def replaced(shape, faces, target):
    notes = []
    out = replace_face.replace(shape, faces, target, report=notes)
    if notes:
        raise RuntimeError(notes[0])
    return out


# -- parts cut out by planes ---------------------------------------------------------------------
def cut_out(planes, size=60.0):
    shape = Part.makeBox(2 * size, 2 * size, 2 * size, V(-size, -size, -size))
    for n, d in planes:
        box = Part.makeBox(6 * size, 6 * size, 4 * size, V(-3 * size, -3 * size, 0))
        box.Placement = App.Placement(n * d, App.Rotation(V(0, 0, 1), n))
        shape = shape.cut(box)
    return shape.removeSplitter()


def random_part(rng):
    """(solid, its planes)"""
    planes = [(V(*a), 10.0) for a in AXES]
    whole = rng.random() < 0.6  # whole numbers: many corners of four faces
    for _ in range(rng.choice([1, 3, 5, 8])):
        if whole:
            n = V(rng.randint(-1, 1), rng.randint(-1, 1), rng.randint(-1, 1))
            d = float(rng.choice([10, 11, 12, 13]))
        else:
            n = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
            d = rng.uniform(8, 12)
        if n.Length < 0.1:
            continue
        n = n * (1.0 / n.Length)
        if all((n - m).Length > 1e-6 for m, _d in planes):
            planes.append((n, d))
    solid = cut_out(planes)
    normals = [normal(f) for f in solid.Faces]
    return solid, [(n, d) for n, d in planes if any((n - m).Length < 1e-6 for m in normals)]


def with_normal(solid, n):
    return next(f for f in solid.Faces if (normal(f) - n).Length < 1e-6)


def random_presses(count):
    for seed in range(count):
        rng = random.Random(seed)
        solid, planes = random_part(rng)
        many = rng.choice([1, 1, 2, 3, len(planes)])
        picked = rng.sample(range(len(planes)), min(many, len(planes)))
        d = rng.choice([-1, 1]) * rng.choice([0.05, 0.3, 1, 3])
        there = [(n, e + (d if i in picked else 0.0)) for i, (n, e) in enumerate(planes)]
        wanted = cut_out(there)
        left = [normal(f) for f in wanted.Faces]
        if any(all((planes[i][0] - m).Length > 1e-6 for m in left) for i in picked):
            continue  # (a face vanishes on the way: refused, or the others go on)
        result(
            "part %d, %d of %d faces by %g" % (seed, len(picked), len(planes), d),
            lambda: press(solid, [with_normal(solid, planes[i][0]) for i in picked], d),
            wanted.Volume,
            len(wanted.Faces),
        )


def random_turns(count):
    for seed in range(count):
        rng = random.Random(1000 + seed)
        solid, planes = random_part(rng)
        i = rng.randrange(len(planes))
        n = planes[i][0]
        found = with_normal(solid, n)
        axis = V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
        turn = App.Rotation(axis, rng.choice([1, 5, 15, 30]))
        place = App.Placement(n * rng.choice([-2, -0.5, 0, 1]), turn, found.CenterOfMass)
        new = place.Rotation.multVec(n)
        level = new.dot(place.multVec(found.CenterOfMass))
        wanted = cut_out([(new, level) if j == i else p for j, p in enumerate(planes)])
        if all((normal(f) - new).Length > 1e-6 for f in wanted.Faces):
            continue
        result(
            "part %d, a face turned" % seed,
            lambda: move_face.move_faces(solid, [found], place),
            wanted.Volume,
            len(wanted.Faces),
        )


def random_deletes(count):
    for seed in range(count):
        rng = random.Random(2000 + seed)
        solid, planes = random_part(rng)
        i = rng.randrange(len(planes))
        wanted = cut_out([p for j, p in enumerate(planes) if j != i])
        far = max(abs(c) for v in wanted.Vertexes for c in v.Point)
        if far > 30:
            continue  # the others never meet, or far away
        result(
            "part %d, a face deleted" % seed,
            lambda: delete.heal(solid, [with_normal(solid, planes[i][0])]),
            wanted.Volume,
            len(wanted.Faces),
        )


# -- what a person meets -------------------------------------------------------------------------
def top_edges(shape, z):
    return [
        e for e in shape.Edges
        if type(e.Curve).__name__ == "Line" and all(abs(v.Z - z) < 1e-9 for v in e.Vertexes)
    ]


def chamfered(z):
    """The volume of a 40 x 40 x 18 box with a 45 degree top that ends at height z."""
    if z <= 18:
        return 1600.0 * z
    h = z - 18.0
    a, b = 40.0, 40.0 - 2 * h
    return 1600.0 * 18 + h / 3.0 * (a * a + b * b + a * b)


def presses():
    box = Part.makeBox(20, 20, 10)
    part = box.makeChamfer(2, top_edges(box, 10))
    slant = face(part, (1, 0, 1))
    planes = [((1, 0, 0), 20), ((-1, 0, 0), 0), ((0, 1, 0), 20), ((0, -1, 0), 0), ((0, 0, 1), 10),
              ((0, 0, -1), 0), ((-1, 0, 1), 8), ((0, 1, 1), 28), ((0, -1, 1), 8)]
    planes = [(V(*n).normalize(), d / V(*n).Length) for n, d in planes]
    at = 28 / math.sqrt(2)
    for d in (-5, -0.5, -0.1, 0.1, 0.5, 1.4):
        wanted = cut_out(planes + [(V(1, 0, 1).normalize(), at + d)])
        result("one of four chamfers by %g" % d, lambda: press(part, [slant], d),
               wanted.Volume, len(wanted.Faces))
    result("a chamfer pulled out past the sharp edge", lambda: press(part, [slant], 2), None)

    box = Part.makeBox(40, 40, 20)
    part = box.makeChamfer(2, top_edges(box, 20))
    holed = part.cut(Part.makeCylinder(3, 60, V(20, 20, -9)))
    boss = part.fuse(Part.makeCylinder(3, 30, V(20, 20, 0)))
    for d in (-17, -3, -1, 1, 5):
        result("chamfered box's top by %g" % d,
               lambda: press(part, [face(part, (0, 0, 1))], d), chamfered(20 + d))
        result("the same with a hole by %g" % d,
               lambda: press(holed, [face(holed, (0, 0, 1))], d),
               chamfered(20 + d) - 9 * PI * (20 + d))
        result("the same with a boss by %g" % d,
               lambda: press(boss, [face(boss, (0, 0, 1), (10, 10, 20))], d),
               chamfered(20 + d) + 9 * PI * (10 - d))

    slot = Part.makeBox(30, 10, 4, V(-1, 15, 2))
    part = box.cut(Part.makeBox(20, 20, 20, V(10, 10, 10))).cut(slot)
    for d in (-1, -5, -6, -9):
        wanted = box.cut(Part.makeBox(20, 20, 40, V(10, 10, 10 + d))).cut(slot)
        result("a pocket's floor by %g over a slot" % d,
               lambda: press(part, [face(part, (0, 0, 1), (20, 12, 10))], d), wanted.Volume)

    for d in (float("nan"), float("inf")):
        result("a box's top by %r" % d, lambda: press(box, [face(box, (0, 0, 1))], d), None)

    # a wavy wall between two flat ones, pulled out
    curve = Part.BSplineCurve()
    curve.interpolate([V(0, 0, 0), V(10, 5, 0), V(20, -3, 0), V(30, 0, 0)])
    lines = [Part.makeLine(V(*a), V(*b)) for a, b in
             (((30, 0, 0), (30, 30, 0)), ((30, 30, 0), (0, 30, 0)), ((0, 30, 0), (0, 0, 0)))]
    part = Part.Face(Part.Wire([curve.toShape()] + lines)).extrude(V(0, 0, 10))
    wall = next(f for f in part.Faces if f.Surface.TypeId != "Part::GeomPlane")
    out = press(part, [wall], 2)
    _print(len(out.Faces) == 6 and clean(out) and abs(out.Volume - 9510.335) < 0.05,
           "a spline wall by 2: %.3f mm3, %d faces" % (out.Volume, len(out.Faces)))

    # a cone standing on a wider cone: the healing took 137 mm3 away for 0.01 mm
    part = Part.makeCone(6, 4.653, 0.936, V(0, 0, 0)).fuse(Part.makeCone(4.653, 2, 7, V(0, 0, 0.936)))
    ring = next(f for f in part.Faces if type(f.Surface).__name__ == "Cone" and f.BoundBox.ZMax < 1)
    try:
        lost = part.Volume - core.press_pull(part, [ring], -0.01).Volume
    except core.PressPullError:
        lost = 0.0
    _print(lost < 2 * 0.01 * ring.Area, "a cone's foot by -0.01: %.4f mm3 less" % lost)


def plane(at, n):
    return Part.Plane(V(*at), V(*n).normalize()).toShape(-1, 1, -1, 1)


def targets():
    box = Part.makeBox(40, 40, 20)
    top = lambda shape, at: face(shape, (0, 0, 1), at)  # noqa: E731
    rounded = box.makeFillet(5, [e for e in box.Edges if e.BoundBox.ZLength > 19])
    rod = Part.makeCylinder(10, 20)
    holed = box.cut(Part.makeCylinder(4, 60, V(20, 20, -9)))
    for angle in (1, 10, 30):
        t = math.tan(math.radians(angle))
        result("a rounded box's top turned %d" % angle,
               lambda: replaced(rounded, [top(rounded, (20, 20, 20))], plane((20, 20, 25), (-t, 0, 1))),
               (1600 - 25 * (4 - PI)) * 25, 10)
        result("a rod's end turned %d" % angle,
               lambda: replaced(rod, [top(rod, (0, 0, 20))], plane((0, 0, 25), (-t, 0, 1))),
               2500 * PI, 3)
        result("a holed box's top turned %d" % angle,
               lambda: replaced(holed, [top(holed, (1, 1, 20))], plane((20, 20, 25), (-t, 0, 1))),
               (1600 - 16 * PI) * 25, 7)
    # a valley: the target cylinder is met twice, below and far above
    r = 50.0
    under = 40 * 75 - (20 * math.sqrt(r * r - 400) + r * r * math.asin(20 / r))
    valley = Part.makeCylinder(r, 200, V(20, -50, 75), V(0, 1, 0)).Faces[0]
    result("a box's top onto a valley", lambda: replaced(box, [top(box, (20, 20, 20))], valley),
           40 * under, 6)
    hill = Part.makeSphere(60, V(20, 20, -30))
    wanted = Part.makeBox(40, 40, 60).common(hill)
    result("a box's top onto a ball", lambda: replaced(box, [top(box, (20, 20, 20))], hill.Faces[0]),
           wanted.Volume, 6)


def moves():
    """Move/Copy with Move Object Faces: all the faces of a hole, a pocket, a boss."""
    box = Part.makeBox(40, 40, 20)

    def inside(shape):
        rim = App.BoundBox(5, 5, -1, 35, 35, 99)
        flat = [f for f in shape.Faces if rim.isInside(f.BoundBox)]
        return [f for f in flat if f.BoundBox.ZLength > 1 or f.Area < 200]

    def move(shape, by, axis=(0, 0, 1), angle=0, at=(20, 20, 10)):
        place = App.Placement(V(*by), App.Rotation(V(*axis), angle), V(*at))
        return lambda: move_face.move_faces(shape, inside(shape), place)

    hole = box.cut(Part.makeCylinder(5, 60, V(20, 20, -9)))
    through = 32000 - 500 * PI
    result("a hole moved over", move(hole, (5, 0, 0)), through, 7)
    result("a hole moved along itself", move(hole, (0, 0, 5)), through, 7)
    result("a hole tilted", move(hole, (0, 0, 0), (1, 0, 0), 10),
           32000 - 500 * PI / math.cos(math.radians(10)), 7)
    pocket = box.cut(Part.makeBox(10, 10, 10, V(15, 15, 10)))
    result("a pocket moved over", move(pocket, (5, 0, 0)), 31000, 11)
    result("a pocket moved down", move(pocket, (0, 0, -5)), 30500, 11)
    result("a pocket moved up", move(pocket, (0, 0, 5)), 31500, 11)
    boss = box.fuse(Part.makeBox(10, 10, 10, V(15, 15, 20))).removeSplitter()
    result("a boss moved over", move(boss, (8, 0, 0)), 33000, 11)
    result("a boss moved up", move(boss, (0, 0, 5)), 33500, 11)
    result("a boss moved down", move(boss, (0, 0, -5)), 32500, 11)
    result("a boss turned", move(boss, (0, 0, 0), (0, 0, 1), 30), 33000, 11)
    top = face(box, (0, 0, 1))
    side = App.Placement(V(), App.Rotation(V(1, 0, 0), 90), V(20, 20, 20))
    # three faces of a step: the second only slides in its own plane, and its middle is where the first
    # one goes. The first was moved twice then, and the third not at all (2026-12-24)
    low, high = Part.makeBox(60, 40, 20), Part.makeBox(12, 40, 9, App.Vector(48, 0, 20))
    stairs = low.fuse(high).removeSplitter()
    steps = [face(stairs, (-1, 0, 0), (48, 20, 24)), face(stairs, (0, 0, 1), (54, 20, 29)), face(stairs, (1, 0, 0), (60, 20, 15))]
    along = App.Placement(App.Vector(6, 0, 0), App.Rotation())
    result("three faces of a step", lambda: move_face.move_faces(stairs, steps, along), 66 * 40 * 20 + 12 * 40 * 9)
    result("a top turned square to itself", lambda: move_face.move_faces(box, [top], side), None)


def splits():
    doc = App.newDocument("DirectEditSplits")
    try:
        def sketch(*curves, place=None):
            obj = doc.addObject("Sketcher::SketchObject", "Sketch")
            for c in curves:
                obj.addGeometry(c)
            if place is not None:
                obj.Placement = place
            doc.recompute()
            return obj

        def line(a, b):
            return Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0))

        def split(shape, faces, tool, **options):
            return split_face.split(
                shape, faces, split_face.with_defaults(dict(tool=(tool, ""), **options)))

        box = Part.makeBox(40, 40, 20)
        top = [face(box, (0, 0, 1))]
        across = line((-5, 20), (45, 20))
        up = doc.addObject("PartDesign::Plane", "Up")
        side = App.Placement(V(), App.Rotation(V(1, 1, 1), 120))
        along = doc.addObject("PartDesign::Plane", "Along")
        along.Placement = side
        doc.recompute()
        result("split along a vector",
               lambda: split(box, top, sketch(across), split_type="vector", direction=(up, "")),
               32000, 7)
        for what, stub in (("beside it", line((5, 30), (10, 30))), ("on it", line((20, 20), (20, 30)))):
            made = [None]

            def make():
                made[0] = split(box, top, sketch(across, stub))
                return made[0]

            result("split by a line, a loose one %s" % what, make, 32000, 7)
            loose = [e for e in made[0].Edges if len(made[0].ancestorsOfType(e, Part.Face)) != 2]
            _print(not loose, "no loose edge is left (%d)" % len(loose))
        result("a line that ends in the face", lambda: split(box, top, sketch(line((-5, 20), (30, 20)))),
               None)
        rod = Part.makeCylinder(10, 20)
        wall = [f for f in rod.Faces if type(f.Surface).__name__ == "Cylinder"]
        circle = sketch(Part.Circle(V(0, 10, 0), V(0, 0, 1), 4), place=side)
        result("a circle through a rod's wall", lambda: split(rod, wall, circle), 2000 * PI)
        result("the same along a vector",
               lambda: split(rod, wall, circle, split_type="vector", direction=(along, "")), 2000 * PI)
        tool = doc.addObject("Part::Feature", "Tool")
        tool.Shape = Part.makeCylinder(4, 60, V(-30, 0, 10), V(1, 0, 0)).Faces[0]
        doc.recompute()
        options = split_face.with_defaults(dict(tool=(tool, "Face1")))
        result("a round tool through a rod's wall", lambda: split_face.split(rod, wall, options),
               2000 * PI)
    finally:
        App.closeDocument(doc.Name)


def placed_solids():
    """A plain solid (a STEP part FreeCAD opened, a Part Box) that stands away from the origin
    becomes a body where it stands, and the steps after it work there (2026-12-22: it jumped
    to the origin at its first Press Pull)."""
    away = App.Placement(V(100, 0, 5), App.Rotation(V(1, 0, 0), 90))
    turned = App.Placement(V(0, 50, 0), App.Rotation(V(0, 0, 1), 30))
    shape = Part.makeBox(20, 20, 10).cut(Part.makeCylinder(3, 10, V(10, 10, 0)))

    def plain(doc):
        obj = doc.addObject("Part::Feature", "Part")
        obj.Shape = shape
        return obj, 4000

    def primitive(doc):
        obj = doc.addObject("Part::Box", "Box")
        obj.Length, obj.Width, obj.Height = 20, 20, 10
        return obj, 4000

    for kind, make in (("a plain solid", plain), ("a Part Box", primitive)):
        for inside in (False, True):
            what = "%s%s" % (kind, " in a turned component" if inside else "")
            doc = App.newDocument("Placed")
            try:
                obj, volume = make(doc)
                obj.Placement = away
                want = away.multVec(V(10, 10, 5))
                if inside:
                    component = doc.addObject("App::Part", "Component")
                    component.Placement = turned
                    component.addObject(obj)
                    want = turned.multVec(want)
                doc.recompute()
                body = direct.adopt(obj)

                def centre():
                    outer = body.getParentGeoFeatureGroup()
                    at = body.Shape.BoundBox.Center
                    return outer.Placement.multVec(at) if outer is not None else at

                _print((centre() - want).Length < 1e-6, "%s: the body stands where it did" % what)
                base = body.Tip.Placement
                _print(base.isIdentity(), "%s: the place is in the solid itself" % what)
                holes = [i for i, f in enumerate(body.Tip.Shape.Faces, 1)
                         if type(f.Surface).__name__ == "Cylinder"]
                if holes:
                    delete.delete_faces(body.Tip, ["Face%d" % i for i in holes])
                    doc.recompute()
                _print(
                    (centre() - want).Length < 1e-6 and abs(body.Shape.Volume - volume) < 1e-3,
                    "%s: Delete Face leaves it there" % what,
                )
            finally:
                App.closeDocument(doc.Name)


def main():
    for part in (lambda: random_presses(45), lambda: random_turns(30), lambda: random_deletes(60),
                 presses, targets, moves, splits, placed_solids):
        try:
            part()
        except Exception as exc:
            _print(False, "stopped: %r" % exc)
    print("[Fission 180] direct edit done %d" % _count[0], flush=True)
