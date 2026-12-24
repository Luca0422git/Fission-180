# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board's outline and its sketch follow each other (fission180/electronics_sketch.py), in real FreeCAD without a window;
run by Fission180Tests/unit/test_electronics_freecad.py. Prints "[Fission 180] electronics outline ok|BAD <what>" and
"... done <n>"."""

import math
import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

from fission180 import bodies, electronics, transactions
from fission180 import electronics_board3d as b3d
from fission180 import electronics_sketch as es
from fission180.ecad import board_ops, model, outline
from fission180.ecad.units import MM

from . import elec_board3d_check as bc

_count = [0]
V = App.Vector


def say(ok, what, detail=""):
    _count[0] += 1
    print("[Fission 180] electronics outline %s %s%s" % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if str(detail) and not ok else ""), flush=True)


def sketch_in(doc, placement=None):
    """60 x 40 mm from (10, 5): four lines with dimensions; a hole of 6 mm; a rounded slot for a cable, 12 x 4."""
    body = bodies.new_body(doc, "Case")
    if placement is not None:
        body.Placement = placement
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    C = Sketcher.Constraint
    corners = [V(10, 5, 0), V(70, 5, 0), V(70, 45, 0), V(10, 45, 0)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)
    for n in range(4):
        sketch.addConstraint(C("Coincident", n, 2, (n + 1) % 4, 1))
    sketch.addConstraint([C("Horizontal", 0), C("Vertical", 1), C("Horizontal", 2), C("Vertical", 3)])
    sketch.addConstraint(C("DistanceX", -1, 1, 0, 1, 10.0))
    sketch.addConstraint(C("DistanceY", -1, 1, 0, 1, 5.0))
    wide = sketch.addConstraint(C("DistanceX", 0, 1, 0, 2, 60.0))
    sketch.renameConstraint(wide, "wide")
    high = sketch.addConstraint(C("DistanceY", 1, 1, 1, 2, 40.0))
    sketch.renameConstraint(high, "high")
    sketch.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 3), False)
    sketch.addGeometry(Part.LineSegment(V(40, 30, 0), V(48, 30, 0)), False)
    sketch.addGeometry(Part.ArcOfCircle(V(48, 30, 0), V(50, 32, 0), V(48, 34, 0)), False)
    sketch.addGeometry(Part.LineSegment(V(48, 34, 0), V(40, 34, 0)), False)
    sketch.addGeometry(Part.ArcOfCircle(V(40, 34, 0), V(38, 32, 0), V(40, 30, 0)), False)
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(70, 45, 0)), True)
    doc.recompute()
    return sketch


HOLES = math.pi * 9 + 8 * 4 + math.pi * 4


def volume(obj):
    return bc.shape_of(bc.board_body(obj)).Volume


def size(obj):
    b = bc.box(bc.board_body(obj).Tip.Shape)
    return round(b.XLength, 4), round(b.YLength, 4)


def by_number(design, sketch, index):
    uid = es._uid(sketch, sketch.getGeometryId(index))
    return next(one for one in design.board.graphics if one.uid == uid)


def follows():
    doc = bc.new_doc("Outline")
    tilt = App.Placement(V(3, 4, 5), App.Rotation(V(1, 0, 0), 90))
    sketch = sketch_in(doc, tilt)
    obj = electronics.create(doc, "Lamp")
    doc.clearUndos()
    es.link(obj, sketch)
    say(doc.UndoNames == ["Create Associative PCB"], "one undo step", doc.UndoNames)
    found = outline.loops(electronics.read(obj).board)
    say([(len(one.pieces), one.depth, one.closed) for one in found] == [(4, 0, True), (4, 1, True), (1, 1, True)], "outer edge, slot and hole", [(len(one.pieces), one.depth) for one in found])
    say(sorted(p[0] for p in found[1].pieces) == ["arc", "arc", "line", "line"], "arcs stay arcs")
    say(bc.close(volume(obj), (2400 - HOLES) * 1.6, 1e-3), "the board's volume", (volume(obj), (2400 - HOLES) * 1.6))
    board = b3d.component(obj)
    say(board.Placement.isSame(sketch.getGlobalPlacement(), 1e-9), "the board lies on the sketch's plane", board.Placement)
    where = bc.shape_of(bc.board_body(obj)).BoundBox
    target = sketch.Shape.copy()
    target.Placement = sketch.getGlobalPlacement()
    say(bc.close(where.XMin, target.BoundBox.XMin, 1e-3) and bc.close(where.ZMax, target.BoundBox.ZMax, 1e-3), "in space", (where, target.BoundBox))

    with transactions.undo_step(doc, "Wider"):
        sketch.setDatum("wide", App.Units.Quantity("80 mm"))
        doc.recompute()
    say(size(obj) == (80, 40), "the sketch wider: the board too", size(obj))
    say(doc.UndoNames[0] == "Wider" and len(doc.UndoNames) == 2, "in the same step", doc.UndoNames)
    doc.undo()
    say(size(obj) == (60, 40) and bc.close(sketch.getDatum("wide").Value, 60), "one Undo", size(obj))
    doc.recompute()
    say(doc.RedoCount == 1, "Redo is still there after a recompute", doc.RedoCount)
    doc.redo()
    say(size(obj) == (80, 40), "Redo", size(obj))
    doc.undo()
    with transactions.undo_step(doc, "Open"):
        sketch.delGeometries([5])
    say(bc.close(volume(obj), (2400 - HOLES) * 1.6, 1e-3), "open for a moment: the board waits", volume(obj))
    with transactions.undo_step(doc, "Close"):
        sketch.addGeometry(Part.LineSegment(V(40, 30, 0), V(48, 30, 0)), False)
    say(bc.close(volume(obj), (2400 - HOLES) * 1.6, 1e-3) and len(outline.loops(electronics.read(obj).board)) == 3, "closed again")
    App.closeDocument(doc.Name)


def gives():
    doc = bc.new_doc("Back")
    sketch = sketch_in(doc)
    obj = electronics.create(doc, "Lamp")
    es.link(obj, sketch)
    board = b3d.component(obj)
    was = App.Placement(board.Placement)
    with electronics.edit(obj, "Move the hole") as design:
        board_ops.move(design, [by_number(design, sketch, 4).uid], 5 * MM, -2 * MM)
    hole = next(g for g in sketch.Geometry if g.TypeId == "Part::GeomCircle")
    say((hole.Center - V(25, 17, 0)).Length < 1e-6, "a cut-out moved on the board moves in the sketch", hole.Center)
    with electronics.edit(obj, "Right edge") as design:
        board_ops.move(design, [by_number(design, sketch, 1).uid], 10 * MM, 0)
    say(bc.close(sketch.getDatum("wide").Value, 70, 1e-6), "an edge moved: the dimension follows", sketch.getDatum("wide"))
    say(sketch.Constraints[10].Driving and size(obj) == (70, 40), "... it is still a dimension, the board has the size", (size(obj)))
    say(doc.UndoNames[0] == "Right edge", "one step", doc.UndoNames)
    doc.undo()
    say(bc.close(sketch.getDatum("wide").Value, 60, 1e-6) and size(obj) == (60, 40), "one Undo", size(obj))
    with electronics.edit(obj, "Bigger") as design:
        board_ops.set_outline(design, board_ops.rectangle(100 * MM, 50 * MM, 175 * MM, 100 * MM))
    say(size(obj) == (75, 50) and bc.close(sketch.getDatum("high").Value, 50, 1e-6), "another rectangle on the board: the sketch keeps its dimensions", (size(obj), sketch.getDatum("high")))
    say(bc.close(sketch.Geometry[0].StartPoint.x, 0, 1e-6) and bc.close(sketch.Geometry[0].StartPoint.y, 0, 1e-6), "at its place", sketch.Geometry[0].StartPoint)
    with electronics.edit(obj, "Cut-out") as design:
        board_ops.add_cutout(design, board_ops.rectangle(150 * MM, 60 * MM, 160 * MM, 70 * MM))
    say(len(sketch.Geometry) == 14 and es.problem(sketch) == "", "a new cut-out comes into the sketch", (len(sketch.Geometry), es.problem(sketch)))
    say(all(one.uid in electronics.read(obj).link.options["outline_uids"] for one in electronics.read(obj).board.graphics), "all of it is linked")
    with electronics.edit(obj, "Delete") as design:
        board_ops.delete(design, [by_number(design, sketch, n).uid for n in range(10, 14)])
    say(len(sketch.Geometry) == 10, "deleted on the board: gone in the sketch", len(sketch.Geometry))

    sketch.setExpression("Constraints[10]", "3 * 25 mm")
    doc.recompute()
    before = electronics.read(obj).board.to_dict()
    try:
        with electronics.edit(obj, "Refused") as design:
            board_ops.move(design, [by_number(design, sketch, 1).uid], 10 * MM, 0)
        said = ""
    except electronics.ElectronicsError as exc:
        said = str(exc)
    say("formula" in said and "3 * 25" in said, "a size worked out by a formula: refused, with the reason", said)
    say(electronics.read(obj).board.to_dict() == before and size(obj) == (75, 50), "... nothing changed", size(obj))
    say(sketch.Constraints[10].Driving and sketch.solve() == 0 and "Refused" not in doc.UndoNames, "... the sketch neither", doc.UndoNames)
    say(board.Placement.toMatrix() == was.toMatrix(), "the board's component never moved")

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-"), "outline.FCStd")
    doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    obj = electronics.designs(doc)[0]
    sketch = es.linked(obj)
    with transactions.undo_step(doc, "Higher"):
        sketch.setDatum("high", App.Units.Quantity("44 mm"))
        doc.recompute()
    say(size(obj) == (75, 44), "reopened: it follows", size(obj))
    es.unlink(obj)
    with transactions.undo_step(doc, "Higher"):
        sketch.setDatum("high", App.Units.Quantity("40 mm"))
        doc.recompute()
    say(size(obj) == (75, 44) and es.linked(obj) is None, "the link broken: the board stays", size(obj))
    say(es.before(obj) is sketch, "the sketch it followed is remembered")
    steps = doc.UndoCount
    say(es.link_again(obj) is sketch and size(obj) == (75, 40) and doc.UndoCount == steps + 1, "linked again, as the sketch is now", size(obj))
    doc.undo()
    say(size(obj) == (75, 44) and es.linked(obj) is None and es.before(obj) is sketch, "... undone", size(obj))
    doc.redo()
    say(es.linked(obj) is sketch and es.before(obj) is None, "... and redone")
    App.closeDocument(doc.Name)


def others():
    doc = bc.new_doc("Others")
    body = bodies.new_body(doc, "Lid")
    step = body.newObject("PartDesign::Feature", "Lid")
    step.Shape = Part.makeCylinder(20, 5).cut(Part.makeBox(5, 5, 5))
    body.Tip = step
    body.Placement = App.Placement(V(1, 2, 3), App.Rotation(V(0, 1, 0), 30))
    doc.recompute()
    top = next("Face%d" % (n + 1) for n, f in enumerate(step.Shape.Faces) if f.BoundBox.ZMin > 4.9)
    obj = electronics.create(doc, "Round")
    with transactions.undo_step(doc, "From a face"):
        sketch = es.sketch_of_face(body, top)
        doc.recompute()
    say(es.problem(sketch) == "", "a face's edges as a sketch", es.problem(sketch))
    es.link(obj, sketch)
    area = math.pi * 400 - 25
    say(bc.close(volume(obj), area * 1.6, 1e-2), "a board of its size", (volume(obj), area * 1.6))
    there = bodies.global_shape(body).getElement(top).CenterOfMass
    under = min((f for f in bc.shape_of(bc.board_body(obj)).Faces), key=lambda f: f.CenterOfMass.distanceToPoint(there))
    say(under.CenterOfMass.distanceToPoint(there) < 1e-3, "it lies on the face", under.CenterOfMass)
    curved = body.newObject("Sketcher::SketchObject", "Curved")
    spline = Part.BSplineCurve()
    spline.interpolate([V(0, 0, 0), V(10, 6, 0), V(20, 0, 0)])
    curved.addGeometry([spline, Part.LineSegment(V(20, 0, 0), V(0, 0, 0))], False)
    doc.recompute()
    other = electronics.create(doc, "Free")
    es.copy(other, curved)
    want = Part.Face(Part.Wire([spline.toShape(), Part.makeLine(V(20, 0, 0), V(0, 0, 0))])).Area
    say(bc.close(volume(other), want * 1.6, 0.2) and es.linked(other) is None, "a free curve, copied", (volume(other), want * 1.6))
    empty = body.newObject("Sketcher::SketchObject", "Empty")
    say("no lines" in es.problem(empty), "an empty sketch is told apart")
    empty.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 0, 0)), False)
    say("no board outline" in es.problem(empty), "an open one too", es.problem(empty))
    App.closeDocument(doc.Name)


def main():
    for part in (follows, gives, others):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            say(False, "%s stopped" % part.__name__, exc)
    print("[Fission 180] electronics outline done %d" % _count[0], flush=True)
