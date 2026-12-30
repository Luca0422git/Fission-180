# SPDX-License-Identifier: LGPL-2.1-or-later
"""Later steps keep what they were built on when an early step changes (refind.py, picks.py),
in real FreeCAD without a window, with the keeper the app installs (picks.install()).

Known issue (docs/fission180/known-issues.md, "A design file whose faces were renamed by a
big edit"): after a large change to an early step, a later step attached to a face or an edge
could lose it. FreeCAD 1.1.4 marks such a name lost ("?Edge2"); Fission 180 finds it again by
what it is and where (refind.find_again), and only when there is no doubt which one it is.
Each case builds a small part, edits an early step (the first sketch made wider, the pad made
taller, a hole taken away), and checks the later step against where its element must be now,
worked out here (not read from what Fission 180 found):

  fillet corners   a fillet on a box's four upright edges: wider, taller, given a hole
  chamfer arcs     a chamfer on the top edges of that fillet (its round corners too): wider
  side, top faces  a sketch on the box's right side, a shell open at the top, a Press Pull of
                   the right side: given a hole and made wider / taller
  projected edge   a sketch on the front face projecting the box's right upright edge, a
                   circle's centre on it: wider (the circle follows to the new right side),
                   taller (the projected edge grows); before 2026-12-18 it stayed frozen;
                   a hole's edge replaced by two: frozen, and the timeline warns now
  hole gone        a fillet on one of two holes' edges, that hole taken away: the fillet
                   stays red ("pick it again"); before, it moved onto the other hole
  not sure         that hole replaced by two holes either side of where it was: red too
  old memory       a step remembered the way Fission 180 did before 2026-12-18 (no count of
                   the alike elements): still found
  joints           joints.find_alike takes a face only when it is clearly the most alike; a
                   moved hole's rim (its own counterbore floor is no rival)

    freecadcmd -c "from Fission180Tests.headless import lost_references_check as c; c.main()"

In a program with core patch #54 the names of a brand-new step's edges last, so most of these are not
lost any more: it says "lost refs names last" then.

Prints "[Fission 180] lost refs <case>: ok|FAIL <detail>" and "[Fission 180] lost refs done
<cases> <failed>". Fission180Tests/unit/test_lost_references_freecad.py runs it.
"""

import json

import FreeCAD as App
import Part
import Sketcher

from Fission180Tests.headless.core_patches_check import built

V = App.Vector
TOL = 1e-6
RESULTS = []


def _say(case, ok, detail=""):
    RESULTS.append((case, bool(ok)))
    print("[Fission 180] lost refs %s: %s %s" % (case, "ok" if ok else "FAIL", detail), flush=True)


# -- a box from a sketch whose width and depth are dimensions ------------------------------------
def _box(width=40.0, depth=30.0, height=10.0, holes=()):
    doc = App.newDocument("LostRefs")
    body = doc.addObject("PartDesign::Body", "Body")
    xy = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(xy, "")]
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(width, 0, 0), V(width, depth, 0), V(0, depth, 0)]
    ids = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4])) for i in range(4)]
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", ids[i], 2, ids[(i + 1) % 4], 1))
    for i in (0, 2):
        sk.addConstraint(Sketcher.Constraint("Horizontal", ids[i]))
        sk.addConstraint(Sketcher.Constraint("Vertical", ids[i + 1]))
    sk.addConstraint(Sketcher.Constraint("Coincident", ids[0], 1, -1, 1))
    wide = sk.addConstraint(Sketcher.Constraint("DistanceX", ids[0], 1, ids[0], 2, width))
    deep = sk.addConstraint(Sketcher.Constraint("DistanceY", ids[1], 1, ids[1], 2, depth))
    circles = [sk.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r)) for x, y, r in holes]
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = height
    doc.recompute()
    return doc, body, sk, pad, (wide, deep), circles


def _wider(sk, dims, width, depth=None):
    sk.setDatum(dims[0], App.Units.Quantity("%g mm" % width))
    if depth is not None:
        sk.setDatum(dims[1], App.Units.Quantity("%g mm" % depth))


def _edges(shape, pred):
    return ["Edge%d" % i for i, e in enumerate(shape.Edges, 1) if pred(e)]


