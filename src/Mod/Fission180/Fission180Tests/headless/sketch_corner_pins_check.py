# SPDX-License-Identifier: LGPL-2.1-or-later
"""A corner tied to another point or curve keeps that tie through the sketch Fillet and Chamfer,
in real FreeCAD without a window: through the AI tools' executor (fission180.ai.headless.call:
sketch_modify) and through each tool's own build (what OK runs; the Chamfer's corner picked by
its own click handler). Run by Fission180Tests/unit/test_sketch_corner_pins_freecad.py. Prints
"corner pins OK|BAD <what>" per check and "corner pins done <n>" at the end.

Found while fixing the sketch Fillet on D shapes (2026-12-16): FreeCAD's fillet of a line and an
arc (SketchObject::fillet: delConstraintOnPoint) deletes everything on the corner it cuts, and
Fission 180 only moved the distance dimensions to the old corner point (from_corner). A D pinned
at its corner (Coincident with the origin) came loose after a fillet or a chamfer there: 2 more
degrees of freedom, the D could be dragged off the origin. Fusion keeps such references on the
virtual corner. Now every tie of the corner (Coincident with another point, PointOnObject on
another curve, a point-to-point Horizontal / Vertical, Symmetric) is kept on the old corner point
(a construction point on both curves), as FreeCAD's fillet of two lines keeps them on its own
corner point. Two lines joined only through the origin (both ends Coincident with it) got that tie
twice on FreeCAD's corner point (redundant: the AI refused the fillet): once now. And an Angle
named by an end of a line (the Distance and angle chamfer's) is kept when that end is cut (it was
deleted: one more degree of freedom), for two lines and for a line and an arc.

Each shape, each corner asked for, fillet and chamfer, AI and tool: made; the sketch solves with
nothing flagged; the degrees of freedom exactly as before; one construction point at the old
corner, on both curves, carrying the tie; dragged (where the shape can move), the corner stays on
the origin / the line / level with the point, and the curves still run through it; one undo step,
undone: the shape as it was.
"""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
LINE, ARC, POINT = "Part::GeomLineSegment", "Part::GeomArcOfCircle", "Part::GeomPoint"
EXACT = 1e-9
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("corner pins %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _call(tool, args):
    from fission180.ai import headless

    return headless.call(tool, args)


def _flagged(sk):
    out = {}
    for name in (
        "ConflictingConstraints",
        "RedundantConstraints",
        "MalformedConstraints",
        "PartiallyRedundantConstraints",
    ):
        found = list(getattr(sk, name, []) or [])
        if found:
            out[name] = found
    return out


def _clear(sk):
    sk.deleteAllGeometry()
    for path, _expr in list(sk.ExpressionEngine):
        sk.setExpression(path, None)
    sk.solve()


def _line(sk, a, b, construction=False):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), construction)


def _arc_from(sk, centre, radius, start, end):
    """The arc about `centre` from the point `start` anticlockwise round to `end`."""
    a = math.atan2(start[1] - centre[1], start[0] - centre[0])
    b = math.atan2(end[1] - centre[1], end[0] - centre[0])
    while b <= a:
        b += 2 * math.pi
    circle = Part.Circle(V(centre[0], centre[1], 0), V(0, 0, 1), radius)
    return sk.addGeometry(Part.ArcOfCircle(circle, a, b), False)


def _guide(sk):
    """A construction line through the origin, (-10,-5) to (10,5), blocked (it stays put)."""
    g = _line(sk, (-10, -5), (10, 5), True)
    sk.addConstraint(Sketcher.Constraint("Block", g))
    return g


def _fixed_point(sk, p):
    q = sk.addGeometry(Part.Point(V(p[0], p[1], 0)), True)
    sk.addConstraint(Sketcher.Constraint("Block", q))
    return q


