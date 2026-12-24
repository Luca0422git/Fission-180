# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull on complex shapes (known issue "work in progress on complex shapes"): rings,
pieces of spheres, freeform faces, faces next to rounds, rounds themselves, and many faces at
once, each against a volume worked out by hand, a valid solid with the expected faces, and a
time limit. Real FreeCAD, no window; run by
Fission180Tests/unit/test_presspull_complex_freecad.py. Prints "presspull complex BAD <what>"
for every failure and "presspull complex done <n>" at the end; "presspull complex time <what>
<s>" for the record. Every case here failed on the code before (presspull_core.py at
1d2b2360): an error, a lip or step left in the result, or (100 rounded holes) 38 s."""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import presspull_blends, presspull_core as pp, presspull_local

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("presspull complex %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _kind(face):
    return type(face.Surface).__name__


def _close(a, b, rel=1e-6):
    return abs(a - b) <= rel * max(1.0, abs(b))


TOOK = {}  # {what: seconds} of each _run


def _forget():
    """Press Pull knows nothing of the parts before."""
    presspull_blends.forget()
    presspull_local.forget()
    pp._UNMOVED.clear()


def _run(what, base, faces, distance, volume, nfaces=None, rel=1e-6, limit=None, again=None):
    """Press Pull `faces` of `base` by `distance`: valid, the volume worked out by hand, the
    number of faces, within `limit` seconds (again: as work_clock.best takes it)."""
    try:
        first = []

        def work():
            notes = []
            made = pp.press_pull(base, faces, distance, report=notes)
            first.append(notes)
            return made

        result, took = work_clock.best(work, limit, again or _forget)
        notes = first[0]
    except Exception as exc:
        _print(False, "%s: %s" % (what, exc))
        return None
    TOOK[what] = took
    print("presspull complex time %s %.2f" % (what, took), flush=True)
    _print(result.isValid(), "%s: a valid solid" % what)
    _print(
        _close(result.Volume, volume, rel),
        "%s: volume %.4f, by hand %.4f" % (what, result.Volume, volume),
    )
    if nfaces is not None:
        _print(len(result.Faces) == nfaces, "%s: %d faces (%d)" % (what, len(result.Faces), nfaces))
    _print(not notes, "%s: no step left (%s)" % (what, " ".join(notes)))
    if limit is not None:
        _print(took < limit, "%s: %.2f s (under %g s)" % (what, took, limit))
    return result


# -- parts ------------------------------------------------------------------------------------
def arch(spline=True, nurbs=False):
    """A block 40 x 40 whose top is an arch of radius 50 across X (z = -30 + sqrt(2500 -
    (x-20)^2)): with `spline` the arch is a B-spline curve extruded along Y (a freeform face,
    "SurfaceOfExtrusion"), with `nurbs` every face is a B-spline surface."""
    r, c = 50.0, -30.0
    end = c + math.sqrt(r * r - 400.0)
    arc = Part.Arc(V(0, 0, end), V(20, 0, c + r), V(40, 0, end))
    top = arc.toBSpline().toShape() if spline else arc.toShape()
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(40, 0, 0)),
            Part.makeLine(V(40, 0, 0), V(40, 0, end)),
            top,
            Part.makeLine(V(0, 0, end), V(0, 0, 0)),
        ]
    )
    solid = Part.Face(wire).extrude(V(0, 40, 0))
    if nurbs:
        solid = solid.toNurbs()
        if solid.ShapeType != "Solid":
            solid = Part.Solid(Part.Shell(solid.Faces))
    return solid


def arch_volume(radius):
    """40 x the area under z = -30 + sqrt(radius^2 - (x-20)^2) for x in 0..40, minus nothing:
    the block's volume when its arch has `radius` around the same axis."""

    def integral(rr):
        f = lambda x: (x * math.sqrt(rr * rr - x * x) + rr * rr * math.asin(x / rr)) / 2.0
        return f(20.0) - f(-20.0)

    return 40.0 * (integral(radius) - 30.0 * 40.0)


def rounded_box(a, b, c, r):
    """The volume of an a x b x c box with every edge rounded r."""
    x, y, z = a - 2 * r, b - 2 * r, c - 2 * r
    return (
        x * y * z
        + 2 * r * (x * y + x * z + y * z)
        + math.pi * r * r * (x + y + z)
        + 4.0 / 3.0 * math.pi * r**3
    )


def ring_volume(hole, r):
    """What the round of radius r on the top edge of a hole of radius `hole` takes away:
    the area r^2(1 - pi/4) turned about the hole's axis (Pappus)."""
    area = r * r * (1.0 - math.pi / 4.0)
    centre = hole + r * (10.0 - 3.0 * math.pi) / (3.0 * (4.0 - math.pi))
    return 2.0 * math.pi * centre * area


