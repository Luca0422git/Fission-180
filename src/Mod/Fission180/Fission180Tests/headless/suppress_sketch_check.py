# SPDX-License-Identifier: LGPL-2.1-or-later
"""Suppressing a step leaves a sketch on when its face is there without the step too (G-44), in
real FreeCAD without a window. Run by Fission180Tests/unit/test_suppress_sketch_freecad.py. Prints
"suppress-sketch OK|BAD <what>" per check and "suppress-sketch done <n>" at the end.

The part: a 40 x 30 block, 10 high (12000 mm3), a step, a sketch on the top with a circle, r 5,
and its extrude, 10 high (pi 25 10 = 785.398 mm3).

1 The step moves the block 5 up: with it off the sketch lies at z 10 instead of 15, the boss
  stands on the block (0 to 20), nothing else went off; on again: as it was. The edge the sketch
  projected follows. Undo and redo are one step each. Saved and reopened with the Move off.
2 The step rounds an upright edge (r 3): the same (the top is the same plane), 12785.398 off.
3 The step is an extrude that makes the face the sketch lies on (a second block on top): the
  sketch and what follows go off with it, as before, and come back with it.
4 A sketch that projected the fillet's own round edge goes off with the fillet.
5 The Move and the block's own extrude off together: nothing is left to lie on, all goes off.
6 A construction plane on the moved top stays on too.
7 A Press Pull of the top, 4 up, a sketch on that very face and its boss: with it off the sketch is
  on the top at 10 (12000 + 785.398), on again at 14 (16800 + 785.398); with an edge of the top
  projected too; undo; saved and reopened while it is off; a push 4 in: 7200 and up again.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
BLOCK = 12000.0
BOSS = math.pi * 25 * 10
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "suppress-sketch %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True
    )
    return ok


def near(a, b, tol=1e-3):
    return abs(a - b) < tol


def top_face(step, z):
    found = [
        (f.Area, i + 1)
        for i, f in enumerate(step.Shape.Faces)
        if f.findPlane() is not None and near(f.BoundBox.ZMin, z) and near(f.BoundBox.ZMax, z)
    ]
    return "Face%d" % max(found)[1]


def block():
    doc = App.newDocument("SuppressSketch")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("Sketcher::SketchObject", "Base")
    p = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for i in range(4):
        base.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
    pad = body.newObject("PartDesign::Pad", "Block")
    pad.Profile, pad.Length = base, 10
    doc.recompute()
    return doc, body, pad


def boss_on(doc, body, step, z, edge=None):
    sk = body.newObject("Sketcher::SketchObject", "OnTop")
    sk.AttachmentSupport = [(step, top_face(step, z))]
    sk.MapMode = "FlatFace"
    doc.recompute()
    if edge is not None:
        sk.addExternal(step.Name, edge)
    centre = sk.Placement.inverse().multVec(V(20, 15, z))
    sk.addGeometry(Part.Circle(centre, V(0, 0, 1), 5), False)
    boss = body.newObject("PartDesign::Pad", "Boss")
    boss.Profile, boss.Length = sk, 10
    doc.recompute()
    return sk, boss


def off(doc):
    from fission180 import timeline_ops as T

    return sorted(o.Name for o in doc.Objects if T.is_suppressed(o))


def moved(body, doc, dz=5.0):
    from fission180 import move

    step = move.build({"bodies": [body], "dz": dz})[0]
    doc.recompute()
    return step


def bad(doc):
    return [o.Name for o in doc.Objects if {"Invalid", "Error"} & set(o.State)]


def section_1():
    from fission180 import timeline_ops as T

    doc, body, _pad = block()
    step = moved(body, doc)
    edge = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(step.Shape.Edges)
        if near(e.CenterOfMass.z, 15) and near(e.BoundBox.YMax, 0)
    ][0]
    sk, _boss = boss_on(doc, body, step, 15, edge)
    _print(near(body.Shape.BoundBox.ZMax, 25), "1 before: up to 25", body.Shape.BoundBox)
    undo = len(doc.UndoNames)
    went = T.suppress(doc, step.Name)
    _print(went == [], "1 nothing goes off with the Move", went)
    _print(off(doc) == [step.Name], "1 only the Move is off", off(doc))
    box = body.Shape.BoundBox
    _print(near(sk.Placement.Base.z, 10), "1 the sketch lies on the block's top", sk.Placement)
    _print(near(box.ZMin, 0) and near(box.ZMax, 20), "1 the part: 0 to 20", box)
    _print(near(body.Shape.Volume, BLOCK + BOSS), "1 block and boss", body.Shape.Volume)
    _print(len(sk.ExternalGeo) == 3 and sk.ExternalGeometry, "1 the projected edge is linked")
    _print(not bad(doc), "1 no step is broken", bad(doc))
    _print(len(doc.UndoNames) == undo + 1, "1 one undo step", doc.UndoNames)
    doc.undo()
    T.recompute_kept(doc)
    _print(not off(doc) and near(body.Shape.BoundBox.ZMax, 25), "1 undo", body.Shape.BoundBox)
    doc.redo()
    T.recompute_kept(doc)
    _print(
        off(doc) == [step.Name] and near(body.Shape.BoundBox.ZMax, 20),
        "1 redo",
        body.Shape.BoundBox,
    )
    path = os.path.join(tempfile.mkdtemp(), "off.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    body = doc.getObject("Body")
    _print(near(body.Shape.Volume, BLOCK + BOSS) and not bad(doc), "1 saved and reopened", bad(doc))
    T.unsuppress(doc, step_name(doc))
    box = body.Shape.BoundBox
    _print(not off(doc) and near(box.ZMin, 5) and near(box.ZMax, 25), "1 on again: 5 to 25", box)
    _print(near(doc.getObject("OnTop").Placement.Base.z, 15), "1 the sketch is up again")
    App.closeDocument(doc.Name)


def step_name(doc):
    from fission180 import move

    return [o.Name for o in doc.Objects if move.is_move(o)][0]


def rounded(edge_of=None):
    doc, body, pad = block()
    step = body.newObject("PartDesign::Fillet", "Round")
    upright = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(pad.Shape.Edges)
        if near(e.CenterOfMass.x, 0) and near(e.CenterOfMass.y, 0)
    ]
    step.Base, step.Radius = (pad, upright), 3
    body.Tip = step
    doc.recompute()
    edge = None
    if edge_of is not None:
        edge = [
            "Edge%d" % (i + 1)
            for i, e in enumerate(step.Shape.Edges)
            if near(e.BoundBox.ZMin, 10) and near(e.BoundBox.ZMax, 10) and edge_of(e)
        ][0]
    sk, _boss = boss_on(doc, body, step, 10, edge)
    return doc, body, step, sk


def section_2():
    from fission180 import timeline_ops as T

    for what, edge_of in (
        ("", None),
        (" (with a far edge projected)", lambda e: near(e.BoundBox.XMin, 40)),
    ):
        doc, body, step, sk = rounded(edge_of)
        volume = body.Shape.Volume
        went = T.suppress(doc, step.Name)
        _print(
            went == [] and off(doc) == [step.Name],
            "2 only the fillet goes off" + what,
            (went, off(doc)),
        )
        _print(near(body.Shape.Volume, BLOCK + BOSS), "2 block and boss" + what, body.Shape.Volume)
        _print(
            not bad(doc) and sk.MapMode == "FlatFace", "2 the sketch is on the top" + what, bad(doc)
        )
        T.unsuppress(doc, step.Name)
        _print(
            near(body.Shape.Volume, volume) and not off(doc), "2 on again" + what, body.Shape.Volume
        )
        App.closeDocument(doc.Name)


def section_3():
    from fission180 import timeline_ops as T

    doc, body, pad = block()
    first, second = boss_on(doc, body, pad, 10)
    sk = body.newObject("Sketcher::SketchObject", "Third")
    sk.AttachmentSupport = [(second, top_face(second, 20))]
    sk.MapMode = "FlatFace"
    doc.recompute()
    sk.addGeometry(Part.Circle(sk.Placement.inverse().multVec(V(20, 15, 20)), V(0, 0, 1), 2), False)
    pin = body.newObject("PartDesign::Pad", "Pin")
    pin.Profile, pin.Length = sk, 5
    doc.recompute()
    whole = body.Shape.Volume
    went = T.suppress(doc, second.Name)
    _print(set(went) == {"Third", "Pin"}, "3 what lay on its own face goes off with it", went)
    _print(near(body.Shape.Volume, BLOCK), "3 the block is left", body.Shape.Volume)
    T.unsuppress(doc, second.Name)
    _print(near(body.Shape.Volume, whole) and not off(doc), "3 and comes back", body.Shape.Volume)
    App.closeDocument(doc.Name)


def section_4():
    from fission180 import timeline_ops as T

    doc, body, step, _sk = rounded(lambda e: hasattr(e.Curve, "Radius"))
    whole = body.Shape.Volume
    went = T.suppress(doc, step.Name)
    _print(set(went) == {"OnTop", "Boss"}, "4 a sketch with the round edge goes off", went)
    T.unsuppress(doc, step.Name)
    _print(near(body.Shape.Volume, whole) and not off(doc), "4 and comes back", body.Shape.Volume)
    App.closeDocument(doc.Name)


def section_5():
    from fission180 import timeline_ops as T

    doc, body, pad = block()
    step = moved(body, doc)
    boss_on(doc, body, step, 15)
    whole = body.Shape.Volume
    T.suppress(doc, [pad.Name, step.Name])
    _print({"OnTop", "Boss"} <= set(off(doc)), "5 nothing to lie on: all off", off(doc))
    T.unsuppress(doc, [pad.Name, step.Name])
    _print(
        near(body.Shape.Volume, whole) and not off(doc), "5 and back", (off(doc), body.Shape.Volume)
    )
    App.closeDocument(doc.Name)


def section_6():
    from fission180 import timeline_ops as T

    doc, body, _pad = block()
    step = moved(body, doc)
    plane = body.newObject("PartDesign::Plane", "Work")
    plane.AttachmentSupport = [(step, top_face(step, 15))]
    plane.MapMode = "FlatFace"
    doc.recompute()
    went = T.suppress(doc, step.Name)
    _print(
        went == [] and near(plane.Placement.Base.z, 10),
        "6 a plane on the top",
        (went, plane.Placement),
    )
    App.closeDocument(doc.Name)


def pulled(distance):
    from fission180 import presspull

    doc, body, pad = block()
    step = presspull.make(body, pad, [top_face(pad, 10)], distance)
    doc.recompute()
    return doc, body, step


def section_7():
    from fission180 import timeline_ops as T

    for distance, with_edge in ((4.0, False), (4.0, True), (-4.0, False)):
        what = " (%g%s)" % (distance, ", an edge projected" if with_edge else "")
        doc, body, step = pulled(distance)
        z = 10 + distance
        edge = None
        if with_edge:
            edge = [
                "Edge%d" % (i + 1)
                for i, e in enumerate(step.Shape.Edges)
                if near(e.BoundBox.ZMin, z) and near(e.BoundBox.XMin, 40)
            ][0]
        sk, _boss = boss_on(doc, body, step, z, edge)
        whole = 1200 * z + BOSS
        _print(near(body.Shape.Volume, whole), "7 before" + what, body.Shape.Volume)
        went = T.suppress(doc, step.Name)
        _print(
            went == [] and off(doc) == [step.Name], "7 only it goes off" + what, (went, off(doc))
        )
        _print(near(sk.Placement.Base.z, 10), "7 the sketch is on the top" + what, sk.Placement)
        _print(near(body.Shape.Volume, BLOCK + BOSS), "7 block and boss" + what, body.Shape.Volume)
        if with_edge:
            # (its curve waits where it is: it is linked again when the step is back on, below)
            there = [g for g in sk.ExternalGeo[2:] if near(g.StartPoint.x, 40)]
            _print(len(there) == 1, "7 the projected edge is in its place" + what)
        doc.undo()
        T.recompute_kept(doc)
        _print(near(body.Shape.Volume, whole) and not off(doc), "7 undo" + what, body.Shape.Volume)
        doc.redo()
        T.recompute_kept(doc)
        path = os.path.join(tempfile.mkdtemp(), "pressed.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        doc.recompute()
        body, sk = doc.getObject("Body"), doc.getObject("OnTop")
        _print(near(body.Shape.Volume, BLOCK + BOSS), "7 reopened" + what, body.Shape.Volume)
        T.unsuppress(doc, "PressPull")
        _print(near(body.Shape.Volume, whole), "7 on again" + what, body.Shape.Volume)
        _print(near(sk.Placement.Base.z, z) and not bad(doc), "7 the sketch too" + what, bad(doc))
        if with_edge:
            _print(len(sk.ExternalGeo) == 3 and sk.ExternalGeometry, "7 and its edge" + what)
        App.closeDocument(doc.Name)


def main():
    for section in (section_1, section_2, section_3, section_4, section_5, section_6, section_7):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("suppress-sketch done %d" % _count[0], flush=True)
