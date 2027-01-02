# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fit Curves to Mesh Section, the FreeCAD side without a window: the section lines a sketch
holds (Create Mesh Section Sketch puts them there: fixed straight steps, end to end) and the
fitted curves put into the sketch. The dialog (sketch_fit_section_tool.py) and the AI's
fit_mesh_section both run add(). The maths is mesh_section_fit_core.

The section line a curve was fitted to becomes construction: it stays to compare with, and
the profile to extrude is the fitted one."""

import math

import FreeCAD as App

from . import log
from . import mesh_section_fit_core as core
from .i18n import tjoin, tr, trn

FitError = core.FitError

OUTLINE = tr("Lines and Arcs")
LINE, ARC = tr("Line"), tr("Arc")
OPEN_SPLINE, CLOSED_SPLINE = tr("Open Spline"), tr("Closed Spline")
CIRCLE, ELLIPSE = tr("Circle"), tr("Ellipse")
TYPES = (OUTLINE, LINE, ARC, OPEN_SPLINE, CLOSED_SPLINE, CIRCLE, ELLIPSE)
PIECES = {LINE: core.LINE, ARC: core.ARC, OPEN_SPLINE: core.SPLINE}  # between two clicks
SMOOTH = math.radians(1.5)  # joints smoother than this get a Tangent constraint


def sections_of(sketch, all_lines=False):
    """The section lines of the sketch (mesh_section_fit_core sections, ids: the sketch's
    lines). `all_lines`: also those that are construction already (fitted before)."""
    fixed = {c.First for c in sketch.Constraints if c.Type == "Block"}
    steps = []
    for k, geometry in enumerate(sketch.Geometry):
        if k in fixed and geometry.TypeId == "Part::GeomLineSegment":
            if all_lines or not sketch.getConstruction(k):
                a, b = geometry.StartPoint, geometry.EndPoint
                steps.append((k, (a.x, a.y), (b.x, b.y)))
    return [s for s in core.sections(steps) if len(s["ids"]) > 1]


def whole(section, kind, tolerance):
    """(curves, joints) of one of the types that take a whole section line."""
    if kind == OUTLINE:
        curves, joints = core.outline(section, tolerance)
        return curves, core.chained(joints)
    if not section["closed"]:
        raise FitError(tr("{kind} needs a section line that is closed.", kind=kind))
    if kind == CIRCLE:
        return [core.fit_circle(section["points"])], []
    if kind == ELLIPSE:
        return [core.fit_ellipse(section["points"])], []
    return [core.fit_spline(section["points"], True, tolerance)], []


def geometry_of(curve):
    """(the sketch geometry, {"a": which end of it, "b": ...} by Sketcher's numbers)."""
    import Part

    v = App.Vector
    z = v(0, 0, 1)
    kind = curve["kind"]
    ends = {"a": 1, "b": 2}
    if kind == core.LINE:
        return Part.LineSegment(v(*curve["a"], 0), v(*curve["b"], 0)), ends
    if kind == core.ARC:
        c = curve["center"]
        first, middle, last = (
            math.atan2(curve[k][1] - c[1], curve[k][0] - c[0]) for k in ("a", "m", "b")
        )
        full = 2.0 * math.pi
        if (middle - first) % full > (last - first) % full:  # clockwise: Sketcher's run other
            first, last = last, first
            ends = {"a": 2, "b": 1}
        if last <= first:
            last += full
        return Part.ArcOfCircle(Part.Circle(v(*c, 0), z, curve["radius"]), first, last), ends
    if kind == core.CIRCLE:
        return Part.Circle(v(*curve["center"], 0), z, curve["radius"]), {}
    if kind == core.ELLIPSE:
        if curve["major"] - curve["minor"] < 1e-6 * curve["major"]:
            return Part.Circle(v(*curve["center"], 0), z, curve["major"]), {}
        ellipse = Part.Ellipse(v(*curve["center"], 0), curve["major"], curve["minor"])
        ellipse.rotate(App.Placement(ellipse.Center, App.Rotation(z, math.degrees(curve["angle"]))))
        return ellipse, {}
    spline = Part.BSplineCurve()
    poles = [v(x, y, 0) for x, y in curve["poles"]]
    if curve["closed"]:
        # core's first span uses poles 0..3; Part's periodic curve starts one pole later
        knots = [float(k) for k in range(len(poles) + 1)]
        spline.buildFromPolesMultsKnots(poles, [1] * len(knots), knots, True, 3)
        return spline, {}
    spans = len(poles) - 3
    mults = [4] + [1] * (spans - 1) + [4]
    spline.buildFromPolesMultsKnots(poles, mults, [float(k) for k in range(spans + 1)], False, 3)
    return spline, ends


def add(sketch, fits, used=(), tolerance=0.05):
    """Put fitted curves into the sketch. `fits`: [(curves, joints)] as whole() and
    core.connect() give them; `used`: the sketch lines they were fitted to (construction from
    now on). Joined ends get a Coincident, smooth ones a Tangent constraint (left out again
    when the solver would move the curves by more than half the tolerance for them). Runs inside the caller's undo step.
    Returns the new curves' numbers."""
    import Sketcher

    made, plans = [], []
    geometry = []
    first = len(sketch.Geometry)
    for curves, joints in fits:
        start = first + len(geometry)
        ends = []
        for curve in curves:
            g, where = geometry_of(curve)
            geometry.append(g)
            ends.append(where)
        for i, end_i, j, end_j, smooth in joints:
            if smooth:
                h1, h2 = core.end_heading(curves[i], end_i), core.end_heading(curves[j], end_j)
                smooth = abs(h1[0] * h2[1] - h1[1] * h2[0]) < math.sin(SMOOTH)
            plans.append((start + i, ends[i][end_i], start + j, ends[j][end_j], smooth))
    if not geometry:
        return []
    made = list(range(first, first + len(geometry)))
    sketch.addGeometry(geometry, False)
    count = len(sketch.Constraints)

    def join(tangent):
        sketch.addConstraint(
            [
                Sketcher.Constraint("Tangent" if tangent and smooth else "Coincident", i, a, j, b)
                for i, a, j, b, smooth in plans
            ]
        )
        return sketch.solve() == 0 and not _moved(sketch, first, geometry, tolerance / 2.0)

    if plans and not join(True):
        sketch.delConstraints(list(range(count, len(sketch.Constraints))))
        sketch.delGeometries(made)  # (they were moved)
        sketch.addGeometry(geometry, False)
        join(False)
        log("fit curves: the smooth joints were left as plain ones")
    try:
        from . import sketch_spline_edit

        for k in made:
            if sketch.Geometry[k].TypeId == "Part::GeomBSplineCurve":
                sketch_spline_edit.expose(sketch, k)
    except Exception as exc:
        log("fit curves: control points not shown: %s" % exc)
    _to_construction(sketch, used)
    sketch.solve()
    return made


def _to_construction(sketch, lines):
    """All in one go: toggled one by one, the 2000 steps of a noisy scan took 10 seconds."""
    if not lines:
        return
    facades = list(sketch.GeometryFacadeList)
    for k in lines:
        facades[k].Construction = True
    sketch.GeometryFacadeList = facades


def _moved(sketch, first, geometry, most):
    """The solver moved an end of a new curve by more than `most`."""
    now = sketch.Geometry
    for k, planned in enumerate(geometry):
        if hasattr(planned, "StartPoint"):
            for end in ("StartPoint", "EndPoint"):
                if (getattr(planned, end) - getattr(now[first + k], end)).Length > most:
                    return True
    return False


def words(curves):
    """"4 lines, 4 arcs" for a note."""
    names = {
        core.LINE: lambda n: trn("{n} line", "{n} lines", n),
        core.ARC: lambda n: trn("{n} arc", "{n} arcs", n),
        core.CIRCLE: lambda n: trn("{n} circle", "{n} circles", n),
        core.ELLIPSE: lambda n: trn("{n} ellipse", "{n} ellipses", n),
        core.SPLINE: lambda n: trn("{n} spline", "{n} splines", n),
    }
    counts = {}
    for curve in curves:
        counts[curve["kind"]] = counts.get(curve["kind"], 0) + 1
    return tjoin(", ", [names[k](counts[k]) for k in names if k in counts])