def plate(holes=100, rounded=None):
    """A plate 200 x 200 x 10 with a 10 x 10 grid of holes of radius 3 (`holes` of them),
    their top edges rounded by `rounded`."""
    solid = Part.makeBox(200, 200, 10)
    cuts = [
        Part.makeCylinder(3, 10, V(10 + i * 20, 10 + j * 20, 0))
        for i in range(10)
        for j in range(10)
    ][:holes]
    solid = solid.cut(cuts[0].multiFuse(cuts[1:])).removeSplitter()
    if rounded:
        edges = [
            e for e in solid.Edges if _kind_of_edge(e) == "Circle" and e.Vertexes[0].Point.z > 9.0
        ]
        solid = solid.makeFillet(rounded, edges)
    return solid


def _kind_of_edge(edge):
    try:
        return type(edge.Curve).__name__
    except Exception:
        return ""


# -- the cases --------------------------------------------------------------------------------
def check_cone():
    cone = Part.makeCone(10, 5, 10)
    k = math.sqrt(5.0) / 2.0  # 1/cos of the side's slope (5 in 10)

    def frustum(r1, r2):
        return math.pi * 10.0 / 3.0 * (r1 * r1 + r1 * r2 + r2 * r2)

    side = [f for f in cone.Faces if _kind(f) == "Cone"]
    _run("cone side +1", cone, side, 1.0, frustum(10 + k, 5 + k), 3)
    _run("cone side -1", cone, side, -1.0, frustum(10 - k, 5 - k), 3)


def check_ring():
    ring = Part.makeTorus(20, 5)
    _run("whole ring +1", ring, ring.Faces, 1.0, 2 * math.pi**2 * 20 * 36, 1)
    _run("whole ring -1", ring, ring.Faces, -1.0, 2 * math.pi**2 * 20 * 16, 1)


def check_loft():
    """The top of a part whose sides are twisted (a square and a smaller one turned 30 degrees,
    joined by ruled faces): OpenCASCADE never came back from carrying such sides on
    (2026-12-23). At every height the part is the square between the two corners' lines."""

    def corners(share):
        for k in range(4):
            low, high = math.radians(90 * k + 45), math.radians(90 * k + 75)
            yield tuple(
                (1 - share) * 28.0 * f(low) + share * 14.0 * f(high) for f in (math.cos, math.sin)
            )

    def area(share):
        c = list(corners(share))
        return 0.5 * sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(c, c[1:] + c[:1]))

    def between(a, b):  # (a square of heights: Simpson's rule is exact)
        return (b - a) * 30.0 / 6.0 * (area(a) + 4.0 * area((a + b) / 2.0) + area(b))

    wires = [
        Part.makePolygon([App.Vector(x, y, 30.0 * t) for x, y in list(corners(t)) * 2][:5])
        for t in (0, 1)
    ]
    loft = Part.makeLoft(wires, True, True)
    _print(sum(_kind(f) == "BSplineSurface" for f in loft.Faces) == 4, "loft: four twisted sides")
    top = [f for f in loft.Faces if f.CenterOfMass.z > 29.0]
    _run("loft top -3", loft, top, -3.0, between(0.0, 0.9), 6)
    base = [f for f in loft.Faces if f.CenterOfMass.z < 1.0]
    _run("loft base -3", loft, base, -3.0, between(0.1, 1.0), 6)
    rounded, notes = loft.makeFillet(1, top[0].Edges), []
    flat = [f for f in rounded.Faces if f.CenterOfMass.z > 29.99]
    pushed = pp.press_pull(rounded, flat, -3.0, report=notes)
    _print(
        pushed.isValid() and _close(pushed.Volume, between(0.0, 0.9)) and "rounding" in " ".join(notes),
        "loft with a round top -3: the round goes, and it is said (%.4f, %s)" % (pushed.Volume, notes),
    )
    notes = []
    pulled = pp.press_pull(loft, top, 3.0, report=notes)
    _print(
        pulled.isValid() and _close(pulled.Volume, between(0.0, 1.0) + 3.0 * area(1.0)) and notes,
        "loft top +3: straight on, and it is said (%.4f, %s)" % (pulled.Volume, notes),
    )


