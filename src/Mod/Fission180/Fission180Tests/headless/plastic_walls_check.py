# SPDX-License-Identifier: LGPL-2.1-or-later
"""Boss, Snap Fit, Lip, Rest and Web on walls that are not flat and square to the parting plane, in real
FreeCAD without a window (Fission180Tests/unit/test_plastic_walls_freecad.py runs it): a sloped
plate, a curved lid (half a round tube), a housing split along an arc, along a step and by a
sphere. Every part is compared with sizes worked out here by hand; the parts are ready shapes in
bodies, the features are made with the functions the dialogs call.

Prints "plastic walls OK|BAD <what>" and "plastic walls done <n>"."""

import math
import os
import traceback

import FreeCAD as App
import Part

os.environ.setdefault("FISSION180_AI_NAMES", "off")

V = App.Vector
PI = math.pi
_state = {"n": 0}


def _print(ok, what):
    _state["n"] += 1
    print("plastic walls %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s (by hand %.4f)" % (what, got if got is None else round(got, 4), want))


def _doc():
    return App.ActiveDocument


def _body(shape, label):
    """A body on a ready shape (its placement baked in)."""
    if not shape.Placement.isIdentity():
        matrix = shape.Placement.toMatrix()
        shape = shape.copy()
        shape.Placement = App.Placement()
        shape = shape.transformed(matrix, copy=True)
    body = _doc().addObject("PartDesign::Body", label)
    base = _doc().addObject("Part::Feature", label + "Shape")
    base.Shape = shape
    body.BaseFeature = base
    _doc().recompute()
    return body


def _points(*at):
    sketch = _doc().addObject("Sketcher::SketchObject", "Points")
    for x, y in at:
        sketch.addGeometry(Part.Point(V(x, y, 0)), False)
    _doc().recompute()
    return sketch


def _boss(sketch, side1=None, side2=None, **top):
    from fission180 import plastic, plastic_boss

    options = plastic_boss.default_options(plastic.rule_for_body(None), 3.0)
    options.update(top)
    for side, values in (("side1", side1), ("side2", side2)):
        for key, value in (values or {}).items():
            options[side][key] = value
            options["links"]["%s.%s" % (side, key)] = False
    try:
        made = plastic_boss.make([(sketch, n) for n in plastic_boss.point_names(sketch)], options)
        _doc().recompute()
        return "" if all(f.isValid() for f in made) else "a step is broken"
    except Exception as exc:
        return str(exc)


def _snap(sketch, hook_body=None, **options):
    from fission180 import plastic_snap

    made = plastic_snap.make(sketch, options, hook_body=hook_body)
    _doc().recompute()
    return made


def _over_disc(radius, height, n=300, m=72):
    """The integral of height(x, y) over a disc (a pin's volume under a curved lid)."""
    total = 0.0
    for i in range(n):
        r = radius * (i + 0.5) / n
        for k in range(m):
            a = 2 * PI * (k + 0.5) / m
            total += height(r * math.cos(a), r * math.sin(a)) * r
    return total * (radius / n) * (2 * PI / m)


def _half_tube(turned=False):
    """Half a closed round tube, R 30 / 28, 80 long: a curved lid (turned: the lower half)."""
    along = V(1, 0, 0)
    tube = Part.makeCylinder(30, 80, V(-40, 0, 0), along)
    tube = tube.cut(Part.makeCylinder(28, 76, V(-38, 0, 0), along))
    return tube.common(Part.makeBox(80, 60, 30, V(-40, -30, -30 if turned else 0)))


def _skin(turned=False):
    """All that lies inside the half tube's outside, and on the other side of the parting."""
    beyond = Part.makeBox(200, 200, 100, V(-100, -100, 0 if turned else -100))
    return beyond.fuse(Part.makeCylinder(30, 80, V(-40, 0, 0), V(1, 0, 0)))


PLAIN = dict(step="none", root_radius=0, draft=0, clearance=0)


