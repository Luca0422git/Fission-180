# SPDX-License-Identifier: LGPL-2.1-or-later
"""Splines in the sketch, round 3 of the sketch bug hunt (2026-12-18), in real FreeCAD without
a window; run by Fission180Tests/unit/test_sketch_spline_freecad.py. The sketches are drawn
through the AI tool layer (the SKETCH tab's own code). Prints "sketch spline check BAD
<what>" for every failed check and "sketch spline check done <n>" at the end.

1. Extend took lines and arcs only: a spline end now grows to the next curve (its last piece
   continued), stays on it, keeps its fit points, control points and tangent handles.
2. Fillet refused a corner of a spline and a line: the arc is now made exactly, tangent to
   both, the spline keeping its points and handles; two splines are refused with the reason.
3. Trim and Break keep a spline's tangent handles (and their raised knots).
4. A fit point spline whose last point is its first is closed and smooth all round
   (periodic): the AI's, and FreeCAD's tool's closed one (sketch_spline_edit.close_smooth).
5. The curvature comb (sketch_curvature.comb): Density teeth on the curve, away from the
   centre of curvature, longer with Scale.
"""

import math
import os

import FreeCAD as App

_count = [0]
_warnings = []
V = App.Vector


def _print(ok, what):
    _count[0] += 1
    print("sketch spline check %s %s" % ("ok" if ok else "BAD", what), flush=True)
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


def _splines(sk):
    own = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    return [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomBSplineCurve" and i not in own]


def _roles(sk, geo):
    from fission180 import sketch_draw_helpers as dh

    return {role: len(ids) for role, ids in dh.aligned_to(sk, geo).items()}


def _on(sk, geo, frac):
    g = sk.Geometry[geo]
    p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * frac)
    return [p.x, p.y]


def _rect_design(host, name):
    _call(host, "new_design", {"name": name})
    _call(host, "create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})


def _fit(host, points, kind="fit_point_spline"):
    r = _call(host, "sketch_draw", {"sketch": "Sketch1", "kind": kind, "points": points})
    _print(not r["is_error"], "a %s is drawn: %s" % (kind, r["text"][:160]))
    return _splines(_sketch())[-1]


def _same_shape(old, new, samples=20):
    """How far the old curve is from the new one (mm): 0 when the new one runs over it."""
    worst = 0.0
    for k in range(samples + 1):
        q = old.value(old.FirstParameter + (old.LastParameter - old.FirstParameter) * k / float(samples))
        worst = max(worst, (new.value(new.parameter(q)) - q).Length)
    return worst


def _handle(sk, spline, point):
    from fission180 import sketch_spline_handle as sh

    doc = App.ActiveDocument
    doc.openTransaction("Tangent Handle")
    line, spline = sh.activate(sk, spline, point)
    doc.commitTransaction()
    sk.solve()
    return line, spline


def _handle_at(sk, point):
    from fission180 import sketch_spline_handle as sh

    for s in _splines(sk):
        line = sh.handle_of(sk, s, point)
        if line is not None:
            t = sk.Geometry[s].tangent(sk.Geometry[s].parameter(V(point[0], point[1], 0)))[0]
            g = sk.Geometry[line]
            d = g.EndPoint - g.StartPoint
            return s, line, abs(t.cross(d).Length / d.Length)
    return None


# -- 1: Extend ----------------------------------------------------------------------------------
def case_extend():
    for kind, points in (
        ("fit_point_spline", [[10, 20], [25, 30], [40, 15], [50, 22]]),
        ("control_point_spline", [[10, 20], [25, 35], [40, 5], [50, 25]]),
    ):
        host = _host()
        _rect_design(host, "SplineExtend")
        sp = _fit(host, points, kind)
        sk = _sketch()
        old = sk.Geometry[sp].copy()
        roles = _roles(sk, sp)
        dof = sk.DoF
        r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [_on(sk, sp, 0.97)]})
        _print(not r["is_error"], "%s: Extend of its end is done: %s" % (kind, r["text"][:200]))
        sk = _sketch()
        g = sk.Geometry[sp]
        _print(abs(g.EndPoint.x - 60) < 1e-6 or abs(g.EndPoint.y - 40) < 1e-6, "%s: its end is on the rectangle: %s" % (kind, g.EndPoint))
        _print((g.StartPoint - old.StartPoint).Length < 1e-9, "%s: its start did not move" % kind)
        off = _same_shape(old, g)
        _print(off < 1e-7, "%s: the old part did not change (%.1e mm)" % (kind, off))
        _print(_roles(sk, sp) == roles, "%s: the same control points and fit points: %s / %s" % (kind, _roles(sk, sp), roles))
        on = [c for c in sk.Constraints if c.Type == "PointOnObject" and c.First == sp and c.FirstPos == 2]
        _print(len(on) == 1 and sk.DoF == dof - 1, "%s: the end stays on the side (PointOnObject; DoF %d -> %d)" % (kind, dof, sk.DoF))
        _print(_flagged(sk) == [[], [], []], "%s: nothing redundant or conflicting" % kind)
        # the other end, back to the left side
        r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [_on(sk, sp, 0.03)]})
        g = _sketch().Geometry[sp]
        _print(not r["is_error"] and (abs(g.StartPoint.x) < 1e-6 or abs(g.StartPoint.y) < 1e-6), "%s: Extend of its start too: %s" % (kind, g.StartPoint))
        App.closeDocument(App.ActiveDocument.Name)
    # an end held by a constraint does not grow
    import Sketcher

    host = _host()
    _rect_design(host, "SplineExtendHeld")
    sp = _fit(host, [[10, 20], [25, 30], [40, 15], [50, 22]])
    sk = _sketch()
    sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, sp, 2, 50.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, sp, 2, 22.0))
    sk.solve()
    count = len(sk.Constraints)
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [_on(sk, sp, 0.97)]})
    _print(r["is_error"] and "held" in r["text"], "an end held where it is is not extended, and says so: %s" % r["text"][:200])
    _print(len(_sketch().Constraints) == count and abs(_sketch().Geometry[sp].EndPoint.x - 50) < 1e-6, "...nothing changed")
    App.closeDocument(App.ActiveDocument.Name)


