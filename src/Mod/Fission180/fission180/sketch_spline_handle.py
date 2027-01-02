# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's tangent handles on a fit point spline (design and solver evidence:
docs/fission180/parity/sketch.md, "Spline tangent handles").

A fit point spline as FreeCAD's interpolation makes it is C2 at every fit point: with the fit
points where they are, the curve's direction there is fully set and a handle would have
nothing to turn. Activating a handle raises the spline's knot at that fit point to
multiplicity degree - 1 (Sketcher's own knot multiplicity change: the shape stays); the two
poles beside the fit point then lie on its tangent, the fit point between them. The handle is
a construction line joined to the centres of those two poles: turning it turns the tangent,
lengthening it carries the curve further along it (the magnitude: for a cubic the derivative
there is 3 (P_b - P_a) / the two knot spans), and the fit points stay. It is an ordinary
sketch line from then on: dragged, dimensioned (angle, length), constrained (Horizontal,
Collinear with a line...), deleted. At the spline's ends the fit point is the end pole: the
handle is centred on it (Fusion), one end joined to the next pole, the line kept symmetric
about the end. A spline nobody touched is never changed: old files open as they were.

Pure functions first (no FreeCAD: unit tested), then the parts that change the sketch.
"""

import math

from . import log, warn
from .i18n import tr

POINT, CIRCLE, BSPLINE = "Part::GeomPoint", "Part::GeomCircle", "Part::GeomBSplineCurve"
TOL = 1e-6


# -- pure ------------------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def flanking_poles(poles, point, tol=1e-6):
    """The numbers (i, i + 1) of the two consecutive poles that lie on a line through
    `point` on either side of it (what a knot of multiplicity degree - 1 gives), the first
    pair found; or None. At an end of the spline (the point is the first or last pole) the
    end pole and its neighbour."""
    n = len(poles)
    if n < 2:
        return None
    if math.hypot(*_sub(poles[0], point)) <= tol:
        return (0, 1)
    if math.hypot(*_sub(poles[-1], point)) <= tol:
        return (n - 2, n - 1)
    for i in range(n - 1):
        a, b = _sub(poles[i], point), _sub(poles[i + 1], point)
        la, lb = math.hypot(*a), math.hypot(*b)
        if la <= tol or lb <= tol:
            continue
        if abs(_cross(a, b)) <= tol * max(1.0, la * lb) and _dot(a, b) < 0:
            return (i, i + 1)
    return None


def knot_at(knots, u, tol=1e-7):
    """The number of the knot at parameter u, or None."""
    for i, k in enumerate(knots):
        if abs(k - u) <= tol * max(1.0, abs(k)):
            return i
    return None


def raise_by(mults, index, degree):
    """How much knot `index` must be raised for a handle there (0 at the ends)."""
    if index is None or index <= 0 or index >= len(mults) - 1:
        return 0
    return max(0, (degree - 1) - mults[index])


# -- the sketch --------------------------------------------------------------------------------
def _xy(v):
    return (v.x, v.y)


def fit_points(sketch, spline):
    """[(geo, (x, y))] of the fit points (knot points) of spline `spline`."""
    out = []
    for c in sketch.Constraints:
        if c.Type == "InternalAlignment" and c.Second == spline and c.FirstPos == 1:
            g = sketch.Geometry[c.First]
            if g.TypeId == POINT:
                out.append((c.First, (g.X, g.Y)))
    return out


def pole_circles(sketch, spline):
    """{pole number: circle geo} of spline `spline` (matched by centre)."""
    poles = [_xy(p) for p in sketch.Geometry[spline].getPoles()]
    found = {}
    for c in sketch.Constraints:
        if c.Type == "InternalAlignment" and c.Second == spline and c.FirstPos == 3:
            g = sketch.Geometry[c.First]
            if g.TypeId != CIRCLE:
                continue
            centre = _xy(g.Center)
            for i, p in enumerate(poles):
                if i not in found and math.hypot(*_sub(p, centre)) <= 1e-7 * max(1.0, abs(p[0]) + abs(p[1])):
                    found[i] = c.First
                    break
    return found


def spline_of_point(sketch, geo):
    """The spline a fit point (knot point) `geo` belongs to, or None."""
    for c in sketch.Constraints:
        if c.Type == "InternalAlignment" and c.First == geo and c.FirstPos == 1:
            if 0 <= c.Second < len(sketch.Geometry) and sketch.Geometry[c.Second].TypeId == BSPLINE:
                return c.Second
    return None


def _end_pole(pair, n):
    """The end pole (the fit point) of a handle at an end of the spline, else None."""
    if pair == (0, 1):
        return 0
    if pair == (n - 2, n - 1):
        return n - 1
    return None


def _symmetric_about(sketch, line, circle):
    for c in sketch.Constraints:
        if (
            c.Type == "Symmetric"
            and c.First == line
            and c.Second == line
            and {c.FirstPos, c.SecondPos} == {1, 2}
            and c.Third == circle
            and c.ThirdPos == 3
        ):
            return True
    return False


def _coincident_to(sketch, line, pos, circle):
    for c in sketch.Constraints:
        if c.Type != "Coincident":
            continue
        if (c.First, c.FirstPos, c.Second, c.SecondPos) in ((line, pos, circle, 3),) or (
            c.Second, c.SecondPos, c.First, c.FirstPos
        ) == (line, pos, circle, 3):
            return True
    return False


def handle_of(sketch, spline, point):
    """The construction line that is the handle at fit point `point` ((x, y)), or None."""
    spl = sketch.Geometry[spline]
    poles = [_xy(p) for p in spl.getPoles()]
    pair = flanking_poles(poles, point)
    if pair is None:
        return None
    circles = pole_circles(sketch, spline)
    a, b = circles.get(pair[0]), circles.get(pair[1])
    if a is None or b is None:
        return None
    end = _end_pole(pair, len(poles))
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId != "Part::GeomLineSegment" or not sketch.getConstruction(i):
            continue
        if end is None:
            if _coincident_to(sketch, i, 1, a) and _coincident_to(sketch, i, 2, b):
                return i
        else:
            tip, next_pole = (a, b) if end == pair[0] else (b, a)
            if _coincident_to(sketch, i, 1, next_pole) and _symmetric_about(sketch, i, tip):
                return i
    return None


def _point_geo(sketch, spline, point):
    for geo, p in fit_points(sketch, spline):
        if math.hypot(*_sub(p, point)) <= 1e-7 * max(1.0, abs(point[0]) + abs(point[1])):
            return geo
    return None


def _spline_at(sketch, point, curve_before):
    """The spline at the same place as before a knot change renumbered the sketch."""
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId == BSPLINE and _same_curve(g, curve_before):
            return i
    return None


def _same_curve(a, b):
    try:
        pa, pb = a.StartPoint, b.StartPoint
        qa, qb = a.EndPoint, b.EndPoint
        return (pa - pb).Length < 1e-7 and (qa - qb).Length < 1e-7
    except Exception:
        return False


def activate(sketch, spline, point):
    """The tangent handle at fit point `point` ((x, y)) of spline `spline`: made when there is
    none (the knot raised, the internal geometry shown, the construction line joined to the
    two poles). No transaction here. Returns (handle line geo, spline geo) or raises
    ValueError saying why."""
    import FreeCAD as App
    import Part
    import Sketcher

    from . import sketch_spline_edit

    spl = sketch.Geometry[spline]
    if spl.TypeId != BSPLINE:
        raise ValueError(tr("this is not a spline"))
    existing = handle_of(sketch, spline, point)
    if existing is not None:
        return existing, spline
    before = spl.copy()
    u = spl.parameter(App.Vector(point[0], point[1], 0))
    index = knot_at(spl.getKnots(), u)
    if index is None:
        raise ValueError(tr("this point is not a fit point of the spline"))
    more = raise_by(spl.getMultiplicities(), index, spl.Degree)
    if more:
        sketch.modifyBSplineKnotMultiplicity(spline, index + 1, more)
        spline = _spline_at(sketch, point, before)
        if spline is None:
            raise ValueError(tr("the spline could not be changed for a handle"))
    sketch_spline_edit.expose(sketch, spline)
    spl = sketch.Geometry[spline]
    poles = [_xy(p) for p in spl.getPoles()]
    pair = flanking_poles(poles, point)
    circles = pole_circles(sketch, spline)
    if pair is None or pair[0] not in circles or pair[1] not in circles:
        raise ValueError(tr("no handle can be made at this fit point"))
    a, b = poles[pair[0]], poles[pair[1]]
    end = _end_pole(pair, len(poles))
    if end is None:
        line = sketch.addGeometry(
            Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0)), True
        )
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 1, circles[pair[0]], 3))
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 2, circles[pair[1]], 3))
    else:
        # at an end the fit point is the end pole: centred on it (Fusion), one end on the next
        # pole, the other its mirror image through the end
        tip, nxt = (pair[0], pair[1]) if end == pair[0] else (pair[1], pair[0])
        t, q = poles[tip], poles[nxt]
        far = (2 * t[0] - q[0], 2 * t[1] - q[1])
        line = sketch.addGeometry(
            Part.LineSegment(App.Vector(q[0], q[1], 0), App.Vector(far[0], far[1], 0)), True
        )
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 1, circles[nxt], 3))
        sketch.addConstraint(Sketcher.Constraint("Symmetric", line, 1, line, 2, circles[tip], 3))
    log("tangent handle %d at (%.4g, %.4g) of spline %d" % (line, point[0], point[1], spline))
    return line, spline


def tangent_degrees(sketch, spline, point):
    """The spline's direction at a fit point (degrees, -180..180), for tests and the box."""
    import FreeCAD as App

    spl = sketch.Geometry[spline]
    u = spl.parameter(App.Vector(point[0], point[1], 0))
    t = spl.tangent(u)[0]
    return math.degrees(math.atan2(t.y, t.x))


def warn_failed(what, exc):
    warn("tangent handle: %s: %s" % (what, exc))
