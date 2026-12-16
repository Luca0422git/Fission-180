# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Chamfer of a line and an arc joined at BOTH ends (a "D"), in real FreeCAD without a
window. Run by Fission180Tests/unit/test_sketch_chamfer_d_freecad.py. Prints "chamfer d OK|BAD
<what>" per check and "chamfer d done <n>" at the end.

ai       Through the AI tools' executor (fission180.ai.headless.call: sketch_modify kind chamfer):
         the corner cut is the one asked for. 2026-12-15: sketch_chamfer_core.line_arc_corner took
         the last joint it found, so a chamfer asked at (-10, 0) cut the corner at (10, 0).
clicks   Through the Chamfer tool's own clicks (sketch_chamfer_tool.SketchChamfer._click on a
         corner point, as a click on the corner in the sketch gives it; then its build, what OK
         runs, in one undo step). 2026-12-16 (found while fixing the sketch Fillet on D shapes):
         only the AI told the tool which corner it meant (corner_hint), so a click on the bottom
         corner of the verifier's D (the line (0,-8) up to (0,8), the arc about (6,0), R10, both
         starting at the bottom) cut the TOP corner, and a click on its second corner dropped the
         first (the tool compared corners by their two curves only). Now: each corner, in either
         order, by clicks or by the curves clicked next to it, each chamfer type: the right
         corner cut, the distances (or the angle) exactly as asked, nothing redundant, the degrees
         of freedom not more, the D's own Height kept, one undo step; a click on the other corner
         moves the chamfer there, a click on the same corner drops it.
both     Both corners of the D in one AI call, in either order.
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
    print("chamfer d %s %s" % ("OK" if ok else "BAD", what), flush=True)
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


def _ends(sk):
    out = set()
    for i, g in enumerate(sk.Geometry):
        if g.TypeId not in (LINE, ARC) or sk.getConstruction(i):
            continue
        for p in (g.StartPoint, g.EndPoint):
            out.add((round(p.x, 5) + 0.0, round(p.y, 5) + 0.0))
    return out


def _d_shape(sk, reverse_line):
    """Line (-10, 0)-(10, 0) (or reversed) and the upper half circle r 10 round the origin,
    joined at both ends."""
    sk.deleteAllGeometry()
    a, b = (V(10, 0, 0), V(-10, 0, 0)) if reverse_line else (V(-10, 0, 0), V(10, 0, 0))
    line = sk.addGeometry(Part.LineSegment(a, b), False)
    arc = sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0, math.pi), False
    )
    # the arc starts at (10, 0) and ends at (-10, 0)
    line_at = {(10.0, 0.0): 1 if reverse_line else 2, (-10.0, 0.0): 2 if reverse_line else 1}
    sk.addConstraint(Sketcher.Constraint("Coincident", line, line_at[(10.0, 0.0)], arc, 1))
    sk.addConstraint(Sketcher.Constraint("Coincident", line, line_at[(-10.0, 0.0)], arc, 2))
    App.ActiveDocument.recompute()
    return sk


def ai():
    answer = _call("new_design", {"name": "ChamferD"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    # (an AI must name every body and sketch it makes before it goes on: fission180/ai/naming.py)
    for obj in App.ActiveDocument.Objects:
        if obj.TypeId == "PartDesign::Body":
            _call("rename", {"target": obj.Name, "name": "D plate"})
    answer = _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    _print(not answer["is_error"], "create_sketch (%s)" % answer["text"][:100])
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    _call("rename", {"target": sk.Name, "name": "D shape sketch"})
    for reverse_line in (False, True):
        for corner, other in (((-10.0, 0.0), (10.0, 0.0)), ((10.0, 0.0), (-10.0, 0.0))):
            tag = "line %s, chamfer at %s" % (
                "(10,0)->(-10,0)" if reverse_line else "(-10,0)->(10,0)",
                corner,
            )
            _d_shape(sk, reverse_line)
            answer = _call(
                "sketch_modify",
                {"sketch": sk.Name, "kind": "chamfer", "points": [list(corner)], "distance": 2},
            )
            _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:160]))
            App.ActiveDocument.recompute()
            ends = _ends(sk)
            _print(corner not in ends, "%s: that corner is cut (ends %s)" % (tag, sorted(ends)))
            _print(
                other in ends, "%s: the other corner stays sharp (ends %s)" % (tag, sorted(ends))
            )
            code = sk.solve()
            _print(
                code == 0 and not _flagged(sk),
                "%s: solves, nothing flagged %s" % (tag, _flagged(sk)),
            )
    App.closeDocument(App.ActiveDocument.Name)


