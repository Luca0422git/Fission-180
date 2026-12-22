# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser's right-click commands added for parity (2026-12-22), in real FreeCAD without a
window: what each does to the design, its undo step and what its message says.

    freecadcmd -c "from Fission180Tests.headless import browser_commands_check as c; c.main()"

Prints "browser commands OK|BAD <check> <detail>" and "browser commands done <count>".
Fission180Tests/unit/test_browser_commands_freecad.py runs it."""

import math
import os
import sys
import traceback

import FreeCAD as App
import Part

V = App.Vector
COUNT = [0]
SAID = []  # what commands.tell said


def check(name, ok, detail=""):
    COUNT[0] += 1
    print(
        "browser commands %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail),
        flush=True,
    )


def said():
    text = " | ".join(SAID)
    del SAID[:]
    return text


def new_doc(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    App.setActiveDocument(doc.Name)
    return doc


def block(doc, name, container, at=(0, 0, 0), size=(20, 10), height=5):
    """A body with a sketched, padded block in `container` (None: the root)."""
    from fission180 import components

    body = components.new_body_in(doc, container, label=name)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    x, y = size
    pts = [V(0, 0, 0), V(x, 0, 0), V(x, y, 0), V(0, y, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    body.Placement.Base = V(*at)
    return body


def part(doc, name, parent=None):
    from fission180 import components

    return components.new_component(doc, name, parent)


def centre(obj):
    from fission180 import bodies

    return bodies.global_box(obj).Center


def close(a, b, tol=1e-6):
    return (a - b).Length < tol


# -- Cut, then Paste -------------------------------------------------------------------------------
def cut_and_paste():
    from fission180 import clipboard_ui, components, instances, joints

    doc = new_doc("CutPaste")
    doc.openTransaction("setup")
    left, right = part(doc, "Left"), part(doc, "Right")
    right.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    a = block(doc, "A", left)
    b = block(doc, "B", left, at=(40, 0, 0))
    c = block(doc, "C", right)
    doc.recompute()
    doc.commitTransaction()

    def side(owner, body, face):
        p = joints.resolve_selection(owner, "%s.%s.%s" % (body.Name, body.Tip.Name, face))
        return p, joints.snap_candidates(p)[0]

    doc.openTransaction("joint")
    joint = joints.create_joint(doc, "rigid", *side(left, a, "Face6"), *side(right, c, "Face5"))
    joint.Label = "Rigid 1"
    doc.recompute()
    doc.commitTransaction()
    steps = doc.UndoCount
    was = centre(b)
    said()

    check("cut: remembers one body", clipboard_ui.cut([b]) == 1)
    text = said()
    check("cut: ...and says what to do next", "Paste" in text and "B" in text, text)
    check("cut: nothing changes before Paste", components.container_of(b) is left)
    check("cut: ...and no undo step is made", doc.UndoCount == steps, doc.UndoCount)
    check("cut: Paste is offered, Paste New is not", clipboard_ui.is_cut(doc))
    made = clipboard_ui.paste(into=right)
    check("paste: B is in Right", components.container_of(b) is right and made == [b], made)
    check("paste: ...where it stood", close(centre(b), was), (centre(b), was))
    check("paste: ...with its sketch", b.Tip.Profile[0] in b.Group and b.Shape.Volume > 999)
    check("paste: one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    check("paste: ...called Cut and Paste", doc.UndoNames[0] == "Cut and Paste", doc.UndoNames[:2])
    check("paste: the joint still holds", not joint.Suppressed and not said().count("Switched"))
    check("paste: a cut is used up", not clipboard_ui.has_anything(doc))
    doc.undo()
    check("undo: B is back in Left", components.container_of(b) is left and close(centre(b), was))
    doc.redo()
    check("redo: B is in Right", components.container_of(b) is right and close(centre(b), was))
    said()

    # the jointed body goes into the other side's component: the joint has nothing to join
    clipboard_ui.cut([c])
    clipboard_ui.paste(into=left)
    text = said()
    check("joint: C is in Left", components.container_of(c) is left)
    check("joint: ...the joint is switched off", joint.Suppressed)
    check("joint: ...and the message names it", "Rigid 1" in text, text)
    doc.undo()
    check("joint: undo switches it on again", not doc.getObject(joint.Name).Suppressed)

    # a component into another, to the root, never into itself
    clipboard_ui.cut([left])
    clipboard_ui.paste(into=left)
    check("itself: refused, with a reason", "itself" in said() and left.Group)
    check("itself: ...the cut is still there", clipboard_ui.is_cut(doc))
    clipboard_ui.paste(into=right)
    check("component: Left is in Right", components.container_of(left) is right)
    clipboard_ui.cut([left])
    clipboard_ui.paste(into=None)
    check("component: Left is at the top again", components.container_of(left) is None)

    # a linked copy: what is in it follows the original
    doc.openTransaction("copy")
    copy = instances.make_instance(left, None)
    doc.recompute()
    doc.commitTransaction()
    inside = [o for o in copy.Group if o.TypeId == "PartDesign::Body"]
    said()
    check("linked copy: its body is not cut", clipboard_ui.cut(inside[:1]) == 0)
    check("linked copy: ...with a reason", "original" in said())
    clipboard_ui.cut([c])
    clipboard_ui.paste(into=copy)
    check("linked copy: nothing is pasted into it", components.container_of(c) is right)
    check("linked copy: ...with a reason too", "original" in said())
    check(
        "linked copy: Move to Component does not list it",
        copy not in [t for _l, t in components.move_targets(doc, [c])],
    )

    # copy after a cut: a copy again
    clipboard_ui.copy([left])
    check("copy after cut: Paste copies again", not clipboard_ui.is_cut(doc))
    clipboard_ui.forget()
    App.closeDocument(doc.Name)


# -- Redefine Sketch Plane -------------------------------------------------------------------------
def circle_on(doc, body, target, at, radius, name):
    """A sketch made as Create Sketch makes it (Auto project on), a dimensioned circle in it."""
    import Sketcher

    from fission180 import sketch_ui

    sketch = sketch_ui.create_sketch(body, target)
    sketch.Label = name
    index = sketch.addGeometry(Part.Circle(V(at[0], at[1], 0), V(0, 0, 1), radius))
    sketch.addConstraint(Sketcher.Constraint("Radius", index, radius))
    doc.recompute()
    return sketch


def face_towards(obj, way):
    """ "FaceN" of a step whose outward normal is `way` and that lies farthest that way."""
    best = None
    for i, face in enumerate(obj.Shape.Faces, 1):
        n = face.normalAt(*[sum(face.ParameterRange[k : k + 2]) / 2.0 for k in (0, 2)])
        if n.dot(V(*way)) > 0.999:
            far = face.CenterOfMass.dot(V(*way))
            if best is None or far > best[0]:
                best = (far, "Face%d" % i)
    return best[1]


def boss(doc, body, sketch, at, height, **options):
    """An extrude of the sketch's area round `at`, as the Extrude dialog makes it."""
    from fission180 import extrude

    spot = sketch.Placement.multVec(V(at[0], at[1], 0))
    areas = [s for s, face in extrude.regions(sketch) if face.isInside(spot, 1e-6, True)]
    pad = extrude.make(body, [(sketch, areas[0])], dict(options, distance=height))
    doc.recompute()
    return pad


