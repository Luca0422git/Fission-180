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
F  Decal: what is drawn covers the picture's own area, once. On a round side of radius 20 at
   every 30 degrees (a thin stripe of the picture was on the far side too), moved round by any
   X Distance (it was cut off at the far side and gone at 90 mm), turned, flipped, almost all
   the way round, on a hole's wall; on top of a box rounded all over (it was on the bottom too).
G  A look on a face stays on it, as in Fusion: a hole drilled through its middle, the part made
   taller and shorter, a slot that cuts the face in two (both halves), a fillet on its edge, on
   a box and on an extruded sketch (it went back to the body's look); one half given another
   look, taken away again; the whole face cut off: no other face takes it; the same after a
   save and open; undone and redone; a look stored before (a point only) is still found.
H  A material's density typed as "nan", "inf" or 1e400 is refused; "0,5" is 0.5.
I  Properties: the bounding box of round and spline bodies is the body's, also once the window
   has shown it (a cylinder of 20 mm read 19.85 wide: the box of its display triangles).
J  The read-out at the corner of the view gives what Measure gives: a round side's Loop Length
   without the line where it closes on itself (82.832 for 62.832), two pointed cones' distance,
   the angle of a shaft against a slanted face.
K  A painted face is painted on a copy too: a pasted occurrence of its component, a Create Copy
   turned over, a copy of that copy; the original made taller: they follow. A body split in
   two: both pieces keep the paint, also made taller; a piece split again too.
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


def _red_picture(folder):
    import os
    import struct
    import zlib

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = b"".join(b"\0" + b"\xff\0\0" * 40 for _ in range(20))
    path = os.path.join(folder, "red.png")
    with open(path, "wb") as handle:
        handle.write(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 40, 20, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows))
            + chunk(b"IEND", b"")
        )
    return path


def _f_decals():
    import tempfile

    from fission180 import decal

    folder = tempfile.mkdtemp()
    picture = _red_picture(folder)

    def lay(name, shape, wanted, at):
        body = _body(App.newDocument(name), name, shape)
        faces = [i for i, f in enumerate(body.Shape.Faces, 1) if wanted(f)]
        return body, "Face%d" % faces[0], decal.make(body, "Face%d" % faces[0], at, picture, (40, 20))

    def covers(obj, what):
        obj.recompute()
        want = obj.BaseWidth * obj.ScaleX * obj.BaseHeight * obj.ScaleY
        _is(decal.covered_area(obj) / want, 1.0, "F %s: drawn / the picture's area" % what, 2e-3)

    def is_round(face):
        return type(face.Surface).__name__ == "Cylinder"

    try:
        body, name, obj = lay("Shaft", Part.makeCylinder(20, 60), is_round, V(20, 0, 30))
        for degrees in range(0, 360, 30):
            a = math.radians(degrees + 0.7)
            at = V(20 * math.cos(a), 20 * math.sin(a), 30)
            covers(decal.make(body, name, at, picture, (40, 20)), "on a shaft at %d" % degrees)
        for dx in (30, 55, 62.8, 90, 126, -50):
            decal.set_options(obj, dx=dx)
            covers(obj, "moved round by %g" % dx)
        decal.set_options(obj, dx=0, angle=30, flip_h=True)
        covers(obj, "turned and flipped")
        decal.set_options(obj, dx=20, angle=0, scale_x=0.99 * 2 * math.pi * 20 / obj.BaseWidth)
        covers(obj, "almost all the way round")
        bored = Part.makeBox(80, 80, 60).cut(Part.makeCylinder(20, 60, V(40, 40, 0)))
        covers(lay("Bored", bored, is_round, V(60, 40, 30))[2], "on a hole's wall")
        block = Part.makeBox(80, 80, 60)
        block = block.makeFillet(5, block.Edges)
        _body_, _name, obj = lay(
            "Rounded",
            block,
            lambda f: f.CenterOfMass.z > 59.99 and type(f.Surface).__name__ == "Plane",
            V(40, 40, 60),
        )
        covers(obj, "on top of a box rounded all over")
        decal.set_options(obj, scale_x=3, scale_y=3)
        obj.recompute()
        low = min(p.z for p in obj.MeshPoints)
        _print(low > 54.9, "F a picture bigger than that box stays on what faces it: %.3f" % low)
    finally:
        for doc_name in ("Shaft", "Bored", "Rounded"):
            if doc_name in App.listDocuments():
                App.closeDocument(doc_name)


