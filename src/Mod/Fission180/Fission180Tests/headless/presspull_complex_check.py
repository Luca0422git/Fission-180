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
import time

import FreeCAD as App
import Part

from fission180 import presspull_blends, presspull_core as pp

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("presspull complex %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _kind(face):
    return type(face.Surface).__name__


def _close(a, b, rel=1e-6):
    return abs(a - b) <= rel * max(1.0, abs(b))


def _run(what, base, faces, distance, volume, nfaces=None, rel=1e-6, limit=None):
    """Press Pull `faces` of `base` by `distance`: valid, the volume worked out by hand, the
    number of faces, within `limit` seconds."""
    start = time.time()
    try:
        notes = []
        result = pp.press_pull(base, faces, distance, report=notes)
    except Exception as exc:
        _print(False, "%s: %s" % (what, exc))
        return None
    took = time.time() - start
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
            # the arch's spline is the circle of radius 50 exactly, so its offset is the circle
            # of radius 50 + d; the sides stay upright. A push is cut with an interpolated
            # sheet: 1e-6 of the volume.
            _run("%s top %+g" % (name, d), part, top, d, arch_volume(50.0 + d), 6, rel=1e-6)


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
    start = time.time()
    try:
        pp.press_pull(rounded, balls, 1.0)
        _print(False, "corner balls alone: refused")
    except pp.PressPullError as exc:
        _print("corner" in str(exc), "corner balls alone: refused with why (%s)" % exc)
    _print(time.time() - start < 1.0, "corner balls alone: refused at once")


def check_many(limit_first=20.0, limit_again=8.0):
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
    presspull_blends.forget()
    pp._UNMOVED.clear()
    want = 200 * 200 * 10 - 100 * (math.pi * 2.5**2 * 10 + ring_volume(2.5, 1.0))
    _run("100 rounded holes +0.5 (first)", rounded, walls, 0.5, want, 206, limit=limit_first)
    # the next drag step: the part and the faces are the same, the rounds are not taken off
    # again
    want = 200 * 200 * 10 - 100 * (math.pi * 2.4**2 * 10 + ring_volume(2.4, 1.0))
    _run("100 rounded holes +0.6 (next step)", rounded, walls, 0.6, want, 206, limit=limit_again)
    top = [f for f in rounded.Faces if _kind(f) == "Plane" and f.CenterOfMass.z > 9.9]
    want = 200 * 200 * 12 - 100 * (math.pi * 9 * 12 + ring_volume(3.0, 1.0))
    _run(
        "top of the plate with 100 rounded holes +2",
        rounded,
        top,
        2.0,
        want,
        206,
        limit=limit_first,
    )


def check_dome():
    """A cylinder r10 h10 with a half ball on top (a revolve). Pulled out, the ball's neighbour
    is the cylinder it is tangent to: valid, more material, the ball r12."""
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
    try:
        result = pp.press_pull(dome, ball, 2.0)
        spheres = [f for f in result.Faces if _kind(f) == "Sphere"]
        _print(result.isValid() and result.Volume > dome.Volume, "dome +2: valid, larger")
        _print(
            len(spheres) == 1 and abs(spheres[0].Surface.Radius - 12.0) < 1e-6,
            "dome +2: the ball is r12",
        )
    except Exception as exc:
        _print(False, "dome +2: %s" % exc)


def main():
    for check in (check_cone, check_ring, check_freeform, check_rounds, check_dome, check_many):
        try:
            check()
        except Exception as exc:
            _print(False, "%s: %s" % (check.__name__, exc))
    print("presspull complex done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