def redefine_plane():
    import tempfile

    from fission180 import construct, sketch_auto_project, sketch_plane, timeline_ops

    doc = new_doc("Redefine")
    doc.openTransaction("setup")
    body = block(doc, "Block", None, size=(40, 30), height=20)
    doc.recompute()
    base = body.Tip
    side = face_towards(base, (1, 0, 0))
    top = face_towards(base, (0, 0, 1))
    late = construct.make(body, "OffsetPlane", [(body.Origin.OriginFeatures[3], "")], {"distance": 60})
    doc.recompute()
    doc.commitTransaction()
    sketch = circle_on(doc, body, (base, top), (10, 10), 4, "Circle")
    projected = len(sketch.ExternalGeo) - 2
    doc.openTransaction("boss")
    pad = boss(doc, body, sketch, (10, 10), 6.0, operation="join")
    doc.commitTransaction()
    volume = 40 * 30 * 20 + 3.14159265 * 16 * 6
    check("setup: the boss stands on the top", abs(body.Shape.Volume - volume) < 0.1)
    check("setup: ...z up to 26", abs(body.Shape.BoundBox.ZMax - 26) < 1e-6)
    steps = doc.UndoCount

    check("plane: nothing failed", sketch_plane.redefine(sketch, (base, side)) == [], said())
    box = body.Shape.BoundBox
    check("plane: the boss followed to the side", abs(box.XMax - 46) < 1e-6, box)
    check("plane: ...and is gone from the top", abs(box.ZMax - 20) < 1e-6, box)
    check("plane: ...the same boss", abs(body.Shape.Volume - volume) < 0.1, body.Shape.Volume)
    check("plane: the circle keeps its size", sketch.Constraints[0].Value == 4)
    check(
        "plane: the edges of the new face are projected, not the old one's",
        projected == 4
        and len(sketch.ExternalGeo) - 2 == 4
        and sketch_auto_project.source(sketch) == (base, side),
        sketch_auto_project.source(sketch),
    )
    check("plane: one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    check("plane: ...by its name", doc.UndoNames[0] == "Redefine Sketch Plane", doc.UndoNames[:2])
    path = tempfile.mkdtemp() + "/redefine.FCStd"
    doc.saveAs(path)
    doc.undo()
    check("undo: the boss is on the top again", abs(body.Shape.BoundBox.ZMax - 26) < 1e-6)
    check("undo: ...and nothing is broken", not timeline_ops._errors(doc), timeline_ops._errors(doc))
    doc.redo()
    check("redo: the boss is on the side", abs(body.Shape.BoundBox.XMax - 46) < 1e-6)

    # an origin plane; a face its own boss made; a plane that comes later in the timeline
    front = [o for o in body.Origin.OriginFeatures if o.Role == "XZ_Plane"][0]
    sketch_plane.redefine(sketch, (front, ""))
    check("origin plane: the sketch lies on it", sketch.AttachmentSupport[0][0] is front)
    check("origin plane: no old edges are left in it", len(sketch.ExternalGeo) == 2)
    check("origin plane: the boss followed", not timeline_ops._errors(doc) and pad.Shape.isValid())
    sketch_plane.redefine(sketch, (base, top))
    end = face_towards(pad, (0, 0, 1))
    refused = ""
    try:
        sketch_plane.redefine(sketch, (pad, end))
    except sketch_plane.PlaneRefused as exc:
        refused = str(exc)
    check("its own boss's face: refused, with the reason", "timeline" in refused, refused)
    check("its own boss's face: nothing changed", sketch.AttachmentSupport[0][0] is base)
    first = block_sketch(body)
    refused = ""
    try:
        sketch_plane.redefine(first, (late, ""))
    except sketch_plane.PlaneRefused as exc:
        refused = str(exc)
    check("a plane made after the sketch: refused", "drag its step" in refused, refused)

    # a dimension to a projected edge: the edge stays
    import Sketcher

    held = circle_on(doc, body, (base, top), (30, 20), 2, "Held")
    held.addConstraint(Sketcher.Constraint("DistanceX", -3, 1, 0, 3, 5.0))
    doc.recompute()
    count = len(held.Constraints)
    sketch_plane.redefine(held, (late, ""))
    check("held edge: the dimension is kept", len(held.Constraints) == count)
    check("held edge: ...the sketch still works", not timeline_ops._errors(doc))
    App.closeDocument(doc.Name)

    doc = App.openDocument(path)
    doc.recompute()
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
    check("saved and opened: the boss is on the side", abs(body.Shape.BoundBox.XMax - 46) < 1e-6)
    App.closeDocument(doc.Name)


def block_sketch(body):
    return [o for o in body.Group if o.TypeId == "Sketcher::SketchObject"][0]


def redefine_across():
    from fission180 import components, sketch_plane, timeline_ops

    doc = new_doc("RedefineAcross")
    doc.openTransaction("setup")
    wall, box = part(doc, "Wall"), part(doc, "Box")
    wall.Placement.Base = V(100, 0, 0)
    w = block(doc, "W", wall, size=(10, 40), height=50)
    other = block(doc, "Other", box, at=(0, 60, 0), size=(20, 20), height=12)
    b = block(doc, "B", box, size=(30, 30), height=5)
    doc.recompute()
    doc.commitTransaction()
    sketch = block_sketch(b)
    # another component's face
    failed = sketch_plane.redefine(sketch, (w.Tip, face_towards(w.Tip, (0, 0, 1))))
    check("across: nothing failed", failed == [], failed)
    z = b.Shape.BoundBox.ZMin
    check("across: the block stands on the wall's top", abs(z - 50) < 1e-6, z)
    check("across: the sketch stays in its body", timeline_ops.body_of(sketch) is b)
    ref = sketch.AttachmentSupport[0][0]
    group = list(b.Group)
    check(
        "across: a hidden reference before it",
        components.is_reference(ref) and group.index(ref) < group.index(sketch),
        [o.Name for o in group],
    )
    w.Tip.Length = 70
    doc.recompute()
    check("across: it follows the wall's height", abs(b.Shape.BoundBox.ZMin - 70) < 1e-6)
    # another body of the same component: its face, and its origin plane (the same place)
    failed = sketch_plane.redefine(sketch, (other.Tip, face_towards(other.Tip, (0, 0, 1))))
    check("other body: on its top", failed == [] and abs(b.Shape.BoundBox.ZMin - 12) < 1e-6)
    plane = [o for o in other.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    sketch_plane.redefine(sketch, (plane, ""))
    check(
        "other body's origin plane: the body's own stands in",
        timeline_ops.body_of(sketch) is b
        and sketch.AttachmentSupport[0][0] in b.Origin.OriginFeatures
        and abs(b.Shape.BoundBox.ZMin) < 1e-6,
        sketch.AttachmentSupport,
    )
    check("why not: no sketch", "Select a sketch" in sketch_plane.why_not(None))
    App.closeDocument(doc.Name)


# -- Selection Tools -------------------------------------------------------------------------------
def selection_tools():
    from fission180 import selection_tools as tools

    doc = new_doc("SelTools")
    doc.openTransaction("setup")
    arm = part(doc, "Arm")
    arm.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 45))
    small = block(doc, "Small", None, size=(3, 4), height=12)  # size 13
    big = block(doc, "Big", None, at=(0, 50, 0), size=(30, 40), height=120)  # size 130
    inner = block(doc, "Inner", arm, size=(3, 4), height=12)
    doc.recompute()
    doc.commitTransaction()
    names = lambda found: sorted(o.Label for o in found)

    sizes = {b.Label: round(size, 3) for b, size in tools.sizes(doc)}
    check("size: from corner to corner", sizes["Small"] == 13 and sizes["Big"] == 130, sizes)
    check("size: as it stands in the design (turned)", 13.89 < sizes["Inner"] < 13.9, sizes)
    check("size: 13 to 14", names(tools.between(tools.sizes(doc), 14, 13)) == ["Inner", "Small"])

    shapes = [(b, tools.shape_of(b)) for b in tools.bodies(doc)]
    find = lambda boundary, **how: names(tools.by_boundary(shapes, boundary, **how))
    box = tools.Boundary("box", (1.5, 2, 6), (3, 4, 12))
    check("box: exactly round it is inside", find(box) == ["Small"], find(box))
    check("box: outside", find(box, inside=False) == ["Big", "Inner"], find(box, inside=False))
    part_in = tools.Boundary("box", (0, 50, 0), (10, 10, 10))
    check("box: partly in it is not inside", find(part_in) == [], find(part_in))
    check("box: ...but is with Intersected", find(part_in, intersected=True) == ["Big"])
    within = tools.Boundary("box", (15, 70, 60), (2, 2, 2))
    check("box: all of it in the material counts as intersected", find(within, intersected=True) == ["Big"])
    ball = tools.Boundary("sphere", (1.5, 2, 6), radius=6.6)
    check("sphere: round the small one", find(ball) == ["Small"], find(ball))
    ball = tools.Boundary("sphere", (1.5, 2, 6), radius=6.4)
    check("sphere: a corner sticks out", find(ball) == [], find(ball))
    tube = tools.Boundary("cylinder", (100, 0, 6), radius=5.1, height=12, axis="Z")
    check("cylinder: round the turned one in its component", find(tube) == ["Inner"], find(tube))
    check("nothing: an empty shape", find(tools.Boundary("sphere", (0, 0, 0), radius=0)) == [])

    # Invert
    picked = {(small.Name, "")}
    found = names(o for o, _s in tools.inverted(doc, picked, {"bodies"}))
    check("invert: the other bodies", found == ["Big", "Inner"], found)
    top = {(big.Tip.Name, "Face1")}
    found = tools.inverted(doc, top, {"faces"})
    check("invert: 17 of 18 faces", len(found) == 17, len(found))
    found = names(o for o, _s in tools.inverted(doc, set(), {"components"}))
    check("invert: components", found == ["Arm"], found)
    App.closeDocument(doc.Name)