# == the shapes =================================================================================
# Each returns {"picks": [curve, curve] (the tool's order), "corner": (x, y), "tie": (type, the
# point or curve the corner is tied to), "drag": (curve, pos, (dx, dy)) or None, "holds":
# function(sketch, corner point) -> (ok, what) after a drag}.
def _rectangle(sk, through_origin=False, sized=False):
    """A rectangle (0,0)-(20,10), level and upright, its corner (0,0) Coincident with the origin
    (through_origin: the left side's end and the bottom's start each Coincident with the origin,
    not with each other); sized: its width and height dimensioned (0 degrees of freedom), else
    it can be dragged bigger."""
    b, r = _line(sk, (0, 0), (20, 0)), _line(sk, (20, 0), (20, 10))
    t, left = _line(sk, (20, 10), (0, 10)), _line(sk, (0, 10), (0, 0))
    cons = [
        Sketcher.Constraint("Coincident", b, 2, r, 1),
        Sketcher.Constraint("Coincident", r, 2, t, 1),
        Sketcher.Constraint("Coincident", t, 2, left, 1),
        Sketcher.Constraint("Horizontal", b),
        Sketcher.Constraint("Horizontal", t),
        Sketcher.Constraint("Vertical", r),
        Sketcher.Constraint("Vertical", left),
        Sketcher.Constraint("Coincident", b, 1, -1, 1),
    ]
    cons.append(
        Sketcher.Constraint("Coincident", left, 2, -1, 1)
        if through_origin
        else Sketcher.Constraint("Coincident", left, 2, b, 1)
    )
    if sized:
        cons += [
            Sketcher.Constraint("DistanceX", b, 20.0),
            Sketcher.Constraint("DistanceY", r, 10.0),
        ]
    sk.addConstraint(cons)
    return {
        "picks": [b, left],
        "corner": (0.0, 0.0),
        "tie": ("Coincident", -1),
        "drag": None if sized else (r, 2, (6.0, 3.0)),
        "holds": _at_origin,
    }


def _at_origin(sk, point):
    g = sk.Geometry[point]
    return math.hypot(g.X, g.Y) <= EXACT, "the corner point at (%.3g, %.3g)" % (g.X, g.Y)


def _rect_on_line(sk):
    """A 20 x 10 rectangle whose corner (0,0) is on another line (PointOnObject on a blocked
    construction line through the origin): it can slide along that line."""
    guide = _guide(sk)
    b, r = _line(sk, (0, 0), (20, 0)), _line(sk, (20, 0), (20, 10))
    t, left = _line(sk, (20, 10), (0, 10)), _line(sk, (0, 10), (0, 0))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", b, 2, r, 1),
            Sketcher.Constraint("Coincident", r, 2, t, 1),
            Sketcher.Constraint("Coincident", t, 2, left, 1),
            Sketcher.Constraint("Coincident", left, 2, b, 1),
            Sketcher.Constraint("Horizontal", b),
            Sketcher.Constraint("Horizontal", t),
            Sketcher.Constraint("Vertical", r),
            Sketcher.Constraint("Vertical", left),
            Sketcher.Constraint("DistanceX", b, 20.0),
            Sketcher.Constraint("DistanceY", r, 10.0),
            Sketcher.Constraint("PointOnObject", b, 1, guide),
        ]
    )
    return {
        "picks": [b, left],
        "corner": (0.0, 0.0),
        "tie": ("PointOnObject", guide),
        "drag": (r, 2, (4.0, 1.0)),
        "holds": lambda s, p: _on_guide(s, p, guide),
    }


def _on_guide(sk, point, guide):
    g, line = sk.Geometry[point], sk.Geometry[guide]
    d = line.EndPoint - line.StartPoint
    q = V(g.X, g.Y, 0) - line.StartPoint
    off = abs(d.x * q.y - d.y * q.x) / d.Length
    return off <= EXACT, "the corner point (%.4g, %.4g), %.3g mm off the line" % (g.X, g.Y, off)


