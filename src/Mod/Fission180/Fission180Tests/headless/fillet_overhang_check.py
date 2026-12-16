# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers that run off the face next to their edge, cut flush by the face they
run into, as Fusion builds them: run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_overhang_freecad.py runs it).

Luca, 2026-12-15 (bug 5): rounds on the foot of a triangular prism standing on a cylinder's
top, wider than the ledge, are built by Fusion, each cut flush by the cylinder's wall, corners
included; Fission 180 refused anything above 1.97 mm. The route: fillet_robust._overhang
(the part with the ledge made longer past its rim, blended in OpenCASCADE's one run and cut
back; else the fill swept from the section, mitred, trimmed: fillet_section.overhang).

Body1 (as Luca's): a cylinder of radius 24, 113 high; on its top a prism whose triangle's
corners are 22 mm from the axis (a 2 mm ledge at each corner, 13 mm in the middle of a side),
up to z = 140. Body2 (assumed: Luca's design is not here): a chevron (">") 20 high standing on
a plate 50 x 40 x 5, its tip a 4 mm face at x = 48, 2 mm from the plate's edge; the round on
the tip's foot runs past the plate's edge.

Every case checks: one valid solid (also OpenCASCADE's BOPCheck), the part grown by the volume
worked out another way, within VOLUME_TOL:
  - an integral (`strip_volume`): the walls are upright and the ledge level, so a point of the
    fill at distance d from the wall is kept along a stretch of the edge's line that does not
    depend on its height: the ends (the side of the next face, or the plane halving the
    corner where two picked feet meet) and the outline (the cylinder's radius, the plate's
    edge) are worked out exactly for each d, and the section's height at d integrated;
  - the same blend built by the kernel's one run on a wider part (the cylinder of radius 60,
    the plate 70 long) and cut back to the outline (common with the cylinder of radius 24, the
    box up to x = 50): Fusion's behaviour as "the round as if the ledge were wide, cut by
    the wall" (the only expected value for the prism's foot with its vertical edge, where the
    corner is OpenCASCADE's own);
nothing outside the outline; the round tangent to the wall where it lands on it (and to the
ledge where the ledge is wider than the round); the wall beyond the rim cut flush (a face of
the cylinder of radius 24 / of the plane x = 50 that reaches above the ledge). Also: the plain
cases the kernel builds in one run are not changed (fillet_robust.used() None, the kernel's
own solid), the step made by blend.make_best (what OK makes) is Fission 180's and its solid is
the trial's (the preview's), the largest size that fits is not limited by the ledge, and the
kernel's broken solid (valid, edges at 14 mm tolerances) at the foot's three corners is not
taken. Prints "fillet overhang OK|BAD <what>" per check, "fillet overhang done <n>".
"""

import math

import FreeCAD as App
import Part

from fission180 import blend, fillet_robust, fillet_sets

V = App.Vector
VOLUME_TOL = 2e-5  # relative to the volume the blend adds or takes (plus 1e-4 mm3)
# two of OpenCASCADE's corner patches (a foot with the upright edge) built on two different
# wider parts: the kernel approximates them within 1e-4 mm, over a few mm2
CORNER_ABS = 1e-3
ANGLE_TOL = 1e-3  # rad: tangent
_checks = {"n": 0}

R_CYL, H_CYL, R_CORNER, TOP = 24.0, 113.0, 22.0, 140.0
GL5 = (
    (0.0, 0.5688888888888889),
    (-0.5384693101056831, 0.4786286704993665),
    (0.5384693101056831, 0.4786286704993665),
    (-0.9061798459386640, 0.2369268850561891),
    (0.9061798459386640, 0.2369268850561891),
)


def _print(ok, what):
    _checks["n"] += 1
    print("fillet overhang %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


# -- the parts -----------------------------------------------------------------------------------
def _triangle():
    """The prism's corners (2D, counter-clockwise)."""
    return [
        (
            R_CORNER * math.cos(math.radians(90 + 120 * k)),
            R_CORNER * math.sin(math.radians(90 + 120 * k)),
        )
        for k in range(3)
    ]


def body1(radius=R_CYL):
    cylinder = Part.makeCylinder(radius, H_CYL)
    corners = [V(x, y, H_CYL) for x, y in _triangle()]
    prism = Part.Face(Part.makePolygon(corners + [corners[0]])).extrude(V(0, 0, TOP - H_CYL))
    return Part.Solid(cylinder.fuse(prism).removeSplitter().Shells[0])


CHEVRON = [(16, 6), (24, 6), (48, 18), (48, 22), (24, 34), (16, 34), (38, 20)]
PLATE, PLATE_TOP, CHEVRON_TOP = 50.0, 5.0, 25.0


def body2(length=PLATE):
    plate = Part.makeBox(length, 40, PLATE_TOP)
    points = [V(x, y, PLATE_TOP) for x, y in CHEVRON]
    prism = Part.Face(Part.makePolygon(points + [points[0]])).extrude(
        V(0, 0, CHEVRON_TOP - PLATE_TOP)
    )
    return Part.Solid(plate.fuse(prism).removeSplitter().Shells[0])


def _edge_between(shape, a, b):
    """Index (1-based) of the straight edge of `shape` from point a to point b (either way)."""
    for i, edge in enumerate(shape.Edges, start=1):
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) != 2:
            continue
        if ((ends[0] - a).Length < 1e-6 and (ends[1] - b).Length < 1e-6) or (
            (ends[0] - b).Length < 1e-6 and (ends[1] - a).Length < 1e-6
        ):
            return i
    raise ValueError("no edge from %s to %s" % (a, b))