# -- Boss ----------------------------------------------------------------------------------------
def boss_on_a_slope():
    """A 2 mm plate leaning 30 degrees over the parting plane."""
    plate = Part.makeBox(60, 60, 2, V(-30, -30, 0))
    plate.rotate(V(), V(0, 1, 0), 30)
    plate.translate(V(0, 0, 20))
    body = _body(plate, "Slope")
    said = _boss(_points((0, 0)), dict(PLAIN, hole="simple"))
    _print(not said, "a Boss on a sloped wall is made %s" % said)
    shape = body.Shape
    pin = PI * (25 - 1.7**2) * 20 - PI * 1.7**2 * 2 / math.cos(math.radians(30))
    _near("Boss on a 30 degree slope: volume", shape.Volume, plate.Volume + pin, 0.05)
    out = App.Rotation(V(0, 1, 0), 30).multVec(V(0, 0, 1))
    far = max((v.Point - V(0, 0, 20)).dot(out) for v in shape.Vertexes)
    _near("Boss on a slope: furthest out of the 2 mm wall", far, 2.0, 1e-4)


def boss_off_the_crown():
    body = _body(_half_tube(), "Lid")
    before = body.Shape.Volume
    said = _boss(_points((0, 18)), dict(PLAIN, hole="counterbore", major_depth=10))
    _print(not said, "a Boss beside the crown of a curved lid is made %s" % said)
    want = _over_disc(5, lambda x, y: math.sqrt(784 - (y + 18) ** 2)) - PI * 1.7**2 * 10
    want -= _over_disc(3.25, lambda x, y: math.sqrt(900 - (y + 18) ** 2) - 10)
    _near("Boss beside the crown: volume", body.Shape.Volume - before, want, 0.1)


def default_bosses_in_two_round_halves():
    """Both halves at once, four points, the dialog's own values: refused before ("the root
    radius could not be made")."""
    lid, low = _body(_half_tube(), "Lid"), _body(_half_tube(True), "Low")
    said = _boss(_points((-30, 0), (30, 0), (-30, 15), (30, 15)))
    _print(not said, "4 default bosses in two round halves are made %s" % said)
    one, two = lid.Shape, low.Shape
    _print(
        one.isValid() and two.isValid() and len(one.Solids) == len(two.Solids) == 1,
        "both halves are one valid solid",
    )
    _print(one.Volume > 27000 or one.Volume > _half_tube().Volume + 500, "the lid has them")
    _near("the halves do not overlap", one.common(two).Volume, 0.0, 1e-6)
    _near("nothing out of the lid", one.cut(_skin()).Volume, 0.0, 1e-4)
    _near("nothing out of the low half", two.cut(_skin(True)).Volume, 0.0, 1e-4)


def pilot_floor_on_a_slope():
    """From Bottom keeps its floor at its thinnest, on a sloped wall too."""
    plate = Part.makeBox(60, 60, 3, V(-30, -30, 0))
    plate.rotate(V(), V(0, 1, 0), 30)
    plate.translate(V(0, 0, -20))
    body = _body(plate, "Slope")
    _boss(_points((0, 0)), side2=dict(PLAIN, hole_depth=1))
    flat = [
        f.CenterOfMass.z
        for f in body.Shape.Faces
        if type(f.Surface).__name__ == "Plane" and abs(f.normalAt(0, 0).z) > 0.99 and f.Area < 6
    ]
    outside = -20 + 1.2 * math.tan(math.radians(30))
    floor = min(flat) - outside if flat else None
    _near("the pilot hole's floor over a 30 degree slope", floor, 1.0, 0.03)


# -- Snap Fit ------------------------------------------------------------------------------------
def hook_under_a_steep_lid():
    lid = _body(_half_tube(), "Lid")
    before = lid.Shape.Volume
    box = Part.makeBox(80, 60, 20, V(-40, -30, -20)).cut(Part.makeBox(76, 54, 18, V(-38, -27, -18)))
    base = _body(box, "Base")
    _snap(
        _points((0, 27)),
        type="parallel",
        angle=90,
        fillet=0,
        length=12,
        width=6,
        thickness=2,
        tip_thickness=2,
        catch_depth=1,
        catch_length=3,
        draft=0,
        clearance=0.1,
    )
    block = 6 * sum(math.sqrt(784 - (25 + (i + 0.5) / 500) ** 2) for i in range(1000)) / 500
    ramp = 1 / math.tan(math.radians(30))
    hook = 6 * 2 * 12 + 6 * (3 - ramp + 0.5 * ramp)
    _near("a hook under a steep lid", lid.Shape.Volume - before, block + hook, 0.02)
    _near("nothing of it out of the lid", lid.Shape.cut(_skin()).Volume, 0.0, 1e-6)
    _near("it is clear of the base", lid.Shape.common(base.Shape).Volume, 0.0, 1e-9)