# -- 2: Fillet ----------------------------------------------------------------------------------
def case_fillet():
    import Sketcher

    for kind in ("fit_point_spline", "control_point_spline"):
        host = _host()
        _call(host, "new_design", {"name": "SplineFillet"})
        _call(host, "create_curve_sketch", {"plane": "XY", "curves": [{"line": [0, 0, 30, 0]}]})
        sp = _fit(host, [[30, 0], [40, 10], [45, 30], [60, 35]], kind)
        sk = _sketch()
        sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, sp, 1))
        sk.solve()
        old = sk.Geometry[sp].copy()
        roles = _roles(sk, sp)
        r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "fillet", "points": [[30, 0]], "radius": 4})
        _print(not r["is_error"], "%s: Fillet of the line and the spline is done: %s" % (kind, r["text"][:200]))
        sk = _sketch()
        arcs = [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomArcOfCircle"]
        if not _print(len(arcs) == 1, "%s: one arc: %s" % (kind, arcs)):
            App.closeDocument(App.ActiveDocument.Name)
            continue
        a, g, line = sk.Geometry[arcs[0]], sk.Geometry[sp], sk.Geometry[0]
        _print(abs(a.Radius - 4) < 1e-9, "%s: radius 4: %.12f" % (kind, a.Radius))
        ta = a.tangent(a.parameter(g.StartPoint))[0]
        ts = g.tangent(g.FirstParameter)[0]
        _print(
            (a.value(a.parameter(g.StartPoint)) - g.StartPoint).Length < 1e-7 and ta.cross(ts).Length < 1e-9,
            "%s: the arc meets the spline's new start, tangent (%.1e)" % (kind, ta.cross(ts).Length),
        )
        _print(abs(line.EndPoint.y) < 1e-9 and abs(a.Center.y - 4) < 1e-9, "%s: tangent to the line, the line still level: %s" % (kind, line.EndPoint))
        _print(_same_shape(g, old) < 1e-7, "%s: what is left of the spline did not change" % kind)
        _print(_roles(sk, sp) == roles, "%s: the spline keeps its points: %s" % (kind, _roles(sk, sp)))
        _print(_flagged(sk) == [[], [], []], "%s: nothing redundant or conflicting" % kind)
        App.closeDocument(App.ActiveDocument.Name)
    # two splines: refused with the reason
    host = _host()
    _call(host, "new_design", {"name": "TwoSplines"})
    _call(host, "create_curve_sketch", {"plane": "XY", "curves": [{"line": [-20, -20, -10, -20]}]})
    _fit(host, [[0, 0], [10, 10], [20, 5]])
    _fit(host, [[0, 0], [-10, 10], [-20, 5]])
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "fillet", "points": [[0, 0]], "radius": 2})
    _print(r["is_error"] and "two splines" in r["text"], "a fillet of two splines is refused with the reason: %s" % r["text"][:200])
    App.closeDocument(App.ActiveDocument.Name)


