# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trim on curves lying along each other, and the constraints a trim leaves: run in real
FreeCAD without a window (Fission180Tests/unit/test_trim_twins_freecad.py runs it).

Luca, 2026-12-15: curves 0 and 4 were identical lines (a twin pair) with a centerline across
them. Trim of the piece past the centerline cut curve 0 but tied its new end to curve 4 (a
redundant constraint: "Redundant constraints: (101)"), deleted and re-added curve 0's
Horizontal, and left curve 4 whole, so the trim looked like it did nothing; DOF 21 -> 23.

Each case builds a sketch, trims one piece with sketch_modify_tools.trim_piece (what a click of
Trim runs) and checks: no redundant, conflicting, broken or partly redundant constraint; the
degrees of freedom; the clicked piece gone from every curve there; the new ends tied to the
curve that really crosses there; the constraints that stay are the same ones, in the same
order (none deleted and added again). Prints "trim twins OK|BAD <what>" per check and
"trim twins done <n>".
"""

import FreeCAD as App
import Part
import Sketcher

from fission180 import sketch_modify_tools as mt

V = App.Vector
EXACT = mt.EXACT
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("trim twins %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _new():
    doc = App.newDocument("TrimTwins")
    return doc, doc.addObject("Sketcher::SketchObject", "Sketch")


def _line(sk, a, b, construction=False):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), construction)


def _rectangle(sk, corners):
    """Fission 180's rectangle: 4 lines from corner to corner, joined, level and upright."""
    first = sk.GeometryCount
    for k in range(4):
        _line(sk, corners[k], corners[(k + 1) % 4])
    sk.addConstraint(
        [Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % 4, 1) for k in range(4)]
        + [
            Sketcher.Constraint("Horizontal", first),
            Sketcher.Constraint("Horizontal", first + 2),
            Sketcher.Constraint("Vertical", first + 1),
            Sketcher.Constraint("Vertical", first + 3),
        ]
    )
    return first


def _centerline(sk, x, y0, y1):
    """A construction line upright at x (from the origin)."""
    c = _line(sk, (x, y0), (x, y1), True)
    sk.addConstraint(
        [
            Sketcher.Constraint("Vertical", c),
            Sketcher.Constraint("DistanceX", -1, 1, c, 1, float(x)),
            Sketcher.Constraint("DistanceY", -1, 1, c, 1, float(y0)),
            Sketcher.Constraint("DistanceY", c, float(y1 - y0)),
        ]
    )
    return c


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
    _print(
        code == 0 and not bad, "%s: the sketch solves with no flagged constraint %s" % (tag, bad)
    )


def _specs(sk):
    return [
        (c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos), c.Name)
        for c in sk.Constraints
    ]


def _kept_in_place(before, after, tag, must=()):
    """The constraints that are in the sketch before and after the trim are in the same order,
    and every one added by the trim comes after them all (nothing deleted and added again).
    `must`: constraints (specs) that have to be among the kept ones."""
    common_after = [c for c in after if c in before]
    common_before = [c for c in before if c in after]
    _print(common_after == common_before, "%s: the constraints kept are in their order" % tag)
    new = [k for k, c in enumerate(after) if c not in before]
    last_kept = max([k for k, c in enumerate(after) if c in before] or [-1])
    _print(
        all(k > last_kept for k in new),
        "%s: the trim only added constraints after the kept ones %s"
        % (tag, [after[k] for k in new]),
    )
    for spec in must:
        _print(
            spec in common_after,
            "%s: %s kept as it was (not deleted and added again)" % (tag, spec),
        )


def _lines_at(sk, point, construction=None):
    """The lines that pass over `point` ((x, y)), strictly between their ends."""
    out = []
    p = V(point[0], point[1], 0)
    for i, g in enumerate(sk.Geometry):
        if g.TypeId != "Part::GeomLineSegment":
            continue
        if construction is not None and sk.getConstruction(i) != construction:
            continue
        d = g.EndPoint - g.StartPoint
        t = (p - g.StartPoint).dot(d) / d.Length
        if EXACT < t < d.Length - EXACT and (g.value(g.parameter(p)) - p).Length < EXACT:
            out.append(i)
    return out