def body1_edges(shape):
    """(feet, upright): the prism's three foot edges (corner k to k + 1) and its upright edge
    at corner 0, as indexes of `shape`."""
    corners = _triangle()
    feet = [
        _edge_between(
            shape,
            V(corners[k][0], corners[k][1], H_CYL),
            V(corners[(k + 1) % 3][0], corners[(k + 1) % 3][1], H_CYL),
        )
        for k in range(3)
    ]
    upright = _edge_between(
        shape, V(corners[0][0], corners[0][1], H_CYL), V(corners[0][0], corners[0][1], TOP)
    )
    return feet, upright


def body2_tip(shape):
    return _edge_between(shape, V(48, 18, PLATE_TOP), V(48, 22, PLATE_TOP))


# -- the volume the blend adds, worked out without OpenCASCADE --------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _outward(polygon, k):
    """The outward normal (2D unit) of the side from corner k to k + 1 of a counter-clockwise
    polygon, and the side's direction."""
    a, b = polygon[k], polygon[(k + 1) % len(polygon)]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    return (dy / length, -dx / length), (dx / length, dy / length)


def strip_volume(kind, size, polygon, k, mitres, outline, breaks=(), panels=1500):
    """What the blend of the foot of side k of the upright prism `polygon` (2D, counter-
    clockwise) adds on a level face: for each distance d from the wall, the stretch of the
    side's line kept (between its two ends: the next side's plane, or with `mitres` the plane
    halving the corner, d(this) >= d(next); and `outline(q0, t)` -> (lo, hi) or None), times
    the section's height there (round of radius `size`: size - sqrt(size^2 - (size - d)^2);
    bevel: size - d), integrated (composite 5-point Gauss-Legendre; the round in the angle
    phi, d = size (1 - cos phi), so the integrand is smooth; split at `breaks`, the distances
    where the outline jumps: the plate's edge parallel to the wall)."""
    n, t = _outward(polygon, k)
    p0, p1 = polygon[k], polygon[(k + 1) % len(polygon)]
    count = len(polygon)
    n_prev, _t = _outward(polygon, (k - 1) % count)
    n_next, _t = _outward(polygon, (k + 1) % count)
    ends = [(n_prev, p0), (n_next, p1)]

    def stretch(d):
        q0 = (p0[0] + d * n[0], p0[1] + d * n[1])
        lo, hi = -1e30, 1e30
        for normal, point in ends:
            a = _dot(normal, t)
            b = (d if mitres else 0.0) - _dot(normal, _sub(q0, point))
            if abs(a) < 1e-15:
                if b < 0:
                    return 0.0
                continue
            if a > 0:
                hi = min(hi, b / a)
            else:
                lo = max(lo, b / a)
        kept = outline(q0, t)
        if kept is None:
            return 0.0
        lo, hi = max(lo, kept[0]), min(hi, kept[1])
        return max(0.0, hi - lo)

    def integral(f, lo, hi, count):
        width, total = (hi - lo) / count, 0.0
        for i in range(count):
            middle = lo + (i + 0.5) * width
            for x, w in GL5:
                total += 0.5 * width * w * f(middle + 0.5 * width * x)
        return total

    if kind == "fillet":
        cuts = [math.acos(1.0 - d / size) for d in breaks if 0.0 < d < size]

        def f(phi):
            d = size * (1.0 - math.cos(phi))
            return stretch(d) * size * (1.0 - math.sin(phi)) * size * math.sin(phi)

        top = math.pi / 2.0
    else:
        cuts = [d for d in breaks if 0.0 < d < size]

        def f(d):
            return stretch(d) * (size - d)

        top = size
    edges = [0.0] + sorted(cuts) + [top]
    return sum(
        integral(f, a, b, max(50, int(panels * (b - a) / top)))
        for a, b in zip(edges, edges[1:])
        if b > a
    )


