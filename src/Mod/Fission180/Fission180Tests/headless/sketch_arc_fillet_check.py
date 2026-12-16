# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Fillet of a line and an arc, in real FreeCAD without a window: through the AI tools'
executor (fission180.ai.headless.call: sketch_modify kind fillet) and through the Fillet tool's own
build (sketch_fillet_tool.SketchFillet.build, what OK runs; the AI's call runs it too) with the two
curves picked in either order. Run by Fission180Tests/unit/test_sketch_arc_fillet_freecad.py.
Prints "arc fillet OK|BAD <what>" per check and "arc fillet done <n>" at the end.

Two bugs found while fixing the sketch fillet's flipped X / Y dimensions (2026-12-15):

keep     FreeCAD's fillet of a line and an arc (SketchObject::fillet, delConstraintOnPoint) drops
         the line's own dimension (its length, or a DistanceX / DistanceY of the line) and every
         dimension to the corner: nothing moved, but they were gone. Now they are measured from
         the old corner point (a construction point on the line and on the arc's circle), as the
         chamfer of a line and an arc does: the same name, value, formula and driving state, the
         sketch solves with nothing flagged, the degrees of freedom do not go up, and nothing but
         the corner moves. The line before or after the arc in the sketch (the AI picks them in
         that order) and picked either way round (the tool), the corner at the line's end or at
         its start; the line's own DistanceX (with a formula), its length, and dimensions to the
         corner from another point (the origin, another line's end, the arc's centre), driving and
         reference. Also both ends of the arc in one call, a line the fillet uses up, two arcs.
corner   The AI's fillet took the curves' middles as the pick points; when the line's middle lay
         nearer the line's second crossing with the arc's circle, the fillet was sized there
         ("larger than the second curve", refused). Now the corner is where the curves are joined
         (else the crossing nearest the point given): the line meeting the circle again at x = 22
         and at x = 20 (the line's middle), the plain case (the other crossing far away), and a D
         shape (a line and an arc joined at both ends) at each corner.

Found by the verifier on 2026-12-16 (twice, and d_shape): curves joined at both ends. FreeCAD's
fillet takes the first joint it finds, start to start first, so a D drawn the natural way (the
line and the arc both start at the bottom corner) could only be rounded at that corner; the top
one was refused ("FreeCAD's sketch fillet only rounds the corner where they start"). Now both, in
either order: the verifier's D (fixed, the line's own height kept), a half circle closed by its
diameter, a crescent of two arcs; also a lens of two equal arcs (FreeCAD put the fillet of one
tip at the other) and a line with a clockwise arc (refused: "Not able to fillet").
"""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
EXACT = 1e-6
LINE = "Part::GeomLineSegment"
ARC = "Part::GeomArcOfCircle"
POINT = "Part::GeomPoint"
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("arc fillet %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _call(tool, args):
    from fission180.ai import headless

    return headless.call(tool, args)


def _flagged(sk):
    out = {}
    for name in (
        "RedundantConstraints",
        "ConflictingConstraints",
        "MalformedConstraints",
        "PartiallyRedundantConstraints",
    ):
        found = list(getattr(sk, name, []) or [])
        if found:
            out[name] = found
    return out


def _healthy(sk, tag):
    code = sk.solve()
    bad = _flagged(sk)
    return _print(code == 0 and not bad, "%s: the sketch solves, nothing flagged %s" % (tag, bad))


def _design(name):
    """A new design with one empty sketch on XY."""
    answer = _call("new_design", {"name": name})
    _print(not answer["is_error"], "new_design %s (%s)" % (name, answer["text"][:120]))
    answer = _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    _print(not answer["is_error"], "create_sketch (%s)" % answer["text"][:160])
    sketches = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"]
    return sketches[-1]


def _clear(sk):
    sk.deleteAllGeometry()
    for path, _expr in list(sk.ExpressionEngine):
        sk.setExpression(path, None)
    sk.solve()


def _line(sk, a, b):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)


def _arc(sk, centre, radius, a1, a2):
    circle = Part.Circle(V(centre[0], centre[1], 0), V(0, 0, 1), radius)
    return sk.addGeometry(Part.ArcOfCircle(circle, a1, a2), False)


def _end_at(g, p):
    return 1 if (g.StartPoint - V(p[0], p[1], 0)).Length < 1e-7 else 2


def _named(sk, c, name, driving=True):
    index = sk.addConstraint(c)
    sk.renameConstraint(index, name)
    if not driving:
        sk.setDriving(index, False)
    return index


def _ends(sk):
    """The ends of the sketch's normal (not construction) lines and arcs, rounded."""
    out = []
    for i, g in enumerate(sk.Geometry):
        if g.TypeId not in (LINE, ARC) or sk.getConstruction(i):
            continue
        for p in (g.StartPoint, g.EndPoint):
            out.append((round(p.x, 5) + 0.0, round(p.y, 5) + 0.0))
    return sorted(set(out))


def _r(p):
    return (round(p[0], 5) + 0.0, round(p[1], 5) + 0.0)


def _dimensions(sk):
    return {c.Name: (c.Type, c.Value, c.Driving) for c in sk.Constraints if c.Name}


def _measured(sk, c):
    """What a distance dimension measures in the sketch as it is (DistanceX / DistanceY
    signed)."""
    if c.Second == -2000 and int(c.FirstPos) == 0:
        g = sk.Geometry[c.First]
        d = g.EndPoint - g.StartPoint
    else:
        a = sk.getPoint(c.First, int(c.FirstPos))
        b = sk.getPoint(c.Second, int(c.SecondPos))
        d = b - a
    if c.Type == "DistanceX":
        return d.x
    if c.Type == "DistanceY":
        return d.y
    return d.Length


def _curve(g):
    from fission180 import sketch_fillet_tool as tools

    return tools.curve_of(g)


# == the shapes ================================================================================
RADIUS = math.sqrt(325.0)
HALF = math.atan2(10.0, 15.0)  # the arc runs from -HALF to HALF about its centre (25, 10)


def bulged(sk, line_first, arc_before, dims):
    """The line (0,0)-(40,0) (or (40,0)-(0,0): line_first False puts the corner at its start), an
    arc from (40,0) up to (40,20) bulging right (centre (25,10); its circle crosses the line again
    at x = 10), a line on top back to (0,20) and a left side; the arc before the bottom line in
    the sketch when arc_before. Fixed (0 degrees of freedom). dims: "own_x" (the line's own
    DistanceX Run, +40 / -40, following the formula "20 mm * 2"; ToCorner, a reference DistanceX
    from the origin to the corner), "own_length" (the line's own length Len, 40; Diag, a reference
    distance from the top line's end (0, 20) to the corner), "to_corner" (ToCorner, a driving
    DistanceX from the origin to the corner; Up, a reference DistanceY from the arc's centre to
    the corner). Returns (bottom, arc, {name: (type, value, driving)}, formula or None)."""
    a, b = ((0, 0), (40, 0)) if line_first else ((40, 0), (0, 0))
    if arc_before:
        arc = _arc(sk, (25, 10), RADIUS, -HALF, HALF)
        bottom = _line(sk, a, b)
    else:
        bottom = _line(sk, a, b)
        arc = _arc(sk, (25, 10), RADIUS, -HALF, HALF)
    top = _line(sk, (40, 20), (0, 20))
    left = _line(sk, (0, 20), (0, 0))
    at40 = 2 if line_first else 1
    at0 = 3 - at40
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", bottom, at40, arc, 1),
            Sketcher.Constraint("Coincident", arc, 2, top, 1),
            Sketcher.Constraint("Coincident", top, 2, left, 1),
            Sketcher.Constraint("Coincident", left, 2, bottom, at0),
            Sketcher.Constraint("Coincident", left, 2, -1, 1),
            Sketcher.Constraint("Horizontal", bottom),
            Sketcher.Constraint("Horizontal", top),
            Sketcher.Constraint("Vertical", left),
            Sketcher.Constraint("DistanceY", left, -20.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 10.0),
            Sketcher.Constraint("Radius", arc, RADIUS),
        ]
    )
    formula = None
    if dims == "own_x":
        _named(sk, Sketcher.Constraint("DistanceX", bottom, 40.0 if line_first else -40.0), "Run")
        _named(sk, Sketcher.Constraint("DistanceX", -1, 1, bottom, at40, 40.0), "ToCorner", False)
        formula = ("Run", "20 mm * 2" if line_first else "-20 mm * 2")
        sk.setExpression(".Constraints.Run", formula[1])
    elif dims == "own_length":
        _named(sk, Sketcher.Constraint("Distance", bottom, 40.0), "Len")
        _named(
            sk,
            Sketcher.Constraint("Distance", top, 2, bottom, at40, math.sqrt(2000.0)),
            "Diag",
            False,
        )
    else:
        _named(sk, Sketcher.Constraint("DistanceX", -1, 1, bottom, at40, 40.0), "ToCorner")
        _named(sk, Sketcher.Constraint("DistanceY", arc, 3, bottom, at40, -10.0), "Up", False)
    App.ActiveDocument.recompute()
    sk.solve()
    return bottom, arc, _dimensions(sk), formula


