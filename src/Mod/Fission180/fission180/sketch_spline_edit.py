# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extend and Fillet for sketch splines (the sketch bug hunt, round 3, 2026-12-18).

Fusion's Extend lengthens "geometry to the nearest extended intersection with other sketch
geometry" (Autodesk help, Sketch modification tools), splines included (its API gives every
spline an extend method); its sketch Fillet rounds a corner of a spline and a line or arc
(Autodesk forum: the fillet works between a spline and a line in the UI). FreeCAD's
`SketchObject.extend` takes lines and arcs only.

Extend: the spline goes on as its own last piece goes on (the polynomial of its last span,
continued: the curve keeps its shape and its curvature runs on smoothly; **Guess**: how far
Fusion's own continuation bends is not documented) until it meets the nearest curve. The
spline stays the same curve: the same geometry id, the same number of control points and
fit points, every constraint on them kept (its control circles and fit points are moved to
where the longer spline has them). Done in the order of the B-spline's own algebra: the
last span is made a Bezier piece (knot insertion), continued by de Casteljau's construction
past its end (homogeneous coordinates: a conic stays the same conic), and the knot taken out
again (it changes nothing: the curve was smooth there).

Fillet: the arc's centre is where the curves' offsets by the radius cross (FreeCAD's offset
curve of the spline), on the side of the corner the picks show; the arc touches each curve
at the foot of the centre on it. The spline is cut back to that point the same way it is
lengthened (it stays the same curve with its points), the line or arc by its own end; the
arc is tied with FreeCAD's end-to-end Tangent to both.

No GUI code: Extend, Fillet and the AI tools use it.
"""

import math

import FreeCAD as App

from . import log, warn
from .i18n import tr

V = App.Vector
START, END = 1, 2
BSPLINE = "Part::GeomBSplineCurve"
LINE = "Part::GeomLineSegment"
ARC = "Part::GeomArcOfCircle"
CIRCLE_T = "Part::GeomCircle"
POINT = "Part::GeomPoint"
EXACT = 1e-7


class SplineEditError(RuntimeError):
    """A spline that cannot be extended or filleted here (the reason in words)."""


def is_spline(geometry):
    return geometry is not None and geometry.TypeId == BSPLINE


def open_spline(geometry):
    return is_spline(geometry) and not geometry.isPeriodic() and not geometry.isClosed()


# -- the curve continued past its end -----------------------------------------------------------
def toward_end(g, pos):
    """A copy of spline `g` running towards its end `pos` (reversed for its start)."""
    c = g.copy()
    if pos == START:
        c.reverse()
    return c


def grown(c, factor):
    """Spline `c` with its last span continued past its end: the span's parameter interval
    made (1 + factor) times as long. The curve up to the old end is unchanged. None when it
    cannot be (a weight that would turn negative)."""
    import Part

    p = c.Degree
    knots = list(c.getKnots())
    mults = list(c.getMultiplicities())
    inner = mults[-2] if len(knots) > 2 else None
    d = c.copy()
    if inner is not None and inner < p:
        d.insertKnot(knots[-2], p - inner)  # the last span alone: a Bezier piece
    knots = list(d.getKnots())
    mults = list(d.getMultiplicities())
    poles = list(d.getPoles())
    weights = list(d.getWeights())
    ua, ub = knots[-2], knots[-1]
    t = 1.0 + float(factor)
    level = [(q.x * w, q.y * w, q.z * w, w) for q, w in zip(poles[-(p + 1):], weights[-(p + 1):])]
    left = [level[0]]
    for _ in range(p):
        level = [
            tuple(a[i] * (1.0 - t) + b[i] * t for i in range(4))
            for a, b in zip(level[:-1], level[1:])
        ]
        left.append(level[0])
    if any(w[3] <= 1e-12 for w in left):
        return None
    new_poles = poles[: -(p + 1)] + [V(x / w, y / w, z / w) for x, y, z, w in left]
    new_weights = weights[: -(p + 1)] + [w for _x, _y, _z, w in left]
    knots[-1] = ua + t * (ub - ua)
    n = Part.BSplineCurve()
    n.buildFromPolesMultsKnots(new_poles, mults, knots, False, p, new_weights)
    if inner is not None and inner < p:
        try:
            n.removeKnot(len(knots) - 1, inner, 1e-9)  # (1-based: the knot ua)
        except Exception:
            pass
    return n


def _span(c):
    knots = c.getKnots()
    return knots[-2], knots[-1]


def _size(sketch):
    try:
        box = sketch.Shape.BoundBox
        return max(1.0, box.DiagonalLength)
    except Exception:
        return 100.0


def extend_plan(sketch, geo, point, others):
    """Fusion's Extend on spline `geo`: (pos, (x, y) of the end's new place, the curve it
    meets, (factor, parameter) for extend) for the end nearest `point`, or None (a closed
    spline, nothing ahead). `others`: [(index, Part curve)] of the curves that can be met
    (sketch_build.curves)."""
    from . import sketch_build

    g = sketch.Geometry[geo]
    if not open_spline(g):
        return None
    click = V(point[0], point[1], 0)
    pos = START if (click - g.StartPoint).Length < (click - g.EndPoint).Length else END
    tip = g.StartPoint if pos == START else g.EndPoint
    c = toward_end(g, pos)
    ua, ub = _span(c)
    limit = 2.0 * _size(sketch)
    factor = 0.25
    while factor <= 64.0:
        n = grown(c, factor)
        if n is None:
            return None
        piece = n.copy()
        try:
            piece.segment(ub, n.LastParameter)
        except Exception:
            return None
        best = None
        for other, curve in others:
            if other == geo:
                continue
            for q in sketch_build.meetings(piece, curve):
                if (q - tip).Length <= 1e-7:
                    continue
                u = n.parameter(q)
                if u <= ub + 1e-12 or (n.value(u) - q).Length > 1e-6:
                    continue
                if best is None or u < best[0]:
                    best = (u, q, other)
        if best is not None:
            return pos, (best[1].x, best[1].y), best[2], (factor, best[0])
        try:
            if piece.length() > limit:
                return None
        except Exception:
            return None
        factor *= 2.0
    return None


def extended_curve(g, pos, grow):
    """The spline `g` with end `pos` grown as extend_plan's (factor, parameter) says."""
    factor, u = grow
    n = grown(toward_end(g, pos), factor)
    if n is None:
        raise SplineEditError(tr("the spline cannot be continued that far"))
    n.segment(n.FirstParameter, u)
    if pos == START:
        n.reverse()
    return n


