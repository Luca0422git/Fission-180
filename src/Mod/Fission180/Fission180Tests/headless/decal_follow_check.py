# SPDX-License-Identifier: LGPL-2.1-or-later
"""Decals on faces that move and change shape in one step, and on copies of a component, in real
FreeCAD without a window (gap G-60).

    freecadcmd -c "from Fission180Tests.headless import decal_follow_check as c; c.main()"

  sketch    a 40 x 30 x 10 pad with a decal in the middle of its top; the sketch edited to 60 x 20 at
            (100, 50) and the pad 25 high at once: the decal in the middle of the new top (130, 60, 25)
  box       an additive box (faces without names of their own) the same way
  no names  a face whose name a step lost goes by its number only while the body is built alike
  turned    the pad lying on XY put upright on XZ and made longer: the decal on the same face, looking
            the new way
  cylinder  r 5 at (0, 0), 20 high, made r 8 at (50, 0), 30 high: the decal at the same angle, on r 8
  gone      the step with the face deleted: still red, never on another face
  undone    ... Undo: on it again; Redo: red again, tried once, with no error in the Report view
  corner    a decal off the middle whose new face is too small for its place stays on the face
  copies    a decal put on a copy of a component goes to the original's face; the browser lists it
            under the original and under each copy

Prints "[Fission 180] decal check ok|BAD <what>", then "[Fission 180] decal check done <n>".
"""

import os

import FreeCAD as App
import Part

V = App.Vector
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PICTURE = os.path.join(HERE, "fixtures", "canvas.png")
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] decal check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _lay(sketch, x, y, w, h):
    corners = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
    lines = [Part.LineSegment(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    if not sketch.GeometryCount:
        sketch.addGeometry(lines, False)
        import Sketcher

        for i in range(4):
            sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        for name, first, which in (("x", (-1, 1, 0, 1), "DistanceX"), ("y", (-1, 1, 0, 1), "DistanceY")):
            sketch.addConstraint(Sketcher.Constraint(which, *first, x + 1 if name == "x" else y + 1))
            sketch.renameConstraint(sketch.ConstraintCount - 1, name)
        sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 1, 1, float(w)))
        sketch.renameConstraint(sketch.ConstraintCount - 1, "w")
        sketch.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 2, 1, float(h)))
        sketch.renameConstraint(sketch.ConstraintCount - 1, "h")
        sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
        sketch.addConstraint(Sketcher.Constraint("Vertical", 1))
        sketch.addConstraint(Sketcher.Constraint("Horizontal", 2))
        sketch.addConstraint(Sketcher.Constraint("Vertical", 3))
    for name, value in (("x", x), ("y", y), ("w", w), ("h", h)):
        sketch.setDatum(name, App.Units.Quantity("%f mm" % value))


def _pad(doc, x=1, y=1, w=40, h=30, tall=10):
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    _lay(sketch, x, y, w, h)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, tall
    doc.recompute()
    return body, sketch, pad


def _face(body, normal, at=None):
    for i, face in enumerate(body.Shape.Faces, 1):
        if type(face.Surface).__name__ != "Plane":
            continue
        if face.normalAt(0, 0).dot(normal) > 0.999:
            if at is None or face.distToShape(Part.Vertex(at))[0] < 1e-6:
                return "Face%d" % i, face
    return None, None


def _on(body, normal, at=None):
    from fission180 import decal

    name, face = _face(body, normal, at)
    obj = decal.make(body, name, at or face.CenterOfMass, PICTURE, (200, 100))
    body.Document.recompute()
    return obj


def _state(obj):
    from fission180 import decal

    red = "Invalid" in obj.State
    middle = decal.centre(obj)[0] if obj.MeshPoints else None
    return red, middle, len(obj.MeshTriangles) // 3


def _at(obj, point, what):
    red, middle, triangles = _state(obj)
    ok = not red and triangles and middle is not None and (middle - point).Length < 1e-4
    _say(ok, "%s: %s, wanted %s" % (what, (red, middle, triangles), point))