def _fillet(sk, how, picks, point, radius):
    """The fillet of the corner at `point` (curves `picks`, in that order for the tool): how
    "ai" (sketch_modify) or "tool" (the Fillet tool's build, one undo step as OK makes it)."""
    if how == "ai":
        return _call(
            "sketch_modify",
            {"sketch": sk.Name, "kind": "fillet", "points": [list(point)], "radius": radius},
        )
    from fission180 import sketch_fillet_tool as tools
    from fission180.ai.actions import sketch_actions

    refs = tools.corner_refs(sk, picks, [point])
    tool = sketch_actions._tool(
        tools.SketchFillet, sk, corners=[(list(picks), refs)], _make_radius=float(radius)
    )
    doc = sk.Document
    doc.openTransaction("Fillet")
    try:
        tools.SketchFillet.build(tool, False)
        sk.solve()
        doc.recompute()
    except Exception as exc:
        doc.abortTransaction()
        return {"is_error": True, "text": "%s: %s" % (type(exc).__name__, exc)}
    doc.commitTransaction()
    return {"is_error": False, "text": "made %s" % tool.made}


def _corner_point(sk, at):
    """The construction points at `at`."""
    return [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == POINT and math.hypot(g.X - at[0], g.Y - at[1]) < 1e-6
    ]


