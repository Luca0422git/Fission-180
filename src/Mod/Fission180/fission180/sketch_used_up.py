# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line that is not needed in a sketch goes, and what it held is said without it (Luca's
sketch, 2026-12-15: construction "legs" left by Fillet, and a rectangle side drawn over an
existing edge as a second line on top of it). Two cases:

1. A line a sketch Fillet or Chamfer uses up (dissolve). A fillet whose arc runs to the far
   end of a line (the largest radius that fits, or two fillets meeting in the middle of the
   side they share: R2 at both ends of a 4 mm side) uses the line up. FreeCAD's fillet
   cannot cut a line to nothing, so sketch_fillet_tool.give_back first gives it back whole
   as construction, tied as before; until 2026-12-15 it stayed: a construction leg from the
   meeting point to the old corner. Fusion leaves no construction lines, only the arc and a
   virtual corner point; so here the leg goes:
   - each of its ends is taken over by a point that stays there (its "stand-in"): the end of
     a fillet arc tangent there, else of a curve joined there, else the virtual corner
     point (FreeCAD's fillet keeps the old corner as a construction point);
   - it was level or upright (Horizontal / Vertical): its stand-ins stay level / upright to
     each other, and a point that was on it stays level / upright with them;
   - an arc tangent to its end: the arc's centre stays square to that direction from the
     end (the arc still leaves that way); a second arc there is tangent to the first (two
     fillets meeting in the middle of a used-up side);
   - what was joined to its ends is joined to the stand-ins; its own length (a dimension)
     becomes the distance between its stand-ins, with its name and formula.
   A leg that is not level or upright, or that carries anything else (parallel,
   perpendicular, equal, an angle...), stays as before (construction): saying that without
   it needs the line.

2. A new line lying on an existing one (absorb): a rectangle side drawn over an edge that is
   there already. The new line goes and the edge is the side (no second line on top of it):
   the corners at its ends sit on the edge (on its end where they meet it there), and what
   was said of the side (level, parallel, a dimension...) is said of the edge or of the
   corners. Only when the edge holds the whole side, and never a normal side onto a
   construction line (a centreline is no outline).

So the sketch keeps its degrees of freedom (or loses some: a used-up side's length is then
set by the radius) and nothing moves; anything the solver finds already said is left out.
plan() is the pure part (no FreeCAD: unit tested); dissolve() / absorb() apply it.
"""

import math

from . import log

UNDEF = -2000  # FreeCAD's GeoUndef
H, V = "Horizontal", "Vertical"
SQUARE = {H: V, V: H}
LENGTHS = ("Distance", "DistanceX", "DistanceY")
DIMENSIONS = LENGTHS + ("Angle", "Radius", "Diameter")
POINT_KINDS = (
    "Coincident",
    "Distance",
    "DistanceX",
    "DistanceY",
    H,
    V,
    "Symmetric",
    "PointOnObject",
)
EDGE_KINDS = (
    H,
    V,
    "Parallel",
    "Perpendicular",
    "Tangent",
    "Angle",
    "Distance",
    "Symmetric",
    "PointOnObject",
)
PREFER = {"arc": 0, "line": 1}  # which point stands in for a line's end: arcs first
ON = 1e-6  # mm: a point this near a line is on it (absorb)


def refs(c):
    """[(geo, pos)] a constraint tuple names (type, first, fpos, second, spos, third, tpos,
    value)."""
    return [(g, p) for g, p in ((c[1], c[2]), (c[3], c[4]), (c[5], c[6])) if g != UNDEF]


def _spec(kind, a, b=None, c=None, value=0.0):
    """A constraint tuple from points (geo, pos) / curves (geo, 0)."""
    out = [kind, a[0], a[1], UNDEF, 0, UNDEF, 0, value]
    if b is not None:
        out[3], out[4] = b
    if c is not None:
        out[5], out[6] = c
    return tuple(out)


def direction_of(leg, constraints):
    """ "Horizontal" / "Vertical" when the line `leg` has that constraint, else None."""
    for c in constraints:
        if c[0] in (H, V) and c[1] == leg and c[2] == 0 and c[3] == UNDEF:
            return c[0]
    return None


def stand_ins(leg, constraints, kinds, avoid=()):
    """{end (1, 2): [points (geo, pos) tied to that end of the line]}, best stand-in first: an
    arc's end tangent there, then a curve's end joined there, then a point (the virtual
    corner). Never a curve of `avoid`."""
    found = {1: [], 2: []}
    for c in constraints:
        if c[0] not in ("Coincident", "Tangent"):
            continue
        named = refs(c)
        if len(named) != 2:
            continue
        for (g, p), other in ((named[0], named[1]), (named[1], named[0])):
            if g != leg or p not in (1, 2) or other[0] == leg or other[0] in avoid:
                continue
            if other[1] not in ((1, 2) if c[0] == "Tangent" else (1, 2, 3)):
                continue
            if other not in found[p]:
                found[p].append(other)
    for p in found:
        found[p].sort(key=lambda q: PREFER.get(kinds.get(q[0]), 2))
    return found


def plan(leg, constraints, kinds, avoid=(), onto=None, onto_ends=None):
    """How to say without the line `leg` what it held. constraints: tuples (type, first,
    fpos, second, spos, third, tpos, value) of the whole sketch; kinds: {geo: "line", "arc",
    "point", ...}; avoid: curves never to stand in for an end (other used-up lines).
    onto: None (case 1, a used-up line) or the line that holds all of `leg` (case 2), with
    onto_ends {end of leg: the end of `onto` at the same place, or None}.
    Returns None when the line must stay, else {"change": {index: tuple} (dimensions that
    now name the stand-ins: changed in place, keeping their names and formulas), "drop":
    [index], "add": [tuples] (each kept only when the solver needs it), "stand_in": {end:
    (geo, pos) or None}}."""
    direction = None
    if onto is None:
        direction = direction_of(leg, constraints)
        if direction is None:
            return None
        avoid = set(avoid)
    else:
        avoid = set(avoid) | {onto}
        onto_ends = onto_ends or {}
    ends = stand_ins(leg, constraints, kinds, avoid)
    rep = {p: (ends[p][0] if ends[p] else None) for p in (1, 2)}
    change, drop, add = {}, [], []
    first_arc = {}  # end -> the first arc tangent there (a second one is tangent to it)

    def swap(c):
        """c with every end of the line replaced by its stand-in (and, when absorbed, the
        line itself by the one it lies on), or None."""
        out = list(c)
        for k in (1, 3, 5):
            if out[k] != leg:
                continue
            if out[k + 1] == 0 and onto is not None:
                out[k] = onto
            elif out[k + 1] in (1, 2) and rep[out[k + 1]] is not None:
                out[k], out[k + 1] = rep[out[k + 1]]
            else:
                return None
        return tuple(out)

    def keep(i, new):
        if new[0] in DIMENSIONS:
            change[i] = new  # in place: its name, formula and driving state stay
        else:
            drop.append(i)
            add.append(new)

    for i, c in enumerate(constraints):
        named = refs(c)
        if not any(g == leg for g, _p in named):
            continue
        kind = c[0]
        own = c[1] == leg and c[2] == 0 and c[3] == UNDEF  # said of the line alone
        if kind in (H, V) and own:
            drop.append(i)
            if onto is not None:
                add.append(_spec(kind, (onto, 0)))
            elif rep[1] is not None and rep[2] is not None and rep[1] != rep[2]:
                add.append(_spec(kind, rep[1], rep[2]))  # the stand-ins stay level / upright
            continue
        if kind in LENGTHS and own:
            # the line's own length: between its stand-ins
            if rep[1] is None or rep[2] is None:
                return None
            change[i] = _spec(kind, rep[1], rep[2], value=c[7])
            continue
        if kind == "Tangent" and len(named) == 2 and all(p in (1, 2) for _g, p in named):
            (_lg, lp), other = (named[0], named[1]) if named[0][0] == leg else (named[1], named[0])
            if other[0] == leg:
                return None
            drop.append(i)
            here = rep[lp]
            what = kinds.get(other[0])
            if onto is not None:
                if what == "arc":  # (a rounded rectangle's corner): on the edge, tangent
                    add.append(_spec("Tangent", other, (onto, 0)))
                elif what == "line":
                    add.append(_spec("PointOnObject", other, (onto, 0)))
                    add.append(_spec("Parallel", (other[0], 0), (onto, 0)))
                else:
                    return None
                continue
            if what == "arc":
                if lp in first_arc and first_arc[lp] != other:
                    add.append(_spec("Tangent", first_arc[lp], other))
                    continue
                first_arc.setdefault(lp, other)
                if here is not None and here != other:
                    add.append(_spec("Coincident", here, other))
                add.append(_spec(SQUARE[direction], (other[0], 3), other))
            elif what == "line":
                if here is not None and here != other:
                    add.append(_spec("Coincident", here, other))
                add.append(_spec(direction, (other[0], 0)))
            else:
                return None
            continue
        if kind == "PointOnObject" and c[3] == leg and c[4] == 0 and c[1] != leg:
            point = (c[1], c[2])
            drop.append(i)
            if onto is not None:
                add.append(_spec("PointOnObject", point, (onto, 0)))
                continue
            # a point on the used-up line (the other fillet's corner): level / upright with it
            other = rep[1] if rep[1] not in (None, point) else rep[2]
            if other is not None and other != point:
                add.append(_spec(direction, point, other))
            continue
        if (
            onto is not None
            and kind in ("Coincident", "PointOnObject")
            and any(g == onto for g, _p in named)
        ):
            drop.append(i)  # its end on the edge: the stand-in's own tie says it (below)
            continue
        if kind not in POINT_KINDS + EDGE_KINDS:
            return None  # equal, blocked, internal...: the line stays
        if any(p == 0 for g, p in named if g == leg) and (onto is None or kind not in EDGE_KINDS):
            return None  # parallel, perpendicular, an angle to a used-up line: it stays
        new = swap(c)
        if new is None:
            return None
        points = refs(new)
        if kind in ("Coincident", H, V) and len(points) == 2 and points[0] == points[1]:
            drop.append(i)  # it joined the stand-in to the line: nothing left to say
            continue
        keep(i, new)
    if onto is not None:
        for end in (1, 2):
            if rep[end] is None:
                continue
            if onto_ends.get(end):
                add.append(_spec("Coincident", rep[end], (onto, onto_ends[end])))
            else:
                add.append(_spec("PointOnObject", rep[end], (onto, 0)))
    return {"change": change, "drop": sorted(set(drop)), "add": add, "stand_in": rep}


def covers(edge, line, tol=ON):
    """(end of `edge` (1, 2) at the line's start or None, ... at its end) when the segment
    `edge` ((x, y), (x, y)) holds the whole segment `line` (both ends on it, within its
    ends), else None."""
    a, b = edge
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    if n <= tol or math.hypot(line[0][0] - line[1][0], line[0][1] - line[1][1]) <= tol:
        return None
    ux, uy = dx / n, dy / n
    out = []
    for p in line:
        wx, wy = p[0] - a[0], p[1] - a[1]
        if abs(ux * wy - uy * wx) > tol:
            return None
        t = ux * wx + uy * wy
        if t < -tol or t > n + tol:
            return None
        out.append(1 if abs(t) <= tol else 2 if abs(t - n) <= tol else None)
    return tuple(out)


# -- FreeCAD ---------------------------------------------------------------------------------
def _tuple(c):
    return (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Third, c.ThirdPos, c.Value)


def _kind(geometry):
    return {
        "Part::GeomLineSegment": "line",
        "Part::GeomArcOfCircle": "arc",
        "Part::GeomPoint": "point",
        "Part::GeomCircle": "circle",
    }.get(geometry.TypeId, "other")


def constraint(spec):
    """A Sketcher.Constraint from a tuple (an edge is named by geo alone: pos 0)."""
    import Sketcher

    kind, f, fp, s, sp, t, tp, value = spec
    args = [f]
    if fp:
        args.append(fp)
    if s != UNDEF:
        args.append(s)
        if sp:
            args.append(sp)
    if t != UNDEF:
        args.append(t)
        if tp:
            args.append(tp)
    if kind in DIMENSIONS:
        args.append(value)
    return Sketcher.Constraint(kind, *args)


def _renumbered(spec, gone):
    """The tuple once curve `gone` is deleted (the curves after it move down by one)."""
    out = list(spec)
    for k in (1, 3, 5):
        if out[k] != UNDEF and out[k] > gone:
            out[k] -= 1
    return tuple(out)


def _bad(sketch):
    return set(sketch.RedundantConstraints) | set(sketch.ConflictingConstraints)


def add_needed(sketch, constraints):
    """Add the constraints; one the solver finds redundant or conflicting (already said by
    the others) is left out, the others kept. A sketch that was not clean before (the user's
    own redundant constraints) is judged against itself. Returns the types left out."""
    if not constraints:
        return []
    failed_before = sketch.solve() == -1
    before = _bad(sketch)

    def clean(code):
        if code == -1 and not failed_before:
            return False
        return _bad(sketch) <= before

    first = len(sketch.Constraints)
    sketch.addConstraint(constraints)
    if clean(sketch.solve()):
        return []
    sketch.delConstraints(list(range(first, len(sketch.Constraints))), True, True)
    sketch.solve()
    dropped = []
    for c in constraints:
        index = sketch.addConstraint(c)
        if not clean(sketch.solve()):
            sketch.delConstraint(index)
            sketch.solve()
            dropped.append(c.Type)
    return dropped


def _apply(sketch, leg, steps):
    """Carry out a plan: the dimensions renamed in place, the constraints said otherwise
    taken out, the line deleted, the new ones added where needed. Returns {(leg, end): its
    stand-in, numbered as the sketch is now}."""
    cons = list(sketch.Constraints)
    if steps["change"]:
        for i, spec in steps["change"].items():
            c = cons[i]
            c.First, c.FirstPos = spec[1], spec[2]
            c.Second, c.SecondPos = spec[3], spec[4]
            c.Third, c.ThirdPos = spec[5], spec[6]
        sketch.Constraints = cons  # (the same count: names and formulas stay on them)
    changed = sorted(steps["change"])
    dropped = steps["drop"]
    if dropped:
        sketch.delConstraints(dropped)
    sketch.delGeometry(leg)
    left_out = add_needed(sketch, [constraint(_renumbered(s, leg)) for s in steps["add"]])
    if left_out:
        log("sketch: already said without curve %d: %s" % (leg + 1, ", ".join(left_out)))
    if changed:
        # a dimension the sketch now fixes anyway becomes a reference (as Fusion's driven one)
        sketch.solve()
        bad = _bad(sketch)
        for i in changed:
            now = i - sum(1 for d in dropped if d < i)
            if now + 1 in bad and sketch.Constraints[now].Type in DIMENSIONS:
                sketch.setDriving(now, False)
    reps = {}
    for end, point in steps["stand_in"].items():
        if point is not None:
            reps[(leg, end)] = (point[0] - 1 if point[0] > leg else point[0], point[1])
    return reps


def dissolve(sketch, leg, avoid=()):
    """Remove the used-up line `leg` and say what it held without it (plan, case 1). Returns
    {(leg, end): its stand-in, renumbered} when it went, None when it stays (left as it
    was). The caller's transaction holds it; nothing moves."""
    try:
        g = sketch.Geometry[leg]
    except Exception:
        return None
    if g.TypeId != "Part::GeomLineSegment":
        return None
    kinds = {i: _kind(x) for i, x in enumerate(sketch.Geometry)}
    steps = plan(leg, [_tuple(c) for c in sketch.Constraints], kinds, avoid)
    if steps is None:
        log(
            "sketch: the used-up line %d stays (construction): it holds more than a direction"
            % (leg + 1)
        )
        return None
    return _apply(sketch, leg, steps)


def _follower(steps):
    """follow(geo, pos=0) through removals [(line, {(line, end): stand-in})] done in order."""

    def follow(geo, pos=0):
        for leg, reps in steps:
            if geo == leg:
                if (leg, pos) not in reps:
                    return None
                geo, pos = reps[(leg, pos)]
            elif geo > leg:
                geo -= 1
        return geo, pos

    return follow


def dissolve_all(sketch, legs):
    """dissolve() each used-up line of `legs` (geometry indices), the highest first so the
    others keep their numbers until their turn. Returns follow(geo, pos=0): where a curve (a
    point) of the sketch as it was is now: (geo, pos); a removed line's end: its stand-in;
    None for a removed line itself."""
    steps = []
    left = sorted(set(legs), reverse=True)
    for n, leg in enumerate(left):
        reps = dissolve(sketch, leg, avoid=set(left[n + 1 :]))
        if reps is not None:
            steps.append((leg, reps))
    return _follower(steps)


def _ends(g):
    return ((g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y))


def covering(sketch, new):
    """[(new line, the line already there that holds all of it, covers())] for the lines of
    `new` (geometry indices just added) lying on a line of the sketch: a normal or
    construction line on a normal one, a construction line on a construction one."""
    geos = sketch.Geometry
    fresh = set(new)
    out = []
    for n in new:
        g = geos[n]
        if g.TypeId != "Part::GeomLineSegment":
            continue
        mine = _ends(g)
        built = sketch.getConstruction(n)
        for e, other in enumerate(geos):
            if e in fresh or other.TypeId != "Part::GeomLineSegment":
                continue
            if sketch.getConstruction(e) and not built:
                continue  # a side is no centreline
            at = covers(_ends(other), mine)
            if at is not None:
                out.append((n, e, at))
                break
    return out


def absorb(sketch, new):
    """The lines of `new` that lie on a line already there go: that line is the side now
    (plan, case 2). Returns (follow(geo, pos=0) as dissolve_all, how many went)."""
    steps = []
    for n, e, at in sorted(covering(sketch, new), reverse=True):
        kinds = {i: _kind(x) for i, x in enumerate(sketch.Geometry)}
        step = plan(
            n,
            [_tuple(c) for c in sketch.Constraints],
            kinds,
            onto=e,  # (an older line: before every new one, its number stays)
            onto_ends={1: at[0], 2: at[1]},
        )
        if step is None:
            log(
                "sketch: the new line %d stays on line %d (it holds more than a side)"
                % (n + 1, e + 1)
            )
            continue
        steps.append((n, _apply(sketch, n, step)))
        log("sketch: the new line %d lay on line %d: that line is the side now" % (n + 1, e + 1))
    return _follower(steps), len(steps)
