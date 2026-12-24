# SPDX-License-Identifier: LGPL-2.1-or-later
"""The circuit board in the 3D design (fission180/electronics_board3d.py) in real FreeCAD, no window; run by
Fission180Tests/unit/test_electronics_freecad.py. Everything is measured on the shapes, against numbers worked out by hand.
Prints "[Fission 180] electronics board3d ok|BAD <what>" and "... done <n>"."""

import math
import os
import tempfile
import time

import FreeCAD as App

from fission180 import bodies, components, electronics, timeline_ops
from fission180 import electronics_board3d as b3d
from fission180.ecad import board_ops, model, outline, place
from fission180.ecad.parts import packages
from fission180.ecad.units import MM

_count = [0]


def say(ok, what, detail=""):
    _count[0] += 1
    print("[Fission 180] electronics board3d %s %s%s" % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if str(detail) and not ok else ""), flush=True)


def close(a, b, within=1e-4):
    return abs(a - b) <= within


def new_doc(name="Lamp"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def thin(doc):
    """The thin path's board: 50 x 30 mm, corners of 3 mm, an LED, a resistor, a two pin header, one mounting hole."""
    design = model.new_design("Lamp")
    board_ops.set_outline(design, board_ops.rectangle(100 * MM, 100 * MM, 150 * MM, 130 * MM, 3 * MM))
    board_ops.place_footprint(design, packages.make("R_0805"), 120 * MM, 110 * MM, 90, reference="R1", value="330")
    board_ops.place_footprint(design, packages.make("LED_0805"), 130 * MM, 110 * MM, reference="D1", value="Red")
    board_ops.place_footprint(design, packages.make("PinHeader_1x02_2.54mm"), 106 * MM, 115 * MM, reference="J1")
    board_ops.add_mounting_hole(design, 145 * MM, 125 * MM)
    obj = electronics.create(doc, "Lamp", design=design)
    doc.clearUndos()
    return obj


def board_body(obj):
    return next(one for one in b3d.component(obj).Group if one.TypeId == "PartDesign::Body")


def shape_of(part):
    return bodies.global_shape(part if part.TypeId == "PartDesign::Body" else part.Group[0])


def box(shape):
    return shape.optimalBoundingBox(False, False)


def uid(obj, reference):
    return board_ops.footprint(electronics.read(obj), reference).uid


def part(obj, reference):
    return b3d.part_of(obj, uid(obj, reference))


def first():
    doc = new_doc()
    obj = thin(doc)
    report = b3d.update(obj)
    say(doc.UndoNames == ["3D PCB"], "one undo step", doc.UndoNames)
    say((report.board, report.made, report.words) == (True, 3, []), "a board and three parts", (report.made, report.words))
    board = b3d.component(obj)
    say(board.Label == "Lamp PCB" and board.Placement.isIdentity(), "its component", board.Label)
    shape = shape_of(board_body(obj))
    drill = [2 * math.pi * (h.width / 2 / MM) ** 2 for h in outline.holes(electronics.read(obj).board)]
    holes = outline.holes(electronics.read(obj).board)
    area = 50 * 30 - (4 - math.pi) * 9 - sum(math.pi * (h.width / 2 / MM) ** 2 for h in holes)
    say(len(drill) == 3 and close(shape.Volume, area * 1.6, 1e-3), "the board's volume", (shape.Volume, area * 1.6))
    b = box(shape)
    say(all(close(x, y) for x, y in zip((b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax), (0, 0, 0, 50, 30, 1.6))), "it lies on z = 0 at the origin", b)
    say(shape.isValid() and len(shape.Solids) == 1, "one valid solid")
    r = box(shape_of(part(obj, "R1")))
    # an 0805 is 2.0 x 1.25: turned by 90 degrees at (20, 20), 1.6 above the underside
    say(close((r.XMin + r.XMax) / 2, 20) and close((r.YMin + r.YMax) / 2, 20) and close(r.ZMin, 1.6) and r.YLength > r.XLength, "the resistor stands on the board, turned", r)
    d = box(shape_of(part(obj, "D1")))
    say(close((d.XMin + d.XMax) / 2, 30) and close(d.ZMin, 1.6) and d.XLength > d.YLength, "the LED beside it", d)
    j = box(shape_of(part(obj, "J1")))
    say(j.ZMin < 0 and j.ZMax > 1.6 + 5, "the header's pins go through the board", j)
    steps = [o.Label for o, _b in timeline_ops.steps(doc)]
    say(steps == ["Lamp PCB"], "one step in the timeline", steps)
    doc.recompute()
    say(not [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State], "nothing is left to recompute")
    say(not b3d.update(obj) and doc.UndoNames == ["3D PCB"], "a second update does nothing", doc.UndoNames)

    with electronics.edit(obj, "Move R1") as design:
        board_ops.move(design, [uid(obj, "R1")], 5 * MM, -2 * MM)
    r = box(shape_of(part(obj, "R1")))
    say(close((r.XMin + r.XMax) / 2, 25) and close((r.YMin + r.YMax) / 2, 22), "a part moved on the board moves in 3D (y up)", r)
    say(doc.UndoNames == ["Move R1", "3D PCB"], "in the same undo step", doc.UndoNames)
    doc.undo()
    r = box(shape_of(part(obj, "R1")))
    say(close((r.XMin + r.XMax) / 2, 20) and close((r.YMin + r.YMax) / 2, 20), "one Undo brings both back", r)
    doc.redo()
    doc.undo()
    with electronics.edit(obj, "Outline") as design:
        board_ops.set_outline(design, board_ops.rectangle(100 * MM, 90 * MM, 160 * MM, 130 * MM))
        board_ops.add_cutout(design, board_ops.rectangle(140 * MM, 95 * MM, 150 * MM, 100 * MM))
    shape = shape_of(board_body(obj))
    b = box(shape)
    want = (60 * 40 - 50 - sum(math.pi * (h.width / 2 / MM) ** 2 for h in holes)) * 1.6
    say(close(shape.Volume, want, 1e-3) and close(b.XMax, 60) and close(b.YMax, 40), "another outline with a cut-out", (shape.Volume, want))
    with electronics.edit(obj, "Open") as design:
        design.board.graphics.pop(0)
    say(close(shape_of(board_body(obj)).Volume, want, 1e-3), "an outline that is open for a moment leaves the board")
    say("open between" in getattr(board, b3d.NOTES), "... and says why", getattr(board, b3d.NOTES))
    doc.undo()
    with electronics.edit(obj, "Delete") as design:
        board_ops.delete(design, [uid(obj, "D1")])
    left = sorted(p.Label for p in b3d.parts_in(board).values())
    say(left == ["J1", "R1"] and not [o for o in doc.Objects if o.Label == "LED_0805"], "a deleted part goes, its body too", left)
    doc.undo()
    say(len(b3d.parts_in(board)) == 3 and shape_of(part(obj, "D1")).Volume > 0, "Undo brings it back")
    with electronics.edit(obj, "Thick") as design:
        board_ops.set_thickness(design, 800_000)
    say(close(box(shape_of(part(obj, "R1"))).ZMin, 0.8) and close(box(shape_of(board_body(obj))).ZMax, 0.8), "another thickness: the parts come down")
    doc.undo()

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-"), "lamp.FCStd")
    doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    obj = electronics.designs(doc)[0]
    say(not b3d.update(obj), "reopened: nothing to do")
    with electronics.edit(obj, "Move R1") as design:
        board_ops.move(design, [uid(obj, "R1")], 5 * MM, 0)
    say(close(box(shape_of(part(obj, "R1"))).XMin + box(shape_of(part(obj, "R1"))).XMax, 50), "reopened: it follows")
    App.closeDocument(doc.Name)


def turned():
    """A connector with 3 + 2 different pins at 0, 90 and 30 degrees, on both sides: every lead in its own hole."""
    doc = new_doc("Turned")
    design = model.new_design("Turned")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 100 * MM, 60 * MM))
    header = packages.make("PinHeader_1x03_2.54mm")
    header.models[0].offset = [0.0, 0.0, 0.0]
    n = 0
    for row, side in enumerate(("front", "back")):
        for column, angle in enumerate((0, 90, 30)):
            n += 1
            board_ops.place_footprint(design, header.copy(fresh=True), (15 + 30 * column) * MM, (15 + 30 * row) * MM, angle, side, reference="J%d" % n)
    # a lopsided one: its pads and its 3D model stand 4 mm beside its origin, to one side and up
    for fp in design.board.footprints:
        for pad in fp.pads:
            pad.x += 4 * MM
            pad.y += (1 if fp.side == "front" else -1) * 2 * MM
        fp.models[0].offset = [4.0, -2.0, 0.0]
    obj = electronics.create(doc, "Turned", design=design)
    b3d.update(obj)
    design = electronics.read(obj)
    for fp in design.board.footprints:
        leads = [s for s in shape_of(b3d.part_of(obj, fp.uid)).Solids if box(s).XLength < 1.5 and box(s).YLength < 1.5]
        spots = sorted((round(s.CenterOfMass.x, 3), round(s.CenterOfMass.y, 3)) for s in leads)
        pads = sorted((round(b3d.spot(design, *place.pad_position(fp, pad)).x, 3), round(b3d.spot(design, *place.pad_position(fp, pad)).y, 3)) for pad in fp.pads)
        same = len(spots) == 3 and all(math.dist(a, b) < 0.002 for a, b in zip(spots, pads))
        say(same, "%s, %s at %d degrees: each lead in its pad's hole" % (fp.reference, fp.side, fp.angle), (spots, pads))
        b = box(shape_of(b3d.part_of(obj, fp.uid)))
        up = b.ZMax > 1.6 + 8 and b.ZMin > -3.6 if fp.side == "front" else b.ZMin < -8 and b.ZMax < 1.6 + 3.6
        say(up, "%s: its long end is on its own side" % fp.reference, b)
    board = shape_of(board_body(obj))
    hits = [fp.reference for fp in design.board.footprints if board.common(shape_of(b3d.part_of(obj, fp.uid))).Volume > 1e-3]
    say(not hits, "no lead cuts into the board", hits)
    App.closeDocument(doc.Name)


