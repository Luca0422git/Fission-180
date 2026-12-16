# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line's own horizontal / vertical dimension through the sketch Fillet and Chamfer (and Trim,
Offset, Extend), in real FreeCAD without a window, through the AI tools' executor (the AI's
sketch_modify fillet / chamfer runs the tools' own build). Run by
Fission180Tests/unit/test_sketch_dimension_flip_freecad.py. Prints "dimension flip OK|BAD
<what>" per check, "dimension flip info <what>" for what is only reported, and "dimension flip
done <n>" at the end.

The bug (a helper testing sketch chamfers, 2026-12-15): a DistanceX / DistanceY said of a line
itself (First = the line, no point: the AI's sketch_dimension on one line made it until now,
scripts and older designs have it) is "the line's end minus its start". FreeCAD's fillet of two lines (SketchObject::
transferFilletConstraints, which Fission's Fillet and Chamfer use) rewrites it as "far end to the
old corner"; when the corner is the line's start that is the other way round, and the solver
turned the shape over to keep the value: the rectangle's right side went to y = -20.

matrix   40 x 20 rectangles (fixed at the origin, 0 degrees of freedom) drawn both ways round,
         a DistanceX on a level side and a DistanceY on an upright side (the line itself;
         values +40 / +20 or -40 / -20 as the line runs), filleted (R3) and chamfered (3) at
         each of the 4 corners, so at the start and at the end of each dimensioned line: the
         outline stays where it was (only the cut corner changes), nothing flagged, degrees of
         freedom not up, the dimensions keep their names, values and formula.
used up  R20 at a corner (the 20 mm side is used up and removed, sketch_used_up), R10 at both
         ends of the 20 mm side, and chamfers that take a whole side (at its start and its end).
arc      a line and an arc: Fission's own chamfer (_build_arc) kept the line's own DistanceX on
         the line it cut short, which pulled the shape out of place; now it and a dimension to
         the corner are measured from the old corner point. FreeCAD's fillet of a line and an
         arc dropped them (only reported until the fix, 2026-12-16: sketch_fillet_tool.
         hold_corner_dimensions; more in sketch_arc_fillet_check.py): now kept, the same way.
trim     Trim's cut back (sketch_modify_tools.cut_back) moves a line's own dimension to the
         point that stays: at the start and at the end of the line, positive and negative.
offset   Offset of the rectangle: the rectangle and its dimensions stay.
extend   Extend never rewrites a constraint: a line's own DistanceX (a reference) follows it.
ai       The AI's sketch_dimension distance_x / distance_y of one line is measured from the
         line's start to its end (as FreeCAD's and Fission's dimension tools make it): even
         FreeCAD's own fillet then keeps the shape.
plain    FreeCAD's own Sketch.fillet with a DistanceY of the line itself (reported only: stock
         FreeCAD turns the shape over there; core patch 28, SketchObject::
         transferFilletConstraints, keeps it in a full build).
"""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
EXACT = 1e-6
LINE = "Part::GeomLineSegment"
ARC = "Part::GeomArcOfCircle"
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("dimension flip %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _info(what):
    print("dimension flip info %s" % what, flush=True)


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


def _line(sk, a, b, construction=False):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), construction)


# the rectangle, both ways round: [corner (0, 0) first]
CCW = [(0, 0), (40, 0), (40, 20), (0, 20)]  # 0 bottom ->, 1 right up, 2 top <-, 3 left down
CW = [(0, 0), (0, 20), (40, 20), (40, 0)]  # 0 left up, 1 top ->, 2 right down, 3 bottom <-


def _rectangle(sk, corners, dims, formula=None):
    """A rectangle fixed at the origin; dims: [(line index, "DistanceX" / "DistanceY", name)],
    each the line's own dimension with its signed value (end minus start). formula: (name,
    expression) bound to one of them. Returns {name: value}."""
    for k in range(4):
        _line(sk, corners[k], corners[(k + 1) % 4])
    cons = [Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)]
    cons.append(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    for k in range(4):
        a, b = corners[k], corners[(k + 1) % 4]
        cons.append(Sketcher.Constraint("Horizontal" if a[1] == b[1] else "Vertical", k))
    sk.addConstraint(cons)
    values = {}
    for geo, kind, name in dims:
        g = sk.Geometry[geo]
        d = g.EndPoint - g.StartPoint
        value = d.x if kind == "DistanceX" else d.y
        index = sk.addConstraint(Sketcher.Constraint(kind, geo, value))
        sk.renameConstraint(index, name)
        values[name] = value
    if formula:
        sk.setExpression(".Constraints.%s" % formula[0], formula[1])
    App.ActiveDocument.recompute()
    sk.solve()
    return values


def _ends(sk):
    """The ends of the sketch's normal (not construction) lines and arcs, rounded."""
    out = []
    for i, g in enumerate(sk.Geometry):
        if g.TypeId not in (LINE, ARC) or sk.getConstruction(i):
            continue
        for p in (g.StartPoint, g.EndPoint):
            out.append((round(p.x, 5) + 0.0, round(p.y, 5) + 0.0))
    return sorted(set(out))