def preview_points(g, pos, grow, count=24):
    """Points along the part a spline grows by (for the tool's preview)."""
    factor, u = grow
    n = grown(toward_end(g, pos), factor)
    if n is None:
        return []
    ub = _span(toward_end(g, pos))[1]
    return [
        (n.value(ub + (u - ub) * k / float(count)).x, n.value(ub + (u - ub) * k / float(count)).y)
        for k in range(count + 1)
    ]


# -- the same spline, another shape: its control circles and fit points follow -----------------
def _helpers(sketch, geo):
    from . import sketch_draw_helpers as dh

    return dh.aligned_to(sketch, geo)


def handle_lines(sketch, spline):
    """{line index: its fit point (x, y)} of spline `spline`'s tangent handles
    (sketch_spline_handle: a construction line joined to the two poles beside a fit point)."""
    out = {}
    try:
        if not is_spline(sketch.Geometry[spline]):
            return out
        from . import sketch_spline_handle as sh

        for _geo, p in sh.fit_points(sketch, spline):
            line = sh.handle_of(sketch, spline, p)
            if line is not None:
                out[line] = p
    except Exception as exc:
        warn("tangent handles of curve %d not read: %s" % (spline + 1, exc))
    return out


def _joined_ends(sketch, line, circles):
    """{end of `line`: circle} of the line's ends Coincident with the centre of one of
    `circles`."""
    out = {}
    for c in sketch.Constraints:
        if c.Type != "Coincident":
            continue
        for a, pa, b, pb in ((c.First, c.FirstPos, c.Second, c.SecondPos),
                             (c.Second, c.SecondPos, c.First, c.FirstPos)):
            if a == line and b in circles and int(pb) == 3:
                out[int(pa)] = b
    return out


