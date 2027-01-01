# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shells of parts with rounded edges (the 2026-12-17 bug hunt), in real FreeCAD without a
window: run by Fission180Tests/unit/test_shell_rim_freecad.py. Each check prints
"shell rim OK|BAD <what>", and the last line "shell rim done <n> checks, <m> bad".

A box 40 x 30 x 10 with rounds r on its 4 top edges has the volume
Vf = LWH - r^2 (1 - pi/4) 2 (L + W) + 4 r^3 (5/3 - pi/2). Shelled t inside with the flat top
(or the bottom) taken away it is Vf(40, 30, 10, r) - Vf(40 - 2t, 30 - 2t, 10 - 2t, r - t)
minus the slab between the opening and the part shrunk by t: (40 - 2r)(30 - 2r) t for the top,
(40 - 2t)(30 - 2t) t for the bottom. OpenCASCADE's thick solid gave up on both (every wall
"too thick" or "cannot be made", even 0.5 mm)."""

import math

CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell rim %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _vf(length, width, height, r):
    spandrel = r * r * (1.0 - math.pi / 4.0)
    corner = r**3 * (5.0 / 3.0 - math.pi / 2.0)
    return length * width * height - spandrel * 2 * (length + width) + 4 * corner


def _open(t, r, top):
    slab = (40 - 2 * r) * (30 - 2 * r) * t if top else (40 - 2 * t) * (30 - 2 * t) * t
    return _vf(40, 30, 10, r) - _vf(40 - 2 * t, 30 - 2 * t, 10 - 2 * t, r - t) - slab


def _face(shape, z):
    """The name of the flat face of `shape` whose normal is (0, 0, z)."""
    from fission180 import shelling

    for i, face in enumerate(shape.Faces, start=1):
        normal = shelling._plane_normal(face)
        if normal is not None and abs(normal.z - z) < 1e-9:
            return "Face%d" % i
    return None


def _rounded_box(r=2.0):
    import Part

    box = Part.makeBox(40, 30, 10)
    return box.makeFillet(r, [e for e in box.Edges if e.BoundBox.ZMin > 9.99])


def _try(shape, names, options):
    from fission180 import shelling

    try:
        return shelling.trial(shape, names, options), ""
    except shelling.ShellError as exc:
        return None, str(exc)


def check_open_box():
    from fission180 import shelling

    part = _rounded_box()
    for top in (True, False):
        name = _face(part, 1 if top else -1)
        where = "top" if top else "bottom"
        for t in (0.5, 1.0, 1.5, 1.9):
            for kind in ("sharp", "rounded"):
                result, why = _try(part, [name], {"inside": t, "shell_type": kind})
                want = _open(t, 2.0, top)
                got = result.Volume if result is not None else None
                _print(
                    got is not None and abs(got - want) < 1e-6 * want and result.isValid(),
                    "open %s, %s %g mm: %s (want %.6f) %s" % (where, kind, t, got, want, why),
                )
        for t in (2.0, 2.5, 3.0, 4.0, 9.5):
            # (thicker than the rounds: the inside has sharp corners, as in Fusion)
            result, why = _try(part, [name], {"inside": t})
            want = _vf(40, 30, 10, 2.0) - (40 - 2 * t) * (30 - 2 * t) * (10 - t)
            got = result.Volume if result is not None else None
            _print(
                got is not None and abs(got - want) < 1e-6 * want and result.isValid(),
                "open %s, %g mm under 2 mm rounds: sharp inside corners (%s, want %.6f) %s"
                % (where, t, got, want, why),
            )
        result, why = _try(part, [name], {"inside": 10.5})
        _print(
            result is None and "thinner" in why,
            "open %s, 10.5 mm (higher than the part): refused, a thinner wall (%s)" % (where, why),
        )
        _print(
            shelling.needs_own_feature([name], {"direction": "inside", "inside": 1.0}, part),
            "open %s: Fission 180's own step (FreeCAD's Thickness gives up)" % where,
        )


def check_not_rounds():
    """A pin's or a boss's round side is not a round to take off (it meets its ends square);
    an inside round neither."""
    import FreeCAD as App
    import Part

    from fission180 import shelling

    plate = Part.makeBox(40, 30, 5).fuse(Part.makeCylinder(1.5, 6, App.Vector(20, 15, 5)))
    plate = plate.removeSplitter()
    sides = [f for f in plate.Faces if f.Surface.__class__.__name__ == "Cylinder"]
    _print(
        len(sides) == 1 and not shelling._is_blend(plate, sides[0]),
        "a pin's side is not a round",
    )
    step = Part.makeBox(40, 30, 10).cut(Part.makeBox(20, 30, 5, App.Vector(20, 0, 5)))
    inner = [e for e in step.Edges if abs(e.BoundBox.XMin - 20) < 1e-9 and abs(e.BoundBox.ZMin - 5) < 1e-9 and e.BoundBox.YLength > 1]
    rounded = step.makeFillet(2, inner)
    insides = [f for f in rounded.Faces if f.Surface.__class__.__name__ == "Cylinder"]
    _print(
        len(insides) == 1 and not shelling._is_blend(rounded, insides[0]),
        "an inside round is not taken off",
    )
    name = _face(plate, -1)
    result, why = _try(plate, [name], {"inside": 2.0})
    _print(
        result is None or result.Volume > 0 and _has_pin(result),
        "plate with a 1.5 mm pin, 2 mm wall: the pin is never dropped (%s)" % why,
    )


def _has_pin(shape):
    return shape.BoundBox.ZMax > 10.9


def check_plain_box():
    import Part

    from fission180 import shelling

    box = Part.makeBox(40, 30, 10)
    name = _face(box, 1)
    result, why = _try(box, [name], {"inside": 2.0})
    want = 12000 - 36 * 26 * 8
    _print(result is not None and abs(result.Volume - want) < 1e-6, "plain box: %s" % why)
    _print(
        not shelling.needs_own_feature([name], {"direction": "inside", "inside": 2.0}, box),
        "plain box: FreeCAD's own Thickness, as before",
    )


def check_rounded_all_round():
    import Part

    box = Part.makeBox(40, 30, 10)
    part = box.makeFillet(2, box.Edges)
    name = _face(part, 1)
    result, why = _try(part, [name], {"inside": 1.0})
    _print(result is not None and result.isValid(), "rounded all round, open top: %s" % why)


def check_inside_corners():
    """A sharp wall equals the rounded one only on a part with no inside corner."""
    import FreeCAD as App
    import Part

    from fission180 import shelling

    box = Part.makeBox(40, 30, 10)
    step = Part.makeBox(40, 30, 10).cut(Part.makeBox(20, 30, 5, App.Vector(20, 0, 5)))
    _print(not shelling._sharp_edges(box, concave=True), "a box has no inside corner")
    _print(shelling._sharp_edges(step, concave=True), "a stepped block has one")
    name = _face(step, -1)
    sharp, _w1 = _try(step, [name], {"inside": 1.0, "shell_type": "sharp"})
    rounded, _w2 = _try(step, [name], {"inside": 1.0, "shell_type": "rounded"})
    _print(
        sharp is not None and rounded is not None and sharp.Volume - rounded.Volume > 1.0,
        "stepped block: sharp and rounded inside walls differ (%s, %s)"
        % (sharp and sharp.Volume, rounded and rounded.Volume),
    )


def check_half_pipe():
    import FreeCAD as App
    import Part

    # (the half with x >= 0: its flat side faces -x)
    arc = Part.ArcOfCircle(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 20), 0, math.pi)
    line = Part.LineSegment(arc.EndPoint, arc.StartPoint)
    face = Part.Face(Part.Wire([arc.toShape(), line.toShape()]))
    pipe = face.extrude(App.Vector(0, 60, 0))
    names = []
    for i, f in enumerate(pipe.Faces, start=1):
        try:
            if f.Surface.__class__.__name__ == "Plane" and abs(f.normalAt(0, 0).x) > 0.99:
                names.append("Face%d" % i)
        except Exception:
            pass
    sharp, why = _try(pipe, names, {"inside": 1.0, "shell_type": "sharp"})
    want = math.pi * (400 - 19**2) / 2 * 58 + math.pi * 400
    _print(
        sharp is not None and abs(sharp.Volume - want) < 1e-6 * want,
        "half pipe open at its flat side, Sharp: built as the rounded walls (%s, want %.4f) %s"
        % (sharp and sharp.Volume, want, why),
    )


def check_outside_sharp():
    """Outside walls with sharp corners on the box with rounded top edges (2026-12-18): the box
    grown t with sharp upright corners and its rounds at 2 + t, minus the part, cut flush with
    the opening (where the rounds meet the top opening smoothly, the rim stands t above it)."""
    part = _rounded_box()
    bottom, top = _face(part, -1), _face(part, 1)
    for t in (0.5, 1.0, 2.5):
        result, why = _try(part, [bottom], {"direction": "outside", "outside": t})
        want = _vf(40 + 2 * t, 30 + 2 * t, 10 + t, 2 + t) - _vf(40, 30, 10, 2)
        _print(
            result is not None and abs(result.Volume - want) < 1e-6 * want,
            "outside Sharp %g mm, open bottom (%s, want %.6f) %s"
            % (t, result and result.Volume, want, why),
        )
        result, why = _try(part, [top], {"direction": "outside", "outside": t})
        want = _vf(40 + 2 * t, 30 + 2 * t, 10 + 2 * t, 2 + t) - _vf(40, 30, 10, 2) - 36 * 26 * t
        _print(
            result is not None and abs(result.Volume - want) < 1e-6 * want,
            "outside Sharp %g mm, open top (%s, want %.6f) %s"
            % (t, result and result.Volume, want, why),
        )
    result, why = _try(part, [bottom], {"direction": "both", "inside": 1.0, "outside": 1.0})
    want = _vf(42, 32, 11, 3) - _vf(38, 28, 8, 1) - 38 * 28
    _print(
        result is not None and abs(result.Volume - want) < 1e-6 * want,
        "Both 1 + 1 mm Sharp, open bottom (%s, want %.6f) %s" % (result and result.Volume, want, why),
    )
    result, why = _try(part, [], {"direction": "outside", "outside": 1.0})
    want = _vf(42, 32, 12, 3) - _vf(40, 30, 10, 2)
    _print(
        result is not None and abs(result.Volume - want) < 1e-6 * want,
        "hollow, outside 1 mm Sharp (%s, want %.6f) %s" % (result and result.Volume, want, why),
    )


def check_hollow_under_rounds():
    """A hollow body 2.99 mm inside under 3 mm rounds (a 0.01 mm round inside): built
    exactly; it was refused while 3 mm was built (2026-12-18)."""
    import Part

    box = Part.makeBox(60, 40, 10)
    part = box.makeFillet(3, [e for e in box.Edges if e.BoundBox.ZMin > 9.99])
    for t in (2.99, 2.5):
        result, why = _try(part, [], {"inside": t})
        want = _vf(60, 40, 10, 3) - _vf(60 - 2 * t, 40 - 2 * t, 10 - 2 * t, 3 - t)
        _print(
            result is not None and abs(result.Volume - want) < 1e-6 * want,
            "hollow %g mm under 3 mm rounds (%s, want %.6f) %s"
            % (t, result and result.Volume, want, why),
        )


def check_only_the_floor():
    """The top, its rounds and the sides beyond them taken away (what Tangent Chain takes from a click on the top): the
    floor is left, as thick as asked, also where it is thicker than the rounds are large (refused until 2027-01-01)."""
    import FreeCAD as App
    import Part

    part = _rounded_box()
    bottom = _face(part, -1)
    names = ["Face%d" % i for i in range(1, len(part.Faces) + 1) if "Face%d" % i != bottom]
    for t in (1.0, 2.0, 5.0, 8.5):
        result, why = _try(part, names, {"inside": t})
        want = part.common(Part.makeBox(60, 60, t, App.Vector(-10, -10, 0))).Volume
        _print(
            result is not None and abs(result.Volume - want) < 1e-6 * want and result.isValid(),
            "only the floor, %g mm: %s (want %.6f) %s" % (t, result and result.Volume, want, why),
        )


def main():
    for check in (
        check_open_box,
        check_not_rounds,
        check_plain_box,
        check_rounded_all_round,
        check_inside_corners,
        check_half_pipe,
        check_outside_sharp,
        check_hollow_under_rounds,
        check_only_the_floor,
    ):
        try:
            check()
        except Exception as exc:  # a check that cannot run is a failure, named
            _print(False, "%s raised %r" % (check.__name__, exc))
    print("shell rim done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