def _tied(sk, geo, pos, kind, other):
    for c in sk.Constraints:
        if c.Type != kind:
            continue
        if kind == "PointOnObject" and (c.First, int(c.FirstPos), c.Second) == (geo, pos, other):
            return True
        if (
            kind == "Coincident"
            and other in (c.First, c.Second)
            and (geo, pos) in ((c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos)))
        ):
            return True
    return False


def _end_at(sk, geo, x):
    """The end of line `geo` at x, as (geo, pos), or None."""
    g = sk.Geometry[geo]
    for pos, p in ((1, g.StartPoint), (2, g.EndPoint)):
        if abs(p.x - x) < EXACT:
            return pos
    return None


def _trim(sk, geo, point, tag):
    doc = sk.Document
    doc.openTransaction("Trim")
    try:
        mt.trim_piece(sk, geo, point)
    except mt.TrimRefused as exc:
        doc.abortTransaction()
        _print(False, "%s: trim refused (%s)" % (tag, exc))
        return False
    doc.commitTransaction()
    return True


def case_report():
    """Luca's report: curve 0 (a rectangle's bottom, Horizontal) and curve 4 are identical
    lines (50,0)-(100,0), 4 drawn the other way, 0's start Coincident with 4's end; a
    centerline across at x = 75. Trim the piece between x = 75 and 100."""
    tag = "A (the report: a twin pair, a centerline across)"
    doc, sk = _new()
    _rectangle(sk, [(50, 0), (100, 0), (100, 50), (50, 50)])  # 0 bottom ... 3 left
    twin = _line(sk, (100, 0), (50, 0))  # 4, on curve 0
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", twin),
            Sketcher.Constraint("Coincident", 0, 1, twin, 2),
            Sketcher.Constraint("DistanceX", 0, 50.0),
            Sketcher.Constraint("DistanceY", 1, 50.0),
            Sketcher.Constraint("DistanceX", -1, 1, 0, 1, 50.0),
            Sketcher.Constraint("DistanceY", -1, 1, 0, 1, 0.0),
        ]
    )
    centre = _centerline(sk, 75.0, -20.0, 70.0)
    _healthy(sk, tag + " before")
    dof = sk.DoF
    before = _specs(sk)
    others = mt.snapshot(sk, skip={0, twin})
    if _trim(sk, 0, (90.0, 0.0), tag):
        _healthy(sk, tag)
        # before: 4's free start (1); after: 4's start on the centerline (-1), the rectangle's
        # right side free at the bottom where the piece held it (+1). With the bug: 23 from 21
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        _print(mt.moved_curves(sk, others) == 0, "%s: no other curve moved" % tag)
        _print(
            not _lines_at(sk, (90.0, 0.0)),
            "%s: the clicked piece is gone (from both lines) %s"
            % (tag, _lines_at(sk, (90.0, 0.0))),
        )
        _print(
            _lines_at(sk, (60.0, 0.0)) == [0, twin], "%s: both lines are left from 50 to 75" % tag
        )
        for geo in (0, twin):
            pos = _end_at(sk, geo, 75.0)
            _print(
                pos is not None and _tied(sk, geo, pos, "PointOnObject", centre),
                "%s: curve %d's new end is on the centerline" % (tag, geo),
            )
        _print(
            not any(
                {c.First, c.Second} == {0, twin} and c.Type != "Coincident" for c in sk.Constraints
            ),
            "%s: neither line's new end is tied to the other line" % tag,
        )
        _kept_in_place(before, _specs(sk), tag, must=[("Horizontal", 0, 0, -2000, 0, "")])
    App.closeDocument(doc.Name)