def attach_handles(sketch, handles, splines):
    """The tangent handles `handles` ([(geometry id of the line, its fit point)]) back on the
    two poles beside their fit points, on whichever of the splines `splines` (geometry ids)
    has that fit point now (a Trim, Break or Fillet made the spline's poles anew); the line is
    put on them first, its direction kept, so the solver moves nothing. A handle whose fit
    point was cut away goes."""
    import Part
    import Sketcher

    from . import sketch_modify_tools as mt
    from . import sketch_spline_handle as sh

    gone = []
    for gid, p in handles:
        line = mt._index_by_id(sketch, gid)
        if line is None:
            continue
        target = None
        for sid in splines:
            at = mt._index_by_id(sketch, sid)
            if at is None:
                continue
            if any(math.hypot(q[0] - p[0], q[1] - p[1]) <= 1e-6 for _g, q in sh.fit_points(sketch, at)):
                target = at
                break
        if target is None:
            gone.append(gid)
            continue
        if sh.handle_of(sketch, target, p) == line:
            continue
        poles = [(q.x, q.y) for q in sketch.Geometry[target].getPoles()]
        pair = sh.flanking_poles(poles, p)
        circles = sh.pole_circles(sketch, target)
        if pair is None or pair[0] not in circles or pair[1] not in circles:
            gone.append(gid)
            continue
        a, b = poles[pair[0]], poles[pair[1]]
        ca, cb = circles[pair[0]], circles[pair[1]]
        g = sketch.Geometry[line]
        start = (g.StartPoint.x, g.StartPoint.y)
        if math.hypot(start[0] - b[0], start[1] - b[1]) < math.hypot(start[0] - a[0], start[1] - a[1]):
            a, b, ca, cb = b, a, cb, ca  # (the line ran the other way: kept so)
        # stale joins first (a pole circle FreeCAD's trim deleted took its own with it)
        from .sketch_geometry import set_geometry

        set_geometry(sketch, {line: Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0))})
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 1, ca, 3))
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 2, cb, 3))
        log("tangent handle %d kept on curve %d" % (line + 1, target + 1))
    if gone:
        indices = sorted(i for i in (mt._index_by_id(sketch, g) for g in gone) if i is not None)
        if indices:
            sketch.delGeometries(indices)
            log("%d tangent handle(s) went with the part of the spline they were on" % len(indices))


def expose(sketch, geo):
    """FreeCAD's exposeInternalGeometry (the helper curves of a spline or ellipse), a spline
    staying exactly as it is: FreeCAD shows its control points with another radius than their
    weight, and the solver, putting that right, moved a few new control point splines in
    every few hundred, by up to 0.35 mm, off the points given (the bug hunt of 2026-12-21)."""
    from . import sketch_modify_tools as mt

    shape = sketch.Geometry[geo].copy()
    sketch.exposeInternalGeometry(geo)
    if is_spline(shape):
        mt._exact_again(sketch, geo, shape)


def reshape(sketch, geo, new):
    """Spline `geo` takes the shape `new` (as many control points and knots as it has): it
    stays the same curve (geometry id, constraints), and its control circles and fit (knot)
    points are moved to where `new` has them, so the solver keeps the new shape. Raises
    SplineEditError when `new` has another number of control points or knots."""
    from .sketch_geometry import set_geometry

    old = sketch.Geometry[geo]
    roles = _helpers(sketch, geo)
    poles_old, poles_new = old.getPoles(), new.getPoles()
    knots_old, knots_new = old.getKnots(), new.getKnots()
    if len(poles_old) != len(poles_new) or len(knots_old) != len(knots_new):
        raise SplineEditError(
            tr("the spline would need another number of points ({before} -> {after})", before=len(poles_old), after=len(poles_new))
        )
    w_old, w_new = old.getWeights(), new.getWeights()
    changes = {geo: new}
    lines = handle_lines(sketch, geo)
    circles = set(roles.get("BSplineControlPoint", []))
    centres = {}
    for i in roles.get("BSplineControlPoint", []):
        circle = sketch.Geometry[i]
        k = min(range(len(poles_old)), key=lambda j: (poles_old[j] - circle.Center).Length)
        moved = circle.copy()
        moved.Center = poles_new[k]
        centres[i] = poles_new[k]
        try:
            moved.Radius = circle.Radius * (w_new[k] / w_old[k])
        except Exception:
            pass
        changes[i] = moved
    at_old = [old.value(u) for u in knots_old]
    at_new = [new.value(u) for u in knots_new]
    for i in roles.get("BSplineKnotPoint", []):
        point = sketch.Geometry[i]
        here = V(point.X, point.Y, point.Z)
        k = min(range(len(at_old)), key=lambda j: (at_old[j] - here).Length)
        moved = point.copy()
        moved.X, moved.Y, moved.Z = at_new[k].x, at_new[k].y, at_new[k].z
        changes[i] = moved
    import Part

    for line in lines:  # (a tangent handle's ends sit on its two poles: they go with them)
        ends = _joined_ends(sketch, line, circles)
        g = sketch.Geometry[line]
        a = centres.get(ends.get(START), g.StartPoint)
        b = centres.get(ends.get(END), g.EndPoint)
        if (a - b).Length > 1e-12:
            changes[line] = Part.LineSegment(V(a.x, a.y, a.z), V(b.x, b.y, b.z))
    set_geometry(sketch, changes)


