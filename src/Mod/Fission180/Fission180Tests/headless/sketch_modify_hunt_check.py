# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the sketch MODIFY bug hunt found (2026-12-21), each case the steps that showed it, in
real FreeCAD without a window; run by Fission180Tests/unit/test_sketch_modify_hunt_freecad.py.
The sketches are drawn through the AI tool layer (fission180/ai/headless.py: the SKETCH tab's
own code, as the AI apps call it). Prints "sketch modify hunt BAD <what>" for every failed check
and "sketch modify hunt done <n>" at the end.

1. Trim of the end of a line whose length another dimension's formula uses: the trim dropped
   the length (right: Fusion does too), the formula broke and the sketch went invalid ("Not
   done: sketch_trim left 'Sketch1' invalid: []"; in the window the trim was done and then
   taken back). Trim now refuses it with the reason, as Delete does, and a used dimension
   FreeCAD moves onto what is left keeps its name.
2. Break and Trim of a conic changed its shape (up to 0.9 mm: FreeCAD's solver changes the
   weights of a rational spline's pieces), cut it at one of its two crossings, cut a bit of
   0.0001 mm off where its own guide line touches its end, and left the whole conic's three
   control circles and two guide lines lying there.
3. A curve that ends exactly on another one (a line drawn from side to side) was missed as a
   crossing about every second time: Trim took the whole side, Break found nothing there,
   Extend ran on past it.
4. Trim and Break of a circle did nothing at some angles ("Geom_TrimmedCurve::U1 == U2").
5. Break and Trim of a fit point spline moved it by up to 0.06 mm.
6. Trim of an ellipse arc left a sliver beside the end of the ellipse's own axis.
7. Extend of a side of a polygon or rectangle dragged the whole shape along (by up to 11 mm) or
   was refused over the side's length; a refused Extend left the curves half moved, also after
   Undo.
8. Chamfer with two distances (or a distance and an angle) moved the rest of a shape that is not
   fixed (a pentagon by 1.6 mm).
9. Fillet, Chamfer, Trim, Extend and Break of a polygon's first side left the other sides no
   longer equal (each was tied to that one).
10. Mirror of a sloped slot, an arc slot or an ellipse did not hold the copy (1 to 3 degrees of
   freedom left), and a level slot's ties were partly redundant ("Delete one of them").
11. A spline's or conic's own lines were left behind: Delete left a conic's two guide lines and a
   spline's tangent handles lying there, Move/Copy and Scale did not take them along, and the AI's
   move_copy left all of a spline's fit and control points where they were.
12. Trim of a circle lost its diameter dimension (it stayed on the half that went).
13. A control point spline did not always go where it was put: a few had their control points up to
   0.35 mm off (the first show of a spline's control points moved it).
14. Break of a line that had been offset left a redundant constraint (the sketch went red).
"""

import FreeCAD as App
import Part
import Sketcher

_count = [0]
V = App.Vector


def _print(ok, what):
    _count[0] += 1
    print("sketch modify hunt %s %s" % ("ok" if ok else "BAD", what), flush=True)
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


def _new_design(host, name):
    _call(host, "new_design", {"name": name})
    return _call(host, "create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})


def _close():
    App.closeDocument(App.ActiveDocument.Name)


def _shape(sk):
    """The sketch's curves, rounded: compared before and after a step that must change
    nothing."""
    out = []
    for g in sk.Geometry:
        row = [g.TypeId]
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(g, name, None)
            if p is not None:
                row += [round(p.x, 6), round(p.y, 6)]
        out.append(tuple(row))
    return out, len(sk.Constraints)


# -- 1: Trim and a dimension a formula uses ---------------------------------------------------
def _used_line(sk):
    """A vertical line across the rectangle, 60 long ("tall"), and a circle whose diameter is
    tall / 6."""
    g = sk.addGeometry(Part.LineSegment(V(30, -10, 0), V(30, 50, 0)))
    i = sk.addConstraint(Sketcher.Constraint("DistanceY", g, 1, g, 2, 60.0))
    sk.renameConstraint(i, "tall")
    c = sk.addGeometry(Part.Circle(V(80, 20, 0), V(0, 0, 1), 5))
    j = sk.addConstraint(Sketcher.Constraint("Diameter", c, 10.0))
    sk.renameConstraint(j, "dia")
    sk.setExpression(".Constraints.dia", ".Constraints.tall / 6")
    App.ActiveDocument.recompute()
    return g


def case_trim_used_dimension():
    host = _host()
    _new_design(host, "HuntTrimUsed")
    sk = _sketch()
    _used_line(sk)
    _print("Invalid" not in sk.State, "the sketch with a formula on tall is valid: %s" % sk.State)
    before = _shape(sk)
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[30, 45]]})
    _print(
        r["is_error"] and "tall is used by" in r["text"],
        "Trim of the line's end (its length tall is used by a formula) is refused with the "
        "reason: %s" % r["text"][:300],
    )
    sk = _sketch()
    _print(_shape(sk) == before, "nothing changed")
    _print("Invalid" not in sk.State, "the sketch is valid: %s" % sk.State)
    # the middle piece: FreeCAD keeps the length on the two pieces left (60 from end to end),
    # the formula still names it
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[30, 20]]})
    _print(not r["is_error"], "Trim of the line's middle piece is done: %s" % r["text"][:300])
    sk = _sketch()
    names = {c.Name: c.Value for c in sk.Constraints if c.Name}
    _print(
        names.get("tall") == 60.0 and abs(names.get("dia", 0) - 10.0) < 1e-9,
        "tall (60) and dia (tall / 6) are still there: %s" % names,
    )
    _print("Invalid" not in sk.State, "the sketch is valid: %s" % sk.State)
    _print(_flagged(sk) == [[], [], []], "nothing flagged: %s" % _flagged(sk))
    _close()


# -- 2: Break and Trim of a conic -------------------------------------------------------------
def _worst(sk, whole, parts):
    """How far the curves `parts` of the sketch are from curve `whole` (mm)."""
    edge = whole.toShape()
    out = 0.0
    for i in parts:
        g = sk.Geometry[i]
        for k in range(21):
            p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * k / 20.0)
            out = max(out, edge.distToShape(Part.Vertex(p))[0])
    return out


def _splines(sk):
    return [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomBSplineCurve"]


def _loose_helpers(sk):
    """Construction circles and lines that belong to no curve."""
    helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    return [i for i in range(len(sk.Geometry)) if sk.getConstruction(i) and i not in helpers]


def _conic_design(host, name):
    _call(host, "new_design", {"name": name})
    _call(host, "create_sketch", {"plane": "XY", "dimensions": "none",
                                  "geometry": [{"line": [-10, 5, 50, 5]}]})
    r = _call(
        host,
        "sketch_draw",
        {"sketch": "Sketch1", "kind": "conic", "points": [[0, 0], [40, 0], [20, 30]], "rho": 0.4},
    )
    _print(not r["is_error"], "a conic across a line is drawn: %s" % r["text"][:200])
    sk = _sketch()
    return sk.Geometry[_splines(sk)[0]].copy()


def case_conic_break_and_trim():
    for name, tool, args, count in (
        ("Break of the middle", "sketch_modify", {"kind": "break", "points": [[20, 11.98]]}, 3),
        ("Break near an end", "sketch_modify", {"kind": "break", "points": [[39.454, 0.7944]]}, 2),
        ("Trim of the middle", "sketch_trim", {"points": [[20, 11.98]]}, 2),
        ("Trim of an end", "sketch_trim", {"points": [[0.5458, 0.7944]]}, 1),
    ):
        host = _host()
        whole = _conic_design(host, "HuntConic")
        point = whole.value(whole.parameter(V(*args["points"][0])))
        args = dict(args, sketch="Sketch1", points=[[point.x, point.y]])
        r = _call(host, tool, args)
        sk = _sketch()
        parts = _splines(sk)
        _print(not r["is_error"], "%s of a conic is done: %s" % (name, r["text"][:300]))
        _print(len(parts) == count, "%s: %d piece(s): %s" % (name, count, parts))
        worst = _worst(sk, whole, parts)
        _print(worst < 1e-5, "%s: the pieces lie on the conic (%.6f mm off)" % (name, worst))
        _print(
            _loose_helpers(sk) == [],
            "%s: nothing of the whole conic is left lying there: %s" % (name, _loose_helpers(sk)),
        )
        _print(_flagged(sk) == [[], [], []], "%s: nothing flagged: %s" % (name, _flagged(sk)))
        # a line ending on a piece, then trimmed there: the pieces stay as they are
        r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[-5, 5]]})
        worst = _worst(_sketch(), whole, _splines(_sketch()))
        _print(
            not r["is_error"] and worst < 1e-5,
            "%s, then Trim of the line at a piece: the pieces stay (%.6f mm off) %s"
            % (name, worst, r["text"][:200]),
        )
        _close()


# -- 3 to 6: curves ending on the curve cut -----------------------------------------------------
def _on_side(kind):
    """The curve cut in cases 3 to 6."""
    if kind == "circle":
        return Part.Circle(V(3.1, 3.3, 0), V(0, 0, 1), 17.013)
    if kind == "arc":
        return Part.ArcOfCircle(Part.Circle(V(3.1, 3.3, 0), V(0, 0, 1), 17.013), 0.3, 5.0)
    if kind == "line":
        return Part.LineSegment(V(-3.3, 1.7, 0), V(31.1, 7.9, 0))
    if kind == "ellipse":
        return Part.Ellipse(V(3.1, 1, 0), 17.3, 8.7)
    if kind == "ellipse arc":
        return Part.ArcOfEllipse(Part.Ellipse(V(3.1, 1, 0), 17.3, 8.7), 0.3, 5.0)
    g = Part.BSplineCurve()
    if kind == "closed spline":
        points = [V(0, 0, 0), V(20, -5.3, 0), V(30, 20, 0), V(5, 25, 0)]
        g.interpolate(points, PeriodicFlag=True)
    else:
        g.interpolate([V(0, 0, 0), V(10, 6.7, 0), V(20, -3, 0), V(30, 4.4, 0)])
    return g


def _spoked(doc, kind, at):
    """A sketch with the curve and a short line ending on it at each fraction in `at`:
    (sketch, the curve, its parameters there)."""
    import math

    sk = doc.addObject("Sketcher::SketchObject", "Cut")
    sk.addGeometry(_on_side(kind), False)
    if kind not in ("circle", "arc", "line"):
        sk.exposeInternalGeometry(0)
        sk.solve()
    g = sk.Geometry[0].copy()
    span = g.LastParameter - g.FirstParameter
    params = [g.FirstParameter + span * f for f in at]
    for k, t in enumerate(params):
        p = g.value(t)
        way = g.tangent(t)[0]
        turn = math.atan2(way.y, way.x) + math.pi / 2 + 0.2 * k
        sk.addGeometry(Part.LineSegment(p, p + V(math.cos(turn), math.sin(turn), 0) * 0.7), False)
    sk.solve()
    return sk, g, params


def _main_parts(sk, kind):
    helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    out = []
    for i, g in enumerate(sk.Geometry):
        if i in helpers or g.TypeId == "Part::GeomPoint":
            continue
        if g.TypeId == "Part::GeomLineSegment" and (kind != "line" or g.length() < 0.71):
            continue
        out.append(i)
    return out


def case_curves_ending_on_the_cut_curve():
    from fission180 import sketch_build as build
    from fission180 import sketch_modify_tools as mt

    doc = App.newDocument("HuntCuts")
    kinds = ("circle", "arc", "line", "ellipse", "ellipse arc", "spline", "closed spline")
    for kind in kinds:
        missed, failed, wrong, off = [], [], [], 0.0
        for n in range(12):
            at = (0.137 + 0.031 * n, 0.487 + 0.029 * n)
            for tool in ("trim", "break"):
                sk, g, params = _spoked(doc, kind, at)
                found = build.intersections(sk, 0)
                if len(found) != 2:
                    missed.append((n, len(found)))
                middle = g.value(sum(params) / 2)
                try:
                    if tool == "trim":
                        mt.trim_at(sk, (middle.x, middle.y))
                    else:
                        build.break_curve(sk, 0, (middle.x, middle.y))
                except Exception as exc:
                    failed.append((n, tool, str(exc)[:80]))
                    doc.removeObject(sk.Name)
                    continue
                sk.solve()
                parts = _main_parts(sk, kind)
                closed = kind in ("circle", "ellipse", "closed spline")
                want = {"trim": 1 if closed else 2, "break": 2 if closed else 3}[tool]
                length = sum(sk.Geometry[i].length() for i in parts)
                piece = g.length(params[0], params[1])
                full = g.length() - (piece if tool == "trim" else 0.0)
                if len(parts) != want or abs(length - full) > 1e-3:
                    wrong.append((n, tool, len(parts), round(length - full, 4)))
                off = max(off, _worst(sk, g, parts))
                doc.removeObject(sk.Name)
        _print(not missed, "lines ending on a %s cut it: missed at %s" % (kind, missed))
        _print(not failed, "Trim and Break of a %s are done: %s" % (kind, failed))
        _print(not wrong, "Trim and Break of a %s leave the right pieces: %s" % (kind, wrong))
        _print(off < 1e-5, "a %s keeps its shape: %.6f mm off" % (kind, off))
    _close()


def case_circle_opened_at_an_angle_freecad_rounds():
    from fission180 import sketch_build as build

    doc = App.newDocument("HuntCircle")
    flat = []
    for n in range(120):
        sk = doc.addObject("Sketcher::SketchObject", "Circle")
        sk.addGeometry(_on_side("circle"), False)
        g = sk.Geometry[0]
        build.open_at(sk, 0, g.value(0.0123 + n * 0.0517))
        if abs(sk.Geometry[0].length() - g.length()) > 1e-6:
            flat.append(n)
        doc.removeObject(sk.Name)
    _print(not flat, "a circle opened at 120 places is one arc all the way round: not at %s" % flat)
    _close()


def case_extend_to_a_curve_ending_there():
    from fission180 import sketch_build as build

    doc = App.newDocument("HuntExtend")
    past = []
    for n in range(24):
        sk = doc.addObject("Sketcher::SketchObject", "Extend")
        a, b = V(0.3, 0.7, 0), V(7.1, 1.9 + 0.13 * n, 0)
        stop = a + (b - a) * 1.7
        far = a + (b - a) * 3.0
        sk.addGeometry(
            [
                Part.LineSegment(a, b),
                Part.LineSegment(stop, stop + V(1, 4, 0)),  # (ends on the line's way)
                Part.LineSegment(far - V(0, 9, 0), far + V(0, 9, 0)),
            ],
            False,
        )
        plan = build.extend_plan(sk, 0, (b.x, b.y))
        if plan is None or plan[2] != 1:
            past.append(n)
        doc.removeObject(sk.Name)
    _print(not past, "Extend stops at a line ending on its way: ran past at %s" % past)
    _close()


# -- 7: Extend moves nothing else ---------------------------------------------------------------
def _lines(sk):
    return [
        tuple(round(v, 5) for v in (g.StartPoint.x, g.StartPoint.y, g.EndPoint.x, g.EndPoint.y))
        for g in sk.Geometry
        if g.TypeId == "Part::GeomLineSegment"
    ]


def _extended(host, what, point, index, end):
    """Extend at `point`: line `index` ends at `end` (its other end stays), every other line
    stays; Undo and Redo."""
    before, constraints = _lines(_sketch()), len(_sketch().Constraints)
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [point]})
    _print(not r["is_error"], "%s is done: %s" % (what, r["text"][:300]))
    after = _lines(_sketch())
    _print(
        [x for i, x in enumerate(after) if i != index]
        == [x for i, x in enumerate(before) if i != index],
        "%s: no other line moves: %s" % (what, [p for p in zip(before, after) if p[0] != p[1]]),
    )
    _print(
        max(abs(a - b) for a, b in zip(after[index][2:], end)) < 1e-4
        and after[index][:2] == before[index][:2],
        "%s: it ends at %s: %s" % (what, end, after[index]),
    )
    _print(_flagged(_sketch()) == [[], [], []], "%s: nothing flagged" % what)
    doc = App.ActiveDocument
    doc.undo()
    doc.recompute()
    _print(
        _lines(_sketch()) == before and len(_sketch().Constraints) == constraints,
        "%s: Undo gives the sketch back" % what,
    )
    doc.redo()
    doc.recompute()
    _print(_lines(_sketch()) == after, "%s: Redo extends it again" % what)


def case_extend_moves_nothing_else():
    host = _host()
    _new_design(host, "HuntExtendRect")
    _call(host, "add_to_sketch", {"sketch": "Sketch1", "geometry": [{"line": [100, -50, 100, 80]}]})
    _extended(host, "Extend of a rectangle's side", [59, 0], 0, (100, 0))
    sk = _sketch()
    widths = [c.Value for c in sk.Constraints if c.Type == "DistanceX" and c.Value == 60.0]
    _print(widths == [60.0], "the rectangle's width (60) is still dimensioned: %s" % widths)
    _close()

    host = _host()
    _call(host, "new_design", {"name": "HuntExtendPolygon"})
    _call(host, "create_sketch", {"plane": "XY", "geometry": [{"line": [50, -20, 50, 30]}]})
    _call(
        host,
        "sketch_draw",
        {"sketch": "Sketch1", "kind": "edge_polygon", "points": [[0, 0], [20, 0], [10, 10]], "sides": 5},
    )
    _extended(host, "Extend of a pentagon's side", [19.5, 0], 1, (50, 0))
    _close()

    # a line's length used by a formula: refused with the reason, nothing changed
    host = _host()
    _new_design(host, "HuntExtendUsed")
    sk = _sketch()
    _used_line(sk)
    sk.addGeometry(Part.LineSegment(V(0, 70, 0), V(60, 70, 0)))
    App.ActiveDocument.recompute()
    before = _shape(sk)
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [[30, 49]]})
    _print(
        r["is_error"] and "tall is used by" in r["text"],
        "Extend of a line whose length a formula uses is refused with the reason: %s" % r["text"][:300],
    )
    _print(_shape(_sketch()) == before, "nothing changed")
    _close()


def case_refused_extend_changes_nothing():
    host = _host()
    _call(host, "new_design", {"name": "HuntExtendSlot"})
    _call(host, "create_sketch", {"plane": "XY", "geometry": [{"slot": [0, 0, 30, 0, 8]}]})
    sk = _sketch()
    arc = [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomArcOfCircle"][0]
    centre = sk.Geometry[arc].Center
    line = sk.addGeometry(
        Part.LineSegment(centre, centre + V(9 if centre.x < 15 else -9, 0, 0)), False
    )
    sk.addConstraint(Sketcher.Constraint("Block", line))
    App.ActiveDocument.recompute()
    g = sk.Geometry[arc]
    p = g.value(g.FirstParameter + 0.02 * (g.LastParameter - g.FirstParameter))
    before = _shape(sk)
    r = _call(host, "sketch_modify", {"sketch": "Sketch1", "kind": "extend", "points": [[p.x, p.y]]})
    if not r["is_error"]:
        _print(_flagged(_sketch()) == [[], [], []], "Extend of a slot's end: nothing flagged")
        App.ActiveDocument.undo()
        App.ActiveDocument.recompute()
    _print(_shape(_sketch()) == before, "refused or undone, the slot is as it was: %s" % r["text"][:200])
    _close()


# -- 8, 9: a polygon's side cut ------------------------------------------------------------------
def case_polygon_side_cut():
    modify, trim = "sketch_modify", "sketch_trim"
    cuts = (
        ("Fillet", modify, {"kind": "fillet", "points": [[20, 0]], "radius": 3}, (1, 2)),
        ("Chamfer", modify, {"kind": "chamfer", "points": [[20, 0]], "distance": 3}, (1, 2)),
        (
            "Chamfer with two distances",
            modify,
            {"kind": "chamfer", "points": [[20, 0]], "distance": 9, "distance2": 4.5},
            (1, 2),
        ),
        (
            "Chamfer with an angle",
            modify,
            {"kind": "chamfer", "points": [[20, 0]], "distance": 9, "angle": 20},
            (1, 2),
        ),
        ("Trim", trim, {"points": [[18, 0]]}, (1,)),
        ("Extend", modify, {"kind": "extend", "points": [[19, 0]]}, (1,)),
        ("Break", modify, {"kind": "break", "points": [[18, 0]]}, (1,)),
    )
    for name, tool, args, cut in cuts:
        host = _host()
        _call(host, "new_design", {"name": "HuntPolygon"})
        lines = [{"line": [50, -20, 50, 30]}, {"line": [14, -5, 14, 5]}]
        _call(host, "create_sketch", {"plane": "XY", "geometry": lines[:1]})
        _call(
            host,
            "sketch_draw",
            {
                "sketch": "Sketch1",
                "kind": "edge_polygon",
                "points": [[0, 0], [20, 0], [10, 10]],
                "sides": 5,
            },
        )
        _call(host, "add_to_sketch", {"sketch": "Sketch1", "geometry": lines[1:]})
        sk = _sketch()
        rest = [i for i in range(1, 6) if i not in cut]
        ids = [sk.getGeometryId(i) for i in rest]
        before = [_lines(sk)[i] for i in rest]
        r = _call(host, tool, dict(args, sketch="Sketch1"))
        _print(not r["is_error"], "%s of a pentagon is done: %s" % (name, r["text"][:300]))
        sk = _sketch()
        now = {sk.getGeometryId(i): i for i in range(len(sk.Geometry))}
        after = [
            tuple(round(v, 5) for v in (g.StartPoint.x, g.StartPoint.y, g.EndPoint.x, g.EndPoint.y))
            for g in (sk.Geometry[now[i]] for i in ids)
        ]
        off = max(abs(a - b) for x, y in zip(before, after) for a, b in zip(x, y))
        _print(off < 1e-4, "%s: the other sides stay where they were: %.5f mm off" % (name, off))
        group = {now[ids[0]]}
        for _ in ids:
            for c in sk.Constraints:
                if c.Type == "Equal" and (c.First in group or c.Second in group):
                    group |= {c.First, c.Second}
        _print(
            {now[i] for i in ids} <= group,
            "%s: the other sides are still equal: %s of %s" % (name, group, [now[i] for i in ids]),
        )
        _print(_flagged(sk) == [[], [], []], "%s: nothing flagged: %s" % (name, _flagged(sk)))
        _close()


# -- 10: Mirror ties the copy fully ---------------------------------------------------------------
def case_mirror_holds_the_copy():
    slot = "slot_center_to_center"
    shapes = (
        ("a level slot", {"kind": slot, "points": [[0, 30], [30, 30]], "width": 8}, 0),
        ("a sloped slot", {"kind": slot, "points": [[0, 30], [30, 41]], "width": 8}, 0),
        # (one is left: no tie of FreeCAD's holds the last cap without a redundancy)
        ("an arc slot", {"kind": "arc_slot", "points": [[0, 30], [15, 41], [40, 30]], "width": 8}, 1),
        ("an ellipse", {"kind": "ellipse", "points": [[20, 40], [38, 46], [18, 46]]}, 0),
        ("a polygon", {"kind": "edge_polygon", "points": [[0, 20], [10, 20], [5, 30]], "sides": 6}, 0),
    )
    for name, args, most in shapes:
        host = _host()
        _call(host, "new_design", {"name": "HuntMirror"})
        _call(host, "create_sketch", {"plane": "XY", "geometry": [{"line": [-20, 0, 60, 3]}]})
        _call(host, "sketch_draw", dict(args, sketch="Sketch1"))
        sk = _sketch()
        sk.solve()
        dof = sk.DoF
        helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
        curves = [
            i
            for i, g in enumerate(sk.Geometry)
            if i and i not in helpers and g.TypeId != "Part::GeomPoint"
        ]
        shape = _shape(sk)[0]
        r = _call(
            host,
            "sketch_pattern",
            {"sketch": "Sketch1", "kind": "mirror", "curves": curves, "line": 0},
        )
        _print(not r["is_error"], "Mirror of %s is done: %s" % (name, r["text"][:200]))
        sk = _sketch()
        flagged = _flagged(sk) + [list(sk.PartiallyRedundantConstraints)]
        _print(flagged == [[]] * 4, "Mirror of %s says nothing twice: %s" % (name, flagged))
        _print(
            sk.DoF - dof <= most,
            "Mirror of %s: the copy is held (degrees of freedom %d -> %d)" % (name, dof, sk.DoF),
        )
        _print(_shape(sk)[0][: len(shape)] == shape, "Mirror of %s moves nothing" % name)
        _close()


def case_mirror_of_a_half_circle_alone():
    """Its copy is the mirror image after a drag of either too (it came out with a radius of its
    own); a line hardly beside the mirror line gets a true copy, not one on top of itself."""
    import math

    from fission180 import sketch_helpers

    for degrees in (0, 30, 90):
        host = _host()
        _call(host, "new_design", {"name": "HuntHalf"})
        _call(host, "create_sketch", {"plane": "XY", "geometry": [{"line": [0, -40, 0, 60]}]})
        sk = _sketch()
        turn = math.radians(degrees)
        circle = Part.Circle(V(30, 10, 0), V(0, 0, 1), 8)
        arc = sk.addGeometry(Part.ArcOfCircle(circle, turn, turn + math.pi))
        sk.solve()
        dof = sk.DoF
        args = {"sketch": "Sketch1", "kind": "mirror", "curves": [arc], "line": 0}
        r = _call(host, "sketch_pattern", args)
        sk = _sketch()
        name = "Mirror of a half circle turned %d" % degrees
        _print(not r["is_error"] and _flagged(sk) == [[]] * 3 and sk.DoF == dof,
               "%s: held, nothing twice (%d -> %d, %s)" % (name, dof, sk.DoF, _flagged(sk)))
        off = 0.0
        for geo, to in ((arc, (36, 14)), (arc, (28, 20)), (arc + 1, (-20, 25))):
            sk.moveGeometry(geo, 3, V(to[0], to[1], 0))
            one, two = sk.Geometry[arc], sk.Geometry[arc + 1]
            off = max(off, abs(one.Center.x + two.Center.x), abs(one.Center.y - two.Center.y),
                      abs(one.Radius - two.Radius))
        _print(off < 1e-6, "%s: still the image after a drag of either (%.6f off)" % (name, off))
        extra = set(range(arc + 2, sk.GeometryCount))
        _print(extra and extra <= sketch_helpers.hidden(sk), "%s: its lines are hidden" % name)
        _call(host, "sketch_delete", {"sketch": "Sketch1", "curves": [arc + 1]})
        sk = _sketch()
        sk.solve()
        _print(sk.GeometryCount == arc + 1 and sk.DoF == dof,
               "%s: they go with the copy (%d curves, %d free)" % (name, sk.GeometryCount, sk.DoF))
        _close()
    host = _host()
    _call(host, "new_design", {"name": "HuntBeside"})
    _call(host, "create_sketch", {"plane": "XY", "geometry": [{"line": [0, -40, 0, 60]}]})
    sk = _sketch()
    line = sk.addGeometry(Part.LineSegment(V(0.05, 0, 0), V(0.05, 20, 0)))
    _call(host, "sketch_pattern", {"sketch": "Sketch1", "kind": "mirror", "curves": [line], "line": 0})
    at = _sketch().Geometry[-1].StartPoint.x
    _print(abs(at + 0.05) < 1e-6, "a line 0.05 beside the mirror line: its copy at -0.05 (%.4f)" % at)
    _close()


def case_arc_slot_pattern_says_nothing_twice():
    """An arc slot in two directions: a constraint of the original was called redundant and the
    count of free movements was wrong."""
    for args in ({"quantity": 3, "distance": 160, "quantity2": 2, "distance2": 60},
                 {"quantity": 5, "distance": 240}):  # fmt: skip
        host = _host()
        _new_design(host, "HuntSlots")
        _call(host, "sketch_draw", {"sketch": "Sketch1", "kind": "arc_slot", "width": 8,
                                    "points": [[0, 60], [15, 71], [40, 60]]})
        sk = _sketch()
        sk.solve()
        dof = sk.DoF
        curves = [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomArcOfCircle"]
        r = _call(host, "sketch_pattern",
                  dict(args, sketch="Sketch1", kind="rectangular", curves=curves))
        sk = _sketch()
        flagged = _flagged(sk) + [list(sk.PartiallyRedundantConstraints)]
        _print(not r["is_error"] and flagged == [[]] * 4 and sk.DoF == dof,
               "a pattern of an arc slot: held, nothing twice (%d -> %d, %s)" % (dof, sk.DoF, flagged))
        _close()


def case_circles_about_one_centre_keep_their_order():
    """A gap of 0.5 round a circle: its diameter typed over by more turned it inside out."""
    from fission180 import parameters

    host = _host()
    _new_design(host, "HuntRings")
    _call(host, "set_parameter", {"name": "d", "expression": "24.5 mm"})
    sk = _sketch()
    rings = [sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), r)) for r in (12.25, 12.75, 13.5)]
    con = Sketcher.Constraint
    sk.addConstraint([con("Coincident", rings[0], 3, -1, 1),
                      con("Coincident", rings[1], 3, rings[0], 3),
                      con("Coincident", rings[2], 3, rings[0], 3),
                      con("Distance", rings[1], 0, rings[0], 0, 0.5),
                      con("Distance", rings[2], 0, rings[1], 0, 0.75)])  # fmt: skip
    sk.renameConstraint(sk.addConstraint(con("Diameter", rings[0], 24.5)), "dia")
    App.ActiveDocument.recompute()

    def radii():
        return [round(_sketch().Geometry[i].Radius, 6) for i in rings]

    _call(host, "set_sketch_dimension", {"sketch": "Sketch1", "constraint": "dia", "value": 40})
    _print(radii() == [20, 20.5, 21.25], "a bigger inner circle stays inside: %s" % radii())
    _call(host, "set_sketch_dimension", {"sketch": "Sketch1", "constraint": "dia", "value": 6})
    _print(radii() == [3, 3.5, 4.25], "a smaller one too: %s" % radii())
    _call(host, "set_sketch_dimension",
          {"sketch": "Sketch1", "constraint": "dia", "expression": "d"})
    _call(host, "set_parameter", {"name": "d", "expression": "50 mm"})
    _print(radii() == [25, 25.5, 26.25], "by a parameter from the AI: %s" % radii())
    doc = App.ActiveDocument
    said = parameters.change_checked(
        doc, doc.getObject("Parameters"), "d",
        lambda: parameters.set_user(doc, "d", "80 mm"), "d = 80 mm")  # fmt: skip
    _print(not said and radii() == [40, 40.5, 41.25], "in Change Parameters: %s %s" % (said, radii()))
    _close()


def case_a_parameter_does_not_move_a_fixed_line():
    host = _host()
    _new_design(host, "HuntFixed")
    _call(host, "set_parameter", {"name": "gap", "expression": "20 mm"})
    sk = _sketch()
    line = sk.addGeometry(Part.LineSegment(V(0, 80, 0), V(30, 80, 0)))
    circle = sk.addGeometry(Part.Circle(V(50, 80, 0), V(0, 0, 1), 5))
    con = Sketcher.Constraint
    sk.addConstraint([con("Block", line), con("DistanceX", -1, 1, circle, 3, 50.0),
                      con("DistanceY", -1, 1, circle, 3, 80.0)])  # fmt: skip
    sk.renameConstraint(sk.addConstraint(con("DistanceX", line, 2, circle, 3, 20.0)), "gx")
    sk.setExpression(".Constraints.gx", "<<Parameters>>.gap")
    App.ActiveDocument.recompute()
    r = _call(host, "set_parameter", {"name": "gap", "expression": "45 mm"})
    end = _sketch().Geometry[line].EndPoint
    _print(r["is_error"] and "Fix" in r["text"] and abs(end.x - 30) < 1e-6,
           "a parameter that would pull a fixed line along is refused: %s (%.3f)" % (r["text"], end.x))
    _close()


# -- 11: what belongs to a spline goes with it --------------------------------------------------
def _with_handle(host):
    """A fit point spline (curve 1) with a tangent handle at (20, 15)."""
    from fission180 import sketch_spline_handle as handles

    _call(host, "new_design", {"name": "HuntHandle"})
    _call(host, "create_sketch", {"plane": "XY", "dimensions": "none",
                                  "geometry": [{"line": [-10, -30, 60, -30]}]})
    points = [[0, 0], [20, 15], [40, -5], [60, 20]]
    _call(host, "sketch_draw", {"sketch": "Sketch1", "kind": "fit_point_spline", "points": points})
    handles.activate(_sketch(), 1, (20, 15))
    App.ActiveDocument.recompute()


def _scale(sk, geo, factor):
    from fission180 import sketch_scale_tool as scale
    from fission180.ai.actions.sketch_actions import _tool

    tool = _tool(scale.SketchScale, sk, objects=[geo], factor=factor, picked_base=(0, 0))
    tool._polys, tool._geometry, tool._changed = {}, None, lambda *a: None
    return scale.SketchScale.apply(tool)


def case_what_belongs_to_a_spline_goes_with_it():
    move = {"kind": "move_copy", "curves": [1], "dx": 10, "dy": 5}
    for name in ("conic", "spline with a tangent handle"):
        for what in ("Delete", "Move", "Copy", "Scale"):
            host = _host()
            if name == "conic":
                _conic_design(host, "HuntBelongs")
            else:
                _with_handle(host)
            sk = _sketch()
            sk.solve()
            dof, count = sk.DoF, len(sk.Geometry)
            if what == "Scale":
                _print(_scale(sk, 1, 2.0), "Scale of a %s is done" % name)
            else:
                tool = "sketch_delete" if what == "Delete" else "sketch_pattern"
                args = {"curves": [1]} if what == "Delete" else dict(move, copy=what == "Copy")
                r = _call(host, tool, dict(args, sketch="Sketch1"))
                _print(not r["is_error"], "%s of a %s: %s" % (what, name, r["text"][:200]))
            sk = _sketch()
            sk.solve()
            if what == "Delete":
                _print(
                    len(sk.Geometry) == 1,
                    "Delete of a %s leaves only the line: %s" % (name, _shape(sk)[0]),
                )
            elif what == "Copy":
                _print(
                    len(sk.Geometry) == 2 * count - 1 and sk.DoF == 2 * dof - 4,
                    "Copy of a %s has all its parts, tied as the original: %d curves -> %d, "
                    "degrees of freedom %d -> %d" % (name, count, len(sk.Geometry), dof, sk.DoF),
                )
            else:
                _print(
                    sk.DoF == dof,
                    "%s of a %s takes all of it along (degrees of freedom %d -> %d)"
                    % (what, name, dof, sk.DoF),
                )
            _print(_flagged(sk) == [[], [], []], "%s of a %s: nothing flagged" % (what, name))
            _close()


# -- 12: a trimmed circle keeps its size ----------------------------------------------------------
def case_trimmed_circle_keeps_its_diameter():
    for name, point in (("upper", [30, 28]), ("lower", [30, 12])):
        host = _host()
        _new_design(host, "HuntCircleSize")
        more = [{"circle": [30, 20, 8]}, {"line": [10, 20, 55, 20]}]
        _call(host, "add_to_sketch", {"sketch": "Sketch1", "geometry": more})
        sk = _sketch()
        sk.solve()
        dof = sk.DoF
        r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [point]})
        _print(not r["is_error"], "Trim of a circle's %s half is done: %s" % (name, r["text"][:200]))
        sk = _sketch()
        sizes = [c.Value for c in sk.Constraints if c.Type == "Diameter"]
        _print(sizes == [16.0], "the arc left keeps the diameter 16: %s" % sizes)
        sk.solve()
        _print(sk.DoF == dof, "it is held as the circle was: %d -> %d" % (dof, sk.DoF))
        arcs = [g for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
        middle = arcs[0].value((arcs[0].FirstParameter + arcs[0].LastParameter) / 2)
        _print(
            len(arcs) == 1 and (middle - V(30, 12 if name == "upper" else 28, 0)).Length < 1e-6,
            "the other half is left: its middle is at %s" % middle,
        )
        _print(_flagged(sk) == [[], [], []], "nothing flagged")
        _close()


# -- 13: a new spline is where it was clicked -----------------------------------------------------
def case_new_spline_is_exact():
    import random

    from fission180 import sketch_spline_edit

    # (FreeCAD's own step on code without `expose`, to see the check fail there: it hangs on
    # what was solved before, so one drawn spline in a new design does not show it)
    show = getattr(sketch_spline_edit, "expose", lambda sk, geo: sk.exposeInternalGeometry(geo))
    rng = random.Random(4)
    doc = App.newDocument("HuntNewSpline")
    off = []
    for n in range(150):
        points = [
            V(12 * i + rng.uniform(-4, 4), rng.uniform(-20, 30), 0) for i in range(rng.randint(4, 8))
        ]
        count = len(points)
        g = Part.BSplineCurve()
        knots = [float(i) for i in range(count - 2)]
        g.buildFromPolesMultsKnots(points, [4] + [1] * (count - 4) + [4], knots, False, 3)
        sk = doc.addObject("Sketcher::SketchObject", "Spline")
        sk.addGeometry(g, False)
        show(sk, 0)
        sk.solve()
        worst = max((p - q).Length for p, q in zip(points, sk.Geometry[0].getPoles()))
        if worst > 1e-6:
            off.append((n, round(worst, 4)))
    _print(not off, "150 control point splines have their points where they were put: %s" % off)
    _close()


# -- 14: Break of an offset line ---------------------------------------------------------------
def case_break_of_an_offset_line():
    from fission180 import sketch_build

    for which in ("the line", "its offset"):
        host = _host()
        _call(host, "new_design", {"name": "HuntBreakOffset"})
        lines = [{"line": [5, 12, 45, 12]}, {"line": [25, -90, 25, 60]}]
        _call(host, "create_sketch", {"plane": "XY", "geometry": lines})
        args = {"sketch": "Sketch1", "kind": "offset", "curves": [0], "distance": 4}
        _call(host, "sketch_modify", args)
        sk = _sketch()
        geo = 0 if which == "the line" else 2
        g = sk.Geometry[geo]
        cuts = sketch_build.break_curve(sk, geo, (15, g.StartPoint.y))
        code = sk.solve()
        _print(
            cuts == 1 and code == 0 and _flagged(sk) == [[], [], []],
            "Break of %s after an offset: %d cut, nothing flagged: %s" % (which, cuts, _flagged(sk)),
        )
        level = [
            g
            for i, g in enumerate(sk.Geometry)
            if g.TypeId == "Part::GeomLineSegment" and abs(g.StartPoint.y - g.EndPoint.y) < 1e-7
        ]
        _print(len(level) == 3, "the pieces and the other line are level: %d" % len(level))
        _close()


def main():
    import traceback

    for name, case in sorted(globals().items()):
        if name.startswith("case_") and callable(case):
            try:
                case()
            except Exception:
                _print(False, "%s raised: %s" % (name, traceback.format_exc()))
                for doc in list(App.listDocuments()):
                    try:
                        App.closeDocument(doc)
                    except Exception:
                        pass
    print("sketch modify hunt done %d" % _count[0], flush=True)
