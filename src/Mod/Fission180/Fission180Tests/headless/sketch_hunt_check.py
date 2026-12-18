# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the second sketch bug hunt found (2026-12-18), each case the steps that showed it, in
real FreeCAD without a window; run by Fission180Tests/unit/test_sketch_hunt_freecad.py. The
sketches are drawn through the AI tool layer (fission180/ai/headless.py: the SKETCH tab's own
code, as the AI apps call it). Prints "sketch hunt check BAD <what>" for every failed check and
"sketch hunt check done <n>" at the end.

1. Trim refused every piece of a spline or an ellipse: "this piece cannot be removed without
   moving 10 other curve(s)". The curve's own helpers (a spline's control circles and knot
   points, an ellipse's axes) were counted as other curves, and FreeCAD's trim deletes them.
2. What is left of a trimmed spline or ellipse lost those helpers: a fit point spline its fit
   points (nothing left to drag), an ellipse arc its axes (nothing to dimension), and the
   dimensions on them (the ellipse's size). It keeps them now, as Fusion keeps a trimmed
   spline's fit points. A helper whose mark of its role was lost is known by its constraint.
   Break (FreeCAD's split) lost them the same way, and left an ellipse's axes as loose
   construction lines.
3. FreeCAD's trim stops at an ellipse's own axis ends: a click on an ellipse's half left three
   quarters of it, and an ellipse nothing crosses lost a quarter instead of going whole.
4. Offset of a chain with a spline in it (sketch_modify offset) left the spline out without a
   word and made an open loop; the Offset tool refuses a spline with the reason, and so does
   this now, changing nothing.
"""

import os

import FreeCAD as App

_count = [0]
_warnings = []
TOL = 1e-6


def _print(ok, what):
    _count[0] += 1
    print("sketch hunt check %s %s" % ("ok" if ok else "BAD", what), flush=True)
    return ok


def _host():
    from fission180.ai import headless

    return headless.HeadlessHost(allow_overwrite=False)


def _call(host, tool, args):
    from fission180.ai import executor

    return executor.run(tool, args, host)


def _sketch(name="Sketch1"):
    return App.ActiveDocument.getObject(name)


def _flagged(sk):
    sk.solve()
    return [
        list(getattr(sk, name, []) or [])
        for name in ("RedundantConstraints", "ConflictingConstraints", "MalformedConstraints")
    ]


def _roles(sk, geo):
    from fission180 import sketch_draw_helpers as dh

    return {role: len(ids) for role, ids in dh.aligned_to(sk, geo).items()}


def _kind(sk, geo):
    return sk.Geometry[geo].TypeId.split("::Geom")[-1]


def _on_curve(sk, geo, frac):
    g = sk.Geometry[geo]
    p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * frac)
    return [p.x, p.y]


def _main_curves(sk, kind):
    """Indices of the sketch's curves of `kind` that are no helper of another curve."""
    helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    return [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == "Part::Geom" + kind and i not in helpers
    ]


def _ends(sk, geo):
    g = sk.Geometry[geo]
    return g.value(g.FirstParameter), g.value(g.LastParameter)


def _close(p, xy, tol=1e-4):
    return abs(p.x - xy[0]) < tol and abs(p.y - xy[1]) < tol


def _new_design(host, name):
    _call(host, "new_design", {"name": name})
    return _call(host, "create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})


# -- 1, 2, 3: Trim on splines and ellipses -----------------------------------------------------
def case_spline_trim():
    host = _host()
    _new_design(host, "HuntSplineTrim")
    r = _call(
        host,
        "sketch_draw",
        {
            "sketch": "Sketch1",
            "kind": "fit_point_spline",
            "points": [[-10, 20], [20, 35], [40, 5], [70, 20]],
        },
    )
    _print(not r["is_error"], "a fit point spline across a rectangle is drawn: %s" % r["text"][:200])
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "one spline: %s" % spline):
        return
    spline = spline[0]
    roles = _roles(sk, spline)
    _print(
        roles.get("BSplineControlPoint", 0) > 0 and roles.get("BSplineKnotPoint", 0) > 0,
        "the spline has its control points and knot (fit) points: %s" % roles,
    )
    # the end outside the rectangle, left of x = 0
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [_on_curve(sk, spline, 0.02)]})
    _print(not r["is_error"], "Trim of the spline's end outside the rectangle is done: %s" % r["text"][:300])
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "a spline is left: %s" % spline):
        return
    spline = spline[0]
    a, b = _ends(sk, spline)
    _print(
        abs(a.x) < 1e-4 and _close(b, (70, 20)),
        "the spline now starts on the rectangle's left side and ends at [70, 20]: %s %s" % (a, b),
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    left = _roles(sk, spline)
    _print(
        left.get("BSplineControlPoint", 0) > 0 and left.get("BSplineKnotPoint", 0) > 0,
        "the trimmed spline keeps its control points and fit points: %s" % left,
    )
    _print(
        set(left) == set(roles),
        "the trimmed spline has the same kinds of helpers as before: %s / %s" % (left, roles),
    )
    # the piece inside the rectangle, between x = 0 and x = 60
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [_on_curve(sk, spline, 0.45)]})
    _print(not r["is_error"], "Trim of the spline's piece inside the rectangle is done: %s" % r["text"][:300])
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "one spline is left: %s" % spline):
        return
    a, b = _ends(sk, spline[0])
    _print(
        abs(a.x - 60) < 1e-4 and _close(b, (70, 20)),
        "the spline now runs from the rectangle's right side to [70, 20]: %s %s" % (a, b),
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    _print(
        _roles(sk, spline[0]).get("BSplineControlPoint", 0) > 0,
        "the short spline keeps its control points: %s" % _roles(sk, spline[0]),
    )
    lines = _main_curves(sk, "LineSegment")
    _print(len(lines) == 4, "the rectangle's 4 sides are still there: %s" % lines)
    doc = App.ActiveDocument
    doc.undo()
    doc.undo()
    doc.recompute()
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    ends = _ends(sk, spline[0]) if len(spline) == 1 else None
    _print(
        ends is not None and _close(ends[0], (-10, 20)) and _close(ends[1], (70, 20)),
        "Undo twice gives the whole spline back: %s" % (ends,),
    )
    App.closeDocument(doc.Name)


def case_control_spline_trim():
    host = _host()
    _new_design(host, "HuntControlTrim")
    r = _call(
        host,
        "sketch_draw",
        {
            "sketch": "Sketch1",
            "kind": "control_point_spline",
            "points": [[-10, 10], [10, 50], [30, -10], [50, 50], [75, 30]],
        },
    )
    _print(not r["is_error"], "a control point spline across a rectangle is drawn: %s" % r["text"][:200])
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "one control point spline: %s" % spline):
        return
    before = _roles(sk, spline[0])
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [_on_curve(sk, spline[0], 0.01)]})
    _print(not r["is_error"], "Trim of the control point spline's end outside is done: %s" % r["text"][:300])
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "a spline is left: %s" % spline):
        return
    a, b = _ends(sk, spline[0])
    _print(abs(a.x) < 1e-4 and _close(b, (75, 30)), "it starts on the left side: %s %s" % (a, b))
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint")
    _print(
        _roles(sk, spline[0]).get("BSplineControlPoint", 0) > 0,
        "the trimmed control point spline keeps its control points: %s / %s"
        % (_roles(sk, spline[0]), before),
    )
    App.closeDocument(App.ActiveDocument.Name)


