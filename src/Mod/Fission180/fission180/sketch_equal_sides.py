# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sides that are equal stay equal when one of them is cut (the sketch bug hunt, 2026-12-21).

An edge polygon ties every side Equal to its first one. Fillet, Chamfer, Trim, Extend or Break
of that first side takes its Equal constraints away (it has another length now), and with them
the only thing that said the other sides were equal: the next drag pulled the pentagon out of
shape. `kept` runs such a change and ties the lines left with their old length to each other
again. It changes nothing in a sketch where no two lines are Equal, and never raises.
"""

import functools

from . import log, warn
from . import sketch_solved

LINE = "Part::GeomLineSegment"


def _groups(pairs):
    """The groups ({member}) that the pairs join, each of two or more."""
    groups = []
    for a, b in pairs:
        joined = [g for g in groups if a in g or b in g]
        groups = [g for g in groups if not (a in g or b in g)]
        groups.append(set([a, b]).union(*joined))
    return groups


def _equal_lines(sketch):
    geometry = sketch.Geometry
    count = len(geometry)
    return [
        (c.First, c.Second)
        for c in sketch.Constraints
        if c.Type == "Equal"
        and 0 <= c.First < count
        and 0 <= c.Second < count
        and geometry[c.First].TypeId == LINE
        and geometry[c.Second].TypeId == LINE
    ]


def remember(sketch):
    """[({geometry id}, length)] of the lines that are Equal now."""
    pairs = _equal_lines(sketch)
    if not pairs:
        return []
    return [
        ({sketch.getGeometryId(i) for i in group}, sketch.Geometry[min(group)].length())
        for group in _groups(pairs)
    ]


def restore(sketch, groups):
    """Tie the lines of each group that still have their length to each other where nothing
    says it any more. Returns how many Equal constraints were added."""
    import Sketcher

    from . import sketch_trim_core as tcore
    from .sketch_modify_tools import _health

    made = 0
    for ids, length in groups:
        left = [
            i
            for i, g in enumerate(sketch.Geometry)
            if g.TypeId == LINE
            and abs(g.length() - length) <= 1e-6 * max(1.0, length)
            and sketch.getGeometryId(i) in ids
        ]
        if len(left) < 2:
            continue
        tied = _groups(_equal_lines(sketch))
        parts = []  # one line of each part of the group still equal among itself
        for i in left:
            if not any(any(i in g and p in g for g in tied) for p in parts):
                parts.append(i)
        for i in parts[1:]:
            before = _health(sketch)
            index = sketch.addConstraint(Sketcher.Constraint("Equal", parts[0], i))
            if tcore.join_fits(index, before, _health(sketch)):
                made += 1
            else:
                sketch.delConstraint(index, True)
                sketch_solved.solve(sketch)
    if made:
        log("%d side(s) tied equal to each other again" % made)
    return made


def kept(change):
    """Decorator: change(sketch, ...) or a tool's method (its `sketch`) with the equal sides it
    does not cut kept equal."""

    @functools.wraps(change)
    def run(first, *args, **kwargs):
        sketch = getattr(first, "sketch", first)
        try:
            groups = remember(sketch)
        except Exception as exc:
            warn("equal sides not read: %s" % exc)
            groups = []
        result = change(first, *args, **kwargs)
        if groups:
            try:
                restore(sketch, groups)
            except Exception as exc:
                warn("equal sides not kept: %s" % exc)
        return result

    return run
