# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step that takes something from another part goes on taking it from where that part stood (stood.py), in real
FreeCAD without a window (2026-12-30).

    freecadcmd -c "from Fission180Tests.headless import stood_check as c; c.main()"
    ... c.main("stays", "a cut", "a Combine")   only this part, only these kinds of step

Each design is built twice; in the one nothing moves. The step has to come out the same in both.

  stays      each kind of step: the other part is moved, put on a joint, the step's own part is moved and turned:
             the design computed again, then the other part given another size
  follows    a captured Move, or a joint with an offset, stands BEFORE the step and is edited, taken away, or a size
             under the joint changes: the step comes out as in a design where it was so from the start. What moved
             the part after the step still counts for nothing; a joint that is dragged does not either
  marker     the history marker goes before the step, the part is moved with Capture Position, the marker goes back
  button     use_now: as if the step had been made where the part stands now
  undo       the note goes with the Undo of the move and comes with its Redo, and marks nothing for recompute; a move
             outside an undo step that is taken back leaves nothing
  saved      a design saved without notes (as before there were any) keeps its shapes when it is opened, computed and
             its part moved; one with notes as well
  copies     Paste New of a component whose step has a note
  edited     the bodies a step goes through are asked anew (its dialog, another value) with the part out of its way
  again      a step built again with the values it has (OK in its dialog)
  of_7_1_1, other_design  copies pasted by 0.1.0-beta.7.1.1; steps with a note copied into another design
  added      a body added to a step after a part was moved, or put in the place of another one: as if it had been in
             the step from the start; the same for a step that is replaced by one of another kind
  deleted    a Combine keeps the shape of a tool body that is deleted, wherever its own part stands by then

Prints "stood ok|BAD <what>", then "stood done <n>"."""

import importlib
import os
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]
ONLY = []  # kinds of steps to do (none: all)


def check(ok, what, detail=""):
    _count[0] += 1
    print("stood %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


# -- the designs ----------------------------------------------------------------------------------------------------
def _face(obj, far):
    faces = obj.Shape.Faces
    return "Face%d" % (1 + max(range(len(faces)), key=lambda i: far(faces[i].CenterOfMass)))


def _edge(obj, far):
    edges = obj.Shape.Edges
    return "Edge%d" % (1 + max(range(len(edges)), key=lambda i: far(edges[i].CenterOfMass)))


def _corner(obj):
    """The highest corner of a box."""
    points = [v.Point for v in obj.Shape.Vertexes]
    return obj, "Vertex%d" % (1 + max(range(len(points)), key=lambda i: 100 * points[i].z - points[i].x - points[i].y))


def _origin(holder, role):
    return [o for o in holder.Origin.OriginFeatures if o.Role == role][0]


def _plane(body, role, at):
    plane = body.newObject("PartDesign::Plane", "Plane")
    plane.AttachmentSupport = [(_origin(body, role), "")]
    plane.MapMode = "FlatFace"
    plane.AttachmentOffset.Base = V(0, 0, at)
    body.Document.recompute()
    return plane


def _sketch(body, role, at=0.0, square=None, line=None):
    from . import copied_names_check

    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(_origin(body, role), "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset.Base = V(0, 0, at)
    if square:
        copied_names_check._square(sketch, *square)
    if line:
        sketch.addGeometry(Part.LineSegment(*[V(*p) for p in line]), False)
    body.Document.recompute()
    return sketch


class World:
    """Block, a box in the component Holder, and Plate, one in the component Lid: a step of `kind` uses both."""

    def __init__(self, kind, before=None, holder_at=None):
        from fission180 import components

        self.kind = kind
        self.doc = doc = App.newDocument("Stood")
        doc.UndoMode = 1
        components.keep_root_origin(doc)
        size, plate, at = SIZES.get(kind, ((20, 20, 30), (20, 20, 10), (30, 0, 0)))
        self.holder = components.new_component(doc, "Holder")
        if holder_at is not None:
            self.holder.Placement = holder_at
        self.block = self._box(self.holder, "Block", size, (0, 0, 0))
        self.lid = components.new_component(doc, "Lid")
        if holder_at is not None:
            self.lid.Placement = holder_at
        self.plate = self._box(self.lid, "Plate", plate, at)
        doc.recompute()
        self.watched = self.plate
        self.moves = self.lid  # what is moved
        self.made_there = False  # the watched body was made by the step and then put into Lid
        self.note = None  # the step the note is on, when it is not one of the watched body
        self.used = None  # what the step uses something of, when it is not the Block
        if before is not None:
            before(self)
        self.step = None
        KINDS[kind](self)
        self.compute()

    def _box(self, component, label, size, at):
        from fission180 import components

        body = components.new_body_in(self.doc, component, label)
        box = body.newObject("PartDesign::AdditiveBox", label + "Box")
        box.Length, box.Width, box.Height = size
        body.Placement.Base = V(*at)
        return body

    def compute(self, all_of_it=False):
        from fission180 import joints, timeline_ops

        for obj in self.doc.Objects if all_of_it else ():
            obj.touch()
        self.doc.recompute()
        joints.after_rebuild(self.doc)  # (as the window does after a recompute)
        timeline_ops.settle(self.doc)

    def look(self):
        """What the watched body is, in its own coordinates."""
        from fission180 import shape_box

        shape = self.watched.Tip.Shape
        parts = shape.Solids or shape.Faces
        sizes = [p.Volume if shape.Solids else p.Area for p in parts]
        middle = V()
        for part, size in zip(parts, sizes):
            middle += part.CenterOfMass * (size / sum(sizes))
        box = shape_box.plain(shape)
        around = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
        found = [sum(sizes), sum(f.Area for f in shape.Faces), *middle, *around, len(shape.Faces)]
        for face in shape.Faces[:40]:  # (a face that is split in two: how)
            found.append(face.Area)
        return [round(x, 3) + 0.0 for x in found[:12]] + sorted(round(x, 3) for x in found[12:])

    def move(self, by, turn=0.0, part=None):
        part = part or self.moves
        self.doc.openTransaction("Move")
        there = App.Placement(V(*by), App.Rotation(V(0, 0, 1), turn))
        part.Placement = there.multiply(part.Placement)
        self.doc.commitTransaction()

    def grow(self):
        """The other part gets another size."""
        box = self.other().Group[0]
        box.Height = box.Height.Value - (1 if box.Height.Value > 1 else 0)  # (a sheet keeps its thickness)
        box.Width = box.Width.Value - 2

    def other(self):
        return self.block if self.watched is not self.block else self.plate

    def broken(self):
        return [o.Label for o in self.doc.Objects if not o.isValid()]

    def noted(self):
        from fission180 import stood

        return [o for o in self.doc.Objects if getattr(o, stood.NOTE, "")]

    def close(self):
        App.closeDocument(self.doc.Name)


STACKED = ((20, 20, 10), (20, 20, 2), (0, 0, 10))
SIZES = {
    "a Boss": ((20, 20, 2), (20, 20, 2), (0, 0, 22)),
    "a Boss with a screw": ((20, 20, 2), (20, 20, 2), (0, 0, 22)),
    "a Rest": STACKED,
    "a Join by Bend": ((50, 40, 1), (1, 40, 40), (60, 0, 5)),
    "a cut drawn elsewhere": ((20, 20, 5), (20, 20, 2), (0, 0, 10)),
    "a cut drawn elsewhere, the second body": ((20, 20, 5), (20, 20, 2), (0, 0, 10)),
    "a cut": STACKED, "a Hole": STACKED, "a Box that cuts": STACKED, "a Mirror": STACKED, "a Join": STACKED,
    "a Combine": ((20, 20, 10), (20, 15, 12), (0, 0, 4)),
    "a split by its face": ((20, 20, 4), (20, 20, 10), (30, 0, 0)),
    "a Draft by the design's plane": ((20, 20, 30), (20, 20, 10), (0, 0, 0)),
    "a Draft by a component's plane": ((20, 20, 30), (20, 20, 10), (0, 0, 0)),
}  # fmt: skip


def _through(w):
    from . import paste_new_check

    paste_new_check._shared(w.kind, w.doc, w.block, w.plate)
    if w.kind == "a Join":
        w.watched = w.block


def _combine(w):
    from fission180 import combine

    combine.build({"target": w.plate, "tools": [w.block], "operation": "cut", "keep_tools": True})


def _copy(w):
    from fission180 import components, move

    move.build({"bodies": [w.block], "copy": True, "dz": 30.0})
    w.doc.recompute()
    w.watched = [b for b in components.bodies_in(w.doc, w.holder) if b is not w.block][0]
    components.place(w.watched, w.lid)


def _half(w):
    from fission180 import components, split

    from . import paste_new_check

    step = split.build({"body": w.block, "tool": (paste_new_check._middle(w.doc, w.block), "")})
    w.doc.recompute()
    w.watched = split.piece_bodies(step)[0]
    components.place(w.watched, w.lid)


def _split_by(ref):
    def build(w):
        from fission180 import split

        split.build({"body": w.plate, "tool": ref(w)})

    return build


def _plastic(w):
    from fission180 import components, plastic_lip, plastic_snap

    from . import plastic_walls_check as walls

    low = Part.makeBox(80, 50, 20, V(-40, -25, -20)).cut(Part.makeBox(76, 46, 18, V(-38, -23, -18)))
    high = Part.makeBox(80, 50, 20, V(-40, -25, 0)).cut(Part.makeBox(76, 46, 18, V(-38, -23, 0)))
    if w.kind == "a Snap Fit":
        low = Part.makeBox(80, 50, 3, V(-40, -25, 0))
        high = Part.makeBox(80, 50, 20, V(-40, -25, -20)).cut(Part.makeBox(76, 46, 18, V(-38, -23, -18)))
    base, lid = walls._body(low, "Base"), walls._body(high, "LidBody")
    edges = walls._inside_edges(base.Shape) if w.kind == "a Lip" else []
    components.place(base, w.holder)
    components.place(lid, w.lid)
    w.doc.recompute()
    if w.kind == "a Lip":
        w.step = plastic_lip.make(base.Tip or base, edges, dict(walls.LIP))
    else:
        w.step = plastic_snap.make(walls._points((38, 0)), {"type": "parallel"}, hook_body=base, groove_body=lid)
    w.watched = lid
    w.grow = lambda: None  # (made of a solid without sizes)


def _drafts(w):
    from fission180 import drafting, modify_bodies

    faces = [_face(body.Group[0], lambda m: m.y) for body in (w.block, w.plate)]
    step = drafting.make(w.block, w.block.Group[0], (_origin(w.block, "XY_Plane"), ""), faces[:1], {"angle": 5.0})
    modify_bodies.sync(step, [(w.plate, faces[1:])], modify_bodies.DraftFollower, "Draft")


def _draft(plane, reads=False):
    """A wall of the Plate drafted by a plane of another part. reads: as made until 2026-12-30: FreeCAD's own Draft, by
    an origin plane that stands as the Plate does (drafting._reads_it)."""

    def build(w):
        from fission180 import drafting

        box, ref = w.plate.Group[0], plane(w)
        here, there = w.plate.getGlobalPlacement(), ref.getParentGeoFeatureGroup().getGlobalPlacement()
        old = reads and here.isSame(there, 1e-9)
        face = [_face(box, lambda m: m.y)]
        step = drafting.make(w.plate, box, (ref, ""), face, {"angle": 5.0}, own=False if old else None)
        check(drafting.is_own(step) != old, "%s: %s" % (w.kind, "FreeCAD's" if old else "Fission 180's"), step.TypeId)

    return build


def _leaning_plane(w):
    """(It counts for that one whether a part goes aside or up.)"""
    plane = _plane(w.block, "XY_Plane", 4)
    plane.AttachmentOffset = App.Placement(V(0, 0, 4), App.Rotation(V(0, 1, 0), 30))
    w.doc.recompute()
    return plane


def _design_plane(w):
    """The design's own plane: that of a body in no component (components.keep_root_origin)."""
    from fission180 import components

    w.used = components.new_body_in(w.doc, None, "Root")
    return _origin(w.used, "XY_Plane")