def assembly():
    """The board in a turned component of an assembly: an update never moves it."""
    doc = new_doc("Case")
    obj = thin(doc)
    b3d.update(obj)
    board = b3d.component(obj)
    where = App.Placement(App.Vector(12, -7, 33), App.Rotation(App.Vector(1, 2, 3), 40))
    doc.openTransaction("Move")
    board.Placement = where
    doc.recompute()
    doc.commitTransaction()
    before = board.Placement.toMatrix()
    for _ in range(2):
        b3d.update(obj)
    with electronics.edit(obj, "Move all") as design:
        board_ops.move(design, [uid(obj, "J1")], 3 * MM, 0)
        board_ops.set_outline(design, board_ops.rectangle(90 * MM, 95 * MM, 150 * MM, 130 * MM))
    say(board.Placement.toMatrix() == before, "the board stands where the person put it")
    middle = where.inverse().multVec(shape_of(part(obj, "R1")).BoundBox.Center)
    say(close(middle.x, 20, 0.05) and close(middle.y, 20, 0.05), "its parts go with it", middle)
    say(electronics.read(obj).link.origin == [100 * MM, 130 * MM], "its origin stays where it was")
    # the whole component deleted: the electronics stay and work, Update brings a new one
    components.remove(doc, board)
    with electronics.edit(obj, "Move") as design:
        board_ops.move(design, [uid(obj, "J1")], MM, 0)
    say(b3d.component(obj) is None, "a deleted 3D board does not come back by itself")
    b3d.update(obj)
    say(len(b3d.parts_in(b3d.component(obj))) == 3, "3D PCB makes a new one")
    App.closeDocument(doc.Name)