def check_sketch():
    doc = App.newDocument("Sketch")
    body, sketch, pad = _pad(doc)
    obj = _on(body, V(0, 0, 1))
    _at(obj, V(21, 16, 10), "sketch: before")
    _lay(sketch, 100, 50, 60, 20)
    pad.Length = 25
    doc.recompute()
    _at(obj, V(130, 60, 25), "sketch: moved and changed at once")
    _lay(sketch, 1, 1, 40, 30)
    pad.Length = 10
    doc.recompute()
    _at(obj, V(21, 16, 10), "sketch: and back")
    App.closeDocument(doc.Name)


def check_box():
    doc = App.newDocument("Box")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    obj = _on(body, V(0, 0, 1))
    box.Length, box.Width, box.Height = 60, 20, 25
    box.Placement.Base = V(100, 50, 0)
    doc.recompute()
    _at(obj, V(130, 60, 25), "box: moved and changed at once")
    App.closeDocument(doc.Name)


def check_no_names():
    """Faces whose names a step lost ("?Face6"): by number only while the body is built alike."""
    from fission180 import decal

    class Named:
        def getElementMappedName(self, _name):
            return "?Face6"

    _say(decal._mapped_at(Named(), "Face6") == "", "no names: ?Face6 is no name")
    box = Part.makeBox(40, 30, 10)
    _say(decal._build_of(box) == decal._build_of(Part.makeBox(9, 8, 7)), "no names: alike")
    cut = box.cut(Part.makeBox(5, 5, 10))
    _say(decal._build_of(box) != decal._build_of(cut), "no names: a corner cut off is another")
    a, b = Part.makeCylinder(5, 10), Part.makeCone(5, 2, 10)
    _say(decal._build_of(a) != decal._build_of(b), "no names: as many faces of another kind too")


def check_turned():
    doc = App.newDocument("Turned")
    body, sketch, pad = _pad(doc)
    obj = _on(body, V(0, 0, 1))
    sketch.Placement = App.Placement(V(200, 0, 0), App.Rotation(V(1, 0, 0), 90))
    pad.Length = 25
    _lay(sketch, 1, 1, 50, 30)
    doc.recompute()
    # the pad's top now looks along -Y, 25 from the plane: x 201 .. 251, z 1 .. 31
    _at(obj, V(226, -25, 16), "turned")
    looks = obj.Anchor.Rotation.multVec(V(0, 0, 1))
    _say((looks - V(0, -1, 0)).Length < 1e-6, "turned: it looks the face's way %s" % looks)
    App.closeDocument(doc.Name)


def check_cylinder():
    from fission180 import decal

    doc = App.newDocument("Cylinder")
    body = doc.addObject("PartDesign::Body", "Body")
    round_ = body.newObject("PartDesign::AdditiveCylinder", "Round")
    round_.Radius, round_.Height = 5, 20
    doc.recompute()
    name = [
        "Face%d" % i
        for i, f in enumerate(body.Shape.Faces, 1)
        if type(f.Surface).__name__ == "Cylinder"
    ][0]
    obj = decal.make(body, name, V(0, -5, 10), PICTURE, (200, 100))
    doc.recompute()
    round_.Radius, round_.Height = 8, 30
    round_.Placement.Base = V(50, 0, 0)
    doc.recompute()
    _at(obj, V(50, -8, 15), "cylinder: the same side, the new radius")
    far = [abs(V(p.x - 50, p.y, 0).Length - 8) for p in obj.MeshPoints]
    _say(far and max(far) < 0.1, "cylinder: wrapped round it")
    App.closeDocument(doc.Name)


def check_gone():
    doc = App.newDocument("Gone")
    body, _sketch, pad = _pad(doc)
    boss = body.newObject("PartDesign::AdditiveBox", "Boss")
    boss.Length, boss.Width, boss.Height = 10, 10, 10
    boss.Placement.Base = V(15, 10, 10)
    doc.recompute()
    obj = _on(body, V(0, -1, 0), V(20, 10, 15))
    _say(not _state(obj)[0], "gone: on the boss's front first")
    body.removeObject(boss)
    doc.removeObject(boss.Name)
    body.Tip = pad
    doc.recompute()
    red, _middle, triangles = _state(obj)
    _say(red and not triangles, "gone: red and not drawn %s" % ((red, triangles),))
    App.closeDocument(doc.Name)