def _expected(corners, cuts, cut_size):
    """The ends of the outline once the corners `cuts` are cut back by `cut_size` along both
    sides (a fillet of a square corner and an equal chamfer touch each side that far out)."""
    out = set()
    n = len(corners)
    for k, c in enumerate(corners):
        if c not in cuts:
            out.add((round(c[0], 5) + 0.0, round(c[1], 5) + 0.0))
            continue
        for other in (corners[(k - 1) % n], corners[(k + 1) % n]):
            dx, dy = other[0] - c[0], other[1] - c[1]
            length = math.hypot(dx, dy)
            p = (c[0] + dx / length * cut_size, c[1] + dy / length * cut_size)
            out.add((round(p[0], 5) + 0.0, round(p[1], 5) + 0.0))
    return sorted(out)


def _dimensions(sk):
    return {c.Name: (c.Type, c.Value) for c in sk.Constraints if c.Name}


def _measured(sk, c):
    """What a DistanceX / DistanceY measures in the sketch as it is (signed)."""
    axis = "x" if c.Type == "DistanceX" else "y"
    if c.Second == -2000 and int(c.FirstPos) == 0:
        g = sk.Geometry[c.First]
        return getattr(g.EndPoint - g.StartPoint, axis)
    a = sk.getPoint(c.First, int(c.FirstPos))
    if c.Second == -2000:
        return getattr(a, axis)
    b = sk.getPoint(c.Second, int(c.SecondPos))
    return getattr(b - a, axis)


def _same_dimensions(sk, tag, before, formula=None):
    after = _dimensions(sk)
    _print(
        all(name in after and after[name][0] == kind for name, (kind, _v) in before.items()),
        "%s: the dimensions are all there %s" % (tag, sorted(after)),
    )
    _print(
        all(abs(after.get(name, ("", 1e9))[1] - v) < EXACT for name, (_k, v) in before.items()),
        "%s: their values unchanged %s -> %s"
        % (tag, {n: round(v, 6) for n, (_k, v) in before.items()},
           {n: round(after[n][1], 6) for n in before if n in after}),
    )
    named = {c.Name: c for c in sk.Constraints if c.Name in before}
    _print(
        all(abs(_measured(sk, c) - c.Value) < EXACT for c in named.values()),
        "%s: each measures what it says %s"
        % (tag, {n: round(_measured(sk, c), 6) for n, c in named.items()}),
    )
    if formula:
        paths = [p.lstrip(".") for p, _e in sk.ExpressionEngine]
        _print(
            "Constraints.%s" % formula[0] in paths,
            "%s: %s still follows its formula %s" % (tag, formula[0], paths),
        )


def _check_cut(sk, tag, corners, cuts, size, before_dims, dof, formula=None):
    _healthy(sk, tag)
    _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
    want, got = _expected(corners, cuts, size), _ends(sk)
    _print(got == want, "%s: the outline stays where it was, only the corner cut %s (want %s)"
           % (tag, got, want))
    _same_dimensions(sk, tag, before_dims, formula)