# == clicks: the Chamfer tool's own clicks on the verifier's D ==================================
BOTTOM, TOP = (0.0, -8.0), (0.0, 8.0)
VALUES = {
    # kind: (values, what the line's distance / the arc's chord / the angle must be)
    "equal": ({"distance": 2.0}, (2.0, 2.0, None)),
    "two_distances": ({"distance": 2.0, "distance2": 3.0}, (2.0, 3.0, None)),
    "distance_angle": ({"distance": 2.0, "angle": math.radians(50.0)}, (2.0, None, 50.0)),
}


def _verifier_d(sk, down=False):
    """The verifier's D (2026-12-16): the line (0,-8) up to (0,8) (`down`: drawn (0,8) down to
    (0,-8)), the arc about (6,0), R10, from (0,-8) anticlockwise round to (0,8). Drawn up, the
    line and the arc start together and end together. Fixed (0 degrees of freedom); its own
    Height (16, named) names both corners. Returns (line, arc)."""
    sk.deleteAllGeometry()
    for path, _expr in list(sk.ExpressionEngine):
        sk.setExpression(path, None)
    a, b = (V(0, 8, 0), V(0, -8, 0)) if down else (V(0, -8, 0), V(0, 8, 0))
    line = sk.addGeometry(Part.LineSegment(a, b), False)
    circle = Part.Circle(V(6, 0, 0), V(0, 0, 1), 10.0)
    arc = sk.addGeometry(
        Part.ArcOfCircle(circle, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi), False
    )
    bottom, top = (2, 1) if down else (1, 2)
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, bottom),
            Sketcher.Constraint("Coincident", arc, 2, line, top),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, 6.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
        ]
    )
    index = sk.addConstraint(Sketcher.Constraint("DistanceY", line, -16.0 if down else 16.0))
    sk.renameConstraint(index, "Height")
    App.ActiveDocument.recompute()
    sk.solve()
    return line, arc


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


def _tool(sk):
    """The Chamfer tool on `sk` as OK runs it, without a window (no view, no panel)."""
    from fission180 import sketch_chamfer_tool as tools
    from fission180 import value_limits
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
    return tool


def _click_corner(tool, line, point):
    """A click on the corner point `point` (x, y): the sketch point there (an end of the line)."""
    from fission180 import sketch_draw

    g = tool.sketch.Geometry[line]
    pos = 1 if math.hypot(g.StartPoint.x - point[0], g.StartPoint.y - point[1]) < 1e-9 else 2
    try:
        tool._click(sketch_draw.Snap((float(point[0]), float(point[1])), key=(line, pos)))
    except Exception as exc:  # (no corner there: a click on a curve needs the view)
        _print(False, "the click on %s took no corner (%s)" % (point, exc))


def _picked_at(tool):
    """Where the tool's picked corner is, or None."""
    if not tool.picks:
        return None
    data = tool._corner()
    p = data["point"] if isinstance(data, dict) else data[0]
    return (round(p[0], 6) + 0.0, round(p[1], 6) + 0.0)


def _make(tool, kind, values):
    """OK: the tool's values set as typed, its build in one undo step "Chamfer" (as
    DrawTool.make). Returns an error text or None."""
    from fission180 import sketch_chamfer_tool as tools

    last = tools.SketchChamfer.kind
    tools.SketchChamfer.kind = kind
    sk = tool.sketch
    doc = sk.Document
    try:
        for name, value in values.items():
            tool.set_value(name, value, typed=True)
        now = tool._compute()
        if not now.get("ok"):
            return now.get("error") or "the chamfer does not fit"
        tool._making = now
        doc.openTransaction("Chamfer")
        try:
            tools.SketchChamfer.build(tool, False)
            sk.solve()
            doc.recompute()
        except Exception as exc:
            doc.abortTransaction()
            return "%s: %s" % (type(exc).__name__, exc)
        doc.commitTransaction()
        return None
    finally:
        tools.SketchChamfer.kind = last


def _chamfer_at(sk, line, arc, corner):
    """(P1 on the D's line, P2 on its arc) of the chamfer line cut at `corner`, or None."""
    lg, ag = sk.Geometry[line], sk.Geometry[arc]
    found = []
    for i, g in enumerate(sk.Geometry):
        if i in (line, arc) or g.TypeId != LINE or sk.getConstruction(i):
            continue
        for p, q in ((g.StartPoint, g.EndPoint), (g.EndPoint, g.StartPoint)):
            on_line = min((p - lg.StartPoint).Length, (p - lg.EndPoint).Length) < 1e-9
            on_arc = min((q - ag.StartPoint).Length, (q - ag.EndPoint).Length) < 1e-9
            near = math.hypot(p.x - corner[0], p.y - corner[1]) < 6
            if on_line and on_arc and near:
                found.append((p, q))
    return found[0] if len(found) == 1 else None