def _line(e):
    return e.Curve.__class__.__name__ == "Line"


def _upright(e):
    b = e.BoundBox
    return _line(e) and b.ZLength > 1 and b.XLength < TOL and b.YLength < TOL


def _state(obj):
    return list(getattr(obj, "State", []))


def _good(obj):
    return "Invalid" not in _state(obj) and "Error" not in _state(obj)


def _settled(doc):
    """Twice: the keeper remembers after a good compute (the first)."""
    doc.recompute()
    doc.recompute()


# -- the cases --------------------------------------------------------------------------------------
def fillet_corners(edit):
    doc, body, sk, pad, dims, _c = _box()
    try:
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, _edges(pad.Shape, _upright))
        fillet.Radius = 2
        _settled(doc)
        if edit == "wider":
            _wider(sk, dims, 60, 50)
            corners = {(0, 0), (60, 0), (60, 50), (0, 50)}
        else:
            pad.Length = 25
            corners = {(0, 0), (40, 0), (40, 30), (0, 30)}
        doc.recompute()
        subs = list(fillet.Base[1])
        found = set()
        for s in subs:
            if s.startswith("?"):
                continue
            e = pad.Shape.getElement(s)
            if _upright(e):
                found.add((round(e.BoundBox.XMin, 6), round(e.BoundBox.YMin, 6)))
        _say(
            "fillet corners %s" % edit,
            _good(fillet) and found == corners and len(subs) == 4,
            (subs, sorted(found), _state(fillet)),
        )
    finally:
        App.closeDocument(doc.Name)


def _hole(sk):
    """A new hole in the middle of the first sketch (its edges come before the later ones)."""
    sk.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 4))


def _side(shape, x):
    """The name of the flat face of `shape` facing +X at x."""
    for i, f in enumerate(shape.Faces, 1):
        if f.Surface.__class__.__name__ == "Plane" and abs(f.CenterOfMass.x - x) < TOL:
            n = f.normalAt(*f.Surface.parameter(f.CenterOfMass))
            if n.x > 0.5:
                return "Face%d" % i
    return None


def _top(shape):
    z = shape.BoundBox.ZMax
    return [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.__class__.__name__ == "Plane" and abs(f.BoundBox.ZMin - z) < TOL
    ]


def fillet_new_hole():
    """The first sketch given a hole and made wider: the box's upright edges renumber (the
    hole's seam line is upright too, but has a round face on its sides)."""
    doc, body, sk, pad, dims, _c = _box()
    try:
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, _edges(pad.Shape, _upright))
        fillet.Radius = 2
        _settled(doc)
        _hole(sk)
        _wider(sk, dims, 60)
        doc.recompute()
        subs = list(fillet.Base[1])
        found = set()
        for s in subs:
            if not s.startswith("?"):
                e = pad.Shape.getElement(s)
                if _upright(e):
                    found.add((round(e.BoundBox.XMin, 6), round(e.BoundBox.YMin, 6)))
        _say(
            "fillet corners new hole",
            _good(fillet) and found == {(0, 0), (60, 0), (60, 30), (0, 30)} and len(subs) == 4,
            (subs, sorted(found), _state(fillet)),
        )
    finally:
        App.closeDocument(doc.Name)


def sketch_on_side():
    """A sketch on the box's right side: the first sketch given a hole and made wider, the
    sketch stays on the right side (now at x = 60)."""
    doc, body, sk, pad, dims, _c = _box()
    try:
        on = body.newObject("Sketcher::SketchObject", "OnSide")
        on.AttachmentSupport = [(pad, _side(pad.Shape, 40))]
        on.MapMode = "FlatFace"
        on.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1))
        _settled(doc)
        _hole(sk)
        _wider(sk, dims, 60)
        doc.recompute()
        support = on.AttachmentSupport[0][1][0]
        _say(
            "sketch on the side face new hole",
            _good(on) and support == _side(pad.Shape, 60) and abs(on.Placement.Base.x - 60) < TOL,
            (on.AttachmentSupport, on.Placement.Base, _state(on)),
        )
    finally:
        App.closeDocument(doc.Name)