def cylinder_outline(radius):
    def outline(q0, t):
        half = _dot(q0, t)
        disc = half * half - (_dot(q0, q0) - radius * radius)
        if disc < 0:
            return None
        root = math.sqrt(disc)
        return (-half - root, -half + root)

    return outline


def plane_outline(x_max):
    def outline(q0, t):
        if abs(t[0]) < 1e-15:
            return (-1e30, 1e30) if q0[0] <= x_max else None
        s = (x_max - q0[0]) / t[0]
        return (-1e30, s) if t[0] > 0 else (s, 1e30)

    return outline


def _ccw(polygon):
    area = sum(
        polygon[i][0] * polygon[(i + 1) % len(polygon)][1]
        - polygon[(i + 1) % len(polygon)][0] * polygon[i][1]
        for i in range(len(polygon))
    )
    return polygon if area > 0 else list(reversed(polygon))


# -- checks of a result --------------------------------------------------------------------------
def _close(got, want, scale, absolute=1e-4):
    return abs(got - want) <= VOLUME_TOL * abs(scale) + absolute


def _normal(face, point):
    u, v = face.Surface.parameter(point)
    normal = face.normalAt(u, v)
    normal.normalize()
    return normal


def tangent_at(shape, point):
    """The largest angle (rad) between the faces of `shape` that meet at `point`, or None
    when fewer than two faces are there."""
    vertex = Part.Vertex(point)
    faces = [f for f in shape.Faces if f.distToShape(vertex)[0] < 1e-5]
    if len(faces) < 2:
        return None
    normals = [_normal(f, point) for f in faces]
    return max(a.getAngle(b) for i, a in enumerate(normals) for b in normals[i + 1 :])


def _sound(name, result):
    ok = result is not None and len(result.Solids) == 1 and result.isValid()
    bop = False
    if ok:
        try:
            result.check(True)
            bop = True
        except Exception:
            bop = False
    _print(ok and bop, "%s: one valid solid (BOPCheck too)" % name)
    return ok


def _trial(kind, shape, refs, size):
    options = (
        {"radius": size}
        if kind == "fillet"
        else dict(blend.default_options("chamfer"), distance=size, distance2=size)
    )
    return blend.trial(kind, blend.ShapeInfo(shape), refs, options), fillet_robust.used()


def _flush(shape, test, above):
    """True when a face of `shape` that `test` accepts reaches above z = `above`."""
    return any(test(f) and f.BoundBox.ZMax > above for f in shape.Faces)


def _on_cylinder24(face):
    surface = face.Surface
    return (
        surface.__class__.__name__ == "Cylinder"
        and abs(surface.Radius - R_CYL) < 1e-6
        and abs(abs(surface.Axis.z) - 1.0) < 1e-9
    )


def _on_plate_edge(face):
    surface = face.Surface
    return (
        surface.__class__.__name__ == "Plane"
        and abs(abs(surface.Axis.x) - 1.0) < 1e-9
        and abs(face.BoundBox.XMin - PLATE) < 1e-6
        and abs(face.BoundBox.XMax - PLATE) < 1e-6
    )