def _ellipse(host, centre, sized=False):
    """An ellipse 15 x 6 mm round `centre` in Sketch1; `sized`: its axes dimensioned 30 and 12
    mm and its centre placed (Fusion's dimensions of an ellipse). Returns its index or None."""
    import Sketcher

    from fission180 import sketch_draw_helpers as dh

    cx, cy = centre
    r = _call(
        host,
        "sketch_draw",
        {"sketch": "Sketch1", "kind": "ellipse", "points": [[cx, cy], [cx + 15, cy], [cx, cy + 6]]},
    )
    _print(not r["is_error"], "an ellipse round %s is drawn: %s" % (centre, r["text"][:200]))
    sk = _sketch()
    ellipse = _main_curves(sk, "Ellipse")
    if not _print(len(ellipse) == 1, "one ellipse: %s" % ellipse):
        return None
    roles = dh.aligned_to(sk, ellipse[0])
    _print(
        "EllipseMajorDiameter" in roles and "EllipseMinorDiameter" in roles,
        "the ellipse has its two axes: %s" % roles,
    )
    if sized:
        major = sk.addConstraint(Sketcher.Constraint("Distance", roles["EllipseMajorDiameter"][0], 30.0))
        sk.renameConstraint(major, "ellipse_long")
        sk.addConstraint(Sketcher.Constraint("Distance", roles["EllipseMinorDiameter"][0], 12.0))
        sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, ellipse[0], 3, float(cx)))
        sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, ellipse[0], 3, float(cy)))
        App.ActiveDocument.recompute()
        _print(sk.solve() == 0 and sk.DoF == 1, "the sized ellipse has 1 degree of freedom (its turn): %s" % sk.DoF)
    return ellipse[0]