# -- Save Copy As ----------------------------------------------------------------------------------
def save_copy():
    import tempfile

    from fission180 import components, save_copy_ui, sketch_plane, timeline_ops

    doc = new_doc("SaveCopy")
    doc.openTransaction("setup")
    arm = part(doc, "Arm")
    arm.Placement.Base = V(100, 0, 0)
    base = block(doc, "Base", arm, size=(20, 10), height=5)
    hand = part(doc, "Hand", arm)
    hand.Placement.Base = V(0, 0, 5)
    block(doc, "Finger", hand, size=(4, 4), height=30)
    wall = block(doc, "Wall", None, size=(10, 10), height=40)
    lid = block(doc, "Lid", arm, size=(6, 6), height=2)
    doc.recompute()
    doc.commitTransaction()
    # the lid's sketch lies on a face of a body outside the component
    sketch_plane.redefine(block_sketch(lid), (wall.Tip, face_towards(wall.Tip, (0, 0, 1))))
    z = lid.Shape.BoundBox.ZMin
    before = (len(doc.Objects), doc.UndoCount)
    new, hidden, _left = save_copy_ui.copy_to_design(arm)
    check("copy: nothing had to come along", hidden == [], hidden)
    check("copy: the design is as it was", (len(doc.Objects), doc.UndoCount) == before)
    check("copy: it is still the active one", App.ActiveDocument is doc, App.ActiveDocument.Name)
    path = tempfile.mkdtemp() + "/Arm.FCStd"
    new.saveAs(path)
    App.closeDocument(new.Name)

    new = App.openDocument(path)
    new.recompute()
    found = {b.Label: b for b in components.of_type(new, components.BODY) if b.Tip is not None}
    check("copy: its bodies, not the wall", sorted(found) == ["Base", "Finger", "Lid"], sorted(found))
    check("copy: nothing is broken", not timeline_ops._errors(new), timeline_ops._errors(new))
    comps = components.list_components(new)
    check("copy: the component is the design itself", [c.Label for c in comps] == ["Hand"])
    check("copy: Base at the origin", close(found["Base"].getGlobalPlacement().Base, V(0, 0, 0)))
    check("copy: Hand where it stood in Arm", close(comps[0].Placement.Base, V(0, 0, 5)))
    check("copy: the lid kept its shape", abs(found["Lid"].Shape.BoundBox.ZMin - z) < 1e-6)
    found["Base"].Tip.Length = 9
    new.recompute()
    check("copy: its steps can be changed", abs(found["Base"].Shape.BoundBox.ZMax - 9) < 1e-6)
    check("copy: ...without the old design", abs(base.Shape.BoundBox.ZMax - 5) < 1e-6)
    App.closeDocument(new.Name)
    try:
        save_copy_ui.copy_to_design(part(doc, "Nothing"))
        why = ""
    except ValueError as exc:
        why = str(exc)
    check("an empty component: why not", "empty" in why, why)
    App.closeDocument(doc.Name)


