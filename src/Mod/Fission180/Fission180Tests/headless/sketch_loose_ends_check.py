# SPDX-License-Identifier: LGPL-2.1-or-later
"""Three loose ends of the twin-line fixes (Luca, 2026-12-15: "everything fixed"), in real
FreeCAD without a window, through the AI tools' own executor (fission180.ai.headless.call, as an
AI's call runs) where an AI tool is involved. Run by
Fission180Tests/unit/test_sketch_loose_ends_freecad.py. Prints "loose ends OK|BAD <what>" per
check and "loose ends done <n>" at the end.

trim     The AI tool sketch_trim ran FreeCAD's own trim: on Luca's sketch (curves 0 and 4
         identical lines (50,0)-(100,0), 0 Horizontal, 0's start Coincident with 4's end, a
         centerline at x = 75) it tied 0's new end to 4 (a redundant constraint), deleted and
         re-added 0's Horizontal and left 4 whole. Now it trims as a click of Trim does
         (sketch_modify_tools.trim_at): no flagged constraint, degrees of freedom not up, both
         twins cut at the centerline, the answer says what was trimmed. Also a plain trim and a
         point with no curve.
line     A new line along a line already there (a twin): sketch_used_up.merge gives up the
         stretch they share, through add_to_sketch and sketch_draw: lying wholly on it, it goes;
         running on past one end, it is cut back to that end; past both ends, two pieces stay
         outside it; a typed length is kept; lines of one kind only (a construction line along
         an edge is a guide of its own, as Trim keeps it).
chamfer  The AI chamfer's angle is in degrees (the catalogue and the panel say so): angle 45 was
         taken as 45 radians and refused ("between 0 and 90 degrees"). Sketch chamfer (sketch_modify
         kind chamfer) and the 3D chamfer (distance and angle), both through the executor.
"""

import json
import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
EXACT = 1e-6
LINE = "Part::GeomLineSegment"
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("loose ends %s %s" % ("OK" if ok else "BAD", what), flush=True)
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


def _twins(sk):
    """[(i, j)] of lines sharing a stretch (any construction mix)."""
    from fission180 import sketch_trim_core as tcore

    geos = sk.Geometry
    out = []
    for i in range(len(geos)):
        for j in range(i + 1, len(geos)):
            a, b = geos[i], geos[j]
            if a.TypeId != LINE or b.TypeId != LINE:
                continue
            ends = [(p.x, p.y) for p in (a.StartPoint, a.EndPoint, b.StartPoint, b.EndPoint)]
            if tcore.segments_overlap(*ends):
                out.append((i, j))
    return out


def _lines_over(sk, point, construction=None):
    """The lines passing over `point` strictly between their ends."""
    out = []
    p = V(point[0], point[1], 0)
    for i, g in enumerate(sk.Geometry):
        if g.TypeId != LINE:
            continue
        if construction is not None and sk.getConstruction(i) != construction:
            continue
        d = g.EndPoint - g.StartPoint
        t = (p - g.StartPoint).dot(d) / d.Length
        if EXACT < t < d.Length - EXACT and (g.value(g.parameter(p)) - p).Length < EXACT:
            out.append(i)
    return out


def _new_design(name):
    answer = _call("new_design", {"name": name})
    _print(not answer["is_error"], "new_design %s (%s)" % (name, answer["text"][:120]))
    answer = _call(
        "create_sketch",
        {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]},
    )
    _print(not answer["is_error"], "create_sketch (%s)" % answer["text"][:160])
    sketches = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"]
    sk = sketches[-1]
    sk.deleteAllGeometry()
    sk.solve()
    return sk


def _line(sk, a, b, construction=False):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), construction)


def _rectangle(sk, corners):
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


