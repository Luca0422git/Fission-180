# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Fillet of corners whose radius uses sides up, in real FreeCAD without a window:
through the AI tools' executor (fission180.ai.headless.call: sketch_modify kind fillet, as an AI's
call runs) and through the Fillet tool's own way (SketchFillet.held: the radius the panel shows,
then build: what OK runs). Run by Fission180Tests/unit/test_sketch_fillet_tab_freecad.py. Prints
"fillet tab OK|BAD <what>" per check and "fillet tab done <n>" at the end.

Found by the independent verifier (2026-12-16):

tab      Luca's tab (bug 1's "fillets at the top, y ~220-224"): a 60 x 220 profile with a 4 mm tab,
         fully dimensioned (DoF 0). R2 on the tab's 4 (or 3) corners uses its 4 mm sides up; the
         sides' dimensions and the radius then said the same thing: the AI refused it ("The sketch
         became invalid (conflicting constraints)": it was a redundancy) and the Fillet tool made
         it with a redundant constraint (the Radius). Now the radius asked for drives (one Radius,
         the other arcs Equal to it) and each dimension it makes redundant (the tab's 4 mm width
         and heights) becomes a reference: shown with its value, not driving (Fusion's dimension
         in brackets). Checked: R2 on 2, 3 and 4 corners, R1.9 (nothing used up: every dimension
         drives), all eight corners of the profile at R2; nothing flagged, the degrees of freedom
         not up, every dimension still there (driving or a reference), no construction line, the
         arcs exactly R2, the AI and the tool give the same sketch, the AI's answer names the
         references and never says "conflicting".
free     A used-up side with no Horizontal / Vertical (an AI polyline, an AI polygon) was left as
         a construction leg ("it holds more than a direction"). Now it goes, with the old corner
         points that only marked where it crossed the next curve; it stays, and the answer says
         why, where removing it would drop a real constraint: a side Parallel to another line, a
         Fission polygon's corner on its construction circle. Nothing flagged, the degrees of
         freedom not up.
"""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
EXACT = 1e-9
LINE = "Part::GeomLineSegment"
ARC = "Part::GeomArcOfCircle"
POINT = "Part::GeomPoint"
DIMS = ("Distance", "DistanceX", "DistanceY", "Angle", "Diameter")
_checks = {"n": 0}

TAB = [(0, 0), (60, 0), (60, 220), (24, 220), (24, 224), (20, 224), (20, 220), (0, 220)]
TAB_CORNERS = [[24, 224], [20, 224], [24, 220], [20, 220]]


def _print(ok, what):
    _checks["n"] += 1
    print("fillet tab %s %s" % ("OK" if ok else "BAD", what), flush=True)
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


def _new_sketch(name):
    answer = _call("new_design", {"name": name})
    _print(not answer["is_error"], "new_design %s" % name)
    _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    sk.deleteAllGeometry()
    sk.solve()
    return sk


def _outline(sk, pts):
    n = len(pts)
    first = sk.GeometryCount
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    sk.addConstraint(
        [Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % n, 1) for k in range(n)]
    )
    return first


def _tab(sk, formula=False):
    """The verifier's tab: 8 lines, Coincident, H / V, point 0 placed from the origin, DistanceX
    / DistanceY on lines 0-5 (DoF 0). formula: the tab's width follows a formula."""
    _outline(sk, TAB)
    n = len(TAB)
    cons = []
    for k in range(n):
        a, b = TAB[k], TAB[(k + 1) % n]
        cons.append(Sketcher.Constraint("Horizontal" if a[1] == b[1] else "Vertical", k))
    cons.append(Sketcher.Constraint("DistanceX", -1, 1, 0, 1, 0.0))
    cons.append(Sketcher.Constraint("DistanceY", -1, 1, 0, 1, 0.0))
    for k in range(6):
        a, b = TAB[k], TAB[(k + 1) % n]
        if a[1] == b[1]:
            cons.append(Sketcher.Constraint("DistanceX", k, float(b[0] - a[0])))
        else:
            cons.append(Sketcher.Constraint("DistanceY", k, float(b[1] - a[1])))
    first = sk.ConstraintCount
    sk.addConstraint(cons)
    if formula:
        width = first + len(cons) - 2  # line 4's DistanceX (-4)
        sk.renameConstraint(width, "tab_w")
        sk.setExpression("Constraints.tab_w", "-2 * 2 mm")
    App.ActiveDocument.recompute()


def _dims(sk):
    """[(type, |value|)] of every dimension but the fillets' radius, driving or a reference."""
    return sorted(
        (c.Type, round(abs(c.Value), 6)) for c in sk.Constraints if c.Type in DIMS
    )


def _construction_lines(sk):
    return [i for i, g in enumerate(sk.Geometry) if g.TypeId == LINE and sk.getConstruction(i)]


