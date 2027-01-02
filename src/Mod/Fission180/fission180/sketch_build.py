# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes Fission 180's own sketch tools add to a sketch, with their constraints, and
the curve operations of Trim, Extend and Break (FreeCAD and Part, no Qt: the GUI tools
in sketch_draw_tools.py, sketch_modify_tools.py and sketch_constrain_tools.py call
these, and they run headless too).

Every builder adds its curves and the constraints that keep the shape what it is, and
returns a dict: "ids" (new geometry indices) and named "anchors" ((geo, pos) of the
points the user clicked, so the caller can tie them to what the click snapped to).
FreeCAD's point positions: 1 start, 2 end, 3 centre.

The caller opens the undo transaction; nothing here commits.
"""

import math

import FreeCAD as App

from . import sketch_draw_core as core
from . import sketch_equal_sides
from . import sketch_solved
from . import sketch_split
from . import sketch_trim_core as tcore
from .i18n import tr

V = App.Vector
NORMAL = V(0, 0, 1)
START, END, CENTRE = 1, 2, 3


def _v(p):
    return V(p[0], p[1], 0)


def _xy(v):
    return (v.x, v.y)


def _con(*args):
    import Sketcher

    return Sketcher.Constraint(*args)


def _arc(centre, radius, a1, a2):
    import Part

    return Part.ArcOfCircle(Part.Circle(_v(centre), NORMAL, radius), a1, a2)


def _line(a, b):
    import Part

    return Part.LineSegment(_v(a), _v(b))


def _add(sketch, geometry, construction):
    """Add the curves; returns their indices (always a list)."""
    ids = sketch.addGeometry(list(geometry), bool(construction))
    return list(ids) if isinstance(ids, (list, tuple)) else [ids]


# -- lines --------------------------------------------------------------------------------
def add_midpoint_line(sketch, a, b, construction=False, middle_point=True):
    """Fusion's Midpoint Line: the line a-b and (middle_point) a point at its middle held
    there by a Symmetric constraint (FreeCAD's form of Fusion's midpoint constraint).
    Anchors: "start", "end", "middle" (the point, or None)."""
    import Part

    (line,) = _add(sketch, [_line(a, b)], construction)
    anchors = {"start": (line, START), "end": (line, END), "middle": None}
    ids = [line]
    if middle_point:
        (point,) = _add(sketch, [Part.Point(_v(core.mid(a, b)))], False)
        sketch.addConstraint(_con("Symmetric", line, START, line, END, point, START))
        anchors["middle"] = (point, START)
        ids.append(point)
    return {"ids": ids, "anchors": anchors, "line": line}


def add_rectangle_3point(sketch, corners, construction=False):
    """Fusion's 3-Point Rectangle from its corners [p1, p2, p3, p4] (core.rectangle_3point):
    four lines joined end to end, the second square to the first and each side parallel
    to the one opposite (Fusion's perpendicular and parallel constraints), so it stays a
    rectangle at any angle. Anchors: "p1", "p2" (the first side's ends), "p3" (the
    clicked corner: the end of the second side); "edge" is the first side, "width" the
    second."""
    pts = list(corners)
    lines = _add(sketch, [_line(pts[i], pts[(i + 1) % 4]) for i in range(4)], construction)
    cons = [_con("Coincident", lines[i], END, lines[(i + 1) % 4], START) for i in range(4)]
    cons.append(_con("Perpendicular", lines[0], lines[1]))
    cons.append(_con("Parallel", lines[0], lines[2]))
    cons.append(_con("Parallel", lines[1], lines[3]))
    sketch.addConstraint(cons)
    return {
        "ids": lines,
        "anchors": {"p1": (lines[0], START), "p2": (lines[0], END), "p3": (lines[1], END)},
        "edge": lines[0],
        "width": lines[1],
    }


# -- circles ---------------------------------------------------------------------------
def add_circle(sketch, centre, radius, construction=False):
    import Part

    (circle,) = _add(sketch, [Part.Circle(_v(centre), NORMAL, radius)], construction)
    return {"ids": [circle], "anchors": {"centre": (circle, CENTRE)}, "circle": circle}


def add_tangent_circle(sketch, centre, radius, lines, construction=False):
    """A circle touching each of `lines` (sketch geometry indices of lines): Tangent
    constraints (edge to edge)."""
    built = add_circle(sketch, centre, radius, construction)
    circle = built["circle"]
    sketch.addConstraint([_con("Tangent", circle, line) for line in lines])
    return built


# -- arcs ------------------------------------------------------------------------------------
def add_tangent_arc(sketch, arc, prev, construction=False):
    """The arc (sketch_infer_core.Arc) tangent to the curve end `prev` (geo, pos):
    FreeCAD's end-to-end tangency also joins the two points. Anchors: "joint", "end"."""
    (index,) = _add(sketch, [_arc(arc.centre, arc.radius, arc.a1, arc.a2)], construction)
    sketch.addConstraint(_con("Tangent", prev[0], prev[1], index, arc.joint_pos))
    return {
        "ids": [index],
        "anchors": {"joint": (index, arc.joint_pos), "end": (index, arc.free_pos)},
        "arc": index,
    }


# -- polygons --------------------------------------------------------------------------------
def add_edge_polygon(sketch, p1, p2, sides, side_point, construction=False):
    """Fusion's Edge Polygon: the clicked edge p1-p2 and the side it goes to. Built like
    Fission 180's inscribed polygon (equal sides, corners on a construction circle: 4 degrees
    of freedom, the edge's two ends). Anchors: "p1", "p2"; "edge" is the clicked edge's
    line."""
    from . import sketch_polygon

    shape = core.edge_polygon(p1, p2, sides, side_point)
    if shape is None:
        raise ValueError(tr("the edge has no length"))
    _corners, centre, _radius = shape
    side = 1.0 if core.cross(core.sub(p2, p1), core.sub(side_point, p1)) >= 0 else -1.0
    ids = sketch_polygon.add_polygon(sketch, sides, _v(centre), _v(p1), False, construction)
    sides = int(sides)
    lines = ids[:sides]
    if side > 0:
        edge, p2_anchor = lines[0], (lines[0], END)
    else:
        edge, p2_anchor = lines[sides - 1], (lines[sides - 1], START)
    return {
        "ids": ids,
        "anchors": {"p1": (lines[0], START), "p2": p2_anchor},
        "edge": edge,
        "circle": ids[sides],
    }


# -- slots -----------------------------------------------------------------------------------
def add_linear_slot(sketch, kind, first, second, width, construction=False):
    """A linear slot (core.CENTER_TO_CENTER, OVERALL, CENTER_POINT) from the two clicked
    points and the width: two end arcs, two sides, FreeCAD's slot constraints (tangent
    joins, equal ends) and a construction line through the slot: centre to centre
    (centre-to-centre and centre-point slots) or end to end (the overall slot). The
    centre-point slot also gets a point at its middle, on the middle of that line.
    Anchors: "first", "second" (the clicked points), "centre_line"."""
    import Part

    found = core.slot_centres(kind, first, second, width)
    if found is None:
        raise ValueError(tr("the slot is too short for its width"))
    c1, c2, r = found
    arc1, arc2, side1, side2 = core.slot_outline(c1, c2, r)
    geometry = [
        _arc(arc1[1], arc1[2], arc1[3], arc1[4]),
        _arc(arc2[1], arc2[2], arc2[3], arc2[4]),
        _line(side1[1], side1[2]),
        _line(side2[1], side2[2]),
    ]
    a1, a2, l1, l2 = _add(sketch, geometry, construction)
    constraints = [
        _con("Tangent", a1, START, l1, START),
        _con("Tangent", a1, END, l2, START),
        _con("Tangent", a2, END, l1, END),
        _con("Tangent", a2, START, l2, END),
        _con("Equal", a1, a2),
    ]
    anchors = {}
    if kind == core.OVERALL:
        (line,) = _add(sketch, [_line(first, second)], True)
        constraints += [
            _con("PointOnObject", a1, CENTRE, line),
            _con("PointOnObject", a2, CENTRE, line),
            _con("PointOnObject", line, START, a1),
            _con("PointOnObject", line, END, a2),
        ]
        anchors["first"], anchors["second"] = (line, START), (line, END)
        ids = [a1, a2, l1, l2, line]
    else:
        (line,) = _add(sketch, [_line(c1, c2)], True)
        constraints += [
            _con("Coincident", line, START, a1, CENTRE),
            _con("Coincident", line, END, a2, CENTRE),
        ]
        ids = [a1, a2, l1, l2, line]
        if kind == core.CENTER_POINT:
            (point,) = _add(sketch, [Part.Point(_v(first))], False)
            constraints.append(_con("Symmetric", line, START, line, END, point, START))
            anchors["first"], anchors["second"] = (point, START), (a2, CENTRE)
            ids.append(point)
        else:
            anchors["first"], anchors["second"] = (a1, CENTRE), (a2, CENTRE)
    sketch.addConstraint(constraints)
    anchors["centre_line"] = line
    return {"ids": ids, "anchors": anchors, "arcs": (a1, a2), "line": line}


def add_arc_slot(sketch, slot, construction=False):
    """The three-point arc slot (core.arc_slot's dict): outer arc, the two end caps, the
    inner arc, with FreeCAD's arc slot's constraints. (A construction centre arc through
    the end centres would over-constrain it: its radius already follows from the caps.)
    Anchors: "first", "second" (the end centres as clicked), "centre"."""
    centre, radius, a1, a2, r = slot["centre"], slot["radius"], slot["a1"], slot["a2"], slot["r"]
    end1, end2 = core.polar(a1, radius, centre), core.polar(a2, radius, centre)
    geometry = [
        _arc(centre, radius + r, a1, a2),
        _arc(end1, r, a1 + math.pi, a1 + 2.0 * math.pi),
        _arc(end2, r, a2, a2 + math.pi),
        _arc(centre, radius - r, a1, a2),
    ]
    outer, cap1, cap2, inner = _add(sketch, geometry, construction)
    sketch.addConstraint(
        [
            _con("Coincident", outer, CENTRE, inner, CENTRE),
            _con("Tangent", inner, END, cap2, END),
            _con("Tangent", inner, START, cap1, START),
            _con("Tangent", outer, END, cap2, START),
            _con("Tangent", outer, START, cap1, END),
        ]
    )
    first, second = (cap1, CENTRE), (cap2, CENTRE)
    if slot.get("reversed"):
        first, second = second, first
    return {
        "ids": [outer, cap1, cap2, inner],
        "anchors": {"first": first, "second": second, "centre": (outer, CENTRE)},
        "caps": (cap1, cap2),
    }


# -- the conic -----------------------------------------------------------------------------
def add_conic(sketch, start, end, apex, rho, construction=False):
    """Fusion's rho conic as an exact rational quadratic B-spline: poles start, apex,
    end with weights 1, rho/(1-rho), 1; its control points shown (FreeCAD's construction
    circles, the apex weight held by a Weight constraint so rho stays) and two
    construction guidelines from the ends to the apex (Fusion's guidelines: make them
    tangent or collinear to neighbouring curves). Anchors: "start", "end", "apex".
    Returns also "spline", "apex_pole" and "weight" (the Weight constraint's index)."""
    import Part

    w = core.conic_weight(rho)
    spline = Part.BSplineCurve()
    spline.buildFromPolesMultsKnots(
        [_v(start), _v(apex), _v(end)], [3, 3], [0.0, 1.0], False, 2, [1.0, w, 1.0]
    )
    (index,) = _add(sketch, [spline], construction)
    before = sketch.GeometryCount
    sketch.exposeInternalGeometry(index)
    poles = conic_poles(sketch, index)
    if len(poles) != 3:
        raise ValueError(tr("the conic's control points could not be shown"))
    apex_pole = poles[1]
    # FreeCAD ties the poles' weights with Equal / Weight constraints as it found them:
    # the apex gets its own Weight (rho), the end poles keep theirs
    ties = [
        i
        for i, c in enumerate(sketch.Constraints)
        if c.Type in ("Equal", "Weight") and apex_pole in (c.First, c.Second)
    ]
    sketch_solved.take_out(sketch, ties)
    weight = sketch.addConstraint(_con("Weight", apex_pole, w))
    g1, g2 = _add(sketch, [_line(start, apex), _line(apex, end)], True)
    sketch.addConstraint(
        [
            _con("Coincident", g1, START, poles[0], CENTRE),
            _con("Coincident", g1, END, apex_pole, CENTRE),
            _con("Coincident", g2, START, apex_pole, CENTRE),
            _con("Coincident", g2, END, poles[2], CENTRE),
        ]
    )
    ids = [index] + list(range(before, sketch.GeometryCount))
    return {
        "ids": ids,
        "anchors": {"start": (index, START), "end": (index, END), "apex": (apex_pole, CENTRE)},
        "spline": index,
        "apex_pole": apex_pole,
        "weight": weight,
        "guides": (g1, g2),
    }


def conic_poles(sketch, spline):
    """The pole circles of a B-spline in pole order (FreeCAD's internal alignment)."""
    found = []
    for c in sketch.Constraints:
        if c.Type != "InternalAlignment" or c.Second != spline:
            continue
        geo = sketch.Geometry[c.First]
        if geo.TypeId != "Part::GeomCircle":
            continue
        found.append(c.First)
    poles = sketch.Geometry[spline].getPoles()
    order = []
    for pole in poles:
        best = min(found, key=lambda g: (sketch.Geometry[g].Center - pole).Length, default=None)
        if best is not None:
            order.append(best)
    return order


def is_conic(sketch, geo):
    """A Fission 180 conic: a rational quadratic B-spline with three poles."""
    try:
        g = sketch.Geometry[geo]
        return (
            g.TypeId == "Part::GeomBSplineCurve"
            and g.Degree == 2
            and g.NbPoles == 3
            and not g.isPeriodic()
        )
    except Exception:
        return False


def conic_rho(sketch, geo):
    """The rho of a conic B-spline (from its apex weight)."""
    weights = sketch.Geometry[geo].getWeights()
    w = weights[1] / math.sqrt(weights[0] * weights[2])
    return core.conic_rho(w)


def conic_weight_constraint(sketch, geo):
    """The index of the Weight constraint on the conic's apex pole, or None."""
    poles = conic_poles(sketch, geo)
    if len(poles) != 3:
        return None
    for i, c in enumerate(sketch.Constraints):
        if c.Type == "Weight" and c.First == poles[1]:
            return i
    return None


def is_rational(sketch, geo):
    """A B-spline whose control points have different weights (a conic, a piece of one)."""
    g = sketch.Geometry[geo]
    return g.TypeId == "Part::GeomBSplineCurve" and bool(g.isRational())


def conic_guides(sketch, geo):
    """The two construction lines from the ends of conic `geo` to its apex (add_conic): each
    joined by both ends to the conic's control points. They belong to the conic: they never
    cut it (they touch it all along its ends: Break cut a bit of 0.0001 mm off there) and they
    go when it is cut, as its control points do (the bug hunt of 2026-12-21)."""
    if geo < 0 or not is_conic(sketch, geo):
        return []
    poles = set(conic_poles(sketch, geo))
    joined = {}
    for c in sketch.Constraints:
        if c.Type != "Coincident":
            continue
        for a, pa, b in ((c.First, c.FirstPos, c.Second), (c.Second, c.SecondPos, c.First)):
            if a >= 0 and b in poles:
                joined.setdefault(a, set()).add(int(pa))
    return [
        i
        for i, ends in sorted(joined.items())
        if {START, END} <= ends
        and sketch.Geometry[i].TypeId == "Part::GeomLineSegment"
        and sketch.getConstruction(i)
    ]


# -- the curves a click can hit; intersections ---------------------------------------------
def internal_geometry(sketch):
    """The curves FreeCAD keeps as helpers of another curve (InternalAlignment): a
    spline's control-point circles and knot points, an ellipse's axes and foci. Fusion's
    splines and ellipses have no such curves: they never cut, stop or get trimmed (Luca,
    2026-11-04: Trim left pieces of a rectangle's top at its corners, where the circles
    round a spline's end control points cross it)."""
    out = set()
    for c in sketch.Constraints:
        try:
            if c.Type == "InternalAlignment" and c.First >= 0:
                out.add(c.First)
        except Exception:
            continue
    try:
        # ...and Fission 180's own hidden helper lines (a circular pattern's spokes)
        from . import sketch_helpers

        out |= sketch_helpers.hidden(sketch)
    except Exception:
        pass
    return out


def curves(sketch, external=True):
    """[(geo, Part geometry)] of the sketch's curves (no points, no helpers of other
    curves: internal_geometry); with `external` also projected / included edges
    (negative indices from -3; FreeCAD's axes -1 / -2 are left out: Fusion trims at drawn
    and projected curves, not at the origin axes)."""
    out = []
    helpers = internal_geometry(sketch)
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId != "Part::GeomPoint" and i not in helpers:
            out.append((i, g))
    if external:
        try:
            for k, g in enumerate(list(sketch.ExternalGeo)[2:]):
                if g.TypeId != "Part::GeomPoint":
                    out.append((-3 - k, g))
        except Exception:
            pass
    return out


def _is_closed(g):
    return g.TypeId in ("Part::GeomCircle", "Part::GeomEllipse") or (
        g.TypeId == "Part::GeomBSplineCurve" and g.isPeriodic()
    )


def _span(g):
    """(start angle, sweep) of an arc or circle, counter-clockwise (for
    sketch_trim_core.arcs_overlap)."""
    if g.TypeId == "Part::GeomCircle":
        return 0.0, 2.0 * math.pi
    sweep = g.LastParameter - g.FirstParameter
    first = g.StartPoint if g.Axis.z >= 0 else g.EndPoint  # (a clockwise arc runs back)
    return math.atan2(first.y - g.Center.y, first.x - g.Center.x), sweep


def overlaps(a, b, tol=1e-6):
    """Part curves a and b of a sketch lie along each other for a stretch: collinear lines
    sharing more than a point, arcs or circles of one circle sharing more than a point (a
    twin left by a rectangle drawn on an existing edge, a construction line along an edge).
    To Trim and Break such a curve is the same edge: it never cuts the other one, and no end
    is tied to it (Luca, 2026-12-15: Trim tied a line's new end to its twin, a redundant
    constraint). Other kinds of curve: False."""
    try:
        line = "Part::GeomLineSegment"
        if a.TypeId == line and b.TypeId == line:
            return tcore.segments_overlap(
                _xy(a.StartPoint), _xy(a.EndPoint), _xy(b.StartPoint), _xy(b.EndPoint), tol
            )
        round_ = ("Part::GeomCircle", "Part::GeomArcOfCircle")
        if a.TypeId in round_ and b.TypeId in round_:
            return tcore.arcs_overlap(
                _xy(a.Center), a.Radius, _span(a), _xy(b.Center), b.Radius, _span(b), tol
            )
    except Exception:
        pass
    return False


ON = 1e-6  # mm: a point this near a curve lies on it (the solver's own accuracy is finer)


def _lies_on(g, p, tol=ON):
    """(the point of curve `g` at `p`) when `p` lies on it, else None."""
    try:
        q = g.value(g.parameter(p))
    except Exception:
        return None
    return q if (q - p).Length < tol else None


def _open_ends(g):
    if _is_closed(g) or not hasattr(g, "StartPoint"):
        return []
    return [g.StartPoint, g.EndPoint]


def _same_place(a, b, first, second):
    """Points a and b, both on curves `first` and `second`, are one meeting of them: equal,
    or the two run along each other from a to b (they touch there: the crossing found lies a
    little way off the end)."""
    d = (a - b).Length
    if d < ON:
        return True
    if d > 1e-2:
        return False
    middle = _lies_on(first, (a + b) * 0.5, d)
    return middle is not None and _lies_on(second, middle, 1e-7) is not None


def meetings(target, other):
    """Where curve `other` meets curve `target` (App.Vectors on them): where they cross, and
    the ends of `other` lying on `target`. OpenCASCADE's crossings alone miss a curve that
    ends exactly on the other one about every second time, as the last digit of its end falls
    (a line drawn from side to side of a rectangle: Trim took the whole side, Break found
    nothing there, Extend ran on past it; the bug hunt of 2026-12-21)."""
    out = []
    for end in _open_ends(other):
        if _lies_on(target, end) is not None:
            out.append(V(end.x, end.y, 0))
    ends = list(out)
    try:
        crossings = target.intersectCC(other)
    except Exception:
        crossings = []  # overlapping curves and the like: no single points
    for p in crossings:
        q = V(p.X, p.Y, 0)
        if not any(_same_place(q, e, target, other) for e in ends):
            out.append(q)
    return out


def intersections(sketch, geo):
    """The parameters (on curve `geo`) where it meets the sketch's other curves (drawn,
    construction and projected), sorted, without repeats. A curve lying along `geo`
    (overlaps: a twin) does not cut it."""
    target = sketch.Geometry[geo]
    params = []
    guides = conic_guides(sketch, geo)
    own = _open_ends(target)
    for other, g in curves(sketch):
        if other == geo or other in guides or overlaps(target, g):
            continue
        for p in meetings(target, g):
            if any(_same_place(p, e, target, g) for e in own):
                continue  # (at an end of `geo` itself: no cut)
            try:
                params.append(target.parameter(p))
            except Exception:
                pass
    params.sort()
    out = []
    for t in params:  # (two curves meeting there: one cut)
        if not out or (target.value(t) - target.value(out[-1])).Length > ON:
            out.append(t)
    if len(out) > 1 and _is_closed(target):
        if (target.value(out[0]) - target.value(out[-1])).Length <= ON:
            out.pop()
    return out


def piece(sketch, geo, point, cuts=None):
    """(t0, t1, closed) of the piece of curve `geo` between the intersections nearest to
    `point` on each side (Fusion's Trim and Break work on that piece); t0/t1 are the
    curve's own ends when no intersection lies that way. For a closed curve with fewer
    than two intersections: None (no piece: the whole curve). `cuts`: intersections(sketch,
    geo) when the caller kept them (Trim / Break while the pointer stays on a curve)."""
    g = sketch.Geometry[geo]
    t = g.parameter(_v(point))
    first, last = g.FirstParameter, g.LastParameter
    if cuts is None:
        cuts = intersections(sketch, geo)
    cuts = [c for c in cuts if first + 1e-9 < c < last - 1e-9 or _is_closed(g)]
    if _is_closed(g):
        period = last - first
        if len(cuts) < 2:
            return None
        wrapped = sorted((c - first) % period + first for c in cuts)
        before = [c for c in wrapped if c <= t]
        after = [c for c in wrapped if c > t]
        t0 = before[-1] if before else wrapped[-1] - period
        t1 = after[0] if after else wrapped[0] + period
        return t0, t1, True
    before = [c for c in cuts if c < t]
    after = [c for c in cuts if c > t]
    return (before[-1] if before else first), (after[0] if after else last), False


def piece_points(sketch, geo, t0, t1, n=32):
    """A polyline along curve `geo` from parameter t0 to t1 (a closed curve may wrap)."""
    g = sketch.Geometry[geo]
    out = []
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / float(n)
        p = g.value(t)
        out.append((p.x, p.y))
    return out


# -- Extend ------------------------------------------------------------------------------------
def extend_plan(sketch, geo, point):
    """What Fusion's Extend does with a click on curve `geo` near `point`: the end nearest
    the click grows until it meets another curve. Returns (pos, new end point, the curve
    it meets, increment for SketchObject.extend) or None (not a line, arc or open spline, or
    nothing to meet). A spline goes on as its last piece goes on (sketch_spline_edit: its
    "increment" is how it grows)."""
    import Part

    g = sketch.Geometry[geo]
    click = _v(point)
    if g.TypeId == "Part::GeomBSplineCurve":
        from . import sketch_spline_edit

        return sketch_spline_edit.extend_plan(sketch, geo, point, curves(sketch))
    if g.TypeId == "Part::GeomLineSegment":
        a, b = g.StartPoint, g.EndPoint
        pos = START if (click - a).Length < (click - b).Length else END
        tip, other_end = (a, b) if pos == START else (b, a)
        direction = tip - other_end
        if direction.Length < 1e-9:
            return None
        direction.normalize()
        ray = Part.LineSegment(tip + direction * 1e-6, tip + direction * 1e6)
        best = None
        for other, curve in curves(sketch):
            if other == geo or overlaps(ray, curve):
                continue
            for q in meetings(ray, curve):
                d = (q - tip).Length
                if d > ON and (best is None or d < best[0]):
                    best = (d, q, other)
        if best is None:
            return None
        return pos, (best[1].x, best[1].y), best[2], best[0]
    if g.TypeId == "Part::GeomArcOfCircle":
        a, b = g.StartPoint, g.EndPoint
        pos = START if (click - a).Length < (click - b).Length else END
        circle = Part.Circle(g.Center, NORMAL, g.Radius)
        start, end = g.FirstParameter, g.LastParameter
        best = None
        for other, curve in curves(sketch):
            if other == geo or overlaps(circle, curve):
                continue
            for q in meetings(circle, curve):
                if (q - (a if pos == START else b)).Length <= ON:
                    continue
                angle = math.atan2(q.y - g.Center.y, q.x - g.Center.x)
                if pos == END:
                    grow = (angle - end) % (2.0 * math.pi)
                else:
                    grow = (start - angle) % (2.0 * math.pi)
                room = 2.0 * math.pi - (end - start)  # the arc cannot grow round onto itself
                if 1e-7 < grow < room - 1e-7 and (best is None or grow < best[0]):
                    best = (grow, q, other)
        if best is None:
            return None
        return pos, (best[1].x, best[1].y), best[2], best[0]
    return None


def extend_curve(sketch, geo, plan):
    """Carry out extend_plan's plan: the end grows and stays on the curve it met (a
    PointOnObject constraint). Returns True when the curve changed; raises
    sketch_spline_edit.SplineEditError (with the reason) when it cannot be done. A point held at the
    middle of the arc is let go first and held again only where it is still at the middle
    (sketch_arc_middle: the point keeps its place)."""
    from . import sketch_arc_middle

    pos, _point, other, increment = plan
    try:
        other_id = sketch.GeometryFacadeList[other].Id if other >= 0 else None
    except Exception:
        other_id = None
    records = sketch_arc_middle.release(sketch, [geo])
    if records and other_id is not None:
        # (the helper lines that went may have come before the curve met)
        now = [f.Id for f in sketch.GeometryFacadeList]
        if other_id in now:
            other = now.index(other_id)
    changed = _extend_curve(sketch, geo, (pos, _point, other, increment))
    sketch_arc_middle.rehold(sketch, records)
    return changed


def _extend_curve(sketch, geo, plan):
    pos, _point, other, increment = plan
    if sketch.Geometry[geo].TypeId == "Part::GeomBSplineCurve":
        from . import sketch_spline_edit

        return sketch_spline_edit.extend(sketch, geo, plan)
    from . import sketch_modify_tools

    return sketch_modify_tools.extend_end(sketch, geo, pos, _point, other, increment)


# -- Break ---------------------------------------------------------------------------------------
@sketch_equal_sides.kept
def break_curve(sketch, geo, point):
    """_break_curve, with a point held at the middle of the arc being broken let go first
    and held again only where it is still at a piece's middle (sketch_arc_middle)."""
    from . import sketch_arc_middle
    from . import sketch_modify_tools

    sketch.solve()
    flagged = len(sketch.RedundantConstraints)
    records = sketch_arc_middle.release(sketch, [geo])
    # (a spline's or ellipse's pieces keep its fit points, control points or axes)
    cuts = sketch_modify_tools.keeping_helpers(
        sketch, geo, lambda: _break_curve(sketch, geo, point)
    )
    _drop_said_twice(sketch, flagged)
    sketch_arc_middle.rehold(sketch, records)
    return cuts


SAID_TWICE = ("Parallel", "Perpendicular", "Tangent", "Equal", "Horizontal", "Vertical")


def _drop_said_twice(sketch, flagged):
    """After a split: the constraints FreeCAD's solver calls redundant beyond the `flagged` ones
    there were go, one by one, as long as they are of the kinds the split copies to each piece
    (SAID_TWICE): Break of a line that had been offset left it Parallel and Perpendicular twice
    over, and the sketch red (the bug hunt of 2026-12-21). They say nothing the others do not."""
    for _ in range(50):
        sketch.solve()
        redundant = sorted(sketch.RedundantConstraints)
        if len(redundant) <= flagged:
            return
        extra = [i - 1 for i in redundant if sketch.Constraints[i - 1].Type in SAID_TWICE]
        if not extra:
            return
        sketch.delConstraint(extra[-1], True)


def open_at(sketch, geo, point):
    """Closed curve `geo` opened at `point`: one arc all the way round (FreeCAD's split). At
    some angles FreeCAD rounds the full turn away and leaves an arc of no length, and the
    second cut failed ("Geom_TrimmedCurve::U1 == U2": Trim and Break of a circle did nothing,
    the bug hunt of 2026-12-21): the arc gets its turn."""
    import Part

    from . import sketch_geometry

    whole = sketch.Geometry[geo].copy()
    sketch_split.split(sketch, geo, point)
    kinds = {
        "Part::GeomCircle": Part.ArcOfCircle,
        "Part::GeomEllipse": Part.ArcOfEllipse,
    }
    arc = sketch.Geometry[geo]
    if whole.TypeId in kinds and arc.LastParameter - arc.FirstParameter < math.pi:
        at = whole.parameter(point)
        full = kinds[whole.TypeId](whole, at, at + 2.0 * math.pi)
        sketch_geometry.set_geometry(sketch, {geo: full})


def _break_curve(sketch, geo, point):
    """Fusion's Break: split curve `geo` at the intersections nearest to `point` on each
    side (2 or 3 pieces; on a closed curve two arcs). The pieces stay joined (FreeCAD's
    split puts a Coincident at each cut). Returns the number of cuts made (0: no
    intersection near the click)."""
    g = sketch.Geometry[geo]
    found = piece(sketch, geo, point)
    if found is None:
        return 0
    t0, t1, closed = found
    first, last = g.FirstParameter, g.LastParameter
    whole = g.copy()
    cut_points = []
    for t in (t0, t1):
        if closed or first + 1e-9 < t < last - 1e-9:
            p = g.value(t)
            cut_points.append(V(p.x, p.y, 0))
    if closed:
        start_cut = cut_points[0]
        open_at(sketch, geo, start_cut)  # one arc
        sketch_split.split(sketch, geo, cut_points[1])
        # FreeCAD's split joins the second cut and makes the arcs concentric, but leaves
        # the circle's own seam (the first cut) open. Fusion's pieces are separate curves
        # joined where they were cut: both cuts joined, the centres free (with the
        # centres tied as well, the second join would be half redundant)
        a, b = geo, sketch.GeometryCount - 1
        centres = [
            i
            for i, c in enumerate(sketch.Constraints)
            if c.Type == "Coincident"
            and {c.First, c.Second} == {a, b}
            and c.FirstPos == CENTRE
            and c.SecondPos == CENTRE
        ]
        sketch_solved.take_out(sketch, centres)
        sketch.addConstraint(_con("Coincident", b, END, a, START))
        return 2
    count = 0
    for p in cut_points:
        # after the first split the curve is two pieces: cut the one that holds p
        target = _holding(sketch, [geo, sketch.GeometryCount - 1] if count else [geo], p)
        if target is None:
            continue
        sketch_split.split(sketch, target, p)
        exact_pieces(sketch, whole, [geo, sketch.GeometryCount - 1])
        count += 1
    return count


def standard_form(g):
    """Conic (one-span rational spline) `g` with the end weights 1 and 1, the same shape: a
    piece of a conic has others, and FreeCAD's solver moved such a curve (weight 1 at one end,
    0.92 at the other: up to 1.8 mm) as soon as a point was tied to it. w[i] * c^i draws the
    same curve at another pace. Any other curve: as it is."""
    import Part

    weights = g.getWeights()
    if g.isPeriodic() or len(g.getKnots()) != 2 or abs(weights[0] - weights[-1]) < 1e-12:
        return g
    n = len(weights) - 1
    c = (weights[0] / weights[-1]) ** (1.0 / n)
    new = Part.BSplineCurve()
    new.buildFromPolesMultsKnots(
        g.getPoles(), [n + 1, n + 1], [0.0, 1.0], False, n,
        [1.0 if i in (0, n) else w * c ** i / weights[0] for i, w in enumerate(weights)],
    )
    return new


def exact_pieces(sketch, whole, pieces, last=False):
    """The pieces (indices) a cut left of B-spline `whole` get exactly its shape again:
    FreeCAD's split and trim solve the sketch, and so does showing a piece's control points,
    and the solver moves them on the way: a conic's weights (end weights 0.91 and 0.70
    instead of 1: Break moved it by up to 0.9 mm, and its second cut then found no curve
    there), a fit point spline's control points (up to 0.06 mm; the bug hunt of 2026-12-21).
    `last`: no cut follows, in standard_form. Returns {index: its exact shape}; the
    sketch is not solved here."""
    if whole.TypeId != "Part::GeomBSplineCurve":
        return {}
    from . import sketch_geometry

    changes = {}
    for i in pieces:
        now = sketch.Geometry[i]
        if now.TypeId != whole.TypeId or now.isPeriodic():
            continue
        exact = whole.copy()
        try:
            exact.segment(now.FirstParameter, now.LastParameter)
        except Exception:
            continue
        a, b = now.FirstParameter, now.LastParameter
        c, d = exact.FirstParameter, exact.LastParameter
        near = 1e-3 + 0.05 * exact.length()
        if all(  # (it is that stretch of it)
            (now.value(a + (b - a) * f) - exact.value(c + (d - c) * f)).Length < near
            for f in (0.0, 0.5, 1.0)
        ):
            changes[i] = standard_form(exact) if last else exact
    if changes:
        sketch_geometry.set_geometry(sketch, changes)
    return changes


def _holding(sketch, candidates, p):
    best = None
    for geo in candidates:
        if geo < 0 or geo >= sketch.GeometryCount:
            continue
        g = sketch.Geometry[geo]
        try:
            t = g.parameter(p)
            if not (g.FirstParameter + 1e-9 < t < g.LastParameter - 1e-9):
                continue
            d = (g.value(t) - p).Length
        except Exception:
            continue
        if d < 1e-6 and (best is None or d < best[0]):
            best = (d, geo)
    return best[1] if best else None


# -- small helpers for the tools ---------------------------------------------------------
def line_ends(sketch, geo):
    g = sketch.Geometry[geo]
    return _xy(g.StartPoint), _xy(g.EndPoint)


def is_line(sketch, geo):
    try:
        if geo >= 0:
            return sketch.Geometry[geo].TypeId == "Part::GeomLineSegment"
        return list(sketch.ExternalGeo)[-geo - 1].TypeId == "Part::GeomLineSegment"
    except Exception:
        return False


def geometry(sketch, geo):
    """The Part geometry of a sketch curve (negative: external, -1 / -2 the axes)."""
    if geo >= 0:
        return sketch.Geometry[geo]
    return list(sketch.ExternalGeo)[-geo - 1]