def _pinned_rectangle(sk, x0, y0, w, h):
    """A rectangle fixed in place (its corner and size dimensioned): 0 degrees of freedom."""
    first = _rectangle(sk, [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)])
    sk.addConstraint(
        [  # (as the AI's rectangle dimensions it: corner to corner)
            Sketcher.Constraint("DistanceX", -1, 1, first, 1, float(x0)),
            Sketcher.Constraint("DistanceY", -1, 1, first, 1, float(y0)),
            Sketcher.Constraint("DistanceX", first, 1, first, 2, float(w)),
            Sketcher.Constraint("DistanceY", first + 1, 1, first + 1, 2, float(h)),
        ]
    )
    return first


def _specs(sk):
    return [(c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos)) for c in sk.Constraints]


# == 1. the AI's Trim =========================================================================
def trim_report():
    """Luca's sketch: the twin pair and the centerline; sketch_trim at (90, 0)."""
    tag = "trim A (the report's twin pair, through the AI)"
    sk = _new_design("TrimTwinsAI")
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
    centre = _line(sk, (75, -20), (75, 70), True)
    sk.addConstraint(
        [
            Sketcher.Constraint("Vertical", centre),
            Sketcher.Constraint("DistanceX", -1, 1, centre, 1, 75.0),
            Sketcher.Constraint("DistanceY", -1, 1, centre, 1, -20.0),
            Sketcher.Constraint("DistanceY", centre, 90.0),
        ]
    )
    App.ActiveDocument.recompute()
    _healthy(sk, tag + " before")
    dof = sk.DoF
    before = _specs(sk)
    answer = _call("sketch_trim", {"sketch": sk.Name, "points": [[90, 0]]})
    text = answer["text"]
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, text))
    _healthy(sk, tag)
    _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d (not more)" % (tag, dof, sk.DoF))
    _print(not _lines_over(sk, (90, 0)), "%s: the piece went from both twins %s"
           % (tag, _lines_over(sk, (90, 0))))
    _print(_lines_over(sk, (60, 0)) == [0, twin], "%s: both lines are left from 50 to 75 %s"
           % (tag, _lines_over(sk, (60, 0))))
    for geo in (0, twin):
        g = sk.Geometry[geo]
        pos = 1 if abs(g.StartPoint.x - 75) < EXACT else 2 if abs(g.EndPoint.x - 75) < EXACT else 0
        tied = any(
            c.Type == "PointOnObject" and (c.First, int(c.FirstPos), c.Second) == (geo, pos, centre)
            for c in sk.Constraints
        )
        _print(pos and tied, "%s: curve %d's new end is on the centerline" % (tag, geo))
    _print(
        not any({c.First, c.Second} == {0, twin} and c.Type != "Coincident" for c in sk.Constraints),
        "%s: neither line's new end is tied to the other line" % tag,
    )
    after = _specs(sk)
    kept = [c for c in after if c in before]
    _print(kept == [c for c in before if c in after], "%s: the constraints kept are in their order" % tag)
    _print(("Horizontal", 0, 0, -2000, 0) in kept, "%s: curve 0's Horizontal is kept, not re-added" % tag)
    last_kept = max(k for k, c in enumerate(after) if c in before)
    _print(
        all(k > last_kept for k, c in enumerate(after) if c not in before),
        "%s: the trim only added constraints after the kept ones" % tag,
    )
    for words in ("Trim at [90, 0]", "curve 0 now runs", "curve 4 (lying along it"):
        _print(words in text, "%s: the answer says %r" % (tag, words))
    info = json.loads(_call("get_sketch", {"sketch": sk.Name})["text"])
    _print(
        not info.get("redundant_constraints") and not info.get("conflicting_constraints"),
        "%s: get_sketch lists no redundant or conflicting constraint (%s, %s)"
        % (tag, info.get("redundant_constraints"), info.get("conflicting_constraints")),
    )
    App.closeDocument(App.ActiveDocument.Name)


