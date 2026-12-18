# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch pattern can be edited after OK, and copies of splines and ellipses follow their
original: run in real FreeCAD without a window (Fission180Tests/unit/
test_sketch_pattern_edit_freecad.py runs it). The known issue (up to 0.1.0-beta.4.5.0): "A sketch
pattern cannot be edited after OK ... Copies of splines and ellipses are placed but not tied."

Each case makes a pattern with the tool's own build (as OK does: one undo step), then edits
it the way the dialog does after a double-click on a copy (the tool started on the pattern's
record: sketch_pattern_tool._load, then OK: build) and checks: where every copy is, that
copies of instances still made keep their geometry id (what was tied to them stays tied),
that the sketch is solved with no redundant or conflicting constraint and no more degrees of
freedom than before the pattern, that Ctrl+Z takes an edit back whole, that a dimension of
the original moves every copy, and that a saved and reopened design can still be edited.
A sketch saved before patterns were kept (no record) stays as it is.
Prints "pattern edit check OK|BAD <what>" per check and "pattern edit check done <n>".
"""

import math
import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

from fission180 import sketch_explain
from fission180 import sketch_pattern_core as core
from fission180 import sketch_pattern_record as records
from fission180 import sketch_pattern_tool as tools
from fission180.ai.actions import sketch_actions as sa

V = App.Vector
TOL = 1e-6
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("pattern edit check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _new(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc, doc.addObject("Sketcher::SketchObject", "Sketch")


def _dof(sk):
    sk.solve()
    return int(sk.getDoF() if hasattr(sk, "getDoF") else sk.DoF)


def _clean(sk, what):
    code = sk.solve()
    _print(
        code == 0 and not sk.RedundantConstraints and not sk.ConflictingConstraints,
        "%s: solved (%d), redundant %s, conflicting %s"
        % (what, code, list(sk.RedundantConstraints), list(sk.ConflictingConstraints)),
    )


def _square(sk, x, y, size):
    """A square, corners joined, level / upright, one side and its place dimensioned:
    fully constrained."""
    pts = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
    first = sk.GeometryCount
    for k in range(4):
        a, b = pts[k], pts[(k + 1) % 4]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
    cons = [
        Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % 4, 1) for k in range(4)
    ]
    cons += [
        Sketcher.Constraint("Horizontal", first),
        Sketcher.Constraint("Horizontal", first + 2),
        Sketcher.Constraint("Vertical", first + 1),
        Sketcher.Constraint("Vertical", first + 3),
        Sketcher.Constraint("Equal", first, first + 1),
        Sketcher.Constraint("DistanceX", first, 1, first, 2, size),
        Sketcher.Constraint("DistanceX", -1, 1, first, 1, x),
        Sketcher.Constraint("DistanceY", -1, 1, first, 1, y),
    ]
    sk.addConstraint(cons)
    return list(range(first, first + 4)), len(sk.Constraints) - 3  # (the size dimension)


class _Circular(tools.SketchCircularPattern):
    def center_point(self):
        if self.center is None:
            return None
        geo, pos = self.center
        if geo == -1 and pos == 1:
            return (0.0, 0.0)
        p = self.sketch.getPoint(geo, pos)
        return (p.x, p.y)


def _defaults(cls):
    probe = object.__new__(cls)
    cls._defaults(probe)
    return probe


def _tool(cls, sk, **attrs):
    probe = _defaults(cls)
    base = {
        "objects": [],
        "values": dict(probe.values),
        "suppressed": set(),
        "typed": set(),
        "edit": None,
        "field": tools.OBJECTS,
        "title": cls.title,
    }
    if hasattr(probe, "directions"):
        base["directions"] = dict(probe.directions)
    if hasattr(probe, "center"):
        base["center"] = None
    base.update(attrs)
    return sa._tool(cls, sk, **base)


def _ok(tool, name):
    """OK: the pattern made (or the edit applied) in one undo step, as DrawTool.make."""
    sk, doc = tool.sketch, tool.doc
    tool.moves_now = core.unique_moves(type(tool).moves(tool))
    tool.suppressed = {i for i in tool.suppressed if i < len(tool.moves_now)}
    doc.openTransaction(name)
    shape = type(tool).build(tool, False) or []
    if shape:
        sketch_explain.add_checked(sk, shape)
    sk.solve()
    doc.commitTransaction()
    doc.recompute()
    return tool


def _make(cls, sk, name="Pattern", **attrs):
    return _ok(_tool(cls, sk, **attrs), name)


def _edit(cls, sk, geo, name="Edit", **values):
    """A double-click on copy `geo`, values typed, OK."""
    found = records.record_at(sk, geo)
    if found is None:
        return None
    tool = _tool(cls, sk)
    tool._load(*found)
    for key, value in values.items():
        if key == "suppressed":
            tool.suppressed = set(value)
        else:
            tool.values[key] = value
    return _ok(tool, name)


def _copies(sk, record_index=0):
    """{instance: [indices]} of a pattern's copies now."""
    record = records.records(sk)[record_index]
    return records.resolve(sk, record)["instances"]


