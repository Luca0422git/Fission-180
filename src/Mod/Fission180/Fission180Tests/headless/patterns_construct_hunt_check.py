# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2026-12-21 hunt through the patterns, Mirror and CONSTRUCT, without a window
(Fission180Tests/unit/test_patterns_construct_hunt_freecad.py runs it). Every position is
worked out here by hand, never with the code under test.

A  A construction stays where it is on its part when the part is moved and turned (its body or
   its component): an axis and a tangent plane at a clicked point, a plane at an angle, a
   midplane between a face and an origin plane; its dialog reads the clicked point where the
   part stands now, and OK there changes nothing.
B  A distance or an angle that follows a parameter follows its sign too.
C  Change Parameters on a symmetric pattern (linear and circular): the quantity and the
   distance its dialog shows, the copies evenly on both sides after each change; a refused
   change puts everything back; a negative distance keeps its sign.
D  A pattern of bodies and one of components get the number of copies typed there.
E  A formula changed there, or whose parameter was renamed, is what the dialog shows, and OK
   in the dialog keeps it working.
F  Pattern on Path on an arc that crosses the start of its circle starts at the object.
G  A step that leaves the part as it is leaves it where it is, also when the part starts with a
   box placed off the origin: a pattern of quantity 1, one with every copy left out, its
   preview, a Remove step, a failed step, a cut in another body whose own step is gone.
H  A mirror plane, direction, axis or path of another component that stands somewhere else:
   the copies of a body, of a feature and a joined mirror land where the design shows it;
   the parts moved afterwards, OK in the dialog, and put back: still there.
I  Point at Edge and Plane: a circle that lies in the plane is refused (it gave some point of
   the circle); one that crosses it gives the crossing.
J  The AI's pattern_edit: a plain distance or quantity given to a pattern that follows a
   parameter replaces the formula (the formula stayed and the change did nothing).
