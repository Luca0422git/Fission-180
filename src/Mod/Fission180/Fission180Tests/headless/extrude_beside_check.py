# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Join of a solid that only lies against the body along a curve (the book's surfboard
fin under the board) is the two solids side by side in one body; any other Join is their
union, and the tests that tell them apart use points only (fission180/extrude_bodies.py:
beside, join_shape, _curve_contact, _same_surface). Real FreeCAD, no window; run by
Fission180Tests/unit/test_extrude_beside_freecad.py. Prints "beside check BAD <what>" for
every failed check and "beside check done <n>" at the end."""

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import extrude_bodies as eb

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("beside check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _box(x, y, z, size=10.0):
    return Part.makeBox(size, size, size, V(x, y, z))


def reach():
    """How far an extrude through All goes: to the last point of the parts that way. Only the faces that can hold
    that point are meshed (every face of every part was, 20 s for one value typed in an assembly).
    """
    import MeshPart

    from fission180 import extrude_prism as ep

    plate = Part.makeBox(60, 60, 5)
    for i in range(6):
        for j in range(6):
            plate = plate.cut(Part.makeCylinder(2, 5, V(6 + 9 * i, 6 + 9 * j, 0)))
    ball, cone = Part.makeSphere(8, V(30, 30, 20)), Part.makeCone(6, 0, 12, V(-20, 0, 0))
    lying = Part.makeCylinder(4, 30, V(0, 0, 9), V(1, 0, 0))
    slant = V(1, 2, 2).normalize()
    for name, shapes, way, want, most in (
        ("a plate with 36 holes", [plate], V(0, 0, 1), 5.0, 0),
        ("the plate from below", [plate], V(0, 0, -1), 0.0, 0),
        ("the plate along a slant", [plate], slant, V(60, 60, 5).dot(slant), 0),
        ("a ball", [ball], V(0, 0, 1), 28.0, 1),
        ("a ball along a slant", [ball], slant, V(30, 30, 20).dot(slant) + 8, 1),
        ("a cylinder on its side", [lying], V(0, 0, 1), 13.0, 1),
        ("a cone's tip", [cone], V(0, 0, 1), 12.0, 0),
        ("the plate, a ball above it and more", [ball, plate, cone, lying], V(0, 0, 1), 28.0, 1),
        ("nothing", [None, Part.Shape()], V(0, 0, 1), 0.0, 0),
    ):
        for keep in (False, True, True):
            before = ep.WORK["meshed"]
            far = ep.farthest(shapes, V(0, 0, 0), way, keep)
            meshed = ep.WORK["meshed"] - before
            _print(
                want - 0.05 <= far <= want + 1e-6, "%s reaches %.3f, not %.3f" % (name, far, want)
            )
            _print(meshed <= most, "%s: %d faces meshed, at most %d" % (name, meshed, most))
        _print(meshed == 0, "%s, measured again: nothing is meshed" % name)
    _print(abs(ep.farthest([plate], V(0, 0, 3), V(0, 0, 1)) - 2.0) < 1e-6, "from inside the plate")
    # (drawn roughly, a round part's box is smaller than the part: it must not be taken for its end)
    for name, shape in (("ball", ball), ("lying cylinder", lying)):
        shape.rotate(shape.CenterOfMass, V(1, 0.02, 0), 25)
        before = ep.farthest([shape.copy()], V(0, 0, 0), V(0, 0, 1))
        rough = shape.copy()
        MeshPart.meshFromShape(
            Shape=rough, LinearDeflection=2.0, AngularDeflection=1.0, Relative=False
        )
        _print(rough.BoundBox.ZMax < before - 1e-3, "%s drawn roughly: its box is too small" % name)
        after = ep.farthest([rough], V(0, 0, 0), V(0, 0, 1))
        beside = ep.farthest(
            [Part.makeBox(1, 1, rough.BoundBox.ZMax), rough], V(0, 0, 0), V(0, 0, 1)
        )
        _print(
            abs(before - after) < 1e-9 and abs(beside - after) < 1e-9,
            "%s: as far as before it was drawn (%s, %s, %s)" % (name, before, after, beside),
        )
    _print(
        ep.farthest([plate], V(0, 0, 9), V(0, 0, 1)) == 0.0,
        "from above the plate: it does not go on",
    )


def main():
    reach()
    base = _box(0, 0, 0)
    cases = (
        ("only an edge in common", _box(10, 10, 0), True),
        ("a face in common", _box(0, 0, 10), False),
        ("overlapping", _box(5, 5, 5), False),
        ("apart", _box(20, 0, 0), False),
        ("a corner in common", _box(10, 10, 10), False),
    )
    for name, tool, want in cases:
        _print(eb.beside(base, tool) == want, "beside, %s: %s" % (name, want))
        joined = eb.join_shape(base, tool)
        if want:
            _print(
                len(joined.Solids) == 2 and abs(joined.Volume - 2000.0) < 1e-6,
                "join, %s: the two solids side by side" % name,
            )
        elif name in ("a face in common", "overlapping"):
            _print(len(joined.Solids) == 1, "join, %s: one solid (their union)" % name)
    _print(eb._curve_contact(base, _box(10, 10, 0)), "curve contact along a shared edge")
    _print(not eb._curve_contact(base, _box(20, 0, 0)), "no curve contact when apart")
    # a curve given (a symmetric extrude's profile, inside the solid it sweeps) on the body:
    # a rod lying on the box's top touches it along a line that is no edge of the rod
    rod = Part.makeCylinder(1.0, 10.0, V(0, 5, 11), V(1, 0, 0))
    line = Part.LineSegment(V(0, 5, 10), V(10, 5, 10)).toShape()
    _print(not eb._curve_contact(base, rod), "a rod on the box: none of its edges on it")
    _print(eb._curve_contact(base, rod, [line]), "...the line it lies on, given: contact")
    _print(eb.beside(base, rod, [line]), "...so the rod lies beside the box")
    # two faces that only meet along a line are not on one surface; two that overlap are
    top = base.Faces[5]  # z = 10
    lid = _box(0, 0, 10).Faces[4]  # z = 10 too
    side = _box(10, 0, 0).Faces[0]  # x = 10, meets the base's x = 10 face: same plane
    far = _box(0, 0, 20).Faces[4]
    _print(eb._same_surface(top, lid, 1e-6), "same surface: two faces on z = 10")
    _print(not eb._same_surface(top, far, 1e-6), "not the same surface: z = 10 and z = 20")
    _print(eb._same_surface(base.Faces[1], side, 1e-6), "same surface: two faces on x = 10")
    sphere = Part.makeSphere(5, V(0, 0, 0)).Faces[0]
    ball = Part.makeSphere(5, V(10, 0, 0)).Faces[0]
    _print(
        not eb._same_surface(sphere, ball, 1e-6), "two balls touching at a point: not one surface"
    )
    platter()
    ribs()
    print("beside check done %d" % _count[0], flush=True)


def _platter():
    """A plate like Luca's turntable platter (2026-12-13): angle marks cut near the rim and
    engraved letters with spline walls, so its top face has dozens of holes and the plate
    hundreds of faces."""
    import math

    plate = Part.makeCylinder(100, 34)
    cuts = []
    for i in range(72):  # angle marks
        mark = Part.makeBox(0.8, 6, 1.5, V(-0.4, 88, 32.5))
        mark.rotate(V(0, 0, 0), V(0, 0, 1), i * 5)
        cuts.append(mark)
    for k in range(24):  # letters: closed spline blobs, 1 mm deep
        cx, cy = 40 * math.cos(k * 0.26), 60 * math.sin(k * 0.26)
        points = [
            V(cx + 3 * math.cos(t) * (1 + 0.3 * math.sin(3 * t)), cy + 4 * math.sin(t), 34)
            for t in [j * 2 * math.pi / 9 for j in range(9)]
        ]
        curve = Part.BSplineCurve()
        curve.interpolate(points, PeriodicFlag=True)
        cuts.append(Part.Face(Part.Wire(curve.toShape())).extrude(V(0, 0, -1)))
    plate = plate.cut(Part.makeCompound(cuts)).removeSplitter()
    top = max(
        (f for f in plate.Faces if type(f.Surface).__name__ == "Plane"),
        key=lambda f: f.CenterOfMass.z * 1e6 + f.Area,
    )
    return plate, top


def platter():
    """Extruding the top face of a plate with hundreds of faces must not freeze Fission (Luca's
    platter: the checks took minutes, one point-in-solid test of it 0.17 s, one point-in-face
    test of a letter's wall 1 ms). The answers stay right, the costly tests are few (counted in
    eb.WORK: the same on every machine), and a check that would need more stops at its budget
    with the answer it gives most designs."""

    plate, top = _platter()
    prism = top.extrude(V(0, 0, 5))
    edges = list(top.Edges)
    _print(
        len(plate.Faces) > 300 and len(top.Wires) > 60,
        "platter: %d faces, top face %d wires" % (len(plate.Faces), len(top.Wires)),
    )
    for name, run, want, inside, domain in (
        ("face contact", lambda: eb._face_contact(plate, prism), True, 0, 300),
        ("curve contact", lambda: eb._curve_contact(plate, prism, edges), True, 12, 300),
        ("beside", lambda: eb.beside(plate, prism, edges), False, 12, 300),
    ):
        before = dict(eb.WORK)
        start = work_clock.start()
        got = run()
        took = work_clock.since(start)
        spent = {k: eb.WORK[k] - before.get(k, 0) for k in eb.WORK}
        _print(got == want, "platter, %s: %s" % (name, want))
        _print(
            spent["inside"] <= inside and spent["domain"] <= domain,
            "platter, %s: %d point-in-solid tests (at most %d), %d point-in-face tests (at most %d)"
            % (name, spent["inside"], inside, spent["domain"], domain),
        )
        _print(took < 8.0, "platter, %s: %.2f s (under 8 s; minutes before)" % (name, took))
    # the turntable's base around the platter: its box holds the extrusion's foot, which is
    # in the air over its recess (no costly test for points on none of its faces)
    base = Part.makeBox(240, 240, 35, V(-120, -120, 0)).cut(Part.makeCylinder(102, 10, V(0, 0, 25)))
    for name, run, want, inside in (
        ("curve contact", lambda: eb._curve_contact(base, prism, edges), False, 12),
        ("face contact", lambda: eb._face_contact(base, prism), False, 0),
    ):
        before = dict(eb.WORK)
        got = run()
        spent = eb.WORK["inside"] - before["inside"]
        _print(got == want, "base around the platter, %s: %s" % (name, want))
        _print(
            spent <= inside,
            "base around the platter, %s: %d point-in-solid tests (at most %d)"
            % (name, spent, inside),
        )
    # out of budget: the answer most designs get, at once, no exception
    saved = dict(eb.BUDGET)
    try:
        eb.BUDGET.update(inside=0, domain=0)
        _print(eb.beside(plate, prism, edges) is False, "no budget: beside says no (a plain fuse)")
        _print(eb._face_contact(plate, prism) is True, "no budget: face contact says yes (a Join)")
        _print(eb._curve_contact(plate, prism, edges) is False, "no budget: no curve contact")
    finally:
        eb.BUDGET.clear()
        eb.BUDGET.update(saved)


def _bar():
    """A bar with 40 ribs, some holes and a long bore: more than 200 faces."""
    bar = Part.makeBox(400, 60, 10)
    ribs = [Part.makeBox(6, 30, 5 + i % 5, V(5 + i * 9.5, 10, 10)) for i in range(40)]
    bar = bar.multiFuse(ribs)
    holes = [Part.makeCylinder(1.5 + i % 3, 30, V(12.5 + i * 19, 52, -5)) for i in range(20)]
    bore = Part.makeCylinder(2, 500, V(-5, 5, 5), V(1, 0, 0))
    return bar.cut(Part.makeCompound(holes + [bore])).removeSplitter()


def _points(shape):
    """Places in, on, just beside and outside a shape, the same on every run."""
    import random

    pick = random.Random(180)
    box = shape.BoundBox
    box.enlarge(1)
    found = [
        V(
            *(
                pick.uniform(*ends)
                for ends in ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))
            )
        )
        for _ in range(120)
    ]
    for face in pick.sample(shape.Faces, 25):
        u0, u1, v0, v1 = face.ParameterRange
        on = face.valueAt(pick.uniform(u0, u1), pick.uniform(v0, v1))
        out = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        found += [on] + [on + out * way for way in (0.01, -0.01, 0.001, -0.001)]
    for corner in pick.sample(shape.Vertexes, 10):
        found += [corner.Point, corner.Point + V(0.01, 0.02, 0.03)]
    return found


def ribs():
    """One more rib between the ribs of a bar: every new rib asked the kernel for dozens of points
    (each prepares all faces of the bar: 0.1 s) and for a boolean, 7 s after forty ribs. The
    points are told from the few faces near them now (point_inside), always as the kernel
    does; a tool no face reaches needs no boolean."""
    from fission180 import point_inside

    bar = _bar()
    plate, _top = _platter()
    turned = bar.copy()
    turned.rotate(V(1, 2, 3), V(1, 2, 3), 37)
    for name, shape, least in (
        ("a bar with ribs", bar, 0.75),
        ("the bar mirrored", bar.mirror(V(0, 0, 0), V(1, 0, 0)), 0.75),
        ("the bar turned", turned, 0.75),
        ("the platter with its spline letters", plate, 0.6),
    ):
        points = _points(shape)
        told, wrong = 0, []
        for p in points:
            mine = point_inside.state(shape, p)
            if mine is None:
                continue
            told += 1
            want = (
                "in"
                if shape.isInside(p, 1e-7, False)
                else ("on" if shape.isInside(p, 1e-7, True) else "out")
            )
            if mine != want:
                wrong.append((tuple(p), mine, want))
        _print(not wrong, "points of %s: told as the kernel does %s" % (name, wrong[:3]))
        _print(
            told >= least * len(points), "points of %s: %d of %d told" % (name, told, len(points))
        )
    rib = Part.makeBox(3, 10, 6, V(11.2, 20, 10))  # (in the gap between two ribs)
    inside = Part.makeBox(3, 10, 6, V(11.2, 20, 2))
    before = dict(eb.WORK)
    _print(eb.beside(bar, rib, rib.Edges) is False, "one more rib: not beside, but on the bar")
    _print(eb._shared_volume(bar, rib) == 0.0, "one more rib shares no volume with the bar")
    _print(eb._shared_volume(bar, inside) == inside.Volume, "a block in the bar shares all of its")
    halfway = Part.makeBox(3, 10, 6, V(11.2, 20, 7))
    _print(abs(eb._shared_volume(bar, halfway) - 90) < 1e-6, "a block halfway in shares its half")
    spent = eb.WORK["inside"] - before["inside"]
    _print(spent == 0, "one more rib: the kernel is asked for %d points (21 before)" % spent)


if __name__ == "__main__":
    main()
