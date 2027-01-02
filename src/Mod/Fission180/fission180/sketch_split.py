# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's split and trim of a sketch curve, without the crash.

SketchObject::split (Trim in the middle of a line, Break, a new line that gives up the stretch
it shares) ends the whole program when an Angle constraint holds the line: found by the AI
sketch hunt (2026-12-21), the same with the mouse. The fault is in FreeCAD's
deriveConstraintsForPieces, so the angles are taken off the curve first and put back on the
piece that keeps its place in the list: it runs the same way as the whole line did."""

from . import log, warn
from . import sketch_solved


def split(sketch, geo, point):
    """sketch.split(geo, point); `geo` is the first piece, the rest is the last curve."""
    return _without_angles(sketch, geo, lambda: sketch.split(geo, point))


def trim(sketch, geo, point):
    """sketch.trim(geo, point) (FreeCAD's trim splits too)."""
    return _without_angles(sketch, geo, lambda: sketch.trim(geo, point))


def _without_angles(sketch, geo, change):
    if geo < 0 or geo >= sketch.GeometryCount:
        return change()
    engine = {}
    held = []
    for index, c in enumerate(sketch.Constraints):
        if c.Type == "Angle" and geo in (c.First, c.Second, c.Third):
            held.append((index, c))
    if not held:
        return change()
    from . import parameters

    engine = parameters.expressions_of(sketch)
    held = [(i, c, engine.get(".Constraints[%d]" % i)) for i, c in held]
    line = sketch.Geometry[geo].TypeId == "Part::GeomLineSegment"
    before = _direction(sketch, geo)
    sketch.delConstraints([index for index, _c, _expr in held])  # (at once: one solve)
    try:
        return change()
    finally:
        after = _direction(sketch, geo) if line else None
        for _index, c, expr in held:
            said = c.Name or "the angle on curve %d" % geo  # no-tr (for the log)
            if before is None or after is None or (after - before).Length > 1e-6:
                log("sketch: %s went with the piece it measured" % said)
                continue
            try:
                _put_back(sketch, c, expr, parameters)
            except Exception as exc:
                warn("sketch: %s is not kept after the split: %s" % (said, exc))


def _direction(sketch, geo):
    try:
        g = sketch.Geometry[geo]
        d = g.EndPoint - g.StartPoint
        return d * (1.0 / d.Length)
    except Exception:
        return None


def _put_back(sketch, c, expr, parameters):
    sketch_solved.solve(sketch)
    bad = len(sketch.ConflictingConstraints) + len(sketch.RedundantConstraints)
    index = sketch_solved.add(sketch, c)
    sketch_solved.solve(sketch)
    if len(sketch.ConflictingConstraints) + len(sketch.RedundantConstraints) > bad:
        sketch.delConstraint(index, True)
        sketch_solved.solve(sketch)
        log("sketch: %s is said by the other constraints now" % (c.Name or "an angle"))
        return
    if expr:
        parameters.set_expression(sketch, ".Constraints[%d]" % index, expr)
