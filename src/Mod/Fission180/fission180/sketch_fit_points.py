# SPDX-License-Identifier: LGPL-2.1-or-later
"""The points a sketch spline runs through, shown and held one by one (no Qt; needs FreeCAD).

Fusion's fit point spline: the curve is what its points make it. Drag one and the others stay where they
are; give one a dimension and the curve follows it. In FreeCAD's sketch such a spline has a knot at each
of its points, and the helper points on those knots can be dragged and dimensioned like any point. What
ties the curve down is then not one Fix on the whole curve (after Unfix everything about it is loose),
but a Fix on each of the points:

- closed (periodic): as many control points as points to run through, so the points alone hold it;
- open: two control points more, one beside each end: the direction it leaves in. Those two are held too.

FreeCAD shows the first point of a closed spline twice (its last knot is its first one again) and cannot
hold both ("partially redundant", 2 degrees of freedom left): the second one is taken away."""

import FreeCAD as App
import Part

NEAR = 1e-6


def show(sketch, geo):
    """The helper curves of spline `geo` shown, the curve staying exactly as it is. Returns points()."""
    from . import sketch_spline_edit

    sketch_spline_edit.expose(sketch, geo)
    found = points(sketch, geo)
    curve = sketch.Geometry[geo]
    if curve.isPeriodic() and len(found) == curve.NbKnots and _at(sketch, found[0], found[-1]):
        sketch.delGeometry(found[-1])
        found = points(sketch, geo)
    return found


def show_all(sketch, geos):
    """show() of many splines at once: the curves are put right in one go, not one after the other
    (every change of a sketch solves all of it: 20 splines took 8 s, now 1 s)."""
    exact = {geo: sketch.Geometry[geo].copy() for geo in geos}
    for geo in geos:
        sketch.exposeInternalGeometry(geo)
    put(sketch, exact)
    twice = []
    for geo, curve in exact.items():
        found = points(sketch, geo)
        if curve.isPeriodic() and len(found) == curve.NbKnots and _at(sketch, found[0], found[-1]):
            twice.append(found[-1])
    if twice:
        sketch.delGeometries(sorted(twice))


def put(sketch, exact):
    """Give curves of the sketch another shape, {geo: curve}, and lay the helper points and circles of the
    splines among them (as many control points and knots as before) on it."""
    from .sketch_geometry import set_geometry

    changes, helpers = dict(exact), {}
    for c in sketch.Constraints:
        if c.Type == "InternalAlignment" and c.Second in exact:
            helpers.setdefault(c.Second, set()).add(c.First)
    for geo, found in helpers.items():
        curve, circles, places = exact[geo], 0, 0
        for i in sorted(found):  # (FreeCAD makes them in the curve's order)
            helper = sketch.Geometry[i].copy()
            if isinstance(helper, Part.Circle):
                circles += 1
                helper.Center, helper.Radius = curve.getPole(circles), curve.getWeight(circles)
            elif isinstance(helper, Part.Point):
                places += 1
                at = curve.value(curve.getKnot(places))
                helper.X, helper.Y, helper.Z = at.x, at.y, at.z
            changes[i] = helper
    if changes:
        set_geometry(sketch, changes)


def _at(sketch, a, b):
    return (_place(sketch.Geometry[a]) - _place(sketch.Geometry[b])).Length < NEAR


def _place(geometry):
    if isinstance(geometry, Part.Point):
        return App.Vector(geometry.X, geometry.Y, geometry.Z)
    return App.Vector(geometry.Center)


def _helpers(sketch, geo, kind):
    """The helper curves of spline `geo` of one kind (Part.Point: fit points, Part.Circle: control
    points), in the curve's order (FreeCAD makes them in it)."""
    out = []
    for c in sketch.Constraints:
        if c.Type == "InternalAlignment" and c.Second == geo and isinstance(sketch.Geometry[c.First], kind):
            out.append(c.First)
    return sorted(set(out))


def points(sketch, geo):
    """The fit points shown for spline `geo`: their numbers in the sketch, in the curve's order."""
    return _helpers(sketch, geo, Part.Point)


def control_points(sketch, geo):
    """The control points shown for spline `geo` (each a small circle), in the curve's order."""
    return _helpers(sketch, geo, Part.Circle)


def holding(sketch, geo):
    """The points that hold the spline when each is fixed: its fit points, and for an open one the
    control point beside each end. [] when its points are not all shown."""
    curve = sketch.Geometry[geo]
    if not isinstance(curve, Part.BSplineCurve):
        return []
    fit, poles = points(sketch, geo), control_points(sketch, geo)
    turns = curve.getMultiplicities()
    if any(m > 1 for m in turns[1:-1]):  # (a tangent handle, a corner: more than its points)
        return []
    if curve.isPeriodic():
        return fit if len(fit) == curve.NbPoles == curve.NbKnots - 1 else []
    if len(fit) != curve.NbKnots or len(poles) != curve.NbPoles or curve.NbPoles != len(fit) + 2:
        return []
    return fit + [poles[1], poles[-2]]