def _sizes(sk):
    """{value: name} of the sketch's Distance dimensions."""
    return {round(c.Value, 6): c.Name for c in sk.Constraints if c.Type == "Distance"}


def case_ellipse_trim():
    host = _host()
    _new_design(host, "HuntEllipseTrim")
    ellipse = _ellipse(host, (60, 20), sized=True)
    if ellipse is None:
        return
    sk = _sketch()
    roles = _roles(sk, ellipse)
    dof = sk.DoF
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[45, 20]]})
    _print(not r["is_error"], "Trim of the ellipse's half inside the rectangle is done: %s" % r["text"][:300])
    sk = _sketch()
    arcs = _main_curves(sk, "ArcOfEllipse")
    if not _print(len(arcs) == 1 and not _main_curves(sk, "Ellipse"), "an ellipse arc is left: %s" % arcs):
        return
    arc = sk.Geometry[arcs[0]]
    mid = arc.value((arc.FirstParameter + arc.LastParameter) / 2)
    a, b = _ends(sk, arcs[0])
    _print(
        mid.x > 60 + 1e-6 and abs(a.x - 60) < 1e-4 and abs(b.x - 60) < 1e-4,
        "the arc is the half outside the rectangle, from side to side: %s %s (middle %s)" % (a, b, mid),
    )
    _print(
        abs(arc.MajorRadius - 15) < 1e-4 and abs(arc.MinorRadius - 6) < 1e-4,
        "its radii are 15 and 6: %.6f %.6f" % (arc.MajorRadius, arc.MinorRadius),
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    left = _roles(sk, arcs[0])
    _print(
        "EllipseMajorDiameter" in left and "EllipseMinorDiameter" in left,
        "the ellipse arc keeps its two axes: %s" % left,
    )
    _print(set(left) <= set(roles), "no helper kind it did not have: %s / %s" % (left, roles))
    sizes = _sizes(sk)
    _print(
        sizes.get(30.0) == "ellipse_long" and 12.0 in sizes,
        "the dimensions of its axes stay, with their names: %s" % sizes,
    )
    _print(sk.DoF == dof, "it is as fully set as before: %s -> %s degrees of freedom" % (dof, sk.DoF))
    App.closeDocument(App.ActiveDocument.Name)


def case_lost_marks():
    """A helper whose own mark of its role is lost (FreeCAD's undo of a trim it took back
    leaves them "None") is still known by its constraint: the trim keeps it and its
    dimension."""
    host = _host()
    _new_design(host, "HuntLostMarks")
    ellipse = _ellipse(host, (60, 20), sized=True)
    if ellipse is None:
        return
    sk = _sketch()
    facades = sk.GeometryFacadeList
    for f in facades[ellipse + 1 :]:
        f.InternalType = "None"
    sk.GeometryFacadeList = facades
    roles = _roles(sk, ellipse)
    _print(
        "EllipseMajorDiameter" in roles and "None" not in roles,
        "the helpers' roles are read from their constraints: %s" % roles,
    )
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[45, 20]]})
    _print(not r["is_error"], "Trim of the ellipse's inner half is done: %s" % r["text"][:200])
    sk = _sketch()
    arcs = _main_curves(sk, "ArcOfEllipse")
    if not _print(len(arcs) == 1, "an ellipse arc is left: %s" % arcs):
        return
    left = _roles(sk, arcs[0])
    _print(
        "EllipseMajorDiameter" in left and "EllipseMinorDiameter" in left,
        "it keeps its two axes: %s" % left,
    )
    _print(30.0 in _sizes(sk) and 12.0 in _sizes(sk), "and their dimensions: %s" % _sizes(sk))
    App.closeDocument(App.ActiveDocument.Name)