def back():
    """Parts moved in 3D: in the plane, turned, turned over, lifted, tilted, locked."""
    from fission180 import transactions

    doc = new_doc("Back")
    obj = thin(doc)
    b3d.update(obj)
    b3d.component(obj).Placement = App.Placement(App.Vector(5, 6, 7), App.Rotation(App.Vector(1, 0, 0), 90))
    doc.recompute()
    r1 = part(obj, "R1")

    def put(name, placement, one=r1):
        with transactions.undo_step(doc, name):
            one.Placement = placement
            doc.recompute()

    def fp(reference="R1"):
        return board_ops.footprint(electronics.read(obj), reference)

    before = r1.Placement
    steps = len(doc.UndoNames)
    Z, X = App.Vector(0, 0, 1), App.Vector(1, 0, 0)
    put("Move", App.Placement(App.Vector(22.5, 18, 1.6), App.Rotation(Z, 90)))
    say((fp().x, fp().y, fp().angle) == (122_500_000, 112 * MM, 90), "a part moved in 3D moves its footprint (y down)", (fp().x, fp().y, fp().angle))
    say(len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == "Move", "one undo step", doc.UndoNames)
    doc.undo()
    say((fp().x, fp().y) == (120 * MM, 110 * MM) and b3d._same_place(r1.Placement, before), "one Undo takes both back")
    doc.redo()
    say(fp().x == 122_500_000 and doc.RedoCount == 0, "Redo")
    put("Turn", App.Placement(App.Vector(22.5, 18, 1.6), App.Rotation(Z, 30)))
    say(fp().angle == 30 and fp().side == "front", "turned about z", fp().angle)
    put("Lift", App.Placement(App.Vector(23, 18, 9), App.Rotation(Z, 30)))
    say(fp().x == 123 * MM and close(r1.Placement.Base.z, 1.6), "lifted: it moves along, and sits on the board again", r1.Placement)
    put("Tilt", App.Placement(App.Vector(23, 18, 1.6), App.Rotation(Z, 45).multiply(App.Rotation(X, 20))))
    say(fp().angle == 45 and close(r1.Placement.Rotation.multVec(Z).z, 1, 1e-9), "tilted: turned about z only", (fp().angle, r1.Placement))
    put("Over", App.Placement(App.Vector(23, 18, 1.6), App.Rotation(Z, 45).multiply(App.Rotation(X, 180))))
    say(fp().side == "back" and fp().angle == 45 and close(r1.Placement.Base.z, 0), "turned over: it is on the back", (fp().side, fp().angle, r1.Placement))
    say(all("F." not in layer for pad in fp().pads for layer in pad.layers), "... its pads too", fp().pads[0].layers)
    with electronics.edit(obj, "Lock") as design:
        board_ops.footprint(design, "J1").locked = True
    j1 = part(obj, "J1")
    was = App.Placement(j1.Placement)
    put("Move", App.Placement(App.Vector(1, 1, 1.6), App.Rotation()), j1)
    say(fp("J1").x == 106 * MM and b3d._same_place(j1.Placement, was), "a locked part stays", (fp("J1").x, j1.Placement))
    # a track that ends on a pad comes along
    with electronics.edit(obj, "Route") as design:
        x, y = place.pad_position(board_ops.footprint(design, "D1"), board_ops.footprint(design, "D1").pads[0])
        design.board.tracks.append(model.Track(x, y, x + 5 * MM, y, uid="t1"))
    d1 = part(obj, "D1")
    put("Move", App.Placement(d1.Placement.Base + App.Vector(1, 0, 0), d1.Placement.Rotation), d1)
    track = electronics.read(obj).board.tracks[0]
    say((track.x1 - x, track.x2 - x) == (1 * MM, 5 * MM), "a track on it stretches", (track.x1 - x, track.x2 - x))
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-"), "back.FCStd")
    doc.recompute()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    obj = electronics.designs(doc)[0]
    electronics.read(obj)
    r1 = part(obj, "R1")
    with transactions.undo_step(doc, "Move"):
        r1.Placement = App.Placement(r1.Placement.Base + App.Vector(1, 0, 0), r1.Placement.Rotation)
    say(board_ops.footprint(electronics.read(obj), "R1").x == 124 * MM, "reopened: still", board_ops.footprint(electronics.read(obj), "R1").x)
    App.closeDocument(doc.Name)