def _dee(sk, at, top=False):
    """The verifier's D moved so that its bottom corner (top: its top corner) is at `at`: the
    line up from the bottom corner, the arc (R10, its centre 6 to the right of the line's
    middle) from the bottom corner anticlockwise round to the top: the two start together at the
    bottom and end together at the top. Upright, R10. Returns (line, arc, bottom, top)."""
    x0, y0 = at
    if top:
        y0 -= 16.0
    bottom, upper = (x0, y0), (x0, y0 + 16.0)
    line = _line(sk, bottom, upper)
    arc = _arc_from(sk, (x0 + 6.0, y0 + 8.0), 10.0, bottom, upper)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
        ]
    )
    return line, arc, bottom, upper


def _dee_origin(sk, top=False):
    """The D with its bottom corner (where the line and the arc start; top: its top corner,
    where they end, which FreeCAD's fillet finds only when one start is moved off the joint:
    sketch_fillet_tool.part_starts) Coincident with the origin. It can still grow round it."""
    line, arc, _b, _t = _dee(sk, (0.0, 0.0), top)
    sk.addConstraint(Sketcher.Constraint("Coincident", line, 2 if top else 1, -1, 1))
    return {
        "picks": [line, arc],
        "corner": (0.0, 0.0),
        "tie": ("Coincident", -1),
        # (its other corner pulled away: the D grows round the pinned one; an arc dragged by
        # its centre moves whole, which the pin does not allow)
        "drag": (line, 1, (0.0, -2.0)) if top else (line, 2, (0.0, 2.0)),
        "holds": _at_origin,
    }


def _dee_through_origin(sk):
    """The D's bottom ends each Coincident with the origin (not with each other)."""
    line, arc, _b, _t = _dee(sk, (0.0, 0.0))
    for i in range(len(sk.Constraints) - 1, -1, -1):
        c = sk.Constraints[i]
        if c.Type == "Coincident" and c.First == arc and int(c.FirstPos) == 1:
            sk.delConstraint(i)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", line, 1, -1, 1),
            Sketcher.Constraint("Coincident", arc, 1, -1, 1),
        ]
    )
    return {
        "picks": [line, arc],
        "corner": (0.0, 0.0),
        "tie": ("Coincident", -1),
        "drag": (line, 2, (0.0, 2.0)),
        "holds": _at_origin,
    }


def _dee_on_line(sk):
    """The D's bottom corner on another line (PointOnObject on a blocked construction line
    through the origin), its height 16: it can slide along that line."""
    guide = _guide(sk)
    line, arc, _b, _t = _dee(sk, (0.0, 0.0))
    sk.addConstraint(
        [
            Sketcher.Constraint("PointOnObject", line, 1, guide),
            Sketcher.Constraint("DistanceY", line, 16.0),
        ]
    )
    return {
        "picks": [line, arc],
        "corner": (0.0, 0.0),
        "tie": ("PointOnObject", guide),
        "drag": (arc, 3, (3.0, 1.0)),
        "holds": lambda s, p: _on_guide(s, p, guide),
    }


def _dee_level(sk):
    """The D's top corner level with a blocked point (-20, 0) (a point-to-point Horizontal)."""
    mark = _fixed_point(sk, (-20.0, 0.0))
    line, arc, _b, _t = _dee(sk, (0.0, 0.0), top=True)
    sk.addConstraint(Sketcher.Constraint("Horizontal", mark, 1, line, 2))

    def level(s, p):
        g = s.Geometry[p]
        return abs(g.Y) <= EXACT, "the corner point at y = %.3g" % g.Y

    return {
        "picks": [line, arc],
        "corner": (0.0, 0.0),
        "tie": ("Horizontal", mark),
        "drag": (arc, 3, (2.0, -3.0)),
        "holds": level,
    }