def _end(g, pos):
    return g.StartPoint if pos == START else g.EndPoint


def extend(sketch, geo, plan):
    """Carry out extend_plan's plan: the spline's end grows to the curve it meets and stays on
    it (PointOnObject, as a line's). Nothing else moves; raises SplineEditError otherwise."""
    import Sketcher

    from . import sketch_modify_tools as mt

    pos, point, other, grow = plan
    g = sketch.Geometry[geo]
    target = V(point[0], point[1], 0)
    new = extended_curve(g, pos, grow)
    helpers = set(handle_lines(sketch, geo))
    for ids in _helpers(sketch, geo).values():
        helpers |= set(ids)
    before = mt.snapshot(sketch, skip={geo} | helpers)
    reshape(sketch, geo, new)
    sketch.solve()
    if (_end(sketch.Geometry[geo], pos) - target).Length > 1e-6:
        raise SplineEditError(
            tr("this end of the spline is held where it is (a constraint on it): it cannot grow")
        )
    sketch.addConstraint(Sketcher.Constraint("PointOnObject", geo, pos, other))
    sketch.solve()
    if mt.moved_curves(sketch, before):
        raise SplineEditError(tr("extending the spline would move other curves"))
    if (_end(sketch.Geometry[geo], pos) - target).Length > 1e-6:
        raise SplineEditError(tr("the spline's end does not stay on the curve it meets"))
    log("Extend: spline %d grown to [%.6g, %.6g]" % (geo + 1, target.x, target.y))
    return True


# -- a spline cut back to a point on it (Fillet) ------------------------------------------------
def cut_back(sketch, geo, pos, point):
    """Cut spline `geo` back so that its end `pos` comes to `point` (on it): the same curve
    with its points (reshape)."""
    g = sketch.Geometry[geo]
    u = g.parameter(point)
    n = g.copy()
    if pos == END:
        n.segment(g.FirstParameter, u)
    else:
        n.segment(u, g.LastParameter)
    try:
        reshape(sketch, geo, n)
    except SplineEditError:
        # (the cut took a span away: the spline is made anew with its points)
        _remake(sketch, geo, n)


def _remake(sketch, geo, new):
    """Spline `geo` takes shape `new` with another number of points: its helpers go and come
    again for the new shape (sketch_modify_tools._helpers_before / _helpers_after)."""
    from . import sketch_modify_tools as mt
    from .sketch_geometry import set_geometry

    before = mt._helpers_before(sketch, geo)
    gid = mt._geometry_id(sketch, geo)
    helpers = sorted({i for ids in _helpers(sketch, geo).values() for i in ids})
    if helpers:
        sketch.delGeometries(helpers)
    at = mt._index_by_id(sketch, gid)
    set_geometry(sketch, {at: new})
    mt._helpers_after(sketch, before, [gid])


# -- Fillet: a spline and a line or arc ---------------------------------------------------------
def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _at_corner(sketch, picks, corner):
    """{(curve, point position)} of the points that sit on the corner and belong to the
    corner's curves: their ends there, and a spline's own fit point and control circle centre
    there (FreeCAD's spline tool joins those to the curve it starts on)."""
    out = set()
    for g in picks:
        geo = sketch.Geometry[g]
        for pos, p in ((START, geo.StartPoint), (END, geo.EndPoint)):
            if _dist((p.x, p.y), corner) <= 1e-6:
                out.add((g, pos))
        if is_spline(geo):
            for role, ids in _helpers(sketch, g).items():
                for i in ids:
                    h = sketch.Geometry[i]
                    if h.TypeId == POINT and _dist((h.X, h.Y), corner) <= 1e-6:
                        out.add((i, 1))
                    elif h.TypeId == CIRCLE_T and _dist((h.Center.x, h.Center.y), corner) <= 1e-6:
                        out.add((i, 3))
    return out