def case_rectangles():
    """Two rectangles on one edge (a rectangle drawn on another's bottom: its top is a twin of
    that bottom, joined at one corner). Trim the edge piece between the centerline and the
    other corner: it goes from both lines."""
    tag = "B (two rectangles on one edge)"
    doc, sk = _new()
    _rectangle(sk, [(50, 0), (100, 0), (100, 50), (50, 50)])  # 0..3
    _rectangle(sk, [(100, 0), (50, 0), (50, -30), (100, -30)])  # 4..7, 4 on 0
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", 0, 1, 4, 2),
            Sketcher.Constraint("DistanceX", 0, 50.0),
            Sketcher.Constraint("DistanceX", 6, 50.0),
            Sketcher.Constraint("DistanceX", -1, 1, 0, 1, 50.0),
            Sketcher.Constraint("DistanceY", -1, 1, 0, 1, 0.0),
        ]
    )
    centre = _centerline(sk, 75.0, -40.0, 60.0)
    _healthy(sk, tag + " before")
    dof = sk.DoF
    before = _specs(sk)
    if _trim(sk, 4, (90.0, 0.0), tag):
        _healthy(sk, tag)
        # each rectangle's right side was held at the bottom by its own piece: free to slide
        # up and down now (+1 each, as Fusion frees the corner next to a trimmed piece)
        _print(
            sk.DoF <= dof + 2,
            "%s: degrees of freedom %d -> %d (the two corners)" % (tag, dof, sk.DoF),
        )
        _print(
            not _lines_at(sk, (90.0, 0.0)), "%s: the clicked piece is gone from both lines" % tag
        )
        for geo in (0, 4):
            pos = _end_at(sk, geo, 75.0)
            _print(
                pos is not None and _tied(sk, geo, pos, "PointOnObject", centre),
                "%s: curve %d's new end is on the centerline" % (tag, geo),
            )
        _kept_in_place(
            before,
            _specs(sk),
            tag,
            must=[("Horizontal", 0, 0, -2000, 0, ""), ("Horizontal", 4, 0, -2000, 0, "")],
        )
    App.closeDocument(doc.Name)


def case_free_ends():
    """A twin pair whose right ends are free; a line across at x = 60. Trimmed at x = 80, each
    line ends on the line across: two degrees of freedom fewer."""
    tag = "C (a twin pair with free ends)"
    doc, sk = _new()
    a = _line(sk, (0, 10), (100, 10))
    b = _line(sk, (0, 10), (100, 10))
    across = _line(sk, (60, -10), (60, 30))
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", a),
            Sketcher.Constraint("Horizontal", b),
            Sketcher.Constraint("Coincident", a, 1, b, 1),
            Sketcher.Constraint("DistanceX", -1, 1, a, 1, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, a, 1, 10.0),
            Sketcher.Constraint("Vertical", across),
            Sketcher.Constraint("DistanceX", -1, 1, across, 1, 60.0),
            Sketcher.Constraint("DistanceY", -1, 1, across, 1, -10.0),
            Sketcher.Constraint("DistanceY", across, 40.0),
        ]
    )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    if _trim(sk, b, (80.0, 10.0), tag):
        _healthy(sk, tag)
        _print(sk.DoF == dof - 2, "%s: degrees of freedom %d -> %d (2 fewer)" % (tag, dof, sk.DoF))
        _print(
            not _lines_at(sk, (80.0, 10.0)), "%s: the clicked piece is gone from both lines" % tag
        )
        for geo in (a, b):
            pos = _end_at(sk, geo, 60.0)
            _print(
                pos is not None and _tied(sk, geo, pos, "PointOnObject", across),
                "%s: curve %d ends on the line across" % (tag, geo),
            )
    App.closeDocument(doc.Name)


