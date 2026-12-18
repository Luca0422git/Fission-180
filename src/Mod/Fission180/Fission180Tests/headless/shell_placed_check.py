# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shells of parts whose faces carry their own placement (units hunt, 2026-12-18), in real
FreeCAD without a window: run by Fission180Tests/unit/test_shell_placed_freecad.py. Each
check prints "shell placed OK|BAD <what>", the last line "shell placed done <n> checks, <m>
bad".

A plate 53.975 x 38.1 x 19.05 (2 1/8 x 1 1/2 x 3/4 in) with one drilled hole 1/4 in across,
3/8 in deep with a 118 degree point, opened at the bottom, 1/16 in inside wall. Made in
place, OpenCASCADE's thick solid shells it. The Hole command makes the drill at the origin
and places it, and Move / Offset Face move a part or a face the same way: the same plate
with such a placed hole, or moved as a whole, was refused ("The shell cannot be made with a
1.5875 mm inside wall here"). Hand-derived: the part shelled in place is the reference."""

import math

CHECKS = []
IN = 25.4


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell placed %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _drill(at):
    """A drill 1/4 in across, 3/8 in to the shoulder, 118 deg point, made at the origin
    pointing down from z = 0 and placed at `at` (as the Hole command does), or made in
    place when `at` is None."""
    import FreeCAD as App
    import Part

    r, depth = IN / 8, 3 * IN / 8
    tip = r / math.tan(math.radians(59))
    base = App.Vector(0, 0, 0) if at is not None else App.Vector(12.7, 19.05, 19.05)
    down = App.Vector(0, 0, -1)
    tool = Part.makeCylinder(r, depth, base, down).fuse(
        Part.makeCone(r, 0, tip, base + down * depth, down)
    )
    if at is not None:
        tool.Placement = App.Placement(at, App.Rotation())
    return tool


def _plate(placed_hole=False, moved=False):
    import FreeCAD as App
    import Part

    box = Part.makeBox(2.125 * IN, 1.5 * IN, 0.75 * IN)
    hole = _drill(App.Vector(12.7, 19.05, 19.05) if placed_hole else None)
    part = box.cut(hole).removeSplitter().Solids[0]
    if moved:
        part.translate(App.Vector(0, 0, 1.5 * IN))
    return part


def _bottom(part):
    z = part.BoundBox.ZMin
    for i, face in enumerate(part.Faces, start=1):
        if abs(face.BoundBox.ZMax - z) < 1e-7 and abs(face.BoundBox.ZMin - z) < 1e-7:
            return "Face%d" % i
    return None


def _shell(part):
    from fission180 import shelling

    try:
        return shelling.trial(part, [_bottom(part)], {"inside": IN / 16}), ""
    except shelling.ShellError as exc:
        return None, str(exc)


def main():
    reference, why = _shell(_plate())
    _print(reference is not None, "the plate made in place is shelled (%s)" % why)
    want = reference.Volume if reference is not None else None
    for what, part in (
        ("a placed drill", _plate(placed_hole=True)),
        ("the plate moved 1 1/2 in up", _plate(moved=True)),
        ("a placed drill, moved", _plate(placed_hole=True, moved=True)),
    ):
        placed = any(not face.Placement.isIdentity() for face in part.Faces)
        _print(placed, "%s: some face carries its own placement" % what)
        result, why = _shell(part)
        got = result.Volume if result is not None else None
        _print(
            got is not None and want is not None and abs(got - want) < 1e-6 * want,
            "%s: shelled 1/16 in inside like the plate made in place (%s, %s; %s)"
            % (what, got, want, why),
        )
    print("shell placed done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
