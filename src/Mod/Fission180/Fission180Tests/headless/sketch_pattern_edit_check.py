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


def _ids(sk):
    return {k: [sk.getGeometryId(g) for g in geos] for k, geos in _copies(sk).items()}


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


def _forget(sk):
    sk.removeProperty(records.PROPERTY)  # (as a design saved by 0.1.0-beta.4.5.0 is)


def old_design_recognised():
    """A pattern saved before patterns were kept is recognised from its ties (nothing is
    written to the sketch until it is edited), and can be edited; one with a spline (its
    copies were not tied then) is not offered: it stays as it is."""
    doc, sk = _new("PatternEditOld")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=40.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square), values=values)
    _forget(sk)
    count, constraints = len(sk.Geometry), len(sk.Constraints)
    found = records.record_at(sk, len(square))
    ok = found is not None and found[0] is None
    _print(ok, "old: a copy belongs to a recognised pattern")
    if ok:
        got = found[1]["values"]
        _print(got["quantity"] == 3 and abs(got["distance"] - 20.0) < 1e-9,
               "old: Quantity 3, 20 mm (%s)" % got)
    _print(records.PROPERTY not in sk.PropertiesList, "old: nothing written to the sketch")
    same = (len(sk.Geometry), len(sk.Constraints)) == (count, constraints)
    _print(same, "old: the sketch as it was")
    # its ties' distances changed (as many curves and ties as before): read again, not the
    # pattern as it was first recognised (Edit Pattern opened with the old distance, and its
    # OK put the copies back)
    def spread(factor):
        ties = [
            (i, c.Value * factor)
            for i, c in enumerate(sk.Constraints)
            if c.Type == "DistanceX" and abs(c.Value) > 15.0
        ]
        for i, value in ties:
            sk.setDatum(i, App.Units.Quantity("%r mm" % value))
        sk.solve()

    spread(1.5)
    found = records.record_at(sk, len(square))
    got = found[1]["values"] if found is not None else {}
    _print(abs(got.get("distance", 0.0) - 30.0) < 1e-6, "old: 30 mm once its ties say so (%s)" % got)
    spread(1.0 / 1.5)
    _edit(tools.SketchRectangularPattern, sk, len(square), quantity=5)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2, 3], "old: edited to 5: 4 copies")
    ok = all(_near(_start(sk, copies[k][0]), (20.0 * (k + 1), 0.0)) for k in copies)
    _print(ok, "old: 20 mm apart")
    _print(len(sk.Geometry) == 4 + 16, "old: no copy twice (%d curves)" % len(sk.Geometry))
    _clean(sk, "old: edited")
    App.closeDocument(doc.Name)

    # a triangle (its third side tied through the others), turned about the origin
    doc, sk = _new("PatternEditOldTri")
    a = _line(sk, (20, 0), (30, 0))
    b = _line(sk, (30, 0), (25, 8))
    c = _line(sk, (25, 8), (20, 0))
    sk.addConstraint([Sketcher.Constraint("Coincident", a, 2, b, 1),
                      Sketcher.Constraint("Coincident", b, 2, c, 1),
                      Sketcher.Constraint("Coincident", c, 2, a, 1)])
    values = dict(_defaults(_Circular).values, quantity=4)
    _make(_Circular, sk, objects=[a, b, c], values=values, center=(-1, 1))
    _forget(sk)
    found = records.legacy(sk)
    ok = len(found) == 1 and found[0]["kind"] == "circular"
    _print(ok, "old circular: recognised (%d)" % len(found))
    if ok:
        _print(len(found[0]["objects"]) == 3, "old circular: all three sides (the third joined)")
        _print(found[0]["values"]["circular_type"] == "full" and found[0]["values"]["quantity"] == 4,
               "old circular: Full, 4 (%s)" % found[0]["values"])
    _edit(_Circular, sk, 3, quantity=6)
    _print(sorted(_copies(sk)) == [0, 1, 2, 3, 4], "old circular: edited to 6")
    triangles = [g for g in sk.Geometry if g.TypeId == "Part::GeomLineSegment"]
    _print(len(triangles) - len(records.resolve(sk, records.records(sk)[0])["spokes"]) == 18,
           "old circular: 6 triangles, no side left behind")
    _clean(sk, "old circular: edited")
    App.closeDocument(doc.Name)

    # a spline in the pattern (its copies were not tied before): not offered
    doc, sk = _new("PatternEditOldSpline")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    s = _spline(sk, [(0, 20), (5, 28), (12, 17), (18, 24)])
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=60.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square) + [s], values=values)
    _forget(sk)
    _print(not records.legacy(sk), "old with a spline: not offered (it stays as it is)")
    App.closeDocument(doc.Name)