def case_construction_along():
    """A construction line along a drawn edge is no twin: Trim of the drawn line leaves it,
    and the drawn line's new end is tied to the line across, not to it."""
    tag = "D (a construction line along the edge)"
    doc, sk = _new()
    edge = _line(sk, (0, 0), (100, 0))
    guide = _line(sk, (0, 0), (100, 0), True)
    across = _line(sk, (40, -10), (40, 10))
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", edge),
            Sketcher.Constraint("Coincident", edge, 1, -1, 1),
            Sketcher.Constraint("Horizontal", guide),
            Sketcher.Constraint("Coincident", guide, 1, -1, 1),
            Sketcher.Constraint("DistanceX", guide, 100.0),
            Sketcher.Constraint("Vertical", across),
            Sketcher.Constraint("DistanceX", -1, 1, across, 1, 40.0),
            Sketcher.Constraint("DistanceY", -1, 1, across, 1, -10.0),
            Sketcher.Constraint("DistanceY", across, 20.0),
        ]
    )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    if _trim(sk, edge, (70.0, 0.0), tag):
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        _print(_lines_at(sk, (70.0, 0.0)) == [guide], "%s: the construction line stays whole" % tag)
        pos = _end_at(sk, edge, 40.0)
        _print(
            pos is not None and _tied(sk, edge, pos, "PointOnObject", across),
            "%s: the drawn line ends on the line across" % tag,
        )
        _print(
            not any(
                guide in (c.First, c.Second)
                and edge in (c.First, c.Second)
                and c.Type != "Coincident"
                for c in sk.Constraints
            ),
            "%s: ... not on the construction line" % tag,
        )
    App.closeDocument(doc.Name)


def case_plain():
    """No twin: a level line from the origin with lines across at x = 30 and 70. The end
    piece, then the middle piece."""
    tag = "E (a plain line)"
    doc, sk = _new()
    line = _line(sk, (0, 0), (100, 0))
    a = _line(sk, (30, -10), (30, 10))
    b = _line(sk, (70, -10), (70, 10))
    sk.addConstraint(
        [Sketcher.Constraint("Horizontal", line), Sketcher.Constraint("Coincident", line, 1, -1, 1)]
    )
    for k, x in ((a, 30.0), (b, 70.0)):
        sk.addConstraint(
            [
                Sketcher.Constraint("Vertical", k),
                Sketcher.Constraint("DistanceX", -1, 1, k, 1, x),
                Sketcher.Constraint("DistanceY", -1, 1, k, 1, -10.0),
                Sketcher.Constraint("DistanceY", k, 20.0),
            ]
        )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    before = _specs(sk)
    if _trim(sk, line, (90.0, 0.0), tag + " end piece"):
        _healthy(sk, tag + " end piece")
        _print(
            sk.DoF == dof - 1,
            "%s end piece: degrees of freedom %d -> %d (the free end is held now)"
            % (tag, dof, sk.DoF),
        )
        g = sk.Geometry[line]
        _print(abs(g.EndPoint.x - 70.0) < EXACT, "%s end piece: the line ends at x = 70" % tag)
        _print(_tied(sk, line, 2, "PointOnObject", b), "%s end piece: on the line across" % tag)
        _kept_in_place(
            before, _specs(sk), tag + " end piece", must=[("Horizontal", line, 0, -2000, 0, "")]
        )
        dof = sk.DoF
        if _trim(sk, line, (50.0, 0.0), tag + " middle piece"):
            _healthy(sk, tag + " middle piece")
            _print(
                sk.DoF <= dof, "%s middle piece: degrees of freedom %d -> %d" % (tag, dof, sk.DoF)
            )
            pieces = sorted(
                (
                    round(min(g.StartPoint.x, g.EndPoint.x), 9),
                    round(max(g.StartPoint.x, g.EndPoint.x), 9),
                )
                for i, g in enumerate(sk.Geometry)
                if g.TypeId == "Part::GeomLineSegment"
                and abs(g.StartPoint.y) < EXACT
                and abs(g.EndPoint.y) < EXACT
            )
            _print(pieces == [(0.0, 30.0)], "%s middle piece: 0-30 is left %s" % (tag, pieces))
    App.closeDocument(doc.Name)


