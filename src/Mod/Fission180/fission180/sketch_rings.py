# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two circles about one centre keep their order when a size changes.

The gap between two such circles (a Distance from edge to edge) has no direction in FreeCAD: an
outer circle 0.5 outside the inner one is as right for it 0.5 inside. Typed over by more than the
gap, the inner circle became the outer one (a wall of 0.5, 24.5 typed as 40: the bug hunt of
2026-12-21). After the change the circle that has no size of its own is put back on its side of
the other and the sketch is solved again."""

import math

from . import log, warn

TOUCH = 1e-6  # mm: centres this near are one


def _round(g):
    return hasattr(g, "Center") and hasattr(g, "Radius")


def _gaps(sketch, geometry):
    """[(circle, circle, gap)] of the gaps between two circles or arcs about one centre."""
    out = []
    for c in sketch.Constraints:
        if c.Type != "Distance" or c.FirstPos or c.SecondPos or min(c.First, c.Second) < 0:
            continue
        if not c.Driving or not getattr(c, "IsActive", True):
            continue
        if max(c.First, c.Second) >= len(geometry):
            continue
        one, two = geometry[c.First], geometry[c.Second]
        if _round(one) and _round(two) and (one.Center - two.Center).Length <= TOUCH:
            out.append((c.First, c.Second, abs(c.Value)))
    return out


def _sized(sketch):
    return {
        c.First
        for c in sketch.Constraints
        if c.Type in ("Diameter", "Radius", "Block") and c.Driving
    }


def keep_order(sketch, before):
    """Put right the circles that changed places since the snapshot `before`
    (sketch_geometry.snapshot). True when one was moved. Never raises; the sketch stays as it
    is when the other way round does not solve."""
    from . import sketch_geometry

    try:
        then, now = sketch_geometry.curves(before), sketch.Geometry
        if len(then) != len(now):
            return False
        gaps = _gaps(sketch, now)
        if not gaps:
            return False
        radii = {i: now[i].Radius for pair in gaps for i in pair[:2]}
        sized, moved = _sized(sketch), {}
        for _round_trip in range(len(gaps)):  # (a third circle about the second follows it)
            again = False
            for one, two, gap in gaps:
                was = then[one].Radius - then[two].Radius
                if abs(was) <= TOUCH or was * (radii[one] - radii[two]) > 0:
                    continue
                if one in sized and two in sized:
                    continue
                if two in sized or (two in moved and one not in moved):
                    one, two, was = two, one, -was  # (two is the one that moves)
                radius = radii[one] - math.copysign(gap, was)
                if radius <= TOUCH:
                    continue
                radii[two], moved[two], again = radius, radius, True
            if not again:
                break
        if not moved:
            return False
        shot = sketch_geometry.snapshot(sketch)
        changes = {}
        for i, radius in moved.items():
            changes[i] = now[i].copy()
            changes[i].Radius = radius
        sketch_geometry.set_geometry(sketch, changes)
        if sketch.solve() != 0:
            sketch_geometry.restore(sketch, shot)
            sketch.solve()
            return False
        log("sketch: %d circle(s) kept on their side of the one about the same centre" % len(moved))
        return True
    except Exception as exc:
        warn("sketch: circles about one centre: %s" % exc)
        return False