def own_shapes():
    """A board of another program, without its 3D models: Fission 180's shapes stand on its pads."""
    doc = new_doc("Own")
    design = model.new_design("Own")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 40 * MM, 30 * MM))
    chip = packages.make("R_1206")
    chip.name = "Resistor_SMD:R_1206_3216Metric"
    header = packages.make("PinHeader_1x03_2.54mm")
    header.name = "Connector:PinHeader_1x03_P2.54mm_Vertical"
    first = header.pads[0].x, header.pads[0].y
    for pad in header.pads:  # (its origin on pin 1, as KiCad draws them)
        pad.x, pad.y = pad.x - first[0], pad.y - first[1]
    point = packages.make("TestPoint_D1.5mm")
    point.name = "TestPoint:TestPoint_Pad_D1.5mm"
    for fp in (chip, header, point):
        fp.models = [model.Model3D("${KICAD9_3DMODEL_DIR}/Nowhere.3dshapes/%s.step" % fp.name.split(":")[1])]
    board_ops.place_footprint(design, chip, 10 * MM, 10 * MM, reference="R1")
    board_ops.place_footprint(design, header, 20 * MM, 10 * MM, reference="J1")
    board_ops.place_footprint(design, header.copy(), 30 * MM, 10 * MM, angle=90, side="back", reference="J2")
    board_ops.place_footprint(design, point, 10 * MM, 20 * MM, reference="TP1")
    obj = electronics.create(doc, "Own", design=design)
    report = b3d.update(obj)
    say(report.words == ["The 3D models of 3 parts are not on this computer: 3 show Fission 180's own shape."], "own shapes, said in one line", report.words)
    say(report.made == 3 and part(obj, "TP1") is None, "a test point has no body", report.made)
    b = box(shape_of(part(obj, "R1")))
    say(close(b.XLength, 3.2) and close(b.YLength, 1.6) and close(b.Center.x, 10) and close(b.Center.y, 20) and close(b.ZMin, 1.6), "the chip", b)
    b = box(shape_of(part(obj, "J1")))  # pins at y 20, 17.46, 14.92; the plastic 1.27 further on both sides
    say(close(b.XMin, 18.73) and close(b.YMax, 21.27) and close(b.YMin, 13.65) and b.ZMin < 0 < 1.6 < b.ZMax, "the header on its pins, its origin on pin 1", b)
    fp = board_ops.footprint(electronics.read(obj), "J2")
    spots = [board_ops.pad_box(fp, pad) for pad in fp.pads]
    middle = [(min(s[i] for s in spots) + max(s[i + 2] for s in spots)) / 2 for i in (0, 1)]
    b = box(shape_of(part(obj, "J2")))
    say(close(b.Center.x, middle[0] / 1e6) and close(b.Center.y, 30 - middle[1] / 1e6) and b.ZMin < -8, "one on the back, turned", (b, middle))
    App.closeDocument(doc.Name)