# -- 3: tangent handles through Trim, Extend, Break, Fillet ----------------------------------------
def case_handles():
    host = _host()
    fit = [[-10, 20], [20, 35], [40, 5], [52, 22]]
    for what in ("trim", "extend", "break"):
        _rect_design(host, "Handles")
        sp = _fit(host, fit)
        sk = _sketch()
        line, sp = _handle(sk, sp, (20.0, 35.0))
        mults = list(sk.Geometry[sp].getMultiplicities())
        _print(max(mults[1:-1]) == 2, "%s: a tangent handle at (20, 35) raised its knot: %s" % (what, mults))
        if what == "trim":
            args = ("sketch_trim", {"sketch": "Sketch1", "points": [_on(sk, sp, 0.03)]})
        elif what == "extend":
            args = ("sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [_on(sk, sp, 0.98)]})
        else:
            args = ("sketch_modify", {"sketch": "Sketch1", "kind": "break", "points": [_on(sk, sp, 0.03)]})
        r = _call(host, *args)
        _print(not r["is_error"], "%s with a handle on the spline is done: %s" % (what, r["text"][:160]))
        sk = _sketch()
        found = _handle_at(sk, (20.0, 35.0))
        _print(found is not None, "%s: the handle is still on the spline at its fit point: %s" % (what, found))
        if found:
            _print(found[2] < 1e-9, "%s: ...along the spline's tangent there (%.1e)" % (what, found[2]))
            _print(
                list(sk.Geometry[found[0]].getMultiplicities()).count(2) == 1,
                "%s: ...its raised knot kept: %s" % (what, sk.Geometry[found[0]].getMultiplicities()),
            )
        loose = [
            i for i, g in enumerate(sk.Geometry)
            if g.TypeId == "Part::GeomLineSegment" and sk.getConstruction(i) and i > 3
            and (found is None or i != found[1])
        ]
        _print(not loose, "%s: no handle line is left loose: %s" % (what, loose))
        _print(_flagged(sk) == [[], [], []], "%s: nothing redundant or conflicting" % what)
        App.closeDocument(App.ActiveDocument.Name)
    # Fillet at the spline's end
    import Sketcher

    _call(host, "new_design", {"name": "HandleFillet"})
    _call(host, "create_curve_sketch", {"plane": "XY", "curves": [{"line": [70, 0, 52, 22]}]})
    sp = _fit(host, fit)
    sk = _sketch()
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, sp, 2))
    line, sp = _handle(sk, sp, (20.0, 35.0))
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "fillet", "points": [[52, 22]], "radius": 3})
    _print(not r["is_error"], "fillet with a handle on the spline is done: %s" % r["text"][:160])
    found = _handle_at(_sketch(), (20.0, 35.0))
    _print(found is not None and found[2] < 1e-9, "fillet: the handle is still on the spline: %s" % (found,))
    _print(_flagged(_sketch()) == [[], [], []], "fillet: nothing redundant or conflicting")
    App.closeDocument(App.ActiveDocument.Name)