def _check_rounded(
    sk, tag, picks, corner, radius, before_ends, dof, before_dims, formula, expect, changed=()
):
    """After the fillet at `corner`: healthy, not more degrees of freedom, only the corner moved
    (`expect`: (centre, touch on the line / first pick, touch on the arc / second pick) from
    sketch_fillet_core), the fillet arc there, the dimensions kept, measured from the old
    corner point. `changed`: other ends that may move (another corner rounded too)."""
    _healthy(sk, tag)
    _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
    centre, t1, t2 = expect
    got = _ends(sk)
    kept = [p for p in before_ends if p != _r(corner) and p not in changed]
    _print(
        all(p in got for p in kept) and _r(t1) in got and _r(t2) in got,
        "%s: nothing but the corner moved, the curves now end at %s and %s %s"
        % (tag, _r(t1), _r(t2), got),
    )
    _print(_r(corner) not in got, "%s: the sharp corner %s is gone %s" % (tag, _r(corner), got))
    arcs = [
        g
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == ARC
        and abs(g.Radius - radius) < EXACT
        and not sk.getConstruction(i)
        and math.hypot(g.Center.x - centre[0], g.Center.y - centre[1]) < 1e-5
    ]
    _print(
        len(arcs) == 1,
        "%s: the fillet arc R%g about %s, at the corner %s"
        % (
            tag,
            radius,
            _r(centre),
            [(_r((g.Center.x, g.Center.y)), g.Radius) for g in sk.Geometry if g.TypeId == ARC],
        ),
    )
    after = _dimensions(sk)
    _print(
        sorted(n for n in before_dims) == sorted(n for n in after if n in before_dims),
        "%s: the dimensions are all there %s -> %s" % (tag, sorted(before_dims), sorted(after)),
    )
    _print(
        all(
            n in after and after[n][0] == t and abs(after[n][1] - v) < EXACT and after[n][2] == d
            for n, (t, v, d) in before_dims.items()
        ),
        "%s: same type, value and driving state %s -> %s"
        % (tag, before_dims, {n: after.get(n) for n in before_dims}),
    )
    named = {c.Name: c for c in sk.Constraints if c.Name in before_dims}
    _print(
        all(abs(_measured(sk, c) - c.Value) < 1e-5 for c in named.values()),
        "%s: each measures what it says %s"
        % (tag, {n: round(_measured(sk, c), 6) for n, c in named.items()}),
    )
    points = _corner_point(sk, corner)
    _print(
        len(points) == 1
        and sk.getConstruction(points[0])
        and all(points[0] in (c.First, c.Second) for c in named.values()),
        "%s: they are measured from the old corner point %s (points there: %s)"
        % (tag, _r(corner), points),
    )
    if points:
        on = sorted(
            c.Second for c in sk.Constraints if c.Type == "PointOnObject" and c.First == points[0]
        )
        _print(
            sorted(picks) == on or len(on) == 2,
            "%s: the corner point is on both curves %s" % (tag, on),
        )
    if formula:
        paths = [p.lstrip(".") for p, _e in sk.ExpressionEngine]
        exprs = {p.lstrip("."): e for p, e in sk.ExpressionEngine}
        _print(
            "Constraints.%s" % formula[0] in paths
            and exprs.get("Constraints.%s" % formula[0]) == formula[1],
            "%s: %s still follows its formula %s" % (tag, formula[0], exprs),
        )


# == keep: the dimensions ======================================================================
def keep():
    from fission180 import sketch_fillet_core as core

    sk = _design("ArcFilletKeep")
    for dims in ("own_x", "own_length", "to_corner"):
        for line_first in (True, False):
            for arc_before in (False, True):
                for how, order in (("ai", None), ("tool", "line, arc"), ("tool", "arc, line")):
                    tag = "%s, corner at the line's %s, %s first in the sketch, %s%s" % (
                        dims,
                        "end" if line_first else "start",
                        "arc" if arc_before else "line",
                        how,
                        " (picked %s)" % order if order else "",
                    )
                    _clear(sk)
                    bottom, arc, before_dims, formula = bulged(sk, line_first, arc_before, dims)
                    if not _healthy(sk, tag + " before"):
                        continue
                    dof = sk.DoF
                    _print(dof == 0, "%s before: fixed (%d degrees of freedom)" % (tag, dof))
                    before_ends = _ends(sk)
                    picks = [bottom, arc] if order != "arc, line" else [arc, bottom]
                    c = [_curve(sk.Geometry[g]) for g in picks]
                    refs = core.refs_at(c[0], c[1], (40.0, 0.0))
                    expect = core.check(c[0], c[1], 3.0, *refs)
                    answer = _fillet(sk, how, picks, (40.0, 0.0), 3)
                    _print(
                        not answer["is_error"],
                        "%s: the fillet is made (%s)" % (tag, answer["text"][:200]),
                    )
                    _check_rounded(
                        sk,
                        tag,
                        picks,
                        (40.0, 0.0),
                        3.0,
                        before_ends,
                        dof,
                        before_dims,
                        formula,
                        expect,
                    )
    App.closeDocument(App.ActiveDocument.Name)