# -- Body1 -------------------------------------------------------------------------------------
def _wide_body1(kind, size, pick):
    """The same blend by the kernel's one run on the prism standing on a cylinder of radius
    60, cut back to the cylinder of radius 24: (volume it adds to Body1, sound)."""
    wide = body1(60.0)
    feet, upright = body1_edges(wide)
    items = [(i, size, size) for i in pick(feet, upright)]
    built = fillet_sets.kernel_once(kind, wide, items)
    trimmed = built.common(Part.makeCylinder(R_CYL, 400, V(0, 0, -100)))
    return trimmed.Volume - body1().Volume, fillet_robust.sound(built, wide)


def case_body1():
    shape = body1()
    feet, upright = body1_edges(shape)
    triangle = _ccw(_triangle())
    # (the triangle is counter-clockwise from corner 0: side k is feet[k])
    outside = Part.makeCylinder(80, 60, V(0, 0, H_CYL - 1)).cut(
        Part.makeCylinder(R_CYL, 62, V(0, 0, H_CYL - 2))
    )
    picks = {
        "one foot": lambda f, u: [f[0]],
        "all feet": lambda f, u: list(f),
        "a foot and the upright edge": lambda f, u: [f[0], u],
    }
    for kind in ("fillet", "chamfer"):
        for size in (3.59, 7.5):
            for what, pick in picks.items():
                if kind == "chamfer" and what == "a foot and the upright edge":
                    continue
                name = "Body1 %s %g on %s" % (kind, size, what)
                try:
                    result, route = _trial(
                        kind, shape, ["Edge%d" % i for i in pick(feet, upright)], size
                    )
                except blend.BlendError as exc:
                    _print(False, "%s: built (refused: %s)" % (name, exc))
                    continue
                _print(True, "%s: built (route %s)" % (name, route))
                if not _sound(name, result):
                    continue
                grew = result.Volume - shape.Volume
                wide, wide_sound = _wide_body1(kind, size, pick)
                _print(wide_sound, "%s: the wide part's one run is sound" % name)
                if what != "a foot and the upright edge":
                    sides = [0] if what == "one foot" else [0, 1, 2]
                    want = sum(
                        strip_volume(
                            kind, size, triangle, k, what == "all feet", cylinder_outline(R_CYL)
                        )
                        for k in sides
                    )
                    _print(
                        _close(grew, want, want),
                        "%s: adds %.5f mm3, the integral %.5f" % (name, grew, want),
                    )
                corner = CORNER_ABS if what == "a foot and the upright edge" else 1e-4
                _print(
                    _close(grew, wide, wide, corner),
                    "%s: adds %.5f mm3, the wide part's one run cut back %.5f" % (name, grew, wide),
                )
                out = result.common(outside).Volume
                _print(out < 1e-6, "%s: nothing outside the cylinder (%.2g mm3)" % (name, out))
                _print(
                    _flush(result, _on_cylinder24, H_CYL + 0.05),
                    "%s: the cylinder's wall cut it flush (a face of it above the ledge)" % name,
                )
                if kind == "fillet":
                    # where the round leaves the prism's side, in the middle of the foot, and
                    # where it lands on the ledge there (13 mm wide: wider than the round)
                    n, _t = _outward(triangle, 0)
                    a, b = triangle[0], triangle[1]
                    middle = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
                    on_wall = V(middle[0], middle[1], H_CYL + size)
                    on_ledge = V(middle[0] + size * n[0], middle[1] + size * n[1], H_CYL)
                    for where, point in (("the prism's side", on_wall), ("the ledge", on_ledge)):
                        angle = tangent_at(result, point)
                        _print(
                            angle is not None and angle < ANGLE_TOL,
                            "%s: tangent to %s in the middle of the foot (%s rad)"
                            % (name, where, angle),
                        )
                if what == "a foot and the upright edge":
                    corner = triangle[0]
                    halfway = V(corner[0], corner[1], (H_CYL + TOP) / 2.0)
                    rounds = [
                        f
                        for f in result.Faces
                        if f.Surface.__class__.__name__ == "Cylinder"
                        and abs(f.Surface.Radius - size) < 1e-6
                        and abs(abs(f.Surface.Axis.z) - 1.0) < 1e-9
                    ]
                    _print(
                        bool(rounds)
                        and min(f.distToShape(Part.Vertex(halfway))[0] for f in rounds) < size,
                        "%s: the upright edge is rounded" % name,
                    )