def trimmed():
    """The print on the board ends at its edge and at a cut-out."""
    from fission180 import electronics_board3d_look as look

    design = model.new_design("Trimmed")
    board_ops.set_outline(design, board_ops.circle(10 * MM, 10 * MM, 10 * MM) + board_ops.circle(10 * MM, 10 * MM, 2 * MM))
    design.board.graphics.append(model.Graphic("line", [(0, 10 * MM), (20 * MM, 10 * MM)], width=MM, layer="F.SilkS"))
    design.board.graphics.append(model.Graphic("line", [(0, MM), (20 * MM, MM)], width=MM, layer="F.SilkS"))
    image, box_ = look.image_of(design, False, 10)
    there = [image.pixelColor(round(x * 10), round(y * 10)).alpha() for x, y in ((5, 10), (10, 10), (1, 1), (10, 1), (18, 1))]
    say(there == [255, 0, 0, 255, 0], "the print ends at the board's edge", there)


def models():
    doc = new_doc("Models")
    design = model.new_design("Models")
    board_ops.set_outline(design, board_ops.circle(20 * MM, 20 * MM, 15 * MM))
    fp = packages.make("R_1206")
    fp.models = [model.Model3D("${KICAD9_3DMODEL_DIR}/Nowhere.3dshapes/R_1206.wrl")]
    fp.name = "Sensor_of_ours"  # (a name that says nothing)
    drawn = fp.copy()
    fp.graphics = [one for one in fp.graphics if one.layer == "F.CrtYd"]
    board_ops.place_footprint(design, fp, 20 * MM, 20 * MM, reference="R1")
    obj = electronics.create(doc, "Models", design=design)
    report = b3d.update(obj)
    say(len(report.words) == 1 and "not on this computer" in report.words[0] and "plain box" in report.words[0], "a missing model is said", report.words)
    x1, y1, x2, y2 = b3d.courtyard(electronics.read(obj).board.footprints[0])
    b = box(shape_of(part(obj, "R1")))
    say(close(b.XLength, x2 - x1) and close(b.YLength, y2 - y1) and close(b.ZMin, 1.6), "... and a box of its courtyard stands there", b)
    with electronics.edit(obj, "Place") as d:
        board_ops.place_footprint(d, drawn, 20 * MM, 10 * MM, reference="U1")
    b = box(shape_of(part(obj, "U1")))
    say(close(b.XLength, 3.2) and close(b.YLength, 1.6) and "1 shows a plain body of the size it is drawn" in b3d.notes(obj)[0], "one with a drawing is as large as it is drawn", (b, b3d.notes(obj)))
    with electronics.edit(obj, "Delete") as d:
        board_ops.delete(d, [board_ops.footprint(d, "U1").uid])

    import Import
    import Part

    folder = tempfile.mkdtemp(prefix="fission180-models-")
    os.makedirs(os.path.join(folder, "Nowhere.3dshapes"))
    wedge = Part.makeBox(3, 1, 0.5).fuse(Part.makeBox(1, 1, 2)).removeSplitter()  # its tall end at x 0..1
    wedge.exportStep(os.path.join(folder, "Nowhere.3dshapes", "R_1206.step"))
    was = b3d.model_folder()
    try:
        b3d.set_model_folder(folder)
        names = doc.UndoNames
        report = b3d.update(obj)
        say((report.changed, report.words) == (1, []), "the folder chosen: the STEP file is taken", (report.changed, report.words))
        say(len(doc.UndoNames) == len(names) + 1, "... in one undo step", doc.UndoNames)
        s = shape_of(part(obj, "R1"))
        say(close(s.Volume, 3 * 0.5 + 1.5) and close(box(s).XMin, 15) and close(box(s).ZMax, 3.6), "its size and place", (s.Volume, box(s)))
        with electronics.edit(obj, "Turn the model") as design:
            design.board.footprints[0].models[0].rotate = [0.0, 0.0, 90.0]
            design.board.footprints[0].models[0].offset = [1.0, 0.0, 0.0]
        b = box(shape_of(part(obj, "R1")))
        # turned by -90 about z (clockwise from above): x 0..3 runs down in y, y 0..1 to the right in x; then 1 mm to the right
        say(all(close(v, w) for v, w in zip((b.XMin, b.XMax, b.YMin, b.YMax), (16, 17, 12, 15))), "Model3D.rotate and offset as KiCad's", b)
        with electronics.edit(obj, "Scale the model") as design:
            design.board.footprints[0].models[0].scale = [1.0, 1.0, 2.0]
        say(close(box(shape_of(part(obj, "R1"))).ZLength, 4), "Model3D.scale")
    finally:
        b3d.set_model_folder(was)
    App.closeDocument(doc.Name)