def _refs(c):
    return [(c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos)), (c.Third, int(c.ThirdPos))]


def fillet(sketch, picks, refs, r):
    """Fusion's sketch Fillet of a corner of a spline and a line or arc (`picks`, their pick
    points `refs`): the arc of radius r touching both, each curve cut back to it (the spline
    stays the same curve with its points: cut_back), the arc tied to both with an end-to-end
    Tangent. What tied the corner to other points or curves, and the dimensions to it, are kept
    on the old corner as a construction point (as the fillet of a line and an arc keeps them:
    sketch_fillet_tool.hold_corner_dimensions). Returns the arc's index. Raises
    SplineEditError (nothing should be kept: the caller takes its undo step back)."""
    import Part
    import Sketcher

    from . import sketch_fillet_core as core
    from . import sketch_fillet_tool as ft
    from . import sketch_modify_tools as mt

    g1, g2 = picks
    c1, c2 = (ft.curve_of(sketch.Geometry[g]) for g in picks)
    if c1 is None or c2 is None:
        raise SplineEditError(tr("only a spline and a line or arc are filleted together"))
    try:
        centre, t1, t2 = core.check(c1, c2, r, refs[0], refs[1])
        whole = core.takes_whole(c1, c2, r, refs[0], refs[1])
    except core.FilletError as exc:
        raise SplineEditError(str(exc).rstrip("."))
    if any(whole):
        raise SplineEditError(tr("the fillet would use a curve up: make it smaller"))
    corner = core.corner_of(c1, c2, refs[0], refs[1])
    if corner is None:
        raise SplineEditError(tr("the curves make no corner"))
    ids = {g: mt._geometry_id(sketch, g) for g in picks}
    ends = {}
    for g in picks:
        geo = sketch.Geometry[g]
        ends[g] = START if _dist(_xy(geo.StartPoint), corner) <= _dist(_xy(geo.EndPoint), corner) else END
    on_corner = {(g, ends[g]) for g in picks if _dist(_xy(_end(sketch.Geometry[g], ends[g])), corner) <= 1e-6}
    # what the corner holds, kept on the old corner point (a construction point on the line or
    # arc; not on the spline: past its new end)
    kept = ft.hold_corner_dimensions(sketch, picks, on_corner)
    corner_points = _at_corner(sketch, picks, corner)
    at_corner = [
        index
        for index, c in enumerate(sketch.Constraints)
        if c.Type != "InternalAlignment" and set(_refs(c)) & corner_points
    ]
    if at_corner:
        sketch.delConstraints(at_corner)  # (at once: one solve)
    point = None
    if any(ft.CORNER in spec for _old, spec, _e in kept):
        point = sketch.addGeometry(Part.Point(V(corner[0], corner[1], 0)), True)
        for g in picks:
            if not is_spline(sketch.Geometry[g]):
                sketch.addConstraint(Sketcher.Constraint("PointOnObject", point, 1, g))
    for old, spec, expression in kept:
        spec = tuple(point if x == ft.CORNER else x for x in spec)
        ft.readd_at_corner(sketch, old, spec, expression)
    pid = mt._geometry_id(sketch, point) if point is not None else None
    others = set()
    for g in picks:
        others.add(g)
        others |= set(handle_lines(sketch, g))
        for ids_ in _helpers(sketch, g).values():
            others |= set(ids_)
    if point is not None:
        others.add(point)
    before = mt.snapshot(sketch, skip=others)
    # each curve cut back to where the arc touches it
    for g, touch in ((g1, t1), (g2, t2)):
        at = mt._index_by_id(sketch, ids[g])
        where = V(touch[0], touch[1], 0)
        if is_spline(sketch.Geometry[at]):
            cut_back(sketch, at, ends[g], where)
        else:
            mt.cut_back(sketch, at, ends[g], where)
    a1 = math.atan2(t1[1] - centre[1], t1[0] - centre[0])
    a2 = math.atan2(t2[1] - centre[1], t2[0] - centre[0])
    span = (a2 - a1) % (2.0 * math.pi)
    if span <= math.pi:
        start, sweep, first_touch = a1, span, 1  # from the touch on curve 1
    else:
        start, sweep, first_touch = a2, 2.0 * math.pi - span, 2
    circle = Part.Circle(V(centre[0], centre[1], 0), V(0, 0, 1), r)
    arc = sketch.addGeometry(Part.ArcOfCircle(circle, start, start + sweep), False)
    arc_end = {1: START if first_touch == 1 else END, 2: END if first_touch == 1 else START}
    for k, g in ((1, g1), (2, g2)):
        at = mt._index_by_id(sketch, ids[g])
        sketch.addConstraint(Sketcher.Constraint("Tangent", at, ends[g], arc, arc_end[k]))
    sketch.solve()
    made = sketch.Geometry[arc]
    off = math.hypot(made.Center.x - centre[0], made.Center.y - centre[1])
    if off > 1e-6 * max(1.0, r) or abs(made.Radius - r) > 1e-6 * max(1.0, r):
        raise SplineEditError(tr("the arc would not stay where it touches both curves ({distance} mm off)", distance="%.3g" % off))
    if mt.moved_curves(sketch, before):
        raise SplineEditError(tr("the fillet would move other curves"))
    log(
        "Fillet: a spline corner rounded with R%.6g at [%.6g, %.6g]%s"
        % (r, corner[0], corner[1], " (corner point %s kept)" % (pid,) if pid else "")
    )
    return arc