def check_freeform():
    for nurbs in (False, True):
        part = arch(nurbs=nurbs)
        top = [f for f in part.Faces if f.CenterOfMass.z > 10.0]
        name = "B-spline block" if nurbs else "extruded spline"
        _print(
            len(top) == 1 and _kind(top[0]) not in ("Plane", "Cylinder"),
            "%s: the top is freeform (%s)" % (name, _kind(top[0]) if top else "-"),
        )
        for d in (2.0, -2.0, 5.0, -5.0):
            # the arch's spline is the circle of radius 50 (to 1e-10 inside its ends), so its
            # offset is the circle of radius 50 + d; the sides stay upright. A push is cut by
            # the moved surface continued past the edges, exactly (surface_extend): the moved
            # face is an offset surface, 1e-9 of the volume (an interpolated sheet was 1e-7).
            # FreeCAD's volume of a solid bounded by an offset of a B-spline surface is only
            # good to about 1e-5 (the pieces of a split did not add up to the whole): on the
            # B-spline block the moved face itself is measured instead.
            result = _run(
                "%s top %+g" % (name, d),
                part,
                top,
                d,
                arch_volume(50.0 + d),
                6,
                rel=1e-5 if nurbs else 1e-9,
            )
            if result is None:
                continue
            moved = [
                f
                for f in result.Faces
                if abs(f.CenterOfMass.x - 20.0) < 1.0
                and abs(f.CenterOfMass.y - 20.0) < 1.0
                and f.CenterOfMass.z > 5.0
            ]
            _print(
                len(moved) == 1 and _kind(moved[0]) == "OffsetSurface",
                "%s top %+g: the moved face is the exact offset (%s)"
                % (name, d, [_kind(f) for f in moved]),
            )
            if moved:
                points, _tris = moved[0].tessellate(0.05)
                far = max(abs(math.hypot(p.x - 20.0, p.z + 30.0) - (50.0 + d)) for p in points)
                xs = [p.x for p in points]
                _print(
                    far < 1e-6 and min(xs) < 1e-6 and max(xs) > 40.0 - 1e-6,
                    "%s top %+g: the moved face is on the circle of radius %g from side to side"
                    " (%.1e off)" % (name, d, 50.0 + d, far),
                )


def wavy_block():
    """A block 40 x 40 whose top is a wavy B-spline (z = 20 + 3 sin(x/10) cos(y/10) at the
    5 x 5 points it goes through), its sides the top's edges extruded down to a copy of it
    40 mm lower: every face freeform."""
    points = [
        [V(x * 10, y * 10, 20 + 3 * math.sin(x) * math.cos(y)) for y in range(5)] for x in range(5)
    ]
    surface = Part.BSplineSurface()
    surface.interpolate(points)
    column = surface.toShape().extrude(V(0, 0, -40))
    return column.common(Part.makeBox(40, 40, 100, V(0, 0, -30))).removeSplitter()


def check_wavy():
    """Top and bottom of the wavy block, pulled and pushed 2 mm: the step the moved face would
    leave (it must grow past its edge to meet the sides) is gone, and a push takes material
    (the plain cut had come back with +0.003 mm^3 and passed for a result). Volume: the face's
    area times 2, to the faces' curvature (Steiner: 3 %)."""
    part = wavy_block()
    for where in ("top", "bottom"):
        faces = [
            f
            for f in part.Faces
            if _kind(f) == "BSplineSurface" and ((f.CenterOfMass.z > 0) == (where == "top"))
        ]
        area = sum(f.Area for f in faces)
        for d in (2.0, -2.0):
            what = "wavy block %s %+g" % (where, d)
            try:
                notes = []
                result = pp.press_pull(part, faces, d, report=notes)
            except Exception as exc:
                _print(False, "%s: %s" % (what, exc))
                continue
            change = result.Volume - part.Volume
            _print(result.isValid(), "%s: valid" % what)
            _print(not notes, "%s: no step left (%s)" % (what, " ".join(notes)))
            _print(
                0.97 * area * abs(d) < abs(change) < 1.03 * area * abs(d) and change * d > 0,
                "%s: %+.1f mm^3, about %+.1f" % (what, change, area * d),
            )
            # pushed or pulled: 6 faces. A pull continues the side walls upward on a copy of
            # their surface: face_merge.py makes each wall one face again (it had a seam)
            _print(len(result.Faces) == 6, "%s: 6 faces (%d)" % (what, len(result.Faces)))


def check_rounds():
    box = Part.makeBox(40, 30, 20)
    rounded = box.makeFillet(4, box.Edges)
    top = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.z > 19.0]
    _run("rounded box top +2", rounded, top, 2.0, rounded_box(40, 30, 22, 4), 26)
    _run("rounded box top -2", rounded, top, -2.0, rounded_box(40, 30, 18, 4), 26)
    side = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.x > 39.0]
    _run("rounded box side +3", rounded, side, 3.0, rounded_box(43, 30, 20, 4), 26)
    upright = box.makeFillet(
        5, [e for e in box.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.9]
    )
    rounds = [f for f in upright.Faces if _kind(f) == "Cylinder"]
    corner = 25.0 - 25.0 * math.pi / 4.0
    _run(
        "upright rounds pulled +1: r4",
        upright,
        rounds,
        1.0,
        20 * (1200 - 4 * (16 - 4 * math.pi)),
        10,
    )
    _run(
        "upright rounds pushed -2: r7",
        upright,
        rounds,
        -2.0,
        20 * (1200 - 4 * (49 - 49 * math.pi / 4)),
        10,
    )
    _print(corner > 0, "round corner area")
    balls = [f for f in rounded.Faces if _kind(f) == "Sphere"]
    start = work_clock.start()
    try:
        pp.press_pull(rounded, balls, 1.0)
        _print(False, "corner balls alone: refused")
    except pp.PressPullError as exc:
        _print("corner" in str(exc), "corner balls alone: refused with why (%s)" % exc)
    _print(work_clock.since(start) < 1.0, "corner balls alone: refused at once")