def default_hooks_close():
    """The rounding at the hook's base stood 1.0 to 1.7 mm3 in the other part's rim."""
    room = (1 - PI / 4) * 6.4 + 2 * (5 / 3 - PI / 2) + 0.1 * 6.2
    for kind in ("parallel", "perpendicular"):
        App.newDocument()
        if kind == "parallel":
            other = Part.makeBox(80, 50, 20, V(-40, -25, -20)).cut(
                Part.makeBox(76, 46, 18, V(-38, -23, -18))
            )
        else:
            other = Part.makeBox(80, 50, 2, V(-40, -25, -2))
        base = _body(other, "Base")
        lid = _body(Part.makeBox(80, 50, 3, V(-40, -25, 0)), "Lid")
        point = (38, 0) if kind == "parallel" else (20, 0)
        _snap(_points(point), hook_body=lid, type=kind)
        _near("%s: the two parts close" % kind, lid.Shape.common(base.Shape).Volume, 0.0, 1e-6)
        if kind == "parallel":
            lost = other.Volume - base.Shape.Volume
            _near("the wall loses the groove and the rounding's room", lost, 21.824 + room, 1e-3)


# -- Lip on a parting line that is not flat --------------------------------------------------------
def _split_box(wire=None, radius=8, tool=None):
    """(lower, upper) half of a closed box 80 x 50 x 40, walls 2, split at a sheet swept along Y
    from `wire`, or at the solid `tool`."""
    outer = Part.makeBox(80, 50, 40, V(-40, -25, -20))
    inner = Part.makeBox(76, 46, 36, V(-38, -23, -18))
    if radius:

        def upright(box):
            return [e for e in box.Edges if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 30]

        outer = outer.makeFillet(radius, upright(outer))
        inner = inner.makeFillet(radius - 2, upright(inner))
    box = outer.cut(inner)
    if tool is None:
        a, b = wire.OrderedVertexes[0].Point, wire.OrderedVertexes[-1].Point
        ends = [b, V(b.x, 0, -100), V(a.x, 0, -100), a]
        sides = [Part.makeLine(p, q) for p, q in zip(ends, ends[1:])]
        tool = Part.Face(Part.Wire(wire.Edges + sides)).extrude(V(0, 200, 0))
        tool.translate(V(0, -100, 0))
    return box.common(tool).Solids[0], box.cut(tool).Solids[0]


def _arc():
    return Part.Wire([Part.Arc(V(-60, 0, 0), V(0, 0, 8), V(60, 0, 0)).toShape()])


def _step():
    return Part.Wire(Part.makePolygon([V(-60, 0, 0), V(-10, 0, 0), V(10, 0, 6), V(60, 0, 6)]).Edges)


def _inside_edges(shape, keep=None):
    """The edges between the parting faces and the inside walls."""
    names = []
    for i, edge in enumerate(shape.Edges, 1):
        middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        normals = []
        for face in shape.ancestorsOfType(edge, Part.Face):
            normals.append(face.normalAt(*face.Surface.parameter(middle)))
        walls = [n for n in normals if abs(n.z) < 0.1]
        if len(normals) != 2 or not walls or middle.z < -15:
            continue
        inward = walls[0].x * middle.x + walls[0].y * middle.y < 0
        if inward and max(n.z for n in normals) > 0.5 and (keep is None or keep(edge)):
            names.append("Edge%d" % i)
    return names


def _ring(a, b, radius):
    """Area of the band from a to b mm outside the inner outline (76 x 46, corners radius)."""

    def area(o):
        corner = (4 - PI) * (radius + o) ** 2 if radius else 0.0
        return (76 + 2 * o) * (46 + 2 * o) - corner

    return area(b) - area(a)


