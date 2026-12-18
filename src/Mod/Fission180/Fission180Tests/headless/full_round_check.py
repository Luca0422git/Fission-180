# SPDX-License-Identifier: LGPL-2.1-or-later
"""A flat band rounded at half its width along both its edges: a full round (the book's
Carabiner, 2026-12-18), in real FreeCAD without a window: run by
Fission180Tests/unit/test_full_round_freecad.py. Prints "full round OK|BAD <what>" per check
and "full round done <n> checks, <m> bad".

The part: the Carabiner's 8 x 8 square swept round its loop (two lines of 50, an R20 and an
R12 arc, tangent), as OpenCASCADE's sweep leaves it (not refined: its top is four flat faces
split where the path's pieces meet, the way an imported or unrefined part comes), its
underside chamfered 2 mm. Rounds of 4 mm on the top's edges meet in its middle and take the
top away; OpenCASCADE's fillet refused them ("command not done"), Fusion builds them. Every
volume by hand: the path's length times the square's 64, less the cut-off pairs, each pair
symmetric about the path (Pappus): the chamfer 2 x 2, the full round 32 - 8 pi, a 4 mm round
on a 135 degree edge 16 (tan 22.5 - pi / 8)."""

import math

CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("full round %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _path_length():
    s = math.asin(8 / math.hypot(8, 50))
    return 2 * 50 + 20 * (math.pi + 2 * s) + 12 * (math.pi - 2 * s)


def _part():
    import FreeCAD as App
    import Part

    V = App.Vector
    lo, hi = 0.0, 1.0  # the far line's normal: 8 cos - 50 sin = -8
    for _ in range(200):
        mid = (lo + hi) / 2
        if (8 * math.cos(lo) - 50 * math.sin(lo) + 8) * (8 * math.cos(mid) - 50 * math.sin(mid) + 8) <= 0:
            hi = mid
        else:
            lo = mid
    p = (lo + hi) / 2
    z = V(0, 0, 1)
    c1, c2 = V(12, 50, 0), V(20, 0, 0)
    t1 = c1 + V(math.cos(p), math.sin(p), 0) * 12
    t2 = c2 + V(math.cos(p), math.sin(p), 0) * 20
    edges = [
        Part.LineSegment(V(0, 0, 0), V(0, 50, 0)).toShape(),
        Part.ArcOfCircle(Part.Circle(c1, z, 12), p, math.pi).toShape(),
        Part.LineSegment(t1, t2).toShape(),
        Part.ArcOfCircle(Part.Circle(c2, z, 20), math.pi, 2 * math.pi + p).toShape(),
    ]
    path = Part.Wire(Part.__sortEdges__(edges))
    square = Part.makePolygon([V(-4, 0, -4), V(4, 0, -4), V(4, 0, 4), V(-4, 0, 4), V(-4, 0, -4)])
    swept = path.makePipeShell([square], True, False)
    bottom = [e for e in swept.Edges if abs(e.BoundBox.ZMax + 4) < 1e-6 and abs(e.BoundBox.ZMin + 4) < 1e-6]
    return swept.makeChamfer(2, bottom)


def _edges_at(shape, z):
    return [
        i + 1
        for i, e in enumerate(shape.Edges)
        if abs(e.BoundBox.ZMax - z) < 1e-6 and abs(e.BoundBox.ZMin - z) < 1e-6
    ]


def check():
    from fission180 import fillet_robust, fillet_sets

    part = _part()
    length = _path_length()
    tops = [f for f in part.Faces if abs(f.BoundBox.ZMin - 4) < 1e-6 and abs(f.BoundBox.ZMax - 4) < 1e-6]
    _print(len(tops) > 1, "the top is %d flat faces (not refined)" % len(tops))
    top, ledge = _edges_at(part, 4.0), _edges_at(part, -2.0)
    outside = []  # the top's outer and inner loops, without the edges between its faces
    for i in top:
        edge = part.Edges[i - 1]
        if sum(1 for f in tops if any(edge.isSame(e) for e in f.Edges)) == 1:
            outside.append(i)
    full = 64 - 4 - (32 - 8 * math.pi)
    corner = 16 * (math.tan(math.pi / 8) - math.pi / 8)
    for label, picked, want in (
        ("the top's edges (all, those between its faces too)", top, full * length),
        ("the top's two loops only", outside, full * length),
        ("the top and the chamfer's top edges", top + ledge, (full - 2 * corner) * length),
    ):
        try:
            made = fillet_sets.kernel("fillet", part, [(i, 4.0, 4.0) for i in picked])
            got = made.Volume
            ok = made.isValid() and len(made.Solids) == 1 and abs(got - want) < 1e-6 * want
        except Exception as exc:
            got, ok = str(exc)[:120], False
        _print(ok, "4 mm on %s: %s (want %.6f)" % (label, got, want))
    route = fillet_robust._full_round_bands(
        "fillet", part, [(i, 3.9, 3.9) for i in top], None, fillet_sets.kernel_once
    )
    _print(route is None, "3.9 mm (not half the band): no full round")


def main():
    try:
        check()
    except Exception as exc:
        _print(False, "check raised %r" % exc)
    print("full round done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
