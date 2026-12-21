# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2026-12-21 hunt through INSPECT, without a window: the numbers against geometry worked
out by hand (Fission180Tests/unit/test_look_inspect_hunt_freecad.py runs it).

A  Measure between endless planes and axes that meet far away: 0 where they meet (two planes
   100 mm apart and half a degree out of parallel read 91.273 mm); parallel, skew and crossing
   ones as before.
B  Measure to a cone's side that runs to a point (a drill's tip): the exact distance to a ball
   in 60 positions, and the two points lie that far apart, on the cone and on the ball. Two
   such cones in 200 positions: never longer than between two points of theirs (OpenCASCADE's
   own answer was up to 3 % too long in some).
C  Interference: a body named "Left|Right" keeps its row (the "|" lost it: "the bodies do not
   overlap"); the volume a spline wall shares is the one Measure gives for the same solid.
D  Draft Analysis with the range N .. N on a block drafted exactly N degrees, turned round the
   pull: every wall has enough draft (half of them were red); a wall 0.01 degree short is red.
E  The trail line of a turn is drawn again when only its axis, its centre or its order changes
   (what the view compares left them out: the old arc stayed on the screen).
Prints "hunt check OK|BAD <what>" per check and "hunt check done <n>".
"""

import math
import random

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("hunt check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _is(got, want, what, tol=1e-6):
    _print(got is not None and abs(got - want) < tol, "%s: %r, by hand %r" % (what, got, want))


def _a_endless():
    from fission180 import measure as m

    lean = math.radians(0.5)

    def plane(at, normal=V(0, 0, 1)):
        return m.Entity("plane", point=V(at), direction=normal)

    def axis(at, along):
        return m.Entity("axis", point=V(at), direction=along)

    def distance(a, b, want, what):
        r = m.relation(a, b)
        _is(r["distance"], want, "A " + what)
        p, q = r["points"]
        _is((q - p).Length, want, "A %s, its two points" % what)

    ground = plane(V(0, 0, 0))
    up = axis(V(0, 0, 0), V(0, 0, 1))
    tilted = plane(V(0, 0, 100), V(math.sin(lean), 0, math.cos(lean)))
    distance(ground, tilted, 0.0, "planes that meet 11 m away")
    distance(up, axis(V(100, 0, 0), V(-math.sin(lean), 0, math.cos(lean))), 0.0, "axes likewise")
    falling = axis(V(0, 0, 100), V(math.cos(lean), 0, -math.sin(lean)))
    distance(ground, falling, 0.0, "a plane and an axis")
    distance(falling, ground, 0.0, "an axis and a plane")
    distance(ground, plane(V(5, 5, -25), V(0, 0, -1)), 25.0, "parallel planes")
    distance(up, axis(V(30, 40, 7), V(0, 0, -1)), 50.0, "parallel axes")
    distance(up, axis(V(100, 7, 3), V(1, 0, 0)), 7.0, "skew axes")
    distance(up, axis(V(9, 0, 4), V(1, 0, 0)), 0.0, "crossing axes")
    distance(axis(V(3, 0, 12), V(0, 1, 0)), ground, 12.0, "an axis along a plane")


def _b_cones():
    from fission180 import measure as m

    rng = random.Random(4)
    radius, height = 5.0, 9.0
    worst = apart = off = 0.0
    for _ in range(60):
        cone = Part.makeCone(radius, 0, height)
        turn = App.Rotation(V(*[rng.gauss(0, 1) for _ in "xyz"]), rng.uniform(0, 360))
        cone.Placement = App.Placement(V(*[rng.uniform(-20, 20) for _ in "xyz"]), turn)
        side = [f for f in cone.Faces if type(f.Surface).__name__ == "Cone"][0]
        centre = V(30, rng.uniform(-30, 30), rng.uniform(-30, 30))
        ball = Part.makeSphere(2, centre).Faces[0]
        local = cone.Placement.inverse().multVec(centre)
        r, z = math.hypot(local.x, local.y), local.z
        t = ((r - radius) * -radius + z * height) / (radius**2 + height**2)
        t = max(0.0, min(1.0, t))
        want = math.hypot(r - radius * (1 - t), z - height * t) - 2.0
        for a, b in ((side, ball), (ball, side)):
            found = m.relation(m.Entity("face", shape=a), m.Entity("face", shape=b))
            p, q = found["points"]
            worst = max(worst, abs(found["distance"] - want))
            apart = max(apart, abs((q - p).Length - want))
            for face, point in ((a, p), (b, q)):
                off = max(off, face.distToShape(Part.Vertex(point))[0])
    _is(worst, 0.0, "B the largest error over 120 distances to a pointed cone")
    _is(apart, 0.0, "B ...of the length of the line drawn")
    _is(off, 0.0, "B ...of its ends off the two faces")


def _b_two_cones():
    import numpy

    from fission180 import measure as m

    rng = random.Random(11)
    rings = [
        (5.0 * (1 - j / 24.0) * math.cos(a), 5.0 * (1 - j / 24.0) * math.sin(a), 9.0 * j / 24.0)
        for j in range(25)
        for a in [math.radians(10 * i) for i in range(36)]
    ]
    long = []
    for case in range(200):
        shapes, points = [], []
        for _ in range(2):
            cone = Part.makeCone(5, 0, 9)
            turn = App.Rotation(V(*[rng.gauss(0, 1) for _ in "xyz"]), rng.uniform(0, 360))
            cone.Placement = App.Placement(V(*[rng.uniform(-25, 25) for _ in "xyz"]), turn)
            shapes.append(cone)
            points.append(numpy.array([tuple(cone.Placement.multVec(V(*p))) for p in rings]))
        found = m.relation(*[m.Entity("body", shape=s) for s in shapes])["distance"]
        gaps = ((points[0][:, None] - points[1][None]) ** 2).sum(-1)
        nearest = math.sqrt(float(gaps.min()))
        if found > nearest + 1e-6:
            long.append((case, round(found, 3), round(nearest, 3)))
    _print(not long, "B two pointed cones, longer than between two of their points: %r" % (long,))


def _body(doc, name, shape):
    from fission180 import bodies

    step = doc.addObject("Part::Feature", "Solid")
    step.Shape = shape
    body = doc.addObject("PartDesign::Body", "Body")
    body.BaseFeature = step
    body.Label = name
    doc.recompute()
    return body if bodies.has_solid(body) else None


def _c_interference():
    from fission180 import analysis, measure

    doc = App.newDocument("HuntInterference")
    try:
        left = _body(doc, "Left|Right", Part.makeBox(10, 10, 10))
        right = _body(doc, "B2", Part.makeBox(10, 10, 10, V(5, 0, 0)))
        found = analysis.make_interference(doc, [left, right])
        doc.recompute()
        rows = analysis.results(found)
        _print(
            len(rows) == 1 and rows[0][:2] == ("Left|Right", "B2") and abs(rows[0][2] - 500) < 1e-6,
            "C a body named Left|Right is reported: %r" % (rows,),
        )
        curve = Part.BSplineCurve()
        curve.interpolate([V(0, 0, 0), V(5, 4, 0), V(10, 3, 0), V(16, 6, 0), V(20, 0, 0)])
        base = Part.Wire([curve.toShape(), Part.makeLine(V(20, 0, 0), V(0, 0, 0))])
        wavy = Part.Face(base).extrude(V(0, 0, 12))
        pair = [_body(doc, "Wavy", wavy), _body(doc, "Block", Part.makeBox(40, 40, 40, V(-9, -9, -9)))]
        found = analysis.make_interference(doc, pair)
        doc.recompute()
        rows = analysis.results(found)
        want = dict((n, v) for n, v, _q in measure.properties(measure.Entity("body", shape=wavy)))
        _is(rows[0][2] if rows else None, want["Volume"], "C a spline wall inside a block", 1e-4)
    finally:
        App.closeDocument(doc.Name)


def _d_draft():
    from fission180 import analysis_core as core

    height = 17.3

    def rectangle(inset, z):
        a, b, c = inset, 30 - inset, 20 - inset
        return Part.makePolygon([V(a, a, z), V(b, a, z), V(b, c, z), V(a, c, z), V(a, a, z)])

    for degrees in (0.5, 1, 2, 3, 5):
        kinds, short = set(), set()
        inset = height * math.tan(math.radians(degrees))
        for turn in range(0, 360, 15):
            block = Part.makeLoft([rectangle(0, 0), rectangle(inset, height)], True)
            block.Placement = App.Placement(V(), App.Rotation(V(0, 0, 1), turn))
            for face in block.Faces:
                n = face.normalAt(0, 0)
                if abs(n.z) < 0.9:
                    angle = core.draft_angle(tuple(n), (0, 0, 1))
                    kinds.add(core.draft_class(angle, degrees, degrees))
                    short.add(core.draft_class(angle, degrees + 0.01, degrees + 0.01))
        _print(kinds == {"positive"}, "D walls of exactly %g degrees: %s" % (degrees, sorted(kinds)))
        _print(short == {"vertical"}, "D asked 0.01 more than %g: %s" % (degrees, sorted(short)))


def _e_trails():
    from fission180 import animation_core as core
    from fission180 import animation_view

    board = core.new_storyboard("S")
    act = core.record_transform(board, "A", (0, 0, 0), (0, 0, 1), 90.0, (0, 0, 0), 2.0)
    board["trails"] = ["A"]
    for name, value in (("axis", [1.0, 0.0, 0.0]), ("pivot", [30.0, 0.0, 0.0]), ("order", "mr")):
        before = animation_view._trail_key(None, board)
        act[name] = value
        after = animation_view._trail_key(None, board)
        _print(before != after, "E the trail follows a changed %s" % name)
        _print(after == animation_view._trail_key(None, board), "E ...and is kept otherwise")


def main():
    for part in (_a_endless, _b_cones, _b_two_cones, _c_interference, _d_draft, _e_trails):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s stopped: %s %s" % (part.__name__, exc, traceback.format_exc()[-400:]))
    print("hunt check done %d" % _checks["n"], flush=True)