def odd():
    """Slots, holes over the edge (castellated), holes into each other, two boards in one."""
    doc = new_doc("Odd")
    design = model.new_design("Odd")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 20 * MM, 10 * MM))
    design.board.graphics += board_ops._edge_graphics(board_ops.rectangle(30 * MM, 0, 40 * MM, 10 * MM))
    fp = model.BoardFootprint(name="Odd", x=10 * MM, y=5 * MM, kind="through_hole", in_bom=False)
    fp.pads = [
        model.Pad("1", "thru", "oval", 0, 0, 0, 3 * MM, 2 * MM, 2 * MM, 1 * MM, layers=["*.Cu"], uid="a"),
        model.Pad("2", "thru", "circle", 10 * MM, 0, 0, 2 * MM, 2 * MM, 1 * MM, layers=["*.Cu"], uid="b"),
        model.Pad("3", "npth", "circle", -5 * MM, 0, 0, 1 * MM, 1 * MM, 2 * MM, layers=["*.Cu"], uid="c"),
        model.Pad("4", "npth", "circle", -5 * MM, 1 * MM, 0, 1 * MM, 1 * MM, 2 * MM, layers=["*.Cu"], uid="d"),
    ]
    design.board.footprints.append(fp)
    obj = electronics.create(doc, "Odd", design=design)
    b3d.update(obj)
    shape = shape_of(board_body(obj))
    lens = 2 * math.acos(0.5) - 0.5 * math.sqrt(3)  # two circles of r 1, 1 apart
    slot = 1 * 1 + math.pi / 4
    want = 1.6 * (200 + 100 - slot - math.pi * 0.25 / 2 - (2 * math.pi - lens))
    say(close(shape.Volume, want, 1e-3) and len(shape.Solids) == 2, "slot, half hole, holes into each other, two boards", (shape.Volume, want))
    say(shape.isValid(), "a valid shape")
    App.closeDocument(doc.Name)


def copper():
    """Copper as bodies: a trace of 1 mm on the back, a pad with a hole."""
    doc = new_doc("Coil")
    design = model.new_design("Coil")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 30 * MM, 20 * MM))
    design.board.tracks.append(model.Track(5 * MM, 5 * MM, 15 * MM, 5 * MM, 1 * MM, "B.Cu", uid="t"))
    board_ops.add_mounting_hole(design, 20 * MM, 10 * MM, 2 * MM, 4 * MM)
    obj = electronics.create(doc, "Coil", design=design)
    b3d.update(obj)
    count = len(doc.Objects)
    with electronics.edit(obj, "3D PCB Settings") as design:
        design.link.copper = True
    body = next((one for one in b3d.component(obj).Group if one.Label == "Copper"), None)
    want = 0.035 * (10 * 1 + math.pi * 0.25 + 2 * math.pi * (4 - 1))
    say(body is not None and close(shape_of(body).Volume, want, want * 0.005), "copper as a body", body and (shape_of(body).Volume, want))
    b = box(shape_of(body))
    say(close(b.ZMin, -0.035) and close(b.ZMax, 1.635), "on both sides", b)
    with electronics.edit(obj, "Wider") as design:
        design.board.tracks[0].width = 2 * MM
    say(shape_of(body).Volume > want * 1.3, "it follows a trace", shape_of(body).Volume)
    with electronics.edit(obj, "3D PCB Settings") as design:
        design.link.copper = False
    say(len(doc.Objects) == count, "switched off: gone", (len(doc.Objects), count))
    App.closeDocument(doc.Name)