def _align(w):
    from fission180 import align

    from_pick, to_pick = (w.plate.Group[0], "Vertex1", None), (w.block.Group[0], "Vertex7", None)
    align.build({"objects": "bodies", "from_pick": from_pick, "to_pick": to_pick, "flip": False, "turns": 0})


def _move(w):
    from fission180 import move

    move.build({"bodies": [w.plate], "dx": 3.0, "dy": 1.0})


def _move_face(w):
    from fission180 import move_face

    move_face.build({"faces": (w.plate.Group[0], [_face(w.plate.Group[0], lambda m: m.x)]), "dx": 3.0})


def _own_face(w, far):
    """A face of the Plate, as a pick."""
    return w.plate.Group[0], _face(w.plate.Group[0], far)


def _their_plane(w, at):
    return _plane(w.block, "XY_Plane", at), ""


def _their_face(w, far):
    return w.block.Group[0], _face(w.block.Group[0], far)


def _in_lid(w, body):
    """The body a step made, in Lid."""
    from fission180 import components

    if components.container_of(body) is not w.lid:
        components.place(body, w.lid)
        w.made_there = True
    w.doc.recompute()
    w.watched = body


def _loft(w):
    from fission180 import loft

    low, high = _sketch(w.plate, "XY_Plane", 10, (2, 2, 6)), _sketch(w.block, "XY_Plane", 40, (34, 4, 4))
    w.step = loft.make([(low, ""), (high, "")], {"operation": "join"})


def _sweep(w):
    from fission180 import sweep

    profile = _sketch(w.plate, "XY_Plane", 10, (2, 2, 6))
    path = _sketch(w.block, "XZ_Plane", line=((35, 10, 0), (38, 30, 0)))
    w.step = sweep.make([(profile, "")], [(path, "Edge1")], {"operation": "join"})


def _revolve(w):
    from fission180 import bodies, revolve

    profile = _sketch(w.plate, "XZ_Plane", 0, (2, 2, 4))
    edge = _edge(w.block.Group[0], lambda m: 100 * (abs(m.z - 15) < 1) + m.x - m.y)
    options = {"operation": "new_body", "angle": 30.0}
    w.step = revolve.make([(profile, "InternalFace1")], (w.block.Group[0], edge), options)
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _revolve_to(w):
    """Its axis its own, and it turns as far as a corner of the other part: a hidden step before it tells how far."""
    from fission180 import revolve

    profile, box = _sketch(w.plate, "XZ_Plane", 0, (2, 2, 4)), w.block.Group[0]
    points = [v.Point for v in box.Shape.Vertexes]  # (not the one half a turn away: that is either way round)
    corner = "Vertex%d" % (1 + max(range(8), key=lambda i: points[i].x + points[i].y + points[i].z))
    options = {"operation": "join", "type": "to", "to": (box, corner)}
    w.step = revolve.make([(profile, "InternalFace1")], (_origin(w.plate, "Z_Axis"), ""), options)


def _hole_to(w):
    from fission180 import hole

    options = {"extent": "to", "to": _their_plane(w, 3), "diameter": 4.0, "drill_point": "flat"}
    face = _own_face(w, lambda m: m.z)
    w.step = hole.make_single(w.plate, face[0], face[1], V(10, 10, 10), options)


def _split_face(w):
    from fission180 import split_face

    face = _own_face(w, lambda m: -m.y)
    w.step = split_face.build({"faces": (face[0], [face[1]]), "tool": _their_plane(w, 4), "extend": True})


def _replace_by(target):
    def build(w):
        from fission180 import replace_face

        face = _own_face(w, lambda m: m.z)
        w.step = replace_face.build({"faces": (face[0], [face[1]]), "target": target(w)})

    return build


def _surface(kind, refs, options):
    def build(w):
        from fission180 import bodies, surface

        w.step = surface.build(kind, {"refs": refs(w)}, dict(options))
        w.doc.recompute()
        _in_lid(w, bodies.body_of(w.step))

    return build


def _their_side(w):
    return [_their_face(w, lambda m: m.x)]


def _their_square(w):
    sketch = _sketch(w.block, "XY_Plane", 35, (2, 2, 6))
    return [(sketch, "Edge%d" % i) for i in (1, 2, 3, 4)]


def _fill(w):
    from fission180 import bodies, surface

    w.plate.Placement.Base = V(5, 0, 25)
    w.doc.recompute()
    shared = list(w.block.getGlobalPlacement().multVec(V(12, 10, 27)))
    refs, options = {"refs": [(w.block, ""), (w.plate, "")]}, {"operation": "new_body", "cells": [shared]}
    w.step = surface.build("boundary_fill", refs, options)
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _trim(w):
    """A surface of Lid, cut off at a plane of Block: the piece above it goes."""
    from fission180 import bodies, surface

    line = _sketch(w.plate, "XZ_Plane", line=((2, 0, 0), (9, 0, 0)))
    made = surface.build("extrude", {"refs": [(line, "Edge1")]}, {"distance": 5.0})
    w.doc.recompute()
    _in_lid(w, bodies.body_of(made))
    place = w.watched.getGlobalPlacement()
    along = w.watched.Tip.Shape.BoundBox.Center
    # (where that is while Lid stands with Holder: the same plane for a Lid moved before)
    there = w.holder.Placement.multiply(w.lid.Placement.inverse()).multVec(place.multVec(along))
    tool = _plane(w.block, "YZ_Plane", w.block.getGlobalPlacement().inverse().multVec(there).x)
    high = place.multVec(along + V(2, 0, 0))
    w.step = surface.build("trim", {"refs": [(tool, "")]}, {"cells": [[w.watched.Name, list(high)]]})


def _shell(w):
    from fission180 import modify_bodies, shelling

    faces = [_face(body.Group[0], lambda m: m.z) for body in (w.block, w.plate)]
    w.step = shelling.make(w.block, w.block.Group[0], faces[:1], {"inside": 1.0})
    modify_bodies.sync(w.step, [(w.plate, faces[1:])], modify_bodies.ShellFollower, "Shell")


def _scale(w):
    from fission180 import scale

    w.step = scale.make(w.block, w.block.Group[0], (w.block.Group[0], "Vertex1"), {"uniform": True, "factor": 2.0})
    scale.sync_bodies(w.step, [w.plate])


def _extrude(options):
    def build(w):
        from fission180 import extrude

        w.step = extrude.make(w.plate, [_own_face(w, lambda m: m.z)], options(w), "Extrude")
        w.doc.recompute()
        if options(w)["operation"] == "new_body":
            _in_lid(w, extrude.owner_body(w.step))

    return build


def _to_round(w):
    """An Extrude up to the round side of a pipe that lies above Plate, in Holder."""
    from fission180 import components, extrude

    body = components.new_body_in(w.doc, w.holder, "Tube")
    tube = body.newObject("PartDesign::AdditiveCylinder", "TubeCylinder")
    tube.Radius, tube.Height = 14, 60
    body.Placement = App.Placement(V(40, -20, 32), App.Rotation(V(1, 0, 0), -90))
    w.doc.recompute()
    side = tube, _face(tube, lambda m: -abs(m.y))
    options = {"operation": "join", "extent": "to_object", "extent_object": side}
    w.step = extrude.make(w.plate, [_own_face(w, lambda m: m.z)], options, "Extrude")


def _drawn_elsewhere(second):
    """A cut through all of two bodies of Lid with a sketch of Block, which it does not reach."""

    def build(w):
        from fission180 import extrude

        w.second = w._box(w.lid, "Second", (20, 20, 3), (0, 0, 30))
        profile = _sketch(w.block, "XY_Plane", 8, (4, 5, 6))
        options = {"operation": "cut", "extent": "all", "bodies": [w.plate, w.second]}
        w.step = extrude.make(w.block, [(profile, "InternalFace1")], options, "Extrude")
        w.doc.recompute()
        w.watched = w.second if second else w.plate

    return build


