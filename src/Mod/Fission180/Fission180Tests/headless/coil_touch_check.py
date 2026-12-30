# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coil's round wire that only touches the part is joined and cut right (coil_touch.py), in real FreeCAD without a window;
run by Fission180Tests/unit/test_coil_touch_freecad.py. Prints "coil touch BAD <what>" for every failed check and
"coil touch done <n>, <failed> failed" at the end.

The right volumes ask no kernel. A section swept round an axis holds 2 pi x turns x (its area x how far its middle is from
the axis) (Pappus), a wire that is round square to itself its own area x its own length, and a wire that touches shares nothing.

  A  wound on a rod as thick as the coil's diameter (Outside), three wires, right- and left-handed, both kinds of round:
     Join: rod and wire, one solid; Cut: the rod as it was. In the rod's skin (Inside): Join: the rod; Cut: the wire less
  B  the same Join and Cut left to OpenCASCADE: wrong (else A shows nothing)
  C  in a bore, against its wall: Join: tube and wire in one solid; Cut: the tube as it was
  D  a flat spiral that lies on a plate: Join: plate and wire in one solid; Cut: the plate as it was
  E  the body turned and moved, the rod's own axis with it: as A
  F  the rod made thinner, thicker (then it does not only touch: left alone) and as it was again; the design saved, opened and computed anew
  K  the wire begins at the rod's rim: up and down it, and away from it; on a rod of 25 from below FreeCAD's own step
     fails before ours is asked: right or refused
  J  a chamfer on the rod made after the coil, while the coil's turns and pitch change
  G  the rod another body than the coil's, a tube round it: Cut in both takes the wire from the tube, nothing from the rod
  H  Intersect: nothing would be left: the rod as it was, and yellow words. No way that is right (none is tried): the
     rod as it was, and yellow words, which go with the next one that is right
  I  nothing else is touched: a wire half in the rod, a square one and a cylinder are not asked, or told apart by their sizes
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import coil, coil_touch, picks, primitive_bodies