def check_many(limit_first=2.8, limit_again=1.4):
    """The limits are twice what a quiet machine takes (1.4 and 0.7 s): on a busy one the
    processor itself is up to half as slow again (0.99 s for the 0.7)."""
    holes = plate()
    walls = [f for f in holes.Faces if _kind(f) == "Cylinder"]
    _print(len(walls) == 100, "plate: 100 holes")
    for d in (1.0, -1.0):
        _run(
            "100 holes %+g" % d,
            holes,
            walls,
            d,
            200 * 200 * 10 - 100 * math.pi * (3 - d) ** 2 * 10,
            106,
            limit=6.0,
        )
    rounded = plate(rounded=1.0)
    walls = [f for f in rounded.Faces if _kind(f) == "Cylinder"]
    _forget()

    def drag_begun():
        _forget()
        pp.press_pull(rounded, walls, 0.5)

    want = 200 * 200 * 10 - 100 * (math.pi * 2.5**2 * 10 + ring_volume(2.5, 1.0))
    _run("100 rounded holes +0.5 (first)", rounded, walls, 0.5, want, 206, limit=limit_first)
    # the next drag step: the part and the faces are the same, the pieces around the holes
    # are not cut again (presspull_local keeps them for distances up to the next power of 2)
    want = 200 * 200 * 10 - 100 * (math.pi * 2.55**2 * 10 + ring_volume(2.55, 1.0))
    _run(
        "100 rounded holes +0.45 (next step)",
        rounded,
        walls,
        0.45,
        want,
        206,
        limit=limit_again,
        again=drag_begun,
    )
    first = TOOK.get("100 rounded holes +0.5 (first)", 0.0)
    step = TOOK.get("100 rounded holes +0.45 (next step)", 0.0)
    _print(
        step < 0.8 * first,
        "a drag's next step (%.2f s) is quicker than its first (%.2f s)" % (step, first),
    )
    want = 200 * 200 * 10 - 100 * (math.pi * 2.4**2 * 10 + ring_volume(2.4, 1.0))
    _run("100 rounded holes +0.6 (past it)", rounded, walls, 0.6, want, 206, limit=limit_first)
    # piece by piece and made from faces, the very same solid as the whole part the plain way
    for d in (0.5, -0.5):
        try:
            quick = pp.press_pull(rounded, walls, d)
            keep = presspull_local.press_pull
            presspull_local.press_pull = lambda *a, **k: None
            try:
                plain = pp.press_pull(rounded, walls, d)
            finally:
                presspull_local.press_pull = keep

            def corners(shape):
                return sorted((round(v.X, 6), round(v.Y, 6), round(v.Z, 6)) for v in shape.Vertexes)

            _print(
                abs(quick.Volume - plain.Volume) < 1e-6
                and len(quick.Faces) == len(plain.Faces)
                and len(quick.Edges) == len(plain.Edges)
                and corners(quick) == corners(plain)
                and sorted(_kind(f) for f in quick.Faces) == sorted(_kind(f) for f in plain.Faces),
                "100 rounded holes %+g: piece by piece = the plain way (volume, faces, edges,"
                " every corner)" % d,
            )
        except Exception as exc:
            _print(False, "100 rounded holes %+g, both ways: %s" % (d, exc))
    top = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.z > 9.9]
    want = 200 * 200 * 12 - 100 * (math.pi * 9 * 12 + ring_volume(3.0, 1.0))
    _run(
        "top of the plate with 100 rounded holes +2",
        rounded,
        top,
        2.0,
        want,
        206,
        limit=10.0,  # one big face: not done piece by piece (4 s; 6.7 on GitHub beside three other files; 38 the slow way)
    )


