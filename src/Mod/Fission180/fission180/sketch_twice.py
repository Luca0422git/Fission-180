# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shape drawn exactly on top of one that is there already.

Nobody sees the second one, but it is in the areas, in Trim and in every dimension, and FreeCAD
tied it to the first with constraints that said everything twice (a 3-Point Circle drawn again
left the sketch unsolvable). The drawing tools add nothing then and say so. Lines and rectangles
give up only what they share (sketch_used_up.merge); pasting and the patterns may repeat."""

import math
from .i18n import tr

SAID = tr("that shape is already there, on the very same place. Nothing was added.")
LINE = "Part::GeomLineSegment"
CIRCLE = "Part::GeomCircle"
ELLIPSE = "Part::GeomEllipse"


def _near(p, q, tol):
    return math.hypot(p.x - q.x, p.y - q.y) <= tol


def same(a, b, tol):
    """The two curves lie on each other within `tol` everywhere (either way round)."""
    if a.TypeId != b.TypeId:
        return False
    if a.TypeId == CIRCLE:
        return _near(a.Center, b.Center, tol) and abs(a.Radius - b.Radius) <= tol
    if a.TypeId == ELLIPSE:
        size = max(abs(a.MajorRadius - b.MajorRadius), abs(a.MinorRadius - b.MinorRadius))
        turn = abs(math.sin(a.AngleXU - b.AngleXU)) * a.MajorRadius
        round_one = a.MajorRadius - a.MinorRadius <= tol
        return _near(a.Center, b.Center, tol) and size <= tol and (round_one or turn <= tol)
    if not hasattr(a, "StartPoint"):
        return False
    places = (0.0, 1.0) if a.TypeId == LINE else (0.0, 0.25, 0.5, 0.75, 1.0)

    def at(g, share):
        return g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * share)

    one = [at(a, k) for k in places]
    two = [at(b, k) for k in places]
    return any(all(_near(p, q, tol) for p, q in zip(one, way)) for way in (two, two[::-1]))


def drawn_twice(sketch, first, tol):
    """Every curve of the shape just added (the curves from index `first` on; not an ellipse's
    axes and focus points, nor points) lies on one that was there, as normal or as construction
    as that one."""
    geometry = sketch.Geometry
    inner = {c.First for c in sketch.Constraints if c.Type == "InternalAlignment"}
    new = [
        i
        for i in range(first, len(geometry))
        if i not in inner and geometry[i].TypeId != "Part::GeomPoint"
    ]
    if not new:
        return False
    old = [(geometry[i], sketch.getConstruction(i)) for i in range(first)]
    return all(
        any(flag == sketch.getConstruction(i) and same(geometry[i], g, tol) for g, flag in old)
        for i in new
    )
