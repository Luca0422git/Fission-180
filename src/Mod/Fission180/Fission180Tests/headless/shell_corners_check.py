# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shells of parts whose curved sides end at flat faces, and outside walls of tapered parts, in
real FreeCAD without a window: run by Fission180Tests/unit/test_shell_corners_freecad.py.

Found 2026-12-21 (the bug hunt), all with everyday parts:
  * a half-round block (any profile of a curve closed by a straight line, extruded) could be
    shelled at no thickness: "the kernel cannot offset the faces of this part";
  * a round post with a flat on its upper half: 1 mm inside came back hollow below and SOLID
    above (7091 mm3 of walls instead of 2844), and nothing said so;
  * a cone or a tapered box got no outside wall with sharp corners at any thickness: their
    corners reach further out than the wall is thick, and the check of the result's box took
    that for a wall sticking out of the part.
The volumes are worked out by hand (exact()); where there is no formula (spline sides, a slanted
cut) random points are asked: nearer to the surface than the wall is thick = in the wall.

  * walls far too thick crashed FreeCAD on a half-round block and a mouse shape (case_crashes);
  * an L, a shaft with a keyway, a tapered box: no rounded outside wall with an open foot.

Also: a search for the thickest wall (shelling.trial(explain=False)) takes and refuses the same
walls as the dialog's own build, and does not build a refused wall again as Rounded.