def _start(sk, geo):
    p = sk.Geometry[geo].StartPoint
    return (p.x, p.y)


def _near(a, b, tol=TOL):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


# -- the cases ----------------------------------------------------------------------------------
def rectangular_quantity():
    """A fully constrained 10 mm square, Rectangular Pattern 4 along X over 60 mm (Extent);
    edit to 6, then back to 4; a line drawn from a copy's corner stays on it; Ctrl+Z."""
    doc, sk = _new("PatternEditRect")
    square, size_dim = _square(sk, 0.0, 0.0, 10.0)
    dof0 = _dof(sk)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=4, distance=60.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square), values=values)
    items = records.records(sk)
    _print(len(items) == 1 and items[0]["kind"] == "rectangular", "rect: the pattern is kept")
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2], "rect: 3 copies (%s)" % sorted(copies))
    _print(_dof(sk) == dof0, "rect: DoF %d stays %d" % (_dof(sk), dof0))
    first_ids = {k: [sk.getGeometryId(g) for g in geos] for k, geos in copies.items()}
    # a line of the user's from the corner of copy 1 (instance 0)
    corner = copies[0][0]
    p = sk.Geometry[corner].StartPoint
    line = sk.addGeometry(Part.LineSegment(p, V(p.x, p.y - 15, 0)), False)
    sk.addConstraint(Sketcher.Constraint("Coincident", line, 1, corner, 1))
    _clean(sk, "rect: a line from a copy's corner")

    _edit(tools.SketchRectangularPattern, sk, copies[1][2], quantity=6)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3, 4], "rect: edited to 6: 5 copies (%s)" % sorted(copies))
    ok = all(
        _near(_start(sk, copies[k][0]), (12.0 * (k + 1), 0.0)) for k in copies
    )
    _print(ok, "rect 6: the copies 12 mm apart (extent 60 / 5)")
    kept = all(
        [sk.getGeometryId(g) for g in copies[k]] == first_ids[k] for k in (0, 1, 2)
    )
    _print(kept, "rect 6: the first 3 copies keep their curves (ids)")
    end = sk.Geometry[line].StartPoint
    _print(_near((end.x, end.y), (12.0, 0.0)), "rect 6: the user's line followed its copy's corner")
    _print(_dof(sk) == dof0 + 2, "rect 6: DoF %d (the user's line's own 2 free)" % _dof(sk))
    _clean(sk, "rect 6")

    _edit(tools.SketchRectangularPattern, sk, copies[4][0], quantity=4)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2], "rect: back to 4: 3 copies")
    ok = all(_near(_start(sk, copies[k][0]), (20.0 * (k + 1), 0.0)) for k in copies)
    _print(ok, "rect 4: the copies 20 mm apart again")
    _print(
        all([sk.getGeometryId(g) for g in copies[k]] == first_ids[k] for k in copies),
        "rect 4: the same 3 copies (ids)",
    )
    _print(len(sk.Geometry) == 4 + 12 + 1, "rect 4: no curve left behind (%d)" % len(sk.Geometry))
    _clean(sk, "rect 4")

    # Ctrl+Z takes the edit back whole: 6 again
    doc.undo()
    sk.solve()
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3, 4], "rect: Ctrl+Z: 5 copies again")
    count = len(sk.Geometry)
    _print(count == 4 + 20 + 1, "rect: Ctrl+Z: their curves back (%d)" % count)
    doc.redo()
    sk.solve()
    _print(sorted(_copies(sk)) == [0, 1, 2], "rect: Ctrl+Y: 3 copies")

    # the original's dimension moves every copy
    sk.setDatum(size_dim, App.Units.Quantity("14 mm"))
    sk.solve()
    copies = _copies(sk)
    lengths = [sk.Geometry[copies[k][0]].length() for k in copies]
    _print(all(abs(x - 14.0) < TOL for x in lengths), "rect: copies follow the original's size")
    _clean(sk, "rect: original resized")

    # suppression: leave copy 2 out, then bring it back
    _edit(tools.SketchRectangularPattern, sk, copies[0][0], suppressed=[1])
    copies = _copies(sk)
    _print(sorted(copies) == [0, 2], "rect: copy 2 left out (%s)" % sorted(copies))
    _print(records.records(sk)[0]["suppressed"] == [1], "rect: the left-out copy is kept")
    _clean(sk, "rect: suppressed")
    App.closeDocument(doc.Name)