def _mirror(w):
    from fission180 import pattern

    plane = _plane(w.block, "YZ_Plane", 30), ""
    options = {"pattern_type": "bodies", "operation": "join", "objects": [(w.plate, "")], "plane": plane}
    w.step = pattern.build("mirror", options)


def _sheet(w, body):
    from fission180 import sheetmetal

    sheetmetal.make_sheet_metal_body(body, sheetmetal.active_rule_name(w.doc))


def _bend_join(w):
    """The upright sheet of Lid is bent on to the flat one of Holder."""
    from fission180 import sheetmetal_bend_join

    _sheet(w, w.block)
    _sheet(w, w.plate)
    own = _edge(w.plate.Group[0], lambda m: -100 * abs(m.y - 20) - m.x - m.z)
    other = _edge(w.block.Group[0], lambda m: -100 * abs(m.y - 20) + m.x + m.z)
    w.step = sheetmetal_bend_join.make(w.plate, w.plate.Group[0], own, w.block.Group[0], other)


def _lofted_flange(w):
    from fission180 import bodies, sheetmetal_lofted

    low = _sketch(w.plate, "XY_Plane", 0, line=((0, 0, 0), (20, 0, 0)))
    high = _sketch(w.block, "XY_Plane", 40, line=((32, 5, 0), (46, 5, 0)))
    made = sheetmetal_lofted.target_body(w.doc, "new_body")
    w.step = sheetmetal_lofted.make(made, [(low, [])], [(high, [])], {"operation": "new_body"})
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _flange(w):
    from fission180 import bodies, sheetmetal_flange

    line = _sketch(w.block, "XZ_Plane", 0, line=((25, 5, 0), (40, 5, 0)))
    w.step = sheetmetal_flange.make(w.doc, "contour", [(line, "Edge1")], {"distance": 8.0})
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _boss(w, screw=False):
    """Its point is in a sketch of Block, half way to Plate."""
    from fission180 import plastic, plastic_boss

    sketch = w.block.newObject("Sketcher::SketchObject", "Points")
    sketch.AttachmentSupport = [(_origin(w.block, "XY_Plane"), "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset.Base = V(0, 0, 12)
    sketch.addGeometry(Part.Point(V(10, 8, 0)), False)
    w.doc.recompute()
    options = plastic_boss.default_options(plastic.rule_for_body(None), 3.0)
    options["fastener"]["create"] = screw
    refs = [(sketch, name) for name in plastic_boss.point_names(sketch)]
    w.step = plastic_boss.make(refs, options, participants={1: w.plate, -1: w.block})[0]


def _rest(w):
    from fission180 import plastic, plastic_rest

    profile = _sketch(w.block, "XY_Plane", 16, (5, 5, 6))
    options = plastic_rest.default_options(plastic.rule_for_body(w.plate))
    options.update(thickness=1.0, draft=0.0, links={})
    w.step = plastic_rest.make(w.plate, [(profile, "")], options)


def _pattern(w):
    from fission180 import pattern

    edge = _edge(w.block.Group[0], lambda m: 100 * (abs(m.x - 10) < 1) - m.y - m.z)
    options = {
        "pattern_type": "bodies", "operation": "join", "objects": [(w.plate, "")], "circular_type": "angle",
        "axis": (w.block.Group[0], edge), "quantity": 2, "angle": 20.0,
    }  # fmt: skip
    w.step = pattern.build("circular", options)


def _in_pieces(w):
    """Two squares at once: two bodies, the second one is put into Lid."""
    from fission180 import extrude, extrude_pieces

    both = _sketch(w.block, "XY_Plane", 40, (1, 1, 4)), _sketch(w.block, "XY_Plane", 40, (10, 1, 6))
    w.step = extrude.make(w.block, [(s, "") for s in both], {"operation": "new_body", "distance": 3.0}, "Extrude")
    w.doc.recompute()
    _in_lid(w, extrude_pieces.piece_bodies(w.step)[0])


def _emboss(w):
    from fission180 import emboss

    sketch = _sketch(w.block, "XY_Plane", 12, (34, 4, 6))
    face = _own_face(w, lambda m: m.z)
    w.step = emboss.make(w.plate, face[0], [(sketch, "")], [face[1]], dict(emboss.core.default_options(), depth=1.0))


def _pipe(w):
    from fission180 import pipe

    path = _sketch(w.block, "XZ_Plane", line=((35, 10, 0), (38, 30, 0)))
    w.step = pipe.make([(path, "Edge1")], {"operation": "new_body", "section_size": 3.0})
    w.doc.recompute()
    _in_lid(w, pipe.primitives.owner_body(w.step))


def _revolve_face(w):
    """A face of the other part turned about the own axis: a new body."""
    from fission180 import bodies, revolve

    face = _their_face(w, lambda m: 100 * m.x + m.y)
    options = {"operation": "new_body", "angle": 20.0}
    w.step = revolve.make([face], (_origin(w.plate, "Z_Axis"), ""), options)
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _revolve_line(w):
    """About a construction line of the other part, as a design made before 2026-11 has it: nothing is kept with the
    hidden line of where that stood."""
    from fission180 import bodies, extrude, revolve

    profile = _sketch(w.plate, "XZ_Plane", 0, (2, 2, 4))
    options = {"operation": "new_body", "angle": 30.0}
    w.step = revolve.make([(profile, "InternalFace1")], (_origin(w.block, "Z_Axis"), ""), options)
    for one in w.doc.Objects:
        if isinstance(getattr(one, "Proxy", None), revolve.AxisLink):
            for name in (extrude.FRAME, extrude.FRAME_OF):
                one.removeProperty(name)
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _rib(w):
    """Its pull direction is a plane of the other part that stands askew."""
    from fission180 import rib

    post = w.plate.newObject("PartDesign::AdditiveBox", "Post")
    post.Length, post.Width, post.Height = 5, 20, 20
    line = _sketch(w.plate, "XZ_Plane", -10, line=((5, 17, 0), (14, 10, 0)))
    pull = _plane(w.block, "XY_Plane", 0)
    pull.AttachmentOffset.Rotation = App.Rotation(V(0, 1, 0), 40)
    w.doc.recompute()
    w.step = rib.make([(line, "Edge1")], {"draft_angle": 5.0, "pull": (pull, "")})


def _silhouette(w):
    from fission180 import silhouette

    rod = w.plate.newObject("PartDesign::AdditiveCylinder", "Rod")
    rod.Radius, rod.Height, rod.Placement.Base = 6, 20, V(10, 10, 0)
    w.doc.recompute()
    w.step = silhouette.build({
        "direction": _their_face(w, lambda m: m.x), "body": w.plate, "operation": "faces"})  # fmt: skip


def _coil(w):
    from fission180 import bodies, coil

    face = _their_face(w, lambda m: m.z)
    options = {"operation": "new_body", "revolutions": 2.0, "height": 6.0, "diameter": 8.0, "section_size": 1.0}
    w.step = coil.make(face, options)
    w.doc.recompute()
    _in_lid(w, bodies.body_of(w.step))


def _drawn_there(module, *first, plane=False, **options):
    """A Box, a Cylinder or a Gear, a body of its own in Lid, drawn on a face or a plane of Block."""

    def make(w):
        from fission180 import bodies

        ref = (_origin(w.block, "XY_Plane"), "") if plane else _their_face(w, lambda m: m.z)
        w.step = importlib.import_module("fission180." + module).make(*first, ref, dict(options, operation="new_body"))
        w.doc.recompute()
        _in_lid(w, bodies.body_of(w.step))

    return make


def _screw(w):
    from fission180 import plastic_boss_fastener

    _boss(w, screw=True)
    w.doc.recompute()
    w.step = next(one for one in w.doc.Objects if plastic_boss_fastener.is_fastener(one))
    _in_lid(w, plastic_boss_fastener.curves.owner_body(w.step))


def _revolve_common(w):
    """What the body and a ring round their edge have in common."""
    from fission180 import revolve

    profile = _sketch(w.plate, "XZ_Plane", -10, (4, 2, 6))
    edge = _edge(w.block.Group[0], lambda m: 100 * (abs(m.z - 15) < 1) + m.x - m.y)
    w.step = revolve.make([(profile, "InternalFace1")], (w.block.Group[0], edge), {"operation": "intersect"})


def _pattern_new(copy_in_lid):
    """Each copy is a body of its own, in the component of what it copies, or put into another one."""

    def build(w):
        from fission180 import pattern

        edge = _edge(w.block.Group[0], lambda m: 100 * (abs(m.x - 10) < 1) - m.y - m.z)
        options = {
            "pattern_type": "bodies", "operation": "new_body", "circular_type": "angle", "quantity": 2, "angle": 90.0,
            "objects": [(w.block if copy_in_lid else w.plate, "")], "axis": (w.block.Group[0], edge),
        }  # fmt: skip
        w.step = pattern.build("circular", options)
        w.doc.recompute()
        w.watched = pattern.copy_bodies(w.step)[0]
        if copy_in_lid:
            _in_lid(w, w.watched)

    return build


KINDS = {
    "a cut": _through, "a Hole": _through, "a Box that cuts": _through, "a Mirror": _through, "a Join": _through,
    "a Combine": _combine,
    "a copied body": _copy,
    "a split half": _half,
    "a split by its plane": _split_by(lambda w: (_plane(w.block, "XY_Plane", 4), "")),
    "a split by its face": _split_by(lambda w: (w.block.Group[0], _face(w.block.Group[0], lambda m: m.z))),
    "a Lip": _plastic,
    "a Snap Fit": _plastic,
    "a Draft of both": _drafts,
    "a Draft by a plane": _draft(_leaning_plane),
    "a Draft by the design's plane": _draft(_design_plane, reads=True),
    "a Draft by a component's plane": _draft(lambda w: _origin(w.holder, "XY_Plane"), reads=True),
    "a Move": _move,  # (these keep a movement in the design's coordinates)
    "an Align": _align,
    "a Move of a face": _move_face,
    "a loft": _loft,
    "a Sweep": _sweep,
    "a Revolve": _revolve,
    "a Revolve to a corner": _revolve_to,
    "a Revolve of a face": _revolve_face,
    "an older Revolve about a line": _revolve_line,
    "a Revolve that intersects": _revolve_common,
    "a Hole To": _hole_to,
    "a Split Face": _split_face,
    "a Replace Face": _replace_by(lambda w: _their_plane(w, 14)),
    "a Replace Face by a face": _replace_by(lambda w: _their_face(w, lambda m: m.z)),
    "a Thicken": _surface("thicken", _their_side, {"operation": "new_body", "thickness": 2.0}),
    "an Offset": _surface("offset", _their_side, {"distance": 3.0}),
    "a Patch": _surface("patch", _their_square, {}),
    "a surface Extrude": _surface("extrude", lambda w: _their_square(w)[:1], {"distance": 5.0}),
    "a Boundary Fill": _fill,
    "a Trim": _trim,
    "a Join by Bend": _bend_join,
    "a Contour Flange": _flange,
    "a Boss": _boss,
    "a Rest": _rest,
    "a Circular Pattern": _pattern,
    "an Extrude to a point": _extrude(lambda w: {
        "operation": "join", "extent": "to_object", "extent_object": _corner(w.block.Group[0])}),
    "a Lofted Flange": _lofted_flange,
    "an Extrude in pieces": _in_pieces,
    "a Shell of both": _shell,
    "a Scale of both": _scale,
    "an Extrude to a plane": _extrude(
        lambda w: {"operation": "join", "extent": "to_object", "extent_object": _their_plane(w, 18)}),
    "an Extrude from a plane": _extrude(
        lambda w: {"operation": "new_body", "distance": 3.0, "start": "object", "start_object": _their_plane(w, 18)}),
    "an Extrude that intersects, to a plane": _extrude(
        lambda w: {"operation": "intersect", "extent": "to_object", "extent_object": _their_plane(w, 4)}),
    "an Extrude to a round face": _to_round,
    "a cut drawn elsewhere": _drawn_elsewhere(False),
    "a cut drawn elsewhere, the second body": _drawn_elsewhere(True),
    "an Extrude that starts on a plane": _extrude(
        lambda w: {"operation": "join", "distance": 3.0, "start": "object", "start_object": _their_plane(w, 8)}),
    "a Mirror by a plane": _mirror,
    "an Emboss": _emboss,
    "a Pipe": _pipe,
    "a Rib": _rib,
    "a Silhouette Split": _silhouette,
    "a Coil": _coil,
    "a Cylinder on a face": _drawn_there("primitives", "cylinder", diameter=5.0, height=4.0, x=1.0, y=2.0),
    "a Box on a plane": _drawn_there("primitives", "box", plane=True, length=5.0, width=3.0, height=4.0, x=1.0, y=2.0),
    "a Gear": _drawn_there("gear"),
    "a Boss with a screw": _screw,
    "a Pattern of new bodies": _pattern_new(False),
    "a Pattern's body in another part": _pattern_new(True),
}  # fmt: skip


IN_DESIGN = ("a Move", "an Align", "a Move of a face")
DRAFTS = tuple(kind for kind in KINDS if kind.startswith("a Draft"))
DRAWN = ("a Coil", "a Cylinder on a face", "a Box on a plane", "a Gear")


def kinds(*of):
    found = [kind for kind in KINDS if (not of or kind in of) and (not ONLY or kind in ONLY)]
    return found


# -- the checks -----------------------------------------------------------------------------------------------------
BY = (1.5, 0.5, 0.75)


def _joint(w, offset=None, kind="rigid", to=None):
    """A joint of Lid with a component that is held: Lid goes where the joint puts it. They are joined at a peg each has
    for it (a face the step cuts has its middle somewhere else afterwards, and the joint goes with that)."""
    from fission180 import components, joints

    if to is None:
        to = components.new_component(w.doc, "Foot")
    body, own = [w._box(part, "Peg", (5, 5, 5), (100, 0, z)) for part, z in ((to, -5), (w.lid, 0))]
    w.doc.recompute()
    joints.ground(to)
    one = joints.Pick(w.lid, own, _face(own.Group[0], lambda m: -m.z))
    two = joints.Pick(to, body, _face(body.Group[0], lambda m: m.z))
    snaps = [joints.snap_candidates(pick)[0] for pick in (one, two)]
    joint = joints.create_joint(w.doc, kind, one, snaps[0], two, snaps[1], offset=offset)
    joints.align(joint, first=True)
    return joint


def _in_step(w, do):
    w.doc.openTransaction("Step")
    try:
        return do()
    finally:
        w.doc.commitTransaction()


def _each(what, do, *args):
    try:
        do(*args)
    except Exception as exc:
        import traceback

        check(False, "%s did not get through" % what, "%s %s" % (exc, traceback.format_exc()[-900:]))
        for name in list(App.listDocuments()):
            App.closeDocument(name)


def stays():
    turned = App.Placement(V(0, 70, 5), App.Rotation(V(0, 0, 1), 90))
    ways = {
        "the other part moved": lambda w: w.move(BY),
        "it put on a joint": lambda w: _in_step(w, lambda: _joint(w)),
        "both moved": lambda w: (w.move(BY), w.move((3, -2, 1), 30, w.holder)),
        "the design's round it moved": lambda w: (w.move((4, 1, 2), 90, w.holder), w.move((4, 1, 2), 90, w.lid)),
    }
    for kind in kinds():
        _each(kind, _stays, kind, turned, ways)


def _stays(kind, turned, ways):
    if True:
        for at in (None, turned):
            still = World(kind, holder_at=at)
            wanted = still.look()
            still.compute(all_of_it=True)
            check(still.look() == wanted and not still.broken(), "%s: computed again it is the same" % kind,
                  (wanted, still.look(), still.broken()))  # fmt: skip
            check(not still.noted(), "... and nothing is noted while nothing moves", [o.Name for o in still.noted()])
            still.grow()
            still.compute()
            grown = still.look()
            still.close()
            for how, move in ways.items():
                if at is not None and how != "the other part moved":
                    continue
                w = World(kind, holder_at=at)
                what = "%s, %s%s" % (kind, how, " (parts turned)" if at is not None else "")
                move(w)
                check(w.look() == wanted, "%s: as it was" % what, (wanted, w.look()))
                w.compute(all_of_it=True)
                check(w.look() == wanted and not w.broken(), "%s: and computed" % what, (wanted, w.look(), w.broken()))
                w.grow()
                w.compute()
                check(w.look() == grown, "%s: with another size of the other part" % what, (grown, w.look()))
                w.close()


def _captured(w, dx, steps=None):
    from fission180 import component_move

    before = {w.lid.Name: App.Placement(w.lid.Placement)}
    made = component_move.record({"components": [w.lid], "dx": dx, "dz": dx / 4}, before, existing=steps)
    component_move.apply_history(w.doc)
    return made


def follows():
    from fission180 import component_move, joints

    for kind in kinds("a copied body", "a split half"):  # (Lid is the step's own part here)
        w = World(kind, before=lambda w: setattr(w, "first", _captured(w, 1.0)))
        at_first = w.look()
        w.move((0, 0.5, 0.25))
        w.compute(all_of_it=True)
        check(w.look() == at_first, "%s, its own part moved after it: it stays" % kind, (at_first, w.look()))
        _in_step(w, lambda: _captured(w, 3.0, w.first))
        w.compute()
        wanted = [round(x - by, 3) + 0.0 for x, by in zip(at_first[2:5], (2.0, 0.0, 0.5))]
        check(w.look()[2:5] == wanted, "... it goes with the captured Move before it", (wanted, w.look()))
        w.close()
    for kind in kinds("a cut", "a Combine", *DRAFTS, "a split by its plane", "a loft", "a Hole To"):
        def moved_first(dx):
            return lambda w: setattr(w, "first", _captured(w, dx))

        def other_from(dx):
            w = World(kind, before=moved_first(dx))
            wanted = w.look()
            w.close()
            return wanted

        there, at_first = other_from(3.0), other_from(1.0)
        check(there != at_first, "%s: where the part stands makes a difference" % kind)
        for after in ("nothing moved since", "a Move after it", "a captured Move after it"):
            w = World(kind, before=moved_first(1.0))
            if after == "a Move after it":
                w.move((0, 0.5, 0.25))
            elif after == "a captured Move after it":
                _in_step(w, lambda: _captured(w, 0.5))
            w.compute(all_of_it=True)
            check(w.look() == at_first, "%s, %s: it stays" % (kind, after), (at_first, w.look()))
            _in_step(w, lambda: _captured(w, 3.0, w.first))
            w.compute()
            check(w.look() == there, "%s, %s: it goes with the captured Move before it" % (kind, after),
                  (there, w.look()))  # fmt: skip
            w.move((0.5, 0, 0.5))
            w.compute(all_of_it=True)
            check(w.look() == there, "... and stays with a Move after that", (there, w.look()))
            w.doc.undo()
            w.doc.undo()
            w.compute(all_of_it=True)
            check(w.look() == at_first, "... and back with its Undo", (at_first, w.look()))
            w.close()
        none = World(kind)
        wanted = none.look()
        none.close()
        w = World(kind, before=moved_first(1.0))
        w.move((0, 0.5, 0.25))
        step = w.first[0]
        w.doc.openTransaction("Delete")
        component_move.forget(step)
        component_move.remove(step)
        component_move.apply_history(w.doc)
        w.doc.commitTransaction()
        w.compute()
        check(w.look() == wanted, "%s: with that Move deleted" % kind, (wanted, w.look()))
        w.close()

    _sizes_under_joints()
    joints.own_solver_off()
    for kind in kinds("a cut", "a Combine", *DRAFTS, "a split by its plane", "a loft", "a Hole To"):
        def held(x, joint_kind="rigid"):
            def before(w):
                place = App.Placement(w.lid.Placement)
                w.joint = _joint(w, {"x": x, "z": x / 4}, joint_kind, w.holder)
                w.doc.recompute()
                w.place = place

            return before

        for joint_kind in ("rigid", "slider"):
            results = {}
            for x in (1.0, 3.0):
                w = World(kind, before=held(x, joint_kind))
                results[x] = w.look()
                w.close()
            check(results[1.0] != results[3.0], "%s on a %s joint: where it holds the part counts" % (kind, joint_kind))
            w = World(kind, before=held(1.0, joint_kind))
            if joint_kind == "slider":
                _in_step(w, lambda: joints.drive(w.joint, slide=1.25))
                w.compute(all_of_it=True)
                check(w.look() == results[1.0], "%s: dragged on its %s joint it stays" % (kind, joint_kind),
                      (results[1.0], w.look()))  # fmt: skip

            def edit():
                joints.set_offset(w.joint, x=3.0, z=0.75)
                joints.align(w.joint)

            _in_step(w, edit)
            w.compute()
            check(w.look() == results[3.0], "%s: it goes with the offset of a %s joint before it" % (kind, joint_kind),
                  (results[3.0], w.look()))  # fmt: skip
            w.compute(all_of_it=True)
            check(w.look() == results[3.0], "... and computed again", (results[3.0], w.look()))
            w.close()


def _sizes_under_joints():
    """The peg a joint sits on gets higher, and the part on it goes along: a step after the joint too."""
    from fission180 import joints

    joints.own_solver_off()
    for kind in kinds("a Combine", "a split by its plane", *DRAFTS):

        def held(height):
            def before(w):
                w.joint = _joint(w, {"x": 1.0, "z": 0.25}, to=w.holder)
                w.peg = w.holder.Group[-1].Group[0]
                w.peg.Height = height
                w.compute()

            return before

        looks = []
        for height in (5.0, 6.0):
            w = World(kind, before=held(height))
            looks.append(w.look())
            w.close()
        check(looks[0] != looks[1], "%s: where the joint's peg ends counts" % kind)
        w = World(kind, before=held(5.0))
        _in_step(w, lambda: (setattr(w.peg, "Height", 6.0), w.compute()))
        w.compute()
        what = "%s: the peg of a joint before it higher: it goes along" % kind
        check(w.look() == looks[1], what, (looks[1], w.look()))
        w.close()
        w = World(kind)
        was = w.look()
        _in_step(w, lambda: held(5.0)(w))
        stands = App.Placement(w.lid.Placement)
        _in_step(w, lambda: (setattr(w.peg, "Height", 6.0), w.compute()))
        check(not stands.isSame(w.lid.Placement, 1e-6), "%s: a joint after it takes the part along" % kind)
        w.compute(all_of_it=True)
        check(w.look() == was, "... and the step stays", (was, w.look()))
        w.close()


def marker():
    from fission180 import timeline_ops

    for kind in kinds("a cut", "a Combine", "a loft", *DRAFTS[1:]):
        for after in ("nothing moved since", "a Move after it"):
            first = World(kind, before=lambda w: setattr(w, "first", _captured(w, 2.0)))
            wanted = first.look()
            first.close()
            w = World(kind)
            was = w.look()
            if after == "a Move after it":
                w.move((0, 0.5, 0.25))
                w.compute(all_of_it=True)
                check(w.look() == was, "%s, %s: it stays" % (kind, after), (was, w.look()))
                w.move((0, -0.5, -0.25))
            tips = {body.Name: body.Group[0].Name for body in (w.block, w.plate)}
            timeline_ops.roll(w.doc, tips)
            _in_step(w, lambda: _captured(w, 2.0))
            timeline_ops.roll_to_end(w.doc)
            w.compute()
            check(w.look() == wanted, "%s, %s: moved before it with the marker back, it follows" % (kind, after),
                  (wanted, w.look(), w.broken()))  # fmt: skip
            w.close()
        w = World(kind)
        timeline_ops.roll(w.doc, {body.Name: body.Group[0].Name for body in (w.block, w.plate)})
        w.move((2.0, 0, 0.5))
        timeline_ops.roll_to_end(w.doc)
        w.compute()
        check(w.look() == wanted, "%s: ... without Capture Position too" % kind, (wanted, w.look(), w.broken()))
        w.close()


def placed(x):
    return App.Placement(V(x, 0, 0), App.Rotation())


def lead_of(w):
    """The step a person sees."""
    from fission180 import extrude_bodies, modify_bodies, pattern, split, stood, timeline_ops

    for obj in w.noted() or [user.step for user in stood._users(w.doc).all]:
        if timeline_ops.is_helper(obj) and w.step is not None and obj in stood.helpers(w.step):
            return w.step
        lead = extrude_bodies.lead_of(obj) if extrude_bodies.is_follower(obj) else None
        lead = lead or (modify_bodies.lead_of(obj) if modify_bodies.is_follower(obj) else None)
        return lead or (obj.Split if split.is_piece(obj) else obj.Pattern if pattern.is_body_copy(obj) else obj)
    return None


def _middle_of(w):
    place = w.watched.getGlobalPlacement()
    return [round(x, 3) + 0.0 for x in place.multVec(V(*w.look()[2:5]))]


def button():
    from fission180 import stood

    for kind in kinds():
        if kind in ("a Lip", "a Snap Fit", "an Align"):  # (moved apart they hold nothing any more; no button)
            continue
        turn = 90 if kind in IN_DESIGN else 0  # (moved without a turn they go the same way)
        there = App.Placement(V(*BY), App.Rotation(V(0, 0, 1), turn))
        part = "holder" if kind in DRAWN else "lid"  # (their own part moved: went_off)
        made = World(kind, before=lambda w: setattr(getattr(w, part), "Placement", there))
        # (made in Lid: compared where it stands in the design)
        inside = made.made_there or kind in ("a copied body", "a split half")
        wanted = _middle_of(made) if inside else made.look()
        made.close()
        w = World(kind)
        was = w.look()
        w.move(BY, turn, getattr(w, part))
        step = lead_of(w)
        # (a Shell takes its own faces and the thickness: nothing of where another part stands, nothing to ask about)
        nothing = kind == "a Shell of both"
        check((step is None) == nothing, "%s: has a note once the part moved: %s" % (kind, not nothing))
        if step is None:
            w.close()
            continue
        names = [obj.Name for obj in stood.moved_parts(step)]
        check(names and set(names) <= {w.lid.Name, w.holder.Name, w.block.Name, w.plate.Name},
              "%s: it says which part has moved" % kind, names)  # fmt: skip
        # (its copies of the other part are made anew by the dialog)
        copies = step.TypeId != "PartDesign::Hole" and stood._stays(step)
        _in_step(w, lambda: (stood.use_now(step), copies and _again(AGAIN[kind], step), w.compute()))
        now = _middle_of(w) if inside else w.look()
        check(now == wanted, "%s: Use where it stands now" % kind, (wanted, now))
        check(not stood.moved_parts(step), "... and the part has not moved since", stood.moved_parts(step))
        w.doc.undo()
        w.compute(all_of_it=True)
        check(w.look() == was, "... and its Undo", (was, w.look()))
        w.close()


class Counted:
    """The steps FreeCAD computes in this block."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self.names

    def __exit__(self, *_what):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _undo_builds_nothing(kind):
    """Ctrl+Z of the first move of a part: the note goes with it, and no step is computed for that (undo_fast)."""
    from fission180 import stood, undo_fast

    undo_fast.install()
    w = World(kind)
    w.doc.clearUndos()
    w.move(BY)
    w.compute()
    check(bool(w.noted()), "%s: noted, then Ctrl+Z" % kind)
    for what, back in (("Ctrl+Z", w.doc.undo), ("the Redo", w.doc.redo)):
        back()
        with Counted() as computed:
            fast = undo_fast.settle_without_rebuild(w.doc)
            if not fast:
                w.doc.recompute()
        steps = [name for name in computed if w.doc.getObject(name).TypeId.startswith("Part")]
        check(fast and not steps, "%s: %s of the move computes no step" % (kind, what), (fast, steps))
    _in_step(w, lambda: (setattr(w.block.Group[0], "Height", w.block.Group[0].Height.Value + 1), w.compute()))
    for obj in w.noted():  # (one that is written after its undo step)
        setattr(obj, stood.NOTE, getattr(obj, stood.NOTE) + " ")
    w.doc.undo()
    with Counted() as computed:
        fast = undo_fast.settle_without_rebuild(w.doc)
    what = "%s: Ctrl+Z after a note was written on its own builds nothing" % kind
    check(fast and not computed, what, (fast, computed))
    w.close()


def undo():
    from fission180 import stood

    for kind in kinds("a cut", "a Combine"):
        _undo_builds_nothing(kind)
    for kind in kinds("a cut", "a Combine", "a split half"):
        w = World(kind)
        w.move(BY)
        check(bool(w.noted()), "%s: noted in the moment before the part moves" % kind)
        marked = [o.Name for o in w.doc.Objects if "Touched" in o.State and o.TypeId != "App::Part"]
        check(not marked, "... which marks no step for recompute", marked)
        w.doc.undo()
        check(not w.noted(), "... gone with the Undo", [o.Name for o in w.noted()])
        w.doc.redo()
        check(bool(w.noted()), "... back with the Redo")
        w.close()
        w = World(kind)
        there = App.Placement(w.lid.Placement)
        w.lid.Placement = App.Placement(V(5, 0, 0), App.Rotation())
        w.lid.Placement = there
        w.compute()
        found = [o.Name for o in w.doc.Objects if stood.NOTE in o.PropertiesList]
        check(not found, "%s: a part moved outside an undo step and put back leaves nothing" % kind, found)
        w.lid.Placement = App.Placement(V(5, 0, 0), App.Rotation())
        w.compute()
        found = [o.Name for o in w.doc.Objects if getattr(o, stood.NOTE, "")]
        check(bool(found), "... and one that stays there does")
        w.close()


def saved():
    from fission180 import stood

    folder = tempfile.mkdtemp()
    for kind in kinds():
        for moved in (False, True):
            path = os.path.join(folder, "%s %s.FCStd" % (kind, moved))
            w = World(kind)
            wanted, names = w.look(), (w.lid.Name, w.watched.Name)
            if moved:
                w.move(BY)
            w.doc.saveAs(path)
            w.close()
            doc = App.openDocument(path)
            w.doc, w.lid, w.watched = doc, doc.getObject(names[0]), doc.getObject(names[1])
            what = "%s, saved %s" % (kind, "with a part moved" if moved else "as it was made")
            check(moved or not [o for o in doc.Objects if stood.NOTE in o.PropertiesList], "%s: opened, no note" % what)
            w.compute(all_of_it=True)
            check(w.look() == wanted, "%s: opened and computed" % what, (wanted, w.look()))
            doc.UndoMode = 1
            w.move((-0.5, 0.25, 0.5), part=w.lid)
            w.compute(all_of_it=True)
            check(w.look() == wanted, "%s: moved then" % what, (wanted, w.look()))
            w.close()


def copies():
    from fission180 import components, instances

    some = ("a cut", "a Hole", "a Combine", "a split half", *DRAFTS, "a loft", "a Hole To")
    for kind in kinds(*some, *IN_DESIGN):
        for moved in (False, True):
            w = World(kind)
            wanted = w.look()
            if moved:
                w.move(BY)
            place = App.Placement(V(0, 90, 7), App.Rotation(V(0, 0, 1), 90))
            made = _in_step(w, lambda: instances.paste_new(w.lid, placement=place))
            w.compute()
            first, what = w.watched, "%s, %s: Paste New" % (kind, "moved" if moved else "never moved")
            w.watched = components.bodies_in(w.doc, made)[components.bodies_in(w.doc, w.lid).index(first)]
            check(w.look() == wanted, what, (wanted, w.look()))
            w.compute(all_of_it=True)
            check(w.look() == wanted, "... computed", (wanted, w.look(), w.broken()))
            w.move((2, 3, 4), 15, made)
            w.move((1, 0, 1), 0, w.holder)
            w.compute(all_of_it=True)
            check(w.look() == wanted, "... and moved", (wanted, w.look(), w.broken()))
            w.watched = first
            check(w.look() == wanted, "... the first one too", (wanted, w.look()))
            w.close()


def _again(module, step):
    """The step built again with what its dialog shows: OK, and nothing changed."""
    if module in ("sheetmetal_flange", "plastic_rest", "plastic_boss"):
        from fission180 import bodies

        made = importlib.import_module("fission180." + module)
        if module == "sheetmetal_flange":
            return made.update(step)
        refs, options = made.read(step)[:2]
        if module == "plastic_rest":
            return made.make(bodies.body_of(step), refs, options, feature=step)
        return made.make(refs, options, steps=made.group_steps(step.Document, step.BossGroup))
    if module in ("extrude", "loft", "sweep", "revolve", "pipe"):
        module = importlib.import_module("fission180." + module)
        return module.update(step, *module.read(step)) if module.__name__.endswith("extrude") else module.update(step)
    module = importlib.import_module("fission180." + module)
    if module.__name__.endswith("drafting"):
        base, plane, names, options, formula = module.read(step)
        return module.update(step, base, plane, names, options, formula)
    if hasattr(module, "apply"):
        return module.apply(step, module.read(step))
    found = module.read(step)
    return module.build(*found, feature=step) if isinstance(found, tuple) else module.build(found, feature=step)


AGAIN = {
    "a Contour Flange": "sheetmetal_flange", "a Rest": "plastic_rest", "a Boss": "plastic_boss",
    "a Circular Pattern": "pattern", "an Extrude to a point": "extrude", "a Coil": "coil", "a Gear": "gear",
    "an Extrude to a round face": "extrude",
    "a cut drawn elsewhere": "extrude", "a cut drawn elsewhere, the second body": "extrude",
    "a Cylinder on a face": "primitives", "a Box on a plane": "primitives", "a Rib": "rib",
    "a Combine": "combine", "a split by its plane": "split", "a split by its face": "split", "a loft": "loft",
    "a Sweep": "sweep", "a Revolve": "revolve", "a Revolve to a corner": "revolve",
    "a Hole To": "hole", "a Split Face": "split_face", "a Pipe": "pipe",
    "a Replace Face": "replace_face", "a Replace Face by a face": "replace_face", "a Thicken": "surface",
    "an Offset": "surface", "a Patch": "surface", "a surface Extrude": "surface", "a Boundary Fill": "surface",
    "a Trim": "surface", "an Extrude that intersects, to a plane": "extrude", "a Revolve that intersects": "revolve",
    "a Revolve of a face": "revolve", "an older Revolve about a line": "revolve",
    "a Draft by a plane": "drafting", "a Draft by the design's plane": "drafting",
    "a Draft by a component's plane": "drafting",
    "an Extrude to a plane": "extrude", "an Extrude from a plane": "extrude", "a Mirror by a plane": "pattern",
}  # fmt: skip


def _between(w):
    """How the two parts lie to each other, as a step or its dialog asks."""
    from fission180 import stood

    return stood.place_of(w.plate).inverse().multiply(stood.place_of(w.used or w.block))


def again():
    """OK in the dialog of a step whose other part was moved and turned: the step is as it was."""
    from fission180 import stood

    for kind in kinds(*AGAIN):
        for part in ("the other part", "its own part"):
            w = World(kind)
            wanted, step, stood_then = w.look(), w.step or lead_of(w), _between(w)
            w.move((1.5, 0.5, 0.75), 20, w.holder if part == "the other part" else w.lid)
            w.compute()
            with stood.for_dialog(step):
                seen = _between(w)
            same = seen.isSame(stood_then, 1e-6)
            check(same, "%s, %s moved: its dialog shows the parts as they stood" % (kind, part), seen)
            _in_step(w, lambda: _again(AGAIN[kind], step))
            w.compute(all_of_it=True)
            check(w.look() == wanted, "%s, %s moved: its dialog and OK leave it" % (kind, part), (wanted, w.look()))
            check(not w.broken(), "... nothing is red", w.broken())
            w.close()


def edited():
    """The other part was moved out of the way. Which bodies the step goes through is asked anew when its dialog gets
    another value: those it went through."""
    from fission180 import drafting, extrude, extrude_bodies, hole_bodies

    for kind in kinds("a cut", "a Hole"):
        w = World(kind)
        wanted, lead = w.look(), lead_of(w)
        w.move((0, 0, 60))
        w.compute()
        way = extrude_bodies.bodies_in_way(w.doc, extrude_bodies.lead_tool(lead), lead)[0]
        met = sorted(getattr(body, "Name", body) for body in way)
        check(met == sorted([w.block.Name, w.plate.Name]), "%s: it goes through what it went through" % kind, met)
        if kind == "a Hole":
            _in_step(w, lambda: hole_bodies.cut(lead))
            w.compute(all_of_it=True)
            check(w.look() == wanted, "... asked anew: as it was", (wanted, w.look()))
        new = extrude_bodies.bodies_in_way(w.doc, extrude_bodies.lead_tool(lead))[0]
        new = [getattr(body, "Name", body) for body in new]
        check(w.plate.Name not in new, "... a new one there does not", new)
        w.close()
    for kind in kinds("a cut drawn elsewhere"):
        w = World(kind)
        wanted, names = w.look(), sorted([w.plate.Name, w.second.Name])
        w.move((0, 60, 0), 0, w.holder)
        w.compute()
        profiles, options = extrude.read(w.step)
        met = sorted(body.Name for body in extrude_bodies.touched_bodies(profiles, options, w.step))
        check(met == names, "%s, the sketch moved: it goes through what it went through" % kind, met)
        into = extrude_bodies.start_state(profiles, dict(options, start="offset", start_offset=2.5), w.step)
        check(into == (True, False), "... and starts in what it started in", into)
        inside = extrude_bodies.inside_others(profiles, dict(options, extent="distance", distance=2.0, start="offset",
                                                             start_offset=2.0), w.step, own=[])  # fmt: skip
        check([body.Name for body in inside] == [w.plate.Name], "... and lies in what it lay in", inside)
        new = extrude_bodies.touched_bodies(profiles, options)
        check(new == [], "... a new one there meets nothing", new)
        _in_step(w, lambda: extrude.update(w.step, profiles, dict(options, bodies="auto")))
        w.compute(all_of_it=True)
        check(w.look() == wanted, "... asked anew: as it was", (wanted, w.look()))
        w.close()
    for kind in kinds(*DRAFTS[2:]):  # (Symmetric makes FreeCAD's step one of our own: the note goes over to it)
        looks = {}
        for moved in (False, True):
            w = World(kind)
            looks[moved] = [w.look()]
            if moved:
                w.move((1.5, 0.5, 0.75), 20)
            for angle, sides, own in ((6.0, "one", False), (6.0, "symmetric", True), (5.0, "one", True)):
                step = w.plate.Tip
                base, plane, names, options, _formula = drafting.read(step)
                new = dict(options, sides=sides, angle=angle)
                _in_step(w, lambda: drafting.update(step, base, plane, names, new))
                w.compute(all_of_it=True)
                check(drafting.is_own(w.plate.Tip) == own, "%s, %s, %s degrees: its kind" % (kind, sides, angle))
                looks[moved].append(w.look())
            check(not w.broken(), "... nothing is red", w.broken())
            w.close()
        check(looks[True] == looks[False], "%s, its part moved: other values, as if it had not been" % kind, looks)


def of_7_1_1():
    """A copy pasted by 0.1.0-beta.7.1.1 has a place of its own instead of a note: where the other body stood."""
    from fission180 import bodies, components, design_sync, extrude_bodies, instances, split, stood

    def noted_then(pairs):
        for first, made in pairs:
            piece = split.is_piece(first)
            if not piece and not extrude_bodies.is_follower(first):
                continue
            lead, own = (first.Split, made.Split) if piece else (first.Source, made.Source)
            if design_sync._home(own) is None and bodies.body_of(lead) is not None:
                body = split.piece_body(first) if piece else bodies.body_of(first)
                made.addProperty("App::PropertyPlacement", bodies.STOOD, "Fission180", "", 4 | 16)
                setattr(made, bodies.STOOD, components.reference_frame(body, lead))

    for kind in kinds("a cut", "a split half"):
        w = World(kind)
        wanted = w.look()
        now, stood.note_copies = stood.note_copies, noted_then
        try:
            made = _in_step(w, lambda: instances.paste_new(w.lid, placement=App.Placement(V(0, 90, 7), App.Rotation())))
        finally:
            stood.note_copies = now
        w.watched = components.bodies_in(w.doc, made)[components.bodies_in(w.doc, w.lid).index(w.watched)]
        for obj in w.noted():
            setattr(obj, stood.NOTE, "")
        w.compute(all_of_it=True)
        check(w.look() == wanted, "%s, pasted by 7.1.1: as it was" % kind, (wanted, w.look()))
        for part in (made, w.holder):
            w.move((2, 3, 4), 15, part)
            w.compute(all_of_it=True)
            check(w.look() == wanted, "... and %s moved" % part.Label, (wanted, w.look()))
        w.close()


def other_design():
    """Steps with notes copied into another design (Break Link, a paste there, an edit in place)."""
    from fission180 import components, design_sync, stood

    for kind in kinds("a cut", "a Hole", "a Combine", "a split half", *DRAFTS, "a loft", "a Hole To"):
        w = World(kind)
        wanted = w.look()
        w.move(BY)
        there = App.newDocument("Other")
        there.UndoMode = 1
        components.keep_root_origin(there)
        components.new_body_in(there, components.new_component(there, "Other"), "Body")  # (the names are taken)
        _copies, names = design_sync.copy_all(there, [w.holder, w.lid])
        first, w.doc, w.watched = w.doc, there, there.getObject(names[w.watched.Name])
        said = {name for obj in w.noted() for name in stood.read(obj)} - {""}
        check(bool(said) and said <= set(names.values()), "%s, in another design: the note names what is there" % kind,
              (sorted(said), sorted(names.values())))  # fmt: skip
        w.compute(all_of_it=True)
        check(w.look() == wanted, "... and the step is as it was", (wanted, w.look(), w.broken()))
        w.close()
        App.closeDocument(first.Name)


def pasted_over():
    """Lid alone copied into another design (Copy+Paste between two designs, Save Copy As of a component): its steps
    keep what they had from the parts that did not come along, and those stood away from the middle."""
    from fission180 import components, design_paste, save_copy_ui

    def paste(lid):
        there = App.newDocument("Other")
        there.UndoMode = 1
        components.keep_root_origin(there)
        components.new_body_in(there, components.new_component(there, "Other"), "Body")  # (the names are taken)
        made = design_paste.paste(there, [lid])[0]
        return there, components.bodies_in(there, made)

    def save(lid):
        there = save_copy_ui.copy_to_design(lid)[0]
        return there, [b for b in components.bodies_in(there, None) if b.Visibility]

    some = ("a cut", "a Hole", "a Combine", "a split half", *DRAFTS[1:], "a loft", "a Hole To")
    for kind in kinds(*some, *IN_DESIGN):
        for how in (paste, save):
            for moved in (False, True):
                w = World(kind, holder_at=App.Placement(V(50, 10, 5), App.Rotation(V(0, 0, 1), 30)))
                wanted, at = w.look(), components.bodies_in(w.doc, w.lid).index(w.watched)
                if moved:
                    w.move(BY)
                there, found = how(w.lid)
                first, w.doc = (w.doc, w.watched), there
                w.watched = found[at]
                what = "%s, %s, %s" % (kind, "moved" if moved else "never moved", how.__name__)
                w.compute()
                check(w.look() == wanted, what, (wanted, w.look(), w.broken()))
                w.compute(all_of_it=True)
                check(w.look() == wanted, "... computed", (wanted, w.look(), w.broken()))
                App.closeDocument(there.Name)
                w.doc, w.watched = first
                w.compute()
                check(w.look() == wanted, "... the first one too", (wanted, w.look()))
                w.close()


def meanwhile():
    """While a step with a note is computed the window goes on (progress_window.pump): what is drawn or clicked then
    asks where the parts are now."""
    from types import SimpleNamespace

    from fission180 import progress_window, stood

    if not kinds("a Combine"):
        return
    w, seen = World("a Combine"), []
    w.move(BY, 30, w.holder)
    app = SimpleNamespace(processEvents=lambda *_args: seen.append(stood.place_of(w.block)))
    window = object.__new__(progress_window.ProgressWindow)  # (one that is up, without a screen)
    window.dialog = SimpleNamespace(isHidden=lambda: False)
    was, progress_window.QtWidgets = progress_window.QtWidgets, SimpleNamespace(QApplication=app)
    try:
        with stood.of(w.noted()[0]):
            window.pump()
            seen.append(stood.place_of(w.block))
    finally:
        progress_window.QtWidgets = was
    now = w.block.getGlobalPlacement()
    check([one.isSame(now, 1e-9) for one in seen] == [True, False], "a step in work, and the window meanwhile", seen)
    w.close()


def went_off():
    """What is drawn on the design's own plane or sketch, a part of its own that is moved then: its dialog and OK leave
    it, and there is nothing to ask about. What an Extrude ends on, it asks about."""
    from fission180 import components, extrude, primitives, stood

    if not kinds("a Box on a plane"):
        return
    w = World("a Box on a plane")
    top = w._box(None, "Top", (4, 4, 4), (90, 0, 0))
    sketch, level = _sketch(top, "XY_Plane", 0, (40, 5, 6)), _plane(top, "XY_Plane", 9)
    w.doc.recompute()
    size = {"length": 5.0, "width": 3.0, "height": 4.0, "operation": "new_body"}
    area = [(sketch, "InternalFace1")]
    made = {
        "a Box on the design's plane": lambda: primitives.make("box", (_origin(top, "XY_Plane"), ""), size),
        "an Extrude of the design's sketch": lambda: extrude.make(
            None, area, {"operation": "new_body", "distance": 4.0}, "Extrude"),
        "an Extrude to the design's plane": lambda: extrude.make(
            None, area, {"operation": "new_body", "extent": "to_object", "extent_object": (level, "")}, "Extrude"),
    }  # fmt: skip
    for kind, make in made.items():
        step = make()
        w.doc.recompute()
        w.watched = extrude.owner_body(step)
        components.place(w.watched, w.lid)
        w.doc.recompute()
        wanted = w.look()
        w.move((3, 5, 2), 15, w.lid)
        w.compute(all_of_it=True)
        asked = [part.Name for part in stood.moved_parts(step)]
        right = [w.lid.Name] if kind.endswith("to the design's plane") else []
        check(asked == right, "%s: asked about" % kind, asked)
        _in_step(w, lambda: _again("extrude" if "Extrude" in kind else "primitives", step))
        w.compute(all_of_it=True)
        check(w.look() == wanted, "... its dialog and OK leave it", (wanted, w.look()))
    w.close()


def deleted():
    from fission180 import timeline_ops

    if not kinds("a Combine"):
        return
    for moved in ("never", "before it is deleted", "after it is deleted"):
        w = World("a Combine")
        wanted = w.look()
        if moved == "before it is deleted":
            w.move(BY)
        timeline_ops.delete_bodies(w.doc, [w.block.Name])
        w.compute()
        check(w.doc.getObject("Block") is None and w.look() == wanted, "a deleted tool body, moved %s" % moved,
              (wanted, w.look()))  # fmt: skip
        w.move((2, 0, 1), 30, w.lid)
        w.compute(all_of_it=True)
        check(w.look() == wanted, "... and then the Combine's own part", (wanted, w.look()))
        w.close()


def _cut_through(own):
    """An Extrude that cuts, drawn in the Block. own: it cuts the Block too; else it is the first other body's step."""

    def make(w, others, own=own, **more):
        from fission180 import extrude

        cut = [w.block] * own + others
        if w.step is not None:
            areas, options = extrude.read(w.step)
            w.step = extrude.update(w.step, areas, dict(options, bodies=cut, **more)) or w.step
            return
        area = [(_sketch(w.block, "XY_Plane", 0, (6, 7, 6)), "InternalFace1")]
        w.step = extrude.make(w.block, area, {"operation": "cut", "distance": 60.0, "bodies": cut, **more}, "Cut")

    return make


def _turned_through(w, others):
    from fission180 import revolve

    options = {"operation": "cut", "angle": 40.0, "bodies": [w.block] + others}
    if w.step is not None:
        w.step = revolve.update(w.step, options=options) or w.step
        return
    area = [(_sketch(w.block, "XZ_Plane", 0, (16, -5, 60)), "InternalFace1")]
    w.step = revolve.make(area, (_origin(w.block, "Z_Axis"), ""), options)


def _cut_repeated(w, others, **more):
    from fission180 import extrude, pattern

    if w.step is None:
        _cut_through(True)(w, others)
        w.cut = w.step
        w.doc.recompute()
        direction = _origin(w.block, "X_Axis"), ""
        options = {"pattern_type": "features", "objects": [(w.cut, "")], "direction": direction, "quantity": 2}
        w.step = pattern.build("rectangular", dict(options, distance=7.0, distribution="spacing", **more))
        return
    areas, options = extrude.read(w.cut)
    w.cut = extrude.update(w.cut, areas, dict(options, bodies=[w.block] + others)) or w.cut
    w.doc.recompute()
    kind, options = pattern.read(w.step)
    w.step = pattern.build(kind, dict(options, **more), w.step)


def _box_through(w, others, own=True):
    from fission180 import primitives

    cut = [w.block] * own + others
    if w.step is not None:
        w.step = primitives.update(w.step, options={"bodies": cut}) or w.step
        return
    size = {"x": 9, "y": 10, "length": 5, "width": 6, "height": 60, "operation": "cut", "bodies": cut}
    w.step = primitives.make("box", (_origin(w.block, "XY_Plane"), ""), size)


def _hole_through(w, others):
    from fission180 import hole, hole_bodies

    if w.step is None:
        box = w.block.Group[0]
        below = _face(box, lambda c: -c.z)
        w.step = hole.make_single(w.block, box, below, V(9, 10, 0), {"extent": "all", "diameter": 4.0})
        w.doc.recompute()
    hole_bodies.cut(w.step, [w.block] + others)


def _scale_all(w, others):
    from fission180 import scale

    if w.step is None:
        base = w.block.Group[0]
        w.step = scale.make(w.block, base, (base, "Vertex1"), {"uniform": True, "factor": 2.0})
    scale.sync_bodies(w.step, others)


def _mirror_all(whose):
    """A Mirror that joins each body with its image, across a plane of the part `whose`."""

    def make(w, others):
        from fission180 import pattern

        objects = [(body, "") for body in [w.block] + others]
        if w.step is not None:
            w.step = pattern.build("mirror", dict(pattern.read(w.step)[1], objects=objects), w.step)
            return
        plane = _origin(getattr(w, whose), "YZ_Plane"), ""
        w.step = pattern.build(
            "mirror", {"pattern_type": "bodies", "operation": "join", "objects": objects, "plane": plane})

    return make  # fmt: skip


def _draft_all(w, others):
    from fission180 import drafting, modify_bodies

    def wall(body):
        return [_face(body.Group[0], lambda c: c.x)]

    if w.step is None:
        base = w.block.Group[0]
        plane = _plane(w.lid, "XY_Plane", 3), ""
        w.step = drafting.make(w.block, base, plane, wall(w.block), {"angle": 8.0})
        w.doc.recompute()
    members = [(body, wall(body)) for body in others]
    modify_bodies.sync(w.step, members, modify_bodies.DraftFollower, "Draft")


def _shell_all(w, others):
    from fission180 import modify_bodies, shelling

    def top(body):
        return [_face(body.Group[0], lambda c: c.z)]

    if w.step is None:
        w.step = shelling.make(w.block, w.block.Group[0], top(w.block), {"inside": 1.0})
        w.doc.recompute()
    modify_bodies.sync(w.step, [(body, top(body)) for body in others], modify_bodies.ShellFollower, "Shell")


ADDED = {
    "a cut": _cut_through(True), "a cut of other parts": _cut_through(False), "a repeated cut": _cut_repeated,
    "a Box that cuts": _box_through, "a Hole": _hole_through, "a Revolve that cuts": _turned_through,
    "a Scale of both": _scale_all, "a Scale with a linked copy": _scale_all,
    "a Mirror by a plane": _mirror_all("block"), "a Mirror by the other part's plane": _mirror_all("lid"),
    "a Draft by a component's plane": _draft_all, "a Shell": _shell_all,
}  # fmt: skip
ALL, OWN = {"own": True}, {"own": False}
CHANGED = {  # a step edited so that another one takes its place: (how it is made, what it is first, then)
    "a cut that leaves its own body out": (_cut_through(True), ALL, OWN),
    "a Box that leaves its own body out": (_box_through, ALL, OWN),
    "a cut of other parts made a thin one": (_cut_through(False), {}, {"thin": True, "thickness": 1.0}),
    "a repeated cut with one left out": (_cut_repeated, {"quantity": 3}, {"quantity": 3, "suppressed": [1]}),
}  # fmt: skip


class _Three(World):
    """Block, Plate over it and Extra over that, one in a component each, or Extra in the Plate's; or Extra a linked
    copy of the Block."""

    def __init__(self, make, beside, first, copied=False, **more):
        from fission180 import components, instances

        def third(w):
            w.block.Group[0].Height, w.plate.Group[0].Height = 10, 6
            w.plate.Placement.Base = V(0, 0, 14)
            if copied:
                w.doc.recompute()
                w.third = instances.make_instance(w.holder, placement=App.Placement(V(0, 40, 0), App.Rotation()))
                w.extra = components.bodies_in(w.doc, w.third)[0]
            else:
                w.third = w.lid if beside else components.new_component(w.doc, "Third")
                w.extra = w._box(w.third, "Extra", (20, 20, 7), (1, 1, 24))
            w.doc.recompute()

        self.make = make
        KINDS["three"] = lambda w: None
        try:
            super().__init__("three", before=third)
        finally:
            del KINDS["three"]
        self.of(first, **more)
        self.late = self._box(self.lid, "Late", (3, 3, 3), (60, 0, 0)).Group[0]
        self.compute()

    def of(self, names, **more):
        """The step is made, or edited, to go through the Block and these."""
        self.make(self, [getattr(self, name) for name in names], **more)
        self.compute()

    def in_its_place(self):
        """The step comes before what was made after it in the timeline."""
        from fission180 import timeline_ops

        order = timeline_ops.step_order(self.doc)
        return order.index(self.step.Name) < order.index(self.late.Name)

    def looks(self):
        found = []
        for body in (self.block, self.plate, self.extra):
            self.watched = body
            found.append(self.look())
        return found


def _into_a_new_body(what, make):
    """A cut edited to New Body after a part was moved: the body is made where its sketch or plane is now, whichever
    component is the active one."""
    from fission180 import bodies, components, extrude, primitives

    def middle(moved, active):
        w = _Three(make, False, ["plate", "extra"])
        if moved:
            w.move((2, 1, 0.5), 6, getattr(w, moved))
            w.compute()
        home, found = components.new_home, []
        if active:  # (without a window nothing is active)
            components.new_home = lambda doc, picked=None: {"lid": w.lid, "third": w.third}.get(active)
        try:
            if extrude.is_extrude(w.step):
                areas, options = extrude.read(w.step)
                w.step = extrude.update(w.step, areas, dict(options, operation="new_body", bodies=None))
            else:
                w.step = primitives.update(w.step, options={"operation": "new_body", "bodies": None})
        finally:
            components.new_home = home
        for again in (False, True):
            w.compute(all_of_it=again)
            center = bodies.global_shape(w.step).CenterOfMass
            seen = w.block.getGlobalPlacement().inverse().multVec(center)
            found.append([round(value, 4) + 0.0 for value in seen])
        w.close()
        return found

    wanted = middle(None, None)
    for active in (None, "design", "third", "lid"):
        for moved in ("holder", "lid"):
            seen = middle(moved, active)
            words = "%s made a new body in %s, %s moved" % (what, active or "its component", moved)
            check(seen == wanted, words, (wanted, seen))


def _as_from_the_start(what, make, beside, moved, lists, copied=False):
    """What the edits make of a step whose part was moved is what the last of them makes from the start. `lists`:
    [(the bodies, what else the step is)], as it is made, then the edits."""
    from fission180 import stood

    looks = []
    for steps in (lists[-1:], lists):
        w = _Three(make, beside, steps[0][0], copied, **steps[0][1])
        w.move((2, 1, 0.5), 6, getattr(w, moved))
        w.compute()
        for names, more in steps[1:]:
            w.of(names, **more)
        looks.append(w.looks())
        w.compute(all_of_it=True)
        looks.append(w.looks())
        broken, asked = w.broken(), [part.Label for part in stood.moved_parts(w.step)]
        placed = w.in_its_place()
        w.close()
    check(looks[1] == looks[0], "%s: made so and moved" % what, (looks[0], looks[1]))
    check(looks[2] == looks[0], "... edited to that", (looks[0], looks[2]))
    check(looks[3] == looks[2] and not broken and placed, "... and stays", (looks[2], looks[3], broken, placed))
    # (a Shell takes its own faces and the thickness: nothing of where another part stands)
    check(len(asked) <= (0 if what.startswith("a Shell") else 1), "... asked about", asked)
    return looks[0]


def added():
    both = ["plate", "extra"]
    ways = {
        "a body added": (["plate"], both),
        "one put in place of another": (["plate"], ["extra"]),
        "one taken away and added again": (both, ["plate"], both),
    }
    for kind, make in ADDED.items():
        copied = kind.endswith("copy")
        for beside in (False, True)[: 1 if copied else 2]:
            if ONLY and kind not in ONLY:
                continue
            still = _Three(make, beside, both, copied).looks()
            for moved in ("holder", "lid"):
                for way, lists in ways.items():
                    along = ", with the added body" * (beside and moved == "lid")
                    what = "%s, %s%s moved, %s" % (kind, moved, along, way)
                    look = _as_from_the_start(what, make, beside, moved, [(names, {}) for names in lists], copied)
                    if lists[-1] == both:
                        check(look == still, "... as before the move", (still, look))
    for kind, (make, first, then) in CHANGED.items():
        for moved in ("holder", "lid"):
            if ONLY and kind not in ONLY:
                continue
            still = _Three(make, False, both, **then).looks()
            look = _as_from_the_start("%s, %s moved" % (kind, moved), make, False, moved, [(both, first), (both, then)])
            check(look == still, "... as before the move", (still, look))
    for kind in ("a cut", "a cut of other parts", "a Box that cuts"):
        if not ONLY or kind in ONLY:
            _into_a_new_body(kind, ADDED[kind])


PARTS = (
    "stays follows marker button undo saved copies edited again of_7_1_1 other_design pasted_over deleted meanwhile"
    " went_off added"
).split()


def main(*only):
    ONLY[:] = [name for name in only if name in KINDS or name in ADDED or name in CHANGED]
    for part in [name for name in only if name in PARTS] or PARTS:
        try:
            globals()[part]()
        except Exception as exc:
            import traceback

            check(False, "%s did not get through" % part, "%s %s" % (exc, traceback.format_exc()[-900:]))
    print("stood done %d" % _count[0], flush=True)