def check_tangent():
    """A face whose neighbour is tangent to it (Fusion assumption: a face that stays is
    extended along its own surface; when it cannot reach the moved face, the move is refused
    with the reason, not left with a ledge).
    A dome: a cylinder r10 h10 with a half ball r10 on top (a revolve). Pulled out, the
    cylinder goes on up until it meets the larger ball; pushed in it cannot reach the smaller
    ball: refused. A slot-shaped block: its round end pulled out, the flat sides go on to meet
    it; pushed in, refused."""
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(10, 0, 0)),
            Part.makeLine(V(10, 0, 0), V(10, 0, 10)),
            Part.Arc(
                V(10, 0, 10),
                V(10 * math.cos(math.pi / 4), 0, 10 + 10 * math.sin(math.pi / 4)),
                V(0, 0, 20),
            ).toShape(),
            Part.makeLine(V(0, 0, 20), V(0, 0, 0)),
        ]
    )
    dome = Part.Face(wire).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    if dome.ShapeType != "Solid":
        dome = Part.Solid(Part.Shell(dome.Faces))
    ball = [f for f in dome.Faces if _kind(f) == "Sphere"]
    for d in (2.0, 5.0):
        r = 10.0 + d
        h = 10.0 + math.sqrt(r * r - 100.0)  # where the cylinder meets the ball
        cap = 10.0 + r - h
        want = math.pi * 100.0 * h + math.pi * cap * cap * (3 * r - cap) / 3.0
        _run("dome %+g: the cylinder goes on to meet the ball" % d, dome, ball, d, want, 3)
    for d in (-2.0, -0.5):
        try:
            pp.press_pull(dome, ball, d)
            _print(False, "dome %+g: refused" % d)
        except pp.PressPullError as exc:
            _print("Tangent Chain" in str(exc), "dome %+g: refused with why (%s)" % (d, exc))
    end = Part.Face(
        Part.Wire(
            [
                Part.makeLine(V(0, -5, 0), V(20, -5, 0)),
                Part.Arc(V(20, -5, 0), V(25, 0, 0), V(20, 5, 0)).toShape(),
                Part.makeLine(V(20, 5, 0), V(0, 5, 0)),
                Part.Arc(V(0, 5, 0), V(-5, 0, 0), V(0, -5, 0)).toShape(),
            ]
        )
    ).extrude(V(0, 0, 10))
    # a top split in two halves on the same plane: the other half is no tangent neighbour to
    # extend (it lies on the very same plane); the half moved leaves a step wall beside it
    halves = Part.makeBox(20, 30, 10).fuse(Part.makeBox(20, 30, 10, V(20, 0, 0)))
    half = [f for f in halves.Faces if f.CenterOfMass.z > 9.9 and f.CenterOfMass.x > 20.0]
    _run("half of a split top +3", halves, half, 3.0, 12000.0 + 20 * 30 * 3, None)
    right = [f for f in end.Faces if _kind(f) == "Cylinder" and f.CenterOfMass.x > 10.0]
    grown = 5.0 * math.sqrt(11.0) + 36.0 * math.asin(5.0 / 6.0) - math.pi * 25.0 / 2.0
    _run("slot end +1: the sides go on", end, right, 1.0, end.Volume + 10.0 * grown, 6)
    try:
        pp.press_pull(end, right, -1.0)
        _print(False, "slot end -1: refused")
    except pp.PressPullError as exc:
        _print("Tangent Chain" in str(exc), "slot end -1: refused with why")


def _tool(what, make, want=None, nfaces=None, rel=1e-6):
    """A face tool's result: valid, the volume worked out by hand, the faces, no step note."""
    try:
        notes = []
        result = make(notes)
    except Exception as exc:
        _print(False, "%s: %s" % (what, exc))
        return None
    _print(result.isValid(), "%s: a valid solid" % what)
    if want is not None:
        _print(
            _close(result.Volume, want, rel),
            "%s: volume %.4f, by hand %.4f" % (what, result.Volume, want),
        )
    if nfaces is not None:
        _print(len(result.Faces) == nfaces, "%s: %d faces (%d)" % (what, len(result.Faces), nfaces))
    _print(not notes, "%s: no step left (%s)" % (what, " ".join(notes)))
    return result


