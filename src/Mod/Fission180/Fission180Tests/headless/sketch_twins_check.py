# SPDX-License-Identifier: LGPL-2.1-or-later
"""No twin curves, no construction legs, no stubs: run in real FreeCAD without a window
(Fission180Tests/unit/test_sketch_twins_freecad.py runs it). Luca's sketch, 2026-12-15: lines
0 and 4 were one line twice ((50,0)-(100,0)), construction lines 7/11, 8/12, 9/14, 10/13 and
normal/construction pairs 25/28, 26/27 too; fillets at the top asked for R2 came out R1.980075
(1 % of a shared side kept back) with 0.02-0.04 mm stub lines and a hair of drift.

Each case builds a shape like his (an outline about 100 wide, its top at y = 220, a 4 mm tab
or 2 mm step on top, a centreline) with Fission 180's own tools as a click runs them (the
fillet's radius held as the panel holds it: SketchFillet.held; Mirror's and Chamfer's build;
the rectangle side absorbed as after FreeCAD's rectangle: sketch_used_up.absorb) and checks:
no two curves on one place (identical or overlapping lines, any construction mix), no line
shorter than STUB, no construction line left by a fillet or chamfer, the radius exactly as
asked when it fits, Horizontal kept (no Angle), the sketch solved with no redundant or
conflicting constraint, and no more degrees of freedom than before.
Prints "twins check OK|BAD <what>" per check and "twins check done <n>".
"""

import math

import FreeCAD as App
import Part
import Sketcher

from fission180 import sketch_fillet_tool as ft
from fission180 import sketch_mirror_tool as mt
from fission180 import sketch_used_up as uu
from fission180 import value_limits
from fission180.ai.actions import sketch_actions as sa

V = App.Vector
STUB = 1e-3  # mm: no line shorter than this
EXACT = 1e-9
LINE = "Part::GeomLineSegment"
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("twins check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _new(name):
    doc = App.newDocument(name)
    return doc, doc.addObject("Sketcher::SketchObject", "Sketch")


def _polyline(sk, pts, closed=True):
    """Lines joined end to end, each level or upright one Horizontal / Vertical (as the
    line tool leaves them)."""
    first = sk.GeometryCount
    n = len(pts) if closed else len(pts) - 1
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % len(pts)]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
    cons = [
        Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % n, 1)
        for k in range(n if closed else n - 1)
    ]
    for k in range(n):
        g = sk.Geometry[first + k]
        if abs(g.StartPoint.y - g.EndPoint.y) < 1e-12:
            cons.append(Sketcher.Constraint("Horizontal", first + k))
        elif abs(g.StartPoint.x - g.EndPoint.x) < 1e-12:
            cons.append(Sketcher.Constraint("Vertical", first + k))
    sk.addConstraint(cons)
    return list(range(first, first + n))


def _dof(sk):
    sk.solve()
    return int(sk.getDoF() if hasattr(sk, "getDoF") else sk.DoF)


def _overlap(a, b, tol=1e-6):
    """How much of two lines lies on one another (0: none)."""
    p, d = a.StartPoint, a.EndPoint - a.StartPoint
    n = d.Length
    if n < 1e-12:
        return 0.0
    u = d * (1.0 / n)

    def off(x):
        w = x - p
        return abs(u.x * w.y - u.y * w.x)

    if off(b.StartPoint) > tol or off(b.EndPoint) > tol:
        return 0.0
    t1, t2 = (b.StartPoint - p).dot(u), (b.EndPoint - p).dot(u)
    return max(0.0, min(n, max(t1, t2)) - max(0.0, min(t1, t2)))


def twins(sk):
    """[(i, j)] of curves on one place: lines that overlap, arcs / circles / points that are
    one (any mix of normal and construction)."""
    geos = sk.Geometry
    out = []
    for i in range(len(geos)):
        for j in range(i + 1, len(geos)):
            a, b = geos[i], geos[j]
            if a.TypeId != b.TypeId:
                continue
            if a.TypeId == LINE:
                if _overlap(a, b) > 1e-6:
                    out.append((i, j))
            elif a.TypeId == "Part::GeomPoint":
                if math.hypot(a.X - b.X, a.Y - b.Y) < 1e-6:
                    out.append((i, j))
            elif a.TypeId in ("Part::GeomArcOfCircle", "Part::GeomCircle"):
                same = (a.Center - b.Center).Length < 1e-6 and abs(a.Radius - b.Radius) < 1e-6
                if same and a.TypeId == "Part::GeomArcOfCircle":
                    same = (a.StartPoint - b.StartPoint).Length < 1e-6 and (
                        a.EndPoint - b.EndPoint
                    ).Length < 1e-6
                if same:
                    out.append((i, j))
    return out


