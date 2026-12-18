# SPDX-License-Identifier: LGPL-2.1-or-later
"""A point held at an arc's middle, and one projected edge of a face deleted alone: run in
real FreeCAD without a window (Fission180Tests/unit/test_sketch_points_freecad.py runs it).

A  sketch_arc_middle.hold: the point stays at the arc's middle when the arc changes (an end
   dragged, the radius changed); one constraint shown (the Symmetric), the rest and the
   helper line unseen; groups() finds it again after save and reopen; delete_also() names
   the whole group for a selected constraint, the arc, the point's curve, the point or the
   arc's centre, and nothing for an unrelated curve; the group deleted as FreeCAD's Delete
   does leaves no helper line and frees the point.
B  The Center to Center Slot's end snapped onto an arc's middle (sketch_draw.DrawTool's
   snap_constraints and hold_arc_middles, as a click runs them): held there.
C  The Midpoint constraint tool on an arc: one group, no visible construction line.
D  sketch_auto_project.delete_projected on one of the four edges a face projected (Auto
   project): only it goes, the other three stay projected, each linked to its own edge
   (they follow the block when it gets longer), the constraint drawn on a corner stays on
   it, the Auto project ids follow; one undo step brings the four back as they were;
   follow() does not put the deleted edge back; deleting all four takes the whole link.
Prints "points check OK|BAD <what>" per check and "points check done <n>".
"""

import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("points check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _middle(sk, arc):
    g = sk.Geometry[arc]
    return g.value((g.FirstParameter + g.LastParameter) / 2.0)


def _arc_sketch(name, start=20.0, end=160.0):
    """An arc of radius 10 about the origin from `start` to `end` degrees, its centre fixed,
    and a point beside its middle."""
    import math

    doc = App.newDocument(name)
    doc.UndoMode = 1
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    arc = sk.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), math.radians(start), math.radians(end)
        )
    )
    sk.addConstraint(Sketcher.Constraint("Coincident", arc, 3, -1, 1))
    point = sk.addGeometry(Part.Point(V(1, 9.5, 0)))
    doc.recompute()
    return doc, sk, arc, point