def _xy(v):
    return (v.x, v.y)


# -- a closed fit point spline: smooth all round -------------------------------------------------
def close_smooth(sketch, geo):
    """A fit point spline whose last fit point is its first (FreeCAD's Fit Point Spline closed
    by a click on its first point: the curve open there, a kink at that point) is made closed
    and smooth all round, through the same fit points (periodic), as Fusion's closed fit point
    spline is (its API: a closed spline is also periodic). What tied its fit points to other
    curves stays (on the fit point at the same place); the join of its last point to its first
    goes (there is no last point now). Returns the spline's index now (its helpers, made
    before it by FreeCAD's tool, are made anew after it), or None when nothing changed."""
    import Part

    from . import sketch_modify_tools as mt

    g = sketch.Geometry[geo]
    if not is_spline(g) or g.isPeriodic() or (g.StartPoint - g.EndPoint).Length > 1e-7:
        return None
    fits = [g.value(u) for u in g.getKnots()][:-1]
    if len(fits) < 3:
        return None
    gid = mt._geometry_id(sketch, geo)
    new = Part.BSplineCurve()
    new.interpolate(fits, PeriodicFlag=True)
    roles = _helpers(sketch, geo)
    own = {i for ids in roles.values() for i in ids} | {geo}

    def place(ref):
        i, pos = ref
        if i == geo and pos in (START, END):
            p = sketch.Geometry[geo].StartPoint if pos == START else sketch.Geometry[geo].EndPoint
            return (p.x, p.y)
        if i in own and i != geo and sketch.Geometry[i].TypeId == POINT:
            q = sketch.Geometry[i]
            return (q.X, q.Y)
        return None

    kept = []
    for index in range(len(sketch.Constraints) - 1, -1, -1):
        c = sketch.Constraints[index]
        if c.Type == "InternalAlignment":
            continue
        refs = _refs(c)
        mine = [place(r) for r in refs]
        if not any(m is not None for m in mine):
            continue
        outside = [r for r in refs if r[0] not in own and r[0] != -2000]
        sketch.delConstraint(index, True)  # (_remake solves)
        if outside:
            kept.append((c, mine))
    _remake(sketch, geo, new)
    geo = mt._index_by_id(sketch, gid)
    knots = []
    for i in _helpers(sketch, geo).get("BSplineKnotPoint", []):
        q = sketch.Geometry[i]
        knots.append((i, (q.X, q.Y)))
    for c, mine in reversed(kept):
        refs = []
        ok = True
        for r, at in zip(_refs(c), mine):
            if at is None:
                refs.append(r[0])
                continue
            found = [i for i, q in knots if _dist(q, at) <= 1e-6]
            if not found:
                ok = False
                break
            refs.append(found[0])
        if not ok:
            warn("closed spline: a tie of its fit point not kept (%s)" % c.Type)
            continue
        positions = [1 if at is not None else int(r[1]) for r, at in zip(_refs(c), mine)]
        c.First, c.Second, c.Third = refs
        c.FirstPos, c.SecondPos, c.ThirdPos = positions
        sketch.addConstraint(c)
    log("closed spline %d made smooth all round (%d fit points)" % (geo + 1, len(fits)))
    return geo
