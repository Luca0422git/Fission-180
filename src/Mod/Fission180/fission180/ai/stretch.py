# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move some lines of an outline and let the lines joined to them follow (ai-solid, round 3).

The window's Move/Copy puts curves exactly where they are dragged and lets go of what ties them
to the rest. Asked to make a free outline 10 longer, an AI moves its side: the outline came
open and the part was gone (4 of 4 such requests on other people's designs). Here the ends of
the neighbouring lines go with the moved ends. Not confirmed what Fusion's Move does there: its
help does not say."""

import FreeCAD as App
# no-tr: begin (an AI reads what follows, always in English)

NEAR = 1e-6


def _ends(curve):
    return [(1, curve.StartPoint), (2, curve.EndPoint)] if hasattr(curve, "StartPoint") else []


def neighbours(sketch, moving):
    """{line: {1 | 2}}: the ends of lines that stay which meet an end of a moving curve; None
    when an arc or a spline meets one (it has no single way to follow)."""
    curves = sketch.Geometry
    places = [p for i in moving for _pos, p in _ends(curves[i])]
    out = {}
    for i, curve in enumerate(curves):
        if i in moving:
            continue
        for pos, p in _ends(curve):
            if any(p.distanceToPoint(q) < NEAR for q in places):
                if curve.TypeId != "Part::GeomLineSegment":
                    return None
                out.setdefault(i, set()).add(pos)
    return out


def move(sketch, tool, ids, dx, dy):
    """Move the curves `ids` by (dx, dy) with their neighbours' ends. Returns apply_plan's
    result, or None when there is nothing to stretch (the plain move does it)."""
    import Part

    from .. import sketch_move_tool as tools

    follow = neighbours(sketch, set(ids))
    if not follow:
        return None
    changes = tool._moved_curves(ids, (0.0, 0.0), dx, dy, 0.0)
    by = App.Vector(dx, dy, 0)
    for i, ends in follow.items():
        line = sketch.Geometry[i]
        a = line.StartPoint + by if 1 in ends else line.StartPoint
        b = line.EndPoint + by if 2 in ends else line.EndPoint
        if a.distanceToPoint(b) < NEAR:
            raise RuntimeError("curve %d would have no length left" % i)
        changes[i] = Part.LineSegment(a, b)
    check, measure, gone = [], [], []
    for n, c in enumerate(sketch.Constraints):
        if not {c.First, c.Second, c.Third} & set(changes) or c.Type in (
            "InternalAlignment",
            "Block",
        ):
            continue
        if c.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"):
            if tools._expression_paths(sketch, n, c.Name):
                raise RuntimeError(
                    "%s follows a formula: change that (set_parameter or set_sketch_dimension)"
                    % (c.Name or "dimension %d" % n)
                )
            measure.append(n)
        elif c.Type in ("Horizontal", "Vertical") and c.Second < 0:
            line = changes[c.First]
            way = line.EndPoint - line.StartPoint
            if abs(way.y if c.Type == "Horizontal" else way.x) > NEAR:
                gone.append(n)
        else:
            check.append(n)
    lost = [sketch.Constraints[n].Type for n in gone]
    plan = {"delete": gone, "check": check, "replace": {}, "measure": measure}
    out = tools.apply_plan(sketch, changes, plan, ("move", 0.0, set(ids)))
    out["dropped"] = lost + out["dropped"]
    return out