def case_ellipse_trim_off_axis():
    """A click on the ellipse away from its axis ends (at 135 degrees)."""
    import math

    host = _host()
    _new_design(host, "HuntEllipseOffAxis")
    _call(host, "add_to_sketch", {"sketch": "Sketch1", "geometry": [{"line": [30, -5, 30, 45]}]})
    ellipse = _ellipse(host, (30, 20))
    if ellipse is None:
        return
    a = math.radians(135)
    r = _call(
        host,
        "sketch_trim",
        {"sketch": "Sketch1", "points": [[30 + 15 * math.cos(a), 20 + 6 * math.sin(a)]]},
    )
    _print(not r["is_error"], "Trim of the left half of an ellipse a line crosses is done: %s" % r["text"][:300])
    sk = _sketch()
    arcs = _main_curves(sk, "ArcOfEllipse")
    if not _print(len(arcs) == 1, "one ellipse arc is left: %s" % arcs):
        return
    arc = sk.Geometry[arcs[0]]
    a, b = _ends(sk, arcs[0])
    mid = arc.value((arc.FirstParameter + arc.LastParameter) / 2)
    _print(
        abs(a.x - 30) < 1e-4 and abs(b.x - 30) < 1e-4 and mid.x > 44,
        "the right half is left, from the line to the line: %s %s (middle %s)" % (a, b, mid),
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    App.closeDocument(App.ActiveDocument.Name)


def case_ellipse_nothing_crosses():
    """An ellipse nothing crosses goes whole (the preview shows it whole)."""
    host = _host()
    _new_design(host, "HuntEllipseAlone")
    ellipse = _ellipse(host, (30, 20), sized=True)
    if ellipse is None:
        return
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[15, 20.0]]})
    _print(not r["is_error"], "Trim of an ellipse nothing crosses is done: %s" % r["text"][:300])
    sk = _sketch()
    left = [
        (i, g.TypeId)
        for i, g in enumerate(sk.Geometry)
        if g.TypeId not in ("Part::GeomLineSegment",) or i > 3
    ]
    _print(not left, "the ellipse and its axes are gone, nothing of it is left: %s" % left)
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    App.closeDocument(App.ActiveDocument.Name)


def case_spline_middle_trim():
    """A piece between two crossings: two splines are left, each with its own points."""
    host = _host()
    _new_design(host, "HuntSplineMiddle")
    _call(host, "add_to_sketch", {"sketch": "Sketch1", "geometry": [{"line": [30, -5, 30, 45]}]})
    _call(
        host,
        "sketch_draw",
        {
            "sketch": "Sketch1",
            "kind": "fit_point_spline",
            "points": [[-10, 20], [20, 35], [40, 5], [70, 20]],
        },
    )
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 1, "one spline: %s" % spline):
        return
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [_on_curve(sk, spline[0], 0.25)]})
    _print(not r["is_error"], "Trim of the spline's piece between x = 0 and x = 30 is done: %s" % r["text"][:300])
    _print(
        "circle" not in r["text"],
        "the answer names the pieces, not the helpers made with them: %s" % r["text"][:300],
    )
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    if not _print(len(spline) == 2, "two splines are left: %s" % spline):
        return
    ends = sorted((_ends(sk, g) for g in spline), key=lambda e: e[0].x)
    _print(
        _close(ends[0][0], (-10, 20))
        and abs(ends[0][1].x) < 1e-4
        and abs(ends[1][0].x - 30) < 1e-4
        and _close(ends[1][1], (70, 20)),
        "they run [-10, 20] to the left side and the line to [70, 20]: %s" % (ends,),
    )
    _print(
        all(_roles(sk, g).get("BSplineControlPoint", 0) > 0 for g in spline),
        "both keep their control points: %s" % [_roles(sk, g) for g in spline],
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    App.closeDocument(App.ActiveDocument.Name)


# -- 2: Break on splines and ellipses ------------------------------------------------------------
def case_spline_break():
    host = _host()
    _new_design(host, "HuntSplineBreak")
    _call(
        host,
        "sketch_draw",
        {
            "sketch": "Sketch1",
            "kind": "fit_point_spline",
            "points": [[-10, 20], [20, 35], [40, 5], [70, 20]],
        },
    )
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")[0]
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "break", "points": [_on_curve(sk, spline, 0.4)]})
    _print(not r["is_error"], "Break of the spline at the rectangle's sides is done: %s" % r["text"][:200])
    sk = _sketch()
    pieces = _main_curves(sk, "BSplineCurve")
    _print(len(pieces) == 3, "three spline pieces: %s" % pieces)
    _print(
        all(
            _roles(sk, g).get("BSplineControlPoint", 0) > 0 and _roles(sk, g).get("BSplineKnotPoint", 0) > 0
            for g in pieces
        ),
        "each piece keeps its control points and fit points: %s" % [_roles(sk, g) for g in pieces],
    )
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    App.closeDocument(App.ActiveDocument.Name)