# == the matrix ==================================================================================
X, Y = "DistanceX", "DistanceY"
VARIANTS = [
    # (name, corners, [(line, kind, dimension name)], formula)
    ("ccw, bottom X +40, right Y +20", CCW, [(0, X, "Width"), (1, Y, "Height")], ("Width", "40 mm")),
    ("ccw, top X -40, left Y -20", CCW, [(2, X, "Width"), (3, Y, "Height")], None),
    ("cw, left Y +20, top X +40", CW, [(0, Y, "Height"), (1, X, "Width")], None),
    ("cw, right Y -20, bottom X -40", CW, [(2, Y, "Height"), (3, X, "Width")], None),
]


def matrix():
    sk = _design("DimensionFlip")
    for name, corners, dims, formula in VARIANTS:
        for op in ("fillet", "chamfer"):
            for corner in corners:
                tag = "%s (%s), %s at %s" % (op, name, op, list(corner))
                _clear(sk)
                _rectangle(sk, corners, dims, formula)
                ok = _healthy(sk, tag + " before") and _print(
                    sk.DoF == 0, "%s before: fixed (%d degrees of freedom)" % (tag, sk.DoF)
                )
                if not ok:
                    continue
                before = _dimensions(sk)
                args = {"sketch": sk.Name, "kind": op, "points": [list(corner)]}
                args["radius" if op == "fillet" else "distance"] = 3
                answer = _call("sketch_modify", args)
                _print(not answer["is_error"], "%s: the call is done (%s)"
                       % (tag, answer["text"][:200]))
                _check_cut(sk, tag, corners, [corner], 3.0, before, 0, formula)
    App.closeDocument(App.ActiveDocument.Name)


# == used-up sides ===============================================================================
def used_up():
    sk = _design("DimensionFlipUsedUp")
    cases = [
        # (tag, corners, dims, op, points, size): the 20 mm side used up from one or both ends
        ("fillet R20 at (40, 0), ccw", CCW, VARIANTS[0][2], "fillet", [(40, 0)], 20),
        ("fillet R20 at (40, 0), cw", CW, VARIANTS[3][2], "fillet", [(40, 0)], 20),
        ("fillet R20 at (0, 20), ccw", CCW, VARIANTS[1][2], "fillet", [(0, 20)], 20),
        ("fillet R10 at both ends of the right side, ccw", CCW, VARIANTS[0][2], "fillet",
         [(40, 0), (40, 20)], 10),
        ("fillet R10 at both ends of the left side, cw", CW, VARIANTS[2][2], "fillet",
         [(0, 0), (0, 20)], 10),
        ("chamfer 20 at (40, 0), ccw", CCW, VARIANTS[0][2], "chamfer", [(40, 0)], 20),
        ("chamfer 20 at (0, 20), ccw", CCW, VARIANTS[1][2], "chamfer", [(0, 20)], 20),
        ("chamfer 20 at (40, 20), ccw", CCW, VARIANTS[0][2], "chamfer", [(40, 20)], 20),
        ("chamfer 20 at (0, 0), cw", CW, VARIANTS[3][2], "chamfer", [(0, 0)], 20),
    ]
    for tag, corners, dims, op, points, size in cases:
        _clear(sk)
        _rectangle(sk, corners, dims)
        if not _healthy(sk, tag + " before"):
            continue
        before = _dimensions(sk)
        args = {"sketch": sk.Name, "kind": op, "points": [list(p) for p in points]}
        args["radius" if op == "fillet" else "distance"] = size
        answer = _call("sketch_modify", args)
        _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
        _check_cut(sk, tag, corners, points, float(size), before, 0)
        legs = [
            i for i, g in enumerate(sk.Geometry)
            if g.TypeId == LINE and sk.getConstruction(i)
        ]
        _print(not legs, "%s: no construction leg left %s" % (tag, legs))
    App.closeDocument(App.ActiveDocument.Name)