# -- Lock a joint, what a sketch shows -------------------------------------------------------------
def lock_joint():
    from fission180 import joints, joints_ui

    doc = new_doc("Lock")
    doc.openTransaction("setup")
    a, b = part(doc, "Arm"), part(doc, "Lever")
    first, second = block(doc, "A", a, size=(10, 10), height=5), block(doc, "B", b, size=(10, 10), height=5)
    doc.recompute()

    def pick(comp, body, way):
        p = joints.Pick(comp, body.Tip, face_towards(body.Tip, way))
        return p, joints.snap_candidates(p)[0]

    joint = joints.create_joint(doc, "revolute", *pick(b, second, (0, 0, -1)), *pick(a, first, (0, 0, 1)))
    joints.align(joint, first=True)
    joints.ground(a)
    joints.set_limits(joint, angle={"min": -90.0, "max": 120.0, "rest": None})
    doc.recompute()
    doc.commitTransaction()
    joints.drive(joint, angle=30)
    stands = b.Placement.copy()
    steps = doc.UndoCount
    check("lock: done", joints_ui.toggle_lock(joint) and joints.is_locked(joint), said())
    check("lock: one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:2])
    got = joints.drive(joint, angle=80)
    check("lock: a drive does not turn it", abs(got[0] - 30) < 1e-4, got)
    check("lock: ...the lever stays", b.Placement.isSame(stands, 1e-6))
    joints.solve(doc)
    check("lock: ...nor does the solver", b.Placement.isSame(stands, 1e-4), b.Placement)
    check("lock: Drive Joints says why", "Unlock" in joints.past_limits(joint, 80), joints.past_limits(joint, 80))
    joints_ui.toggle_lock(joint)
    lim = joints.limits(joint)["angle"]
    check("unlock: the limits it had are back", (lim["min"], lim["max"]) == (-90, 120), lim)
    got = joints.drive(joint, angle=80)
    check("unlock: it turns again", abs(got[0] - 80) < 1e-4, got)
    joints_ui.toggle_lock(joint)
    joints.set_limits(joint, angle={"min": 0.0, "max": 100.0, "rest": None})
    joints_ui.toggle_lock(joint)
    lim = joints.limits(joint)["angle"]
    check("unlock: limits changed meanwhile stay", (lim["min"], lim["max"]) == (0, 100), lim)
    call = ai_caller()
    text, error = call("drive_joint", {"joint": joint.Name, "angle": 20, "lock": True})
    check("ai: drive_joint locks", not error and joints.is_locked(joint), text)
    text, error = call("drive_joint", {"joint": joint.Name, "angle": 50})
    check("ai: ...then says it is locked", "locked" in text and abs(joints.value(joint)[0] - 20) < 1e-3, text)
    text, error = call("drive_joint", {"joint": joint.Name, "lock": False, "angle": 50})
    check("ai: ...and unlocks", not error and abs(joints.value(joint)[0] - 50) < 1e-3, text)
    joints.set_type(joint, "rigid")
    done = joints_ui.toggle_lock(joint)
    check("a rigid joint: why not", not done and "no motion to lock" in said(), said())
    App.closeDocument(doc.Name)


def pin_component():
    """Pin holds a component in the design itself (the one it is in does not move either);
    Ground to Parent lets it go along with its parent."""
    from fission180 import component_move, components, joints, joints_ui

    doc = new_doc("Pin")
    doc.openTransaction("setup")
    outer, other = part(doc, "Outer"), part(doc, "Other")
    a, b = part(doc, "A", outer), part(doc, "B", outer)
    for i, comp in enumerate((a, b, other)):
        block(doc, "S%d" % i, comp, at=(30 * i, 0, 0), size=(10, 10), height=5)
    doc.recompute()
    doc.commitTransaction()
    kind = lambda comp: joints.drag_plan(comp)["kind"]
    joints_ui.toggle_ground(a)
    check("ground: held in its parent, which moves", (kind(a), kind(outer)) == ("held", "free"))
    steps = doc.UndoCount
    check("pin: done", joints_ui.toggle_pin(a) and joints.is_pinned(a), said())
    check("pin: one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:2])
    check("pin: the component around it is held too", (kind(a), kind(outer), kind(b)) == ("held", "held", "free"))
    why = joints.drag_plan(outer)["why"]
    check("pin: ...and says which one is pinned", "A is pinned" in why and "Outer" in why, why)
    check("pin: Move says why", "pinned" in component_move.refusal(a), component_move.refusal(a))
    joints_ui.toggle_pin(a)
    check("unpin: still grounded to its parent", (kind(a), kind(outer)) == ("held", "free"))
    joints_ui.toggle_ground(a)
    check("unground: free", kind(a) == "free")
    joints_ui.toggle_pin(b)
    doc.undo()
    check("pin: undone", (kind(b), kind(outer)) == ("free", "free"))
    doc.redo()
    check("pin: redone", (kind(b), kind(outer)) == ("held", "held"))
    components.place(b, None)
    joints.solve(doc)
    check("pin: moved out, the other component is free", (kind(b), kind(outer)) == ("held", "free"))
    call = ai_caller()
    text, error = call("ground", {"component": b.Name, "pin": False})
    check("ai: ground unpins", not error and kind(b) == "free", text)
    text, error = call("ground", {"component": b.Name, "pin": True})
    check("ai: ...and pins", not error and joints.is_pinned(b) and "pinned" in text, text)
    App.closeDocument(doc.Name)


def sketch_labels():
    import math

    import Sketcher

    from fission180 import components, sketch_show

    doc = new_doc("Labels")
    body = components.new_body_in(doc, None)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    line = lambda a, b: Part.LineSegment(V(*a, 0), V(*b, 0))
    for geo in (line((0, 0), (40, 0)), line((0, 0), (0, 30)), Part.Circle(V(20, 15, 0), V(0, 0, 1), 5)):
        sketch.addGeometry(geo)
    add, C = sketch.addConstraint, Sketcher.Constraint
    add(C("Distance", 0, 40.0))
    add(C("DistanceY", 2, 3, 15.0))
    add(C("Diameter", 2, 10.0))
    add(C("Distance", 2, 3, 1, 20.0))
    add(C("Angle", 0, 1, 1, 1, math.pi / 2))
    number = add(C("Distance", 1, 30.0))
    sketch.setDriving(number, False)
    add(C("Horizontal", 0))
    doc.recompute()
    found = {(kind, text): points for kind, text, points, _n in sketch_show.labels(sketch)}
    names = sorted(text for _kind, text in found)
    wanted = sorted(["40 mm", "15 mm", "\u230010 mm", "20 mm", "90\u00b0", "(30 mm)"])
    check("dimensions: every value, a reference one in brackets", names == wanted, names)
    to_line = found.get(("DISTANCE", "20 mm"))
    check("dimensions: from a point square to its line", to_line and close(to_line[1], V(0, 15, 0)), to_line)
    corner = found.get(("ANGLE", "90\u00b0"))
    check("dimensions: an angle at its corner", corner and close(corner[0], V(0, 0, 0)), corner)
    App.closeDocument(doc.Name)


def redefine_by_ai():
    """edit_step on a sketch takes its plane."""
    call = ai_caller()
    call("new_design", {"name": "Ai"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 20]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    text, error = call("edit_step", {"step": "Sketch1", "set": {"plane": "XZ"}})
    doc = App.ActiveDocument
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
    box = body.Shape.BoundBox
    check("ai: the sketch and its extrude go to XZ", not error and abs(box.ZLength - 20) < 1e-6, text)
    check("ai: ...10 mm along Y", abs(box.YLength - 10) < 1e-6, box)
    text, error = call("edit_step", {"step": "Sketch1", "set": {"plane": "Extrude1"}})
    check("ai: a step without a face is refused in words", error and "flat faces" in text, text)
    text, error = call("edit_step", {"step": "Sketch1", "set": {"plane": "Extrude1.Face1"}})
    check("ai: its own extrude's face too", error and "timeline" in text, text)
    App.closeDocument(doc.Name)


def save_copy_joints():
    """Save Copy As keeps the joints between the copied parts; one to the outside is named."""
    import tempfile

    from fission180 import joints, save_copy_ui

    doc = new_doc("SaveCopyJoints")
    doc.openTransaction("setup")
    arm = part(doc, "Arm")
    arm.Placement.Base = V(100, 0, 0)
    block(doc, "Base", arm, size=(20, 10), height=5)
    made = {"Arm": arm}
    for i, name in enumerate(("Hand", "Thumb", "Nail", "Ring")):
        made[name] = part(doc, name, arm)
        block(doc, name + "Body", made[name], size=(6, 6), height=4)
        made[name].Placement.Base = V(0, 0, 10 * (i + 1))
    made["Wall"] = part(doc, "Wall")
    block(doc, "WallBody", made["Wall"], size=(10, 10), height=40)
    doc.recompute()

    def pick(name, way):
        body = [o for o in made[name].Group if o.TypeId == "PartDesign::Body"][0]
        found = joints.Pick(made[name], body.Tip, face_towards(body.Tip, way))
        return found, joints.snap_candidates(found)[0]

    up, down = (0, 0, 1), (0, 0, -1)
    turn = joints.create_joint(doc, "revolute", *pick("Hand", down), *pick("Arm", up))
    joints.set_limits(turn, angle={"min": -30, "max": 60, "rest": None})
    slide = joints.create_joint(doc, "slider", *pick("Thumb", down), *pick("Hand", up))
    ball = joints.create_joint(doc, "ball", *pick("Nail", down), *pick("Thumb", up))
    joints.create_motion_link(doc, turn, slide, 90, 10)
    group = joints.create_rigid_group(doc, [made["Nail"], made["Ring"]])
    out = joints.create_joint(doc, "rigid", *pick("Arm", down), *pick("Wall", up))
    doc.recompute()
    joints.drive(turn, angle=20)
    joints.set_locked(ball, True)
    doc.recompute()
    doc.commitTransaction()
    stood = {n: made[n].Placement.toMatrix() for n in ("Hand", "Thumb", "Nail", "Ring")}
    before, group_label = (len(doc.Objects), doc.UndoCount), group.Label
    new, hidden, left = save_copy_ui.copy_to_design(arm)
    check("copy joints: only the one to Wall is left out, by name", left == [out.Label], left)
    check("copy joints: Wall did not come along", hidden == [] and not new.getObject("Wall"))
    check("copy joints: the design is as it was", (len(doc.Objects), doc.UndoCount) == before)
    path = tempfile.mkdtemp() + "/Arm.FCStd"
    new.saveAs(path)
    App.closeDocument(new.Name)
    App.closeDocument(doc.Name)

    new = App.openDocument(path)
    new.recompute()
    found = {j.Label: j for j in joints.joints(new)}
    kinds = sorted(joints.fusion_type(j) for j in found.values())
    check("copy joints: three joints there", kinds == ["ball", "revolute", "slider"], kinds)
    check("copy joints: none is lost", not joints.lost_joints(new) and joints.solve(new) == 0)
    parts = {c.Label: c for c in new.Objects if c.TypeId == "App::Part"}
    now = {n: parts[n].Placement.toMatrix() for n in stood}
    moved = [n for n in stood if any(abs(a - b) > 1e-6 for a, b in zip(stood[n].A, now[n].A))]
    check("copy joints: every part stands where it stood", not moved, moved)
    turn = next(j for j in found.values() if joints.fusion_type(j) == "revolute")
    limits = joints.limits(turn)["angle"]
    check("copy joints: the limits", (limits["min"], limits["max"]) == (-30, 60), limits)
    ball = next(j for j in found.values() if joints.fusion_type(j) == "ball")
    check("copy joints: the lock", joints.is_locked(ball) and not joints.is_locked(turn))
    check("copy joints: the motion link", len(joints.motion_links(new)) == 1)
    groups = joints.rigid_groups(new)
    check("copy joints: the rigid group", len(groups) == 1 and groups[0].Label == group_label)
    joints.drive(turn, angle=50)
    base = next(o for o in new.Objects if o.Label == "Base")
    turned = math.degrees(parts["Hand"].Placement.Rotation.Angle)
    still = close(base.Placement.Base, V(0, 0, 0)) and base.Placement.Rotation.Angle < 1e-9
    check("copy joints: it drives, Base stays", abs(turned - 50) < 1e-3 and still, turned)
    App.closeDocument(new.Name)


def front_everywhere():
    """Set Current View as Front from the right: a drawing's views and the AI's pictures follow;
    what was drawn before stays."""
    from fission180 import drawing, front, viewcube
    from fission180.ai import render_core
    from fission180.ai.actions import verify_actions

    doc = new_doc("Front")
    body = block(doc, "Block", None, size=(40, 20), height=10)
    doc.recompute()
    page = drawing.create_drawing(doc, [body])
    old = drawing.add_base_view(page, [body], 50, 50, scale=1.0)
    plain = {v: verify_actions._axes(doc, {"view": v}) for v in render_core.VIEW_NAMES}
    same = all(plain[v] == render_core.camera(v) for v in plain)
    check("front: untouched, every view is as it was", same, plain)
    front.set_front(doc, viewcube.target_orientation("right"))

    def near(a, b):
        return all(abs(x - y) < 1e-6 for p, q in zip(a, b) for x, y in zip(p, q))

    for name, was in (("front", "right"), ("right", "back"), ("back", "left"), ("left", "front")):
        now = verify_actions._axes(doc, {"view": name})
        check("front: the AI's %s is the old %s" % (name, was), near(now, plain[was]), now)
    aimed = verify_actions._axes(doc, {"view": "front", "direction": [0, 0, 1]})
    check("front: a direction in numbers is the design's", near(aimed, plain["top"]), aimed)
    new = drawing.add_base_view(page, [body], 150, 50, scale=1.0)
    check("front: the drawing's base view", close(new.Direction, V(1, 0, 0)), new.Direction)
    check("front: ...lying straight", close(new.XDirection, V(0, 1, 0)), new.XDirection)
    drawing.set_base_orientation(new, "Top")
    turned = close(new.Direction, V(0, 0, 1)) and close(new.XDirection, V(0, 1, 0))
    check("front: ...its Top, turned with it", turned, (new.Direction, new.XDirection))
    check("front: the older view stays", close(old.Direction, V(0, -1, 0)), old.Direction)
    check("front: reset", front.reset(doc) and not front.reset(doc))
    check("front: ...as before", verify_actions._axes(doc, {"view": "front"}) == plain["front"])
    App.closeDocument(doc.Name)


def into_what_it_is_made_of():
    """A copied subassembly's part, copied again; a component into one it has a copy of."""
    from fission180 import clipboard_ui, components, instances

    doc = new_doc("MadeOf")
    arm = part(doc, "Arm")
    arm.Placement.Base = V(100, 0, 0)
    hand = part(doc, "Hand", arm)
    hand.Placement.Base = V(0, 0, 20)
    block(doc, "Finger", hand, size=(5, 5), height=20)
    gear = part(doc, "Gear")
    block(doc, "Cog", gear)
    doc.recompute()
    doc.UndoMode = 1

    def whole():
        """Nothing in the design depends on itself, and all of it can be worked out."""
        return doc.recompute(None, True) >= 0 and all(
            o not in o.OutListRecursive and o.isValid() for o in doc.Objects
        )

    second = instances.make_instance(arm, None, App.Placement(V(0, 80, 0), App.Rotation()))
    doc.recompute()
    inner = [o for o in second.Group if instances.is_nested_holder(o)][0]
    at = inner.getGlobalPlacement().Base
    clipboard_ui.copy([inner])
    made = clipboard_ui.paste(into=hand)
    check("copy of a copy's part: one more of the original", len(made) == 1, said())
    check("copy of a copy's part: ...its source is Hand", instances.source_of(made[0]) is hand)
    check("copy of a copy's part: ...it stands on the one copied",
          close(made[0].getGlobalPlacement().Base, at), (made[0].getGlobalPlacement(), at))
    check("copy of a copy's part: ...never inside Hand", not components.is_inside(made[0], hand))
    check("copy of a copy's part: the design is whole", whole())
    doc.undo()
    doc.recompute()

    held = instances.make_instance(hand, gear)
    doc.recompute()
    said()
    steps = doc.UndoCount
    clipboard_ui.cut([gear])
    clipboard_ui.paste(into=hand)
    text = said()
    check("made of: Gear has a copy of Hand, so it does not go into Hand",
          components.container_of(gear) is None and "copy of Hand" in text, text)
    clipboard_ui.forget()
    clipboard_ui.copy([gear])
    clipboard_ui.paste(into=hand)
    text = said()
    check("made of: ...nor does a copy of Gear", "copy of Hand" in text, text)
    clipboard_ui.paste(into=hand, new=True)
    text = said()
    check("made of: ...nor a Paste New of it", "copy of Hand" in text, text)
    check("made of: ...no undo step, no leftover",
          doc.UndoCount == steps and instances.instances_of(hand) == [held]
          and not instances.instances_of(gear), doc.UndoNames[:3])
    check("made of: the design is whole", whole())
    clipboard_ui.forget()
    App.closeDocument(doc.Name)


def ai_find_and_move():
    """The AI finds the small bodies of a design and puts them into a component."""
    import json

    from fission180 import components, joints

    call = ai_caller()
    doc = new_doc("AiMove")
    box = part(doc, "Box")
    box.Placement.Base = V(50, 0, 0)
    block(doc, "Lid", box, size=(30, 30), height=5)
    other = part(doc, "Pin")
    pin = block(doc, "PinBody", other, size=(4, 4), height=8)
    small = block(doc, "Screw", None, size=(3, 4), height=12)
    block(doc, "Plate", None, at=(0, 60, 0), size=(80, 60), height=4)
    doc.recompute()
    doc.UndoMode = 1

    def found(**args):
        text, error = call("find_bodies", args)
        return text if error else [r["label"] for r in json.loads(text[text.index("{") :])["bodies"]]

    everything = found()
    check("ai find: every body, smallest first", everything == ["PinBody", "Screw", "Lid", "Plate"], everything)
    some = found(max_size=20)
    check("ai find: the small ones", some == ["PinBody", "Screw"], some)
    some = found(min_size=13, max_size=13)
    check("ai find: of one size", some == ["Screw"], some)
    some = found(inside=[45, -1, -1, 85, 35, 10])
    check("ai find: inside a box, where it stands in the design", some == ["Lid"], some)
    text, error = call("find_bodies", {"min_size": 5, "max_size": 2})
    check("ai find: sizes the wrong way round are refused", error and "min_size" in text, text)

    at = small.getGlobalPlacement().Base
    undo = doc.UndoCount
    text, error = call("move_to_component", {"targets": [small.Tip.Name, "Pin"], "component": "Box"})
    inside = components.container_of(small) is box and components.container_of(other) is box
    check("ai move: a body (by its step) and a component", not error and inside, text)
    check("ai move: they stand where they stood", close(small.getGlobalPlacement().Base, at))
    check("ai move: one undo step", doc.UndoCount == undo + 1, doc.UndoNames[:3])
    text, error = call("move_to_component", {"targets": ["Box"], "component": "Pin"})
    check("ai move: not into itself", error and "itself" in text, text)
    text, error = call("move_to_component", {"targets": ["Pin"]})
    check("ai move: to the top level", not error and components.container_of(other) is None, text)
    App.closeDocument(doc.Name)


def ai_caller():
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return answer["text"], bool(answer["is_error"])

    return call


CASES = [cut_and_paste, redefine_plane, redefine_across, redefine_by_ai, selection_tools, save_copy, save_copy_joints, lock_joint, pin_component, sketch_labels, front_everywhere, ai_find_and_move, into_what_it_is_made_of]


def main(only=None):
    from fission180 import commands

    commands.tell = SAID.append
    commands.finish_open_dialog = lambda: True  # (no window, so no dialog can be open)
    names = only or [a for a in sys.argv if a.startswith("case=")]
    names = [n.replace("case=", "") for n in names]
    for case in CASES:
        if names and case.__name__ not in names:
            continue
        try:
            case()
        except Exception:
            check(case.__name__ + ": ran to its end", False, traceback.format_exc())
    print("browser commands done %d" % COUNT[0], flush=True)
    os._exit(0)  # (what the modules posted to Qt has no window to run in)