def _signature(sk):
    """The sketch's curves and constraints, to compare the AI's result with the tool's."""
    geo = []
    for i, g in enumerate(sk.Geometry):
        if g.TypeId == LINE:
            pts = sorted([(round(g.StartPoint.x, 6) + 0.0, round(g.StartPoint.y, 6) + 0.0),
                          (round(g.EndPoint.x, 6) + 0.0, round(g.EndPoint.y, 6) + 0.0)])
            geo.append(("line", tuple(pts), sk.getConstruction(i)))
        elif g.TypeId == ARC:
            geo.append(("arc", (round(g.Center.x, 6) + 0.0, round(g.Center.y, 6) + 0.0),
                        round(g.Radius, 6)))
        elif g.TypeId == POINT:
            geo.append(("point", (round(g.X, 6) + 0.0, round(g.Y, 6) + 0.0)))
    cons = sorted((c.Type, bool(c.Driving), round(abs(c.Value), 6)) for c in sk.Constraints)
    return sorted(geo), cons


def _ai_fillet(sk, points, radius):
    return _call(
        "sketch_modify", {"sketch": sk.Name, "kind": "fillet", "points": points, "radius": radius}
    )


def _tool_fillet(sk, points, radius):
    """The Fillet tool's way: the corners clicked (a corner point picks the two curves ending
    there, sketch_fillet_tool._what_at), the radius typed, held as the panel holds it (held()),
    checked as OK checks it (accept), then build() in one transaction "Fillet"."""
    from fission180 import sketch_fillet_core as core
    from fission180 import sketch_fillet_tool as tools
    from fission180 import value_limits
    from fission180.ai.actions.sketch_actions import _tool

    corners = []
    for p in points:
        found = [
            i
            for i, g in enumerate(sk.Geometry)
            if g.TypeId in (LINE, ARC)
            and any(math.hypot(e.x - p[0], e.y - p[1]) <= 1e-7 for e in (g.StartPoint, g.EndPoint))
        ]
        if len(found) != 2:
            return {"is_error": True, "text": "corner %s: %d curves end there" % (p, len(found))}
        refs = tools.corner_refs(sk, found, [tuple(p)]) or [
            tools.middle(sk.Geometry[g]) for g in found
        ]
        corners.append((found, refs))
    tool = _tool(
        tools.SketchFillet,
        sk,
        corners=corners,
        radius=float(radius),
        typed=True,
        chosen=True,
        limits=value_limits.Limiter(),
        _largest={},
    )
    tool._tell = lambda: None  # (the text by the pointer: no window here)
    held = tools.SketchFillet.held(tool)
    for picks, refs in corners:
        c1, c2 = tool._curve(picks[0]), tool._curve(picks[1])
        try:
            core.check(c1, c2, held, refs[0], refs[1])
        except core.FilletError as exc:
            return {"is_error": True, "text": "refused: %s" % exc, "held": held}
    tool._make_radius = held
    doc = sk.Document
    doc.openTransaction("Fillet")
    try:
        tools.SketchFillet.build(tool, False)
        sk.solve()
        doc.recompute()
    except Exception as exc:
        doc.abortTransaction()
        return {"is_error": True, "text": "%s: %s" % (type(exc).__name__, exc), "held": held}
    doc.commitTransaction()
    return {
        "is_error": False,
        "text": "; ".join(tools.SketchFillet.words(tool)),
        "held": held,
        "made": tool.made,
    }


def _healthy(sk, tag, dof_before):
    code = sk.solve()
    bad = _flagged(sk)
    _print(code == 0 and not bad, "%s: the sketch solves, nothing flagged %s (code %d)"
           % (tag, bad, code))
    _print("Invalid" not in list(sk.State), "%s: the sketch is valid %s" % (tag, list(sk.State)))
    _print(sk.DoF <= dof_before, "%s: degrees of freedom %d -> %d (not more)"
           % (tag, dof_before, sk.DoF))


def _arcs(sk):
    return [(i, g) for i, g in enumerate(sk.Geometry) if g.TypeId == ARC]