def seen_at(pieces, point, up):
    """(red, green, blue, how solid) of the pictures of a render's part at a point, seen against `up`."""
    import numpy as np
    from PySide import QtGui

    for points, triangles, normals, look, uvs in pieces:
        if "decal" not in look or normals[0] @ np.array(up) < 0.9:
            continue
        for n, (a, b, c) in enumerate(points[triangles]):
            flat = np.array([b - a, c - a, np.array(up)]).T
            if abs(np.linalg.det(flat)) < 1e-9:
                continue
            s, t, _off = np.linalg.solve(flat, np.array(point) - a)
            if min(s, t, 1 - s - t) < -1e-9:
                continue
            u, v = uvs[3 * n] * (1 - s - t) + uvs[3 * n + 1] * s + uvs[3 * n + 2] * t
            image = QtGui.QImage(look["decal"])
            color = image.pixelColor(min(image.width() - 1, int(u * image.width())), min(image.height() - 1, int((1 - v) * image.height())))
            return color.red(), color.green(), color.blue(), color.alpha()
    return None


def gold(color):
    return color is not None and color[3] > 240 and color[0] > 180 and color[2] < 130


def printed():
    """What a render and a USDZ file get of the print: pictures that lie where the copper is."""
    from fission180 import decal, export, export_report, export_usd, render, render_images, render_live

    # a common decal, read in the same way (that these come out right is measured by render_check, with the renderer)
    import numpy as np

    folder = tempfile.mkdtemp()
    four = np.zeros((64, 64, 4), dtype=np.uint8)
    four[:32, :32], four[:32, 32:], four[32:, :32] = (220, 25, 25, 255), (25, 180, 40, 255), (25, 50, 220, 255)
    path = os.path.join(folder, "four.png")
    with open(path, "wb") as handle:
        handle.write(render_images.png_bytes(four))
    doc = new_doc("Decal")
    plate = bodies.new_body(doc, "Plate")
    solid = plate.newObject("PartDesign::AdditiveBox", "Box")
    solid.Length = solid.Width = 40
    solid.Height = 5
    doc.recompute()
    top = next("Face%d" % n for n, f in enumerate(plate.Shape.Faces, 1) if f.CenterOfMass.z > 4.99)
    flat = decal.make(plate, top, App.Vector(20, 20, 5), path, (64, 64))
    doc.recompute()
    middle, x, y, _z = decal.centre(flat)
    pieces, reach = render.Decal_(flat, 0.1).pieces, flat.BaseWidth / 4
    got = [seen_at(pieces, tuple(middle + x * (a * reach) + y * (b * reach)), (0, 0, 1)) for a, b in ((-1, 1), (1, 1), (-1, -1), (1, -1))]
    say([c and c[:3] for c in got[:3]] == [(220, 25, 25), (25, 180, 40), (25, 50, 220)] and got[3][3] == 0, "a decal read as the renderer reads it", got)
    App.closeDocument(doc.Name)

    doc = new_doc("Printed")
    design = model.new_design("Printed")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 30 * MM, 20 * MM))
    design.board.tracks.append(model.Track(5 * MM, 5 * MM, 15 * MM, 5 * MM, 1 * MM, "B.Cu", uid="t"))
    board_ops.add_mounting_hole(design, 20 * MM, 12 * MM, 2 * MM, 4 * MM)
    obj = electronics.create(doc, "Printed", design=design)
    b3d.update(obj)
    b3d.component(obj).Placement = App.Placement(App.Vector(100, 0, 7), App.Rotation(App.Vector(0, 0, 1), 90))
    doc.recompute()
    body = board_body(obj)

    def spot(x, y, z):  # (y down on the board, up in the design)
        return tuple(body.getGlobalPlacement().multVec(App.Vector(x, 20 - y, z)))

    pieces = render.Part_(body, 0.1).smoothed()
    up, down = (0, 0, 1), (0, 0, -1)
    say(sum("decal" in one[3] for one in pieces) == 2, "a picture on each side", len(pieces))
    ring = [seen_at(pieces, spot(21.5, 12, 1.6), up), seen_at(pieces, spot(21.5, 12, 0), down)]
    say(gold(ring[0]) and gold(ring[1]), "a pad is bare copper on both sides, on a board that was moved and turned", ring)
    other = [seen_at(pieces, spot(x, y, 1.6), up) for x, y in ((21.5, 8), (8.5, 12), (20, 12), (10, 5))]
    say(all(one is not None and one[3] == 0 for one in other), "nothing where nothing is: beside it, in its hole, over a trace of the other side", other)
    trace = seen_at(pieces, spot(10, 5, 0), down)
    say(trace is not None and trace[3] == 255 and trace[1] > trace[0] and not gold(trace), "the trace on the back is under the mask", trace)
    high = [one[0][:, 2] for one in pieces if "decal" in one[3]]
    say(any(close(z.min(), 7 + 1.62) for z in high) and any(close(z.max(), 7 - 0.02) for z in high), "just over each side", high)

    path = os.path.join(folder, "board.usdz")
    export._export_scene(doc, [body], path, "Medium", None, None, False, None)
    back = export_usd.read_usdz(path)
    say(back["files"] == ["design.usda", "textures/picture_1.png", "textures/picture_2.png"] and back["aligned"] and back["stored"], "USDZ takes the pictures along", back["files"])
    text = back["layer"]
    say(text.count("primvars:st = ") == 2 and text.count("@textures/picture_") == 2 and "print, underside" in text, "its layer lays them on the board")
    said = {fmt: [one["text"] for one in export_report.losses(doc, [body], fmt) if one["key"] == "print"] for fmt in ("STEP", "3MF", "USDZ")}
    say(len(said["STEP"]) == len(said["3MF"]) == 1 and "USDZ" in said["STEP"][0] and not said["USDZ"], "the others say that they do not", said)

    was = render_live.fingerprint(body)
    with electronics.edit(obj, "Wider") as design:
        design.board.tracks[0].width = 3 * MM
    pieces = render.Part_(body, 0.1).smoothed()
    wide = seen_at(pieces, spot(10, 6.2, 0), down)
    say(render_live.fingerprint(body) != was and wide is not None and wide[3] == 255, "the live render sees a changed trace", wide)
    with electronics.edit(obj, "3D PCB Settings") as design:
        design.link.options["plain"] = True
    say(not any("decal" in one[3] for one in render.Part_(body, 0.1).pieces), "print switched off: not in the render")
    App.closeDocument(doc.Name)