def case_body1_plain():
    """What the kernel builds in one run is not changed: the prism on a wide cylinder (no
    ledge in the way), and on Body1 a small round on one foot and the upright edge alone."""
    wide = body1(60.0)
    feet, upright = body1_edges(wide)
    shape = body1()
    feet1, upright1 = body1_edges(shape)
    # (a foot with the upright edge is not here: where an inside corner and an outside edge
    # meet beside an unpicked edge, fillet_robust builds the two in turn before the one run
    # is tried, whatever the size; that is fix/fillet-limit-ok's)
    for name, part, refs, size in (
        ("wide part, one foot 3.59", wide, [feet[0]], 3.59),
        ("wide part, all feet 7.5", wide, list(feet), 7.5),
        ("wide part, the upright edge 7.5", wide, [upright], 7.5),
        ("Body1, one foot 1", shape, [feet1[0]], 1.0),
        ("Body1, the upright edge 7.5", shape, [upright1], 7.5),
    ):
        result, route = _trial("fillet", part, ["Edge%d" % i for i in refs], size)
        kernel = fillet_sets.kernel_once("fillet", part, [(i, size, size) for i in refs])
        _print(
            route is None and abs(result.Volume - kernel.Volume) < 1e-9,
            "plain %s: the kernel's one run, unchanged (route %s, %.6f vs %.6f)"
            % (name, route, result.Volume, kernel.Volume),
        )


def case_body1_broken_kernel():
    """The kernel's one run of the three feet at 2.5 mm "succeeds" with a solid FreeCAD calls
    valid whose edges need 10 mm tolerances (its corners bite into the upright edges): not
    taken; the overhang route builds the feet instead."""
    shape = body1()
    feet, _upright = body1_edges(shape)
    try:
        raw = fillet_sets.kernel_once("fillet", shape, [(i, 2.5, 2.5) for i in feet])
        blown = raw.isValid() and fillet_robust.blown(raw, shape)
    except Exception:
        blown = None
    _print(blown is not False, "the kernel's three feet at 2.5 are blown (%s)" % blown)
    result, route = _trial("fillet", shape, ["Edge%d" % i for i in feet], 2.5)
    want = sum(
        strip_volume("fillet", 2.5, _ccw(_triangle()), k, True, cylinder_outline(R_CYL))
        for k in range(3)
    )
    grew = result.Volume - shape.Volume
    _print(
        route == "overhang" and not fillet_robust.blown(result, shape) and _close(grew, want, want),
        "the three feet at 2.5: route %s, adds %.5f mm3, the integral %.5f" % (route, grew, want),
    )


def case_body1_limit():
    """The largest size that fits (value_limits bisects on blend.trial) is not the ledge's
    1.97 mm any more: every radius up to 10 mm builds, alone and with the upright edge; on
    one foot it ends where the round would stand on neither face (the prism is 27 high)."""
    shape = body1()
    info = blend.ShapeInfo(shape)
    feet, upright = body1_edges(shape)
    for what, refs in (
        ("one foot", [feet[0]]),
        ("all feet", list(feet)),
        ("a foot and the upright edge", [feet[0], upright]),
    ):
        refs = ["Edge%d" % i for i in refs]
        largest = blend.max_size("fillet", info, refs, {"radius": 1.0}, 10.0, budget=120.0)
        _print(
            largest is not None and largest > 9.99,
            "Body1 %s: no limit up to 10 mm (largest that fits %s)" % (what, largest),
        )
    largest = blend.max_size(
        "fillet", info, ["Edge%d" % feet[0]], {"radius": 1.0}, 40.0, budget=120.0
    )
    _print(
        largest is not None and 26.0 < largest <= TOP - H_CYL + 1e-6,
        "Body1 one foot: limited only where the round stands on neither face (%s)" % largest,
    )


