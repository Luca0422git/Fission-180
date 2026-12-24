# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sizes to projected and cut edges after the body they come from changed (G-02; real FreeCAD, no
window). Prints "sizes-kept OK|BAD <what>" per check and "sizes-kept done <n>" at the end.

    freecadcmd -c "from Fission180Tests.headless import sizes_kept_check as c; c.main()"
    FISSION180_SIZES=40:7    40 random sizes, seed 7 (default 12:3)

Every place comes from the plate's own sizes (a wide, b deep, h high), never from the program:

  inside      a circle 12 from the right edge and 9 from the back one, 7 from a slanted one, and one
              of radius 5 that touches the right edge from the inside: at a - 12, b - 9, ... for every
              size, however far the edges move, also after saving and opening again
  outside     the same drawn outside the plate on purpose: it stays outside
  its place   somebody drags the circle to the other side: there it stays from then on
  counted     a whole face projected (Create Sketch); holes, notches and rounds in it come and go,
              and the sizes from its left and front edge stay sizes from those edges
  gone        a size from the rim of a hole that is taken away: the sketch stays, says so in words;
              undo brings it back; a size given again takes the warning away
  a window    the edges some sizes are from go and come back somewhere else: every size is on its own
              side of its edge again, and the others stay on theirs meanwhile
  fewer       the projected face has an edge less than before: every size stays, whichever edge
  cut         a sketch across the plate, sized from where its top and its side cut it
  across      a sketch of another component sized from this plate's edges; its face taken away: it
              stays and says so