def _healthy(sk, tag, dof_before=None):
    code = sk.solve()
    _print(code == 0, "%s: the sketch solves (code %s)" % (tag, code))
    _print(
        not sk.RedundantConstraints and not sk.ConflictingConstraints,
        "%s: no redundant %s or conflicting %s constraint"
        % (tag, list(sk.RedundantConstraints), list(sk.ConflictingConstraints)),
    )
    _print(not twins(sk), "%s: no two curves on one place %s" % (tag, twins(sk)))
    short = [
        (i, round((g.EndPoint - g.StartPoint).Length, 9))
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == LINE and (g.EndPoint - g.StartPoint).Length < STUB
    ]
    _print(not short, "%s: no line shorter than %g mm %s" % (tag, STUB, short))
    angles = [i for i, c in enumerate(sk.Constraints) if c.Type == "Angle"]
    _print(not angles, "%s: no Angle constraint %s" % (tag, angles))
    if dof_before is not None:
        dof = _dof(sk)
        _print(
            dof <= dof_before,
            "%s: degrees of freedom %d, not more than %d before" % (tag, dof, dof_before),
        )


def _level_kept(sk, tag):
    """Every level normal line is Horizontal, every upright one Vertical."""
    have = {
        (c.Type, c.First)
        for c in sk.Constraints
        if c.Type in ("Horizontal", "Vertical") and c.FirstPos == 0 and c.Second == -2000
    }
    missing = []
    for i, g in enumerate(sk.Geometry):
        if g.TypeId != LINE or sk.getConstruction(i):
            continue
        d = g.EndPoint - g.StartPoint
        if abs(d.y) < 1e-9 and ("Horizontal", i) not in have:
            missing.append(i)
        elif abs(d.x) < 1e-9 and ("Vertical", i) not in have:
            missing.append(i)
    _print(not missing, "%s: level / upright lines keep Horizontal / Vertical %s" % (tag, missing))


def _no_legs(sk, tag, centreline=None):
    """No construction line but the centreline (its x) is left."""
    legs = [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == LINE
        and sk.getConstruction(i)
        and not (
            centreline is not None
            and abs(g.StartPoint.x - centreline) < 1e-9
            and abs(g.EndPoint.x - centreline) < 1e-9
        )
    ]
    _print(not legs, "%s: no construction line left behind %s" % (tag, legs))