def keep_more():
    """Both ends of the arc in one call (each corner with a dimension); a line the fillet uses
    up; two arcs joined at a corner."""
    from fission180 import sketch_fillet_core as core

    sk = _design("ArcFilletKeepMore")

    tag = "both ends of the arc in one AI call"
    _clear(sk)
    bottom, arc, _d, _f = bulged(sk, True, False, "own_x")
    top = 2
    _named(sk, Sketcher.Constraint("DistanceY", -1, 1, top, 1, 20.0), "TopCorner", False)
    sk.solve()
    before_dims = _dimensions(sk)
    if _healthy(sk, tag + " before"):
        dof = sk.DoF
        before_ends = _ends(sk)
        c_bottom, c_arc, c_top = (_curve(sk.Geometry[g]) for g in (bottom, arc, top))
        low = core.check(c_bottom, c_arc, 3.0, *core.refs_at(c_bottom, c_arc, (40.0, 0.0)))
        answer = _call(
            "sketch_modify",
            {"sketch": sk.Name, "kind": "fillet", "points": [[40, 0], [40, 20]], "radius": 3},
        )
        _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:200]))
        _check_rounded(
            sk,
            tag + " (40, 0)",
            [bottom, arc],
            (40.0, 0.0),
            3.0,
            before_ends,
            dof,
            {n: v for n, v in before_dims.items() if n != "TopCorner"},
            None,
            low,
            changed=[(40.0, 20.0)],
        )
        # the top corner: the arc as it is now (cut back at (40, 0)), its far end kept
        c_arc_now = _curve(sk.Geometry[arc])
        high = core.check(c_arc, c_top, 3.0, *core.refs_at(c_arc, c_top, (40.0, 20.0)))
        got = _ends(sk)
        _print(
            _r(high[2]) in got and (40.0, 20.0) not in got,
            "%s (40, 20): the top line ends at %s %s" % (tag, _r(high[2]), got),
        )
        named = [c for c in sk.Constraints if c.Name == "TopCorner"]
        points = _corner_point(sk, (40.0, 20.0))
        _print(
            len(named) == 1
            and len(points) == 1
            and points[0] in (named[0].First, named[0].Second)
            and abs(_measured(sk, named[0]) - 20.0) < 1e-6
            and not named[0].Driving,
            "%s (40, 20): TopCorner kept, a reference from the old corner point (%s)"
            % (tag, points),
        )
        _print(c_arc_now is not None, "%s: the arc is still an arc" % tag)

    tag = "a short line the fillet uses up"
    _clear(sk)
    line = _line(sk, (36, 0), (40, 0))
    arc = _arc(sk, (55, 0), 15.0, math.pi / 2, math.pi)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", line, 2, arc, 2),
            Sketcher.Constraint("Horizontal", line),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, 55.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
            Sketcher.Constraint("Radius", arc, 15.0),
            Sketcher.Constraint("DistanceY", -1, 1, line, 1, 0.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 1, 55.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceX", line, 4.0), "Run")
    _named(sk, Sketcher.Constraint("DistanceX", -1, 1, line, 2, 40.0), "ToCorner", False)
    App.ActiveDocument.recompute()
    if _healthy(sk, tag + " before"):
        dof = sk.DoF
        before_dims = _dimensions(sk)
        c1, c2 = _curve(sk.Geometry[line]), _curve(sk.Geometry[arc])
        refs = core.refs_at(c1, c2, (40.0, 0.0))
        big = core.largest_radius(c1, c2, refs[0], refs[1], 2.0)
        _print(
            core.takes_whole(c1, c2, big, *refs) == (True, False),
            "%s: R%.6g takes the line whole" % (tag, big),
        )
        answer = _call(
            "sketch_modify",
            {"sketch": sk.Name, "kind": "fillet", "points": [[40, 0]], "radius": big},
        )
        _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:200]))
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d" % (tag, dof, sk.DoF))
        after = _dimensions(sk)
        named = {c.Name: c for c in sk.Constraints if c.Name in before_dims}
        _print(
            set(named) == set(before_dims)
            and all(abs(_measured(sk, c) - c.Value) < 1e-6 for c in named.values())
            and all(abs(after[n][1] - before_dims[n][1]) < 1e-6 for n in before_dims)
            and after["ToCorner"][2] == before_dims["ToCorner"][2],
            "%s: Run and ToCorner kept, each measuring what it says %s"
            % (tag, {n: round(_measured(sk, c), 6) for n, c in named.items()}),
        )
        # 2026-12-16 (the verifier's tab): the radius asked for drives; the used-up line's own
        # length says the same and is a reference now (it was the radius that gave way)
        _print(
            "Run" in after and not after["Run"][2],
            "%s: Run (the used-up line's length) is a reference: the radius drives" % tag,
        )
        radii = [c for c in sk.Constraints if c.Type == "Radius" and abs(c.Value - big) < 1e-9]
        _print(
            len(radii) == 1 and radii[0].Driving,
            "%s: the fillet's radius %.6g drives %s"
            % (tag, big, [(c.Value, c.Driving) for c in radii]),
        )
        legs = [i for i, g in enumerate(sk.Geometry) if g.TypeId == LINE]
        _print(not legs, "%s: no line left (no construction leg) %s" % (tag, legs))

    tag = "two arcs joined at a corner"
    _clear(sk)
    # an arc about (0, 0) from (10, 0) up to (0, 10), and one about (10, -10) from (10, 0) round
    # to (0, -10): they leave (10, 0) square to each other (their circles cross again at
    # (0, -10))
    first = _arc(sk, (0, 0), 10.0, 0.0, math.pi / 2)
    second = _arc(sk, (10, -10), 10.0, math.pi / 2, math.pi)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", first, 1, second, 1),
            Sketcher.Constraint("Coincident", first, 3, -1, 1),
            Sketcher.Constraint("Radius", first, 10.0),
            Sketcher.Constraint("DistanceX", -1, 1, first, 2, 0.0),
            Sketcher.Constraint("DistanceX", -1, 1, second, 3, 10.0),
            Sketcher.Constraint("DistanceY", -1, 1, second, 3, -10.0),
            Sketcher.Constraint("DistanceY", -1, 1, second, 2, -10.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceY", -1, 1, first, 1, 0.0), "Base")
    _named(sk, Sketcher.Constraint("Distance", second, 3, first, 1, 10.0), "Reach", False)
    App.ActiveDocument.recompute()
    if _healthy(sk, tag + " before"):
        dof = sk.DoF
        before_dims = _dimensions(sk)
        before_ends = _ends(sk)
        c1, c2 = _curve(sk.Geometry[first]), _curve(sk.Geometry[second])
        expect = core.check(c1, c2, 1.0, *core.refs_at(c1, c2, (10.0, 0.0)))
        answer = _call(
            "sketch_modify", {"sketch": sk.Name, "kind": "fillet", "points": [[10, 0]], "radius": 1}
        )
        _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:200]))
        _check_rounded(
            sk, tag, [first, second], (10.0, 0.0), 1.0, before_ends, dof, before_dims, None, expect
        )
    App.closeDocument(App.ActiveDocument.Name)


