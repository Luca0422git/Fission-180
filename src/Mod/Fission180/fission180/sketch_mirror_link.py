# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch Mirror onto curves that are there already (sketch_mirror_tool.SketchMirror.build):
no copy is made of a curve whose mirror image is in the sketch already (itself, or its
counterpart: Luca, 2026-12-15, every curve mirrored twice over); it is tied to that curve
instead, so that dragging one side moves the other, as Fusion's Symmetry does.

0.1.0-beta.4.4.2's check: the left side of a 60 x 20 rectangle mirrored about its centre line
made no copy and tied nothing (DoF 6 stayed 6), because a Symmetric of two corners on a level
line says that line is level a second time (beside its Horizontal: FreeCAD calls the pair
redundant), and every tie that does not fit was dropped. On an outline with a level top and
bottom 1 tie of 3 was kept, and the corners on the level lines moved without their mirrors.

Here the ties are tried one by one, each kept only when the solver takes it without a
redundant or conflicting constraint and it takes a degree of freedom away:
1. FreeCAD's own: a Symmetric of each pair of mirrored points about the mirror line (an
   Equal for arcs and circles); a point on the mirror line: joined to its image and held on
   the line (PointOnObject).
2. In place of a Symmetric that did not fit: an Equal of the two lines (with the other ends
   Symmetric, the lines are each other's mirror image).
3. Last, FreeCAD's constraint substitution: a Symmetric that says part of what a Horizontal /
   Vertical / Parallel / Perpendicular says takes its place (the rectangle's top stays level:
   the Symmetric of its two ends about an upright line says so). Never a dimension, a named
   constraint or one on the mirror line.
The goal is what all of the ties together would take away (FreeCAD counts a redundant one
once): no more, no less. The caller says what happened (sketch_mirror_core.link_words).
"""

import math

from . import log
from . import sketch_mirror_core as core

TOUCH = 1e-6  # mm: a point this near another is the same corner


class Linked:
    """What link() did: the kinds of the ties kept, the kinds of the constraints a tie took
    the place of, and the sketch's degrees of freedom before, with every tie, and after."""

    def __init__(self):
        self.kept = []
        self.replaced = []
        self.before = None
        self.target = None
        self.after = None

    def words(self):
        return core.link_words(self.before, self.target, self.after, self.kept, self.replaced)

    def tied(self):
        return self.after is not None and self.before is not None and self.after < self.before


def _con(spec, line):
    import Sketcher

    kind, g1, p1, g2, p2 = spec
    if kind == "Symmetric":
        return Sketcher.Constraint("Symmetric", g1, p1, g2, p2, line)
    if kind == "Equal":
        return Sketcher.Constraint("Equal", g1, g2)
    if kind == "Coincident":
        return Sketcher.Constraint("Coincident", g1, p1, g2, p2)
    if kind == core.ON_LINE:
        return Sketcher.Constraint("PointOnObject", g1, p1, line)
    raise ValueError("unknown tie %r" % (kind,))  # no-tr


def _flagged(sketch):
    out = set()
    for name in (
        "RedundantConstraints",
        "ConflictingConstraints",
        "PartiallyRedundantConstraints",
        "MalformedConstraints",
    ):
        out |= set(getattr(sketch, name, ()) or ())
    return out


def _state(sketch):
    """(solve code, flagged constraints numbered from 1, degrees of freedom)."""
    code = sketch.solve()
    return code, _flagged(sketch), int(sketch.DoF)


def _fits(before, after, index):
    """The constraint just added at `index` (from 0) is taken: it takes a degree of freedom
    away, the solver flags neither it nor more constraints than before, and it does not fail
    where it solved before."""
    code0, bad0, dof0 = before
    code1, bad1, dof1 = after
    if dof1 >= dof0:
        return False
    if (index + 1) in bad1 or len(bad1) > len(bad0):
        return False
    return not (code1 != 0 and code0 == 0)


def _all_fit(before, after, first, count, target):
    """The `count` constraints just added from index `first` on would each be taken, were they added one by one until
    the sketch has no more than `target` degrees of freedom: the solver flags none of them, so none says what the
    others say, each takes a degree of freedom away wherever in the row it comes, and only the last can reach it."""
    code0, bad0, dof0 = before
    code1, bad1, dof1 = after
    if dof1 > dof0 - count or dof1 < target or (code1 != 0 and code0 == 0):
        return False
    return len(bad1) <= len(bad0) and not any(i + 1 in bad1 for i in range(first, first + count))


def _once(sketch, ties):
    """`ties` without a Symmetric of two corners that are one point each with those of an earlier one (joined by a
    Coincident): it says nothing new, and the solver would refuse it."""
    parent = {}

    def root(point):
        while parent.setdefault(point, point) != point:
            point = parent[point]
        return point

    for c in sketch.Constraints:
        if c.Type == "Coincident" and getattr(c, "IsActive", True):
            parent[root((c.First, c.FirstPos))] = root((c.Second, c.SecondPos))
    out, said = [], set()
    for c in ties:
        if c.Type == "Symmetric":
            ends = frozenset((root((c.First, c.FirstPos)), root((c.Second, c.SecondPos))))
            if (ends, c.Third, c.ThirdPos) in said:
                continue
            said.add((ends, c.Third, c.ThirdPos))
        out.append(c)
    return out


def _take(sketch, ties, now, target):
    """Adds those of `ties` that the solver takes, each asked after the ones before it, until the sketch has no more
    than `target` degrees of freedom: (those kept, the sketch's state). Many are asked in one solve, and only where
    one of them does not fit, the halves."""
    if not ties or now[2] <= target:
        return [], now
    first = len(sketch.Constraints)
    sketch.addConstraint(list(ties))
    after = _state(sketch)
    if len(ties) == 1:
        if _fits(now, after, first):
            return list(ties), after
    elif _all_fit(now, after, first, len(ties), target):
        return list(ties), after
    sketch.delConstraints(list(range(first, len(sketch.Constraints))), False, True)
    if len(ties) == 1:
        return [], now
    half = len(ties) // 2
    kept, now = _take(sketch, ties[:half], now, target)
    more, now = _take(sketch, ties[half:], now, target)
    return kept + more, now


def _point(sketch, geo, pos):
    try:
        return sketch.getPoint(geo, pos)
    except Exception:
        return None


def _touching(sketch, point):
    """The curves with an end (or centre) at `point`."""
    out = set()
    if point is None:
        return out
    for geo, g in enumerate(sketch.Geometry):
        if g.TypeId == "Part::GeomPoint":
            places = (1,)
        elif hasattr(g, "StartPoint"):
            places = (1, 2, 3) if hasattr(g, "Center") else (1, 2)
        else:
            places = (3,)  # (FreeCAD answers the origin for a place a curve has not)
        for pos in places:
            p = _point(sketch, geo, pos)
            if p is not None and (p - point).Length <= TOUCH:
                out.add(geo)
                break
    return out


def _uses(c, geo):
    return geo in (c.First, c.Second, getattr(c, "Third", -2000))


def _room_for(sketch, spec, line, index, before, gone):
    """The Symmetric `spec`, just added at `index`, says part of what an older constraint
    says (the solver flags something): that constraint goes when the sketch is clean then
    and keeps the degrees of freedom it has with both (core.substitution_order says which
    are tried). Returns the kind of the constraint that went (a copy of it is added to
    `gone`), or None (all as it was)."""
    with_both = _state(sketch)
    p = _point(sketch, spec[1], spec[2])
    q = _point(sketch, spec[3], spec[4])
    near_p, near_q = _touching(sketch, p), _touching(sketch, q)
    cons = sketch.Constraints
    candidates = []
    for j, c in enumerate(cons):
        if j == index or c.Type not in core.SUBSTITUTABLE:
            continue
        if c.Name or not getattr(c, "IsActive", True):
            continue  # a constraint the user named (or switched off) stays as it is
        curves = {g for g in (c.First, c.Second) if g >= 0}
        if not curves & (near_p | near_q):
            continue
        joins = any(g in near_p and g in near_q for g in curves)
        candidates.append((j, c.Type, joins, _uses(c, line)))
    for j in core.substitution_order(candidates):
        kind = cons[j].Type
        clean = False
        sketch.setActive(j, False)
        try:
            now = _state(sketch)
            clean = (
                now[2] == with_both[2]
                and len(now[1]) <= len(before[1])
                and not (now[0] != 0 and before[0] == 0)
            )
        finally:
            if not clean:
                sketch.setActive(j, True)
        if clean:
            sketch.setActive(j, True)  # (the copy kept for a failure is an active one)
            gone.append(sketch.Constraints[j])  # (FreeCAD hands out copies)
            sketch.delConstraint(j, True)
            return kind
    return None


def link(sketch, line, primary, secondary=()):
    """Tie curves to the curves their mirror images land on (see the module's text).
    primary: tie specs (kind, geo1, pos1, geo2, pos2), kind Symmetric (about `line`),
    Equal, Coincident or sketch_mirror_core.ON_LINE (PointOnObject on `line`); secondary:
    ties tried after them in place of a Symmetric that did not fit
    (sketch_mirror_core.alternatives). Returns a Linked. Never raises: a failure leaves the
    sketch as it was and is logged."""
    out = Linked()
    primary = list(primary)
    specs = primary + list(secondary)
    if not primary:
        return out
    first = len(sketch.Constraints)
    gone = []  # older constraints a Symmetric took the place of (put back on a failure)
    try:
        now = _state(sketch)
        out.before = out.after = now[2]
        # what FreeCAD's own ties together take away (a redundant one is counted once; not
        # the stand-ins: at some places the solver counts an Equal as more than it holds)
        sketch.addConstraint([_con(s, line) for s in primary])
        every = _state(sketch)
        out.target = every[2]
        if out.target < now[2] and not (every[1] - now[1]) and not (every[0] != 0 and now[0] == 0):
            # they all fit (no redundant one): kept, one solve in all (the usual case)
            out.kept = [_kind(s) for s in primary]
            out.after = out.target
            return out
        sketch.delConstraints(list(range(first, len(sketch.Constraints))), False, True)
        now = _state(sketch)
        if out.target >= now[2]:
            return out
        refused = []
        for spec in specs:
            if now[2] <= out.target:
                break
            index = sketch.addConstraint(_con(spec, line))
            after = _state(sketch)
            if _fits(now, after, index) and after[2] >= out.target:
                out.kept.append(_kind(spec))
                now = after
            else:
                sketch.delConstraint(index, True)
                refused.append(spec)
        if refused:
            now = _state(sketch)
        for spec in refused:
            if now[2] <= out.target:
                break
            if spec[0] != "Symmetric" or spec not in primary:
                continue
            index = sketch.addConstraint(_con(spec, line))
            with_it = _state(sketch)
            if with_it[2] >= now[2]:
                sketch.delConstraint(index, True)  # held already by what was kept
                continue
            went = None
            if with_it[2] >= out.target:
                went = _room_for(sketch, spec, line, index, now, gone)
            if went is None:
                sketch.delConstraint(index, True)
                continue
            out.kept.append("Symmetric")
            out.replaced.append(went)
            now = _state(sketch)
        now = _state(sketch)
        out.after = now[2]
    except Exception as exc:
        log("Mirror: tying to the curves there already failed (%s): the ties are left out" % exc)
        try:
            extra = list(range(first - len(gone), len(sketch.Constraints)))
            if extra:
                sketch.delConstraints(extra, False, True)
            if gone:
                sketch.addConstraint(gone)
            sketch.solve()
        except Exception:
            pass
        out.kept, out.replaced, out.after = [], [], out.before
    return out


MOST_CURVES = 150  # (choose() may have to try ties one by one, a solve each: not for a huge mirror)


def choose(sketch, ties, own, more, target):
    """The constraints that tie the copies fully to their originals: `ties` (FreeCAD's own
    choice, sketch_mirror_core.ties) when they hold the copies and say nothing twice, else
    `own` (what the copies say among themselves: a slot's tangents, copied) and then of `more`
    and `ties` each one the solver takes without a redundancy, until the sketch has no more
    degrees of freedom than before the mirror (`target`). A sloped slot's copy kept 2 degrees
    of freedom, an arc slot's 3, an ellipse's 1, so a drag pulled them out of symmetry; a level
    slot's ties were partly redundant, and the palette asked to delete one (the bug hunt of
    2026-12-21). The sketch is left as it was. Never raises: `ties` then."""
    from . import preview

    with preview.quiet():  # (what FreeCAD says of a try that does not fit is no news for the person)
        return _chosen(sketch, ties, own, more, target)


def _chosen(sketch, ties, own, more, target):
    from . import sketch_explain, sketch_geometry

    first = len(sketch.Constraints)
    shape = sketch_geometry.snapshot(sketch)

    def clear():
        extra = list(range(first, len(sketch.Constraints)))
        if extra:
            sketch.delConstraints(extra, False, True)
        if sketch_geometry.moved(sketch, shape):
            sketch_geometry.restore(sketch, shape)

    try:
        start = _state(sketch)
        sketch.addConstraint(ties)
        every = _state(sketch)
        clear()
        if every[0] == 0 and len(every[1]) <= len(start[1]) and every[2] <= target:
            return ties
        now = start  # (the sketch is as it was then)
        if own:
            sketch.addConstraint(own)
            after = _state(sketch)
            if after[0] == 0 and len(after[1]) <= len(now[1]):
                now = after
            else:
                clear()
                own = []
        # (the ends before the radii: half a circle's Equal says nothing beside its ends)
        asked = list(more) + sorted(ties, key=lambda c: c.Type == "Equal")
        taken, now = _take(sketch, _once(sketch, asked), now, target)
        kept = list(own) + taken
        moved = sketch_geometry.moved(sketch, shape, 1e-6)
        clear()
        if moved:
            return ties
        if now[2] > target:  # (not all of it: only when better than the usual way)
            sketch_explain.add_checked(sketch, ties)
            usual = _state(sketch)
            clear()
            twice = len(usual[1]) > len(start[1])  # (they say something twice)
            if usual[2] < now[2] or (usual[2] == now[2] and not twice):
                return ties
        log("Mirror: %d tie(s) chosen that hold the copies without saying anything twice "
            "(degrees of freedom %d, %d before the mirror)" % (len(kept), now[2], target))
        return kept
    except Exception as exc:
        log("Mirror: ties not chosen (%s): the usual ones" % exc)
        try:
            clear()
        except Exception:
            pass
        return ties
    finally:
        try:
            sketch.solve()
        except Exception:
            pass


def _legs(sketch, line, orig, copy):
    """(hidden lines, constraints) that say the one thing the ends of two half circles leave open:
    that their middles slide alike. A half circle's middle slides square to its diameter: mostly
    along the mirror line, one line between the two middles, square to the mirror line, holds
    it; mostly across, two equally long ones from the mirror line to each middle, the first square."""
    import Part
    import Sketcher

    con = Sketcher.Constraint
    here, there = sketch.getPoint(orig, 3), sketch.getPoint(copy, 3)
    if (here - there).Length <= TOUCH:
        return [], []
    a, b = sketch.getPoint(line, 1), sketch.getPoint(line, 2)
    along = b - a
    chord = sketch.getPoint(orig, 2) - sketch.getPoint(orig, 1)
    n = sketch.GeometryCount
    if abs(along.dot(chord)) <= math.sqrt(0.5) * along.Length * chord.Length:
        return [Part.LineSegment(here, there)], [
            con("Coincident", n, 1, orig, 3),
            con("Coincident", n, 2, copy, 3),
            con("Perpendicular", n, line),
        ]
    foot = (here + there) * 0.5
    return [Part.LineSegment(foot, here), Part.LineSegment(foot, there)], [
        con("Coincident", n, 2, orig, 3),
        con("Coincident", n + 1, 2, copy, 3),
        con("Coincident", n, 1, n + 1, 1),
        con("PointOnObject", n, 1, line),
        con("Perpendicular", n, line),
        con("Equal", n, n + 1),
    ]


def hold_half_circles(sketch, line, halves, ties, target):
    """(`ties` and what holds what they leave free of the half circles among the copies, the
    hidden lines for it); halves is [(original, copy)]. The two ends say nothing of a half
    circle's radius (its middle slides off the diameter without them moving), and an Equal or a
    Symmetric of the middles says something twice: the copy of a half circle came out as another
    size as soon as one was dragged (radius 7 beside 18). See _legs. The lines stay in the
    sketch, the constraints are the caller's to add. Never raises."""
    from . import sketch_geometry, sketch_helpers

    ties = list(ties)
    first, count = len(sketch.Constraints), sketch.GeometryCount
    shape = sketch_geometry.snapshot(sketch)
    out, lines = [], []

    def clear(constraints, curves):
        extra = list(range(constraints, len(sketch.Constraints)))
        if extra:
            sketch.delConstraints(extra, False, True)
        if sketch.GeometryCount > curves:
            sketch.delGeometries(list(range(curves, sketch.GeometryCount)), True)

    try:
        sketch.addConstraint(ties)
        now = _state(sketch)
        if now[0] != 0:
            # (an Equal of two half circles the solver cannot use beside their ends)
            clear(first, count)
            ties = [c for c in ties if c.Type != "Equal" or (c.First, c.Second) not in halves]
            sketch.addConstraint(ties)
            now = _state(sketch)
        for orig, copy in halves:
            if now[0] != 0 or now[2] <= target:
                break
            here = len(sketch.Constraints), sketch.GeometryCount
            pieces, new = _legs(sketch, line, orig, copy)
            if not pieces:
                continue
            sketch.addGeometry(pieces, True)
            sketch.addConstraint(new)
            after = _state(sketch)
            if after[0] == 0 and after[2] < now[2] and len(after[1]) <= len(now[1]):
                out += new
                lines += pieces
                now = after
            else:
                clear(*here)
    except Exception as exc:
        log("Mirror: a half circle's copy keeps a free movement (%s)" % exc)
        out, lines = [], []
    try:
        # (the lines are drawn again where the middles were: the solves may have moved the curves)
        clear(first, count)
        if sketch_geometry.moved(sketch, shape):
            sketch_geometry.restore(sketch, shape)
        if lines:
            sketch.addGeometry([sketch_helpers.unseen(piece) for piece in lines], True)
            sketch_helpers.hide(sketch, range(count, count + len(lines)))
        sketch.solve()
    except Exception as exc:
        log("Mirror: %s" % exc)
    return ties + out, lines


def legs_of(sketch, curves):
    """The hidden lines hold_half_circles drew for the half circles among `curves` (or for the
    mirror line, when that is one of them): deleted with them, else they stay as a free movement
    nobody can see."""
    from . import sketch_helpers

    hidden = sketch_helpers.hidden(sketch)
    if not hidden:
        return set()
    joined, square = {}, {}
    for c in sketch.Constraints:
        if c.Type == "Coincident":
            one, two = (c.First, c.FirstPos), (c.Second, c.SecondPos)
            joined.setdefault(one, []).append(two)
            joined.setdefault(two, []).append(one)
        elif c.Type == "Perpendicular" and c.First in hidden and c.FirstPos == 0:
            square[c.First] = c.Second
    out = set()
    for leg, line in square.items():
        legs = [leg] + [g for g, pos in joined.get((leg, 1), []) if g in hidden and pos == 1]
        middles = {g for n in legs for end in (1, 2) for g, pos in joined.get((n, end), [])
                   if pos == 3 and g not in hidden}  # fmt: skip
        if len(middles) == 2 and (middles | {line}) & set(curves):
            out |= set(legs)
    return out


def _kind(spec):
    return "PointOnObject" if spec[0] == core.ON_LINE else spec[0]