def _measure(sk, line, arc, corner, want, tag):
    """The chamfer cut at `corner`: its end on the line `want[0]` from the corner, its end on
    the arc `want[1]` (straight) from it, or at `want[2]` degrees to the line; exactly."""
    found = _chamfer_at(sk, line, arc, corner)
    if not _print(
        found is not None, "%s: one chamfer line from the D's line to its arc there" % tag
    ):
        return
    p1, p2 = found
    c = V(corner[0], corner[1], 0)
    d_line, d_arc = (p1 - c).Length, (p2 - c).Length
    a, b = c - p1, p2 - p1
    angle = math.degrees(math.acos(max(-1.0, min(1.0, a.dot(b) / (a.Length * b.Length)))))
    ok = abs(d_line - want[0]) <= EXACT
    ok = ok and (want[1] is None or abs(d_arc - want[1]) <= EXACT)
    ok = ok and (want[2] is None or abs(angle - want[2]) <= 1e-7)
    _print(
        ok,
        "%s: exactly as asked %s: %.12g along the line, %.12g to the arc, %.10g degrees"
        % (tag, want, d_line, d_arc, angle),
    )
    points = [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == POINT and sk.getConstruction(i) and (V(g.X, g.Y, 0) - c).Length < 1e-9
    ]
    dims = sorted(
        round(k.Value, 12)
        for k in sk.Constraints
        if k.Type == "Distance" and points and k.First == points[0]
    )
    expect = sorted(round(x, 12) for x in want[:2] if x is not None)
    _print(
        len(points) == 1 and dims == expect,
        "%s: the old corner a construction point, the distances %s dimensions from it %s"
        % (tag, expect, dims),
    )


def _healthy(sk, dof, tag):
    code = sk.solve()
    _print(code == 0 and not _flagged(sk), "%s: solves, nothing flagged %s" % (tag, _flagged(sk)))
    _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
    height = [c for c in sk.Constraints if c.Name == "Height"]
    measured = None
    if len(height) == 1:
        c = height[0]
        if c.Second == -2000:  # (the line's own, as drawn: nothing was cut)
            g = sk.Geometry[c.First]
            measured = (g.EndPoint - g.StartPoint).y
        else:
            measured = (
                sk.getPoint(c.Second, int(c.SecondPos)) - sk.getPoint(c.First, int(c.FirstPos))
            ).y
    _print(
        measured is not None and abs(abs(measured) - 16.0) < EXACT and height[0].Driving,
        "%s: the D's Height kept, driving, measuring 16 (%s)" % (tag, measured),
    )


def _cut(sk, tag, corners, sharp):
    ends = _ends(sk)
    _print(
        all(c not in ends for c in corners) and all(c in ends for c in sharp),
        "%s: cut at %s, still sharp at %s (ends %s)" % (tag, corners, sharp, sorted(ends)),
    )