# == tab: the radius drives, the used-up sides' dimensions become references ===================
def _tab_case(tag, corners, radius, how, formula=False, used_up=True):
    sk = _new_sketch("FilletTab")
    _tab(sk, formula)
    dof = sk.DoF
    _healthy(sk, tag + " before", dof)
    dims = _dims(sk)
    if how == "AI":
        answer = _ai_fillet(sk, corners, radius)
    else:
        answer = _tool_fillet(sk, corners, radius)
        _print(answer.get("held") == radius, "%s: the panel holds R%g exactly (%r)"
               % (tag, radius, answer.get("held")))
    text = answer["text"]
    _print(not answer["is_error"], "%s: made (%s)" % (tag, text))
    _print("conflicting" not in text.lower(), "%s: never says conflicting" % tag)
    _healthy(sk, tag, dof)
    arcs = _arcs(sk)
    _print(len(arcs) == len(corners), "%s: %d arcs %s" % (tag, len(corners), len(arcs)))
    _print(all(abs(g.Radius - radius) < EXACT for _i, g in arcs),
           "%s: every arc is R%g exactly %s" % (tag, radius, [g.Radius for _i, g in arcs]))
    radii = [c for c in sk.Constraints if c.Type == "Radius"]
    _print(len(radii) == 1 and radii[0].Driving and abs(radii[0].Value - radius) < EXACT,
           "%s: one Radius %g, driving (the radius asked for drives) %s"
           % (tag, radius, [(c.Value, c.Driving) for c in radii]))
    equal = [c for c in sk.Constraints if c.Type == "Equal"]
    _print(len(equal) == len(corners) - 1 and all(c.Driving for c in equal),
           "%s: the other arcs Equal to it (%d)" % (tag, len(equal)))
    _print(_dims(sk) == dims, "%s: every dimension is still there (driving or a reference) %s"
           % (tag, _dims(sk)))
    references = [c for c in sk.Constraints if c.Type in DIMS and not c.Driving]
    if used_up:
        _print(bool(references), "%s: the used-up sides' dimensions are references %s"
               % (tag, [(c.Type, c.Value) for c in references]))
        _print("reference" in text, "%s: the answer says which dimensions are references" % tag)
    else:
        _print(not references, "%s: nothing used up, every dimension drives %s"
               % (tag, [(c.Type, c.Value) for c in references]))
    _print(not _construction_lines(sk), "%s: no construction line left %s"
           % (tag, _construction_lines(sk)))
    if formula:
        names = [c.Name for c in sk.Constraints if c.Name == "tab_w"]
        _print(names == ["tab_w"], "%s: the named dimension is still there" % tag)
        if used_up:
            _print("formula" in text, "%s: the answer says its formula no longer drives it (%s)"
                   % (tag, text))
    signature = _signature(sk)
    App.closeDocument(App.ActiveDocument.Name)
    return signature


def tab():
    for radius, used_up in ((2.0, True), (1.9, False)):
        for count in (4, 3, 2):
            corners = TAB_CORNERS[:count]
            done = {}
            for how in ("AI", "tool"):
                tag = "tab R%g %d corners (%s)" % (radius, count, how)
                done[how] = _tab_case(tag, corners, radius, how, used_up=used_up)
            _print(done["AI"] == done["tool"],
                   "tab R%g %d corners: the AI and the tool give the same sketch" % (radius, count))
    # a formula on the tab's width: it becomes a reference too, and the answer says so
    _tab_case("tab R2 4 corners, the width a formula (AI)", TAB_CORNERS, 2.0, "AI", formula=True)
    held_at_the_limit()


def held_at_the_limit():
    """R3 typed in the Fillet tool on the tab's 4 corners: held at the largest that fits, R2.
    Nobody asked for R2 here: the tab's dimensions keep driving and the radius follows them (a
    reference), as before this round; nothing flagged."""
    tag = "tab R3 typed, held at R2 (tool)"
    sk = _new_sketch("FilletTabHeld")
    _tab(sk)
    dof = sk.DoF
    dims = _dims(sk)
    answer = _tool_fillet(sk, TAB_CORNERS, 3.0)
    _print(not answer["is_error"] and answer.get("held") == 2.0,
           "%s: made at R2 exactly (%s, held %r)" % (tag, answer["text"], answer.get("held")))
    _healthy(sk, tag, dof)
    _print(all(abs(g.Radius - 2.0) < EXACT for _i, g in _arcs(sk)), "%s: every arc is R2" % tag)
    _print(_dims(sk) == dims, "%s: every dimension is still there" % tag)
    _print(all(c.Driving for c in sk.Constraints if c.Type in DIMS),
           "%s: the tab's dimensions keep driving" % tag)
    radii = [c for c in sk.Constraints if c.Type == "Radius"]
    _print(len(radii) == 1 and not radii[0].Driving,
           "%s: the radius follows them (a reference) %s" % (tag, [(c.Value, c.Driving) for c in radii]))
    _print(not _construction_lines(sk), "%s: no construction line left" % tag)
    App.closeDocument(App.ActiveDocument.Name)


def whole_profile():
    """Luca's whole shape: every corner of the 60 x 220 profile with its tab at R2 at once."""
    corners = [list(p) for p in TAB]
    done = {}
    for how in ("AI", "tool"):
        tag = "the whole profile, 8 corners R2 (%s)" % how
        done[how] = _tab_case(tag, corners, 2.0, how)
    _print(done["AI"] == done["tool"], "the whole profile: the AI and the tool give the same sketch")