# == corner: which corner ======================================================================
def _two_crossings(sk, centre, end_angle, arc_before):
    """The line (0,0)-(40,0) and an arc about `centre` from (40,0) anticlockwise to
    `end_angle`: its circle crosses the line again at x = 2 centre.x - 40. Fixed: the line's
    start at the origin, level, its own DistanceX Run 40; the arc's centre and its far end's x
    set."""
    radius = math.hypot(40 - centre[0], centre[1])
    start = math.atan2(-centre[1], 40 - centre[0])
    if arc_before:
        arc = _arc(sk, centre, radius, start, end_angle)
        line = _line(sk, (0, 0), (40, 0))
    else:
        line = _line(sk, (0, 0), (40, 0))
        arc = _arc(sk, centre, radius, start, end_angle)
    far = sk.Geometry[arc].EndPoint
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", line, 2, arc, 1),
            Sketcher.Constraint("Coincident", line, 1, -1, 1),
            Sketcher.Constraint("Horizontal", line),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, float(centre[0])),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, float(centre[1])),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 2, far.x),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceX", line, 1, line, 2, 40.0), "Run")
    App.ActiveDocument.recompute()
    sk.solve()
    return line, arc


def corner():
    from fission180 import sketch_fillet_core as core

    sk = _design("ArcFilletCorner")
    cases = [
        # (tag, arc centre, arc end angle, radius)
        (
            "the circle crosses the line again at x = 22 (nearer its middle)",
            (31, 6),
            math.pi / 2,
            1.0,
        ),
        ("the circle crosses the line again at x = 20 (its middle)", (30, 8), math.pi / 2, 2.0),
        ("the circle crosses the line again at x = 22, a long arc", (31, 6), 2.8, 1.0),
        (
            "plain: the circle crosses the line again at x = 10 (far from the middle)",
            (25, -10),
            math.pi / 2,
            3.0,
        ),
    ]
    for label, centre, end_angle, radius in cases:
        for arc_before in (False, True):
            for how in ("ai", "tool"):
                tag = "%s, %s first, %s" % (label, "arc" if arc_before else "line", how)
                _clear(sk)
                line, arc = _two_crossings(sk, centre, end_angle, arc_before)
                if not _healthy(sk, tag + " before"):
                    continue
                dof = sk.DoF
                before_ends = _ends(sk)
                before_dims = _dimensions(sk)
                c1, c2 = _curve(sk.Geometry[line]), _curve(sk.Geometry[arc])
                middles = ((20.0, 0.0), _mid(sk.Geometry[arc]))
                other = 2 * centre[0] - 40.0
                _print(
                    abs(core.corner_of(c1, c2, *middles)[0] - 40.0) < 1e-9,
                    "%s: the corner is where the curves are joined (40, 0), not the crossing "
                    "nearest their middles (x = %g)" % (tag, other),
                )
                expect = core.check(c1, c2, radius, *core.refs_at(c1, c2, (40.0, 0.0)))
                _print(
                    math.hypot(expect[0][0] - 40.0, expect[0][1]) < 3 * radius,
                    "%s: the fillet expected at the corner %s" % (tag, _r(expect[0])),
                )
                answer = _fillet(sk, how, [line, arc], (40.0, 0.0), radius)
                _print(
                    not answer["is_error"],
                    "%s: the fillet is made (%s)" % (tag, answer["text"][:200]),
                )
                _check_rounded(
                    sk,
                    tag,
                    [line, arc],
                    (40.0, 0.0),
                    radius,
                    before_ends,
                    dof,
                    before_dims,
                    None,
                    expect,
                )
                g = sk.Geometry[line]
                _print(
                    min(g.StartPoint.x, g.EndPoint.x) < 1e-9
                    and max(g.StartPoint.x, g.EndPoint.x) > (other + 40.0) / 2.0,
                    "%s: the line runs from 0 to the fillet by (40, 0), not to x = %g (%s, %s)"
                    % (tag, other, g.StartPoint, g.EndPoint),
                )
    App.closeDocument(App.ActiveDocument.Name)