def clicks():
    """The Chamfer tool's clicks on the verifier's D (and the same D with its line drawn down)."""
    from fission180 import sketch_chamfer_tool as tools

    answer = _call("new_design", {"name": "ChamferDClicks"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    answer = _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    doc = App.ActiveDocument
    doc.UndoMode = 1

    for down in (False, True):
        shape = "the D drawn %s" % ("down" if down else "up (the verifier's)")

        # -- which corner a click picks; the other corner moves it; the same one drops it
        line, arc = _verifier_d(sk, down)
        tool = _tool(sk)
        _click_corner(tool, line, BOTTOM)
        _print(
            _picked_at(tool) == BOTTOM,
            "%s: a click on the bottom corner picks it (%s)" % (shape, _picked_at(tool)),
        )
        try:  # (what the hover shows: red, a click drops it; or lit, a click moves it there)
            same = (
                tool._same_corner([line, arc], [None, None], BOTTOM),
                tool._same_corner([line, arc], [None, None], TOP),
            )
        except TypeError as exc:  # (until 2026-12-16 it compared the two curves only)
            same = exc
        _print(
            same == (True, False),
            "%s: the bottom corner is the picked one, the top one is not (a click there moves it) %s"
            % (shape, same),
        )
        _click_corner(tool, line, TOP)
        _print(
            _picked_at(tool) == TOP,
            "%s: then a click on the top corner moves the chamfer there, not dropped (%s)"
            % (shape, _picked_at(tool)),
        )
        _click_corner(tool, line, TOP)
        _print(not tool.picks, "%s: the top corner again: dropped (%s)" % (shape, tool.picks))
        _click_corner(tool, line, TOP)
        _click_corner(tool, line, BOTTOM)
        _print(
            _picked_at(tool) == BOTTOM,
            "%s: top, then bottom: the bottom one (%s)" % (shape, _picked_at(tool)),
        )
        tool = _tool(sk)
        tool.use_selection([(line, 2 if not down else 1)])  # (the top end selected before)
        _print(
            _picked_at(tool) == TOP,
            "%s: the top corner point selected before: the top one (%s)"
            % (shape, _picked_at(tool)),
        )
        # the two curves clicked next to the bottom corner (on the parts that stay)
        tool = _tool(sk)
        tool._set_corner([line, arc], [(0.0, -5.0), (2.0, -9.8)])
        _print(
            _picked_at(tool) == BOTTOM,
            "%s: its two curves clicked by the bottom corner: that one (%s)"
            % (shape, _picked_at(tool)),
        )

        # -- each corner, then the other, one Chamfer each, every type
        for kind, (values, want) in VALUES.items():
            for first, second in ((BOTTOM, TOP), (TOP, BOTTOM)):
                tag = "%s, %s, %s then %s" % (shape, kind, first, second)
                line, arc = _verifier_d(sk, down)
                dof = sk.DoF
                start = [g.copy() for g in sk.Geometry]
                undo = doc.UndoCount
                for step, corner in enumerate((first, second)):
                    where = "%s: corner %s" % (tag, corner)
                    tool = _tool(sk)
                    _click_corner(tool, line, corner)
                    _print(
                        _picked_at(tool) == corner,
                        "%s: picked there (%s)" % (where, _picked_at(tool)),
                    )
                    count = doc.UndoCount
                    error = _make(tool, kind, values)
                    _print(error is None, "%s: made (%s)" % (where, error))
                    _print(
                        doc.UndoCount == count + 1,
                        "%s: one undo step (%d -> %d)" % (where, count, doc.UndoCount),
                    )
                    _cut(sk, where, [first, second][: step + 1], [second] if step == 0 else [])
                    _measure(sk, line, arc, corner, want, where)
                    _healthy(sk, dof, where)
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
                    "%s: undone, the D is as it was" % tag,
                )

        # -- bottom clicked, then top, in one Chamfer: the top one is cut
        for clicked, cut in (((BOTTOM, TOP), TOP), ((TOP, BOTTOM), BOTTOM)):
            tag = "%s, %s then %s clicked, OK" % (shape, clicked[0], clicked[1])
            line, arc = _verifier_d(sk, down)
            dof = sk.DoF
            tool = _tool(sk)
            for corner in clicked:
                _click_corner(tool, line, corner)
            error = _make(tool, "equal", {"distance": 2.0})
            _print(error is None, "%s: made (%s)" % (tag, error))
            _cut(sk, tag, [cut], [c for c in (TOP, BOTTOM) if c != cut])
            _measure(sk, line, arc, cut, (2.0, 2.0, None), tag)
            _healthy(sk, dof, tag)
    tools.SketchChamfer.kind = "equal"
    App.closeDocument(doc.Name)


def both():
    """Both corners of the verifier's D in one AI call, in either order."""
    answer = _call("new_design", {"name": "ChamferDBoth"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    doc = App.ActiveDocument
    doc.UndoMode = 1
    for down in (False, True):
        for order in ((BOTTOM, TOP), (TOP, BOTTOM)):
            tag = "one AI call, the D drawn %s, %s then %s" % (
                "down" if down else "up",
                order[0],
                order[1],
            )
            line, arc = _verifier_d(sk, down)
            dof = sk.DoF
            count = doc.UndoCount
            answer = _call(
                "sketch_modify",
                {
                    "sketch": sk.Name,
                    "kind": "chamfer",
                    "points": [list(p) for p in order],
                    "distance": 2,
                },
            )
            _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:200]))
            _print(
                doc.UndoCount == count + 1,
                "%s: one undo step (%d -> %d)" % (tag, count, doc.UndoCount),
            )
            doc.recompute()
            _cut(sk, tag, [TOP, BOTTOM], [])
            for corner in order:
                _measure(sk, line, arc, corner, (2.0, 2.0, None), "%s, corner %s" % (tag, corner))
            _healthy(sk, dof, tag)
    App.closeDocument(doc.Name)


def main():
    for case in (ai, clicks, both):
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
    print("chamfer d done %d" % _count[0], flush=True)