def case_dimension_follows():
    """A line's length dimension, named and following a parameter, the line's far end on a
    corner. The piece past a line across goes: the dimension measures to the corner now and
    still follows the parameter."""
    tag = "F (a dimension that follows a parameter)"
    doc, sk = _new()
    line = _line(sk, (0, 0), (100, 0))
    side = _line(sk, (100, 0), (100, 50))
    across = _line(sk, (60, -10), (60, 10))
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", line),
            Sketcher.Constraint("Coincident", line, 1, -1, 1),
            Sketcher.Constraint("Coincident", line, 2, side, 1),
            Sketcher.Constraint("Vertical", side),
            Sketcher.Constraint("Vertical", across),
            Sketcher.Constraint("DistanceX", -1, 1, across, 1, 60.0),
            Sketcher.Constraint("DistanceY", -1, 1, across, 1, -10.0),
            Sketcher.Constraint("DistanceY", across, 20.0),
        ]
    )
    h = sk.addConstraint(Sketcher.Constraint("DistanceY", side, 50.0))
    sk.renameConstraint(h, "height")
    w = sk.addConstraint(Sketcher.Constraint("DistanceX", line, 100.0))
    sk.renameConstraint(w, "width")
    sk.setExpression(".Constraints.width", "Constraints.height * 2")
    doc.recompute()
    _healthy(sk, tag + " before")
    dof = sk.DoF
    if _trim(sk, line, (80.0, 0.0), tag):
        doc.recompute()
        _healthy(sk, tag)
        # the side's bottom, which the piece held, can slide up and down now (+1, as in Fusion)
        _print(
            sk.DoF <= dof + 1, "%s: degrees of freedom %d -> %d (the corner)" % (tag, dof, sk.DoF)
        )
        try:
            k = sk.getIndexByName("width")
        except Exception:
            k = -1
        expressions = {p.lstrip("."): e.lstrip(".") for p, e in sk.ExpressionEngine}
        ok = k >= 0 and abs(float(sk.Constraints[k].Value) - 100.0) < EXACT
        _print(ok, '%s: the dimension "width" is still there, 100 mm' % tag)
        _print(
            expressions.get("Constraints.width") == "Constraints.height * 2",
            "%s: ... and still follows Constraints.height * 2 %s" % (tag, expressions),
        )
        if k >= 0:
            c = sk.Constraints[k]
            _print(
                {(c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos))}
                == {(line, 1), (side, 1)},
                "%s: ... from the line's start to the corner" % tag,
            )
        _print(abs(sk.Geometry[side].StartPoint.x - 100.0) < EXACT, "%s: the corner stays" % tag)
    App.closeDocument(doc.Name)