def trim_plain():
    """A rectangle with an upright line across its bottom: sketch_trim the bottom's right
    piece, then a point with no curve."""
    tag = "trim B (a plain trim, through the AI)"
    sk = _new_design("TrimPlainAI")
    _pinned_rectangle(sk, 0, 0, 60, 40)  # 0 bottom
    cross = _line(sk, (20, -10), (20, 50))  # 4
    sk.addConstraint(
        [
            Sketcher.Constraint("Vertical", cross),
            Sketcher.Constraint("DistanceX", -1, 1, cross, 1, 20.0),
            Sketcher.Constraint("DistanceY", -1, 1, cross, 1, -10.0),
            Sketcher.Constraint("DistanceY", cross, 60.0),
        ]
    )
    App.ActiveDocument.recompute()
    _healthy(sk, tag + " before")
    count = sk.GeometryCount
    answer = _call("sketch_trim", {"sketch": sk.Name, "points": [[40, 0]]})
    text = answer["text"]
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, text))
    _healthy(sk, tag)
    _print(sk.GeometryCount == count, "%s: no curve added or lost" % tag)
    g = sk.Geometry[0]
    xs = sorted((g.StartPoint.x, g.EndPoint.x))
    _print(abs(xs[0]) < EXACT and abs(xs[1] - 20) < EXACT, "%s: the bottom runs 0 to 20 %s" % (tag, xs))
    _print("removed the piece from [20, 0] to [60, 0]" in text, "%s: the answer names the piece" % tag)
    tied = any(
        c.Type == "PointOnObject" and c.First == 0 and c.Second == cross for c in sk.Constraints
    )
    _print(tied, "%s: the bottom's new end is on the upright line" % tag)
    answer = _call("sketch_trim", {"sketch": sk.Name, "points": [[30, 25]]})
    _print(
        answer["is_error"] and "no curve passes through [30, 25]" in answer["text"],
        "%s: a point with no curve is refused (%s)" % (tag, answer["text"]),
    )
    App.closeDocument(App.ActiveDocument.Name)


# == 2. no line on top of a line ==============================================================
def _base(name):
    """A sketch with a fixed outline 100 x 20 (0 bottom (0,0)-(100,0), 1 right, 2 top, 3 left)."""
    sk = _new_design(name)
    _pinned_rectangle(sk, 0, 0, 100, 20)
    App.ActiveDocument.recompute()
    sk.solve()
    return sk


def _add(sk, tag, args, words=()):
    before = sk.GeometryCount
    dof = sk.DoF
    answer = _call("add_to_sketch", dict(args, sketch=sk.Name))
    text = answer["text"]
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, text))
    _healthy(sk, tag)
    _print(not _twins(sk), "%s: no two lines on one place %s" % (tag, _twins(sk)))
    for w in words:
        _print(w in text, "%s: the answer says %r" % (tag, w))
    return before, dof, text


def line_whole():
    tag = "line A (a line on the bottom edge, corner to corner)"
    sk = _base("LineWhole")
    before, dof, _text = _add(
        sk, tag, {"curves": [{"line": [0, 0, 100, 0]}]}, ["lay on line 0"]
    )
    _print(sk.GeometryCount == before, "%s: no new curve (the edge is that line)" % tag)
    _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d" % (tag, dof, sk.DoF))
    tag = "line B (a line on part of the bottom edge)"
    before, dof, _text = _add(sk, tag, {"curves": [{"line": [30, 0, 70, 0]}]}, ["lay on line 0"])
    _print(sk.GeometryCount == before, "%s: no new curve" % tag)
    App.closeDocument(App.ActiveDocument.Name)