def _mid(g):
    t = (g.FirstParameter + g.LastParameter) / 2.0
    p = g.value(t)
    return (p.x, p.y)


def d_shape():
    """A line and an arc joined at both ends (a half circle closed by its diameter): the corner
    asked for is rounded, then the other one, through the AI and the Fillet tool. FreeCAD's
    fillet takes the first joint it finds, start to start first: the curves are given to it the
    other way round when one starts where the other ends; when they start together and end
    together (the arc under the line, both from left to right) one start is moved off the joint
    for the fillet (sketch_fillet_tool.part_starts). That corner was refused until 2026-12-16
    ("FreeCAD's sketch fillet only rounds the corner where they start"); Fusion rounds both."""
    sk = _design("ArcFilletD")
    for pattern in ("over", "under"):
        for arc_before in (False, True):
            for at in ((10.0, 0.0), (-10.0, 0.0)):
                for how in ("ai", "tool"):
                    tag = "D shape, the arc %s the line (%s first), the corner %s, %s" % (
                        pattern,
                        "arc" if arc_before else "line",
                        list(at),
                        how,
                    )
                    _clear(sk)
                    a1, a2 = (0.0, math.pi) if pattern == "over" else (math.pi, 2 * math.pi)
                    if arc_before:
                        arc = _arc(sk, (0, 0), 10.0, a1, a2)
                        line = _line(sk, (-10, 0), (10, 0))
                    else:
                        line = _line(sk, (-10, 0), (10, 0))
                        arc = _arc(sk, (0, 0), 10.0, a1, a2)
                    g = sk.Geometry[arc]
                    cons = [
                        Sketcher.Constraint("Horizontal", line),
                        Sketcher.Constraint("Coincident", arc, 3, -1, 1),
                        Sketcher.Constraint("Radius", arc, 10.0),
                    ]
                    for lp, p in ((1, (-10, 0)), (2, (10, 0))):
                        cons.append(Sketcher.Constraint("Coincident", line, lp, arc, _end_at(g, p)))
                    sk.addConstraint(cons)
                    _named(
                        sk,
                        Sketcher.Constraint("DistanceX", -1, 1, line, 2 if at[0] > 0 else 1, at[0]),
                        "Corner",
                        False,
                    )
                    App.ActiveDocument.recompute()
                    if not _healthy(sk, tag + " before"):
                        continue
                    dof = sk.DoF
                    other = (-at[0], 0.0)
                    for step, corner in enumerate((at, other)):
                        answer = _fillet(sk, how, [line, arc], corner, 2)
                        _print(
                            not answer["is_error"],
                            "%s: corner %s done (%s)" % (tag, list(corner), answer["text"][:200]),
                        )
                        _healthy(sk, "%s, corner %s" % (tag, list(corner)))
                        _print(
                            sk.DoF <= dof,
                            "%s, corner %s: degrees of freedom %d -> %d"
                            % (tag, list(corner), dof, sk.DoF),
                        )
                        got = _ends(sk)
                        stays = ", the other one stays" if step == 0 else ""
                        _print(
                            _r(corner) not in got and (step == 1 or _r(other) in got),
                            "%s: corner %s rounded%s %s" % (tag, list(corner), stays, got),
                        )
                        fillets = [
                            i
                            for i, h in enumerate(sk.Geometry)
                            if h.TypeId == ARC and abs(h.Radius - 2.0) < 1e-12
                        ]
                        tangent = all(_tangent_at_ends(sk, i) for i in fillets)
                        _print(
                            len(fillets) == step + 1 and tangent,
                            "%s, corner %s: %d fillet arc(s), exactly R2, tangent at both ends"
                            % (tag, list(corner), step + 1),
                        )
                    named = [c for c in sk.Constraints if c.Name == "Corner"]
                    _print(
                        len(named) == 1 and abs(_measured(sk, named[0]) - at[0]) < 1e-6,
                        "%s: Corner kept, measured from the old corner point" % tag,
                    )
    App.closeDocument(App.ActiveDocument.Name)