def case_arc_twins():
    """Two identical arcs (a twin pair: the second one's ends free), a line across at the
    top. Trim the right piece: it goes from both."""
    tag = "G (a twin pair of arcs)"
    doc, sk = _new()
    import math

    arcs = []
    for _k in range(2):
        arcs.append(
            sk.addGeometry(
                Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20.0), 0.0, math.pi), False
            )
        )
    across = _line(sk, (0, 10), (0, 30))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arcs[0], 3, -1, 1),
            Sketcher.Constraint("Coincident", arcs[1], 3, -1, 1),
            Sketcher.Constraint("Radius", arcs[0], 20.0),
            Sketcher.Constraint("Equal", arcs[0], arcs[1]),
            Sketcher.Constraint("PointOnObject", arcs[0], 1, -1),
            Sketcher.Constraint("PointOnObject", arcs[0], 2, -1),
            Sketcher.Constraint("Vertical", across),
            Sketcher.Constraint("PointOnObject", across, 1, -2),
            Sketcher.Constraint("DistanceY", -1, 1, across, 1, 10.0),
            Sketcher.Constraint("DistanceY", across, 20.0),
        ]
    )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    p = (20.0 * math.cos(math.pi / 4), 20.0 * math.sin(math.pi / 4))
    if _trim(sk, arcs[1], p, tag):
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        left = [g for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
        ok = len(left) == 2 and all(
            abs(g.FirstParameter - math.pi / 2) < 1e-9 and abs(g.LastParameter - math.pi) < 1e-9
            for g in left
        )
        _print(
            ok,
            "%s: both arcs run from the top to the left now %s"
            % (tag, [(g.FirstParameter, g.LastParameter) for g in left]),
        )
        for geo in arcs:
            _print(
                _tied(sk, geo, 1, "PointOnObject", across),
                "%s: arc %d starts on the line across" % (tag, geo),
            )
    App.closeDocument(doc.Name)


def case_arc_across_zero():
    """An arc from -60 to 60 degrees (its angles run across 0), a level line through its
    middle. Trim the upper piece: the arc is cut back to the line, its lower half and its
    radius stay."""
    import math

    tag = "I (an arc across angle 0)"
    doc, sk = _new()
    circle = Part.Circle(V(0, 0, 0), V(0, 0, 1), 20.0)
    arc = sk.addGeometry(Part.ArcOfCircle(circle, -math.pi / 3, math.pi / 3), False)
    level = _line(sk, (0, 0), (30, 0))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 3, -1, 1),
            Sketcher.Constraint("Radius", arc, 20.0),
            Sketcher.Constraint("Coincident", level, 1, -1, 1),
            Sketcher.Constraint("Horizontal", level),
            Sketcher.Constraint("DistanceX", level, 30.0),
        ]
    )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    start = sk.Geometry[arc].StartPoint
    p = (20.0 * math.cos(math.pi / 6), 20.0 * math.sin(math.pi / 6))
    if _trim(sk, arc, p, tag):
        _healthy(sk, tag)
        _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
        g = sk.Geometry[arc]
        _print(
            g.TypeId == "Part::GeomArcOfCircle"
            and (g.StartPoint - start).Length < EXACT
            and (g.EndPoint - V(20, 0, 0)).Length < EXACT
            and abs(g.Radius - 20.0) < EXACT,
            "%s: the arc runs from -60 degrees to the line %s %s" % (tag, g.StartPoint, g.EndPoint),
        )
        _print(_tied(sk, arc, 2, "PointOnObject", level), "%s: its new end is on the line" % tag)
    App.closeDocument(doc.Name)


def case_partly_redundant_join():
    """The line across ends where the cut is and is fixed there: a Coincident with its end
    would say the level line's height twice (partly redundant). The new end goes on the line
    across instead (a tie the solver accepts)."""
    tag = "H (a tie that would be partly redundant)"
    doc, sk = _new()
    line = _line(sk, (0, 0), (100, 0))
    stub = _line(sk, (60, -20), (60, 0))
    sk.addConstraint(
        [
            Sketcher.Constraint("Horizontal", line),
            Sketcher.Constraint("Coincident", line, 1, -1, 1),
            Sketcher.Constraint("Vertical", stub),
            Sketcher.Constraint("DistanceX", -1, 1, stub, 1, 60.0),
            Sketcher.Constraint("DistanceY", -1, 1, stub, 1, -20.0),
            Sketcher.Constraint("DistanceY", stub, 20.0),
        ]
    )
    _healthy(sk, tag + " before")
    dof = sk.DoF
    if _trim(sk, line, (80.0, 0.0), tag):
        _healthy(sk, tag)
        _print(sk.DoF == dof - 1, "%s: degrees of freedom %d -> %d" % (tag, dof, sk.DoF))
        g = sk.Geometry[line]
        _print(abs(g.EndPoint.x - 60.0) < EXACT, "%s: the line ends at the stub" % tag)
        _print(
            _tied(sk, line, 2, "PointOnObject", stub) or _tied(sk, line, 2, "Coincident", stub),
            "%s: ... tied to it" % tag,
        )
    App.closeDocument(doc.Name)