V = App.Vector
R, LOW, HIGH = 10.0, -15.0, 35.0  # the rod
ROD = math.pi * R * R * (HIGH - LOW)
WIRES = ((2.5, 2.0, 1.0, True), (5.0, 4.0, 2.0, True), (3.0, 1.5, 1.2, False))  # turns, pitch, thick, right-handed
_count, _bad = [0], [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    _bad[0] += not ok
    print("coil touch %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


def _near(a, b, share=1e-5):
    return abs(a - b) <= share * abs(b)


def _wire(at, wire, square=False):
    """The volume of the wire wound with its middle `at` from the axis."""
    turns, pitch, thick, _right = wire
    around = 2.0 * math.pi * at
    return math.pi * thick * thick / 4.0 * turns * (math.hypot(around, pitch) if square else around)


class Rod:
    """A first step: a cylinder from LOW to HIGH, with a bore when there is one; its seam where `Seam` says."""

    def __init__(self, obj):
        obj.Proxy = self
        for kind, name, value in (("Float", "Radius", R), ("Float", "Bore", 0.0), ("Float", "Seam", 0.0)):
            obj.addProperty("App::Property" + kind, name)
            setattr(obj, name, value)

    def execute(self, obj):
        shape = Part.makeCylinder(obj.Radius, HIGH - LOW, V(0, 0, LOW))
        if obj.Bore:
            shape = shape.cut(Part.makeCylinder(obj.Bore, HIGH - LOW, V(0, 0, LOW)))
        shape.rotate(V(), V(0, 0, 1), obj.Seam)
        obj.Shape = shape


def _rod(doc, name="Body", **sizes):
    body = doc.addObject("PartDesign::Body", name)
    rod = body.newObject("PartDesign::FeaturePython", "Rod")
    Rod(rod)
    for key, value in sizes.items():
        setattr(rod, key, value)
    doc.recompute()
    return body, rod


def _plane(body, role="XY_Plane"):
    return ([one for one in body.Origin.OriginFeatures if one.Role == role][0], "")


def _options(wire, position, operation, body, **more):
    turns, pitch, thick, right = wire
    found = dict(type="rev_pitch", section="circular", section_position=position, diameter=2 * R, revolutions=turns,
                 pitch=pitch, section_size=thick, clockwise=right, operation=operation, **more)
    if operation != "join":
        found["into"] = body.Name
    return dict(coil.DEFAULTS, **found)


def _coil(body, *args, **more):
    step = coil.make(_plane(body), _options(*args, body, **more))
    body.Document.recompute()
    return step


def _is(step, volume, what, solids=1, room=0.0):
    shape = step.Shape
    fine = step.isValid() and shape.isValid() and len(shape.Solids) == solids and (
        _near(shape.Volume, volume) or abs(shape.Volume - volume) <= room)
    _print(fine, what, "%.3f, right %.3f, %d solids, %s" % (shape.Volume, volume, len(shape.Solids), shape.isValid()))


def on_a_rod():
    for seam in (0.0, 37.0):
        for square in (False, True):
            for wire in WIRES:
                thick, said = wire[2], "%g turns %s%s" % (wire[0], "round square to the wire" if square else "", " seam" * bool(seam))
                for place, joined, cut in (
                    ("outside", ROD + _wire(R + thick / 2, wire, square), ROD),
                    ("inside", ROD, ROD - _wire(R - thick / 2, wire, square)),
                ):
                    for operation, volume in (("join", joined), ("cut", cut)):
                        doc = App.newDocument("coil_touch")
                        body, _r = _rod(doc, Seam=seam)
                        step = _coil(body, wire, place, operation, round_wire=square)
                        _is(step, volume, "A: %s, %s, %s" % (place, operation, said))
                        App.closeDocument(doc.Name)


def left_to_opencascade():
    wrong = []
    asleep, coil_touch.put_right = coil_touch.put_right, lambda obj: None
    try:
        for wire in WIRES:
            for operation in ("join", "cut"):
                doc = App.newDocument("coil_touch")
                body, _r = _rod(doc)
                step = _coil(body, wire, "outside", operation)
                right = ROD + (_wire(R + wire[2] / 2, wire) if operation == "join" else 0.0)
                wrong.append(not (step.Shape.isValid() and _near(step.Shape.Volume, right)))
                App.closeDocument(doc.Name)
    finally:
        coil_touch.put_right = asleep
    _print(sum(wrong) >= 4, "B: left to OpenCASCADE it is wrong", wrong)


def in_a_bore():
    wire = WIRES[1]
    tube = ROD * (15.0**2 - R * R) / (R * R)  # (the bore is as wide as the coil)
    for operation, volume in (("join", tube + _wire(R - 1.0, wire)), ("cut", tube)):
        doc = App.newDocument("coil_touch")
        body, _r = _rod(doc, Radius=15.0, Bore=R)
        _is(_coil(body, wire, "inside", operation), volume, "C: in a bore, %s" % operation)
        App.closeDocument(doc.Name)


class Plate:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        obj.Shape = Part.makeBox(100, 100, 4, V(-50, -50, -5))  # (its top 1 below the coil's plane)


def flat_on_a_plate():
    turns, growth, thick = 3.0, 4.0, 2.0
    # (each turn is `growth` further out: its middle is on the average half of that further from the axis)
    middle = R + thick / 2 + growth * turns / 2
    for operation, whole in (("join", 40000.0), ("cut", 40000.0)):
        doc = App.newDocument("coil_touch")
        body = doc.addObject("PartDesign::Body", "Body")
        Plate(body.newObject("PartDesign::FeaturePython", "Plate"))
        doc.recompute()
        options = _options((turns, growth, thick, True), "outside", operation, body, height=0.0)
        step = coil.make(_plane(body), dict(options, type="spiral"))
        doc.recompute()
        wire = math.pi * thick * thick / 4 * 2 * math.pi * middle * turns if operation == "join" else 0.0
        _is(step, whole + wire, "D: a flat spiral on a plate, %s" % operation)
        App.closeDocument(doc.Name)


def turned():
    wire = WIRES[1]
    doc = App.newDocument("coil_touch")
    body, _r = _rod(doc)
    body.Placement = App.Placement(V(30, -20, 7), App.Rotation(V(1, 2, 3), 50))
    doc.recompute()
    _is(_coil(body, wire, "outside", "join"), ROD + _wire(R + 1.0, wire), "E: turned and moved, join")
    App.closeDocument(doc.Name)


def from_the_rim():
    """The wire begins at the rod's rim, on its top or its bottom face, and goes along the rod or away from it, at several
    pitches: one piece each time, also where the smallest hair is not enough. (A coil wound down a rod from its top face
    came out as two pieces in the dialog, and OK refused it.)"""
    for top, height, turns, radius, thick in (
            (True, -20.0, 5.0, R, 2.0), (True, 20.0, 5.0, R, 2.0), (False, 20.0, 5.0, R, 2.0), (True, -20.0, 4.0, R, 2.0),
            (True, -14.0, 5.0, R, 2.0), (True, -30.0, 6.0, R, 2.0), (False, -20.0, 5.0, R, 2.0),
            (True, -20.0, 5.0, 25.0, 3.0), (False, 20.0, 5.0, 25.0, 3.0), (True, -20.0, 5.0, 4.0, 0.5)):
        doc = App.newDocument("coil_touch")
        body = doc.addObject("PartDesign::Body", "Body")
        rod = body.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = radius, 30.0
        doc.recompute()
        face = [i for i, one in enumerate(rod.Shape.Faces, 1) if abs(one.BoundBox.ZMin - 30.0) < 1e-6]
        plane = (rod, "Face%d" % face[0]) if top else _plane(body)
        options = _options((turns, 0.0, thick, True), "outside", "join", body, height=height)
        step = coil.make(plane, dict(options, type="rev_height", diameter=2 * radius))
        doc.recompute()
        around = 2.0 * math.pi * (radius + thick / 2) * turns
        right = math.pi * radius * radius * 30.0 + math.pi * thick * thick / 4 * around
        if not step.isValid():  # (FreeCAD's own join gave up before ours is asked: "Adding the helix failed")
            _print(radius == 25.0 and not top and bool(step.getStatusString()), "K: refused in words, not wrong",
                   step.getStatusString())
            App.closeDocument(doc.Name)
            continue
        # (the wire is up to the last hair nearer to the axis: no more than that much of half its skin)
        room = 1e-5 * right + coil_touch.HAIRS[-1] * math.pi * thick * around / 2
        _is(step, right, "K: from the rim of the %s, radius %g, wire %g, height %g, %g turns" % (
            "top" if top else "bottom", radius, thick, height, turns), room=room)
        App.closeDocument(doc.Name)


def followed():
    wire = WIRES[1]
    all_of_it = ROD + _wire(R + 1.0, wire)
    doc = App.newDocument("coil_touch")
    body, rod = _rod(doc)
    step = _coil(body, wire, "outside", "join")
    _is(step, all_of_it, "F: as it is made")
    rod.Radius = 9.0
    doc.recompute()
    _is(step, ROD * 0.81 + _wire(R + 1.0, wire), "F: the rod thinner: the wire is free of it", solids=2)
    rod.Radius, asked = 11.0, coil_touch._COUNTS["touching"]
    doc.recompute()  # (the wire is half in: FreeCAD's own join)
    _print(coil_touch._COUNTS["touching"] == asked, "F: the rod thicker: the wire does not only touch it")
    rod.Radius = R
    doc.recompute()
    _is(step, all_of_it, "F: the rod as it was")
    folder = tempfile.mkdtemp(prefix="coil_touch_")
    path = os.path.join(folder, "coil.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = [one for one in doc.Objects if coil.is_coil(one)][0]
    _is(step, all_of_it, "F: opened")
    step.touch()
    doc.recompute()
    _is(step, all_of_it, "F: opened and computed anew")
    App.closeDocument(doc.Name)
    os.remove(path)
    os.rmdir(folder)


def step_on_top():
    """A chamfer round the rod's top, made after the coil, keeps its edge while the coil's numbers change."""
    doc = App.newDocument("coil_touch")
    body, _r = _rod(doc)
    step = _coil(body, WIRES[1], "outside", "join")
    top = [i for i, edge in enumerate(step.Shape.Edges, 1)
           if len(edge.Vertexes) == 1 and abs(edge.BoundBox.ZMin - HIGH) < 1e-6 and abs(edge.BoundBox.ZMax - HIGH) < 1e-6]
    chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
    chamfer.Base, chamfer.Size = (step, ["Edge%d" % i for i in top]), 1.0
    doc.recompute()
    # (a corner of 1 x 1, its middle a third of 1 inside the rod's wall)
    off = 0.5 * 2.0 * math.pi * (R - 1.0 / 3.0)
    _is(chamfer, ROD - off + _wire(R + 1.0, WIRES[1]), "J: a chamfer on the rod after it")
    for pitch, turns in ((3.0, 5.0), (3.0, 2.5), (4.0, 5.0)):
        step = coil.build(_plane(body), _options((turns, pitch, 2.0, True), "outside", "join", body), step)
        doc.recompute()
        _is(chamfer, ROD - off + _wire(R + 1.0, (turns, pitch, 2.0, True)), "J: the coil made %g turns of %g" % (turns, pitch))
    App.closeDocument(doc.Name)


def other_body():
    """The rod stands in the bore of another body, a tube, in which the coil's step is: the wire touches both."""
    wire = WIRES[1]
    doc = App.newDocument("coil_touch")
    tube, _t = _rod(doc, "Tube", Radius=15.0, Bore=R)
    rod, _r = _rod(doc, "Loose")
    whole = tube.Shape.Volume
    step = coil.make(_plane(tube), dict(_options(wire, "outside", "cut", tube), **{primitive_bodies.KEY: [tube, rod]}))
    doc.recompute()
    follow = [one for one in rod.Group if isinstance(getattr(one, "Proxy", None), primitive_bodies.PrimitiveFollower)]
    _print(len(follow) == 1 and rod.Tip is follow[0], "G: a step in the rod", [one.Name for one in rod.Group])
    _is(follow[0] if follow else rod, ROD, "G: the rod is as it was")
    _is(step, whole - _wire(R + 1.0, wire), "G: the tube without the wire")
    App.closeDocument(doc.Name)


def nothing_left():
    wire = WIRES[0]
    doc = App.newDocument("coil_touch")
    body, _r = _rod(doc)
    step = _coil(body, wire, "outside", "intersect")
    _is(step, ROD, "H: Intersect: the rod as it was")
    said = getattr(step, coil_touch.WARNING, "")
    _print(said == coil_touch.NOTHING, "H: Intersect: it says why", said)
    App.closeDocument(doc.Name)

    doc = App.newDocument("coil_touch")
    body, _r = _rod(doc)
    hairs, coil_touch.HAIRS = coil_touch.HAIRS, ()
    try:
        step = _coil(body, wire, "outside", "join")
    finally:
        coil_touch.HAIRS = hairs
    _is(step, ROD, "H: no way is right: the rod as it was")
    said = getattr(step, coil_touch.WARNING, "")
    _print(said == coil_touch.SAID % "join", "H: no way is right: it says why", said)
    step.touch()
    doc.recompute()
    _is(step, ROD + _wire(R + wire[2] / 2, wire), "H: right again")
    _print(getattr(step, coil_touch.WARNING, "") == "", "H: the yellow words are gone")
    App.closeDocument(doc.Name)


def nothing_else():
    asked, real, before = [], coil_touch.touches, dict(coil_touch._COUNTS)
    coil_touch.touches = lambda *args: asked.append(args[0].Name) or real(*args)
    doc = App.newDocument("coil_touch")
    try:
        body, _r = _rod(doc)
        boss = body.newObject("PartDesign::AdditiveCylinder", "Boss")
        boss.Radius, boss.Height = 3, 50
        doc.recompute()
        _print(asked == [], "I: a cylinder is not asked", asked)
        _coil(body, WIRES[0], "center", "cut")
        _print(len(asked) >= 1, "I: a coil is asked", asked)
        square = coil.make(_plane(body), dict(_options(WIRES[0], "outside", "join", body), section="square"))
        doc.recompute()
        _print(square.Shape.isValid(), "I: a square wire on the rod")
        _print(coil_touch._COUNTS == before, "I: neither of them is done anew", coil_touch._COUNTS)
    finally:
        coil_touch.touches = real
        App.closeDocument(doc.Name)


def main():
    picks.install()
    for part in (on_a_rod, left_to_opencascade, in_a_bore, flat_on_a_plate, turned, from_the_rim, followed, step_on_top, other_body,
                 nothing_left, nothing_else):
        try:
            part()
        except Exception as exc:
            _print(False, "%s raised" % part.__name__, repr(exc))
    print("coil touch done %d, %d failed" % (_count[0], _bad[0]), flush=True)