"""

import math
import os
import random
import tempfile

import FreeCAD as App
import Part
import Sketcher

V, UP = App.Vector, App.Vector(0, 0, 1)
C = Sketcher.Constraint
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    text = "" if ok else "(%s)" % (detail,)
    print("\nsizes-kept %s %s %s" % ("OK" if ok else "BAD", what, text), flush=True)
    return bool(ok)


def near(a, b, tol=1e-5):
    return abs(a - b) < tol


class Plate:
    """a x b x h with the corner at (a, b) cut off at 45 degrees (10 mm), and a hole."""

    def __init__(self, a=100.0, b=60.0, h=10.0, name="Sizes"):
        self.doc = App.newDocument(name)
        self.doc.UndoMode = 1
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.base = self.body.newObject("Sketcher::SketchObject", "Base")
        p = [V(0, 0), V(a, 0), V(a, b - 10), V(a - 10, b), V(0, b)]
        s = self.base
        for i in range(5):
            s.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 5]), False)
        for i in range(5):
            s.addConstraint(C("Coincident", i, 2, (i + 1) % 5, 1))
        s.addConstraint(C("Coincident", -1, 1, 0, 1))
        for i, kind in ((0, "Horizontal"), (1, "Vertical"), (3, "Horizontal"), (4, "Vertical")):
            s.addConstraint(C(kind, i))
        s.addConstraint(C("DistanceX", 2, 2, 2, 1, 10.0))
        s.addConstraint(C("DistanceY", 2, 1, 2, 2, 10.0))
        self.a = s.addConstraint(C("DistanceX", 0, 1, 0, 2, a))
        self.b = s.addConstraint(C("DistanceY", 4, 2, 4, 1, b))
        self.pad = self.body.newObject("PartDesign::Pad", "Pad")
        self.pad.Profile, self.pad.Length = s, h
        self.compute()

    def compute(self):
        from fission180 import timeline_ops

        timeline_ops.recompute(self.doc)

    def top(self, step=None):
        step = step or self.body.Tip
        high = max(f.CenterOfMass.z for f in step.Shape.Faces if _flat(f))
        return next(
            "Face%d" % i
            for i, f in enumerate(step.Shape.Faces, 1)
            if _flat(f) and near(f.CenterOfMass.z, high)
        )

    def edge(self, fits, step=None):
        shape = (step or self.body.Tip).Shape
        high = max(e.CenterOfMass.z for e in shape.Edges)
        found = [
            "Edge%d" % i
            for i, e in enumerate(shape.Edges, 1)
            if near(e.CenterOfMass.z, high) and fits(e, e.CenterOfMass)
        ]
        if len(found) != 1:
            raise ValueError("%d edges" % len(found))
        return found[0]

    def sketch(self, name, support=None):
        s = self.body.newObject("Sketcher::SketchObject", name)
        s.AttachmentSupport, s.MapMode = support or [(self.body.Tip, self.top())], "FlatFace"
        self.compute()
        return s

    def size(self, a=None, b=None, h=None):
        self.doc.openTransaction("size")
        if a is not None:
            self.base.setDatum(self.a, App.Units.Quantity("%r mm" % float(a)))
        if b is not None:
            self.base.setDatum(self.b, App.Units.Quantity("%r mm" % float(b)))
        if h is not None:
            self.pad.Length = h
        self.compute()
        self.doc.commitTransaction()

    def cut(self, name, circles):
        s = self.sketch(name)
        for x, y, r in circles:
            s.addGeometry(Part.Circle(V(x, y), UP, r), False)
        pocket = self.body.newObject("PartDesign::Pocket", name + "Cut")
        pocket.Profile, pocket.Type = s, 1
        self.compute()
        return s, pocket


def _flat(face):
    return face.Surface.TypeId == "Part::GeomPlane" and abs(face.normalAt(0, 0).z) > 0.99


def right(x):
    return lambda e, c: near(c.x, x) and e.Curve.TypeId == "Part::GeomLine"


def slanted(e, _c):
    if e.Curve.TypeId != "Part::GeomLine":
        return False
    d = e.Curve.Direction
    return near(abs(d.x), abs(d.y))


def _center(s, i):
    c = s.Placement.multVec(s.Geometry[i].Center)
    return c.x, c.y, c.z


def _circle(s, x, y, r, sizes):
    i = s.addGeometry(Part.Circle(V(x, y), UP, r), False)
    s.addConstraint(C("Radius", i, r))
    for line, distance in sizes:
        s.addConstraint(C("Distance", i, 3, line, float(distance)))
    return i


# -- the cases -------------------------------------------------------------------------------------
def _sized(plate, a, b, way):
    """Circles sized from the right, the back and the slanted edge; `way` 1 inside, -1 outside."""
    s = plate.sketch("Sized")
    step = s.AttachmentSupport[0][0]
    for fits in (right(a), lambda e, c: near(c.y, b) and not slanted(e, c), slanted):
        s.addExternal(step.Name, plate.edge(fits, step))
    r2 = math.sqrt(0.5)
    _circle(s, a - 12 * way, b - 9 * way, 2, [(-3, 12), (-4, 9)])
    _circle(s, a - 5 - 7 * r2 * way - 3, b - 5 - 7 * r2 * way + 3, 1, [(-5, 7)])
    s.addConstraint(C("Distance", 1, 3, -3, 20.0 if way > 0 else 4.0))
    i = _circle(s, a - 5 * way, 20, 5, [])
    s.addConstraint(C("Tangent", i, -3))
    s.addConstraint(C("DistanceY", -1, 1, i, 3, 20.0))
    plate.compute()
    return s


def _sized_right(s, a, b, way, h=10.0):
    bad = []
    x, y, z = _center(s, 0)
    if not (near(x, a - 12 * way) and near(y, b - 9 * way) and near(z, h)):
        bad.append("sized %s" % ((x, y, z),))
    x, y, _z = _center(s, 1)
    far = (x + y - (a + b - 10)) / math.sqrt(2)  # (the slanted edge: x + y = a + b - 10)
    if not near(far, -7 * way) or not near(x, a - 20 if way > 0 else x):
        bad.append("slanted %s: %s" % ((x, y), far))
    x, y, _z = _center(s, 2)
    if not (near(x, a - 5 * way) and near(y, 20)):
        bad.append("touching %s" % ((x, y),))
    return bad


def _walk(rng, count):
    return [(rng.uniform(35, 260), rng.uniform(35, 180), rng.uniform(3, 60)) for _ in range(count)]


def sides(rng, count):
    for way, name in ((1, "inside"), (-1, "outside")):
        plate = Plate()
        s = _sized(plate, 100, 60, way)
        bad = ["at first: %s" % x for x in _sized_right(s, 100, 60, way)]
        for a, b, h in [(30, 60, 10), (100, 60, 10), (100, 25, 10)] + _walk(rng, count):
            plate.size(a, b, h)
            bad += ["%.5g x %.5g: %s" % (a, b, x) for x in _sized_right(s, a, b, way, h)]
        _print(not bad, "%s: %d sizes of the plate" % (name, 3 + count), bad[:4])
        plate.size(200, 100, 10)
        plate.doc.undo()
        plate.compute()
        bad = _sized_right(s, a, b, way, h)
        plate.doc.redo()
        plate.compute()
        bad += _sized_right(s, 200, 100, way)
        _print(not bad, "%s: undo and redo" % name, bad)
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "sizes.FCStd")
        plate.doc.saveAs(path)
        App.closeDocument(plate.doc.Name)
        doc = App.openDocument(path)
        base, s = doc.Base, doc.Sized
        for a, b in ((36, 44), (150, 90)):
            base.setDatum(plate.a, App.Units.Quantity("%r mm" % float(a)))
            base.setDatum(plate.b, App.Units.Quantity("%r mm" % float(b)))
            doc.recompute()
            bad = _sized_right(s, a, b, way)
            _print(not bad, "%s: saved, opened, %d x %d" % (name, a, b), bad)
        App.closeDocument(doc.Name)
        os.remove(path)
        os.rmdir(folder)


def its_place():
    plate = Plate()
    s = _sized(plate, 100, 60, 1)
    drawn = list(s.Geometry)
    drawn[0].Center = V(112, 51)
    s.Geometry = drawn
    plate.compute()
    x, _y, _z = _center(s, 0)
    _print(near(x, 112), "its place: dragged across the edge, it stays there", x)
    for a in (40, 180):
        plate.size(a)
        x, _y, _z = _center(s, 0)
        _print(near(x, a + 12), "its place: and outside at %d wide" % a, x)
    App.closeDocument(plate.doc.Name)


def _whole(plate, s, lines):
    """The whole face projected; {name: number of the projected line} for the asked ones."""
    step, face = s.AttachmentSupport[0][0], s.AttachmentSupport[0][1][0]
    s.addExternal(step.Name, face, True, False)
    found = {}
    for i, geo in enumerate(s.ExternalGeo):
        if i > 1 and geo.TypeId == "Part::GeomLineSegment":
            m = (geo.StartPoint + geo.EndPoint) * 0.5
            for name, fits in lines.items():
                if fits(m):
                    found[name] = -(i + 1)
        elif i > 1 and geo.TypeId == "Part::GeomCircle":
            found.setdefault("rims", {})[(round(geo.Center.x), round(geo.Center.y))] = -(i + 1)
    return found


def counted():
    from fission180 import timeline_ops

    plate = Plate()
    drawn, pocket = plate.cut("Holes", [(70, 30, 4), (50, 40, 3)])
    s = plate.sketch("Whole")
    on = _whole(plate, s, {"left": lambda m: near(m.x, 0), "front": lambda m: near(m.y, 0),
                           "right": lambda m: near(m.x, 100)})  # fmt: skip
    _circle(s, 14, 12, 2, [(on["left"], 14), (on["front"], 12)])
    _circle(s, 82, 20, 2, [(on["right"], 18), (on["front"], 20)])
    plate.compute()

    def right_(a=100.0, b=60.0):
        x, y, _z = _center(s, 0)
        x2, y2, _z = _center(s, 1)
        good = near(x, 14) and near(y, 12) and near(x2, a - 18) and near(y2, 20)
        return good and "Invalid" not in s.State and not timeline_ops.problem(s)[0]

    def state():
        return _center(s, 0), _center(s, 1), s.State, timeline_ops.problem(s)

    _print(right_(), "counted: at first", state())
    for what, change in (
        ("a hole taken out of the sketch", lambda: drawn.delGeometry(0)),
        ("two more holes", lambda: [drawn.addGeometry(Part.Circle(V(x, 45), UP, 2), False)
                                    for x in (20, 60)]),
        ("a round notch cut from the front edge", lambda: drawn.addGeometry(
            Part.Circle(V(40, 0), UP, 5), False)),
    ):  # fmt: skip
        plate.doc.openTransaction("holes")
        change()
        plate.compute()
        plate.doc.commitTransaction()
        _print(right_(), "counted: %s" % what, state())
        plate.size(160, 90)
        _print(right_(160), "counted: %s, wider" % what, state())
        plate.size(100, 60)
        _print(right_(), "counted: %s, and back" % what, state())
    for on_ in (True, False):
        (timeline_ops.suppress if on_ else timeline_ops.unsuppress)(plate.doc, [pocket.Name])
        ok = "Whole" not in {o.Name for o in plate.doc.Objects if timeline_ops.is_suppressed(o)}
        _print(
            ok and right_(), "counted: the holes switched %s" % ("off" if on_ else "on"), state()
        )
    App.closeDocument(plate.doc.Name)


def gone():
    from fission180 import timeline_ops

    plate = Plate()
    drawn, _pocket = plate.cut("Holes", [(70, 30, 4), (50, 40, 3)])
    s = plate.sketch("Whole")
    on = _whole(plate, s, {"left": lambda m: near(m.x, 0)})
    i = _circle(s, 80, 35, 2, [])
    s.addConstraint(C("DistanceX", on["rims"][(70, 30)], 3, i, 3, 10.0))
    s.addConstraint(C("DistanceY", on["rims"][(70, 30)], 3, i, 3, 5.0))
    _circle(s, 14, 12, 2, [(on["left"], 14)])
    plate.compute()
    plate.doc.openTransaction("no hole")
    drawn.delGeometry(0)
    plate.compute()
    plate.doc.commitTransaction()
    kind, said = timeline_ops.problem(s)
    x, y, _z = _center(s, 0)
    _print(
        near(x, 80) and near(y, 35) and "Invalid" not in s.State, "gone: it stays", (x, y, s.State)
    )
    _print(kind == "warning" and "2 sizes" in said, "gone: and says so", (kind, said))
    plate.size(140)
    x, _y, _z = _center(s, 1)
    kind, said = timeline_ops.problem(s)
    _print(near(x, 14) and kind == "warning", "gone: the others go on, the word stays", (x, said))
    plate.doc.undo()
    plate.doc.undo()
    plate.compute()
    kind, said = timeline_ops.problem(s)
    x, y, _z = _center(s, 0)
    _print(not kind and near(x, 80) and near(y, 35), "gone: undo", (x, y, kind, said))
    rims = list(drawn.Geometry)
    rims[0].Center = V(60, 20)
    drawn.Geometry = rims
    plate.compute()
    x, y, _z = _center(s, 0)
    _print(near(x, 70) and near(y, 25), "gone: and it follows the hole again", (x, y))
    drawn.delGeometry(0)
    plate.compute()
    s.addConstraint(C("DistanceX", -1, 1, 0, 3, 70.0))
    plate.compute()
    kind, said = timeline_ops.problem(s)
    _print(not kind, "gone: a size given again takes the word away", said)
    App.closeDocument(plate.doc.Name)


def came_back():
    """A square window in the plate goes and comes, somewhere else: circles 12 right and 8 left of it, 9
    from the front edge and 14 from the back one. While it is gone those two stay on the inside of the
    plate; when it is there again the others are on their own sides of it, also where it went past
    them (they came to lie on the other side without a word: 2026-12-24)."""
    from fission180 import timeline_ops

    def window(x):
        p = [V(x, 20), V(x + 20, 20), V(x + 20, 40), V(x, 40)]
        return [Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)]

    for how in ("taken out of the sketch", "switched off"):
        plate = Plate(160.0)
        drawn, _pocket = plate.cut("Holes", [(140, 10, 3)])
        lines = plate.sketch("Window")
        for line in window(40):
            lines.addGeometry(line, False)
        cut_ = plate.body.newObject("PartDesign::Pocket", "WindowCut")
        cut_.Profile, cut_.Type = lines, 1
        plate.compute()
        s = plate.sketch("Whole")
        on = _whole(plate, s, {
            "wall": lambda m: near(m.x, 60), "other": lambda m: near(m.x, 40),
            "front": lambda m: near(m.y, 0), "back": lambda m: near(m.y, 60)})  # fmt: skip
        _circle(s, 72, 9, 2, [(on["wall"], 12), (on["front"], 9)])
        _circle(s, 32, 46, 2, [(on["other"], 8), (on["back"], 14)])
        plate.compute()

        def look(what, x1, x2, b=60, says=False):
            (x, y, _z), (u, v, _z) = _center(s, 0), _center(s, 1)
            kind, said = timeline_ops.problem(s)
            fine = near(x, x1) and near(y, 9) and near(u, x2) and near(v, b - 14)
            fine = fine and (kind == "warning" and "went with" in said if says else not kind)
            _print(fine, "a window %s: %s" % (how, what), ((x, y), (u, v), kind, said))

        def there(on_):
            if how == "switched off":
                (timeline_ops.unsuppress if on_ else timeline_ops.suppress)(plate.doc, [cut_.Name])
            else:
                kept[:] = kept or list(lines.Geometry)
                lines.Geometry = kept if on_ else window(-60)  # (off the plate)
                plate.compute()

        def moved(by):
            geos = list(kept or lines.Geometry)
            for geo in geos:
                geo.translate(V(by, 0))
            lines.Geometry = kept[:] = geos
            plate.compute()

        kept = []
        look("at first", 72, 32)
        there(False)
        look("gone", 72, 32, says=True)
        plate.size(b=70)
        look("gone, a deeper plate", 72, 32, b=70, says=True)
        there(True)
        look("there again", 72, 32, b=70)
        for by, far in ((60, "further right"), (-80, "further left")):
            there(False)
            if how == "switched off":
                moved(by)
                there(True)
            else:
                moved(by)
            look("there again, " + far, 72 + by if by > 0 else 52, 32 + by if by > 0 else 12, b=70)
        App.closeDocument(plate.doc.Name)


def round_deleted():
    """The round of a far corner deleted, then switched off: a hole sized from the other edges of the
    top stays 9 mm inside the plate (it came to lie 9 mm outside it)."""
    from fission180 import timeline_ops

    for what, change in (("deleted", timeline_ops.delete), ("switched off", timeline_ops.suppress)):
        plate = Plate()
        corner = next(
            "Edge%d" % i
            for i, e in enumerate(plate.pad.Shape.Edges, 1)
            if near(e.CenterOfMass.x, 0) and near(e.CenterOfMass.y, 0)
        )
        fillet = plate.body.newObject("PartDesign::Fillet", "Round")
        fillet.Base, fillet.Radius = (plate.pad, [corner]), 5
        plate.compute()
        s = plate.sketch("Whole")
        on = _whole(plate, s, {"right": lambda m: near(m.x, 100), "front": lambda m: near(m.y, 0)})
        _circle(s, 91, 8, 3, [(on["right"], 9), (on["front"], 8)])
        plate.compute()
        change(plate.doc, [fillet.Name])
        x, y, _z = _center(s, 0)
        _print(
            near(x, 91) and near(y, 8), "a round before it %s: the hole stays inside" % what, (x, y)
        )
        plate.size(70, 40)
        x, y, _z = _center(s, 0)
        _print(near(x, 61) and near(y, 8), "...%s, and a smaller plate" % what, (x, y))
        App.closeDocument(plate.doc.Name)


def fewer():
    """A notch in a corner goes and comes: the projected top (and the bottom projected with it) has a
    curve less, and FreeCAD takes its last one away before it puts the others where the edges are:
    the size on that one went without a word, or FreeCAD crashed. Circles sized from every edge."""
    from fission180 import timeline_ops

    for both in (False, True):
        plate = Plate()
        drawn, _pocket = plate.cut("Notch", [(0, 0, 6), (50, 40, 3)])
        s = plate.sketch("Whole")
        faces = [s.AttachmentSupport[0][1][0]]
        if both:
            faces.append("Face%d" % next(i for i, f in enumerate(plate.body.Tip.Shape.Faces, 1)
                                         if _flat(f) and near(f.CenterOfMass.z, 0)))  # fmt: skip
        want = []
        for face in faces:
            first = len(s.ExternalGeo)
            s.addExternal(plate.body.Tip.Name, face, True, False)
            for i, geo in list(enumerate(s.ExternalGeo))[first:]:
                m = geo.value(0.5 * (geo.FirstParameter + geo.LastParameter))
                for on, x, y in ((near(m.y, 0), 30, 7), (near(m.x, 100), 92, 20),
                                 (near(m.y, 60), 40, 51), (near(m.x, 0), 10, 30)):  # fmt: skip
                    if on and geo.TypeId == "Part::GeomLineSegment":
                        far = y if m.y == 0 else abs(100 - x) if near(m.x, 100) else 60 - y
                        _circle(s, x, y, 1, [(-(i + 1), x if near(m.x, 0) else far)])
                        want.append((x, y))
        plate.compute()
        what = "fewer: a notch%s" % (", two faces projected" if both else "")
        count = len(s.Constraints)

        def right_():
            spots = [_center(s, i)[:2] for i in range(len(want))]
            fine = all(near(a, c) and near(b, d) for (a, b), (c, d) in zip(spots, want))
            fine = fine and len(s.Constraints) == count and not timeline_ops.problem(s)[0]
            return fine, (spots, len(s.Constraints), count, timeline_ops.problem(s))

        _print(len(want) == 4 * len(faces) and right_()[0], what, right_()[1])
        notch = drawn.Geometry[0]
        for turn in ("gone", "there again", "gone again"):
            if "gone" in turn:
                drawn.delGeometry(0)
            else:
                rest = list(drawn.Geometry)
                drawn.Geometry = [notch] + rest
            plate.compute()
            _print(*right_()[:1], "%s %s" % (what, turn), right_()[1])
        for a, b in ((160, 90), (70, 55), (100, 60)):
            plate.size(a, b)
            spots = [_center(s, i)[:2] for i in range(len(s.Geometry))]
            far = [(a - 8, None), (None, b - 9), (10, None), (None, 7)]
            fine = all(any((x is None or near(p[0], x)) and (y is None or near(p[1], y))
                           for x, y in far) for p in spots)  # fmt: skip
            _print(fine and not timeline_ops.problem(s)[0], "%s, %g x %g" % (what, a, b), spots)
        App.closeDocument(plate.doc.Name)


def cut_edges():
    plate = Plate()
    plane = next(o for o in plate.body.Origin.OriginFeatures if o.Role == "YZ_Plane")
    s = plate.sketch("Across", [(plane, "")])
    tip = plate.body.Tip
    back = next(i for i, f in enumerate(tip.Shape.Faces, 1)
                if f.Surface.TypeId == "Part::GeomPlane" and near(f.CenterOfMass.y, 60))  # fmt: skip
    s.addExternal(tip.Name, plate.top(), False, True)
    s.addExternal(tip.Name, "Face%d" % back, False, True)
    _circle(s, 49, 4, 1, [(-3, 6), (-4, 11)])
    plate.compute()
    bad = []
    for a, b, h in ((100, 60, 10), (100, 60, 40), (100, 25, 7), (55, 120, 90), (70, 30, 8)):
        plate.size(a, b, h)
        _x, y, z = _center(s, 0)
        if not (near(y, b - 11) and near(z, h - 6)):
            bad.append((b, h, y, z))
    _print(not bad, "cut: 6 below the top and 11 from the back for five sizes", bad)
    App.closeDocument(plate.doc.Name)


def across():
    from fission180 import components, sketch_external, timeline_ops

    plate = Plate()
    boss = plate.sketch("Boss")
    boss.addGeometry(Part.Circle(V(40, 30), UP, 15), False)
    pad = plate.body.newObject("PartDesign::Pad", "BossPad")
    pad.Profile, pad.Length = boss, 5
    plate.compute()
    other = components.new_body_in(plate.doc, components.new_component(plate.doc, "Other"))
    s = other.newObject("Sketcher::SketchObject", "There")
    ref = components.reference_binder(other, pad, [plate.top(pad)], before=s)
    s.AttachmentSupport, s.MapMode = [(ref, "Face1")], "FlatFace"
    plate.compute()
    low = max(range(1, len(pad.Shape.Faces) + 1), key=lambda i: pad.Shape.Faces[i - 1].Area
              if _flat(pad.Shape.Faces[i - 1]) and near(pad.Shape.Faces[i - 1].CenterOfMass.z, 10) else 0)  # fmt: skip
    sketch_external.project_across(s, pad, "Face%d" % low)
    line = next(-(i + 1) for i, g in enumerate(s.ExternalGeo) if i > 1
                and g.TypeId == "Part::GeomLineSegment" and near(g.StartPoint.x, 100)
                and near(g.EndPoint.x, 100))  # fmt: skip
    _circle(s, 88, 20, 2, [(line, 12)])
    plate.compute()
    bad = []
    for a, b in ((100, 60), (60, 60), (200, 100), (62, 50)):
        plate.size(a, b)
        x, _y, z = _center(s, 0)
        if not (near(x, a - 12) and near(z, 15)) or timeline_ops.problem(s)[0]:
            bad.append((a, x, z, timeline_ops.problem(s)))
    _print(not bad, "across: 12 inside another component's edge for four sizes", bad)
    before = _center(s, 0)
    boss.delGeometry(0)
    boss.addGeometry(Part.LineSegment(V(0, 0), V(5, 5)), False)  # (no boss to make any more)
    plate.compute()
    kind, said = timeline_ops.problem(s)
    now = _center(s, 0)
    ok = all(near(a, b) for a, b in zip(before, now)) and "Invalid" not in s.State
    _print(ok, "across: the face it is on is gone, it stays", (before, now, s.State))
    _print(bool(kind), "across: and says so", (kind, said))
    App.closeDocument(plate.doc.Name)


def main():
    from fission180 import picks

    picks.install()
    count, seed = (os.environ.get("FISSION180_SIZES", "") or "12:3").split(":")
    rng = random.Random(int(seed))
    for case in (lambda: sides(rng, int(count)), its_place, counted, gone, came_back, round_deleted,
                 fewer, cut_edges, across):  # fmt: skip
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s: failed" % getattr(case, "__name__", "sides"), exc)
    print("\nsizes-kept done %d" % _count[0], flush=True)