def shell_top():
    """A shell with the top face open: the pad made taller, the top stays open."""
    doc, body, sk, pad, dims, _c = _box()
    try:
        shell = body.newObject("PartDesign::Thickness", "Shell")
        shell.Base = (pad, _top(pad.Shape))
        shell.Value = 1
        _settled(doc)
        _hole(sk)
        pad.Length = 25
        doc.recompute()
        subs = list(shell.Base[1])
        _say(
            "shell top face new hole, taller",
            _good(shell) and subs == _top(pad.Shape) and abs(shell.Shape.BoundBox.ZMax - 25) < TOL,
            (subs, _top(pad.Shape), _state(shell)),
        )
    finally:
        App.closeDocument(doc.Name)


def press_pull_side():
    """A Press Pull of the right side (Fission 180's own step: curves.refind): the first
    sketch given a hole and made wider, the right side (now at x = 60) still pulled 5."""
    from fission180 import presspull

    doc, body, sk, pad, dims, _c = _box()
    try:
        pp = presspull.make(body, pad, [_side(pad.Shape, 40)], 5)
        _settled(doc)
        _hole(sk)
        _wider(sk, dims, 60)
        doc.recompute()
        _say(
            "press pull side face new hole, wider",
            _good(pp)
            and pp.Faces[1][0] == _side(pad.Shape, 60)
            and abs(pp.Shape.BoundBox.XMax - 65) < TOL,
            (pp.Faces, pp.Shape.BoundBox, _state(pp)),
        )
    finally:
        App.closeDocument(doc.Name)


def chamfer_arcs():
    doc, body, sk, pad, dims, _c = _box()
    try:
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, _edges(pad.Shape, _upright))
        fillet.Radius = 2
        doc.recompute()
        top = fillet.Shape.BoundBox.ZMax
        edges = _edges(
            fillet.Shape,
            lambda e: abs(e.BoundBox.ZMin - top) < TOL and abs(e.BoundBox.ZMax - top) < TOL,
        )
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (fillet, edges)
        chamfer.Size = 0.5
        _settled(doc)
        _wider(sk, dims, 60, 50)
        doc.recompute()
        subs = list(chamfer.Base[1])
        tops = 0
        for s in subs:
            if not s.startswith("?"):
                b = fillet.Shape.getElement(s).BoundBox
                tops += abs(b.ZMin - top) < TOL and abs(b.ZMax - top) < TOL
        whole = len(
            _edges(
                fillet.Shape,
                lambda e: abs(e.BoundBox.ZMin - top) < TOL and abs(e.BoundBox.ZMax - top) < TOL,
            )
        )
        _say(
            "chamfer arcs wider",
            _good(chamfer) and tops == len(subs) == whole == 8,
            (subs, tops, whole, _state(chamfer)),
        )
    finally:
        App.closeDocument(doc.Name)


def projected_edge(edit):
    doc, body, sk, pad, dims, _c = _box()
    try:
        front = [
            "Face%d" % i for i, f in enumerate(pad.Shape.Faces, 1) if abs(f.CenterOfMass.y) < TOL
        ][0]
        on = body.newObject("Sketcher::SketchObject", "OnFront")
        on.AttachmentSupport = [(pad, front)]
        on.MapMode = "FlatFace"
        doc.recompute()
        right = _edges(
            pad.Shape,
            lambda e: _upright(e)
            and abs(e.BoundBox.XMax - 40) < TOL
            and abs(e.BoundBox.YMax) < TOL,
        )[0]
        on.addExternal(pad.Name, right)
        circle = on.addGeometry(Part.Circle(V(35, 5, 0), V(0, 0, 1), 2))
        on.addConstraint(Sketcher.Constraint("PointOnObject", circle, 3, -3))
        _settled(doc)
        if edit == "wider":
            _wider(sk, dims, 60)
        else:
            pad.Length = 25
        doc.recompute()
        lines = [g for g in list(on.ExternalGeo)[2:] if isinstance(g, Part.LineSegment)]
        line = lines[0] if lines else None
        centre = on.Geometry[circle].Center
        if edit == "wider":
            # (sketch x along the face: the box's right side is at 60 now)
            ok = line is not None and abs(line.StartPoint.x - 60) < TOL and abs(centre.x - 60) < TOL
        else:
            ok = line is not None and abs(abs(line.EndPoint.y - line.StartPoint.y) - 25) < TOL
        ok = ok and len(lines) == 1 and _good(on) and "?" not in str(on.ExternalGeometry)
        _say(
            "projected edge %s" % edit,
            ok,
            (on.ExternalGeometry, line and (line.StartPoint, line.EndPoint), centre),
        )
    finally:
        App.closeDocument(doc.Name)