def many():
    doc = new_doc("Many")
    design = model.new_design("Many")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 200 * MM, 150 * MM))
    kinds = [packages.make(name) for name in ("R_0603", "R_0805", "LED_0805", "PinHeader_1x02_2.54mm")]
    for n in range(300):
        board_ops.place_footprint(design, kinds[n % 4].copy(fresh=True), (5 + 9 * (n % 20)) * MM, (5 + 9 * (n // 20)) * MM, reference="X%d" % n)
    for n in range(400):
        design.board.vias.append(model.Via((3 + 9 * (n % 20)) * MM, (1 + 7 * (n // 20)) * MM))
    obj = electronics.create(doc, "Many", design=design)
    t = time.perf_counter()
    b3d.update(obj)
    first_ = time.perf_counter() - t
    say(len(b3d.parts_in(b3d.component(obj))) == 300, "300 parts")
    steps = [b3d._shape_step(p).Shape for p in b3d.parts_in(b3d.component(obj)).values()]
    say(steps[0].isPartner(steps[4]) and not steps[0].isPartner(steps[1]), "equal parts share one shape")
    one = uid(obj, "X100")
    times = []
    for _ in range(5):
        t = time.perf_counter()
        with electronics.edit(obj, "Move", ["board_footprints"]) as design:
            board_ops.move(design, [one], 100_000, 0)
        times.append(time.perf_counter() - t)
    electronics.unfollow(b3d._follow)
    t = time.perf_counter()
    with electronics.edit(obj, "Move", ["board_footprints"]) as design:
        board_ops.move(design, [one], 100_000, 0)
    bare = time.perf_counter() - t
    electronics.follow(b3d._follow)
    print("[Fission 180] electronics board3d took %.1f s for 300 parts, then %.0f ms for one moved (%.0f ms without the 3D board)" % (first_, sorted(times)[2] * 1000, bare * 1000))
    say(first_ < 30, "300 parts in under 30 s", first_)
    App.closeDocument(doc.Name)


def main():
    for part_ in (first, turned, assembly, back, models, trimmed, own_shapes, odd, copper, printed, many):
        try:
            part_()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            say(False, "%s stopped" % part_.__name__, exc)
    print("[Fission 180] electronics board3d done %d" % _count[0], flush=True)