# -- a twin held on the edge stays on it (0.1.0-beta.4.4.2's check) ----------------------------
# A 100 x 50 rectangle, fully dimensioned, a twin of its bottom, a line upright at x = 30. Trim at
# (15, 0) cut both lines, but the twin was then held only by its new end on the line across: it
# could swing off the edge (DOF 2 -> 4; the same trim without the twin 2 -> 3).
def _edge_sketch(variant, twin=True):
    """The rectangle (0 bottom, 1 right, 2 top, 3 left; its bottom-left corner on the origin,
    100 wide, 50 high), a line upright at x = 30 dimensioned from the origin (and one at
    x = 70 for "middle"), and a twin of the bottom (twin False: none):
    corners  drawn corner to corner over the edge, its ends tied to both corners;
    level    Horizontal, its start tied to the first corner (its far end free);
    part     a shorter one (10..60), its start on the bottom, Horizontal;
    middle   as corners. Returns (doc, sketch, twin index or None, [lines across])."""
    doc, sk = _new()
    _rectangle(sk, [(0, 0), (100, 0), (100, 50), (0, 50)])
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", 0, 1, -1, 1),
            Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 100.0),
            Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 50.0),
        ]
    )
    tw = None
    if twin:
        if variant in ("corners", "middle"):
            tw = _line(sk, (0, 0), (100, 0))
            sk.addConstraint(
                [
                    Sketcher.Constraint("Coincident", tw, 1, 0, 1),
                    Sketcher.Constraint("Coincident", tw, 2, 0, 2),
                ]
            )
        elif variant == "level":
            tw = _line(sk, (0, 0), (100, 0))
            sk.addConstraint(
                [
                    Sketcher.Constraint("Horizontal", tw),
                    Sketcher.Constraint("Coincident", 0, 1, tw, 1),
                ]
            )
        else:
            tw = _line(sk, (10, 0), (60, 0))
            sk.addConstraint(
                [
                    Sketcher.Constraint("PointOnObject", tw, 1, 0),
                    Sketcher.Constraint("Horizontal", tw),
                ]
            )
    across = []
    for x in (30.0, 70.0) if variant == "middle" else (30.0,):
        k = _line(sk, (x, -10), (x, 60))
        sk.addConstraint(
            [Sketcher.Constraint("Vertical", k), Sketcher.Constraint("DistanceX", -1, 1, k, 1, x)]
        )
        across.append(k)
    doc.recompute()
    sk.solve()
    return doc, sk, tw, across


def _at_id(sk, gid):
    """The index of the curve with geometry id `gid` now (a curve cut back keeps its id)."""
    for i in range(sk.GeometryCount):
        if mt._geometry_id(sk, i) == gid:
            return i
    return None


def _on_line_of(sk, geo, other, tol=1e-6):
    """Both ends of line `geo` lie on the (endless) line of `other`."""
    g, o = sk.Geometry[geo], sk.Geometry[other]
    d = o.EndPoint - o.StartPoint
    for p in (g.StartPoint, g.EndPoint):
        w = p - o.StartPoint
        if abs(d.x * w.y - d.y * w.x) / d.Length > tol:
            return False
    return True


def _tied_together(sk, a, b):
    """The constraints between curves a and b other than Coincident ends (ties of one onto
    the other)."""
    return [
        (c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos))
        for c in sk.Constraints
        if {c.First, c.Second} == {a, b} and c.Type != "Coincident"
    ]