def check_face_tools():
    """Replace Face and Move Face on the same tricky shapes (bug hunt after the Press Pull
    work). Before: a flat face replaced or moved onto a parallel plane next to rounds left a
    lip of the old rounds (30 faces, 1.4 to 2.4 cm^3 off); a dome replaced by a plane above
    its middle kept a piece of the ball (its sweep went sideways: the normal at the middle of
    its parameters is on its side); a freeform top replaced by a plane above it kept a step."""
    from fission180 import move_face, replace_face as rf

    def plane(point, normal):
        return Part.Plane(point, normal).toShape(-200, 200, -200, 200)

    box = Part.makeBox(40, 30, 20)
    rounded = box.makeFillet(4, box.Edges)
    top = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.z > 19.0]
    side = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.x > 39.0]
    for z in (25.0, 16.0):
        _tool(
            "replace the rounded box's top by z = %g" % z,
            lambda n, z=z: rf.replace(rounded, top, plane(V(0, 0, z), V(0, 0, 1)), report=n),
            rounded_box(40, 30, z, 4),
            26,
        )
    for d in (3.0, -3.0):
        _tool(
            "move the rounded box's top %+g" % d,
            lambda n, d=d: move_face.move_faces(
                rounded, top, App.Placement(V(0, 0, d), App.Rotation())
            ),
            rounded_box(40, 30, 20 + d, 4),
            26,
        )
    _tool(
        "move the rounded box's side +2 along x",
        lambda n: move_face.move_faces(rounded, side, App.Placement(V(2, 0, 0), App.Rotation())),
        rounded_box(42, 30, 20, 4),
        26,
    )
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(10, 0, 0)),
            Part.makeLine(V(10, 0, 0), V(10, 0, 10)),
            Part.Arc(
                V(10, 0, 10),
                V(10 * math.cos(math.pi / 4), 0, 10 + 10 * math.sin(math.pi / 4)),
                V(0, 0, 20),
            ).toShape(),
            Part.makeLine(V(0, 0, 20), V(0, 0, 0)),
        ]
    )
    dome = Part.Face(wire).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    ball = [f for f in dome.Faces if _kind(f) == "Sphere"]
    _tool(
        "replace the dome's ball by z = 15",
        lambda n: rf.replace(dome, ball, plane(V(0, 0, 15), V(0, 0, 1)), report=n),
        math.pi * 100 * 15,
        3,
    )
    wavy = wavy_block()
    wavy_top = [f for f in wavy.Faces if _kind(f) == "BSplineSurface" and f.CenterOfMass.z > 0]
    high = _tool(
        "replace the wavy top by z = 30",
        lambda n: rf.replace(wavy, wavy_top, plane(V(0, 0, 30), V(0, 0, 1)), report=n),
        None,
        6,
    )
    low = _tool(
        "replace the wavy top by z = 10",
        lambda n: rf.replace(wavy, wavy_top, plane(V(0, 0, 10), V(0, 0, 1)), report=n),
        None,
        6,
    )
    if high is not None and low is not None:
        # the same wavy bottom under both: they differ by the 40 x 40 x 20 between the planes
        _print(
            _close(high.Volume - low.Volume, 32000.0, 1e-6),
            "wavy top by z = 30 and by z = 10 differ by %.4f mm^3 (40 x 40 x 20 = 32000)"
            % (high.Volume - low.Volume),
        )
    end = Part.Face(
        Part.Wire(
            [
                Part.makeLine(V(0, -5, 0), V(20, -5, 0)),
                Part.Arc(V(20, -5, 0), V(25, 0, 0), V(20, 5, 0)).toShape(),
                Part.makeLine(V(20, 5, 0), V(0, 5, 0)),
                Part.Arc(V(0, 5, 0), V(-5, 0, 0), V(0, -5, 0)).toShape(),
            ]
        )
    ).extrude(V(0, 0, 10))
    right = [f for f in end.Faces if _kind(f) == "Cylinder" and f.CenterOfMass.x > 10.0]
    for x in (27.0, 22.0):
        _tool(
            "replace the slot's round end by x = %g" % x,
            lambda n, x=x: rf.replace(end, right, plane(V(x, 0, 0), V(1, 0, 0)), report=n),
            (math.pi * 25 / 2 + 10 * x) * 10,
            6,
        )


def _dome():
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(10, 0, 0)),
            Part.makeLine(V(10, 0, 0), V(10, 0, 10)),
            Part.Arc(
                V(10, 0, 10),
                V(10 * math.cos(math.pi / 4), 0, 10 + 10 * math.sin(math.pi / 4)),
                V(0, 0, 20),
            ).toShape(),
            Part.makeLine(V(0, 0, 20), V(0, 0, 0)),
        ]
    )
    return Part.Face(wire).revolve(V(0, 0, 0), V(0, 0, 1), 360)


def _slot():
    return Part.Face(
        Part.Wire(
            [
                Part.makeLine(V(0, -5, 0), V(20, -5, 0)),
                Part.Arc(V(20, -5, 0), V(25, 0, 0), V(20, 5, 0)).toShape(),
                Part.makeLine(V(20, 5, 0), V(0, 5, 0)),
                Part.Arc(V(0, 5, 0), V(-5, 0, 0), V(0, -5, 0)).toShape(),
            ]
        )
    ).extrude(V(0, 0, 10))


def check_delete():
    """Delete Face where the neighbours cannot simply be extended (they were refused): one
    round of a box whose every edge is rounded (that edge becomes sharp, the others stay round:
    the same as Fillet on the other 11 edges), a dome's ball (the cylinder gets a flat top), a
    slot's round end (cut flat where its sides end)."""
    from fission180 import delete

    box = Part.makeBox(40, 30, 20)
    rounded = box.makeFillet(4, box.Edges)
    one = [f for f in rounded.Faces if _kind(f) == "Cylinder"][0]
    edge = min(box.Edges, key=lambda e: e.distToShape(Part.Vertex(one.CenterOfMass))[0])
    reference = box.makeFillet(4, [e for e in box.Edges if not e.isSame(edge)])
    _tool(
        "delete one round of a box rounded all round",
        lambda n: delete.heal(rounded, [one]),
        reference.Volume,
        len(reference.Faces),
    )
    dome = _dome()
    _tool(
        "delete the dome's ball",
        lambda n: delete.heal(dome, [f for f in dome.Faces if _kind(f) == "Sphere"]),
        math.pi * 100 * 10,
        3,
    )
    slot = _slot()
    _tool(
        "delete the slot's round end",
        lambda n: delete.heal(
            slot, [f for f in slot.Faces if _kind(f) == "Cylinder" and f.CenterOfMass.x > 10]
        ),
        (math.pi * 25 / 2 + 200) * 10,
        6,
    )