LIP = dict(
    type="lip_and_groove",
    lip_width=1,
    lip_height=1.5,
    inner_draft=0,
    outer_draft=0,
    clearance=0.1,
    clearance_height=0.2,
    linked=[],
)


def _lip(halves, keep=None, **options):
    """(the lip's volume, the groove's, the overlap, both valid, the rim) or the refusal."""
    from fission180 import plastic_lip

    App.newDocument()
    base, lid = _body(halves[0], "Base"), _body(halves[1], "Lid")
    names = _inside_edges(base.Shape, keep)
    try:
        made = plastic_lip.make(base.Tip or base, names, dict(LIP, **options))
    except Exception as exc:
        return str(exc)
    _doc().recompute()
    one, two = base.Shape, lid.Shape
    whole = one.isValid() and two.isValid() and len(one.Solids) == len(two.Solids) == 1
    return (
        one.Volume - halves[0].Volume,
        halves[1].Volume - two.Volume,
        one.common(two).Volume,
        whole,
        plastic_lip.rim_of(made),
    )


def _lip_is(what, found, lip, groove, tol):
    if isinstance(found, str):
        _print(False, "%s: refused (%s)" % (what, found))
        return
    _near("%s: the lip" % what, found[0], lip, tol)
    _near("%s: the groove" % what, found[1], groove, tol)
    _near("%s: the halves do not overlap" % what, found[2], 0.0, 1e-6)
    _print(found[3], "%s: both halves are one valid solid" % what)


def lip_on_an_arc():
    for radius, inner in ((0, 0), (8, 6)):
        found = _lip(_split_box(_arc(), radius))
        _lip_is(
            "Lip on an arc, corners %d" % radius,
            found,
            1.5 * _ring(0, 1, inner),
            1.7 * _ring(0, 1.1, inner),
            0.2,
        )


def lip_on_a_step():
    lip, groove = 1.5 * _ring(0, 1, 6), 1.7 * _ring(0, 1.1, 6)
    _lip_is("Lip on a step", _lip(_split_box(_step())), lip, groove, 1e-3)
    _lip_is("Lip on a step, swapped", _lip(_split_box(_step()), swap=True), -groove, -lip, 1e-3)

    def front(edge):
        return all(v.Y < -22.9 for v in edge.Vertexes)

    _lip_is(
        "Lip on one side of a step",
        _lip(_split_box(_step()), front),
        64 * 1.5,
        64 * 1.1 * 1.7,
        1e-3,
    )


def lip_with_drafts():
    """1 degree on both sides: the lip's top is 1.5 x tan 1 narrower on each side."""
    thin = 1.5 * math.tan(math.radians(1))
    top = _ring(thin, 1 - thin, 6)
    low = _ring(0, 1, 6)
    middle = _ring(0.5 * thin, 1 - 0.5 * thin, 6)
    lip = 1.5 / 6.0 * (low + 4 * middle + top)
    for what, wire, tol in (("an arc", _arc(), 0.25), ("a step", _step(), 1e-2)):
        found = _lip(_split_box(wire), inner_draft=1, outer_draft=1)
        if isinstance(found, str):
            _print(False, "a drafted Lip on %s: refused (%s)" % (what, found))
            continue
        _near("a drafted Lip on %s" % what, found[0], lip, tol)
        _near("a drafted Lip on %s: no overlap" % what, found[2], 0.0, 1e-6)
        _print(found[3], "a drafted Lip on %s: both halves valid" % what)


def lip_on_a_dome():
    ball = Part.makeSphere(150, V(0, 0, -145))
    _lip_is(
        "Lip on a domed parting",
        _lip(_split_box(tool=ball)),
        1.5 * _ring(0, 1, 6),
        1.7 * _ring(0, 1.1, 6),
        0.05,
    )