def _dee_mirrored(sk):
    """The D's bottom corner and a free point mirrored about a blocked point (5, 0)
    (Symmetric): the point follows the corner."""
    centre = _fixed_point(sk, (5.0, 0.0))
    other = sk.addGeometry(Part.Point(V(10.0, 0.0, 0)), True)
    line, arc, _b, _t = _dee(sk, (0.0, 0.0))
    sk.addConstraint(
        [
            Sketcher.Constraint("Symmetric", line, 1, other, 1, centre, 1),
            Sketcher.Constraint("DistanceY", line, 16.0),
            Sketcher.Constraint("DistanceX", -1, 1, line, 1, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, line, 1, 0.0),
        ]
    )

    def mirrored(s, p):
        g, o = s.Geometry[p], s.Geometry[other]
        off = math.hypot(g.X + o.X - 10.0, g.Y + o.Y)
        return off <= EXACT, "the corner point (%.4g, %.4g) and its mirror (%.4g, %.4g)" % (
            g.X,
            g.Y,
            o.X,
            o.Y,
        )

    return {
        "picks": [line, arc],
        "corner": (0.0, 0.0),
        "tie": ("Symmetric", other),
        "drag": None,
        "holds": mirrored,
    }


SHAPES = (
    (
        "a rectangle pinned to the origin at its corner, sized",
        lambda sk: _rectangle(sk, sized=True),
    ),
    ("a rectangle pinned to the origin at its corner", lambda sk: _rectangle(sk)),
    (
        "a rectangle joined at the origin only through it",
        lambda sk: _rectangle(sk, through_origin=True),
    ),
    ("a rectangle with its corner on another line", _rect_on_line),
    ("a D pinned to the origin at its bottom corner", _dee_origin),
    ("a D pinned to the origin at its top corner", lambda sk: _dee_origin(sk, top=True)),
    ("a D joined at the origin only through it", _dee_through_origin),
    ("a D with its corner on another line", _dee_on_line),
    ("a D with its top corner level with a point", _dee_level),
    ("a D with its corner mirrored about a point", _dee_mirrored),
)


# == making it ==================================================================================
class _Boxes:
    """The value boxes by the pointer, as a tool made without a window has them."""

    def __init__(self):
        self.fields = []
        self.typing = None

    def set_fields(self, fields):
        self.fields = list(fields)

    def field(self, name):
        return None

    def refresh(self):
        pass


def _transaction(sk, title, work):
    """`work()` in one undo step `title` (as a tool's OK). Returns an error text or None."""
    doc = sk.Document
    doc.openTransaction(title)
    try:
        work()
        sk.solve()
        doc.recompute()
    except Exception as exc:
        doc.abortTransaction()
        return "%s: %s" % (type(exc).__name__, exc)
    doc.commitTransaction()
    return None


def _fillet_tool(sk, picks, corner, radius):
    from fission180 import sketch_fillet_tool as tools
    from fission180.ai.actions import sketch_actions

    refs = tools.corner_refs(sk, picks, [corner])
    tool = sketch_actions._tool(
        tools.SketchFillet, sk, corners=[(list(picks), refs)], _make_radius=float(radius)
    )
    return _transaction(sk, "Fillet", lambda: tools.SketchFillet.build(tool, False))


def _chamfer_tool(sk, corner, distance):
    """The Chamfer tool: a click on the corner point (its own click handler), the distance
    typed, OK (its build)."""
    from fission180 import sketch_chamfer_tool as tools
    from fission180 import sketch_draw, value_limits
    from fission180.ai.actions import sketch_actions

    tool = sketch_actions._tool(
        tools.SketchChamfer,
        sk,
        keeps=[],
        corner_hint=None,
        pending=None,
        values={"distance": None, "distance2": None, "angle": None},
        typed={},
        chosen=set(),
        hover=None,
        now={},
        limits=value_limits.Limiter(),
        _grab=None,
        _hover_key=None,
        _making=None,
        panel=None,
        arrows=None,
        made={},
    )
    tool.boxes = _Boxes()
    key = None
    for i, g in enumerate(sk.Geometry):
        if g.TypeId in (LINE, ARC) and not sk.getConstruction(i):
            for pos, p in ((1, g.StartPoint), (2, g.EndPoint)):
                if key is None and math.hypot(p.x - corner[0], p.y - corner[1]) < 1e-9:
                    key = (i, pos)
    tool._click(sketch_draw.Snap((float(corner[0]), float(corner[1])), key=key))
    if not tool.picks:
        return "the click picked no corner"
    last = tools.SketchChamfer.kind
    tools.SketchChamfer.kind = "equal"
    try:
        tool.set_value("distance", distance, typed=True)
        now = tool._compute()
        if not now.get("ok"):
            return now.get("error") or "the chamfer does not fit"
        tool._making = now
        return _transaction(sk, "Chamfer", lambda: tools.SketchChamfer.build(tool, False))
    finally:
        tools.SketchChamfer.kind = last