def _radii(sk, r, tag):
    arcs = [g.Radius for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    _print(
        bool(arcs) and all(abs(x - r) <= EXACT for x in arcs),
        "%s: every arc R%g exactly %s" % (tag, r, arcs),
    )
    dims = [c.Value for c in sk.Constraints if c.Type == "Radius"]
    _print(dims == [r], "%s: the Radius dimension is %g exactly %s" % (tag, r, dims))


def _fillet(sk, points, r):
    """The panel's fillet: the radius held as the FILLET panel holds it, then OK's build."""
    corners = []
    for p in points:
        picks = sa._corner(sk, p, "fillet")
        corners.append((picks, [ft.middle(sk.Geometry[g]) for g in picks]))
    tool = sa._tool(
        ft.SketchFillet,
        sk,
        corners=corners,
        radius=float(r),
        typed=True,
        chosen=True,
        limits=value_limits.Limiter(),
        _largest={},
        note="",
    )
    held = tool.held()
    tool._make_radius = held
    doc = sk.Document
    doc.openTransaction("Fillet")
    ft.SketchFillet.build(tool, False)
    sk.solve()
    doc.commitTransaction()
    return held, tool.note


TAB = [(0, 0), (100, 0), (100, 220), (60, 220), (60, 224), (40, 224), (40, 220), (0, 220)]
STEP = [(0, 0), (100, 0), (100, 220), (60, 220), (60, 222), (40, 222), (40, 220), (0, 220)]
TAB_CORNERS = [(60, 220), (60, 224), (40, 224), (40, 220)]


def case_shared_sides():
    """R2 at the four corners of a 4 mm tab: two fillets share each side and use it up."""
    tag = "R2 on a 4 mm tab"
    doc, sk = _new("TwinsShared")
    _polyline(sk, TAB)
    before = _dof(sk)
    held, note = _fillet(sk, TAB_CORNERS, 2.0)
    _print(
        held == 2.0, "%s: the radius is held at 2 exactly, not 1.98 (%r, %s)" % (tag, held, note)
    )
    _radii(sk, 2.0, tag)
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    _level_kept(sk, tag)
    tops = [g for g in sk.Geometry if g.TypeId == LINE and abs(g.StartPoint.y - 224) < 1e-9]
    _print(
        len(tops) == 1
        and abs(tops[0].StartPoint.y - 224.0) < EXACT
        and abs(tops[0].EndPoint.y - 224.0) < EXACT,
        "%s: the top stays at y = 224 exactly" % tag,
    )
    # the shape follows its radius (nothing dropped that held it)
    index = [i for i, c in enumerate(sk.Constraints) if c.Type == "Radius"][0]
    sk.setDatum(index, App.Units.Quantity("1.5 mm"))
    code = sk.solve()
    arcs = [g.Radius for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    _print(
        code == 0 and all(abs(x - 1.5) < 1e-9 for x in arcs),
        "%s: the radius dimension still drives every arc" % tag,
    )
    App.closeDocument(doc.Name)


def case_too_big_on_shared_sides():
    tag = "R3 asked on a 4 mm tab"
    doc, sk = _new("TwinsOverrun")
    _polyline(sk, TAB)
    before = _dof(sk)
    held, note = _fillet(sk, TAB_CORNERS, 3.0)
    _print(held == 2.0, "%s: held at the exact limit 2 (%r)" % (tag, held))
    _print("limited to 2" in note, "%s: the panel says so (%r)" % (tag, note))
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    App.closeDocument(doc.Name)


def case_whole_side():
    """R2 at the top corners of a 2 mm step: each fillet uses its side up alone."""
    tag = "R2 on a 2 mm step"
    doc, sk = _new("TwinsWhole")
    _polyline(sk, STEP)
    before = _dof(sk)
    held, _note = _fillet(sk, [(60, 222), (40, 222)], 2.0)
    _print(held == 2.0, "%s: the radius is 2 exactly (%r)" % (tag, held))
    _radii(sk, 2.0, tag)
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    _level_kept(sk, tag)
    App.closeDocument(doc.Name)


def case_room():
    """R2 where the lines are long enough: nothing taken whole, R2 exactly."""
    tag = "R2 at the outline's corners"
    doc, sk = _new("TwinsRoom")
    _polyline(sk, TAB)
    before = _dof(sk)
    held, note = _fillet(sk, [(100, 220), (0, 220), (0, 0), (100, 0)], 2.0)
    _print(held == 2.0 and not note, "%s: R2 as asked, no note (%r, %r)" % (tag, held, note))
    _radii(sk, 2.0, tag)
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    _level_kept(sk, tag)
    App.closeDocument(doc.Name)


def case_ai_fillet():
    tag = "the AI's fillet R2 on a 4 mm tab"
    doc, sk = _new("TwinsAI")
    _polyline(sk, TAB)
    before = _dof(sk)
    sa._fillet(sk, {"points": [list(p) for p in TAB_CORNERS], "radius": 2.0}, False)
    _radii(sk, 2.0, tag)
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    App.closeDocument(doc.Name)


def case_chamfer_whole_side():
    tag = "chamfer 2 on a 2 mm step"
    doc, sk = _new("TwinsChamfer")
    _polyline(sk, STEP)
    before = _dof(sk)
    sa._chamfer(sk, {"points": [[60, 222]], "distance": 2.0}, False)
    _healthy(sk, tag, before)
    _no_legs(sk, tag)
    App.closeDocument(doc.Name)


def _freecad_rectangle(sk, c1, c3):
    """FreeCAD's 2-point rectangle as its tool leaves it: c1 -> c2 -> c3 -> c4, joined,
    level and upright."""
    c2, c4 = (c3[0], c1[1]), (c1[0], c3[1])
    return _polyline(sk, [c1, c2, c3, c4])


def _absorbed(sk, first):
    doc = sk.Document
    doc.openTransaction("Inferred Constraints")
    _follow, count = uu.absorb(sk, list(range(first, sk.GeometryCount)))
    sk.solve()
    doc.commitTransaction()
    return count


def case_rectangle_on_an_edge():
    """A tab rectangle drawn with its bottom on the outline's top edge (its first corner
    snapped onto the edge, as FreeCAD's rectangle ties it)."""
    tag = "a rectangle side on the top edge"
    doc, sk = _new("TwinsRectEdge")
    _polyline(sk, [(0, 0), (100, 0), (100, 220), (0, 220)])
    first = sk.GeometryCount
    _freecad_rectangle(sk, (40, 220), (60, 224))
    sk.addConstraint(Sketcher.Constraint("PointOnObject", first, 1, 2))
    before = _dof(sk)
    _print(bool(twins(sk)), "%s: (the rectangle made a twin before)" % tag)
    _print(_absorbed(sk, first) == 1, "%s: its bottom side went onto the edge" % tag)
    _healthy(sk, tag, before)
    App.closeDocument(doc.Name)


def case_rectangle_twin():
    """Luca's lines 0 and 4: a rectangle drawn under the bottom (50,0)-(100,0) of another, its
    corners snapped onto that edge's ends."""
    tag = "a rectangle sharing a whole side"
    doc, sk = _new("TwinsRectTwin")
    _polyline(sk, [(50, 0), (100, 0), (100, 220), (50, 220)])
    first = sk.GeometryCount
    _freecad_rectangle(sk, (50, 0), (100, -30))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", first, 1, 0, 1),
            Sketcher.Constraint("Coincident", first + 1, 1, 0, 2),
        ]
    )
    sk.solve()
    _print(
        bool(sk.RedundantConstraints),
        "%s: (the twin was redundant before %s)" % (tag, list(sk.RedundantConstraints)),
    )
    before = _dof(sk)
    _print(_absorbed(sk, first) == 1, "%s: the shared side is one line" % tag)
    _healthy(sk, tag, before)
    App.closeDocument(doc.Name)