# -- A --------------------------------------------------------------------------------------------
def check_hold(start=20.0, end=160.0, tag="A"):
    from fission180 import sketch_arc_middle as am
    from fission180 import sketch_helpers

    doc, sk, arc, point = _arc_sketch("Points" + tag, start, end)
    doc.openTransaction("hold")
    added = am.hold(sk, (point, 1), arc)
    doc.commitTransaction()
    doc.recompute()
    _print(len(added) == 6, tag + " hold adds six constraints (%s)" % added)
    p = sk.getPoint(point, 1)
    _print((p - _middle(sk, arc)).Length < 1e-7, tag + " the point is at the middle %s" % p)
    found = am.groups(sk)
    _print(len(found) == 1, tag + " one group found %s" % found)
    if not found:
        return
    g = found[0]
    _print(set(g.helpers) <= sketch_helpers.hidden(sk), tag + " the helper lines are hidden")
    _print(
        all(sk.getConstruction(i) for i in g.helpers), tag + " the helper lines are construction"
    )
    shown = [i for i in g.constraints if not sk.Constraints[i].InVirtualSpace]
    _print(
        shown == [g.shown] and sk.Constraints[g.shown].Type == "PointOnObject",
        tag + " one constraint shown, the point on the arc (%s)" % shown,
    )
    # the arc changes: an end dragged round, then a bigger radius
    sk.moveGeometry(arc, 2, V(-9.0, -4.0, 0), False)
    sk.solve()
    p = sk.getPoint(point, 1)
    _print(
        (p - _middle(sk, arc)).Length < 1e-6,
        tag + " an end dragged: still at the middle (%s vs %s)" % (p, _middle(sk, arc)),
    )
    sk.addConstraint(Sketcher.Constraint("Radius", arc, 14.0))
    sk.solve()
    p = sk.getPoint(point, 1)
    _print((p - _middle(sk, arc)).Length < 1e-6, tag + " radius 14: still at the middle")
    _print(
        not sk.RedundantConstraints and not sk.ConflictingConstraints,
        tag + " no redundant or conflicting constraint",
    )
    _print(am.hold(sk, (point, 1), arc) == [], tag + " holding it again adds nothing")
    # save and reopen: found again from the constraints alone
    path = os.path.join(tempfile.mkdtemp(prefix="f180-points-"), "a.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    sk = doc.getObject("Sketch")
    doc.recompute()
    found = am.groups(sk)
    _print(len(found) == 1, tag + " reopened: the group is found again")
    if not found:
        return
    g = found[0]
    _print(
        not sk.Constraints[g.shown].InVirtualSpace
        and all(sk.Constraints[i].InVirtualSpace for i in g.constraints if i != g.shown),
        tag + " reopened: still one constraint shown",
    )
    # what Delete takes with each selection
    whole = sorted(
        ["Constraint%d" % (i + 1) for i in g.constraints] + ["Edge%d" % (i + 1) for i in g.helpers]
    )
    shown_name = "Constraint%d" % (g.shown + 1)
    _print(
        sorted(am.delete_also(sk, [shown_name]) + [shown_name]) == whole,
        tag + " the shown constraint selected: Delete takes the whole group",
    )
    _print(
        sorted(am.delete_also(sk, ["Edge%d" % (arc + 1)])) == whole,
        tag + " the arc selected: its middle's constraints and helper go with it",
    )
    _print(
        sorted(am.delete_also(sk, ["Edge%d" % (point + 1)])) == whole,
        tag + " the point selected: the group goes with it",
    )
    centre = None
    for v in range(200):
        try:
            if tuple(sk.getGeoVertexIndex(v)) == (arc, 3):
                centre = v
                break
        except Exception:
            break
    _print(
        centre is not None and sorted(am.delete_also(sk, ["Vertex%d" % (centre + 1)])) == whole,
        tag + " the arc's centre selected: the group goes",
    )
    other = sk.addGeometry(Part.LineSegment(V(20, 0, 0), V(30, 0, 0)))
    doc.recompute()
    _print(am.delete_also(sk, ["Edge%d" % (other + 1)]) == [], tag + " another curve: nothing more")
    # Delete as FreeCAD's sketch Delete does it: the constraints, then the geometry
    doc.openTransaction("Delete")
    g = am.groups(sk)[0]
    sk.delConstraints(sorted(g.constraints))
    sk.delGeometries(sorted(g.helpers))
    doc.commitTransaction()
    sk.solve()
    _print(am.groups(sk) == [], tag + " deleted: no group left")
    _print(
        not any(i in sketch_helpers.hidden(sk) for i in range(len(sk.Geometry))),
        tag + " deleted: no hidden helper line left",
    )
    before = sk.getPoint(point, 1)
    sk.moveGeometry(point, 1, V(5, 0, 0), False)
    sk.solve()
    _print((sk.getPoint(point, 1) - before).Length > 1.0, tag + " deleted: the point is free again")
    doc.undo()
    doc.recompute()
    _print(len(am.groups(sk)) == 1, tag + " undo: the group is back")
    App.closeDocument(doc.Name)


# -- B --------------------------------------------------------------------------------------------
def check_slot_snap():
    from fission180 import sketch_arc_middle as am
    from fission180 import sketch_draw
    from fission180 import sketch_draw_tools as tools
    from fission180 import sketch_infer_core as icore
    from fission180.ai.actions import sketch_actions as sa

    doc, sk, arc, _point = _arc_sketch("PointsB")
    sk.addConstraint(Sketcher.Constraint("Radius", arc, 10.0))
    doc.recompute()
    mid = _middle(sk, arc)
    tool = sa._tool(tools.CenterToCenterSlot, sk)
    tool.snaps = [
        sketch_draw.Snap((0.0, 0.0), key=(arc, 3)),
        sketch_draw.Snap(
            (mid.x, mid.y),
            curve=arc,
            target=icore.SnapPoint(icore.MIDDLE, (mid.x, mid.y), geo=arc),
        ),
        sketch_draw.Snap((1.0, 5.0)),
    ]
    doc.openTransaction("slot")
    tool._arc_middles = []
    ours = tool.build(False)
    tool._add_checked(ours)
    tool.hold_arc_middles()
    sk.solve()
    doc.commitTransaction()
    doc.recompute()
    found = am.groups(sk)
    _print(len(found) == 1 and found[0].arc == arc, "B the slot's end is held: %s" % found)
    if not found:
        return
    end = found[0].point
    sk.moveGeometry(arc, 1, V(9.0, -4.0, 0), False)
    sk.solve()
    p = sk.getPoint(end[0], end[1])
    _print(
        (p - _middle(sk, arc)).Length < 1e-6,
        "B the arc's end dragged: the slot's end stays at its middle (%s)" % p,
    )
    App.closeDocument(doc.Name)


# -- C --------------------------------------------------------------------------------------------
def check_midpoint_tool():
    from fission180 import sketch_arc_middle as am
    from fission180 import sketch_constrain_tools as ct
    from fission180 import sketch_helpers
    from fission180.ai.actions import sketch_actions as sa

    doc, sk, arc, point = _arc_sketch("PointsC")
    tool = sa._tool(ct.Midpoint, sk)
    doc.openTransaction("Midpoint")
    outcome = tool.constrain_one([(point, 1), (arc, 0)])
    doc.commitTransaction()
    doc.recompute()
    _print(bool(getattr(outcome, "ok", False)), "C Midpoint on an arc: added (%s)" % outcome)
    found = am.groups(sk)
    _print(len(found) == 1, "C one group")
    seen = [
        i
        for i in range(len(sk.Geometry))
        if sk.getConstruction(i) and i not in sketch_helpers.hidden(sk)
    ]
    _print(seen == [], "C no construction line shown (%s)" % seen)
    p = sk.getPoint(point, 1)
    _print((p - _middle(sk, arc)).Length < 1e-7, "C the point is at the middle")
    App.closeDocument(doc.Name)


# -- D --------------------------------------------------------------------------------------------
def _block(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("Sketcher::SketchObject", "Base")
    base.AttachmentSupport = [(doc.getObject("XY_Plane"), "")]
    base.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for k in range(4):
        base.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    base.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    pad = body.newObject("PartDesign::Pad", "Extrude")
    pad.Profile = base
    pad.Length = 10
    doc.recompute()
    top = None
    for i, f in enumerate(pad.Shape.Faces, start=1):
        if abs(f.CenterOfMass.z - 10) < 1e-6 and f.Surface.TypeId == "Part::GeomPlane":
            top = "Face%d" % i
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(pad, top)]
    sk.MapMode = "FlatFace"
    doc.recompute()
    return doc, pad, top, sk


def _projected(sk):
    return list(sk.ExternalGeo)[2:]


def _on_y(sk, y):
    """The projected curves lying along y = `y` (in the sketch)."""
    return [
        g
        for g in _projected(sk)
        if g.TypeId == "Part::GeomLineSegment"
        and abs(g.StartPoint.y - y) < 1e-6
        and abs(g.EndPoint.y - y) < 1e-6
    ]


def check_projected():
    from fission180 import sketch_auto_project as ap

    doc, pad, top, sk = _block("PointsD")
    ap.auto_project(sk, (pad, top), at=V(20, 15, 10))
    ap.remember_anchor(sk, V(20, 15, 10))
    doc.recompute()
    _print(len(_projected(sk)) == 4, "D the face's four edges are projected")
    # a line from the projected corner (0, 0) ... (the corner of the edges y = 0 and x = 0)
    line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 10, 0)))
    bottom = None
    for k, g in enumerate(_projected(sk)):
        if g.TypeId == "Part::GeomLineSegment" and abs(g.StartPoint.y) < 1e-6:
            if abs(g.EndPoint.y) < 1e-6:
                bottom = -(k + 3)
    left = None
    for k, g in enumerate(_projected(sk)):
        if abs(g.StartPoint.x) < 1e-6 and abs(g.EndPoint.x) < 1e-6:
            left = -(k + 3)
    corner = None
    if left is not None:
        g = list(sk.ExternalGeo)[-left - 1]
        corner = 1 if g.StartPoint.Length < 1e-6 else 2
    sk.addConstraint(Sketcher.Constraint("Coincident", line, 1, left, corner))
    doc.recompute()
    ids = [Sketcher.ExternalGeometryFacade(g).Id for g in _projected(sk)]
    gone_id = Sketcher.ExternalGeometryFacade(list(sk.ExternalGeo)[-bottom - 1]).Id
    doc.openTransaction("Delete Projected Curves")
    gone = ap.delete_projected(sk, {gone_id})
    sk.solve()
    doc.commitTransaction()
    doc.recompute()
    _print(gone == 1, "D one curve deleted (%d)" % gone)
    _print(len(_projected(sk)) == 3, "D three projected edges stay (%d)" % len(_projected(sk)))
    _print(_on_y(sk, 0.0) == [], "D the deleted edge (y = 0) is gone")
    _print(len(_on_y(sk, 30.0)) == 1, "D the opposite edge (y = 30) is still there")
    from fission180 import sketch_external as ext

    refs = sorted(Sketcher.ExternalGeometryFacade(g).Ref for g in _projected(sk))
    plain = [ext.plain_sub(pad, ext._sub_of(r, pad.Name)) for r in refs]
    _print(
        all(p.startswith("Edge") for p in plain) and len(set(refs)) == 3,
        "D each is linked to its own edge %s" % plain,
    )
    c = sk.Constraints[-1]
    joined = c.Type == "Coincident" and c.First == line and c.Second < -2
    if joined:
        g = list(sk.ExternalGeo)[-c.Second - 1]
        at = g.StartPoint if int(c.SecondPos) == 1 else g.EndPoint
        joined = at.Length < 1e-6 and abs(g.StartPoint.x) < 1e-6 and abs(g.EndPoint.x) < 1e-6
    _print(joined, "D the line still starts on the corner, on the edge x = 0")
    auto = ap.auto_ids(sk)
    now = {Sketcher.ExternalGeometryFacade(g).Id for g in _projected(sk)}
    _print(now <= auto and gone_id not in auto, "D the three are still Auto project's own")
    _print(not ap.follow(sk), "D follow() does not project the face again")
    _print(len(_projected(sk)) == 3, "D ...still three")
    # the remaining edges stay linked: a longer block moves the top face's edges with it
    doc.openTransaction("taller")
    pad.Length = 12
    doc.commitTransaction()
    doc.recompute()
    _print(len(_projected(sk)) == 3, "D a taller block: still three projected edges")
    _print(len(_on_y(sk, 30.0)) == 1, "D ...the edge y = 30 still there")
    # undo: the four as they were (the taller block first)
    doc.undo()
    doc.recompute()
    _print(abs(pad.Length.Value - 10) < 1e-9, "D undo: the block is 10 high again")
    doc.undo()
    doc.recompute()
    _print(len(_projected(sk)) == 4, "D undo: the four are back (%d)" % len(_projected(sk)))
    _print(
        {Sketcher.ExternalGeometryFacade(g).Id for g in _projected(sk)} == set(ids),
        "D undo: the same four curves, one face link",
    )
    # every edge selected: the whole link goes (as before)
    doc.openTransaction("Delete Projected Curves")
    gone = ap.delete_projected(sk, set(ids))
    doc.commitTransaction()
    doc.recompute()
    _print(gone == 4 and _projected(sk) == [], "D all four deleted: none left (%d)" % gone)
    _print(not ap.follow(sk), "D all four deleted: follow() leaves them deleted")
    App.closeDocument(doc.Name)


def main():
    def check_half_circle():
        # a half circle (a slot's end): its chord passes through the centre
        check_hold(0.0, 180.0, "H")

    for check in (
        check_hold,
        check_half_circle,
        check_slot_snap,
        check_midpoint_tool,
        check_projected,
    ):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("points check done %d" % _checks["n"], flush=True)