def mirror_edit():
    """Mirror kept and edited: the copies of Objects that stay keep their curves; one taken
    out loses its copy; one put in is mirrored; another Mirror Line mirrors them all again."""
    from fission180 import sketch_mirror_tool as mt

    doc, sk = _new("PatternEditMirror")
    square, _dim = _square(sk, -30.0, 0.0, 10.0)
    circle = sk.addGeometry(Part.Circle(V(-20, 20, 0), V(0, 0, 1), 3.0), False)
    tool = sa._tool(mt.SketchMirror, sk, mirror_line=-2, objects=list(square), landed={},
                    linked=None, pairs=[], edit=None)
    doc.openTransaction("Mirror")
    sketch_explain.add_checked(sk, mt.SketchMirror.build(tool, False) or [])
    sk.solve()
    doc.commitTransaction()
    items = records.records(sk)
    _print(len(items) == 1 and items[0]["kind"] == "mirror", "mirror: kept with the sketch")
    copies = records.resolve(sk, items[0])["instances"][0]
    ids = [sk.getGeometryId(g) for g in copies]
    _print(len(copies) == 4 and all(g is not None for g in copies), "mirror: 4 copies")
    found = records.record_at(sk, copies[0])
    _print(found is not None and found[1]["kind"] == "mirror", "mirror: a copy finds its mirror")
    _clean(sk, "mirror")

    def edit(objects, line):
        found = records.record_at(sk, records.resolve(sk, records.records(sk)[0])["instances"][0][1])
        t = sa._tool(mt.SketchMirror, sk, landed={}, linked=None, pairs=[], edit=None,
                     objects=[], mirror_line=None)
        mt.SketchMirror._load(t, *found)
        t.objects, t.mirror_line = objects, line
        doc.openTransaction("Edit Mirror")
        sketch_explain.add_checked(sk, mt.SketchMirror.build(t, False) or [])
        sk.solve()
        doc.commitTransaction()

    edit([square[1], square[2], square[3], circle], -2)
    rec = records.records(sk)
    _print(len(rec) == 1, "mirror: still one mirror")
    now = records.resolve(sk, rec[0])["instances"][0]
    kept = [sk.getGeometryId(g) for g in now[:3]] == ids[1:]
    _print(kept, "mirror: the copies of the sides that stay are the same curves")
    circles = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]
    _print(len(circles) == 2 and any(abs(g.Center.x - 20) < TOL for g in circles),
           "mirror: the circle mirrored to x 20")
    lines = [g for g in sk.Geometry if g.TypeId == "Part::GeomLineSegment"]
    _print(len(lines) == 4 + 3, "mirror: the side taken out lost its copy (%d lines)" % len(lines))
    _clean(sk, "mirror: edited")
    edit([square[0], square[1], square[2], square[3]], -1)
    now = records.resolve(sk, records.records(sk)[0])["instances"][0]
    ys = sorted(round(sk.Geometry[g].StartPoint.y, 6) for g in now)
    _print(ys == sorted([0.0, 0.0, -10.0, -10.0]) or all(y <= 0 for y in ys),
           "mirror: about the X axis now (%s)" % ys)
    circles = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]
    _print(len(circles) == 1, "mirror: the circle's copy gone with it")
    _clean(sk, "mirror: other line")
    doc.undo()
    sk.solve()
    _print(len([g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]) == 2,
           "mirror: Ctrl+Z takes the edit back")
    App.closeDocument(doc.Name)


def _line(sk, a, b, construction=False):
    return sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), construction)