def _make(sk, kind, how, picks, corner, size):
    if how == "ai":
        args = {"sketch": sk.Name, "kind": kind, "points": [list(corner)]}
        args["radius" if kind == "fillet" else "distance"] = size
        answer = _call("sketch_modify", args)
        return answer["text"][:200] if answer["is_error"] else None
    if kind == "fillet":
        return _fillet_tool(sk, picks, corner, size)
    return _chamfer_tool(sk, corner, size)


# == the checks =================================================================================
def _corner_points(sk, corner):
    return [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == POINT
        and sk.getConstruction(i)
        and math.hypot(g.X - corner[0], g.Y - corner[1]) < 1e-7
    ]


def _ties(sk, point, tie):
    """The constraints of type tie[0] between `point` and tie[1]."""
    kind, other = tie
    out = []
    for c in sk.Constraints:
        refs = [c.First, c.Second] + ([c.Third] if kind == "Symmetric" else [])
        if c.Type == kind and point in refs and other in refs:
            out.append(c)
    return out


def _on_curve(sk, point, geo):
    """How far the point is from the line or the arc's circle `geo` (mm)."""
    p, g = sk.Geometry[point], sk.Geometry[geo]
    q = V(p.X, p.Y, 0)
    if g.TypeId == LINE:
        d = g.EndPoint - g.StartPoint
        w = q - g.StartPoint
        return abs(d.x * w.y - d.y * w.x) / d.Length
    return abs((q - g.Center).Length - g.Radius)


def _check(sk, tag, shape, dof):
    code = sk.solve()
    _print(code == 0 and not _flagged(sk), "%s: solves, nothing flagged %s" % (tag, _flagged(sk)))
    _print(sk.DoF == dof, "%s: degrees of freedom as before %d -> %d" % (tag, dof, sk.DoF))
    points = _corner_points(sk, shape["corner"])
    if not _print(
        len(points) == 1, "%s: one construction point at the old corner %s" % (tag, points)
    ):
        return
    point = points[0]
    on = sorted(c.Second for c in sk.Constraints if c.Type == "PointOnObject" and c.First == point)
    _print(
        all(g in on for g in shape["picks"]),
        "%s: it is on both curves %s (PointOnObject on %s)" % (tag, shape["picks"], on),
    )
    ties = _ties(sk, point, shape["tie"])
    _print(
        len(ties) == 1,
        "%s: it keeps the corner's tie %s, once (%s)"
        % (tag, shape["tie"], [(c.Type, c.First, c.Second, c.Third) for c in ties]),
    )
    ok, what = shape["holds"](sk, point)
    _print(ok, "%s: the tie holds: %s" % (tag, what))
    if shape["drag"] is None:
        return
    geo, pos, (dx, dy) = shape["drag"]
    p = sk.getPoint(geo, pos)
    sk.moveGeometry(geo, pos, V(p.x + dx, p.y + dy, 0))
    sk.solve()
    moved = (sk.getPoint(geo, pos) - p).Length
    ok, what = shape["holds"](sk, point)
    _print(moved > 0.1 and ok, "%s: dragged %.3g mm, the tie still holds: %s" % (tag, moved, what))
    off = max(_on_curve(sk, point, g) for g in shape["picks"])
    _print(
        off <= EXACT,
        "%s: ...and both curves still run through the corner point (%.3g mm)" % (tag, off),
    )