# == a line and an arc ===========================================================================
RADIUS = math.sqrt(325.0)
HALF = math.atan2(10.0, 15.0)  # the arc runs from -HALF to HALF about its centre (25, 10)


def _bulged(sk, line_first):
    """A line (0,0)-(40,0) (or (40,0)-(0,0)), an arc from (40,0) up to (40,20) bulging right
    (centre (25,10)), a line on top back to (0,20) and a left side: the corner (40,0) is where
    the bottom line meets the arc (at about 56 degrees). The arc's circle crosses the bottom
    line again at x = 10, away from the line's middle (the AI's fillet takes the crossing
    nearest the curves' middles as the corner). Fixed (0 degrees of freedom) with the
    bottom line's own DistanceX (named Run, +40 or -40); ToCorner: a reference DistanceX from
    the origin to the corner."""
    a, b = ((0, 0), (40, 0)) if line_first else ((40, 0), (0, 0))
    bottom = _line(sk, a, b)
    arc = sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(25, 10, 0), V(0, 0, 1), RADIUS), -HALF, HALF)
    )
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
    w = sk.addConstraint(Sketcher.Constraint("DistanceX", bottom, 40.0 if line_first else -40.0))
    sk.renameConstraint(w, "Run")
    x = sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, bottom, at40, 40.0))
    sk.renameConstraint(x, "ToCorner")
    sk.setDriving(x, False)  # (a reference: W already sets it)
    App.ActiveDocument.recompute()
    sk.solve()
    return bottom, arc