def case_three_point_rectangle():
    from fission180 import sketch_build

    tag = "a 3-point rectangle on the top edge"
    doc, sk = _new("TwinsRect3")
    _polyline(sk, [(0, 0), (100, 0), (100, 220), (0, 220)])
    first = sk.GeometryCount
    shape = sketch_build.add_rectangle_3point(sk, [(60, 220), (40, 220), (40, 230), (60, 230)])
    sk.addConstraint(Sketcher.Constraint("Distance", shape["edge"], 20.0))
    sk.addConstraint(Sketcher.Constraint("PointOnObject", shape["edge"], 1, 2))
    before = _dof(sk)
    _print(_absorbed(sk, first) == 1, "%s: its first side went onto the edge" % tag)
    _healthy(sk, tag, before)
    dims = [c.Value for c in sk.Constraints if c.Type == "Distance"]
    _print(dims == [20.0], "%s: its typed length is kept %s" % (tag, dims))
    App.closeDocument(doc.Name)


def _mirror(sk, objects, line):
    from fission180 import sketch_explain

    tool = sa._tool(mt.SketchMirror, sk, mirror_line=line, objects=list(objects))
    ties = mt.SketchMirror.build(tool, False)
    sketch_explain.add_checked(sk, ties)
    sk.solve()
    return tool


def case_mirror_symmetric():
    """Everything of a shape already symmetric about the centreline mirrored about it."""
    tag = "mirror of a symmetric shape"
    doc, sk = _new("TwinsMirror")
    _polyline(sk, [(50, 0), (100, 0), (100, 220), (50, 220)])  # 0-3, symmetric about x = 75
    centre = sk.addGeometry(Part.LineSegment(V(75, -10, 0), V(75, 230, 0)), True)
    sk.addConstraint(Sketcher.Constraint("Vertical", centre))
    shown = sk.addGeometry(Part.LineSegment(V(60, 50, 0), V(60, 100, 0)), True)  # construction
    real = sk.addGeometry(Part.LineSegment(V(90, 50, 0), V(90, 100, 0)), False)  # its image
    point = sk.addGeometry(Part.Point(V(75, 150, 0)), True)
    circle = sk.addGeometry(Part.Circle(V(75, 180, 0), V(0, 0, 1), 5), False)
    arc = sk.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(75, 200, 0), V(0, 0, 1), 8), math.radians(30), math.radians(150)
        ),
        False,
    )
    before = _dof(sk)
    count = sk.GeometryCount
    tool = _mirror(sk, [0, 1, 2, 3, shown, real, point, circle, arc], centre)
    _print(
        sk.GeometryCount == count and tool.made == [], "%s: no copy made (%s)" % (tag, tool.made)
    )
    _print(
        not sk.getConstruction(shown),
        "%s: the construction line under a normal copy is normal now" % tag,
    )
    _healthy(sk, tag, before)
    App.closeDocument(doc.Name)