def line_partial():
    sk = _base("LinePartial")
    tag = "line C (from the bottom's start on past its end)"
    before, dof, _text = _add(sk, tag, {"curves": [{"line": [0, 0, 130, 0]}]}, ["ran along line 0"])
    _print(sk.GeometryCount == before + 1, "%s: one new line" % tag)
    g = sk.Geometry[before]
    _print(
        (g.StartPoint - V(100, 0, 0)).Length < EXACT and (g.EndPoint - V(130, 0, 0)).Length < EXACT,
        "%s: it runs from the bottom's end (100, 0) to (130, 0) (%s, %s)"
        % (tag, g.StartPoint, g.EndPoint),
    )
    joined = any(
        c.Type == "Coincident"
        and {(c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos))} == {(before, 1), (0, 2)}
        for c in sk.Constraints
    )
    _print(joined, "%s: its start is joined to the bottom's end" % tag)

    tag = "line D (from outside on into the top edge)"
    before, dof, _text = _add(sk, tag, {"curves": [{"line": [-30, 20, 40, 20]}]}, ["ran along line 2"])
    g = sk.Geometry[before]
    _print(
        (g.StartPoint - V(-30, 20, 0)).Length < EXACT and (g.EndPoint - V(0, 20, 0)).Length < EXACT,
        "%s: it runs from (-30, 20) to the top's end (0, 20) (%s, %s)" % (tag, g.StartPoint, g.EndPoint),
    )

    tag = "line E (across the right side, past both its ends)"
    before, dof, _text = _add(
        sk, tag, {"curves": [{"line": [100, -10, 100, 35]}]}, ["two pieces on either side"]
    )
    _print(sk.GeometryCount == before + 2, "%s: two new lines" % tag)
    spans = sorted(
        tuple(sorted((round(g.StartPoint.y, 6), round(g.EndPoint.y, 6))))
        for g in sk.Geometry[before:]
    )
    _print(spans == [(-10.0, 0.0), (20.0, 35.0)], "%s: they run -10..0 and 20..35 %s" % (tag, spans))
    App.closeDocument(App.ActiveDocument.Name)


def line_typed_length():
    """A line with its length dimensioned, from the bottom's start on past its end: its length
    stays 130, measured from the bottom's start."""
    tag = "line F (a dimensioned line along the bottom)"
    sk = _base("LineLength")
    count = sk.GeometryCount
    n = _line(sk, (0, 0), (130, 0))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", n, 1, 0, 1),
            Sketcher.Constraint("Horizontal", n),
            Sketcher.Constraint("DistanceX", n, 130.0),
        ]
    )
    sk.renameConstraint(len(sk.Constraints) - 1, "run")
    sk.solve()
    from fission180 import sketch_used_up

    App.ActiveDocument.openTransaction("merge")
    _follow, words = sketch_used_up.merge(sk, [n])
    App.ActiveDocument.commitTransaction()
    _healthy(sk, tag)
    _print(bool(words), "%s: merged (%s)" % (tag, words))
    _print(not _twins(sk), "%s: no two lines on one place %s" % (tag, _twins(sk)))
    run = [c for c in sk.Constraints if c.Name == "run"]
    _print(len(run) == 1 and abs(run[0].Value - 130.0) < EXACT, "%s: the dimension 'run' stays 130" % tag)
    g = sk.Geometry[count]
    _print(abs(g.EndPoint.x - 130) < EXACT and abs(g.StartPoint.x - 100) < EXACT,
           "%s: the line runs 100..130 (%s, %s)" % (tag, g.StartPoint, g.EndPoint))
    if run:
        c = run[0]
        p1 = sk.getPoint(c.First, int(c.FirstPos))
        _print(abs(p1.x) < EXACT, "%s: it measures from the bottom's start (%s)" % (tag, p1))
    App.closeDocument(App.ActiveDocument.Name)


def line_from_middle():
    """The Line tool's inference ties a start clicked on an edge's middle with Symmetric (the
    edge's ends about it): a line from there along the edge to its end goes (the tie only
    placed its start); one from there on past the edge's end is cut back to that end (the
    tie goes with the stretch). As the GUI does after a click (sketch_infer: merge)."""
    from fission180 import sketch_used_up

    for tag, end, count in (
        ("line M (from the right side's middle up to its end)", (100, 20), 0),
        ("line N (from the right side's middle down past its end)", (100, -15), 1),
    ):
        sk = _base("LineMiddle")
        before = sk.GeometryCount
        dof = sk.DoF
        n = _line(sk, (100, 10), end)
        made = [
            Sketcher.Constraint("Symmetric", 1, 1, 1, 2, n, 1),
            Sketcher.Constraint("Vertical", n),
        ]
        if count == 0:
            made.append(Sketcher.Constraint("Coincident", n, 2, 1, 2))
        sk.addConstraint(made)
        sk.solve()
        App.ActiveDocument.openTransaction("merge")
        _follow, words = sketch_used_up.merge(sk, [n])
        App.ActiveDocument.commitTransaction()
        _print(bool(words), "%s: merged (%s)" % (tag, words))
        _healthy(sk, tag)
        _print(not _twins(sk), "%s: no two lines on one place %s" % (tag, _twins(sk)))
        _print(sk.GeometryCount == before + count, "%s: %d new line(s)" % (tag, count))
        if count == 0:
            _print(sk.DoF <= dof, "%s: degrees of freedom %d -> %d" % (tag, dof, sk.DoF))
        else:
            g = sk.Geometry[before]
            _print(
                (g.StartPoint - V(100, 0, 0)).Length < EXACT,
                "%s: it starts at the side's end (100, 0) (%s)" % (tag, g.StartPoint),
            )
        App.closeDocument(App.ActiveDocument.Name)