def direction_line_turns():
    """Rectangular Pattern along a slanted line: turning the line later turns the copies
    (they were tied by X and Y distances: they stayed)."""
    doc, sk = _new("PatternEditDirection")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    line = _line(sk, (0, -30), (40, -10), True)
    sk.addConstraint(
        [
            Sketcher.Constraint("DistanceX", -1, 1, line, 1, 0.0),
            Sketcher.Constraint("DistanceY", -1, 1, line, 1, -30.0),
            Sketcher.Constraint("Distance", line, 50.0),
        ]
    )
    dof0 = _dof(sk)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=20.0,
                  distribution="spacing")
    directions = {tools.DIRECTION: line, tools.DIRECTION2: tools.PERPENDICULAR}
    _make(tools.SketchRectangularPattern, sk, objects=list(square), values=values,
          directions=directions)
    _print(_dof(sk) == dof0, "direction: DoF stays %d (%d)" % (dof0, _dof(sk)))
    _clean(sk, "direction")

    def along():
        g = sk.Geometry[line]
        d = g.EndPoint - g.StartPoint
        return (d.x / d.Length, d.y / d.Length)

    def at_places(what):
        u = along()
        copies = _copies(sk)
        ok = all(
            _near(_start(sk, copies[k][0]), (20.0 * (k + 1) * u[0], 20.0 * (k + 1) * u[1]), 1e-6)
            for k in copies
        )
        _print(ok, "direction: %s: the copies 20 mm apart along the line" % what)

    at_places("made")
    sk.addConstraint(Sketcher.Constraint("Angle", -1, 1, line, 1, math.radians(60.0)))
    sk.solve()
    turned = math.degrees(math.atan2(along()[1], along()[0]))
    _print(abs(turned - 60.0) < 1e-6, "direction: the line turned to 60 deg")
    at_places("line turned")
    _clean(sk, "direction: line turned")
    _edit(tools.SketchRectangularPattern, sk, _copies(sk)[0][0], quantity=4)
    at_places("edited to 4")
    _print(sorted(_copies(sk)) == [0, 1, 2], "direction: 3 copies after the edit")
    _clean(sk, "direction: edited")
    App.closeDocument(doc.Name)


def objects_change():
    """Edit the Objects: the square's copies stay the same curves (a line joined to one stays
    joined), the circle's copies go, a point put in gets copies."""
    doc, sk = _new("PatternEditObjects")
    square, _dim = _square(sk, 0.0, 0.0, 10.0)
    circle = sk.addGeometry(Part.Circle(V(5, 20, 0), V(0, 0, 1), 2.0), False)
    point = sk.addGeometry(Part.Point(V(5, -5, 0)), False)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=40.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(square) + [circle], values=values)
    ids = _ids(sk)
    corner = _copies(sk)[1][0]
    p = sk.Geometry[corner].StartPoint
    user = _line(sk, (p.x, p.y), (p.x, p.y - 12))
    sk.addConstraint(Sketcher.Constraint("Coincident", user, 1, corner, 1))
    user_id = sk.getGeometryId(user)
    found = records.record_at(sk, corner)
    tool = _tool(tools.SketchRectangularPattern, sk)
    tool._load(*found)
    tool.objects = list(square) + [point]
    _ok(tool, "Edit")
    copies = _copies(sk)
    now = _ids(sk)
    kept = all(now[k][:4] == ids[k][:4] for k in (0, 1))
    _print(kept, "objects: the square's copies are the same curves")
    circles = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]
    _print(len(circles) == 1, "objects: the circle's copies are gone (%d circles)" % len(circles))
    points = [g for g in sk.Geometry if g.TypeId == "Part::GeomPoint"]
    _print(len(points) == 3, "objects: the point has 2 copies (%d points)" % len(points))
    user = records.index_by_id(sk)[user_id]  # (the circle's copies before it went)
    end = sk.Geometry[user].StartPoint
    corner_now = sk.Geometry[copies[1][0]].StartPoint
    _print((end - corner_now).Length < TOL, "objects: the user's line still on its copy's corner")
    _print(any(c.Type == "Coincident" and user in (c.First, c.Second) for c in sk.Constraints),
           "objects: its Coincident is still there")
    _clean(sk, "objects")
    App.closeDocument(doc.Name)


def trimmed_copy():
    """A copy trimmed by hand: kept as trimmed where its instance stays; made again whole,
    without the trim's pieces, where the instance moves."""
    doc, sk = _new("PatternEditTrim")
    base = _line(sk, (0, 0), (10, 0))
    sk.addConstraint([Sketcher.Constraint("Horizontal", base),
                      Sketcher.Constraint("DistanceX", base, 1, base, 2, 10.0),
                      Sketcher.Constraint("DistanceX", -1, 1, base, 1, 0.0),
                      Sketcher.Constraint("DistanceY", -1, 1, base, 1, 0.0)])
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=20.0,
                  distribution="spacing")
    _make(tools.SketchRectangularPattern, sk, objects=[base], values=values)
    # two upright lines across copy 1 (x 20 to 30), its middle trimmed out
    cut1 = _line(sk, (23, -5), (23, 5))
    cut2 = _line(sk, (27, -5), (27, 5))
    copy = _copies(sk)[0][0]
    count = len(sk.Geometry)
    sk.trim(copy, V(25, 0, 0))
    sk.solve()
    pieces = len(sk.Geometry) - count
    _print(pieces == 1, "trim: the copy's middle cut out (one piece more: %d)" % pieces)
    length = sk.Geometry[copy].length()
    _edit(tools.SketchRectangularPattern, sk, _copies(sk)[1][0], quantity=4)
    copies = _copies(sk)
    _print(sorted(copies) == [0, 1, 2], "trim: 4 instances")
    _print(abs(sk.Geometry[copies[0][0]].length() - length) < TOL,
           "trim: the trimmed copy is kept as trimmed (its instance stays)")
    _print(len(sk.Geometry) == count + pieces + 1, "trim: its piece is kept too")
    _clean(sk, "trim: kept")
    _edit(tools.SketchRectangularPattern, sk, _copies(sk)[1][0], distance=30.0)
    copies = _copies(sk)
    lines = [g for g in sk.Geometry if g.TypeId == "Part::GeomLineSegment"]
    _print(len(lines) == 1 + 3 + 2, "trim: moved: made again, no piece left (%d lines)" % len(lines))
    ok = all(abs(sk.Geometry[copies[k][0]].length() - 10.0) < TOL for k in copies)
    _print(ok, "trim: moved: every copy whole")
    ok = all(_near(_start(sk, copies[k][0]), (30.0 * (k + 1), 0.0)) for k in copies)
    _print(ok, "trim: moved: 30 mm apart")
    _clean(sk, "trim: moved")
    App.closeDocument(doc.Name)