def case_body1_step():
    """OK makes Fission 180's step (blend.make_best: only another route builds these) and its
    solid is the trial's, which the dialog previews."""
    from fission180 import bodies

    doc = App.newDocument("FilletOverhang")
    try:
        shape = body1()
        feet, upright = body1_edges(shape)
        for what, refs in (
            ("all feet", list(feet)),
            ("a foot and the upright edge", [feet[0], upright]),
        ):
            body = bodies.new_body(doc, "Body1 " + what)
            base = doc.addObject("Part::Feature", "Imported")
            base.Shape = shape
            body.BaseFeature = base
            doc.recompute()
            names = ["Edge%d" % i for i in refs]
            preview, _route = _trial("fillet", shape, names, 7.5)
            feature = blend.make_best(body, base, names, "fillet", {"radius": 7.5})
            doc.recompute()
            state = list(feature.State)
            made = feature.Shape
            _print(
                fillet_sets.is_sets(feature)
                and "Invalid" not in state
                and "Error" not in state
                and abs(made.Volume - preview.Volume) < 1e-6
                and made.isValid(),
                "Body1 %s 7.5 made by OK: Fission 180's step, the preview's solid "
                "(%.6f vs %.6f, %s)" % (what, made.Volume, preview.Volume, state),
            )
    finally:
        App.closeDocument(doc.Name)


# -- a right-angled prism 2 mm inside the rim (fix/fillet-limit-ok's fillet_corner_limit) -------
def body3(radius=R_CYL):
    """A cylinder 10 high; on its top a prism 10 high whose corner A (22, 0) is 2 mm inside the
    rim, its foot A-B along y (6 long), its third corner at (16, 0)."""
    cylinder = Part.makeCylinder(radius, 10)
    corners = [V(22, 0, 10), V(22, 6, 10), V(16, 0, 10)]
    prism = Part.Face(Part.makePolygon(corners + [corners[0]])).extrude(V(0, 0, 10))
    return Part.Solid(cylinder.fuse(prism).removeSplitter().Shells[0])


def case_body3():
    """The upright edge at A with the foot A-B: each takes more alone than OpenCASCADE's one
    run of both on the 2 mm ledge (under 1 mm), and the one run of both builds up to the
    upright's own 6 mm where the cylinder is wide (radius 60). Built now up to 6 mm, each
    size the wide part's one run cut back to the cylinder; the largest that fits is the
    upright edge's own."""
    shape = body3()
    upright = _edge_between(shape, V(22, 0, 10), V(22, 0, 20))
    foot = _edge_between(shape, V(22, 0, 10), V(22, 6, 10))
    wide = body3(60.0)
    wide_items = [
        _edge_between(wide, V(22, 0, 10), V(22, 0, 20)),
        _edge_between(wide, V(22, 0, 10), V(22, 6, 10)),
    ]
    refs = ["Edge%d" % upright, "Edge%d" % foot]
    for size in (1.0, 3.59, 5.9):
        name = "Body3 upright edge and foot %g" % size
        try:
            result, route = _trial("fillet", shape, refs, size)
        except blend.BlendError as exc:
            _print(False, "%s: built (refused: %s)" % (name, exc))
            continue
        if not _sound(name, result):
            continue
        built = fillet_sets.kernel_once("fillet", wide, [(i, size, size) for i in wide_items])
        want = built.common(Part.makeCylinder(R_CYL, 400, V(0, 0, -100))).Volume - shape.Volume
        grew = result.Volume - shape.Volume
        _print(
            _close(grew, want, want, CORNER_ABS),
            "%s: route %s, changes the volume by %.5f mm3, the wide part's one run cut back %.5f"
            % (name, route, grew, want),
        )
    largest = blend.max_size(
        "fillet", blend.ShapeInfo(shape), refs, {"radius": 1.0}, 10.0, budget=120.0
    )
    alone = blend.max_size(
        "fillet", blend.ShapeInfo(shape), ["Edge%d" % upright], {"radius": 1.0}, 10.0, budget=120.0
    )
    _print(
        largest is not None and alone is not None and abs(largest - alone) < 1e-3,
        "Body3 upright edge and foot: the largest that fits is the upright edge's own (%s, %s)"
        % (largest, alone),
    )