def lip_on_a_turned_housing():
    """The direction the halves come apart is found from the walls."""
    turn = App.Placement(V(5, 6, 7), App.Rotation(V(1, 2, 3), 40))
    halves = _split_box(_arc())
    names = _inside_edges(halves[0])
    from fission180 import plastic_lip

    turned = [h.transformed(turn.toMatrix(), copy=True) for h in halves]
    base, lid = _body(turned[0], "Base"), _body(turned[1], "Lid")
    made = plastic_lip.make(base.Tip or base, names, dict(LIP))
    _doc().recompute()
    out = turn.Rotation.multVec(V(0, 0, 1))
    _near(
        "a turned housing: the Lip's direction", plastic_lip.rim_of(made).normal.dot(out), 1, 1e-6
    )
    _near(
        "a turned housing: the lip", base.Shape.Volume - halves[0].Volume, 1.5 * _ring(0, 1, 6), 0.2
    )
    _near("a turned housing: no overlap", base.Shape.common(lid.Shape).Volume, 0.0, 1e-6)


def lip_beside_a_riser():
    """A parting line that runs straight up between two levels: said, not built wrong."""
    up = Part.makePolygon([V(-60, 0, 0), V(0, 0, 0), V(0, 0, 6), V(60, 0, 6)])
    halves = _split_box(Part.Wire(up.Edges))
    base = _body(halves[0], "Base")
    _body(halves[1], "Lid")
    names = []
    for i, edge in enumerate(base.Shape.Edges, 1):
        ends = [v.Point for v in edge.Vertexes]
        if all(p.z > -0.01 and abs(p.y) < 23.01 and abs(p.x) < 38.01 for p in ends):
            names.append("Edge%d" % i)
    from fission180 import plastic_lip

    said = ""
    try:
        plastic_lip.make(base.Tip or base, names, dict(LIP))
    except plastic_lip.LipError as exc:
        said = str(exc)
    _print("runs straight up" in said, "a riser is refused with its reason (%s)" % said)


# -- Rest ------------------------------------------------------------------------------------------
def _rest(body, plane, x0, y0, x1, y1):
    from fission180 import plastic, plastic_rest

    sketch = _doc().addObject("Sketcher::SketchObject", "Profile")
    sketch.Placement = plane
    corners = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    _doc().recompute()
    options = plastic_rest.default_options(plastic.rule_for_body(body))
    options.update(thickness=2, draft=0, links={})
    plastic_rest.make(body, [(sketch, "")], options)
    _doc().recompute()
    return body.Shape


def rest_in_a_round_wall():
    """A round tube lying down, R 30 / 28: rests 20 long beside its crown and wholly under its
    skin. Where the wall bulges past the plane the rest needs walls up to it: without them the
    cut left a slot into the tube, and on the other side a skirt hung 4.4 mm into it."""

    def outer(y):
        return math.sqrt(max(0.0, 900 - y * y))

    def inner(y):
        return math.sqrt(max(0.0, 784 - y * y))

    for y0, y1, z in ((8, 20, 26), (-6, 6, 25)):
        App.newDocument()
        tube = Part.makeCylinder(30, 80, V(-40, 0, 0), V(1, 0, 0))
        tube = tube.cut(Part.makeCylinder(28, 76, V(-38, 0, 0), V(1, 0, 0)))
        shape = _rest(
            _body(tube, "Tube"), App.Placement(V(0, 0, z), App.Rotation()), -10, y0, 10, y1
        )
        n = 8000
        step = (y1 - y0 + 4.0) / n
        want = 0.0
        for i in range(n):
            y = y0 - 2 + (i + 0.5) * step
            pocket = max(0.0, inner(y) - (z - 2))  # (2 mm walls round the profile, up to the skin)
            if y < y0 or y > y1:
                want += 24 * pocket * step
                continue
            edge = 20 if y < y0 + 2 or y > y1 - 2 else 4
            want += step * (4 * pocket + edge * (z - min(z - 2, inner(y))) + (20 - edge) * 2)
            want -= step * 20 * (outer(y) - inner(y))
        what = "Rest at z %d, y %d to %d" % (z, y0, y1)
        _near("%s: volume" % what, shape.Volume - tube.Volume, want, 0.02)
        _print(shape.isValid() and len(shape.Shells) == 2, "%s: the tube stays closed" % what)