def circular_quantity():
    """A circle r 3 at (20, 0) turned about the origin, Full 4; edit to 6; its radius
    dimension moves every copy."""
    doc, sk = _new("PatternEditCirc")
    c = sk.addGeometry(Part.Circle(V(20, 0, 0), V(0, 0, 1), 3.0), False)
    sk.addConstraint(
        [
            Sketcher.Constraint("Radius", c, 3.0),
            Sketcher.Constraint("DistanceX", -1, 1, c, 3, 20.0),
            Sketcher.Constraint("PointOnObject", c, 3, -1),
        ]
    )
    radius = len(sk.Constraints) - 3
    dof0 = _dof(sk)
    values = dict(_defaults(_Circular).values, quantity=4)
    _make(_Circular, sk, objects=[c], values=values, center=(-1, 1))
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2], "circ: 3 copies")
    _print(_dof(sk) == dof0, "circ: DoF stays %d (%d)" % (dof0, _dof(sk)))
    _edit(_Circular, sk, copies[2][0], quantity=6)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3, 4], "circ: edited to 6: 5 copies")
    ok = True
    for k, geos in copies.items():
        want = core.rotate((20.0, 0.0), (0.0, 0.0), 60.0 * (k + 1))
        got = sk.Geometry[geos[0]].Center
        ok = ok and _near((got.x, got.y), want)
    _print(ok, "circ 6: the copies every 60 deg")
    _print(_dof(sk) == dof0, "circ 6: DoF stays %d (%d)" % (dof0, _dof(sk)))
    spokes = records.resolve(sk, records.records(sk)[0])["spokes"]
    _print(len(spokes) == 6, "circ 6: a hidden spoke per copy and the original (%d)" % len(spokes))
    _clean(sk, "circ 6")
    sk.setDatum(radius, App.Units.Quantity("4 mm"))
    sk.solve()
    radii = [sk.Geometry[g[0]].Radius for g in _copies(sk).values()]
    _print(all(abs(r - 4.0) < TOL for r in radii), "circ: copies follow the radius")
    _edit(_Circular, sk, _copies(sk)[0][0], quantity=3)
    _print(sorted(_copies(sk)) == [0, 1], "circ: back to 3: 2 copies")
    spokes = records.resolve(sk, records.records(sk)[0])["spokes"]
    _print(len(spokes) == 3, "circ 3: the old spokes are gone (%d left)" % len(spokes))
    _clean(sk, "circ 3")
    App.closeDocument(doc.Name)


def _spline(sk, poles):
    sp = Part.BSplineCurve()
    sp.buildFromPoles([V(x, y, 0) for x, y in poles])
    g = sk.addGeometry(sp, False)
    sk.exposeInternalGeometry(g)
    return g


def _control_circles(sk, geo):
    from fission180 import sketch_pattern_ties as pties

    return pties.helpers_of(sk, geo)


def spline_follows():
    """A spline (4 poles), Rectangular Pattern 3 along X: tied (DoF unchanged); moving a
    pole of the original moves that pole of every copy."""
    doc, sk = _new("PatternEditSpline")
    s = _spline(sk, [(0, 0), (5, 8), (12, -3), (18, 4)])
    dof0 = _dof(sk)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=60.0)
    tool = _make(tools.SketchRectangularPattern, sk, objects=[s], values=values)
    _print(not tool.untied, "spline: tied (untied %s)" % tool.untied)
    _print(_dof(sk) == dof0, "spline: DoF stays %d (%d)" % (dof0, _dof(sk)))
    _clean(sk, "spline")
    circles = _control_circles(sk, s)
    pole = circles[("BSplineControlPoint", 1)]
    sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, pole, 3, 12.0))
    sk.solve()
    copies = _copies(sk)
    ok = True
    for k, geos in copies.items():
        poles = sk.Geometry[geos[0]].getPoles()
        ok = ok and abs(poles[1].y - 12.0) < 1e-5 and abs(poles[1].x - (5 + 30.0 * (k + 1))) < 1e-5
    _print(ok, "spline: the copies' pole 2 followed the original's to y 12")
    _clean(sk, "spline: pole moved")
    # edit: 3 -> 5, the copies are splines tied the same way
    _edit(tools.SketchRectangularPattern, sk, _copies(sk)[0][0], quantity=5)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3], "spline: edited to 5: 4 copies")
    _print(_dof(sk) == dof0 - 1, "spline 5: DoF %d (one less: the pole's dimension)" % _dof(sk))
    ok = all(
        abs(sk.Geometry[geos[0]].getPoles()[1].x - (5 + 15.0 * (k + 1))) < 1e-5
        for k, geos in copies.items()
    )
    _print(ok, "spline 5: the copies 15 mm apart")
    _clean(sk, "spline 5")
    App.closeDocument(doc.Name)