def _face_at(step, x, y, z):
    at = Part.Vertex(V(x, y, z))
    return [
        "Face%d" % i for i, f in enumerate(step.Shape.Faces, 1) if f.distToShape(at)[0] < 1e-6
    ][0]


def _painted(body, step):
    """{(middle of the face): its look's label} of the faces with a look of their own."""
    from fission180 import appearance, appearance_faces

    found = appearance_faces.looks(body, appearance.get(body)["faces"])[step.Name]
    out = {}
    for face, look in zip(step.Shape.Faces, found):
        if look:
            c = face.CenterOfMass
            out[(round(c.x, 1), round(c.y, 1), round(c.z, 1))] = look["label"]
    return out


def _g_face_looks():
    import json
    import os
    import tempfile

    import Sketcher

    from fission180 import appearance as looks

    red = dict(looks.custom((1, 0, 0)), label="red")
    blue = dict(looks.custom((0, 0, 1)), label="blue")
    side = "blue"

    def cut(body, kind, name, at, **sizes):
        step = body.newObject("PartDesign::Subtractive" + kind, name)
        for prop, value in sizes.items():
            setattr(step, prop, value)
        step.Placement.Base = V(*at)
        body.Document.recompute()
        return step

    for kind in ("box", "extrude"):
        doc = App.newDocument("HuntLooks")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        if kind == "box":
            base, height = body.newObject("PartDesign::AdditiveBox", "Base"), "Height"
            base.Length, base.Width, base.Height = 40, 30, 10
        else:
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            corners = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
            for i in range(4):
                sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
            for i in range(4):
                sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
            base, height = body.newObject("PartDesign::Pad", "Base"), "Length"
            base.Profile, base.Length = sketch, 10
        doc.recompute()

        def shows(step, want, what):
            got = _painted(body, step)
            _print(got == want, "G %s: %s: %s" % (kind, what, got))

        doc.openTransaction("Looks")
        looks.set_faces(body, base, [_face_at(base, 5, 5, 10)], red)
        looks.set_faces(body, base, [_face_at(base, 40, 15, 5)], blue)
        doc.commitTransaction()
        first = {(20, 15, 10): "red", (40, 15, 5): side}
        shows(base, first, "the top red, a side blue")
        doc.undo()
        shows(base, {}, "undone")
        doc.redo()
        shows(base, first, "redone")
        hole = cut(body, "Cylinder", "Hole", (20, 15, -5), Radius=4, Height=60)
        shows(hole, first, "a hole through the middle of the top")
        setattr(base, height, 14)
        doc.recompute()
        taller = {(20, 15, 14): "red", (40, 15, 7): side}
        shows(base, taller, "made taller")
        shows(hole, taller, "made taller, after the hole")
        if kind == "box":
            base.Length = 15
            hole.Placement.Base = V(7.5, 15, -5)
            doc.recompute()
            shows(hole, {(7.5, 15, 14): "red", (15, 15, 7): side}, "made shorter")
            base.Length = 40
            hole.Placement.Base = V(20, 15, -5)
        slot = cut(body, "Box", "Slot", (17, -5, 10), Length=6, Width=60, Height=50)
        halves = {(8.4, 15, 14): "red", (31.6, 15, 14): "red", (40, 15, 7): side}
        shows(slot, halves, "a slot across the top: both halves")
        left = _face_at(slot, 2, 2, 14)
        looks.set_faces(body, slot, [left], blue)
        one_blue = dict(halves)
        one_blue[(8.4, 15, 14)] = "blue"
        shows(slot, one_blue, "one half blue")
        gone = looks.remove_faces(body, slot, [left])
        _print(gone == 1, "G %s: that half cleared: %d look" % (kind, gone))
        shows(slot, {k: v for k, v in halves.items() if k[0] != 8.4}, "the other half red still")
        path = os.path.join(tempfile.mkdtemp(), "looks.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        body, base, slot = (doc.getObject(n) for n in ("Body", "Base", "Slot"))
        setattr(base, height, 16)
        doc.recompute()
        shows(slot, {(31.6, 15, 16): "red", (40, 15, 8): side}, "saved, opened, made taller")
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        edges = [
            "Edge%d" % i
            for i, e in enumerate(slot.Shape.Edges, 1)
            if (e.CenterOfMass - V(40, 15, 16)).Length < 1e-6
        ]
        fillet.Base, fillet.Radius = (slot, edges), 2
        doc.recompute()
        shows(fillet, {(30.6, 15, 16): "red", (40, 15, 7): side}, "a fillet between the two")
        off = cut(body, "Box", "Off", (-10, -10, 8), Length=100, Width=100, Height=50)
        shows(off, {(40, 15, 4): side}, "the red face all cut off")
        data = json.loads(body.Fission180Appearance)
        for entry in data["faces"]:
            for key in ("step", "name", "was"):
                entry.pop(key, None)
        body.Fission180Appearance = json.dumps(data)
        kept = {e["look"]["label"] for e in data["faces"] if e["look"]["label"] == side}
        got = _painted(body, slot).get((40, 15, 8))
        _print(kept == {side} and got == side, "G %s: stored the old way: still %s" % (kind, got))
        App.closeDocument(doc.Name)


def _h_density():
    from fission180 import material

    for text in ("nan", "inf", "1e400", "-1", "0", "", "heavy"):
        try:
            material._checked_density(text)
            _print(False, "H a density of %r was taken" % text)
        except material.MaterialError:
            _print(True, "H a density of %r is refused" % text)
    _is(material._checked_density("0,5"), 0.5, "H 0,5")


def _i_properties():
    import MeshPart

    from fission180 import properties_core, properties_ui

    curve = Part.BSplineCurve()
    curve.interpolate([V(0, 0, 0), V(10, 14, 0), V(20, 3, 0), V(30, 16, 0), V(40, 0, 0)])
    last = curve.LastParameter
    top = max(curve.value(last * i / 20000.0).y for i in range(20001))
    wall = Part.Wire([curve.toShape(), Part.makeLine(V(40, 0, 0), V(0, 0, 0))])
    for name, shape, want in (
        ("cylinder", Part.makeCylinder(10, 30), (20.0, 20.0, 30.0)),
        ("ball", Part.makeSphere(10), (20.0, 20.0, 20.0)),
        ("ring", Part.makeTorus(20, 5), (50.0, 50.0, 10.0)),
        ("spline wall", Part.Face(wall).extrude(V(0, 0, 5)), (40.0, top, 5.0)),
    ):
        doc = App.newDocument("HuntProperties")
        try:
            body = _body(doc, name, shape)
            for when in ("as made", "once shown"):
                if when == "once shown":  # the triangles the window draws, on the shape
                    MeshPart.meshFromShape(
                        Shape=body.Shape, LinearDeflection=0.2, AngularDeflection=0.5
                    )
                size = properties_core.combine(properties_ui.measure(body))["size"]
                worst = max(abs(a - b) for a, b in zip(size, want))
                _is(worst, 0.0, "I %s %s: size %s, off by" % (name, when, size), 1e-4)
        finally:
            App.closeDocument(doc.Name)


def _j_readout():
    from fission180 import measure as m
    from fission180 import properties_readout_ui as readout

    doc = App.newDocument("HuntReadout")
    try:
        shaft = _body(doc, "Shaft", Part.makeCylinder(5, 10))
        side = [
            "Face%d" % i
            for i, f in enumerate(shaft.Shape.Faces, 1)
            if type(f.Surface).__name__ == "Cylinder"
        ][0]
        shown = dict(readout.measure([(shaft, side)], doc))
        _print(shown.get("Loop Length") == "62.8319 mm", "J a round side: %r" % (shown,))
        place = App.Placement(V(40, 0, 0), App.Rotation(V(0, 1, 0), 30))
        slanted = Part.makeBox(10, 10, 10).transformed(place.toMatrix(), True)
        block = _body(doc, "Block", slanted)
        for i, face in enumerate(block.Shape.Faces, 1):
            name = "Face%d" % i
            two = [m.entity(shaft, side), m.entity(block, name)]
            want = m.relation(*two)
            shown = dict(readout.measure([(shaft, side), (block, name)], doc))
            angle = float(shown.get("Angle", "0 deg").split()[0])
            distance = float(shown["Distance"].split()[0])
            _is(angle, want["angle"], "J the shaft and %s, angle" % name, 1e-3)
            _is(distance, want["distance"], "J the shaft and %s, distance" % name, 1e-3)
    finally:
        App.closeDocument(doc.Name)


def _k_copies():
    from fission180 import appearance as looks
    from fission180 import components, instances, move

    doc = App.newDocument("HuntCopies")
    try:
        wheel = components.new_component(doc, "Wheel")
        body = components.new_body_in(doc, wheel, "Body1")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        hole = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = 4, 60, V(20, 15, -5)
        body.Tip = hole
        doc.recompute()
        red = dict(looks.custom((1, 0, 0)), label="red")
        looks.set_faces(body, hole, [_face_at(hole, 5, 5, 10)], red)
        pasted = instances.make_instance(
            wheel, placement=App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
        )
        turned = move._copy(body, "Copy")
        turned.Movement = App.Placement(V(0, 0, 50), App.Rotation(V(1, 0, 0), 180))
        doc.recompute()
        again = move._copy(move.copy_body(turned), "Copy")
        doc.recompute()
        copies = [
            ("a pasted occurrence", instances.copy_features(pasted)[0][1]),
            ("a copy turned over", move.copy_body(turned)),
            ("a copy of the copy", move.copy_body(again)),
        ]
        for height in (10, 14):
            box.Height = height
            doc.recompute()
            for what, copy in copies:
                top = 50 - height if "over" in what or "of the" in what else height
                y = -15 if top != height else 15
                got = _painted(copy, copy.Tip)
                _print(got == {(20, y, top): "red"}, "K %s, %d high: %s" % (what, height, got))
    finally:
        App.closeDocument(doc.Name)


def _k_pieces():
    from fission180 import appearance as looks
    from fission180 import split

    doc = App.newDocument("HuntPieces")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        doc.recompute()
        red = dict(looks.custom((1, 0, 0)), label="red")
        looks.set_faces(body, box, [_face_at(box, 5, 5, 10)], red)

        def cut_at(owner, x):
            plane = owner.newObject("PartDesign::Plane", "Cut")
            plane.Placement = App.Placement(V(x, 0, 0), App.Rotation(V(0, 1, 0), 90))
            doc.recompute()
            made = split.build({"body": owner, "tools": [(plane, "")]})
            doc.recompute()
            return split.piece_bodies(made)[0]

        def left(owner):
            return min(f.BoundBox.XMin for f in owner.Tip.Shape.Faces)

        other = cut_at(body, 16)
        for height in (10, 14):
            box.Height = height
            doc.recompute()
            for owner in (body, other):
                want = {(8, 15, height) if left(owner) < 1 else (28, 15, height): "red"}
                got = _painted(owner, owner.Tip)
                _print(got == want, "K a piece, %d high: %s" % (height, got))
        half = body if left(body) > 1 else other
        for owner in (half, cut_at(half, 30)):
            want = {(23, 15, 14) if left(owner) < 20 else (35, 15, 14): "red"}
            got = _painted(owner, owner.Tip)
            _print(got == want, "K a piece split again: %s" % got)
    finally:
        App.closeDocument(doc.Name)


def main():
    for part in (_a_endless, _b_cones, _b_two_cones, _c_interference, _d_draft, _e_trails, _f_decals, _g_face_looks, _h_density, _i_properties, _j_readout, _k_copies, _k_pieces):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s stopped: %s %s" % (part.__name__, exc, traceback.format_exc()[-400:]))
    print("hunt check done %d" % _checks["n"], flush=True)