K  The shading over the picked faces, and of the copies: with the triangles the part is drawn with,
   and the part keeps those (a coil's face was meshed for seconds, 40 times as fine, and stayed so).
Prints "pc check OK|BAD <what>" per check and "pc check done <n>".
"""

import math

import FreeCAD as App
import Part

from fission180 import construct, parameters, pattern

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("pc check %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _box(doc, name, length, width, height, at=(0, 0, 0)):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = length, width, height
    box.Placement = App.Placement(V(*at), App.Rotation())
    doc.recompute()
    return body


def _origin(body, role):
    return next(f for f in body.Origin.OriginFeatures if getattr(f, "Role", "") == role)


def _circle(body, x, y, r, z):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, z), App.Rotation())
    sketch.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r))
    return sketch


def _hole(body, x, y, r, z):
    sketch = _circle(body, x, y, r, z)
    hole = body.newObject("PartDesign::Pocket", "Hole")
    hole.Profile = sketch
    hole.Type = 1
    body.Document.recompute()
    return hole


def _face(shape, test):
    return next("Face%d" % i for i, f in enumerate(shape.Faces, 1) if test(f))


def _round(r):
    return lambda f: f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - r) < 1e-6


def _plate(name):
    """A 200 x 100 x 10 plate about the origin with a hole of radius 1 at (0, 10)."""
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = _box(doc, "Plate", 200, 100, 10, (-100, -50, 0))
    return doc, body, _hole(body, 0, 10, 1, 10)


def _centers(body):
    found = {
        (round(f.Surface.Center.x, 2) + 0.0, round(f.Surface.Center.y, 2) + 0.0)
        for f in body.Shape.Faces
        if _round(1)(f)
    }
    return sorted(found)


def _row(doc, obj, label):
    return next(
        r
        for r in parameters.model_parameters(doc)
        if r["object"] == obj.Name and r["label"] == label
    )


def _change(doc, obj, label, text):
    row = _row(doc, obj, label)
    return parameters.change_checked(
        doc,
        obj,
        row["path"],
        lambda: parameters.set_model(doc, row, text),
        "%s = %s" % (label, text),
    )


# -- A --------------------------------------------------------------------------------------------
def _seat(datum):
    place = datum.Placement
    return place.Base, place.Rotation.multVec(V(0, 0, 1))


def _sits(datum, point, normal):
    at, z = _seat(datum)
    return (at - point).Length < 1e-5 and z.cross(normal).Length < 1e-6


def constructions():
    half = math.sqrt(0.5)
    for holder in ("body", "component"):
        doc = App.newDocument("pcA" + holder)
        body = _box(doc, "Block", 40, 30, 10)
        host = body
        if holder == "component":
            host = doc.addObject("App::Part", "Part")
            host.addObject(body)
        sketch = _circle(body, 20, 15, 5, 10)
        boss = body.newObject("PartDesign::Pad", "Boss")
        boss.Profile = sketch
        boss.Length = 8
        doc.recompute()
        shape = boss.Shape
        top = _face(shape, lambda f: abs(f.CenterOfMass.z - 10) < 1e-6)
        side = _face(shape, lambda f: abs(f.CenterOfMass.x - 40) < 1e-6)
        edge = next(
            "Edge%d" % i
            for i, e in enumerate(shape.Edges, 1)
            if {tuple(round(c, 6) for c in v.Point) for v in e.Vertexes}
            == {(0.0, 0.0, 10.0), (40.0, 0.0, 10.0)}
        )
        wall = _face(shape, _round(5))
        # (datum, where it must stay in its body's own coordinates: a point, a direction)
        made = {
            "axis at a clicked point": (
                construct.make(body, "AxisNormal", [(boss, top)], {}, [V(5, 6, 10)]),
                V(5, 6, 10),
                V(0, 0, 1),
            ),
            "tangent plane at a clicked point": (
                construct.make(body, "TangentPlane", [(boss, wall)], {"angle": 45}, [V(25, 15, 14)]),
                V(20 + 5 * half, 15 + 5 * half, 14),
                V(half, half, 0),
            ),
            "midplane of a face and an origin plane": (
                construct.make(body, "Midplane", [(boss, side), (_origin(body, "YZ_Plane"), "")]),
                None,
                V(1, 0, 0),
            ),
            "plane at an angle": (
                construct.make(body, "PlaneAtAngle", [(boss, edge)], {"angle": 30}),
                None,
                None,
            ),
        }
        doc.recompute()
        first = {what: _seat(item[0]) for what, item in made.items()}
        for what, (datum, point, normal) in made.items():
            _print(
                _sits(datum, point or first[what][0], normal or first[what][1]),
                "%s, %s: made in its place %s" % (holder, what, _seat(datum)),
            )
        for step, move in enumerate(
            (
                App.Placement(V(100, 20, -5), App.Rotation(V(0, 1, 0), 70)),
                App.Placement(V(-30, 4, 9), App.Rotation(V(1, 0, 0), 180)),
            )
        ):
            host.Placement = move
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            for what, (datum, point, normal) in made.items():
                _print(
                    _sits(datum, point or first[what][0], normal or first[what][1]),
                    "%s, %s: on its part after move %d %s" % (holder, what, step, _seat(datum)),
                )
        datum = made["axis at a clicked point"][0]
        key, refs, points, values, formulas = construct.read(datum)
        _print(
            points[0] is not None and (points[0] - move.multVec(V(5, 6, 10))).Length < 1e-6,
            "%s: the dialog reads the click where the part is now %s" % (holder, points),
        )
        datum = made["plane at an angle"][0]  # the part lies upside down now
        ref = construct.read(datum)[1][0]
        _middle_of, line, _length = construct.angle_line(ref)
        axis = construct.turned_axis(datum, line)
        turned = App.Rotation(axis, 30).multVec(construct.zero_normal(ref, line))
        stands = datum.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
        _print(
            (turned - stands).Length < 1e-6,
            "%s: the dialog's angle handle turns the way the plane does" % holder,
        )
        for what, (datum, point, normal) in made.items():
            key, refs, points, values, formulas = construct.read(datum)
            construct.update(datum, key, refs, values, points, formulas)
            doc.recompute()
            _print(
                _sits(datum, point or first[what][0], normal or first[what][1]),
                "%s, %s: OK in its dialog changes nothing %s" % (holder, what, _seat(datum)),
            )
        App.closeDocument(doc.Name)


# -- B, C ----------------------------------------------------------------------------------------
def _linear(body, hole, **more):
    options = {
        "objects": [(hole, "")],
        "direction": (_origin(body, "X_Axis"), ""),
        "quantity": 3,
        "distance": 20.0,
        "distribution": "spacing",
    }
    options.update(more)
    return pattern.build("rectangular", options)


def _turned(*degrees):
    """The hole at (0, 10) turned by each angle about Z."""
    return sorted(
        {
            (
                round(-10 * math.sin(math.radians(a)), 2) + 0.0,
                round(10 * math.cos(math.radians(a)), 2) + 0.0,
            )
            for a in degrees
        }
    )


def signs():
    for distribution, step in (("spacing", 1.0), ("extent", 0.5)):
        doc, body, hole = _plate("pcB" + distribution)
        parameters.add_user(doc, "gap", "mm", "20")
        feature = _linear(body, hole, distribution=distribution, expressions={"distance": "gap"})
        doc.recompute()
        for size in (20, -30, 15, -8):
            parameters.set_user(doc, "gap", str(size))
            doc.recompute()
            want = sorted((size * step * k + 0.0, 10.0) for k in range(3))
            _print(
                _centers(body) == want and "Invalid" not in feature.State,
                "%s that follows gap = %d: %s" % (distribution, size, _centers(body)),
            )
        App.closeDocument(doc.Name)
    doc, body, hole = _plate("pcBturn")
    parameters.add_user(doc, "turn", "deg", "60")
    pattern.build(
        "circular",
        {
            "objects": [(hole, "")],
            "axis": (_origin(body, "Z_Axis"), ""),
            "quantity": 3,
            "angle": 60.0,
            "circular_type": "angle",
            "expressions": {"angle": "turn"},
        },
    )
    for angle in (60, -90, 180):
        parameters.set_user(doc, "turn", str(angle))
        doc.recompute()
        want = _turned(0, angle / 2.0, angle)
        _print(_centers(body) == want, "angle that follows turn = %d: %s" % (angle, _centers(body)))
    App.closeDocument(doc.Name)


def symmetric():
    doc, body, hole = _plate("pcC")
    feature = _linear(body, hole, direction_type="symmetric", distance=10.0)
    doc.recompute()

    def row_of(*xs):
        return [(float(x), 10.0) for x in xs]

    _print(_row(doc, feature, "Quantity")["value"] == 3, "symmetric: Quantity shows 3")
    _change(doc, feature, "Quantity", "4")
    _print(
        _centers(body) == row_of(-30, -20, -10, 0, 10, 20, 30),
        "symmetric: Quantity 4: %s" % _centers(body),
    )
    _change(doc, feature, "Spacing", "12")
    _print(
        _centers(body) == row_of(-36, -24, -12, 0, 12, 24, 36),
        "symmetric: Spacing 12: %s" % _centers(body),
    )
    before = _centers(body)
    for text in ("0", "-2", "2.6", "9000"):
        try:
            said = _change(doc, feature, "Quantity", text)
        except Exception as exc:
            said = str(exc)
        doc.recompute()
        _print(
            bool(said) and _centers(body) == before and "Invalid" not in feature.State,
            "symmetric: Quantity %s refused (%s), nothing changed" % (text, said),
        )
    doc.openTransaction("change")
    _change(doc, feature, "Spacing", "5")
    doc.commitTransaction()
    doc.undo()
    doc.recompute()
    _print(_centers(body) == before, "symmetric: undone %s" % _centers(body))
    App.closeDocument(doc.Name)

    doc, body, hole = _plate("pcCturn")
    feature = pattern.build(
        "circular",
        {
            "objects": [(hole, "")],
            "axis": (_origin(body, "Z_Axis"), ""),
            "quantity": 3,
            "angle": 60.0,
            "circular_type": "symmetric",
        },
    )
    doc.recompute()
    _change(doc, feature, "Angle", "80")
    _print(
        _centers(body) == _turned(-80, -40, 0, 40, 80), "symmetric angle 80: %s" % _centers(body)
    )
    _change(doc, feature, "Quantity", "2")
    _print(_centers(body) == _turned(-80, 0, 80), "symmetric turn of 2: %s" % _centers(body))
    App.closeDocument(doc.Name)

    doc, body, hole = _plate("pcCback")
    feature = _linear(body, hole, distance=-20.0, distribution="extent")
    doc.recompute()
    _print(_row(doc, feature, "Distance")["value"] == -20, "a distance of -20 shows as -20")
    _change(doc, feature, "Distance", "30")
    _print(_centers(body) == row_of(0, 15, 30), "made 30: the other way %s" % _centers(body))
    _change(doc, feature, "Distance", "-10")
    _print(_centers(body) == row_of(-10, -5, 0), "made -10: back %s" % _centers(body))
    App.closeDocument(doc.Name)


# -- D, E ----------------------------------------------------------------------------------------
def copies():
    from fission180 import component_pattern

    for kind in ("bodies", "components"):
        doc = App.newDocument("pcD" + kind)
        doc.UndoMode = 1
        body = _box(doc, "Cube", 10, 10, 10)
        source = body
        if kind == "components":
            from fission180 import components

            source = components.new_component(doc, "Bracket")
            source = source[0] if isinstance(source, tuple) else source
            body = next(iter(components.bodies_in(doc, source)), None) or body
            if body.getParentGeoFeatureGroup() is not source:
                source.addObject(body)
            if not [o for o in body.Group if o.TypeId == "PartDesign::AdditiveBox"]:
                box = body.newObject("PartDesign::AdditiveBox", "Box2")
                box.Length = box.Width = box.Height = 10
            doc.recompute()
        feature = pattern.build(
            "rectangular",
            {
                "pattern_type": kind,
                "objects": [(source, "")],
                "direction": (_origin(body, "X_Axis"), ""),
                "quantity": 3,
                "distance": 20.0,
                "distribution": "spacing",
            },
        )
        doc.recompute()

        def made():
            if kind == "bodies":
                return pattern.copy_bodies(feature)
            return component_pattern.copies(feature)

        for number in (5, 2, 3):
            _change(doc, feature, "Quantity", str(number))
            _print(len(made()) == number - 1, "%s: Quantity %d: %d copies" % (kind, number, len(made())))
        if kind == "bodies":
            at = sorted(round(b.Shape.BoundBox.XMin, 4) for b in made())
            _print(at == [20.0, 40.0], "bodies: the copies at 20 and 40 %s" % at)
        try:
            said = _change(doc, feature, "Quantity", "0")
        except Exception as exc:
            said = str(exc)
        _print(bool(said) and len(made()) == 2, "%s: Quantity 0 refused (%s)" % (kind, said))
        App.closeDocument(doc.Name)


def formulas():
    for kind in ("features", "bodies"):
        doc, body, hole = _plate("pcE" + kind)
        parameters.add_user(doc, "gap", "mm", "20")
        feature = _linear(
            body,
            hole,
            pattern_type=kind,
            objects=[(hole, "")] if kind == "features" else [(body, "")],
            expressions={"distance": "gap"},
        )
        doc.recompute()
        _change(doc, feature, "Spacing", "gap * 2")
        _kind, options = pattern.read(feature)
        _print(
            options["expressions"].get("distance") == "gap * 2" and abs(options["distance"] - 40) < 1e-6,
            "%s: the dialog shows the formula given in Change Parameters %s"
            % (kind, options["expressions"]),
        )
        parameters.rename_user(doc, "gap", "pitch")
        doc.recompute()
        _kind, options = pattern.read(feature)
        _print(
            options["expressions"].get("distance") == "pitch * 2",
            "%s: renamed: the dialog shows the new name %s" % (kind, options["expressions"]),
        )
        feature = pattern.build("rectangular", options, feature)
        parameters.set_user(doc, "pitch", "10")
        doc.recompute()
        _print(
            abs(pattern.read(feature)[1]["distance"] - 20) < 1e-6,
            "%s: after OK it still follows the renamed parameter" % kind,
        )
        App.closeDocument(doc.Name)


# -- F --------------------------------------------------------------------------------------------
def arcs():
    # an arc of radius 50 about the origin, 60 degrees long, the object at its middle (50, 0)
    for first in (-30.0, 330.0):
        doc = App.newDocument("pcF")
        body = _box(doc, "Plate", 200, 200, 10, (-100, -100, 0))
        path = body.newObject("Sketcher::SketchObject", "Path")
        path.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        ring = Part.Circle(V(0, 0, 0), V(0, 0, 1), 50)
        path.addGeometry(
            Part.ArcOfCircle(ring, math.radians(first), math.radians(first + 60.0))
        )
        hole = _hole(body, 50, 0, 1, 10)
        options = pattern.with_defaults(
            {
                "objects": [(hole, "")],
                "path": (path, "Edge1"),
                "quantity": 2,
                "distance": 50 * math.radians(20),
                "distribution": "spacing",
                "direction_type": "symmetric",
            }
        )
        pattern.build("path", options)
        doc.recompute()
        want = sorted(
            (round(50 * math.cos(math.radians(a)), 2), round(50 * math.sin(math.radians(a)), 2) + 0.0)
            for a in (-20, 0, 20)
        )
        _print(_centers(body) == want, "path from %g degrees: %s" % (first, _centers(body)))
        share = pattern.auto_start_point(options)
        _print(abs(share - 0.5) < 1e-6, "path from %g degrees starts at its middle %s" % (first, share))
        App.closeDocument(doc.Name)


# -- G --------------------------------------------------------------------------------------------
class _Fails:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        from fission180 import bodies

        bodies.pass_through(obj)
        raise ValueError("a step that cannot be built")


def stays():
    doc, body, hole = _plate("pcG")

    def there(shape):
        box = shape.BoundBox
        return abs(box.XMin + 100) < 1e-6 and abs(box.YMin + 50) < 1e-6 and _centers(body) == [(0.0, 10.0)]

    parameters.add_user(doc, "n", "", "2")
    feature = _linear(body, hole, expressions={"quantity": "n"})
    parameters.set_user(doc, "n", "1")
    doc.recompute()
    _print(there(body.Shape), "a pattern of 1 leaves the part in its place %s" % body.Shape.BoundBox)
    _kind, options = pattern.read(feature)
    options.update(quantity=3, suppressed=[0, 1], expressions={})
    feature = pattern.build("rectangular", options, feature)
    doc.recompute()
    _print(there(body.Shape), "every copy left out: the part in its place")
    options["suppressed"] = [0]
    feature = pattern.build("rectangular", options, feature)
    pattern.set_light(feature, True)
    feature.touch()
    doc.recompute()
    _print(there(body.Shape), "the preview: the part in its place")
    pattern.set_light(feature, False)
    pattern.remove(feature)
    from fission180 import extrude_bodies, primitive_bodies

    for name, make in (
        ("Remove", _remove_step),
        ("a failed step", _Fails),
        ("an extrude's cut in another body, its extrude gone,", extrude_bodies.ExtrudeFollower),
        ("a box's cut in another body, its box gone,", primitive_bodies.PrimitiveFollower),
    ):
        step = body.newObject("PartDesign::FeaturePython", "Step")
        make(step)
        doc.recompute()
        box = step.Shape.BoundBox
        _print(abs(box.XMin + 100) < 1e-6 and abs(box.YMin + 50) < 1e-6, "%s in its place %s" % (name, box))
        body.removeObject(step)
        doc.removeObject(step.Name)
    App.closeDocument(doc.Name)


def _remove_step(step):
    from fission180 import remove

    remove.RemoveFeature(step)


# -- H --------------------------------------------------------------------------------------------
def _middle(shape):
    total, at = 0.0, V()
    for solid in shape.Solids:
        at += solid.CenterOfMass * solid.Volume
        total += solid.Volume
    return at * (1.0 / total)


def other_component():
    from fission180 import bodies

    here = App.Placement(V(5, 6, 7), App.Rotation(V(0, 0, 1), 30))
    there = App.Placement(V(80, 0, 0), App.Rotation(V(0, 0, 1), 90))
    away = App.Placement(V(-9, 2, 3), App.Rotation(V(1, 1, 0), 45))
    doc = App.newDocument("pcH")
    parts = []
    for name, place in (("A", here), ("Z", there)):
        part = doc.addObject("App::Part", name)
        body = _box(doc, name + "Body", 10, 10, 10)
        part.addObject(body)
        part.Placement = place
        parts.append((part, body))
    (part, body), (other, far) = parts
    sketch = _circle(body, 3, 3, 1, 10)
    boss = body.newObject("PartDesign::Pad", "Boss")
    boss.Profile = sketch
    boss.Length = 2
    path = far.newObject("Sketcher::SketchObject", "Path")
    path.addGeometry(Part.LineSegment(V(0, 0, 0), V(50, 0, 0)))
    doc.recompute()
    middle, top = _middle(bodies.global_shape(body)), here.multVec(V(3, 3, 11))
    # the other component's own axes, in the design: its X runs along Y, its YZ plane is y = 0
    wall = _face(far.Tip.Shape, lambda f: abs(f.CenterOfMass.x) < 1e-6)
    up = {"quantity": 2, "distance": 30.0, "distribution": "spacing"}
    cases = (
        ("mirror", "plane", (_origin(far, "YZ_Plane"), ""), lambda p: V(p.x, -p.y, p.z)),
        ("mirror", "plane", (far.Tip, wall), lambda p: V(p.x, -p.y, p.z)),
        ("rectangular", "direction", (_origin(far, "X_Axis"), ""), lambda p: p + V(0, 30, 0)),
        ("circular", "axis", (_origin(far, "Z_Axis"), ""), lambda p: V(160 - p.x, -p.y, p.z)),
        ("path", "path", (path, "Edge1"), lambda p: p + V(0, 30, 0)),
    )

    def recompute():
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()

    for kind, key, ref, move in cases:
        for how in ("bodies", "features", "join") if kind == "mirror" else ("bodies", "features"):
            options = dict(up, **{key: ref})
            options["pattern_type"] = "features" if how == "features" else "bodies"
            options["operation"] = "join" if how == "join" else "new_body"
            options["objects"] = [(boss if how == "features" else body, "")]
            feature = pattern.build(kind, options)
            doc.recompute()

            def right():
                if how == "bodies":
                    made = _middle(bodies.global_shape(pattern.copy_bodies(feature)[0]))
                    return (made - move(middle)).Length < 1e-4
                want = move(top)
                return any(
                    math.hypot(f.Surface.Center.x - want.x, f.Surface.Center.y - want.y) < 1e-4
                    for f in bodies.global_shape(body).Faces
                    if _round(1)(f)
                )

            first = right()
            part.Placement, other.Placement = away, here
            recompute()
            _kind, options = pattern.read(feature)
            feature = pattern.build(kind, options, feature)
            doc.recompute()
            part.Placement, other.Placement = here, there
            recompute()
            _print(
                first and right(),
                "%s of %s by another component's %s: made %s, after moves %s"
                % (kind, how, ref[0].Name, first, right()),
            )
            pattern.remove(feature)
            doc.recompute()
    App.closeDocument(doc.Name)


# -- I --------------------------------------------------------------------------------------------
def curve_in_plane():
    doc = App.newDocument("pcI")
    body = _box(doc, "Block", 40, 30, 10)
    sketch = _circle(body, 0, 0, 5, 0)
    doc.recompute()
    try:
        construct.compute("PointEdgePlane", [(sketch, "Edge1"), (_origin(body, "XY_Plane"), "")])
        said = ""
    except construct.ConstructError as exc:
        said = str(exc)
    _print("lies in the plane" in said, "a circle in the plane is refused (%s)" % said)
    place = construct.compute(
        "PointEdgePlane", [(sketch, "Edge1"), (_origin(body, "XZ_Plane"), "")]
    )
    _print((place.Base - V(5, 0, 0)).Length < 1e-6, "a circle across it: %s" % place.Base)
    App.closeDocument(doc.Name)


# -- J --------------------------------------------------------------------------------------------
def ai_edit():
    import types

    from fission180.ai.ops import pattern_ops

    doc, body, hole = _plate("pcJ")
    parameters.add_user(doc, "gap", "mm", "20")
    parameters.add_user(doc, "n", "", "3")
    feature = _linear(body, hole, expressions={"distance": "gap", "quantity": "n"})
    doc.recompute()
    builder = types.SimpleNamespace(objects={"p": feature}, ops={"p": "fusion_pattern"}, doc=doc)
    pattern_ops.op_pattern_edit(builder, {"op": "pattern_edit", "target": "p", "set": {"distance": 12}})
    _print(
        _centers(body) == [(0.0, 10.0), (12.0, 10.0), (24.0, 10.0)],
        "AI edit: distance 12 in place of gap %s" % _centers(body),
    )
    pattern_ops.op_pattern_edit(builder, {"op": "pattern_edit", "target": "p", "set": {"quantity": 2}})
    _print(
        _centers(body) == [(0.0, 10.0), (12.0, 10.0)],
        "AI edit: quantity 2 in place of n %s" % _centers(body),
    )
    pattern_ops.op_pattern_edit(
        builder,
        {"op": "pattern_edit", "target": "p", "set": {"distance": 20, "expressions": {"distance": "gap"}}},
    )
    parameters.set_user(doc, "gap", "30")
    doc.recompute()
    _print(
        _centers(body) == [(0.0, 10.0), (30.0, 10.0)],
        "AI edit: a formula given is kept %s" % _centers(body),
    )
    App.closeDocument(doc.Name)


def shading():
    import MeshPart
    from pivy import coin

    from fission180 import pattern_light

    class View:
        root = coin.SoSeparator()

        def getSceneGraph(self):
            return self.root

    around = Part.Wire(Part.Circle(V(9, 0, 0), V(0, 1, 0), 1.2).toShape())
    spring = Part.Wire(Part.makeHelix(6, 24, 9)).makePipeShell([around], True, True)
    face = max(spring.Faces, key=lambda f: f.Area)
    count = len(face.copy(False).tessellate(0.1)[1])
    for drawn in (True, False):  # (a face with triangles; one that has none yet)
        shape = face.copy(True, False)
        if drawn:
            MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.2, AngularDeflection=0.5, Relative=False)  # (the view's)
        had = shape.countTriangles()
        ghosts = pattern_light.Ghosts(View())
        shown = ghosts.show([shape], [App.Matrix()])
        now = shape.countTriangles()
        _print(shown == 1 and 0 < now * 4 < count, "shading a coil's face: %d triangles, not %d" % (now, count))
        _print(not drawn or now == had, "a part that is drawn keeps its triangles: %d, %d" % (had, now))


def main():
    import traceback

    for part in (constructions, signs, symmetric, copies, formulas, arcs, stays, other_component, curve_in_plane, ai_edit, shading):
        try:
            part()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s: %s: %s" % (part.__name__, type(exc).__name__, exc))
    print("pc check done %d" % _checks["n"], flush=True)
