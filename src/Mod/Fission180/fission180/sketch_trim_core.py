# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of Fusion's Trim on a sketch, as plain logic (sketch_modify_tools.py does the
FreeCAD side; Fission180Tests/unit/test_sketch_trim_core.py tests this without FreeCAD).

Luca, 2026-12-15: two identical lines lay on a rectangle's edge (a "twin", left by a rectangle
drawn on an existing edge). Trim cut one of them at the centerline but tied the new end to its
twin (a redundant constraint), deleted and re-added the line's Horizontal, and left the twin
whole, so the trim looked like it did nothing. The rules here:

- overlaps: a curve lying along another (collinear lines sharing a stretch, arcs of one circle
  sharing a stretch) is the same edge as far as Trim goes. It never cuts the other one, and no
  new end is tied to it.
- cut_back_plan: when one end of a line or arc is cut back (the curve stays, shorter), what
  happens to each constraint. The curve keeps every constraint that still means the same
  (Horizontal, Parallel, a radius...) where it is in the list; what tied the end that goes is
  moved to the point that stays there (FreeCAD's coincident partner) or dropped.
- join_fits: a constraint tying a new end is kept only when the solver accepts it (no new
  redundant or conflicting constraint).

A constraint is a tuple (type, first, first_pos, second, second_pos, third, third_pos), FreeCAD's
numbering: positions 0 none (the whole curve), 1 start, 2 end, 3 centre; GEO_UNDEF no curve.
"""

import math

NONE, START, END, MID = 0, 1, 2, 3
GEO_UNDEF = -2000
LENGTHS = ("Distance", "DistanceX", "DistanceY")
# what FreeCAD itself moves to the coincident partner when a point goes
# (SketchObject::delConstraintOnPoint): the other constraints on that point go with it
MOVABLE = LENGTHS + ("PointOnObject",)


# -- curves lying along each other --------------------------------------------------------------
def segments_overlap(a0, a1, b0, b1, tol=1e-6):
    """Line segments a0-a1 and b0-b1 ((x, y) tuples) lie on one line and share a stretch
    longer than `tol` (only touching end to end, or crossing, is no overlap)."""
    dx, dy = a1[0] - a0[0], a1[1] - a0[1]
    length = math.hypot(dx, dy)
    if length <= tol:
        return False
    ux, uy = dx / length, dy / length

    def off(p):  # distance from a's line
        return abs((p[0] - a0[0]) * uy - (p[1] - a0[1]) * ux)

    def along(p):  # where along a, from a0
        return (p[0] - a0[0]) * ux + (p[1] - a0[1]) * uy

    if off(b0) > tol or off(b1) > tol:
        return False
    s0, s1 = along(b0), along(b1)
    shared = min(length, max(s0, s1)) - max(0.0, min(s0, s1))
    return shared > tol


def arc_span(start_angle, sweep):
    """(start, sweep) of an arc counter-clockwise, the start in [0, 2 pi)."""
    return start_angle % (2.0 * math.pi), min(abs(sweep), 2.0 * math.pi)


def arcs_overlap(ca, ra, span_a, cb, rb, span_b, tol=1e-6):
    """Arcs (or circles: sweep 2 pi) on one circle that share a stretch longer than `tol`.
    ca/cb: centres (x, y); ra/rb: radii; span_a/span_b: (start angle, sweep) counter-
    clockwise in radians (arc_span)."""
    if math.hypot(ca[0] - cb[0], ca[1] - cb[1]) > tol or abs(ra - rb) > tol:
        return False
    turn = 2.0 * math.pi
    a0, wa = arc_span(*span_a)
    b0, wb = arc_span(*span_b)
    d = (b0 - a0) % turn  # b's start, seen from a's start
    shared = 0.0
    for shift in (d, d - turn):  # b may wrap round past a's start
        shared += max(0.0, min(wa, shift + wb) - max(0.0, shift))
    return shared * ra > tol


# -- a curve's end cut back -----------------------------------------------------------------------
def _elements(c):
    return [(c[1], c[2]), (c[3], c[4]), (c[5], c[6])]


def _substitute(c, old, new):
    out = list(c)
    for k in (1, 3, 5):
        if (out[k], out[k + 1]) == old:
            out[k], out[k + 1] = new
    return tuple(out)


def _degenerate(c):
    """A constraint that ties something to itself (a point on its own curve, the distance
    from a point to itself)."""
    used = [e for e in _elements(c) if e[0] != GEO_UNDEF]
    if len(set(used)) < len(used):
        return True
    curves = {g for g, p in used if p == NONE}
    return any(p != NONE and g in curves for g, p in used)


def cut_back_plan(constraints, geo, pos, kind, partner, on_removed):
    """What happens to the sketch's constraints when end `pos` (START or END) of curve
    `geo` is cut back, the rest of the curve staying where it is. `kind`: "line" or "arc";
    `partner`: the point (geo, pos) FreeCAD moves the end's coincidences to (the first point
    coincident with the end: SketchObject.delConstraintOnPoint), or None;
    on_removed(index, (geo, pos)): True when that point of constraint `index` lies along the
    stretch that goes. Returns {index: None (it goes) or a new constraint tuple (it is
    replaced)}; constraints not in it stay as they are, where they are. Coincidences on the end
    are not in it: FreeCAD's delConstraintOnPoint moves them to the partner.

    - On the end that goes: distances and point-on-curve move to the partner (it is where the
      end was), the rest go (a tangency or symmetry at a point that is no longer the curve's).
    - A line's length (or its X / Y extent): measured to the partner instead, so the dimension
      keeps its value and meaning; gone when nothing is left there. An arc's length or sweep
      goes; Equal goes for a line (its length changes), stays for an arc (its radius does not).
    - A point on the curve (point-on-curve, distance to the curve, an angle or tangency at a
      point) that lies along the stretch that goes: it goes, as FreeCAD's own split drops it.
    - Everything else stays (Horizontal, Vertical, Parallel, Perpendicular and Tangent to
      other curves, an angle between lines, Radius, Symmetric about the line...)."""
    end = (geo, pos)
    plan = {}
    for i, c in enumerate(constraints):
        kind_c = c[0]
        if kind_c in ("Coincident", "InternalAlignment"):
            continue
        elems = _elements(c)
        if end in elems:
            new = None
            if partner is not None and kind_c in MOVABLE:
                new = _substitute(c, end, tuple(partner))
                if _degenerate(new):
                    new = None
            plan[i] = new
            continue
        alone = c[1] == geo and c[2] == NONE and c[3] == GEO_UNDEF
        if alone and kind_c in LENGTHS:
            new = None
            if kind == "line" and partner is not None:
                if pos == END:
                    new = (kind_c, geo, START, partner[0], partner[1], GEO_UNDEF, NONE)
                else:
                    new = (kind_c, partner[0], partner[1], geo, END, GEO_UNDEF, NONE)
                if _degenerate(new):
                    new = None
            plan[i] = new
            continue
        if kind_c == "Equal" and geo in (c[1], c[3]) and kind == "line":
            plan[i] = None
            continue
        if kind_c == "Angle" and alone and kind == "arc":
            plan[i] = None
            continue
        if kind_c != "Symmetric" and (geo, NONE) in elems:
            points = [e for e in elems if e[0] not in (GEO_UNDEF, geo) and e[1] != NONE]
            if any(on_removed(i, e) for e in points):
                plan[i] = None
    return plan


# -- a twin kept on its partner -------------------------------------------------------------------
# 0.1.0-beta.4.4.2's check: a rectangle's bottom with a twin tied to both corners (a line drawn
# corner to corner over the edge), a line across at x = 30. Trim at (15, 0) cut both, but the
# twin was then held only by its new end on the line across: it could swing off the edge (DOF
# 2 -> 4, the same trim without the twin 2 -> 3). The same with a twin held by a Horizontal and
# one corner, and with a shorter twin held by one end on the edge.
def hold_ties(kind, loose, anchor):
    """The ties (constraint tuples) that keep curve `loose` on curve `anchor`, both of one
    kind ("line" or "arc") lying along each other: a line's two ends on the other line (a
    PointOnObject is on the endless line: both ends on it is Collinear); an arc on the other
    arc's circle: the same centre, its ends on the circle, the same radius."""
    on = [
        ("PointOnObject", loose, START, anchor, NONE, GEO_UNDEF, NONE),
        ("PointOnObject", loose, END, anchor, NONE, GEO_UNDEF, NONE),
    ]
    if kind == "line":
        return on
    if kind == "arc":
        return (
            [("Coincident", loose, MID, anchor, MID, GEO_UNDEF, NONE)]
            + on
            + [("Equal", loose, NONE, anchor, NONE, GEO_UNDEF, NONE)]
        )
    return []


def anchor_first(pieces):
    """The order in which curves lying along each other are taken as the one the others are
    tied to: pieces are (key, fixed, outside_ties): fixed True when the solver can no longer
    move the curve, outside_ties how many constraints tie it to curves that are not along
    it. A fixed one first, then the one tied most (a rectangle's side rather than the loose
    twin on it), then the earlier key."""
    return [p[0] for p in sorted(pieces, key=lambda p: (not p[1], -p[2], p[0]))]


# -- the tie of a new end ----------------------------------------------------------------------
def join_fits(index, before, after):
    """The constraint just added at `index` (from 0) is accepted: the solver flags neither it
    nor more constraints than before, and does not fail where it solved before. before/after:
    (solve code, set of flagged constraints from 1, as FreeCAD's Redundant / Conflicting /
    PartiallyRedundant lists give them)."""
    code0, bad0 = before
    code1, bad1 = after
    if (index + 1) in bad1 or len(bad1) > len(bad0):
        return False
    return not (code1 != 0 and code0 == 0)