def _tangent_at_ends(sk, arc):
    """The arc `arc` is tangent, at each of its ends, to the one other curve that ends there."""
    g = sk.Geometry[arc]
    for p in (g.StartPoint, g.EndPoint):
        others = [
            h
            for i, h in enumerate(sk.Geometry)
            if i != arc
            and h.TypeId in (LINE, ARC)
            and not sk.getConstruction(i)
            and min((p - h.StartPoint).Length, (p - h.EndPoint).Length) < 1e-9
        ]
        if len(others) != 1:
            return False
        h = others[0]
        if h.TypeId == LINE:
            t = h.EndPoint - h.StartPoint
        else:
            q = p - h.Center
            t = V(-q.y, q.x, 0)
        radial = p - g.Center
        if abs(t.dot(radial)) > 1e-9 * t.Length * radial.Length:
            return False
    return True


# == twice: curves joined at both ends, both corners =========================================
def _verifier_d(sk):
    """The verifier's D (2026-12-16): drawn the natural way, the line (0,-8) up to (0,8), then
    the arc round to the right (centre (6,0), R10) stored from (0,-8): the two start together
    and end together. Fixed; the line's own height Height (16) names both corners."""
    line = _line(sk, (0, -8), (0, 8))
    arc = _arc(sk, (6, 0), 10.0, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, 6.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceY", line, 16.0), "Height")
    return [line, arc], [(0.0, 8.0), (0.0, -8.0)], 2.0


def _crescent(sk):
    """Two arcs both from (-5,0) anticlockwise to (5,0) (centres (0,3) and (0,-3), one radius):
    a crescent; they start together and end together. Fixed; Span, a reference from tip to
    tip, names both corners."""
    radius = math.sqrt(34.0)
    inner = _arc(sk, (0, 3), radius, math.atan2(-3, -5), math.atan2(-3, 5))
    outer = _arc(sk, (0, -3), radius, math.atan2(3, -5), math.atan2(3, 5) + 2 * math.pi)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", inner, 1, outer, 1),
            Sketcher.Constraint("Coincident", inner, 2, outer, 2),
            Sketcher.Constraint("Radius", inner, radius),
            Sketcher.Constraint("Radius", outer, radius),
            Sketcher.Constraint("DistanceX", -1, 1, inner, 3, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, inner, 3, 3.0),
            Sketcher.Constraint("DistanceX", -1, 1, outer, 3, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, outer, 3, -3.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceX", inner, 1, inner, 2, 10.0), "Span", False)
    return [inner, outer], [(5.0, 0.0), (-5.0, 0.0)], 1.0


def _lens(sk):
    """A lens of two arcs of one radius (centres (0,-3) and (0,3)), tips (5,0) and (-5,0): one
    starts where the other ends. FreeCAD's fillet put the arc asked for at (5,0) at the other
    tip whatever the pick points (its two offset circles of one radius met only once); the arcs
    were pulled there (sketch_fillet_tool.settle, 2026-12-16). Fixed; Span names both tips."""
    radius = math.sqrt(34.0)
    upper = _arc(sk, (0, -3), radius, math.atan2(3, 5), math.atan2(3, -5))
    lower = _arc(sk, (0, 3), radius, math.atan2(-3, -5), math.atan2(-3, 5))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", upper, 2, lower, 1),
            Sketcher.Constraint("Coincident", upper, 1, lower, 2),
            Sketcher.Constraint("Radius", upper, radius),
            Sketcher.Constraint("Radius", lower, radius),
            Sketcher.Constraint("DistanceX", -1, 1, upper, 3, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, upper, 3, -3.0),
            Sketcher.Constraint("DistanceX", -1, 1, lower, 3, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, lower, 3, 3.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceX", lower, 1, lower, 2, 10.0), "Span", False)
    return [upper, lower], [(5.0, 0.0), (-5.0, 0.0)], 1.0


def _clockwise(sk):
    """The line (-10,0)-(0,0) and an arc drawn clockwise through three points to (0,0) (centre
    (3,-4), R5; its axis points down, as a mirrored or imported arc's): both end at the corner
    (0,0). The sketch's start of such an arc is its anticlockwise start (its EndPoint); FreeCAD's
    fillet looked for the joint with its own start and end and was refused ("Not able to
    fillet"), the preview's maths read it as the rest of its circle (2026-12-16). The line's own
    DistanceX Run (10) names the corner."""
    line = _line(sk, (-10, 0), (0, 0))
    turn = [math.radians(200.0), math.radians(160.0)]
    points = [V(3 + 5 * math.cos(t), -4 + 5 * math.sin(t), 0) for t in turn] + [V(0, 0, 0)]
    arc = sk.addGeometry(Part.ArcOfCircle(*points), False)
    g = sk.Geometry[arc]
    _print(g.Axis.z < 0, "a clockwise arc stays clockwise in the sketch (axis %s)" % g.Axis)
    corner = 1 if (sk.getPoint(arc, 1) - V(0, 0, 0)).Length < 1e-7 else 2
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", line, 2, arc, corner),
            Sketcher.Constraint("Horizontal", line),
            Sketcher.Constraint("DistanceX", -1, 1, line, 1, -10.0),
            Sketcher.Constraint("DistanceY", -1, 1, line, 1, 0.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, 3.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, -4.0),
        ]
    )
    _named(sk, Sketcher.Constraint("DistanceX", line, 10.0), "Run")
    return [line, arc], [(0.0, 0.0)], 1.0


def twice():
    """Shapes whose two curves are joined at both ends (and one clockwise arc): each corner in
    either order, through the AI and the Fillet tool: the fillet exactly where the preview
    shows it (sketch_fillet_core), exactly the radius asked for and tangent, nothing else
    moved, the dimensions kept (measured from the old corner point), nothing redundant, the
    degrees of freedom not more, one undo step each (undone: the shape as it was)."""
    from fission180 import sketch_fillet_core as core

    sk = _design("ArcFilletTwice")
    doc = App.ActiveDocument
    doc.UndoMode = 1
    for label, shape in (
        ("the verifier's D", _verifier_d),
        ("a crescent", _crescent),
        ("a lens of two equal arcs", _lens),
        ("a line and a clockwise arc", _clockwise),
    ):
        for flip in (False, True):
            for how in ("ai", "tool"):
                _clear(sk)
                picks, corners, radius = shape(sk)
                if flip:
                    if len(corners) < 2:
                        continue
                    corners = corners[::-1]
                tag = "%s, %s first, %s" % (label, list(corners[0]), how)
                App.ActiveDocument.recompute()
                if not _healthy(sk, tag + " before"):
                    continue
                start = [g.copy() for g in sk.Geometry]
                undo = doc.UndoCount
                for corner in corners:
                    step = "%s: corner %s" % (tag, list(corner))
                    dof = sk.DoF
                    before_ends = _ends(sk)
                    before_dims = _dimensions(sk)
                    c = [_curve(sk.Geometry[g]) for g in picks]
                    expect = core.check(c[0], c[1], radius, *core.refs_at(c[0], c[1], corner))
                    count = doc.UndoCount
                    answer = _fillet(sk, how, picks, corner, radius)
                    _print(not answer["is_error"], "%s: done (%s)" % (step, answer["text"][:240]))
                    _print(
                        doc.UndoCount == count + 1,
                        "%s: one undo step (%d -> %d)" % (step, count, doc.UndoCount),
                    )
                    _check_rounded(
                        sk, step, picks, corner, radius, before_ends, dof, before_dims, None, expect
                    )
                    arcs = [
                        i
                        for i, g in enumerate(sk.Geometry)
                        if g.TypeId == ARC and abs(g.Radius - radius) < 1e-12
                    ]
                    _print(
                        arcs and all(_tangent_at_ends(sk, i) for i in arcs),
                        "%s: exactly R%g, tangent at both ends %s" % (step, radius, arcs),
                    )
                while doc.UndoCount > undo:
                    doc.undo()
                sk.solve()
                _print(
                    len(sk.Geometry) == len(start)
                    and all(
                        (a.StartPoint - b.StartPoint).Length < 1e-9
                        and (a.EndPoint - b.EndPoint).Length < 1e-9
                        for a, b in zip(sk.Geometry, start)
                    ),
                    "%s: undone, the shape is as it was" % tag,
                )
    App.closeDocument(App.ActiveDocument.Name)


def main():
    for case in (keep, keep_more, corner, d_shape, twice):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s ran to its end (%s)" % (case.__name__, exc))
            for doc in list(App.listDocuments()):
                try:
                    App.closeDocument(doc)
                except Exception:
                    pass
    print("arc fillet done %d" % _checks["n"], flush=True)