# -- 4: closed splines ---------------------------------------------------------------------------
def case_closed():
    host = _host()
    _rect_design(host, "Closed")
    sp = _fit(host, [[-10, 20], [30, 50], [70, 20], [30, -10], [-10, 20]])
    sk = _sketch()
    g = sk.Geometry[sp]
    _print(g.isPeriodic(), "the AI's fit point spline ending on its first point is closed and smooth (periodic)")
    pts = [(-10, 20), (30, 50), (70, 20), (30, -10)]
    _print(
        all(min((g.value(g.parameter(V(x, y, 0))) - V(x, y, 0)).Length for _ in [0]) < 1e-7 for x, y in pts),
        "...through its 4 points",
    )
    _print(_roles(sk, sp).get("BSplineKnotPoint", 0) >= 4, "...with its fit points: %s" % _roles(sk, sp))
    whole = g.length()
    # Trim of the piece past the rectangle's top right corner: a closed curve cut twice
    cut = [p for p in (g.value(u) for u in [g.FirstParameter + (g.LastParameter - g.FirstParameter) * k / 200.0 for k in range(200)]) if p.x > 57 and p.y > 37]
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[cut[0].x, cut[0].y]] if cut else [[0, 0]]})
    sk = _sketch()
    left = _splines(sk)
    _print(not r["is_error"] and len(left) == 1 and not sk.Geometry[left[0]].isPeriodic(), "Trim of a piece of it leaves one open spline: %s" % r["text"][:200])
    if left:
        e = sk.Geometry[left[0]]
        _print(
            all(abs(p.x - 60) < 1e-6 or abs(p.y - 40) < 1e-6 for p in (e.StartPoint, e.EndPoint)),
            "...running from the side to the top it was cut at: %s %s" % (e.StartPoint, e.EndPoint),
        )
        _print(e.length() > 0.9 * whole, "...the long way round (the piece outside went): %.3f of %.3f mm" % (e.length(), whole))
    App.closeDocument(App.ActiveDocument.Name)
    # FreeCAD's tool closed: last fit point on the first, a Coincident between them, the first
    # tied to a line's end
    import Part
    import Sketcher

    from fission180 import sketch_spline_edit as se

    doc = App.newDocument("ClosedTool")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    line = sk.addGeometry(Part.LineSegment(V(-30, 20, 0), V(-10, 20, 0)))
    c = Part.BSplineCurve()
    c.interpolate([V(-10, 20, 0), V(30, 50, 0), V(70, 20, 0), V(30, -10, 0), V(-10, 20, 0)])
    sp = sk.addGeometry(c)
    sk.exposeInternalGeometry(sp)
    from fission180 import sketch_draw_helpers as dh

    knots = dh.aligned_to(sk, sp)["BSplineKnotPoint"]
    at_start = [k for k in knots if (V(sk.Geometry[k].X, sk.Geometry[k].Y, 0) - V(-10, 20, 0)).Length < 1e-7]
    sk.addConstraint(Sketcher.Constraint("Coincident", at_start[0], 1, at_start[1], 1))
    sk.addConstraint(Sketcher.Constraint("Coincident", line, 2, at_start[0], 1))
    sk.solve()
    doc.openTransaction("close")
    changed = se.close_smooth(sk, sp) is not None
    doc.commitTransaction()
    sk.solve()
    sp = _splines(sk)[0]
    g = sk.Geometry[sp]
    _print(changed and g.isPeriodic(), "a spline closed by FreeCAD's tool is made smooth all round (periodic)")
    tied = [
        x for x in sk.Constraints
        if x.Type == "Coincident" and line in (x.First, x.Second)
    ]
    _print(len(tied) == 1, "...the line stays joined to its first fit point: %s" % len(tied))
    if tied:
        other = tied[0].Second if tied[0].First == line else tied[0].First
        q = sk.Geometry[other]
        _print(q.TypeId == "Part::GeomPoint" and (V(q.X, q.Y, 0) - V(-10, 20, 0)).Length < 1e-7, "...at (-10, 20)")
    _print(_flagged(sk) == [[], [], []], "...nothing redundant or conflicting: %s" % _flagged(sk))
    App.closeDocument(doc.Name)


# -- 5: the curvature comb --------------------------------------------------------------------------
def case_comb():
    import Part

    from fission180 import sketch_curvature as sc

    arc = Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0.0, math.pi / 2)
    found = sc.comb(arc, 30, 1.0)
    _print(len(found["teeth"]) == 30, "30 teeth for Density 30: %d" % len(found["teeth"]))
    ok = all(abs(math.hypot(*a) - 10) < 1e-9 for a, _b in found["teeth"])
    _print(ok, "each tooth starts on the curve")
    out = all(math.hypot(*b) > math.hypot(*a) + 1e-9 for a, b in found["teeth"])
    _print(out, "...and points away from the centre of curvature")
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in found["teeth"]]
    _print(max(lengths) - min(lengths) < 1e-9, "a circle's teeth are all as long (one curvature)")
    double = sc.comb(arc, 30, 2.0)
    l2 = math.hypot(double["teeth"][0][1][0] - double["teeth"][0][0][0], double["teeth"][0][1][1] - double["teeth"][0][0][1])
    _print(abs(l2 - 2 * lengths[0]) < 1e-9, "Scale 2 makes them twice as long: %.6f / %.6f" % (l2, lengths[0]))
    line = Part.LineSegment(V(0, 0, 0), V(10, 0, 0))
    flat = sc.comb(line, 10, 1.0)
    _print(all(a == b for a, b in flat["teeth"]), "a straight curve has no teeth")
    pts = [arc.value(arc.FirstParameter + (arc.LastParameter - arc.FirstParameter) * k / 50.0) for k in range(51)]
    smooth = sc.curve_through([(p.x, p.y) for p in pts])
    k = smooth.curvature((smooth.FirstParameter + smooth.LastParameter) / 2)
    _print(abs(k - 0.1) < 1e-3, "the curve through a drawn polyline bends as the curve did: %.6f" % k)
    _print(sc.clamp_density(500) == 100 and sc.clamp_density(1) == 2, "Density is kept to 2 .. 100")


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
        for case in (case_extend, case_fillet, case_handles, case_closed, case_comb):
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
    print("sketch spline check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
