# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the reports of the solid modelling hunts still listed as open (2026-12-22), one case each,
in real FreeCAD without a window. Prints "solid lists check BAD <what>" for every failed check and
"solid lists check done <n>" at the end; run by Fission180Tests/unit/test_solid_open_lists_freecad.py.

mass      a round part scaled by different factors: volume and area measured right (they were
          0.9 % off: slabs along the seam cut nothing)
turn      a circular pattern whose angle follows a parameter: 400 degrees go once round
closed    Pattern on Path round a whole circle, Extent: evenly round, no copy on the original
ai hole   the AI's Hole drills every shown body in its way, or the ones named
size      how big a component is (joints.part_size), from its bodies
left out  copies left out stay the same ones when a quantity changes, also by a parameter
"""

import math
import re

import FreeCAD as App
import Part

V = App.Vector
TAG = "solid lists check"
_done = [0]


def check(what, ok, seen=""):
    _done[0] += 1
    print("%s %s %s: %s" % (TAG, "ok" if ok else "BAD", what, seen), flush=True)
    return ok


def near(a, b, rel=1e-6):
    return abs(a - b) <= rel * max(1.0, abs(b))


def mass():
    from fission180 import mass_exact, scale

    for name, shape in (
        ("cylinder", Part.makeCylinder(10, 20)),
        ("cone", Part.makeCone(10, 4, 20)),
        ("ball", Part.makeSphere(10)),
    ):
        made = scale.scaled(shape, V(), [0.5, 2.0, 1.0])
        check("mass: the volume of an oval %s" % name, near(mass_exact.volume(made), shape.Volume, 2e-5),
              (mass_exact.volume(made), shape.Volume, "FreeCAD's own", made.Volume))
        solid = made.Solids[0]
        check("mass: and in its properties", near(mass_exact.solid_properties(solid)["volume"], shape.Volume, 2e-5))
        if name == "cylinder":
            # (Ramanujan's perimeter of the 5 x 20 ellipse: right to 1e-6 here)
            h = (15.0 / 25.0) ** 2
            round_ = math.pi * 25 * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
            want = 2 * math.pi * 5 * 20 + 20 * round_
            check("mass: its area", near(mass_exact.area(made), want, 1e-4), (mass_exact.area(made), want))


def _plate(name):
    from fission180 import bodies, parameters

    doc = App.newDocument(name)
    body = bodies.new_body(doc, "Body1")
    box = body.newObject("PartDesign::AdditiveBox", "Plate")
    box.Length, box.Width, box.Height = 200, 200, 5
    box.Placement.Base = V(-100, -100, 0)
    pin = body.newObject("PartDesign::AdditiveCylinder", "Pin")
    pin.Radius, pin.Height = 2, 10
    pin.Placement.Base = V(60, 0, 0)
    doc.recompute()
    return doc, body, pin, parameters


def _pins(body):
    """Where the pins stand, by the middles of their tops."""
    tops = [f.CenterOfMass for f in body.Shape.Faces if abs(f.CenterOfMass.z - 10) < 1e-6]
    return sorted((round(p.x, 3), round(p.y, 3)) for p in tops)


def _axis(body, role):
    return next(o for o in body.Origin.OriginFeatures if o.Role == role)


def turn():
    from fission180 import pattern

    for kind in ("angle", "symmetric"):
        doc, body, pin, parameters = _plate("Turn" + kind)
        parameters.add_user(doc, "around", "deg", "90 deg")
        options = dict(
            pattern_type="features", objects=[(pin, "")], axis=(_axis(body, "Z_Axis"), ""), quantity=4,
            circular_type=kind, angle=90.0, expressions={"angle": "around"},
        )
        made = pattern.build("circular", options)
        doc.recompute()
        count = 4 if kind == "angle" else 7
        check("turn: %s, 90 degrees" % kind, len(_pins(body)) == count, _pins(body))
        parameters.set_user(doc, "around", "400 deg")
        doc.recompute()
        want = {"angle": [(-60, 0), (0, -60), (0, 60), (60, 0)],
                "symmetric": [(-30, -51.962), (-30, 51.962), (60, 0)]}[kind]
        pins = _pins(body)
        ok = made.isValid() and len(pins) == len(want) and all(
            min(math.dist(a, b) for b in pins) < 0.01 for a in want)
        check("turn: %s, 400 is once round" % kind, ok, pins)
        App.closeDocument(doc.Name)


def closed():
    from fission180 import pattern

    doc, body, pin, _p = _plate("Closed")
    sketch = body.newObject("Sketcher::SketchObject", "Path")
    sketch.addGeometry(Part.Circle(V(), V(0, 0, 1), 60))
    doc.recompute()
    total = 2 * math.pi * 60
    for sign in (1, -1):
        options = dict(
            pattern_type="features", objects=[(pin, "")], path=(sketch, "Edge1"), quantity=6,
            distance=sign * round(total, 2), distribution="extent",
        )
        made = pattern.build("path", options)
        doc.recompute()
        pins = _pins(body)
        want = sorted((round(60 * math.cos(k * math.pi / 3), 3), round(60 * math.sin(k * math.pi / 3), 3)) for k in range(6))
        ok = len(pins) == 6 and all(math.dist(a, b) < 0.01 for a, b in zip(pins, want))
        check("closed: six evenly round (%d)" % sign, ok, pins)
        pattern.remove(made)
        doc.recompute()
    App.closeDocument(doc.Name)


def left_out():
    from fission180 import pattern

    doc, body, pin, parameters = _plate("LeftOut")
    pin.Placement.Base = V(-60, -60, 0)
    parameters.add_user(doc, "rows", "", "3")
    x, y = _axis(body, "X_Axis"), _axis(body, "Y_Axis")
    options = dict(
        pattern_type="features", objects=[(pin, "")], direction=(x, ""), direction2=(y, ""), quantity=3, quantity2=3,
        distance=20.0, distance2=20.0, distribution="spacing", suppressed=[3],  # column 1, row 1
        expressions={"quantity2": "rows"},
    )
    made = pattern.build("rectangular", options)
    doc.recompute()
    gone = (-40.0, -40.0)
    check("left out: the middle one", len(_pins(body)) == 8 and gone not in _pins(body), _pins(body))
    for rows in (4, 2, 3):
        parameters.set_user(doc, "rows", str(rows))
        doc.recompute()
        pins = _pins(body)
        check("left out: %s rows by a parameter, the same one" % rows,
              len(pins) == 3 * rows - 1 and gone not in pins, pins)
    kind, options = pattern.read(made)
    options["quantity"] = 5
    options["direction_type2"] = "symmetric"
    pattern.build(kind, options, made)
    doc.recompute()
    pins = _pins(body)
    check("left out: five columns and symmetric, the same one", len(pins) == 5 * 5 - 1 and gone not in pins, pins)
    App.closeDocument(doc.Name)


def ai_hole():
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()

    def run(tool, **args):
        answer = executor.run(tool, args, host)
        if answer["is_error"]:
            check("ai hole: %s" % tool, False, answer["text"][:300])
        found = re.search(r"Its id is '([^']+)'", answer["text"])
        return found.group(1) if found else ""

    for name, given, want in (("AiHoleAuto", False, [1, 1]), ("AiHoleOne", True, [0, 1])):
        run("new_design", name=name)
        doc = App.ActiveDocument
        for low in (-10, 0):  # (the hole goes into the body made last)
            sketch = run("create_sketch", plane="XY", offset=low,
                         geometry=[{"type": "rectangle", "center": [0, 0], "width": 40, "height": 40}])
            plate = run("extrude", profile=sketch, distance=10, operation="new_body")
        extra = {"bodies": [plate]} if given else {}
        run("hole", face={"normal": [0, 0, 1], "count": 1}, at=[0, 0, 10], diameter=6, through_all=True, **extra)
        found = [b for b in doc.Objects if b.TypeId == "PartDesign::Body" and b.Shape.Solids]
        volumes = sorted(round((16000 - b.Shape.Volume) / (math.pi * 90), 4) for b in found)
        check("ai hole: %s" % name, volumes == want, volumes)


def size():
    from fission180 import bodies, components, joints

    doc = App.newDocument("Size")
    part = components.new_component(doc, "Arm")
    body = bodies.new_body(doc, "Body1")
    part.addObject(body)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 300, 20, 20
    doc.recompute()
    want = math.sqrt(300**2 + 2 * 20**2)
    check("size: a component's, for a joint's demo", near(joints.part_size(part), want, 1e-3),
          (joints.part_size(part), want))
    App.closeDocument(doc.Name)


CASES = [mass, turn, closed, left_out, ai_hole, size]


def main():
    for case in CASES:
        try:
            case()
        except Exception:
            import traceback

            check(case.__name__, False, traceback.format_exc())
    print("%s done %d" % (TAG, _done[0]), flush=True)
