# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line that is not needed in a sketch goes, and what it held is said without it (Luca's
sketch, 2026-12-15: construction "legs" left by Fillet, and a rectangle side drawn over an
existing edge as a second line on top of it). Three cases:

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

3. A new line running along an existing one for a stretch (merge: the Line tool, the AI's
   lines and rectangles). Lying wholly on it, it goes (case 2). Running on past one end of
   it, it is cut back to that end in place (Trim's cut back: its constraints stay) and joined
   there, kept in line with it; past both ends, split into the two pieces outside it. Left as
   drawn when a cut would drop one of its dimensions or the sketch would come out worse.

So the sketch keeps its degrees of freedom (or loses some: a used-up side's length is then
set by the radius) and nothing moves; anything the solver finds already said is left out.
plan(), shared_stretch() and cut_kind() are the pure part (no FreeCAD: unit tested);
dissolve() / absorb() / merge() apply them.
"""

import math

from . import log

UNDEF = -2000  # FreeCAD's GeoUndef
H, V = "Horizontal", "Vertical"
SQUARE = {H: V, V: H}
LENGTHS = ("Distance", "DistanceX", "DistanceY")
AXIS_LENGTHS = ("DistanceX", "DistanceY")  # signed: their direction counts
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
    if onto is not None:
        # an end of the line on an end of the edge, with nothing else joined there (a line
        # drawn from corner to corner of an edge: 2026-12-15): the edge's end stands in for it
        for p in (1, 2):
            if rep[p] is None and onto_ends.get(p):
                rep[p] = (onto, onto_ends[p])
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
        if onto is not None and kind not in DIMENSIONS:
            # it only placed an end of the line that nothing else stands in for (a line drawn
            # from the edge's middle: that end symmetric to the edge's ends), or set the line
            # along the edge (parallel, collinear): it goes with the line
            others = [(g, p) for g, p in named if g not in (leg, onto)]
            mine = [p for g, p in named if g == leg]
            if (
                not others
                and mine
                and all(p == 0 or (p in (1, 2) and rep[p] is None) for p in mine)
            ):
                drop.append(i)
                continue
        if kind == "Equal" and onto is not None and onto_ends.get(1) and onto_ends.get(2):
            # its ends are the edge's ends: the edge is as long (an Edge Polygon drawn on an
            # edge: its sides are equal)
            new = swap(c)
            if new is None:
                return None
            drop.append(i)
            add.append(new)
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
            if rep[end] is None or rep[end][0] == onto:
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


# -- a new line running along a line already there (case 3) -----------------------------------
# 2026-12-15 (Luca: "everything fixed"): the Line tool, the AI's add_to_sketch and sketch_draw
# could still put a line on top of one that was there (a twin), which Trim and the profiles
# then trip over. Fusion keeps one line on each stretch of an edge; so a new line gives up the
# stretch it shares with an older line: a line lying wholly on it goes (absorb's rule, case
# 2), one running on past an end of it is cut back to that end (joined there, kept in line with
# it), one running past both its ends keeps the two pieces outside it.
MERGEABLE = ("Coincident", "PointOnObject", H, V, "Parallel", "Perpendicular", "Tangent", "Angle")
MERGEABLE += LENGTHS


class MergeRefused(Exception):
    """Giving up the shared stretch would leave the sketch worse (a new redundant or
    conflicting constraint, another curve moved): the caller takes the change back, and the
    new line stays as drawn."""


def shared_stretch(line, other, tol=ON):
    """(lo, hi): the stretch of segment `line` ((x, y), (x, y)), in mm from its start, that
    segment `other` covers when the two lie on one line and share more than `tol`; None
    otherwise (apart, crossing, only touching end to end)."""
    (ax, ay), (bx, by) = line
    length = math.hypot(bx - ax, by - ay)
    if length <= tol:
        return None
    ux, uy = (bx - ax) / length, (by - ay) / length
    along = []
    for px, py in other:
        wx, wy = px - ax, py - ay
        if abs(ux * wy - uy * wx) > tol:
            return None
        along.append(ux * wx + uy * wy)
    lo, hi = max(0.0, min(along)), min(length, max(along))
    if hi - lo <= tol:
        return None
    return lo, hi


def cut_kind(length, lo, hi, tol=ON):
    """What a line `length` long gives up of the stretch (lo, hi) another line covers:
    ("whole",) it lies wholly on it; ("start", hi) its start is cut back to hi; ("end", lo) its
    end to lo; ("middle", lo, hi) it runs past both ends: split at hi, its first piece cut back
    to lo."""
    at_start, at_end = lo <= tol, hi >= length - tol
    if at_start and at_end:
        return ("whole",)
    if at_start:
        return ("start", hi)
    if at_end:
        return ("end", lo)
    return ("middle", lo, hi)


def _gid(sketch, index):
    """Curve `index`'s own id in the sketch (kept when it is cut back in place, unlike its
    tag); its tag where FreeCAD gives no id."""
    try:
        return ("id", sketch.getGeometryId(index))
    except Exception:
        return ("tag", sketch.Geometry[index].Tag)


def _index_of(sketch, gid):
    for i in range(sketch.GeometryCount):
        if _gid(sketch, i) == gid:
            return i
    return None


def _alongside(sketch, n, rank, helpers, guides_too=False):
    """(older line lying along line n, its shared stretch (lo, hi)): one that holds all of it
    first. Older: drawn before it (rank). Lines of one kind only: a normal line never gives
    way to a construction one (a centreline is no outline), and a construction line along an
    edge is a guide of its own (as Trim keeps it: sketch_modify_tools.twins), unless
    `guides_too` (a rectangle's construction side the edge holds whole goes, as absorb's)."""
    geos = sketch.Geometry
    g = geos[n]
    mine = _ends(g)
    built = sketch.getConstruction(n)
    own = rank.get(_gid(sketch, n))
    best = None
    for e, other in enumerate(geos):
        if e == n or e in helpers or other.TypeId != "Part::GeomLineSegment":
            continue
        if own is None or rank.get(_gid(sketch, e), own) >= own:
            continue
        guide_on_edge = built and not sketch.getConstruction(e)
        if sketch.getConstruction(e) != built and not (guides_too and guide_on_edge):
            continue
        stretch = shared_stretch(mine, _ends(other))
        if stretch is None:
            continue
        whole = covers(_ends(other), mine) is not None
        if guide_on_edge and not whole:
            continue
        if best is None or (whole and not best[2]):
            best = (e, stretch, whole)
    return best


def alongside(sketch, new, guides_too=False):
    """True when a line of `new` (geometry indices) runs along a line drawn before it (merge
    would change something): a quick look, no solve."""
    geos = sketch.Geometry
    rank = {_gid(sketch, i): i for i in range(len(geos))}
    try:
        from .sketch_build import internal_geometry

        helpers = internal_geometry(sketch)
    except Exception:
        helpers = set()
    return any(
        geos[n].TypeId == "Part::GeomLineSegment"
        and _alongside(sketch, n, rank, helpers, guides_too)
        for n in new
        if 0 <= n < len(geos) and n not in helpers
    )


def _end_at(g, point, tol=ON):
    """The end (1, 2) of line `g` at `point` ((x, y)), or None."""
    for pos, p in zip((1, 2), _ends(g)):
        if math.hypot(p[0] - point[0], p[1] - point[1]) <= tol:
            return pos
    return None


def _xy_words(p):
    return "[%.6g, %.6g]" % (p[0] + 0.0, p[1] + 0.0)


def _holds(c, n):
    """Constraint `c` holds line n in a way a cut cannot keep: an equal, a symmetry about it,
    a block... (of the whole line), or a tie between its two ends (a Midpoint Line's middle,
    symmetric to them). One on a single end is Trim's cut back's to move or drop
    (sketch_trim_core.cut_back_plan): that end goes."""
    if c.Type in MERGEABLE:
        return False
    named = [(c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos)), (c.Third, int(c.ThirdPos))]
    ends = {p for g, p in named if g == n}
    return 0 in ends or {1, 2} <= ends


def lengths_point_to_point(sketch, lines, kinds=LENGTHS):
    """Each length dimension (of `kinds`) said of a line of `lines` itself (First = the line, no
    point) measured from the line's start to its end instead, in place: the same value, name,
    formula and driving state, and the same meaning (FreeCAD measures a line's own DistanceX /
    DistanceY from its start to its end, so its sign is the line's direction). A tool that then
    moves an end of the line keeps the direction: the end it moves is named. Returns how many
    changed."""
    lines = set(lines)
    cons = list(sketch.Constraints)
    changed = 0
    for c in cons:
        if c.Type in kinds and c.First in lines and int(c.FirstPos) == 0 and c.Second == UNDEF:
            c.FirstPos, c.Second, c.SecondPos = 1, c.First, 2
            changed += 1
    if changed:
        sketch.Constraints = cons
    return changed


def _own_lengths_to_points(sketch, n):
    """A length dimension of line n (its own Distance / DistanceX / DistanceY) measured from
    its start to its end instead, in place (its name and formula stay): split's pieces then
    keep it as the distance from the first piece's start to the last piece's end."""
    lengths_point_to_point(sketch, (n,))


def merge(sketch, new, guides_too=False):
    """The lines of `new` (geometry indices just added) give up every stretch they share with
    a line drawn before them (case 3 above). The ties made are kept only where the solver needs
    them (add_needed); a line whose cut would drop one of its dimensions, or that holds what a
    cut cannot keep (equal, symmetric...), stays as drawn. A construction line gives way to a
    construction line only (`guides_too`: also, lying wholly on it, to a normal one: the
    rectangles, as absorb). Raises MergeRefused when the sketch
    would be left worse (the caller takes it all back). Returns (follow(geo, pos=0) as
    dissolve_all: where a curve of the sketch as it was is now, [sentences: what was done])."""
    import Sketcher

    from . import sketch_modify_tools as cut  # (Trim's cut back: no window needed)
    from .sketch_build import internal_geometry

    geos = sketch.Geometry
    helpers = internal_geometry(sketch)  # (an ellipse's axes...: never cut)
    lines = [n for n in sorted(set(new)) if 0 <= n < len(geos) and n not in helpers]
    lines = [n for n in lines if geos[n].TypeId == "Part::GeomLineSegment"]
    if not lines or not alongside(sketch, lines, guides_too):
        return _follower([]), []
    rank = {_gid(sketch, i): i for i in range(len(geos))}
    code0 = sketch.solve()
    bad0 = len(_bad(sketch))
    others = cut.snapshot(sketch, skip=set(lines))
    queue = [_gid(sketch, n) for n in lines]
    steps, words = [], []
    for _guard in range(4 * len(queue) + 20):
        if not queue:
            break
        gid = queue.pop(0)
        n = _index_of(sketch, gid)
        if n is None:
            continue
        found = _alongside(sketch, n, rank, helpers, guides_too)
        if found is None:
            continue
        e, (lo, hi), _whole = found
        g, edge = sketch.Geometry[n], sketch.Geometry[e]
        what = cut_kind((g.EndPoint - g.StartPoint).Length, lo, hi)
        if what[0] == "whole":
            at = covers(_ends(edge), _ends(g))
            kinds = {i: _kind(x) for i, x in enumerate(sketch.Geometry)}
            step = plan(
                n,
                [_tuple(c) for c in sketch.Constraints],
                kinds,
                onto=e,
                onto_ends={1: at[0], 2: at[1]} if at else {},
            )
            if step is None:
                log("sketch: the new line %d stays on line %d (it holds more than a side)"
                    % (n + 1, e + 1))
                continue
            steps.append((n, _apply(sketch, n, step)))
            words.append(
                "The new line %d lay on line %d: that line is the edge there, not a second "
                "line on top of it." % (n, e)
            )
            log("sketch: the new line %d lay on line %d: that line is the edge now"
                % (n + 1, e + 1))
            continue
        held = [c.Type for c in sketch.Constraints if _holds(c, n)]
        if held:
            log("sketch: the new line %d stays along line %d (it holds %s)"
                % (n + 1, e + 1, ", ".join(sorted(set(held)))))
            continue
        start = g.StartPoint
        u = (g.EndPoint - start) * (1.0 / (g.EndPoint - start).Length)

        def point(s):
            return start + u * s

        if what[0] in ("start", "end"):
            pos = 1 if what[0] == "start" else 2
            p = point(what[1])
            if cut.cut_back_drops(sketch, n, pos, p):
                log("sketch: the new line %d stays along line %d (a cut would drop its "
                    "dimension)" % (n + 1, e + 1))
                continue
            shared = (point(lo), point(hi))
            cut.cut_back(sketch, n, pos, p)
            ties = [(n, pos, p)]
        else:
            _own_lengths_to_points(sketch, n)
            far, near = point(hi), point(lo)
            shared = (near, far)
            count = sketch.GeometryCount
            sketch.split(n, far)
            if sketch.GeometryCount != count + 1:
                raise MergeRefused("FreeCAD could not split the new line %d" % n)
            piece = count
            for geo in (n, piece):
                rank[_gid(sketch, geo)] = rank[gid]
            if cut.cut_back_drops(sketch, n, 2, near):
                raise MergeRefused("the new line %d would lose a dimension" % n)
            cut.cut_back(sketch, n, 2, near)
            ties = [(n, 2, near), (piece, 1, far)]
        made = []
        for geo, pos, p in ties:
            end = _end_at(edge, (p.x, p.y))
            if end is not None:
                made.append(Sketcher.Constraint("Coincident", geo, pos, e, end))
            else:
                made.append(Sketcher.Constraint("PointOnObject", geo, pos, e))
            made.append(Sketcher.Constraint("Parallel", geo, e))
        add_needed(sketch, made)
        for geo, _pos, _p in reversed(ties):  # (split pieces are new curves: their own ids)
            rank[_gid(sketch, geo)] = rank[gid]
            queue.insert(0, _gid(sketch, geo))  # (it may run along another line too)
        words.append(
            "The new line %d ran along line %d from %s to %s: that stretch is line %d's, the new "
            "line %s." % (
                n, e, _xy_words(shared[0]), _xy_words(shared[1]), e,
                "is the two pieces on either side of it" if what[0] == "middle"
                else "stops at its end",
            )
        )
        log("sketch: the new line %d gave up %s-%s, which line %d holds"
            % (n + 1, _xy_words(shared[0]), _xy_words(shared[1]), e + 1))
    code = sketch.solve()
    if (code != 0 and code0 == 0) or len(_bad(sketch)) > bad0:
        raise MergeRefused("it would leave a redundant or conflicting constraint")
    moved = cut.moved_curves(sketch, others)
    if moved:
        raise MergeRefused("it would move %d other curve(s)" % moved)
    return _follower(steps), words