def projected_not_sure():
    """A sketch on the top projecting a hole's edge, a line ending on its centre; the hole
    replaced by two either side: not found for sure, the curve stays frozen where it was and
    the timeline says so on the sketch (FreeCAD says nothing: the sketch is up to date)."""
    from fission180 import timeline_ops

    doc, body, sk, pad, dims, circles = _box(holes=[(20, 15, 3)])
    try:
        on = body.newObject("Sketcher::SketchObject", "OnTop")
        on.AttachmentSupport = [(pad, _top(pad.Shape)[0])]
        on.MapMode = "FlatFace"
        doc.recompute()
        edge = _edges(
            pad.Shape,
            lambda e: e.Curve.__class__.__name__ == "Circle" and abs(e.Curve.Center.z - 10) < TOL,
        )[0]
        on.addExternal(pad.Name, edge)
        line = on.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 5, 0)))
        on.addConstraint(Sketcher.Constraint("Coincident", line, 2, -3, 3))
        _settled(doc)
        before = timeline_ops.problem(on)
        sk.delGeometry(circles[0])
        sk.addGeometry(Part.Circle(V(12, 15, 0), V(0, 0, 1), 3))
        sk.addGeometry(Part.Circle(V(28, 15, 0), V(0, 0, 1), 3))
        doc.recompute()
        end = on.Geometry[line].EndPoint
        kind, reason = timeline_ops.problem(on)
        _say(
            "projected edge not sure: frozen, the timeline warns",
            before == ("", "")
            and abs(end.x - 20) < TOL
            and abs(end.y - 15) < TOL
            and kind == "warning"
            and "An edge of Pad" in reason
            and "project the edge again" in reason,
            (before, end, kind, reason),
        )
    finally:
        App.closeDocument(doc.Name)


def hole_gone():
    """The hole under the fillet taken away: no edge like it is left where it was."""
    doc, body, sk, pad, dims, circles = _box(holes=[(16, 15, 3), (24, 15, 3)])
    try:
        edge = _edges(
            pad.Shape,
            lambda e: e.Curve.__class__.__name__ == "Circle"
            and abs(e.Curve.Center.x - 16) < TOL
            and abs(e.Curve.Center.z - 10) < TOL,
        )
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, edge)
        fillet.Radius = 1
        _settled(doc)
        sk.delGeometry(circles[0])
        doc.recompute()
        subs = list(fillet.Base[1])
        _say(
            "hole gone: the fillet stays red",
            not _good(fillet) and all(s.startswith("?") for s in subs),
            (subs, _state(fillet)),
        )
    finally:
        App.closeDocument(doc.Name)


def not_sure():
    """The hole under the fillet replaced by two alike either side of where it was."""
    doc, body, sk, pad, dims, circles = _box(holes=[(20, 15, 3)])
    try:
        edge = _edges(
            pad.Shape,
            lambda e: e.Curve.__class__.__name__ == "Circle" and abs(e.Curve.Center.z - 10) < TOL,
        )
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, edge)
        fillet.Radius = 1
        _settled(doc)
        sk.delGeometry(circles[0])
        sk.addGeometry(Part.Circle(V(12, 15, 0), V(0, 0, 1), 3))
        sk.addGeometry(Part.Circle(V(28, 15, 0), V(0, 0, 1), 3))
        doc.recompute()
        subs = list(fillet.Base[1])
        _say(
            "two alike where one was: not sure, red",
            not _good(fillet) and all(s.startswith("?") for s in subs),
            (subs, _state(fillet)),
        )
    finally:
        App.closeDocument(doc.Name)