def ellipse_follows():
    """An ellipse with its axes, Circular Pattern Full 3 about the origin: tied; changing
    the original's size and turning it moves every copy the same way. An arc of an ellipse
    the same, its ends too."""
    doc, sk = _new("PatternEditEllipse")
    e = sk.addGeometry(Part.Ellipse(V(30, 0, 0), 6, 3), False)
    sk.exposeInternalGeometry(e)
    arc = sk.addGeometry(
        Part.ArcOfEllipse(Part.Ellipse(V(0, 30, 0), 5, 2), 0.3, 2.2), False
    )
    sk.exposeInternalGeometry(arc)
    dof0 = _dof(sk)
    values = dict(_defaults(_Circular).values, quantity=3)
    tool = _make(_Circular, sk, objects=[e, arc], values=values, center=(-1, 1))
    _print(not tool.untied, "ellipse: tied (untied %s)" % tool.untied)
    _print(_dof(sk) == dof0, "ellipse: DoF stays %d (%d)" % (dof0, _dof(sk)))
    _clean(sk, "ellipse")
    # the original's major axis: one end dragged by a dimension
    major = _control_circles(sk, e)[("EllipseMajorDiameter", 0)]
    sk.addConstraint(Sketcher.Constraint("Distance", major, 9.0))
    sk.solve()
    copies = _copies(sk)
    want = sk.Geometry[e]
    ok = True
    for k, geos in copies.items():
        got = sk.Geometry[geos[0]]
        centre = core.rotate((want.Center.x, want.Center.y), (0, 0), 120.0 * (k + 1))
        ok = ok and abs(got.MajorRadius - want.MajorRadius) < 1e-5
        ok = ok and abs(got.MinorRadius - want.MinorRadius) < 1e-5
        ok = ok and _near((got.Center.x, got.Center.y), centre, 1e-5)
    _print(ok, "ellipse: the copies follow the original's new size (major %.3f)" % want.MajorRadius)
    arc_now = sk.Geometry[arc]
    ok = True
    for k, geos in copies.items():
        got = sk.Geometry[geos[1]]
        for a, b in ((arc_now.StartPoint, got.StartPoint), (arc_now.EndPoint, got.EndPoint)):
            ok = ok and _near(core.rotate((a.x, a.y), (0, 0), 120.0 * (k + 1)), (b.x, b.y), 1e-5)
    _print(ok, "ellipse: the copies of the arc of an ellipse have their ends where they belong")
    _clean(sk, "ellipse: resized")
    App.closeDocument(doc.Name)


def saved_and_reopened():
    """Save, close, open: the pattern can still be edited."""
    doc, sk = _new("PatternEditSaved")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=40.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square), values=values)
    ids = {k: [sk.getGeometryId(g) for g in geos] for k, geos in _copies(sk).items()}
    path = os.path.join(tempfile.mkdtemp(), "pattern_edit.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    sk = doc.getObject("Sketch")
    _print(len(records.records(sk)) == 1, "saved: the pattern is still there")
    again = {k: [sk.getGeometryId(g) for g in geos] for k, geos in _copies(sk).items()}
    _print(again == ids, "saved: its copies found by id")
    _edit(tools.SketchRectangularPattern, sk, _copies(sk)[1][0], quantity=5)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3], "saved: edited after reopening: 4 copies")
    ok = all(_near(_start(sk, copies[k][0]), (10.0 * (k + 1), 0.0)) for k in copies)
    _print(ok, "saved: 10 mm apart")
    _clean(sk, "saved: edited")
    App.closeDocument(doc.Name)


def old_design_unchanged():
    """A pattern saved before patterns were kept: nothing to edit, the copies as they were."""
    doc, sk = _new("PatternEditOld")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=40.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square), values=values)
    sk.removeProperty(records.PROPERTY)  # (as a design saved by 0.1.0-beta.4.4.2 is)
    geometry = [g.copy() for g in sk.Geometry]
    count = len(sk.Constraints)
    copy = len(square)
    _print(records.record_at(sk, copy) is None, "old: a copy has no pattern to edit")
    _print(not tools.editable(sk, copy), "old: Edit Pattern does not offer it")
    sk.solve()
    same = len(sk.Geometry) == len(geometry) and len(sk.Constraints) == count
    _print(same, "old: the sketch is as it was")
    App.closeDocument(doc.Name)


def main():
    for case in (
        rectangular_quantity,
        circular_quantity,
        spline_follows,
        ellipse_follows,
        saved_and_reopened,
        old_design_unchanged,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("pattern edit check done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