# -- a square prism near the rim (the independent verifier, 2026-12-16) -------------------------
def body4(radius=30.0):
    """A cylinder 60 across, 10 high; on its top a prism 10 x 10, 15 high, at x 16..26, y -5..5:
    the ledge beyond its foot at x = 26 is 3.58 mm wide at the foot's ends, 4 mm in its
    middle."""
    cylinder = Part.makeCylinder(radius, 10)
    prism = Part.makeBox(10, 10, 15, V(16, -5, 10))
    return Part.Solid(cylinder.fuse(prism).removeSplitter().Shells[0])


def _body4_foot(shape):
    return _edge_between(shape, V(26, -5, 10), V(26, 5, 10))


def _body4_want(size):
    """The part with the foot's round: the one run on the part with a wide ledge (the
    cylinder 120 across), cut back to the cylinder 60 across."""
    wide = body4(60.0)
    built = fillet_sets.kernel_once("fillet", wide, [(_body4_foot(wide), size, size)])
    return built.common(Part.makeCylinder(30.0, 400, V(0, 0, -100)))


def _body4_same(name, result, size):
    """`result` is _body4_want(size): what lies in one and not the other measures nothing (the
    two solids' own volumes can differ by a few thousandths where removeSplitter merged
    their faces: the integral over a merged face, not the solid, at 3.585 mm)."""
    want = _body4_want(size)
    fill = want.Volume - body4().Volume
    extra, missing = result.cut(want).Volume, want.cut(result).Volume
    both = result.common(want).Volume  # (the booleans worked: not an empty answer)
    return _print(
        _close(extra, 0.0, fill)
        and _close(missing, 0.0, fill)
        and abs(both - want.Volume) <= 1e-6 * want.Volume + 0.01,
        "%s: the wide ledge's round cut back (it adds %.5f mm3; %.2e more, %.2e less, "
        "%.4f in both)" % (name, fill, extra, missing, both),
    )


def case_body4_near_the_ledge():
    """Rounds of the foot just past the ledge's 3.58 mm: 3.589 to 3.595 mm were refused
    ("Largest radius that fits here: 3.58 mm") while 3.585 and 3.6 mm built (the round meets
    the cylinder's wall a hair above the ledge: a true edge 1.3e-5 mm high, its two ends
    overlapping once every tolerance was raised to 1e-5 mm, fillet_section._checked); and after
    one refusal every size up to 4 mm was refused (a group that failed at a size was taken to
    fail at every larger one, fillet_robust._by_groups). Every size builds, in any order, and
    the largest that fits is the prism's height."""
    shape = body4()
    foot = "Edge%d" % _body4_foot(shape)
    sizes = (3.585, 3.589, 3.59, 3.592, 3.595, 3.6, 3.61, 3.8, 3.95, 7.5, 14.9)
    for size in sizes:
        name = "Body4 foot %g" % size
        try:
            result, route = _trial("fillet", shape, [foot], size)
        except blend.BlendError as exc:
            _print(False, "%s: built (refused: %s)" % (name, exc))
            continue
        if not _sound(name, result):
            continue
        _body4_same("%s (route %s)" % (name, route), result, size)
    # one size after the other, as an AI or a dialog asks them (nothing is forgotten between)
    order = (3.59, 3.8, 3.61, 4.0, 3.59, 3.7)
    built = []
    for size in order:
        try:
            _trial("fillet", shape, [foot], size)
            built.append(size)
        except blend.BlendError:
            pass
    _print(
        built == list(order),
        "Body4 foot: a refusal does not refuse the sizes after it (%s of %s built)"
        % (built, list(order)),
    )
    largest = blend.max_size(
        "fillet", blend.ShapeInfo(shape), [foot], {"radius": 1.0}, 14.9, budget=120.0
    )
    _print(
        largest is not None and largest > 14.89,
        "Body4 foot: no limit up to 14.9 mm (largest that fits %s)" % largest,
    )