def line_construction():
    sk = _base("LineConstruction")
    tag = "line G (a normal line along a construction line)"
    c = _line(sk, (0, -40), (100, -40), True)
    sk.addConstraint(Sketcher.Constraint("Horizontal", c))
    sk.solve()
    answer = _call("add_to_sketch", {"sketch": sk.Name, "curves": [{"line": [20, -40, 60, -40]}]})
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    _print(_lines_over(sk, (40, -40)) == [c, sk.GeometryCount - 1],
           "%s: it stays (a centreline is no outline) %s" % (tag, _lines_over(sk, (40, -40))))
    tag = "line H (a construction line along the bottom edge: a guide of its own)"
    before = sk.GeometryCount
    answer = _call(
        "add_to_sketch",
        {"sketch": sk.Name, "curves": [{"line": [10, 0, 90, 0]}], "construction": True},
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    _print(sk.GeometryCount == before + 1, "%s: it stays (as Trim keeps it)" % tag)
    _healthy(sk, tag)
    tag = "line I (a construction line on past the end of another)"
    before = sk.GeometryCount
    answer = _call(
        "add_to_sketch",
        {"sketch": sk.Name, "curves": [{"line": [50, -40, 140, -40]}], "construction": True},
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    g = sk.Geometry[before] if sk.GeometryCount > before else None
    _print(
        g is not None and (g.StartPoint - V(100, -40, 0)).Length < EXACT
        and (g.EndPoint - V(140, -40, 0)).Length < EXACT,
        "%s: it starts at the other one's end (100, -40) (%s)"
        % (tag, (g.StartPoint, g.EndPoint) if g else None),
    )
    _print(_lines_over(sk, (75, -40)) == [c], "%s: one line over (75, -40)" % tag)
    _healthy(sk, tag)
    App.closeDocument(App.ActiveDocument.Name)


def rectangles():
    sk = _base("Rectangles")
    tag = "line J (add_to_sketch: a rectangle on the top edge)"
    before, dof, _text = _add(sk, tag, {"geometry": [{"rect": [40, 20, 60, 30]}]}, ["lay on line 2"])
    _print(sk.GeometryCount == before + 3, "%s: three new lines, not four" % tag)
    tag = "line K (sketch_draw: a 3-Point Rectangle on the top edge)"
    before = sk.GeometryCount
    answer = _call(
        "sketch_draw",
        {"sketch": sk.Name, "kind": "rectangle_3point", "points": [[70, 20], [90, 20], [90, 28]]},
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    _print(sk.GeometryCount == before + 3, "%s: three new lines, not four" % tag)
    _print(not _twins(sk), "%s: no two lines on one place %s" % (tag, _twins(sk)))
    _healthy(sk, tag)
    tag = "line L (sketch_draw: a Midpoint Line over the bottom edge, middle to end)"
    answer = _call(
        "sketch_draw",
        {"sketch": sk.Name, "kind": "midpoint_line", "points": [[50, 0], [100, 0]]},
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    _print(not _twins(sk), "%s: no two lines on one place %s" % (tag, _twins(sk)))
    _print("lay on line 0" in answer["text"], "%s: the answer says it lay on line 0" % tag)
    _healthy(sk, tag)
    App.closeDocument(App.ActiveDocument.Name)


# == 3. the AI chamfer's angle ================================================================
def chamfer_sketch():
    tag = "chamfer A (sketch_modify chamfer, distance 4 and angle 45 degrees)"
    sk = _base("ChamferSketch")
    answer = _call(
        "sketch_modify",
        {"sketch": sk.Name, "kind": "chamfer", "points": [[100, 0]], "distance": 4, "angle": 45},
    )
    text = answer["text"]
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, text))
    _healthy(sk, tag)
    slanted = [
        g for g in sk.Geometry
        if g.TypeId == LINE and abs(g.StartPoint.x - g.EndPoint.x) > 1e-6
        and abs(g.StartPoint.y - g.EndPoint.y) > 1e-6
    ]
    _print(len(slanted) == 1, "%s: one chamfer line" % tag)
    if slanted:
        d = slanted[0].EndPoint - slanted[0].StartPoint
        dx, dy = abs(d.x), abs(d.y)
        _print(abs(dx - 4) < 1e-6 and abs(dy - 4) < 1e-6,
               "%s: it cuts 4 mm off each side at 45 degrees (%.6g x %.6g)" % (tag, dx, dy))
    angles = [c for c in sk.Constraints if c.Type == "Angle"]
    _print(
        len(angles) == 1 and abs(math.degrees(angles[0].Value) - 45.0) < 1e-6,
        "%s: an Angle dimension of 45 degrees %s"
        % (tag, [round(math.degrees(c.Value), 6) for c in angles]),
    )
    tag = "chamfer B (sketch_modify chamfer, angle 30 degrees)"
    answer = _call(
        "sketch_modify",
        {"sketch": sk.Name, "kind": "chamfer", "points": [[0, 20]], "distance": 3, "angle": 30},
    )
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, answer["text"]))
    angles = sorted(round(math.degrees(c.Value), 6) for c in sk.Constraints if c.Type == "Angle")
    _print(30.0 in angles, "%s: an Angle dimension of 30 degrees %s" % (tag, angles))
    tag = "chamfer C (an angle the corner cannot take: 95 degrees)"
    answer = _call(
        "sketch_modify",
        {"sketch": sk.Name, "kind": "chamfer", "points": [[100, 20]], "distance": 3, "angle": 95},
    )
    _print(
        answer["is_error"] and "90 degrees" in answer["text"],
        "%s: refused in degrees (%s)" % (tag, answer["text"]),
    )
    App.closeDocument(App.ActiveDocument.Name)