def check_delete_more():
    """Delete Face, more cases Fusion heals: a pocket's floor (it opens through: G), one
    chamfer of a chamfer chain (that edge sharp, the others chamfered: the same as Chamfer on
    the other edges), a boss on a curved face (the curved face is whole again)."""
    from fission180 import delete

    box = Part.makeBox(40, 30, 20)
    pocket = box.cut(Part.makeBox(10, 10, 5, V(15, 10, 15)))
    floor = [f for f in pocket.Faces if _kind(f) == "Plane" and abs(f.CenterOfMass.z - 15) < 1e-9]
    _tool(
        "delete a pocket's floor: it opens through",
        lambda n: delete.heal(pocket, floor),
        24000 - 10 * 10 * 20,
        10,
    )

    def top_edge(e):
        return all(abs(v.Point.z - 20) < 1e-9 for v in e.Vertexes)

    chain = box.makeChamfer(2, [e for e in box.Edges if top_edge(e)])
    right = [
        f
        for f in chain.Faces
        if _kind(f) == "Plane" and 0.1 < abs(f.normalAt(0, 0).z) < 0.99 and f.CenterOfMass.x > 39
    ]
    others = [
        e
        for e in box.Edges
        if top_edge(e) and not all(abs(v.Point.x - 40) < 1e-9 for v in e.Vertexes)
    ]
    reference = box.makeChamfer(2, others)
    _tool(
        "delete one chamfer of a chain",
        lambda n: delete.heal(chain, right),
        reference.Volume,
        len(reference.Faces),
    )
    cylinder = Part.makeCylinder(20, 40)
    with_boss = cylinder.fuse(Part.makeCylinder(4, 10, V(15, 0, 20), V(1, 0, 0))).removeSplitter()
    boss = [
        f
        for f in with_boss.Faces
        if f.CenterOfMass.x > 19.5
        and not (_kind(f) == "Cylinder" and abs(f.Surface.Radius - 20) < 1e-6)
    ]
    _tool(
        "delete a boss on a curved face", lambda n: delete.heal(with_boss, boss), cylinder.Volume, 3
    )


def check_live():
    """Press Pull's live picture against the exact result: shown only where every point of it
    lies on the exact solid (1e-4 mm); where its points cannot follow (a tangent neighbour,
    rounds whose radius changes, a freeform face: off by up to the whole distance), none is
    shown and the exact preview follows on pauses."""
    from fission180 import live_shapes as ls

    def names(shape, pred):
        return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if pred(f)]

    box = Part.makeBox(40, 30, 20)
    rounded = box.makeFillet(4, box.Edges)
    upright = box.makeFillet(
        5, [e for e in box.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.9]
    )
    holes = plate(holes=20, rounded=1.0)
    cone = Part.makeCone(10, 5, 10)
    dome = _dome()
    slot = _slot()
    wavy = wavy_block()
    cases = [
        ("dome +2", dome, names(dome, lambda f: _kind(f) == "Sphere"), 2.0, False),
        (
            "slot end +1",
            slot,
            names(slot, lambda f: _kind(f) == "Cylinder" and f.CenterOfMass.x > 10),
            1.0,
            False,
        ),
        (
            "wavy top +2",
            wavy,
            names(wavy, lambda f: _kind(f) == "BSplineSurface" and f.CenterOfMass.z > 0),
            2.0,
            False,
        ),
        (
            "upright rounds +1",
            upright,
            names(upright, lambda f: _kind(f) == "Cylinder"),
            1.0,
            False,
        ),
        (
            "rounded box top +2",
            rounded,
            names(rounded, lambda f: _kind(f) == "Plane" and f.CenterOfMass.z > 19),
            2.0,
            True,
        ),
        (
            "rounded box top -2",
            rounded,
            names(rounded, lambda f: _kind(f) == "Plane" and f.CenterOfMass.z > 19),
            -2.0,
            True,
        ),
        ("cone side +1", cone, names(cone, lambda f: _kind(f) == "Cone"), 1.0, True),
        ("20 rounded holes +0.5", holes, names(holes, lambda f: _kind(f) == "Cylinder"), 0.5, True),
    ]
    for label, shape, picked, d, shown in cases:
        try:
            pic = ls.OffsetPicture(shape, picked)
            values = {"distance": d}
            shows = pic.shows(values)
            if not shows:
                _print(not shown, "live picture %s: none (its points cannot follow)" % label)
                continue
            exact = pp.press_pull(shape, [shape.getElement(x) for x in picked], d)
            faces, lines = pic.points_at(values)
            points = faces + lines
            worst = max(exact.distToShape(Part.Vertex(V(*q)))[0] for q in points)
            _print(
                worst < 1e-4,
                "live picture %s: on the exact solid (worst %.6f mm over %d points)"
                % (label, worst, len(points)),
            )
        except Exception as exc:
            _print(False, "live picture %s: %s" % (label, exc))