Prints "shell corners OK|BAD <what>" per check, "shell corners done <n> checks, <m> bad"."""

import math
import random

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell corners %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _segment(radius, at):
    """Area of a circle of `radius` left of the chord x = `at` (> 0)."""
    return radius**2 * (math.pi - math.acos(at / radius)) + at * math.sqrt(radius**2 - at**2)


def _facing(shape, z):
    """The name of the lowest (z -1) or highest (z 1) flat face looking that way."""
    best = None
    for i, face in enumerate(shape.Faces, 1):
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        if face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).z * z < 0.999:
            continue
        if best is None or face.CenterOfMass.z * z > best[0]:
            best = (face.CenterOfMass.z * z, "Face%d" % i)
    return [best[1]]


def _highest(shape):
    """The name of the flat face whose middle is highest."""
    flat = [
        (face.CenterOfMass.z, i)
        for i, face in enumerate(shape.Faces, 1)
        if face.Surface.TypeId == "Part::GeomPlane"
    ]
    return "Face%d" % max(flat)[1]


def _opts(t, direction="inside", kind="sharp"):
    return {"inside": t, "outside": t, "direction": direction, "shell_type": kind}


def _volume(name, shape, names, options, want):
    from fission180 import shelling

    try:
        made = shelling.build(shape, names, options)
    except shelling.ShellError as exc:
        return _print(False, "%s: %s" % (name, str(exc)[:160]))
    good = made.isValid() and len(made.Solids) == 1 and abs(made.Volume - want) < 2e-4 * want
    return _print(good, "%s: %.2f mm3 of walls, %.2f by hand" % (name, made.Volume, want))


# -- parts ----------------------------------------------------------------------------------------
def _halfround():
    return Part.makeCylinder(10, 40).cut(Part.makeBox(40, 40, 50, V(6, -20, -1))).Solids[0]


def _post():
    return Part.makeCylinder(10, 40).cut(Part.makeBox(40, 40, 30, V(6, -20, 20))).Solids[0]


def _spline_block():
    curve = Part.BSplineCurve()
    curve.interpolate([V(-30, 0, 0), V(-15, 12, 0), V(0, 15, 0), V(18, 10, 0), V(30, 0, 0)])
    outline = Part.Wire([curve.toShape(), Part.makeLine(V(30, 0, 0), V(-30, 0, 0))])
    return Part.Face(outline).extrude(V(0, 0, 30)).Solids[0]


def _slanted():
    half = Part.makeBox(200, 200, 200, V(-100, -100, 0))
    half.Placement = App.Placement(V(0, 0, 37), App.Rotation(V(1, 0, 0), 25))
    return Part.makeCylinder(10, 40).cut(half).Solids[0]


def _extruded(edges, high=20):
    outline = Part.Wire(Part.__sortEdges__(edges))
    return Part.Face(outline).extrude(V(0, 0, high)).Solids[0]


def _arc(a, b, c):
    return Part.Arc(V(*a), V(*b), V(*c)).toShape()


def _mouse():
    """Half a disc (r 15) 20 high, its top edges rounded 3."""
    flat = Part.makeLine(V(15, 0, 0), V(-15, 0, 0))
    block = _extruded([_arc((-15, 0, 0), (0, 15, 0), (15, 0, 0)), flat])
    return block.makeFillet(3, [e for e in block.Edges if e.BoundBox.ZMin > 19.9]).Solids[0]


def _lens():
    there = _arc((-15, 0, 0), (0, 8, 0), (15, 0, 0))
    return _extruded([there, _arc((15, 0, 0), (0, -8, 0), (-15, 0, 0))])


def _ell():
    corners = [V(*p) for p in ((0, 0), (40, 0), (40, 12), (14, 12), (14, 30), (0, 30), (0, 0))]
    return _extruded(Part.makePolygon(corners).Edges)


def _keyway():
    return Part.makeCylinder(15, 20).cut(Part.makeBox(10, 6, 20, V(10, -3, 0))).Solids[0]


def _crossing():
    along = Part.makeCylinder(8, 30, V(0, 0, 0), V(1, 0, 0))
    return Part.makeCylinder(12, 50, V(0, 0, -25)).fuse(along).removeSplitter().Solids[0]


def _overhang():
    """A boss that hangs over the edge of its plate: OpenCASCADE gives the plate alone back."""
    return Part.makeBox(50, 40, 10).fuse(Part.makeCylinder(9, 15, V(25, 6, 10))).Solids[0]


def _rectangle(x, y, z):
    corners = [V(-x, -y, z), V(x, -y, z), V(x, y, z), V(-x, y, z)]
    return Part.makePolygon(corners + corners[:1])


def _tapered():
    """50 x 40 at the foot, 42 x 32 at the top, 25 high."""
    return Part.makeLoft([_rectangle(25, 20, 0), _rectangle(21, 16, 25)], True).Solids[0]


def _frustum(size, z0, z1):
    """Volume between z0 and z1 of a shape whose section at z is size(z) = area."""
    middle = (z0 + z1) / 2.0
    return (z1 - z0) / 6.0 * (size(z0) + 4.0 * size(middle) + size(z1))  # (exact: quadratic)


# -- cases ------------------------------------------------------------------------------------
def case_flats():
    half, post = _halfround(), _post()
    whole = _segment(10, 6) * 40
    for kind in ("sharp", "rounded"):
        for t in (0.5, 1.0, 3.0):
            inner = _segment(10 - t, 6 - t)
            name = "a half-round block, %g mm inside, %s" % (t, kind)
            _volume(name, half, [], _opts(t, kind=kind), whole - inner * (40 - 2 * t))
            _volume(
                name + ", open at the bottom",
                half,
                _facing(half, -1),
                _opts(t, kind=kind),
                whole - inner * (40 - t),
            )
    solid = math.pi * 100 * 20 + _segment(10, 6) * 20
    for t in (0.5, 1.0, 2.0):
        inner = math.pi * (10 - t) ** 2 * (20 - 2 * t) + _segment(10 - t, 6 - t) * 20
        name = "a post with a flat on its upper half, %g mm inside" % t
        _volume(name, post, [], _opts(t), solid - inner)
        opened = inner + math.pi * (10 - t) ** 2 * t
        _volume(name + ", open at the bottom", post, _facing(post, -1), _opts(t), solid - opened)
        opened = inner + _segment(10 - t, 6 - t) * t
        _volume(name + ", open at the top", post, [_highest(post)], _opts(t), solid - opened)


def case_tapered():
    cone, box = Part.makeCone(12, 6, 30), _tapered()
    slope = 6.0 / 30.0

    def cone_area(grown):
        return lambda z: math.pi * (12 - slope * z + grown * math.hypot(1, slope)) ** 2

    lean = 4.0 / 25.0

    def box_area(grown):
        out = grown * math.hypot(1, lean)
        return lambda z: 4 * (25 - lean * z + out) * (20 - lean * z + out)

    for name, shape, area, high in (
        ("a cone", cone, cone_area, 30.0),
        ("a tapered box", box, box_area, 25.0),
    ):
        inside = _frustum(area(0), 0, high)
        for t in (0.2, 1.5, 4.0):
            title = "%s, %g mm outside, sharp" % (name, t)
            _volume(title, shape, [], _opts(t, "outside"), _frustum(area(t), -t, high + t) - inside)
            for where, z, z0, z1 in (("top", 1, -t, high), ("bottom", -1, 0, high + t)):
                want = _frustum(area(t), z0, z1) - inside
                _volume(
                    "%s, open at the %s" % (title, where),
                    shape,
                    _facing(shape, z),
                    _opts(t, "outside"),
                    want,
                )
        for t in (1.0, 2.0):
            want = _frustum(area(t), -t, high + t) - _frustum(area(-t), t, high - t)
            _volume("%s, %g mm both sides, sharp" % (name, t), shape, [], _opts(t, "both"), want)


def _by_points(title, shape, names, t, side, kind):
    from fission180 import shelling

    title = "%s, %g mm %s, %s, %s" % (title, t, side, kind, "open below" if names else "closed")
    try:
        made = shelling.build(shape, names, _opts(t, side, kind))
    except shelling.ShellError as exc:
        return _print(False, "%s: %s" % (title, str(exc)[:160]))
    kept = Part.Compound(shelling._kept(shape, [shape.getElement(n) for n in names]))
    box, rng = shape.BoundBox, random.Random(4)
    if side == "outside":
        box.enlarge(1.5 * t)
    wall = room = wrong = 0
    for _n in range(420):
        p = V(
            rng.uniform(box.XMin, box.XMax),
            rng.uniform(box.YMin, box.YMax),
            rng.uniform(box.ZMin, box.ZMax),
        )
        if shape.isInside(p, 1e-9, False) != (side == "inside") or (names and p.z < 0):
            continue  # (nothing is made past the opening)
        d = kept.distToShape(Part.Vertex(p))[0]
        if abs(d - t) < 2e-2:
            continue
        wall, room = wall + (d < t), room + (d > t)
        wrong += made.isInside(p, 1e-9, False) != (d < t)
    good = wall > 15 and room > 15 and not wrong
    return _print(good, "%s: %d points in walls, %d beside, %d wrong" % (title, wall, room, wrong))


def case_points():
    for name, shape in (("spline side", _spline_block()), ("slanted cut", _slanted())):
        for names in ([], _facing(shape, -1)):
            for t in (0.8, 2.0):
                _by_points(name, shape, names, t, "inside", "sharp")


def case_shapes():
    for name, shape in (("a mouse", _mouse()), ("a lens", _lens())):
        for names in ([], _facing(shape, -1)):
            _by_points(name, shape, names, 1.5, "inside", "sharp")
            _by_points(name, shape, names, 1.5, "outside", "rounded")
    for name, shape in (("an L", _ell()), ("a shaft with a keyway", _keyway())):
        _by_points(name, shape, _facing(shape, -1), 1.5, "outside", "rounded")


def case_crashes():
    """Walls that crashed FreeCAD, most of them also before the bug hunt (typed in the dialog, or
    tried by the search for the thickest wall): refused or built, never the end of the run;
    and a part whose walls come back wrong is refused."""
    from fission180 import shelling, value_limits

    def ask(shape, names, options):
        try:
            return "%.1f" % shelling.trial(shape, names, options).Volume
        except shelling.ShellError as exc:
            return str(exc)

    half, mouse, crossing = _halfround(), _mouse(), _crossing()
    for name, shape, side, sizes in (
        ("a half-round block", half, "inside", (8.05, 9.99, 17.26, 50)),
        ("a half-round block", half, "outside", (5.99, 12, 50)),
        ("a mouse", mouse, "inside", (9.99, 12, 30)),
        ("crossing cylinders", crossing, "outside", (1, 6)),
    ):
        said = []
        for t in sizes:
            for names in ([], _facing(shape, -1)):
                said.append(ask(shape, names, _opts(t, side)))
        _print(len(said) == 2 * len(sizes), "%s, %s %s: %d answers" % (name, side, sizes, len(said)))
        if side == "inside":
            other = [text for text in said if not value_limits.is_limit_error(text)]
            _print(not other, "%s: each is refused, a thinner wall advised %s" % (name, other[:1]))
    real, shelling._piece_by_piece = shelling._piece_by_piece, lambda *a: None
    try:
        said = ask(crossing, [], _opts(1))
    finally:
        shelling._piece_by_piece = real
        shelling._REFUSED.clear()  # (remembered)
    _print("Rounded" in said, "crossing cylinders, sharp: Rounded is named as what works: %s" % said)
    # (made piece by piece, shell_cells: OpenCASCADE gives up on the first and gives the second's plate alone back)
    inside = Part.makeCylinder(11, 48, V(0, 0, -24)).fuse(Part.makeCylinder(7, 29, V(0, 0, 0), V(1, 0, 0)))
    said = ask(crossing, [], _opts(1))
    _print(said == "%.1f" % (crossing.Volume - inside.Volume), "crossing cylinders, sharp: the wall is right: %s" % said)
    over = _overhang()
    inside = Part.makeBox(48, 38, 8, V(1, 1, 1)).fuse(Part.makeCylinder(8, 13, V(25, 6, 11)))
    inside = inside.fuse(Part.makeCylinder(8, 2, V(25, 6, 9)).cut(Part.makeBox(50, 11, 9, V(0, -10, 5))))
    said = ask(over, [], _opts(1))
    _print(said == "%.1f" % (over.Volume - inside.Volume), "a boss over the edge, inside: the wall is right: %s" % said)
    said = ask(over, [], _opts(1, "outside"))
    _print(not said[0].isdigit(), "a boss over the edge, outside: refused, not half made: %s" % said)


def case_step():
    """The Shell step of a design: a round post shelled (FreeCAD's own Thickness step), then a
    flat cut on its upper half in an earlier step: FreeCAD leaves the upper half solid and
    reports nothing; shell_rescue switches the step. And a post shelled as it is."""
    from fission180 import shell_rescue, shelling

    doc = App.newDocument("ShellCorners")
    body = doc.addObject("PartDesign::Body", "Body")
    plane = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]

    def sketch(high, shapes):
        made = body.newObject("Sketcher::SketchObject", "Sketch")
        made.AttachmentSupport = [(plane, "")]
        made.MapMode = "FlatFace"
        made.AttachmentOffset = App.Placement(V(0, 0, high), App.Rotation())
        for one in shapes:
            made.addGeometry(one)
        return made

    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch(0, [Part.Circle(V(0, 0, 0), V(0, 0, 1), 10)]), 40
    corners = [V(6, -20, 0), V(30, -20, 0), V(30, 20, 0), V(6, 20, 0)]
    sides = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
    flat = body.newObject("PartDesign::Pocket", "Flat")
    flat.Profile, flat.Length, flat.Reversed = sketch(20, sides), 30, True
    flat.Suppressed = True
    body.Tip = flat
    doc.recompute()
    step = shelling.make(body, body.Tip, _facing(body.Tip.Shape, -1), _opts(1.0))
    doc.recompute()
    _print(step.TypeId == shelling.NATIVE, "a round post: FreeCAD's own shell step")
    solid = math.pi * 100 * 20 + _segment(10, 6) * 20
    want = solid - math.pi * 81 * 19 - _segment(9, 5) * 20
    flat.Suppressed = False
    doc.recompute()
    now = body.Tip.Shape.Volume
    _print(shell_rescue.broken_native(doc) == [body.Tip], "with a flat: found half made (%.1f)" % now)
    shell_rescue.repair(doc)
    tip = body.Tip
    good = shelling.is_own(tip) and tip.isValid() and abs(tip.Shape.Volume - want) < 1e-3 * want
    _print(good, "switched: %.1f mm3 of walls, %.1f by hand" % (tip.Shape.Volume, want))
    _print(len(tip.Shape.Faces) == 9, "its split faces are one again (%d faces)" % len(tip.Shape.Faces))
    _print(shell_rescue.broken_native(doc) == [], "nothing left to switch")
    App.closeDocument(doc.Name)


def case_surfaces():
    """SURFACE > Offset and Thicken with every face of a body picked: both crashed FreeCAD on a
    half-round block (6 mm), and Thicken refused every closed body, a plain box too."""
    from fission180 import surface_core, surface_geom

    def ask(make):
        try:
            return make()
        except surface_core.SurfaceError as exc:
            return str(exc)

    half, mouse = list(_halfround().Faces), list(_mouse().Faces)
    for d in (1.0, 6.0, -1.0):
        r, at = 10 + d, 6 + d
        chord = 2 * math.sqrt(r * r - at * at)
        around = chord + r * 2 * (math.pi - math.acos(at / r))
        want = 2 * _segment(r, at) + around * (40 + 2 * d)
        got = ask(lambda: surface_geom.offset_faces(half, d))
        good = not isinstance(got, str) and got.isValid() and abs(got.Area - want) < 1e-4 * want
        area = got if isinstance(got, str) else "%.2f" % got.Area
        _print(good, "Offset %g of a half-round block: area %s, %.2f by hand" % (d, area, want))
    for faces, d in ((half, -9.0), (mouse, -12.0), (mouse, 12.0)):
        got = ask(lambda: surface_geom.offset_faces(faces, d))
        _print(isinstance(got, str), "Offset %g is refused: %s" % (d, str(got)[:90]))
    box, round_part = list(Part.makeBox(10, 10, 10).Faces), list(Part.makeCylinder(5, 10).Faces)
    for name, faces, t, direction, want in (
        ("a box", box, 1.0, "one_side", 12**3 - 10**3),
        ("a box", box, -1.0, "one_side", 10**3 - 8**3),
        ("a box", box, 1.0, "symmetric", 11**3 - 9**3),
        ("a cylinder", round_part, 1.0, "one_side", math.pi * (36 * 12 - 250)),
        (
            "a half-round block",
            half,
            6.0,
            "one_side",
            _segment(16, 12) * 52 - _segment(10, 6) * 40,
        ),
    ):
        got = ask(lambda: surface_geom.thicken(faces, t, direction))
        good = not isinstance(got, str) and got.isValid() and abs(got.Volume - want) < 1e-4 * want
        size = got if isinstance(got, str) else "%.2f" % got.Volume
        name = "Thicken %s, %g mm, %s: %s mm3, %.2f by hand" % (name, t, direction, size, want)
        _print(good, name)
    got = ask(lambda: surface_geom.thicken(mouse, -12.0))
    _print(isinstance(got, str), "Thicken a mouse 12 mm inward is refused: %s" % str(got)[:90])


def case_search():
    """The search's plain yes or no against the dialog's build, and its work counted."""
    from fission180 import shelling, value_limits

    slotted = Part.makeBox(40, 20, 20).cut(Part.makeBox(40, 2, 15, V(0, 9, 5))).Solids[0]
    plate = Part.makeBox(60, 60, 12)
    for x in (10, 30, 50):
        for y in (10, 30, 50):
            plate = plate.cut(Part.makeCylinder(4, 12, V(x, y, 0)))
    plate = plate.Solids[0]
    calls = []
    plain = shelling._rounded_works
    for name, shape, names, thickest in (
        ("a plate with holes", plate, _facing(plate, -1), None),
        ("a slotted block", slotted, _facing(slotted, 1), None),
        ("a tapered box", _tapered(), _facing(_tapered(), 1), None),
        ("a half-round block", _halfround(), [], 7.99),
    ):

        def works(explain):
            def run(t):
                shelling.trial(shape, names, _opts(t), explain=explain)
                return True

            return run

        slow = value_limits.search(works(True), 0.01, 50.0, 0.01, budget=300)
        shelling._rounded_works = lambda *a: calls.append(a) or plain(*a)
        try:
            fast = value_limits.search(works(False), 0.01, 50.0, 0.01, budget=300)
        finally:
            shelling._rounded_works = plain
        _print(
            fast == slow and fast[0] is not None and (thickest is None or fast[0] == thickest),
            "%s: the thickest wall is the same with and without the refusals' words: %s, %s"
            % (name, fast, slow),
        )
    _print(not calls, "no refused wall built again as Rounded during a search (%d)" % len(calls))


def _free(wall, rows=24000):
    """How much of a square plate of 120, `wall` inside its sides and as far from its 6 x 6 holes of radius 4, is left: line
    by line."""
    left, reach, middles = 0.0, 4.0 + wall, [10.0 + 20.0 * i for i in range(6)]
    step = (120.0 - 2.0 * wall) / rows
    for i in range(rows):
        y = wall + (i + 0.5) * step
        away = min(abs(y - m) for m in middles)
        half = math.sqrt(reach**2 - away**2) if away < reach else 0.0
        at = wall
        for middle in middles if half else ():
            left += max(0.0, middle - half - at) * step
            at = max(at, middle + half)
        left += max(0.0, 120.0 - wall - at) * step
    return left


def case_busy_plate():
    """A plate 12 thick with 36 holes and 25 pins, open below: up to where the walls of four holes meet (10.14). Nothing from 3
    mm on was made until 2027-01-01, and the dialog's limit said so."""
    from fission180 import shelling

    holes = [Part.makeCylinder(4, 30, V(10 + i * 20, 10 + k * 20, 0)) for i in range(6) for k in range(6)]
    pins = [Part.makeCylinder(3, 10, V(20 + i * 20, 20 + k * 20, 12)) for i in range(5) for k in range(5)]
    plate = Part.makeBox(120, 120, 12).cut(holes).removeSplitter().fuse(pins).removeSplitter().Solids[0]
    below = _facing(plate, -1)
    for wall in (2.5, 5.0, 9.9):
        hollow = _free(wall) * (12.0 - wall) + (25 * math.pi * (3.0 - wall) ** 2 * 10.0 if wall < 3 else 0.0)
        try:
            made = shelling.build(plate, below, _opts(wall))
            got = plate.Volume - made.Volume
            good = made.isValid() and len(made.Solids) == 1 and abs(got - hollow) < 1e-4 * hollow + 0.01
            _print(good, "busy plate, %g mm: %.3f mm3 hollow, %.3f by hand" % (wall, got, hollow))
        except shelling.ShellError as exc:
            _print(False, "busy plate, %g mm: %s" % (wall, exc))
    try:
        made = shelling.build(plate, below, _opts(11.0))
        _print(False, "busy plate: 11 mm made, %.1f mm3" % made.Volume)
    except shelling.ShellError as exc:
        _print("too thick" in str(exc), "busy plate: 11 mm: %s" % exc)


CASES = (case_flats, case_tapered, case_points, case_shapes, case_crashes, case_step, case_surfaces, case_search, case_busy_plate)


def main(only=None):
    for case in CASES:
        if only and case.__name__ != only:
            continue
        try:
            case()
        except Exception as exc:
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("shell corners done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