def case_ellipse_break():
    import math

    host = _host()
    _new_design(host, "HuntEllipseBreak")
    ellipse = _ellipse(host, (60, 20), sized=True)
    if ellipse is None:
        return
    a = math.radians(45)
    r = _call(
        host,
        "sketch_modify",
        {"sketch": "Sketch1", "kind": "break", "points": [[60 + 15 * math.cos(a), 20 + 6 * math.sin(a)]]},
    )
    _print(not r["is_error"], "Break of the ellipse at the rectangle's side is done: %s" % r["text"][:200])
    sk = _sketch()
    arcs = _main_curves(sk, "ArcOfEllipse")
    _print(len(arcs) == 2 and not _main_curves(sk, "Ellipse"), "two ellipse arcs: %s" % arcs)
    _print(
        all("EllipseMajorDiameter" in _roles(sk, g) and "EllipseMinorDiameter" in _roles(sk, g) for g in arcs),
        "each arc has its two axes: %s" % [_roles(sk, g) for g in arcs],
    )
    helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    loose = [
        i
        for i, g in enumerate(sk.Geometry)
        if i > 3 and g.TypeId == "Part::GeomLineSegment" and i not in helpers
    ]
    _print(not loose, "no axis is left loose (FreeCAD's split leaves them so): %s" % loose)
    sizes = [round(c.Value, 6) for c in sk.Constraints if c.Type == "Distance"]
    _print(sorted(sizes) == [12.0, 30.0], "the axes' two dimensions stay, once each: %s" % sizes)
    on_axes = [c.First for c in sk.Constraints if c.Type == "Distance"]
    _print(all(i in helpers for i in on_axes), "...on axes of the arcs: %s" % on_axes)
    _print(_flagged(sk) == [[], [], []], "no redundant, conflicting or broken constraint: %s" % _flagged(sk))
    App.closeDocument(App.ActiveDocument.Name)


# -- 4: Offset of a chain with a spline ---------------------------------------------------------
def case_offset_spline_refused():
    host = _host()
    _call(host, "new_design", {"name": "HuntOffsetSpline"})
    _call(
        host,
        "create_curve_sketch",
        {
            "plane": "XY",
            "curves": [{"line": [0, 0, 40, 0]}, {"line": [40, 0, 40, 20]}, {"line": [0, 20, 0, 0]}],
        },
    )
    _call(
        host,
        "sketch_draw",
        {"sketch": "Sketch1", "kind": "fit_point_spline", "points": [[40, 20], [20, 30], [0, 20]]},
    )
    sk = _sketch()
    spline = _main_curves(sk, "BSplineCurve")
    count = len(sk.Geometry)
    r = _call(
        host,
        "sketch_modify",
        {"sketch": "Sketch1", "kind": "offset", "curves": [0, 1, 2] + spline, "distance": -2},
    )
    _print(r["is_error"], "Offset of a loop with a spline side is refused: %s" % r["text"][:300])
    _print(
        "lines, arcs and circles" in r["text"] and str(spline[0]) in r["text"],
        "the refusal says what Offset takes and which curve is not: %s" % r["text"][:300],
    )
    _print(len(_sketch().Geometry) == count, "nothing was added: %d -> %d" % (count, len(_sketch().Geometry)))
    # the lines alone still offset
    r = _call(
        host,
        "sketch_modify",
        {"sketch": "Sketch1", "kind": "offset", "curves": [0, 1, 2], "distance": 2},
    )
    _print(not r["is_error"], "Offset of the loop's lines alone works: %s" % r["text"][:200])
    App.closeDocument(App.ActiveDocument.Name)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    import fission180

    keep = fission180._remember

    def remember(kind, msg):
        if kind == "WARNING":
            _warnings.append(msg)
        return keep(kind, msg)

    fission180._remember = remember
    try:
        for case in (
            case_spline_trim,
            case_control_spline_trim,
            case_ellipse_trim,
            case_lost_marks,
            case_ellipse_trim_off_axis,
            case_ellipse_nothing_crosses,
            case_spline_middle_trim,
            case_spline_break,
            case_ellipse_break,
            case_offset_spline_refused,
        ):
            try:
                case()
            except Exception as exc:  # a case that breaks is a failed check, not a crash
                import traceback

                traceback.print_exc()
                _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
        _print(not _warnings, "no Fission 180 warning was logged: %s" % _warnings[:5])
    finally:
        fission180._remember = keep
    print("sketch hunt check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