# -- Web and Rib ------------------------------------------------------------------------------------
def _web(body, plane, segments, **options):
    from fission180 import rib

    sketch = _doc().addObject("Sketcher::SketchObject", "Curves")
    sketch.Placement = plane
    for x0, y0, x1, y1 in segments:
        sketch.addGeometry(Part.LineSegment(V(x0, y0, 0), V(x1, y1, 0)))
    body.addObject(sketch)
    _doc().recompute()
    refs = [(sketch, "Edge%d" % (i + 1)) for i in range(len(segments))]
    before = body.Shape.Volume
    try:
        rib.make(refs, dict(dict(kind="web", thickness=1.2), **options))
    except rib.RibError as exc:
        return str(exc)
    _doc().recompute()
    return body.Shape.Volume - before


def webs_meet_curved_and_leaning_walls():
    """Two crossing webs under a curved lid and in a tray whose walls lean 12 degrees: their
    ends stopped short of the wall at the top (a gap up to 1.1 mm wide)."""

    def total(height, low, high, n=4000):
        step = (high - low) / n
        return sum(height(low + (i + 0.5) * step) for i in range(n)) * step

    def lid_web(draft):
        lean = math.tan(math.radians(draft))

        def area(z):
            thick = 1.2 - 2 * (28 - z) * lean
            half = math.sqrt(784 - z * z)
            along = min(thick, 2 * half)
            return 76 * along + thick * 2 * half - thick * along

        return total(area, 0, 28)

    for draft in (0, 1):
        App.newDocument()
        lid = _body(_half_tube(), "Lid")
        got = _web(lid, App.Placement(), ((-20, 0, 20, 0), (0, -15, 0, 15)), draft_angle=draft)
        if isinstance(got, str):
            _print(False, "webs under a curved lid: refused (%s)" % got)
            continue
        _near("webs under a curved lid, draft %d" % draft, got, lid_web(draft), 0.05)
        _near("draft %d: nothing out of the lid" % draft, lid.Shape.cut(_skin()).Volume, 0, 1e-6)
    App.newDocument()
    lid = _body(_half_tube(), "Lid")
    got = _web(lid, App.Placement(), ((-20, 0, 20, 0), (0, -15, 0, 15)), fillet=0.5)
    _print(not isinstance(got, str), "webs under a curved lid take a 0.5 fillet: %s" % got)

    lean = math.tan(math.radians(12))

    def rect(x, y, z):
        corners = [V(-x, -y, z), V(x, -y, z), V(x, y, z), V(-x, y, z)]
        return Part.makePolygon(corners + corners[:1])

    def funnel(x, y, z):
        return Part.makeLoft(
            [rect(x, y, z), rect(x + 20 * lean, y + 20 * lean, z + 20)], True, True
        )

    tray = funnel(30, 20, 0).cut(funnel(28 + 2 * lean, 18 + 2 * lean, 2))
    App.newDocument()
    body = _body(tray, "Tray")
    plane = App.Placement(V(0, 0, 15), App.Rotation())
    got = _web(body, plane, ((-20, 3, 20, 3), (5, -10, 5, 10)))
    want = total(lambda z: 1.2 * (2 * (28 + z * lean) + 2 * (18 + z * lean)) - 1.44, 2, 15)
    _near("webs in a leaning tray", got if not isinstance(got, str) else None, want, 0.01)


# -- Rounds that OpenCASCADE never comes back from -------------------------------------------------
def _turned(*points):
    """The solid that this outline (radius, height) makes round the Z axis."""
    outline = Part.makePolygon([V(r, 0, z) for r, z in points + points[:1]])
    return Part.Face(outline).revolve(V(), V(0, 0, 1), 360).Solids[0]