# -- flat parts: every face, or some faces, moved (report 2026-12-20, issue 2) ---------------------
def _cut_half(shape, normal, offset, size=1000.0):
    """`shape` without what lies beyond the plane normal . x = offset."""
    big = Part.makeBox(size, size, size, V(-size / 2, -size / 2, 0))
    big.Placement = App.Placement(normal * offset, App.Rotation(V(0, 0, 1), normal))
    return shape.cut(big)


def _corner_cut_box():
    """A 20 x 15 x 10 box with two corners cut off by slanted planes: 8 flat faces, convex."""
    shape = Part.makeBox(20, 15, 10)
    for a, b, c in ((V(14, 15, 10), V(20, 9, 10), V(20, 15, 5)), (V(0, 0, 7), V(4, 0, 10), V(0, 3, 10))):
        n = (b - a).cross(c - a)
        n.normalize()
        if n.dot(V(10, 7.5, 5) - a) > 0:
            n = n * -1
        shape = _cut_half(shape, n, n.dot(a))
    return shape.Solids[0]


def _planes(shape):
    return [(pp.face_normal(f), pp.face_normal(f).dot(f.Vertexes[0].Point)) for f in shape.Faces]


def _convex_moved(shape, moved, distance):
    """The convex part with the faces numbered in `moved` moved: the half-spaces of its
    planes (the moved ones shifted) cut from a big block. Worked out without Press Pull."""
    out = Part.makeBox(200, 200, 200, V(-100, -100, -100))
    for i, (n, d) in enumerate(_planes(shape)):
        out = _cut_half(out, n, d + (distance if i in moved else 0.0))
    return out


def check_polyhedron():
    base = _corner_cut_box()
    slanted = [i for i, f in enumerate(base.Faces)
               if min(abs(c) for c in pp.face_normal(f)) > 0.1]
    beside = [i for i, f in enumerate(base.Faces) if i not in slanted
              and any(e.isSame(g) for g in base.Faces[slanted[1]].Edges for e in f.Edges)]
    cases = [("every face of a box with two corners cut, +0.2", list(range(8)), 0.2),
             ("every face of it, -0.2", list(range(8)), -0.2),
             ("one face beside a slanted corner, +0.2", beside[:1], 0.2),
             ("one face beside a slanted corner, -0.2", beside[:1], -0.2),
             ("two faces beside it and the corner, +1.5", beside[:2] + slanted[1:], 1.5),
             ("all faces but one, +0.2", list(range(1, 8)), 0.2)]
    for what, moved, distance in cases:
        want = _convex_moved(base, moved, distance)
        result = _run(what, base, [base.Faces[i] for i in moved], distance, want.Volume, nfaces=8)
        if result is not None:
            smallest = min(f.Area for f in result.Faces)
            _print(smallest > 1.0, "%s: no strip or sliver face (smallest %.4f mm2)" % (what, smallest))
    # not convex: an L with a square hole, every face out 0.2 (sharp corners)
    ell = Part.makeBox(20, 10, 5).fuse(Part.makeBox(10, 20, 5)).removeSplitter()
    ell = ell.cut(Part.makeBox(4, 4, 5, V(3, 3, 0))).Solids[0]
    area = 20.4 * 10.4 + 10.4 * 10.0 - 3.6 * 3.6
    _run("every face of an L with a hole, +0.2", ell, list(ell.Faces), 0.2, area * 5.4,
         nfaces=len(ell.Faces))
    # many faces: a 34-sided prism with a slanted top, every face out 0.2 (the report's 70)
    points = [V(30 * math.cos(2 * math.pi * k / 34) * (1.0 + 0.15 * (k % 3)),
                20 * math.sin(2 * math.pi * k / 34) * (1.0 + 0.1 * (k % 2)), 0) for k in range(34)]
    prism = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, 15))
    top = V(0.2, 0.1, 1)
    top.normalize()
    prism = _cut_half(prism, top, top.dot(V(0, 0, 12))).Solids[0]
    want = prism.makeOffsetShape(0.2, 1e-7, False, False, 0, 2, False)
    result = _run("every face of a 36-face prism, +0.2", prism, list(prism.Faces), 0.2,
                  want.Volume, nfaces=len(prism.Faces))
    if result is not None:
        strips = [f.Area for f in result.Faces if f.Area < 0.5]
        _print(not strips, "every face of a 36-face prism: no strip of 0.2 mm (%s)" % strips[:4])


def main():
    for check in (
        check_cone,
        check_ring,
        check_loft,
        check_freeform,
        check_wavy,
        check_rounds,
        check_tangent,
        check_face_tools,
        check_delete,
        check_delete_more,
        check_live,
        check_many,
        check_polyhedron,
    ):
        try:
            check()
        except Exception as exc:
            _print(False, "%s: %s" % (check.__name__, exc))
    print("presspull complex done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