def _edge_trim(variant, how, click):
    """One trim of _edge_sketch(variant) at `click`: how = "main" (a click of Trim on the
    rectangle's bottom), "twin" (a click on the twin) or "ai" (the AI's sketch_trim)."""
    tag = "J (%s twin, %s)" % (variant, {"main": "click on the edge", "twin": "click on the twin",
                                         "ai": "the AI's sketch_trim"}[how])
    # the same trim without the twin: what the trim does to the degrees of freedom
    doc0, sk0, _none, _a = _edge_sketch(variant, twin=False)
    dof0 = sk0.DoF
    _trim(sk0, 0, click, tag + " (without the twin)")
    sk0.solve()
    gained = sk0.DoF - dof0
    App.closeDocument(doc0.Name)
    doc, sk, tw, across = _edge_sketch(variant)
    _healthy(sk, tag + " before")
    dof = sk.DoF
    main_id, twin_id = mt._geometry_id(sk, 0), mt._geometry_id(sk, tw)
    if how == "ai":
        from fission180.ai import headless

        answer = headless.call("sketch_trim", {"sketch": sk.Name, "points": [list(click)]})
        _print(
            not answer.get("is_error"),
            "%s: the AI's trim is done %s" % (tag, answer.get("text", "")[:200]),
        )
        ok = not answer.get("is_error")
    else:
        ok = _trim(sk, 0 if how == "main" else tw, click, tag)
    if not ok:
        App.closeDocument(doc.Name)
        return
    _healthy(sk, tag)
    sk.solve()
    if variant == "part":
        # its free start slid along the edge; on the line across now it cannot
        _print(
            sk.DoF - dof <= gained,
            "%s: degrees of freedom %d -> %d, no more than the same trim without the twin "
            "gives (+%d)" % (tag, dof, sk.DoF, gained),
        )
    else:
        _print(
            sk.DoF - dof == gained,
            "%s: degrees of freedom %d -> %d, as the same trim without the twin (%+d; it gave "
            "4 from 2 with the bug)" % (tag, dof, sk.DoF, gained),
        )
    _print(not _lines_at(sk, click), "%s: the clicked piece is gone from both lines" % tag)
    main, twin = _at_id(sk, main_id), _at_id(sk, twin_id)
    if main is None or twin is None:
        _print(False, "%s: both lines are still there (%s, %s)" % (tag, main, twin))
        App.closeDocument(doc.Name)
        return
    pos = _end_at(sk, main, 30.0)
    _print(
        pos is not None and _tied(sk, main, pos, "PointOnObject", across[0]),
        "%s: the edge's new end is on the line across" % tag,
    )
    _print(
        not any(c[1] == main and c[2] in (1, 2) for c in _tied_together(sk, main, twin)),
        "%s: ... and not tied to the twin %s" % (tag, _tied_together(sk, main, twin)),
    )
    # the bug: the twin swung off the edge when its new end was dragged up the line across
    end = _end_at(sk, twin, 30.0)
    if end is None:
        _print(False, "%s: the twin ends at the line across" % tag)
    else:
        sk.moveGeometry(twin, end, V(30.0, 8.0, 0), False)
        sk.solve()
        _print(
            _on_line_of(sk, twin, main),
            "%s: the twin stays on the edge when its new end is dragged (twin %s-%s, edge %s-%s)"
            % (
                tag,
                sk.Geometry[twin].StartPoint,
                sk.Geometry[twin].EndPoint,
                sk.Geometry[main].StartPoint,
                sk.Geometry[main].EndPoint,
            ),
        )
        _healthy(sk, tag + " after the drag")
    App.closeDocument(doc.Name)


def case_twin_kept_on_edge():
    """0.1.0-beta.4.4.2's check: after a trim, a twin that was held on the edge it lies along
    is still held on it, through a click on either line and the AI, with each kind of twin;
    a middle piece too (each line then leaves two pieces)."""
    for variant in ("corners", "level", "part"):
        for how in ("main", "twin", "ai"):
            _edge_trim(variant, how, (15.0, 0.0))
    _edge_trim("middle", "main", (50.0, 0.0))


def main():
    for case in (
        case_report,
        case_rectangles,
        case_free_ends,
        case_construction_along,
        case_plain,
        case_dimension_follows,
        case_arc_twins,
        case_partly_redundant_join,
        case_arc_across_zero,
        case_twin_kept_on_edge,
    ):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("trim twins done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