def line_and_arc():
    sk = _design("DimensionFlipArc")
    for line_first in (True, False):
        way = "the line's end" if line_first else "the line's start"
        tag = "chamfer of a line and an arc at %s" % way
        _clear(sk)
        _bulged(sk, line_first)
        _healthy(sk, tag + " before")
        dof = sk.DoF
        before = _dimensions(sk)
        ends = _ends(sk)
        answer = _call(
            "sketch_modify", {"sketch": sk.Name, "kind": "chamfer", "points": [[40, 0]], "distance": 3}
        )
        _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        got = _ends(sk)
        kept = [p for p in ends if p != (40.0, 0.0)]
        _print(all(p in got for p in kept) and (37.0, 0.0) in got,
               "%s: the outline stays, the line now ends at (37, 0) %s" % (tag, got))
        arcs = [g for g in sk.Geometry if g.TypeId == ARC]
        _print(
            len(arcs) == 1 and abs(arcs[0].Radius - RADIUS) < EXACT
            and abs(arcs[0].Center.x - 25) < EXACT and abs(arcs[0].Center.y - 10) < EXACT,
            "%s: the arc stays on its circle %s"
            % (tag, [(round(g.Center.x, 6), round(g.Center.y, 6), round(g.Radius, 6)) for g in arcs]),
        )
        _same_dimensions(sk, tag, before)
        corner = [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomPoint"]
        named = {c.Name: c for c in sk.Constraints if c.Name in before}
        _print(
            len(corner) == 1
            and all(corner[0] in (c.First, c.Second) for c in named.values()),
            "%s: Run and ToCorner are measured from the old corner point" % tag,
        )
        tag = "fillet of a line and an arc at %s" % way
        _clear(sk)
        _bulged(sk, line_first)
        _healthy(sk, tag + " before")
        dof = sk.DoF
        before = _dimensions(sk)
        ends = _ends(sk)
        answer = _call(
            "sketch_modify", {"sketch": sk.Name, "kind": "fillet", "points": [[40, 0]], "radius": 3}
        )
        _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        got = _ends(sk)
        kept = [p for p in ends if p != (40.0, 0.0)]
        _print(all(p in got for p in kept), "%s: nothing else moved %s" % (tag, got))
        # (FreeCAD's fillet of a line and an arc dropped them: reported only until 2026-12-16)
        _same_dimensions(sk, tag, before)
        corner = [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomPoint"]
        named = {c.Name: c for c in sk.Constraints if c.Name in before}
        _print(
            len(corner) == 1
            and all(corner[0] in (c.First, c.Second) for c in named.values()),
            "%s: Run and ToCorner are measured from the old corner point" % tag,
        )
    App.closeDocument(App.ActiveDocument.Name)


# == Trim's cut back, Offset, Extend =================================================================
def trim_offset_extend():
    sk = _design("DimensionFlipTrim")
    # two upright lines cross the bottom side at x = 10 and x = 30; Trim takes the piece clicked
    for corners, dims, click, label in (
        (CCW, VARIANTS[0][2], (5, 0), "the bottom line's start (+40)"),
        (CCW, VARIANTS[0][2], (35, 0), "the bottom line's end (+40)"),
        (CW, VARIANTS[3][2], (5, 0), "the bottom line's end (-40)"),
        (CW, VARIANTS[3][2], (35, 0), "the bottom line's start (-40)"),
    ):
        tag = "trim cut back at %s" % label
        _clear(sk)
        _rectangle(sk, corners, dims)
        cross = []
        for x in (10, 30):
            g = _line(sk, (x, -5), (x, 5))
            sk.addConstraint(
                [
                    Sketcher.Constraint("Vertical", g),
                    Sketcher.Constraint("DistanceX", -1, 1, g, 1, float(x)),
                    Sketcher.Constraint("DistanceY", -1, 1, g, 1, -5.0),
                    Sketcher.Constraint("DistanceY", g, 1, g, 2, 10.0),
                ]
            )
            cross.append(g)
        App.ActiveDocument.recompute()
        _healthy(sk, tag + " before")
        dof = sk.DoF
        before = _dimensions(sk)
        answer = _call("sketch_trim", {"sketch": sk.Name, "points": [list(click)]})
        _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
        _healthy(sk, tag)
        # (the cut corner's tie to the other side goes with the piece: the bottom line's height
        # is then free, as in Fusion; nothing else may come loose)
        _print(sk.DoF <= dof + 1, "%s: degrees of freedom %d -> %d" % (tag, dof, sk.DoF))
        got = _ends(sk)
        cut_to = (10.0, 0.0) if click[0] < 20 else (30.0, 0.0)
        others = [(40.0, 20.0), (0.0, 20.0), (40.0, 0.0) if click[0] < 20 else (0.0, 0.0)]
        _print(
            all(p in got for p in others) and cut_to in got,
            "%s: the outline stays, the bottom line cut back to %s %s" % (tag, list(cut_to), got),
        )
        _print(all(p[1] >= -5 - EXACT for p in got), "%s: nothing turned over %s" % (tag, got))
        _same_dimensions(sk, tag, before)

    tag = "offset of the rectangle (5 out)"
    _clear(sk)
    _rectangle(sk, CCW, VARIANTS[1][2])
    _healthy(sk, tag + " before")
    before = _dimensions(sk)
    answer = _call(
        "sketch_modify", {"sketch": sk.Name, "kind": "offset", "curves": [0, 1, 2, 3], "distance": 5}
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
    _healthy(sk, tag)
    got = _ends(sk)
    _print(all(p in got for p in [(0.0, 0.0), (40.0, 0.0), (40.0, 20.0), (0.0, 20.0)]),
           "%s: the rectangle stays %s" % (tag, got))
    _same_dimensions(sk, tag, before)

    tag = "extend a free line with its own DistanceX (a reference) to a line"
    _clear(sk)
    free = _line(sk, (20, 0), (0, 0))  # runs right to left: its own DistanceX is -20
    wall = _line(sk, (-10, -10), (-10, 10))
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", free),
            Sketcher.Constraint("DistanceX", -1, 1, free, 1, 20.0),
            Sketcher.Constraint("DistanceY", -1, 1, free, 1, 0.0),
            Sketcher.Constraint("Vertical", wall),
            Sketcher.Constraint("DistanceX", -1, 1, wall, 1, -10.0),
            Sketcher.Constraint("DistanceY", -1, 1, wall, 1, -10.0),
            Sketcher.Constraint("DistanceY", wall, 20.0),
        ]
    )
    index = sk.addConstraint(Sketcher.Constraint("DistanceX", free, -20.0))
    sk.renameConstraint(index, "Free")
    sk.setDriving(index, False)  # (a reference: it follows the line as it grows)
    App.ActiveDocument.recompute()
    _healthy(sk, tag + " before")
    answer = _call("sketch_modify", {"sketch": sk.Name, "kind": "extend", "points": [[1, 0]]})
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"][:200]))
    _healthy(sk, tag)
    g = sk.Geometry[free]
    ends = [(round(p.x, 6) + 0.0, round(p.y, 6) + 0.0) for p in (g.StartPoint, g.EndPoint)]
    _print(ends == [(20.0, 0.0), (-10.0, 0.0)], "%s: the line grew to the wall %s" % (tag, ends))
    value = _dimensions(sk).get("Free", ("", None))[1]
    _print(value is not None and abs(value + 30.0) < EXACT,
           "%s: its own DistanceX follows, still negative (-30): %s" % (tag, value))
    App.closeDocument(App.ActiveDocument.Name)


# == FreeCAD's own fillet ==========================================================================
def plain_fillet():
    doc = App.newDocument("DimensionFlipPlain")
    sk = doc.addObject("Sketcher::SketchObject", "Plain")
    _rectangle(sk, CCW, VARIANTS[0][2])
    sk.fillet(0, 2, 3.0, True, True)  # the bottom line's end = the right side's start (40, 0)
    doc.recompute()
    sk.solve()
    _info("FreeCAD's own Sketch.fillet at (40, 0) (the right side's start): outline %s "
          "(stock FreeCAD 1.1.4 turns it over: the right side goes to y = -20; a full build with "
          "core patch 28 keeps it)" % _ends(sk))
    App.closeDocument(doc.Name)


def ai_dimension():
    """The AI's sketch_dimension of one line, horizontal / vertical: from the line's start to
    its end (as FreeCAD's and Fission's dimension tools make it), so even FreeCAD's own fillet
    keeps it the right way round."""
    tag = "the AI's distance_x / distance_y of one line"
    sk = _design("DimensionFlipAI")
    _clear(sk)
    for k in range(4):
        _line(sk, CCW[k], CCW[(k + 1) % 4])
    cons = [Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)]
    cons += [Sketcher.Constraint("Coincident", 0, 1, -1, 1)]
    cons += [Sketcher.Constraint(kind, k) for k, kind in enumerate(("Horizontal", "Vertical") * 2)]
    sk.addConstraint(cons)
    App.ActiveDocument.recompute()
    for kind, curve, want in (("distance_y", 1, 20.0), ("distance_x", 2, -40.0)):
        args = {"sketch": sk.Name, "kind": kind, "items": [{"curve": curve}], "value": want}
        answer = _call("sketch_dimension", args)
        _print(not answer["is_error"], "%s: %s of curve %d is done (%s)"
               % (tag, kind, curve, answer["text"][:160]))
        c = sk.Constraints[-1]
        spec = (c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos), c.Value)
        _print(
            spec[1:5] == (curve, 1, curve, 2) and abs(c.Value - want) < EXACT,
            "%s: %s of curve %d runs from its start to its end, %s" % (tag, kind, curve, spec),
        )
    _healthy(sk, tag)
    _print(sk.DoF == 0, "%s: the rectangle is fixed (%d degrees of freedom)" % (tag, sk.DoF))
    sk.fillet(0, 2, 3.0, True, True)  # FreeCAD's own: (40, 0) is the right side's start
    App.ActiveDocument.recompute()
    _healthy(sk, tag + ", FreeCAD's own fillet at (40, 0)")
    want = _expected(CCW, [(40, 0)], 3.0)
    _print(_ends(sk) == want, "%s, FreeCAD's own fillet at (40, 0): the outline stays %s (want %s)"
           % (tag, _ends(sk), want))
    App.closeDocument(App.ActiveDocument.Name)


def main():
    for case in (matrix, used_up, line_and_arc, trim_offset_extend, ai_dimension, plain_fillet):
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
    print("dimension flip done %d" % _checks["n"], flush=True)