def pins():
    answer = _call("new_design", {"name": "CornerPins"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    doc = App.ActiveDocument
    doc.UndoMode = 1
    for label, make in SHAPES:
        for kind in ("fillet", "chamfer"):
            for how in ("ai", "tool"):
                tag = "%s, %s, %s" % (label, kind, how)
                _clear(sk)
                shape = make(sk)
                doc.recompute()
                code = sk.solve()
                if not _print(
                    code == 0 and not _flagged(sk), "%s: before: solves %s" % (tag, _flagged(sk))
                ):
                    continue
                dof = sk.DoF
                start = [g.copy() for g in sk.Geometry]
                count = doc.UndoCount
                error = _make(sk, kind, how, shape["picks"], shape["corner"], 2.0)
                if not _print(error is None, "%s: made (%s)" % (tag, error)):
                    continue
                _print(
                    doc.UndoCount == count + 1,
                    "%s: one undo step (%d -> %d)" % (tag, count, doc.UndoCount),
                )
                doc.recompute()
                _check(sk, tag, shape, dof)
                while doc.UndoCount > count:
                    doc.undo()
                sk.solve()
                _print(
                    len(sk.Geometry) == len(start)
                    and all(
                        (a.StartPoint - b.StartPoint).Length < 1e-9
                        for a, b in zip(sk.Geometry, start)
                        if a.TypeId != POINT
                    ),
                    "%s: undone, the shape as it was" % tag,
                )
    App.closeDocument(doc.Name)


def used_up():
    """A short line the fillet uses up (the largest radius), its corner on the X axis
    (PointOnObject): the line goes, the old corner point stays on the axis."""
    from fission180 import sketch_fillet_core as core
    from fission180 import sketch_fillet_tool as tools

    answer = _call("new_design", {"name": "CornerPinsUsedUp"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    for how in ("ai", "tool"):
        tag = "a short line used up by the fillet, its corner on the X axis, %s" % how
        _clear(sk)
        line = _line(sk, (36, 0), (40, 0))
        arc = _arc_from(sk, (55, 0), 15.0, (55, 15), (40, 0))
        sk.addConstraint(
            [
                Sketcher.Constraint("Coincident", line, 2, arc, 2),
                Sketcher.Constraint("Horizontal", line),
                Sketcher.Constraint("DistanceX", -1, 1, arc, 3, 55.0),
                Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
                Sketcher.Constraint("Radius", arc, 15.0),
                Sketcher.Constraint("DistanceX", -1, 1, arc, 1, 55.0),
                Sketcher.Constraint("DistanceX", line, 4.0),
                Sketcher.Constraint("PointOnObject", line, 2, -1),
            ]
        )
        App.ActiveDocument.recompute()
        code = sk.solve()
        if not _print(
            code == 0 and not _flagged(sk), "%s: before: solves %s" % (tag, _flagged(sk))
        ):
            continue
        dof = sk.DoF
        c1, c2 = tools.curve_of(sk.Geometry[line]), tools.curve_of(sk.Geometry[arc])
        refs = core.refs_at(c1, c2, (40.0, 0.0))
        big = core.largest_radius(c1, c2, refs[0], refs[1], 2.0)
        _print(
            core.takes_whole(c1, c2, big, *refs) == (True, False),
            "%s: R%.6g takes the line whole" % (tag, big),
        )
        error = _make(sk, "fillet", how, [line, arc], (40.0, 0.0), big)
        if not _print(error is None, "%s: made (%s)" % (tag, error)):
            continue
        code = sk.solve()
        _print(
            code == 0 and not _flagged(sk), "%s: solves, nothing flagged %s" % (tag, _flagged(sk))
        )
        _print(sk.DoF <= dof, "%s: degrees of freedom not more %d -> %d" % (tag, dof, sk.DoF))
        on_axis = [
            i
            for i, g in enumerate(sk.Geometry)
            if g.TypeId == POINT
            and any(
                c.Type == "PointOnObject" and c.First == i and c.Second == -1
                for c in sk.Constraints
            )
        ]
        held = [(sk.Geometry[i].X, sk.Geometry[i].Y) for i in on_axis]
        _print(
            len(on_axis) == 1 and abs(held[0][0] - 40.0) < 1e-7 and abs(held[0][1]) < EXACT,
            "%s: the old corner point (40, 0) is still on the X axis %s" % (tag, held),
        )
        legs = [i for i, g in enumerate(sk.Geometry) if g.TypeId == LINE]
        _print(not legs, "%s: no line left (no construction leg) %s" % (tag, legs))
    App.closeDocument(App.ActiveDocument.Name)


def angles():
    """A Distance and angle chamfer at one end of a line, then the other end cut (a chamfer or a
    fillet): the first chamfer's angle is kept (it was deleted with the other end: one more
    degree of freedom). A rectangle's bottom side, and a D's line."""
    answer = _call("new_design", {"name": "CornerPinsAngles"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    for shape in ("rectangle", "D"):
        for second in ("chamfer", "fillet"):
            for how in ("ai", "tool"):
                tag = (
                    "%s: an angle chamfer at one end of a line, then a %s at its other end, %s"
                    % (
                        shape,
                        second,
                        how,
                    )
                )
                if shape == "rectangle":
                    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 30]}]})
                    sk = [
                        o
                        for o in App.ActiveDocument.Objects
                        if o.TypeId == "Sketcher::SketchObject"
                    ][-1]
                    first, other, picks = (0.0, 0.0), (40.0, 0.0), [0, 1]
                else:
                    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
                    sk = [
                        o
                        for o in App.ActiveDocument.Objects
                        if o.TypeId == "Sketcher::SketchObject"
                    ][-1]
                    _clear(sk)
                    line, arc, _b, _t = _dee(sk, (0.0, 0.0))
                    sk.addConstraint(
                        [
                            Sketcher.Constraint("DistanceY", line, 16.0),
                            Sketcher.Constraint("DistanceX", -1, 1, line, 1, 0.0),
                            Sketcher.Constraint("DistanceY", -1, 1, line, 1, 0.0),
                        ]
                    )
                    first, other, picks = (0.0, 0.0), (0.0, 16.0), [line, arc]
                App.ActiveDocument.recompute()
                sk.solve()
                dof = sk.DoF
                answer = _call(
                    "sketch_modify",
                    {
                        "sketch": sk.Name,
                        "kind": "chamfer",
                        "points": [list(first)],
                        "distance": 3,
                        "angle": 40,
                    },
                )
                _print(
                    not answer["is_error"],
                    "%s: the angle chamfer (%s)" % (tag, answer["text"][:120]),
                )
                sk.solve()
                angle = [c for c in sk.Constraints if c.Type == "Angle"]
                error = _make(sk, second, how, picks, other, 2.0)
                _print(error is None, "%s: the %s made (%s)" % (tag, second, error))
                code = sk.solve()
                _print(
                    code == 0 and not _flagged(sk),
                    "%s: solves, nothing flagged %s" % (tag, _flagged(sk)),
                )
                _print(
                    sk.DoF == dof, "%s: degrees of freedom as before %d -> %d" % (tag, dof, sk.DoF)
                )
                still = [
                    c
                    for c in sk.Constraints
                    if c.Type == "Angle" and angle and abs(c.Value - angle[0].Value) < 1e-12
                ]
                _print(
                    len(angle) == 1
                    and len(still) == 1
                    and abs(math.degrees(still[0].Value) - 40.0) < 1e-9,
                    "%s: the first chamfer's angle (40 degrees) is still there %s"
                    % (tag, [math.degrees(c.Value) for c in still]),
                )
    App.closeDocument(App.ActiveDocument.Name)


def main():
    for case in (pins, used_up, angles):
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
    print("corner pins done %d" % _count[0], flush=True)
