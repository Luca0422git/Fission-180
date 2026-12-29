# SPDX-License-Identifier: LGPL-2.1-or-later
"""What only looking at a design may cost (2026-12-28, a big assembly): a selection must not stop
the window. Counted, not timed: how often the kernel is asked, and how much of the work is done in one piece.
Run by test_look_cost_freecad.py; real FreeCAD without a window."""

import math
import random

import FreeCAD as App
import Part

DONE = [0]
V = App.Vector


def check(name, ok, detail=""):
    DONE[0] += 1
    print("look cost %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % (detail,)), flush=True)


def _hill(size=40.0, count=9, degree=3):
    """A wavy free-form patch of many stretches."""
    poles = [
        [V(size * i / (count - 1), size * j / (count - 1), 2.0 * math.sin(1.3 * i) * math.cos(0.9 * j)) for j in range(count)]
        for i in range(count)
    ]
    many = [degree + 1] + [1] * (count - degree - 1) + [degree + 1]
    knots = [k / (len(many) - 1) for k in range(len(many))]
    patch = Part.BSplineSurface()
    patch.buildFromPolesMultsKnots(poles, many, many, knots, knots, False, False, degree, degree)
    return patch


def _hilly_block(at=(0, 0, 0), points=60):
    """A block with a wavy top, its outline a spline of many pieces: the top's outline has thousands of
    places."""
    ring = []
    for k in range(points):
        turn = 2 * math.pi * k / points
        far = 13 + 1.5 * math.cos(7 * turn)
        ring.append(V(20 + far * math.cos(turn), 20 + far * math.sin(turn), -10))
    curve = Part.BSplineCurve()
    curve.interpolate(ring, PeriodicFlag=True)
    column = Part.Face(Part.Wire(curve.toShape())).extrude(V(0, 0, 30))
    under = Part.Face(_hill().toShape().Surface).extrude(V(0, 0, -30))
    shape = column.common(under).Solids[0]
    shape.translate(V(*at))
    return shape.copy()


def _outline_of_many_places():
    """volume_exact: a face whose outline has thousands of places is not summed along the whole patch for
    each of them (4 s for one face)."""
    import numpy as np

    from fission180 import face_facts, volume_exact

    solid = _hilly_block()
    top = max((f for f in solid.Faces if type(f.Surface).__name__ == "BSplineSurface"), key=lambda f: f.BoundBox.ZMax)
    grid, asked, places = volume_exact._Patch._grid, [], []
    along = volume_exact._Patch.along_u

    def counted(self, u, v):
        asked.append(len(v))
        return grid(self, u, v)

    def outline(self, u, v):
        places.append(len(v))
        return along(self, u, v)

    volume_exact._Patch._grid, volume_exact._Patch.along_u = counted, outline
    try:
        quick = volume_exact._share(top, np.zeros(3))
        few = sum(asked)
        smooth = volume_exact._Patch._before_smooth
        volume_exact._Patch._before_smooth = lambda self, *args: None
        try:
            slow = volume_exact._share(top, np.zeros(3))
        finally:
            volume_exact._Patch._before_smooth = smooth
    finally:
        volume_exact._Patch._grid, volume_exact._Patch.along_u = grid, along
    check("the outline has thousands of places", places[0] > 2000, places)
    check("... few of them are summed along the whole patch", 0 < few < 0.3 * places[0], (few, places))
    check("... with the same sums", np.abs(quick - slow).max() < 1e-12 * np.abs(slow).max(), (quick, slow))

    face_facts.forget()
    pieces = sum(1 for _ in volume_exact.read_ahead(solid))
    check("a solid is read in many small pieces", pieces > len(solid.Faces) + places[0] // volume_exact.CHUNK, pieces)
    share, read = volume_exact._share, []
    volume_exact._share = lambda *args: read.append(args) or share(*args)
    try:
        ahead = volume_exact.measure(solid).volume
    finally:
        volume_exact._share = share
    face_facts.forget()
    check("... and nothing is left to read then", not read, len(read))
    check("... with the same volume", abs(ahead - volume_exact.measure(solid).volume) < 1e-9 * ahead)


def _nearest_faces():
    """measure: the distance of two bodies from the faces that can hold the nearest places only."""
    from fission180 import measure

    dice = random.Random(7)
    near, faces, worst = measure._near_parts, [], (0.0, "")

    def looked(s1, s2):
        found = near(s1, s2)
        faces.append((len(s1.Faces) * len(s2.Faces), len(found[0].Faces) * len(found[1].Faces)))
        return found

    def part(kind):
        if kind == "plate":
            plate = Part.makeBox(40, 40, 4)
            return plate.cut([Part.makeCylinder(1.5, 6, V(5 + 6 * i, 5 + 6 * j, -1)) for i in range(6) for j in range(6)])
        if kind == "hill":
            return _hilly_block(points=16)
        return Part.makeBox(9, 9, 9).cut(Part.makeCylinder(3, 9, V(4, 4, 0))).fuse(Part.makeCone(4, 1, 6, V(4, 4, 9)))

    for number in range(14):
        kinds = dice.choice((("plate", "nut"), ("nut", "nut"), ("plate", "plate"), ("hill", "nut")))
        one, two = part(kinds[0]), part(kinds[1])
        way = V(dice.uniform(-1, 1), dice.uniform(-1, 1), 1)
        two.Placement = App.Placement(V(*[dice.uniform(-45, 45) for _ in range(3)]), App.Rotation(way, dice.uniform(0, 180)))
        pair = [measure.Entity("body", shape=s) for s in (one, two)]
        want = measure.relation(*pair)["distance"]
        measure._near_parts = lambda s1, s2: (s1, s2)
        try:
            whole = measure.relation(*pair)["distance"]
        finally:
            measure._near_parts = near
        measure._near_parts = looked
        try:
            measure.relation(*pair)
        finally:
            measure._near_parts = near
        # (never longer than by all the faces; the kernel's own misses can only be found more often)
        worst = max(worst, (want - whole, "%s, pair %d: %r for %r" % (kinds, number, want, whole)))
    check("the same distance as with every face", worst[0] < 1e-6, worst)
    before, after = (sum(f[k] for f in faces) for k in (0, 1))
    check("... from a few of the faces", after < 0.25 * before, (after, before))
    ball = Part.makeSphere(2, V(20, 20, 2)).fuse(Part.makeBox(1, 1, 1, V(19.5, 19.5, 3.5)))
    inside = measure.relation(measure.Entity("body", shape=Part.makeBox(60, 60, 60, V(-5, -5, -30)).cut(
        [Part.makeCylinder(1, 5, V(4 * i, 0, -30)) for i in range(9)]).Solids[0]), measure.Entity("body", shape=ball))
    check("one body inside the other: 0", inside["distance"] < 1e-9, inside)


def _readout():
    """The read-out at the corner of the view measures only what it shows, a piece at a time."""
    from fission180 import mass_exact, measure, measure_outside
    from fission180 import properties_readout_ui as readout

    doc = App.newDocument("LookCost")
    asked = []
    volume, area = mass_exact.volume, mass_exact.area
    try:
        bodies = []
        for k in range(4):
            obj = doc.addObject("Part::Feature", "Hill%d" % k)
            obj.Shape = _hilly_block((50 * k, 0, 0), points=20)
            bodies.append(obj)
        mass_exact.volume = lambda s: asked.append("volume") or volume(s)
        mass_exact.area = lambda s: asked.append("area") or area(s)
        rows = readout.measure([(b, "") for b in bodies], doc)
        check("several bodies: how many", rows == [("Selected", "4")], rows)
        check("... and nothing is measured for it", not asked, asked)
        rows = dict(readout.measure([(bodies[0], "")], doc))
        check("one body: its volume and area", asked == ["volume", "area"] and set(rows) == {"Volume", "Area"}, (asked, rows))
        faces = [(b, "Face1") for b in bodies]
        rows = dict(readout.measure(faces, doc))
        want = sum(area(b.Shape.Faces[0]) for b in bodies)
        check("faces: their areas added up", abs(float(rows["Area"].split()[0]) - want) < 1e-3 * want, rows)

        # two parts that take the kernel long: never asked here
        pair = [measure.Entity("body", shape=b.Shape) for b in bodies[:2]]
        check("two free-form bodies are not light", not measure_outside.light(pair))
        boxes = [measure.Entity("body", shape=Part.makeBox(5, 5, 5, V(9 * k, 0, 0))) for k in range(2)]
        check("two boxes are", measure_outside.light(boxes))
        relation, here = measure.relation, []
        measure.relation = lambda *two: here.append(two) or relation(*two)
        possible, measure_outside.possible = measure_outside.possible, lambda: False
        try:
            steps = readout._steps([(b, "") for b in bodies[:2]], doc)
            rows = readout._all_of(steps)  # (as in the window)
        finally:
            measure.relation, measure_outside.possible = relation, possible
        check("no other program to ask: only how many", rows == [("Selected", "2")] and not here, (rows, len(here)))
        things = [(e.kind, e.shape.exportBrepToString()) for e in pair]
        told, want = measure_outside.relation(things), relation(*pair)
        check("the other program's answer is the same", abs(told["distance"] - want["distance"]) < 1e-9, (told, want["distance"]))
        flat = [measure.Entity("face", shape=b.shape.Faces[0]) for b in boxes]
        told, want = measure_outside.relation([(e.kind, e.shape.exportBrepToString()) for e in flat]), relation(*flat)
        check("... for two faces too", told == {"distance": want["distance"], "angle": want["angle"]}, (told, want))
    finally:
        mass_exact.volume, mass_exact.area = volume, area
        App.closeDocument(doc.Name)


def main():
    for part in (_outline_of_many_places, _nearest_faces, _readout):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc))
    print("look cost done %d" % DONE[0], flush=True)