def _slot(sk):
    """A Center to Center Slot (the tool's own build) from (20, 0) to (24, -19), 2 wide: its
    centres and width dimensioned, fully constrained. Returns its four visible curves."""
    from fission180 import sketch_build
    from fission180 import sketch_draw_core as draw_core

    shape = sketch_build.add_linear_slot(sk, draw_core.CENTER_TO_CENTER, (20.0, 0.0),
                                         (24.0, -19.0), 2.0)
    a1, a2 = shape["arcs"]
    sk.addConstraint([
        Sketcher.Constraint("DistanceX", -1, 1, a1, 3, 20.0),
        Sketcher.Constraint("DistanceY", -1, 1, a1, 3, 0.0),
        Sketcher.Constraint("DistanceX", -1, 1, a2, 3, 24.0),
        Sketcher.Constraint("DistanceY", -1, 1, a2, 3, -19.0),
        Sketcher.Constraint("Radius", a1, 1.0),
    ])
    return [g for g in shape["ids"] if g != shape["line"]]


def slot_patterns():
    """The Carabiner's slots (book replay 05): a fully constrained Center to Center Slot,
    its four curves patterned round its own first centre (8, five left out: Suppression)
    and along X: the sketch stays fully constrained. A slot's ends are half circles: tied by
    their two ends and Equal, a copy's half circle kept a degree of freedom each (the
    centre slides across the chord: at a half circle Equal says nothing the ends do not),
    4 to 6 left after the book's pattern (2026-12-18)."""
    doc, sk = _new("PatternSlot")
    slot = _slot(sk)
    _print(_dof(sk) == 0, "slot: the slot is fully constrained (%d)" % _dof(sk))
    values = dict(_defaults(_Circular).values, quantity=8)
    _make(_Circular, sk, objects=list(slot), values=values, center=(slot[0], 3),
          suppressed={1, 2, 3, 4, 5})
    _print(len(_copies(sk)) == 2, "slot: two copies kept (%s)" % sorted(_copies(sk)))
    _print(_dof(sk) == 0, "slot circular: still fully constrained (DoF %d)" % _dof(sk))
    _clean(sk, "slot circular")
    radius = [i for i, c in enumerate(sk.Constraints) if c.Type == "Radius"][0]
    sk.setDatum(radius, App.Units.Quantity("1.5 mm"))
    _clean(sk, "slot circular: the slot made 3 wide")
    ends = [sk.Geometry[g].Radius for geos in _copies(sk).values() for g in geos
            if sk.Geometry[g].TypeId == "Part::GeomArcOfCircle"]
    _print(len(ends) == 4 and all(abs(r - 1.5) < TOL for r in ends),
           "slot circular: the copies' ends follow (%s)" % ends)
    App.closeDocument(doc.Name)
    doc, sk = _new("PatternSlotRect")
    slot = _slot(sk)
    values = dict(_defaults(tools.SketchRectangularPattern).values, quantity=3, distance=20.0)
    _make(tools.SketchRectangularPattern, sk, objects=list(slot), values=values)
    _print(_dof(sk) == 0, "slot rectangular: still fully constrained (DoF %d)" % _dof(sk))
    _clean(sk, "slot rectangular")
    App.closeDocument(doc.Name)


def main():
    for case in (
        rectangular_quantity,
        circular_quantity,
        spline_follows,
        ellipse_follows,
        saved_and_reopened,
        old_design_recognised,
        mirror_edit,
        direction_line_turns,
        objects_change,
        trimmed_copy,
        slot_patterns,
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