# == free: used-up sides with no Horizontal / Vertical ========================================
def _free_case(tag, make, corners, radius, stays=(), how="AI"):
    """make(sk) draws the shape; stays: words the answer must say (a line that stays and why);
    none: no construction line may be left."""
    sk = _new_sketch("FilletFree")
    make(sk)
    App.ActiveDocument.recompute()
    dof = sk.DoF
    _healthy(sk, tag + " before", dof)
    dims = _dims(sk)
    if how == "AI":
        answer = _ai_fillet(sk, corners, radius)
    else:
        answer = _tool_fillet(sk, corners, radius)
    text = answer["text"]
    _print(not answer["is_error"], "%s: made (%s)" % (tag, text))
    _healthy(sk, tag, dof)
    arcs = _arcs(sk)
    _print(len(arcs) == len(corners) and all(abs(g.Radius - radius) < 1e-6 for _i, g in arcs),
           "%s: %d arcs of R%g %s" % (tag, len(corners), radius, [g.Radius for _i, g in arcs]))
    _print(_dims(sk) == dims, "%s: every dimension is still there %s" % (tag, _dims(sk)))
    legs = _construction_lines(sk)
    if stays:
        _print(len(legs) >= 1, "%s: the line that must stay is a construction line %s" % (tag, legs))
        for words in stays:
            _print(words in text, "%s: the answer says why: %r in %r" % (tag, words, text))
    else:
        _print(not legs, "%s: no construction line left %s" % (tag, legs))
        _print("stays as a construction line" not in text, "%s: nothing said to stay" % tag)
    points = [i for i, g in enumerate(sk.Geometry) if g.TypeId == POINT]
    App.closeDocument(App.ActiveDocument.Name)
    return points


def free():
    # the verifier's case: the tab as an AI polyline (Coincident only)
    def polyline(sk):
        _outline(sk, TAB)  # (as the AI's create_sketch draws a polyline: Coincident only)

    for how in ("AI", "tool"):
        _free_case("polyline tab R2 4 corners (%s)" % how, polyline, TAB_CORNERS, 2.0, how=how)
        _free_case("polyline tab R2 2 top corners (%s)" % how, polyline, TAB_CORNERS[:2], 2.0,
                   how=how)
    # an AI polygon left free (Coincident only): R = 5 / tan(30 deg) uses its 10 mm sides up
    hexagon = [[round(10 * math.cos(math.radians(60 * k)), 9) + 0.0,
                round(10 * math.sin(math.radians(60 * k)), 9) + 0.0] for k in range(6)]
    full = 5.0 / math.tan(math.radians(30))

    def ai_polygon(sk):
        _call("add_to_sketch", {"sketch": sk.Name, "dimensions": "none",
                                "geometry": [{"polygon": {"center": [0, 0], "radius": 10,
                                                          "sides": 6}}]})

    _free_case("AI hexagon, 3 corners using sides up", ai_polygon, hexagon[:3], full)
    _free_case("AI hexagon, every corner (a round of 6 arcs)", ai_polygon, hexagon, full)
    # a side Parallel to another line: it stays, and says why
    pts = [(0, 0), (40, 0), (50, 10), (10, 10)]

    def parallelogram(sk):
        _outline(sk, pts)
        sk.addConstraint(Sketcher.Constraint("Parallel", 1, 3))

    side = math.hypot(10, 10)
    r = side / (math.tan(math.radians(22.5)) + math.tan(math.radians(67.5)))
    _free_case("a side Parallel to another line", parallelogram, [[40, 0], [50, 10]], r,
               stays=("stays as a construction line", "parallel to curve 3"))

    # a Fission polygon (equal sides, corners on a construction circle): its old corner stays
    # on the circle, so the used-up side keeps it in line
    def tool_polygon(sk):
        from fission180 import sketch_polygon

        sketch_polygon.add_polygon(sk, 6, V(0, 0, 0), V(10, 0, 0), False)
        sk.solve()

    sk = _new_sketch("FilletPolygonTool")
    tool_polygon(sk)
    App.ActiveDocument.recompute()
    answer = _ai_fillet(sk, hexagon[:2], full)
    text = answer["text"]
    _print(not answer["is_error"], "Fission polygon, 2 corners: made (%s)" % text)
    code = sk.solve()
    _print(code == 0 and not _flagged(sk), "Fission polygon: nothing flagged %s" % _flagged(sk))
    legs = _construction_lines(sk)
    _print(len(legs) == 1 and "stays as a construction line" in text and "lies on curves" in text
           and "6" in text.split("lies on curves")[-1][:12],
           "Fission polygon: the side holding the corner on its circle stays, and says why %s"
           % legs)
    App.closeDocument(App.ActiveDocument.Name)


def main():
    for case in (tab, whole_profile, free):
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
    print("fillet tab done %d" % _checks["n"], flush=True)
