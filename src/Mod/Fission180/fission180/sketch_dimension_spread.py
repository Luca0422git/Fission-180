# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes typed while drawing circles round one centre are written apart (no Qt).

FreeCAD's circle and polygon tools write the size they add to the right of the centre, always. Of
two circles round one centre (a washer, a hexagon in a ring) both texts lay on one spot: neither
could be read, and a double-click on one changed the other (a wrench whose ring became 8.5 instead
of its hexagon, 2026-12-22). A new one goes to the next free side; where a person put a text by hand
(the Dimension tool, a drag) it stays. Called by sketch_mode's _tidy_new."""

import math

APART = 25.0  # degrees between two texts round one centre
SIDES = (0.0, 45.0, -45.0, 135.0, -135.0, 90.0, -90.0, 180.0)  # tried in this order
SAME = 1e-4  # mm: centres this close are one


def _off(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def free_side(taken):
    """The first of SIDES at least APART from every angle in `taken` (degrees); None: all full."""
    return next((s for s in SIDES if all(_off(s, t) >= APART for t in taken)), None)


def crowded(sketch, new):
    """[(constraint index, angle in degrees)]: where the sizes of the curves `new` (indices) go,
    of those that would be written over another size round the same centre."""
    geometry = sketch.Geometry
    sizes = []  # [(constraint index, curve, centre, angle now)]
    for index, c in enumerate(sketch.Constraints):
        if c.Type not in ("Radius", "Diameter") or not 0 <= c.First < len(geometry):
            continue
        curve = geometry[c.First]
        kind = curve.TypeId
        if kind == "Part::GeomCircle":
            angle = 0.0 if c.LabelPosition == 10 else math.degrees(c.LabelPosition)
        elif kind == "Part::GeomArcOfCircle":
            middle = (curve.FirstParameter + curve.LastParameter) / 2.0
            angle = math.degrees(middle if c.LabelPosition == 10 else c.LabelPosition)
        else:
            continue
        sizes.append((index, c.First, kind, curve.Center, angle))
    moves, placed = [], {}
    for index, first, kind, centre, angle in sizes:
        if first not in new or kind != "Part::GeomCircle":
            continue
        taken = [
            placed.get(other, at)
            for other, curve, _kind, middle, at in sizes
            if other != index
            and (middle - centre).Length < SAME
            and (curve not in new or other in placed or other < index)
        ]
        if all(_off(angle, t) >= APART for t in taken):
            continue
        side = free_side(taken)
        if side is not None:
            placed[index] = side
            moves.append((index, side))
    return moves


def spread(sketch, moves):
    for index, side in moves:
        sketch.setLabelPosition(index, math.radians(side))