def old_memory():
    """A step whose picks were remembered before 2026-12-18 (no neighbours, no count of the
    alike elements, no version): found again all the same."""
    from fission180 import picks

    doc, body, sk, pad, dims, _c = _box()
    try:
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, _edges(pad.Shape, _upright))
        fillet.Radius = 2
        _settled(doc)
        data = json.loads(getattr(fillet, picks.PICKS))
        for rows in data.values():
            for row in rows:
                rec = row[2]
                for key in ("n", "o", "oc", "v"):
                    rec.pop(key, None)
        setattr(fillet, picks.PICKS, json.dumps(data, sort_keys=True))
        pad.Length = 25
        doc.recompute()
        _say(
            "a memory from before 2026-12-18",
            _good(fillet) and not any(s.startswith("?") for s in fillet.Base[1]),
            (fillet.Base[1], _state(fillet)),
        )
    finally:
        App.closeDocument(doc.Name)


def joints_alike():
    """joints.find_alike: two flat tops alike, the remembered point as near to both: none;
    nearer to one: that one."""
    from fission180 import joints

    a = Part.makeBox(10, 10, 10)
    b = Part.makeBox(10, 10, 10, V(20, 0, 0))
    shape = Part.makeCompound([a, b])
    sig = {"type": "Face", "surface": "Part::GeomPlane", "normal": [0, 0, 1]}
    tops = ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if abs(f.CenterOfMass.z - 10) < TOL]
    sig["point"] = [15.0, 5.0, 10.0]
    between = joints.find_alike(shape, sig)
    sig["point"] = [11.0, 5.0, 10.0]
    near_a = joints.find_alike(shape, sig)
    first = min(tops, key=lambda n: shape.getElement(n).CenterOfMass.x)
    _say("joints: as near to two alike faces: none", between is None, between)
    _say("joints: clearly nearer to one: that one", near_a == first, (near_a, first))
    joints_moved_hole()


def _counterbored(plate, x, y):
    """`plate` (60 x 40 x 10) with an M3 counterbored hole at (x, y): 3.4 through, 6.5 x 3.3."""
    through = Part.makeCylinder(1.7, 10.0, V(x, y, 0))
    bore = Part.makeCylinder(3.25, 3.3, V(x, y, 6.7))
    return plate.cut(through).cut(bore)


def joints_moved_hole():
    """joints.find_alike: a screw's joint on a counterbore's top rim, the hole moved (6, 3):
    the rim where the hole is now (its own counterbore floor, 7.5 mm from where the rim was,
    is the same hole, no rival); a rim as near to two holes: none (book_library2_joint_follows,
    2026-12-18: the joint was said lost and the screw stayed behind)."""
    from fission180 import joints

    plate = Part.makeBox(60, 40, 10)
    sig = {"type": "Edge", "curve": "Part::GeomCircle", "axis": [0.0, 0.0, 1.0], "radius": 3.25}
    sig["centre"] = [30.0, 8.0, 10.0]
    sig["point"] = [26.75, 8.0, 10.0]
    moved = _counterbored(plate, 36.0, 11.0)
    found = joints.find_alike(moved, sig)
    rim = None
    if found:
        centre = moved.getElement(found).Curve.Center
        rim = (round(centre.x, 6), round(centre.y, 6), round(centre.z, 6))
    ok = rim == (36.0, 11.0, 10.0)
    _say("joints: a moved hole's rim: the rim where it is now", ok, (found, rim))
    two = _counterbored(_counterbored(plate, 20.0, 8.0), 40.0, 8.0)
    between = joints.find_alike(two, sig)
    _say("joints: a rim as near to two holes: none", between is None, between)


def main():
    from fission180 import doc_epoch, picks

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    for case in (
        lambda: fillet_corners("wider"),
        lambda: fillet_corners("taller"),
        fillet_new_hole,
        chamfer_arcs,
        sketch_on_side,
        shell_top,
        press_pull_side,
        lambda: projected_edge("wider"),
        lambda: projected_edge("taller"),
        projected_not_sure,
        hole_gone,
        not_sure,
        old_memory,
        joints_alike,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            _say("ERROR", False, "%s %s" % (exc, traceback.format_exc()))
    if built("2026/12/29 17:30"):
        print("[Fission 180] lost refs names last", flush=True)
    failed = sum(1 for _c, ok in RESULTS if not ok)
    print("[Fission 180] lost refs done %d %d" % (len(RESULTS), failed), flush=True)