def check_undone():
    from fission180 import decal, doc_epoch, timeline_ops, undo_fast

    doc_epoch.install()
    undo_fast.install()
    doc = App.newDocument("Undone")
    doc.UndoMode = 1
    body, _sketch, pad = _pad(doc)
    boss = body.newObject("PartDesign::AdditiveBox", "Boss")
    boss.Length, boss.Width, boss.Height = 10, 10, 10
    boss.Placement.Base = V(15, 10, 10)
    doc.recompute()
    obj = _on(body, V(0, -1, 0), V(20, 10, 15))
    doc.openTransaction("Delete")
    body.removeObject(boss)
    doc.removeObject(boss.Name)
    body.Tip = pad
    timeline_ops.recompute(doc)
    doc.commitTransaction()
    tries, real = [], decal.build
    decal.build = lambda obj: tries.append(timeline_ops.quiet.depth) or real(obj)
    try:
        doc.undo()
        _say(undo_fast.settle_without_rebuild(doc), "undone: Undo builds nothing again")
        red, middle, triangles = _state(obj)
        _say(not red and triangles and len(tries) == 1, "undone: on the boss again, laid once %s" % ((red, tries),))
        tries.clear()
        doc.redo()
        _say(undo_fast.settle_without_rebuild(doc), "undone: Redo builds nothing again")
        red, _middle, triangles = _state(obj)
        _say(red and not triangles, "undone: red after Redo, not drawn %s" % ((red, triangles),))
        _say(len(tries) == 1 and all(tries), "undone: tried once, without a word in the Report view %s" % tries)
        doc.openTransaction("Longer")
        pad.Length = 12
        timeline_ops.recompute(doc)
        doc.commitTransaction()
        tries.clear()
        doc.undo()
        fast = undo_fast.settle_without_rebuild(doc)
        _say(fast and _state(obj)[0] and all(tries), "undone: red before and after, no word either %s" % tries)
    finally:
        decal.build = real
    App.closeDocument(doc.Name)


def check_corner():
    doc = App.newDocument("Corner")
    body, sketch, pad = _pad(doc)
    obj = _on(body, V(0, 0, 1), V(38, 28, 10))
    _lay(sketch, 100, 100, 10, 10)
    pad.Length = 5
    doc.recompute()
    red, _middle, triangles = _state(obj)
    base = obj.Anchor.Base
    inside = 100 <= base.x <= 110 and 100 <= base.y <= 110 and abs(base.z - 5) < 1e-6
    _say(not red and triangles and inside, "corner: on the small face %s" % base)
    App.closeDocument(doc.Name)


def check_copies():
    from fission180 import components, decal, instances

    doc = App.newDocument("Copies")
    part = components.new_component(doc, "Wheel")
    body = components.new_body_in(doc, part)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    place = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    copy = instances.make_instance(part, placement=place)
    doc.recompute()
    twin = instances.copy_features(copy)[0][1]
    name, face = _face(twin, V(0, 0, 1))
    got, face_name, point = decal.on_original(twin, name, face.CenterOfMass)
    ok = got is body and (point - V(20, 15, 10)).Length < 1e-6
    _say(ok, "copies: a click on the copy is the original's face %s" % ((got.Label, face_name, point),))
    obj = decal.make(got, face_name, point, PICTURE, (200, 100))
    doc.recompute()
    _say(decal.copies_of(obj) == [copy], "copies: it is shown by the copy")
    _say(len(decal.copy_places(obj)) == 1, "copies: and drawn there")
    plain = decal.on_original(body, face_name, point)
    _say(plain[0] is body and plain[2] is point, "copies: the original's own face stays as it is")
    App.closeDocument(doc.Name)


def main():
    for check in (
        check_sketch, check_box, check_no_names, check_turned, check_cylinder, check_gone, check_undone, check_corner,
        check_copies,
    ):  # fmt: skip
        try:
            check()
        except Exception:
            import traceback

            _say(False, "%s stopped: %s" % (check.__name__, traceback.format_exc()))
    print("[Fission 180] decal check done %d" % _count[0], flush=True)