def case_body4_ai():
    """The AI's fillet on the foot: 3.59 mm, then 3.8 mm, then 7.5 mm in one session, all
    built (3.59 was refused with "Largest radius that fits here: 3.58 mm", and 3.8 after it)."""
    import os

    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return answer["is_error"], answer["text"]

    for tool, args in (
        ("new_design", {"name": "AiLedge"}),
        (
            "primitive",
            {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 60, "height": 10},
        ),
        ("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"rect": [16, -5, 26, 5]}]}),
        ("extrude", {"profile": "Sketch1", "distance": 15, "operation": "join"}),
    ):
        error, text = call(tool, args)
        if error:
            _print(False, "AI setup %s: %s" % (tool, text))
            return
    foot = {
        "type": "line",
        "parallel": [0, 1, 0],
        "at": [{"axis": "z", "value": 10}, {"axis": "x", "value": 26}],
        "count": 1,
    }
    doc = App.ActiveDocument
    for size in (3.59, 3.8, 7.5):
        error, text = call("fillet", {"edges": foot, "radius": size})
        name = "AI fillet %g on the foot" % size
        _print(not error, "%s: built: %s" % (name, text[:200]))
        if not error:
            body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
            _body4_same(name, body.Shape, size)
            call("undo", {})
    App.closeDocument(doc.Name)


# -- Body2 (a chevron on a plate) ---------------------------------------------------------------
def case_body2():
    shape = body2()
    tip = body2_tip(shape)
    wide = body2(70.0)
    wide_tip = body2_tip(wide)
    chevron = _ccw(CHEVRON)
    k = [
        i
        for i in range(len(chevron))
        if {chevron[i], chevron[(i + 1) % len(chevron)]} == {(48, 18), (48, 22)}
    ][0]
    beyond = Part.makeBox(40, 80, 60, V(PLATE, -20, -10))
    for kind in ("fillet", "chamfer"):
        for size in (3.59, 7.5):
            name = "Body2 chevron tip %s %g" % (kind, size)
            try:
                result, route = _trial(kind, shape, ["Edge%d" % tip], size)
            except blend.BlendError as exc:
                _print(False, "%s: built (refused: %s)" % (name, exc))
                continue
            _print(True, "%s: built (route %s)" % (name, route))
            if not _sound(name, result):
                continue
            grew = result.Volume - shape.Volume
            want = strip_volume(
                kind, size, chevron, k, False, plane_outline(PLATE), breaks=[PLATE - 48.0]
            )
            _print(
                _close(grew, want, want),
                "%s: adds %.5f mm3, the integral %.5f" % (name, grew, want),
            )
            try:
                built = fillet_sets.kernel_once(kind, wide, [(wide_tip, size, size)])
            except Exception:
                built = None  # (see below)
            if built is not None:
                cut = built.common(Part.makeBox(PLATE, 60, 60, V(0, -10, -10)))
                other = cut.Volume - shape.Volume
                _print(
                    _close(grew, other, other),
                    "%s: adds %.5f mm3, the longer plate's one run cut back %.5f"
                    % (name, grew, other),
                )
            else:
                # the planes of the two flanks that end the round cross before its full width
                # (7.5 mm on a 4 mm tip): OpenCASCADE builds it on no plate; the fill swept
                # from the section does, and the integral above is its check
                _print(route == "overhang", "%s: built from the swept section (%s)" % (name, route))
            out = result.common(beyond).Volume
            _print(out < 1e-6, "%s: nothing past the plate's edge (%.2g mm3)" % (name, out))
            _print(
                _flush(result, _on_plate_edge, PLATE_TOP + 0.05),
                "%s: the plate's edge cut it flush" % name,
            )
            if kind == "fillet":
                angle = tangent_at(result, V(48, 20, PLATE_TOP + size))
                _print(
                    angle is not None and angle < ANGLE_TOL,
                    "%s: tangent to the tip's face (%s rad)" % (name, angle),
                )


def main():
    for case in (
        case_body1,
        case_body1_plain,
        case_body1_broken_kernel,
        case_body1_limit,
        case_body1_step,
        case_body3,
        case_body2,
        case_body4_near_the_ledge,
        case_body4_ai,
    ):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("fillet overhang done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