def chamfer_solid():
    tag = "chamfer D (3D chamfer, distance 2 and angle 45 degrees)"
    answer = _call("new_design", {"name": "ChamferSolid"})
    answer = _call("primitive", {"kind": "box", "plane": "XY", "length": 20, "width": 20, "height": 10})
    _print(not answer["is_error"], "%s: a box (%s)" % (tag, answer["text"][:160]))
    # the top edge along x at y = 0 (the box: x 0..20, y 0..20, z 0..10)
    edge = {
        "type": "line",
        "parallel": [1, 0, 0],
        "at": [{"axis": "z", "value": "max"}, {"axis": "y", "value": "min"}],
        "count": 1,
    }
    answer = _call("chamfer", {"edges": edge, "distance": 2, "angle": 45})
    text = answer["text"]
    _print(not answer["is_error"], "%s: the call is done (%s)" % (tag, text))
    # 4000 - 2 x 2 / 2 x 20 = 3960 mm3
    _print("3960 mm3" in text, "%s: 40 mm3 taken off (a 2 x 2 bevel 20 long)" % tag)
    App.closeDocument(App.ActiveDocument.Name)


def main():
    for case in (
        trim_report,
        trim_plain,
        line_whole,
        line_partial,
        line_typed_length,
        line_from_middle,
        line_construction,
        rectangles,
        chamfer_sketch,
        chamfer_solid,
    ):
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
    print("loose ends done %d" % _checks["n"], flush=True)