def _round_lip(radius):
    """(volume the lip adds, its note) on the rim of a rod of 4 mm, 1 mm wide: a ring round a floor of 3 mm."""
    from fission180 import modify_bodies, plastic_lip

    App.newDocument()
    base = _body(_turned((0, -12), (0, 0), (4, 0), (4, -12)), "Rod")
    before = base.Shape.Volume
    rim = [
        "Edge%d" % i
        for i, edge in enumerate(base.Shape.Edges, 1)
        if isinstance(edge.Curve, Part.Circle) and abs(edge.Vertexes[0].Z) < 1e-9
    ]
    made = plastic_lip.make(base.Tip or base, rim, dict(LIP, type="lip", lip_height=4.5, root_radius=radius))
    _doc().recompute()
    _print(made.isValid() and base.Shape.isValid(), "a lip with a root of %g: the step stands" % radius)
    return base.Shape.Volume - before, getattr(made, modify_bodies.WARNING, "")


def _round_web(radius):
    """The volume that a web along an arc of 10 mm, 2 mm thick, adds on the floor of a round cup, or the refusal."""
    from fission180 import rib

    App.newDocument()
    cup = _body(_turned((0, 0), (0, 4), (16, 4), (16, 20), (18, 20), (18, 0)), "Cup")
    sketch = _doc().addObject("Sketcher::SketchObject", "Curve")
    sketch.Placement = App.Placement(V(0, 0, 14), App.Rotation())
    sketch.addGeometry(Part.ArcOfCircle(Part.Circle(V(), V(0, 0, 1), 10), 2.0, 5.1))
    cup.addObject(sketch)
    _doc().recompute()
    before = cup.Shape.Volume
    try:
        rib.make([(sketch, "Edge1")], dict(kind="web", thickness=2, fillet=radius))
    except rib.RibError as exc:
        return str(exc)
    _doc().recompute()
    return cup.Shape.Volume - before


def rounds_without_an_end():
    """A root radius a hair above the arc it runs along: OpenCASCADE goes round and round for ever, and the window stood
    still with it. Each is tried in the program beside this one first and refused in words; the others are as before."""
    from fission180 import blend_beside, tries_outside

    def lost():
        return tries_outside.STATE["too_long"] + tries_outside.STATE["crashed"]

    blend_beside.PATIENCE[0] = 3.0  # (nobody waits here as long as a person's size is worth)
    try:
        # the ring between 3 and 4 mm, 4.5 high, and what a round of 1 mm fills between it and the floor
        ring, fill = PI * (16 - 9) * 4.5, 2 * PI * ((9 - 4) / 2 - (PI / 4 * 2 + 1 / 3))
        volume, note = _round_lip(1.0)
        _near("a lip on a rod, its root rounded", volume, ring + fill, 1e-6)
        _print(not note, "no note: %r" % note)
        before = lost()
        volume, note = _round_lip(3.0001)
        _near("a lip whose round never ends: left square", volume, ring, 1e-6)
        _print("root radius could not be rounded" in note, "it says so: %s" % note)
        _print(lost() == before + 1, "it was tried beside (%d)" % (lost() - before))

        plain, rounded = _round_web(0.0), _round_web(1.0)
        fits = not isinstance(plain, str) and not isinstance(rounded, str) and rounded > plain
        _print(fits, "a web along an arc, %s, with a round of 1 mm %s" % (plain, rounded))
        before = lost()
        said = _round_web(9.0001)
        _print("fillet where the web meets the part cannot be made" in str(said), "a web's never ends: %s" % said)
        _print(lost() == before + 1, "it was tried beside (%d)" % (lost() - before))
    finally:
        blend_beside.PATIENCE[0] = None


CASES = (
    boss_on_a_slope,
    boss_off_the_crown,
    default_bosses_in_two_round_halves,
    pilot_floor_on_a_slope,
    hook_under_a_steep_lid,
    default_hooks_close,
    lip_on_an_arc,
    lip_on_a_step,
    lip_with_drafts,
    lip_on_a_dome,
    lip_on_a_turned_housing,
    lip_beside_a_riser,
    rest_in_a_round_wall,
    webs_meet_curved_and_leaning_walls,
    rounds_without_an_end,
)


def main():
    for case in CASES:
        App.newDocument()
        try:
            case()
        except Exception:
            _print(
                False,
                "%s: %s" % (case.__name__, traceback.format_exc()[-600:].replace("\n", " | ")),
            )
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("plastic walls done %d" % _state["n"], flush=True)