def case_mirror_half():
    """A half outline mirrored still gets its copies, joined on the mirror line."""
    tag = "mirror of a half outline"
    doc, sk = _new("TwinsMirrorHalf")
    lines = _polyline(sk, [(75, 0), (100, 0), (100, 220), (75, 220)], closed=False)
    centre = sk.addGeometry(Part.LineSegment(V(75, -10, 0), V(75, 230, 0)), True)
    sk.addConstraint(Sketcher.Constraint("Vertical", centre))
    sk.addConstraint(
        [
            Sketcher.Constraint("PointOnObject", lines[0], 1, centre),
            Sketcher.Constraint("PointOnObject", lines[-1], 2, centre),
        ]
    )
    before = _dof(sk)
    tool = _mirror(sk, lines, centre)
    _print(len(tool.made) == 3, "%s: three copies (%s)" % (tag, tool.made))
    _healthy(sk, tag, before)
    App.closeDocument(doc.Name)


def case_offset_of_a_fixed_level_line():
    tag = "offset of a fixed level line"
    doc, sk = _new("TwinsOffset")
    line = sk.addGeometry(Part.LineSegment(V(0, 220, 0), V(100, 220, 0)), False)
    sk.addConstraint([Sketcher.Constraint("Horizontal", line), Sketcher.Constraint("Block", line)])
    sk.solve()
    sa._offset(sk, {"curves": [line], "distance": 5.0}, False)
    sk.solve()
    kinds = [c.Type for c in sk.Constraints]
    _print(
        "Angle" not in kinds and kinds.count("Horizontal") >= 2,
        "%s: Horizontal, not an Angle %s" % (tag, kinds),
    )
    _healthy(sk, tag)
    App.closeDocument(doc.Name)


def case_luca():
    """His sketch in short: an outline 50..100 wide, a rectangle under its bottom sharing it,
    a tab on top drawn as a rectangle on the top edge, R2 at the tab's top corners, all of
    it mirrored about the centreline at x = 75."""
    tag = "Luca's sketch"
    doc, sk = _new("TwinsLuca")
    _freecad_rectangle(sk, (50, 0), (100, 220))  # 0-3
    first = sk.GeometryCount
    _freecad_rectangle(sk, (50, 0), (100, -30))
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", first, 1, 0, 1),
            Sketcher.Constraint("Coincident", first + 1, 1, 0, 2),
        ]
    )
    _absorbed(sk, first)
    first = sk.GeometryCount
    _freecad_rectangle(sk, (65, 220), (85, 224))
    sk.addConstraint(Sketcher.Constraint("PointOnObject", first, 1, 2))
    _absorbed(sk, first)
    centre = sk.addGeometry(Part.LineSegment(V(75, -40, 0), V(75, 240, 0)), True)
    sk.addConstraint(Sketcher.Constraint("Vertical", centre))
    before = _dof(sk)
    _fillet(sk, [(65, 224), (85, 224)], 2.0)
    _radii(sk, 2.0, tag)
    objects = [
        i
        for i in range(sk.GeometryCount)
        if i != centre and not sk.Geometry[i].TypeId == "Part::GeomPoint"
    ]
    _mirror(sk, objects, centre)
    _healthy(sk, tag, before)
    _no_legs(sk, tag, centreline=75.0)
    App.closeDocument(doc.Name)


def main():
    cases = (
        case_shared_sides,
        case_too_big_on_shared_sides,
        case_whole_side,
        case_room,
        case_ai_fillet,
        case_chamfer_whole_side,
        case_rectangle_on_an_edge,
        case_rectangle_twin,
        case_three_point_rectangle,
        case_mirror_symmetric,
        case_mirror_half,
        case_offset_of_a_fixed_level_line,
        case_luca,
    )
    for case in cases:
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("twins check done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
