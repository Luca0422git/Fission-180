# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless checks of an original component deleted while occurrences of it remain (Fusion
keeps the component, whole, in its other occurrences: fission180/handover.py), in real
FreeCAD without a window (run by Fission180Tests/unit/test_handover_freecad.py). Each check
prints one line:

    handover OK <name>
    handover FAIL <name>: <what was found>

and the run ends with "handover done <count>".
"""

import os
import tempfile
import traceback

import FreeCAD as App

V = App.Vector
RESULTS = []


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    if ok:
        print("handover OK %s" % name, flush=True)
    else:
        print("handover FAIL %s: %s" % (name, detail), flush=True)


def _new(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def _close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _gbox(part):
    from fission180 import components

    box = None
    for body in components.bodies_in(part.Document, part, recursive=True):
        shape = body.Shape.copy()
        parent = body.getParentGeoFeatureGroup()
        if parent is not None:
            shape.transformShape(parent.getGlobalPlacement().toMatrix())
        if box is None:
            box = shape.BoundBox
        else:
            box.add(shape.BoundBox)
    return box


def _same(a, b, tol=1e-6):
    if a is None or b is None:
        return False
    return all(
        abs(getattr(a, k) - getattr(b, k)) < tol
        for k in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax")
    )


def _features(part):
    """[(body label, [feature type...])] of a component's bodies, nested ones too."""
    from fission180 import components

    out = []
    for body in components.bodies_in(part.Document, part, recursive=True):
        out.append((body.Label, [o.TypeId for o in body.Group if o.TypeId != "App::Origin"]))
    return sorted(out)


def _broken(doc):
    return [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]


def _bracket(doc, label="Bracket", parent=None, at=V()):
    """A component designed here: a sketch, a pad on it and a hole-like pocket box."""
    import Part
    import Sketcher

    from fission180 import components

    comp = components.new_component(doc, label, parent)
    comp.Label2 = "A bracket for the test"
    body = components.new_body_in(doc, comp, label="Body1")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sketch.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(20, 0, 0), V(20, 10, 0), V(0, 10, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    cut = body.newObject("PartDesign::SubtractiveBox", "Cut")
    cut.Length, cut.Width, cut.Height = 5, 5, 10
    comp.Placement = App.Placement(at, App.Rotation())
    doc.recompute()
    return comp, body


def _copies(doc, source, places):
    from fission180 import instances

    doc.openTransaction("Paste")
    made = [
        instances.make_instance(source, placement=App.Placement(p, App.Rotation())) for p in places
    ]
    doc.commitTransaction()
    doc.recompute()
    return made


def check_the_occurrence_keeps_the_whole_definition():
    """A bracket designed here (a sketch, a pad, a cut), copied twice; the original deleted
    as the browser does: the first copy keeps the sketch, the pad and the cut (not a frozen
    solid), the original's description, where it stood; the other copy repeats it; a change
    of the pad shows in both. One undo brings the original back and the copies as they were;
    redo; save and reopen."""
    from fission180 import components, instances

    doc = _new("HoKeep")
    saved = os.path.join(tempfile.mkdtemp(prefix="handover-"), "keep.FCStd")
    try:
        bracket, body = _bracket(doc)
        heir, other = _copies(doc, bracket, (V(40, 0, 0), V(80, 0, 0)))
        names = (bracket.Name, heir.Name, other.Name)
        want = _features(bracket)
        boxes = [_gbox(p) for p in (bracket, heir, other)]
        components.remove(doc, bracket)
        doc.recompute()
        heir, other = doc.getObject(names[1]), doc.getObject(names[2])
        kept = (
            doc.getObject(names[0]) is None
            and heir.Label == "Bracket"
            and not instances.is_instance(heir)
            and _features(heir) == want
            and heir.Label2 == "A bracket for the test"
            and instances.source_of(other) is heir
            and _same(_gbox(heir), boxes[1])
            and _same(_gbox(other), boxes[2])
            and not _broken(doc)
        )
        _out("the occurrence keeps the sketch, the pad and the cut", kept, (_features(heir), want))
        pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
        doc.openTransaction("Pad")
        pad.Length = 14
        doc.commitTransaction()
        doc.recompute()
        instances.sync(doc)
        doc.recompute()
        _out(
            "a change of its pad shows in it and in the other copy",
            abs(_gbox(heir).ZLength - 14) < 1e-6 and abs(_gbox(other).ZLength - 14) < 1e-6,
            (_gbox(heir), _gbox(other)),
        )
        doc.undo()  # the pad's change
        doc.undo()  # the delete
        doc.recompute()
        first = doc.getObject(names[0])
        undone = (
            first is not None
            and first.Label == "Bracket"
            and _features(first) == want
            and instances.source_of(doc.getObject(names[1])) is first
            and instances.source_of(doc.getObject(names[2])) is first
            and doc.getObject(names[1]).Label == "Bracket:2"
            and _same(_gbox(first), boxes[0])
            and _same(_gbox(doc.getObject(names[1])), boxes[1])
            and not _broken(doc)
        )
        _out("one undo: the original back, the copies linked to it as before", undone)
        doc.redo()
        doc.recompute()
        heir = doc.getObject(names[1])
        _out(
            "redo: taken over again",
            doc.getObject(names[0]) is None and _features(heir) == want and not _broken(doc),
            _features(heir),
        )
        doc.saveAs(saved)
        _close(doc)
        doc = App.openDocument(saved)
        doc.recompute()
        heir, other = doc.getObject(names[1]), doc.getObject(names[2])
        _out(
            "saved and opened again: the same",
            _features(heir) == want
            and instances.source_of(other) is heir
            and _same(_gbox(other), boxes[2])
            and not _broken(doc),
            (_features(heir), _broken(doc)),
        )
    finally:
        _close(doc)


def _flat_face(body, z):
    for i, face in enumerate(body.Shape.Faces):
        box = face.BoundBox
        if box.ZLength < 1e-9 and abs(box.ZMin - z) < 1e-9:
            return "Face%d" % (i + 1)
    return None


def check_joints_follow_the_occurrence():
    """The original and its copy each jointed (rigid) onto a grounded plate; the original
    deleted: its joint goes with it, the copy's joint holds the copy's moved-in body (the
    plate moved: the copy follows)."""
    from fission180 import components, joints

    doc = _new("HoJoint")
    try:
        plate, plate_body = _bracket(doc, "Plate")
        plate_body.Group[-1].Length = 1  # (a small cut)
        doc.recompute()
        bracket, _b = _bracket(doc, at=V(0, 50, 0))
        (copy,) = _copies(doc, bracket, (V(40, 50, 0),))
        doc.openTransaction("Joints")
        joints.ground(plate)
        made = []
        for part in (bracket, copy):
            body = components.bodies_in(doc, part)[0]
            p1 = joints.Pick(part, body, _flat_face(body, 0.0))
            p2 = joints.Pick(plate, plate_body, _flat_face(plate_body, 10.0))
            s1 = [c for c in joints.snap_candidates(p1) if c["kind"] == "centre"][0]
            s2 = [c for c in joints.snap_candidates(p2) if c["kind"] == "centre"][0]
            joint = joints.create_joint(doc, "rigid", p1, s1, p2, s2)
            joints.set_offset(joint, x=float(15 * len(made)))
            joints.align(joint, first=True)
            made.append(joint.Name)
        doc.commitTransaction()
        doc.recompute()
        sat = _gbox(copy)
        components.remove(doc, bracket)
        doc.recompute()
        left = [n for n in made if doc.getObject(n) is not None]
        joint = doc.getObject(made[1])
        ok = left == [made[1]] and joints.part1(joint) is copy and joints.satisfied(joint)
        _out("the original's joint went, the copy's holds its own body", ok, (left, sat))
        plate.Placement = App.Placement(V(10, 0, 0), App.Rotation())
        doc.recompute()
        joints.solve(doc)
        doc.recompute()
        moved = _gbox(copy)
        _out(
            "the plate moved: the copy follows",
            abs(moved.XMin - (sat.XMin + 10)) < 1e-6 and not _broken(doc),
            (sat, moved, _broken(doc)),
        )
    finally:
        _close(doc)


def check_a_subassembly_keeps_its_inner_joint():
    """A subassembly (a base and an arm inside it, a revolute joint between them) copied; the
    original deleted: the copy has the base and the arm as components with their features,
    and the joint between them, satisfied; the original's joint to the outside goes."""
    from fission180 import components, instances, joints

    doc = _new("HoAsm")
    try:
        asm = components.new_component(doc, "Hinge", None)
        base, base_body = _bracket(doc, "Base", asm)
        arm, arm_body = _bracket(doc, "Arm", asm, at=V(0, 0, 10))
        p1 = joints.Pick(arm, arm_body, _flat_face(arm_body, 0.0))
        p2 = joints.Pick(base, base_body, _flat_face(base_body, 10.0))
        s1 = [c for c in joints.snap_candidates(p1) if c["kind"] == "centre"][0]
        s2 = [c for c in joints.snap_candidates(p2) if c["kind"] == "centre"][0]
        doc.openTransaction("Joint")
        inner = joints.create_joint(doc, "revolute", p1, s1, p2, s2)
        joints.align(inner, first=True)
        doc.commitTransaction()
        doc.recompute()
        (copy,) = _copies(doc, asm, (V(0, 60, 0),))
        box = _gbox(copy)
        components.remove(doc, asm)
        doc.recompute()
        inside = [c.Label for c in components.components_in(doc, copy)]
        joint = doc.getObject(inner.Name)
        ok = (
            not instances.is_instance(copy)
            and sorted(inside) == ["Arm", "Base"]
            and joint is not None
            and components.is_inside(joints.part1(joint), copy)
            and joints.satisfied(joint)
            and _same(_gbox(copy), box)
            and not _broken(doc)
        )
        _out(
            "the copy keeps the base, the arm and the joint between them",
            ok,
            (inside, joint and joint.Label, _gbox(copy), box, _broken(doc)),
        )
    finally:
        _close(doc)


def _screws(doc):
    """Two plates of three holes, an M3 screw by Hardware in all three (one part, two more
    places), a washer under every head (Fission180Lifts on the screw's step)."""
    import Part

    from fission180 import hardware, hardware_place

    body = doc.addObject("PartDesign::Body", "Plate")
    shape = Part.makeBox(60, 20, 5)
    for x in (10, 30, 50):
        shape = shape.cut(Part.makeCylinder(1.7, 5, V(x, 10, 0)))
    source = doc.addObject("Part::Feature", "PlateShape")
    source.Shape = shape
    source.Visibility = False
    base = body.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    doc.recompute()
    rim = None
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is not None and curve.TypeId == "Part::GeomCircle":
            if (V(curve.Center) - V(10, 10, 5)).Length < 1e-6:
                rim = "Edge%d" % (i + 1)
    pick = (base, rim, V(10, 10, 5))
    place = hardware.spot(*pick)
    more = [(base, sub, c) for sub, c in hardware_place.similar(base, place)]
    options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, place)
    doc.openTransaction("Hardware")
    screw = hardware.make(doc, pick, options, more=more)
    doc.recompute()
    hardware.join(screw)
    wplace = hardware.spot(screw, "Face1", None, stack="head")
    woptions = hardware.fit_to_place({"standard": "iso7089"}, wplace)
    wmore = hardware_place.similar_screws(screw, wplace)
    washer = hardware.make(doc, (screw, "Face1", V(wplace["center"])), woptions, more=wmore)
    doc.recompute()
    hardware.join(washer)
    doc.commitTransaction()
    doc.recompute()
    return screw, washer


def _tops(doc, part):
    box = _gbox(part)
    return round(box.Center.x, 4), round(box.ZMin, 4), round(box.ZMax, 4)


def check_a_screw_with_washers_keeps_its_hardware_step():
    """A Hardware screw in three holes with a washer under every head; the first screw
    deleted in the browser: the second takes over with the Hardware step (the screw's record
    names its place first), the washers keep it moved out (its Fission180Lifts link stays),
    the third screw repeats it; a change of the screw's length shows in both; one undo."""
    from fission180 import components, hardware, instances

    doc = _new("HoScrew")
    try:
        screw, washer = _screws(doc)
        parts = hardware.occurrences(screw)
        names = [p.Name for p in parts]
        before = [_tops(doc, p) for p in parts]
        components.remove(doc, parts[0])
        doc.recompute()
        steps = [
            s for s in hardware.steps(doc) if hardware.load_meta(s)["options"]["kind"] == "screw"
        ]
        step = steps[0] if steps else None
        heir = doc.getObject(names[1])
        third = doc.getObject(names[2])
        meta = hardware.load_meta(step) if step is not None else {}
        ok = (
            step is not None
            and hardware.component_of(step) is heir
            and not instances.is_instance(heir)
            and instances.source_of(third) is heir
            and [r.get("part") for r in meta.get("more", [])] == [names[2]]
            and abs(hardware.lift_of(step) - 0.5) < 1e-9
            and [_tops(doc, p) for p in (heir, third)] == before[1:]
            and not _broken(doc)
        )
        _out(
            "the second screw takes over the Hardware step, still out for its washer",
            ok,
            (
                step and step.Label,
                [r.get("part") for r in meta.get("more", [])],
                [_tops(doc, p) for p in (heir, third)],
                before,
                _broken(doc),
            ),
        )
        if step is not None:
            doc.openTransaction("Hardware")
            hardware.update(step, options={"length": 16})
            doc.commitTransaction()
            doc.recompute()
            instances.sync(doc)
            doc.recompute()
            grown = [_tops(doc, p) for p in (heir, third)]
            _out(
                "the screw made longer: both remaining screws grow, where they stand",
                all(
                    abs(g[1] - (b[1] - 4)) < 1e-6 and g[0] == b[0]
                    for g, b in zip(grown, before[1:])
                ),
                (grown, before),
            )
            doc.undo()
        doc.undo()
        doc.recompute()
        first = doc.getObject(names[0])
        back = (
            first is not None
            and hardware.component_of(hardware.steps(doc)[0]) is first
            and [_tops(doc, doc.getObject(n)) for n in names] == before
            and not _broken(doc)
        )
        _out("one undo: the first screw back as the original", back)
    finally:
        _close(doc)


def check_a_duplicated_screw_takes_over_its_joint_and_nut():
    """A Hardware screw in one hole, Duplicate With Joints into a second hole, a nut put onto
    the copy; the first screw deleted: the copy takes the Hardware step over, its as-built
    joint to the plate holds the moved-in body (the plate moved: it follows), and the nut's
    place (clicked on the copy) is on the moved-in body (a change of the nut keeps it)."""
    from fission180 import components, duplicate_joints as dj, hardware, joints

    doc = _new("HoDup")
    try:
        import Part

        body = doc.addObject("PartDesign::Body", "Plate")
        shape = Part.makeBox(60, 20, 5)
        for x in (10, 30):
            shape = shape.cut(Part.makeCylinder(1.7, 5, V(x, 10, 0)))
        source = doc.addObject("Part::Feature", "PlateShape")
        source.Shape = shape
        base = body.newObject("PartDesign::FeatureBase", "BaseFeature")
        base.BaseFeature = source
        doc.recompute()

        def rim(x):
            for i, edge in enumerate(base.Shape.Edges):
                curve = getattr(edge, "Curve", None)
                if curve is not None and curve.TypeId == "Part::GeomCircle":
                    if (V(curve.Center) - V(x, 10, 5)).Length < 1e-6:
                        return "Edge%d" % (i + 1)

        pick = (base, rim(10), V(10, 10, 5))
        options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, hardware.spot(*pick))
        doc.openTransaction("Hardware")
        screw = hardware.make(doc, pick, options)
        doc.recompute()
        hardware.join(screw)
        doc.commitTransaction()
        doc.recompute()
        first = hardware.component_of(screw)
        joint, side = dj.default_joint([first])
        p2 = joints.Pick(body, body, rim(30), V(30, 10, 5))
        snap = [c for c in joints.snap_candidates(p2) if c["kind"] == "circle"][0]
        doc.openTransaction("Duplicate")
        (copy,), _made = dj.duplicate(doc, [first], joint, side, p2, snap)
        doc.commitTransaction()
        doc.recompute()
        copy_body = components.bodies_in(doc, copy)[0]
        place = hardware.spot(copy_body.Tip, "Face1", None)
        doc.openTransaction("Nut")
        nut = hardware.make(
            doc,
            (copy_body.Tip, "Face1", V(place["center"])),
            hardware.fit_to_place({"standard": "iso4032"}, place),
        )
        doc.recompute()
        hardware.join(nut)
        doc.commitTransaction()
        doc.recompute()
        joints.ground(body)
        sat, nut_at = _gbox(copy), _gbox(hardware.component_of(nut))
        components.remove(doc, first)
        doc.recompute()
        steps = [
            s for s in hardware.steps(doc) if hardware.load_meta(s)["options"]["kind"] == "screw"
        ]
        held = [
            j
            for j in joints.joints(doc)
            if copy in (joints.part1(j), joints.part2(j))
            and body in (joints.part1(j), joints.part2(j))
        ]
        ok = (
            len(steps) == 1
            and hardware.component_of(steps[0]) is copy
            and len(held) == 1
            and joints.satisfied(held[0])
            and _same(_gbox(copy), sat)
            and not _broken(doc)
        )
        _out(
            "the copy takes the screw over with its joint to the plate",
            ok,
            (len(steps), held, _broken(doc)),
        )
        doc.openTransaction("Nut")
        hardware.update(nut, options={})
        doc.commitTransaction()
        doc.recompute()
        _out(
            "the nut clicked on the copy stays on it after a change",
            _same(_gbox(hardware.component_of(nut)), nut_at)
            and hardware.pick_of(nut) is not None
            and hardware.pick_of(nut)[0] is components.bodies_in(doc, copy)[0].Tip,
            (_gbox(hardware.component_of(nut)), nut_at, hardware.pick_of(nut)),
        )
        body.Placement = App.Placement(V(0, 10, 0), App.Rotation())
        doc.recompute()
        joints.solve(doc)
        doc.recompute()
        moved = _gbox(copy)
        _out(
            "the plate moved: the copy that took over follows",
            abs(moved.YMin - (sat.YMin + 10)) < 1e-6 and abs(moved.XMin - sat.XMin) < 1e-6,
            (sat, moved),
        )
    finally:
        _close(doc)


COMPONENTS = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 10]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
    {"op": "components_from_bodies", "id": "k1", "bodies": ["e1"], "label": "Bracket"},
    {
        "op": "component_pattern",
        "id": "p1",
        "component": "k1",
        "kind": "rectangular",
        "direction": "X",
        "quantity": 3,
        "distance": 30,
        "distribution": "spacing",
    },
]


def _built(doc, steps):
    from Fission180Tests.golden.builder import Builder

    builder = Builder(doc)
    for step in steps:
        builder.run(step)
        doc.recompute()
    doc.clearUndos()
    return builder


def _settle(doc):
    from fission180 import component_pattern, instances

    for _k in range(3):
        doc.recompute()
        changed = instances.sync(doc)
        changed = component_pattern.follow_counts(doc) or changed
        if not changed:
            break
    doc.recompute()


def check_a_pattern_keeps_repeating_the_component():
    """A bracket with a rectangular pattern of two copies (x 30, 60) and no other occurrence;
    the original deleted: the first copy takes the component over (its sketch and extrude)
    and leaves the pattern, the pattern repeats it from where the original stood (the other
    copy stays at x 60, not red); the extrude made longer: the copy follows; the pattern's
    spacing changed: the copy moves; one undo brings it all back; save and reopen."""
    from fission180 import component_pattern, components, instances, pattern

    doc = _new("HoPattern")
    saved = os.path.join(tempfile.mkdtemp(prefix="handover-"), "pattern.FCStd")
    try:
        builder = _built(doc, COMPONENTS)
        bracket, step = builder.objects["k1"], builder.objects["p1"]
        made = component_pattern.copies(step)
        names = [bracket.Name] + [m.Name for m in made]
        want = _features(bracket)
        boxes = [_gbox(p) for p in [bracket] + made]
        doc.openTransaction("Delete")
        components.remove(doc, bracket, _top=False, _leaving=bracket)
        doc.commitTransaction()
        _settle(doc)
        heir, other = doc.getObject(names[1]), doc.getObject(names[2])
        ok = (
            heir is not None
            and not instances.is_instance(heir)
            and _features(heir) == want
            and component_pattern.source_of(step) is heir
            and component_pattern.copies(step) == [other]
            and instances.source_of(other) is heir
            and _same(_gbox(heir), boxes[1])
            and _same(_gbox(other), boxes[2])
            and not _broken(doc)
        )
        _out(
            "the first copy takes the component over, the pattern keeps the other in place",
            ok,
            (heir and _features(heir), _gbox(other), boxes[2], _broken(doc)),
        )
        pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
        doc.openTransaction("Extrude")
        pad.Length = 8
        doc.commitTransaction()
        _settle(doc)
        _out(
            "the extrude made longer: the pattern's copy follows",
            abs(_gbox(other).ZLength - 8) < 1e-6 and abs(_gbox(other).XMin - boxes[2].XMin) < 1e-6,
            _gbox(other),
        )
        doc.openTransaction("Pattern")
        step.Distance = 40
        doc.commitTransaction()
        _settle(doc)
        _out(
            "the pattern's spacing changed: its copy moves (it still works)",
            abs(_gbox(other).XMin - (boxes[0].XMin + 80)) < 1e-6 and not _broken(doc),
            (_gbox(other), boxes[0], [o.Label for o in doc.Objects if "Error" in o.State]),
        )
        doc.undo()
        doc.undo()
        doc.undo()
        _settle(doc)
        first = doc.getObject(names[0])
        back = (
            first is not None
            and component_pattern.source_of(step) is first
            and not getattr(step, component_pattern.SEEDED, False)
            and [p.Name for p in component_pattern.copies(step)] == names[1:]
            and all(_same(_gbox(doc.getObject(n)), b) for n, b in zip(names, boxes))
            and not _broken(doc)
        )
        _out("three undos: the original, its pattern and both copies as they were", back)
        doc.redo()
        _settle(doc)
        doc.saveAs(saved)
        _close(doc)
        doc = App.openDocument(saved)
        _settle(doc)
        step = [o for o in doc.Objects if component_pattern.is_component_pattern(o)][0]
        other = doc.getObject(names[2])
        _out(
            "redo, saved and opened again: the pattern repeats the copy that took over",
            component_pattern.source_of(step) is doc.getObject(names[1])
            and _same(_gbox(other), boxes[2])
            and not _broken(doc),
            (_gbox(other), boxes[2], _broken(doc)),
        )
        del pattern
    finally:
        _close(doc)


def check_a_pattern_and_a_pasted_occurrence():
    """The bracket, its pattern and a pasted occurrence (y 40): the original deleted, the
    pasted one takes over and the pattern's two copies stay where they are, following it."""
    from fission180 import component_pattern, components, instances

    doc = _new("HoPatternPaste")
    try:
        steps = (
            COMPONENTS[:3]
            + [{"op": "component_paste", "id": "i1", "component": "k1", "dx": 0, "dy": 40}]
            + COMPONENTS[3:]
        )
        builder = _built(doc, steps)
        bracket, step, pasted = builder.objects["k1"], builder.objects["p1"], builder.objects["i1"]
        made = component_pattern.copies(step)
        boxes = [_gbox(p) for p in made]
        doc.openTransaction("Delete")
        components.remove(doc, bracket, _top=False, _leaving=bracket)
        doc.commitTransaction()
        _settle(doc)
        ok = (
            not instances.is_instance(pasted)
            and component_pattern.source_of(step) is pasted
            and component_pattern.copies(step) == made
            and all(instances.source_of(m) is pasted for m in made)
            and all(_same(_gbox(m), b) for m, b in zip(made, boxes))
            and not _broken(doc)
        )
        _out(
            "the pasted occurrence takes over, the pattern's copies stay in place",
            ok,
            ([_gbox(m) for m in made], boxes, _broken(doc)),
        )
    finally:
        _close(doc)


def _own_pattern(doc, kind, part, **refs):
    """A pattern of `part` (circular about refs["axis"], or a mirror across refs["plane"])."""
    from fission180 import pattern

    options = {"pattern_type": "components", "objects": [(part, "")]}
    if kind == "circular":
        options.update(axis=(refs["axis"], ""), quantity=4, angle=360.0)
    else:
        options.update(plane=(refs["plane"], ""))
    doc.openTransaction("Pattern")
    step = pattern.build(kind, options)
    doc.commitTransaction()
    _settle(doc)
    return step


def _origin(part, role):
    for feature in part.Origin.OriginFeatures:
        if feature.Role == role:
            return feature
    return None


def _centres(parts):
    return [tuple(round(v, 4) for v in _gbox(p).Center) for p in parts]


def check_a_pattern_about_the_originals_own_axis_or_plane_stays():
    """A Wheel at x 50 with a pasted occurrence at y 80, patterned circularly about the
    Wheel's own Z axis (and, in a second design, mirrored across its own YZ plane); no other
    origin stands there. The Wheel deleted: a hidden stand-in axis (plane) is made exactly
    where the Wheel's was, owned by the pattern and just before it in the timeline, and the
    pattern's copies do not move; one undo takes the stand-in away again; the pattern deleted
    in the timeline takes its stand-in with it."""
    from fission180 import component_pattern, components, instances, pattern, timeline_ops

    for kind, role in (("circular", "Z_Axis"), ("mirror", "YZ_Plane")):
        doc = _new("HoAxis")
        try:
            wheel, _body = _bracket(doc, "Wheel", at=V(50, 0, 0))
            (pasted,) = _copies(doc, wheel, (V(0, 80, 0),))
            if kind == "circular":
                step = _own_pattern(doc, kind, wheel, axis=_origin(wheel, role))
            else:
                step = _own_pattern(doc, kind, wheel, plane=_origin(wheel, role))
            made = component_pattern.copies(step)
            before = _centres(made)
            ref = step.Axis if kind == "circular" else step.MirrorPlane
            if kind == "circular":
                wanted = component_pattern.global_axis(ref)
            else:
                wanted = component_pattern.global_plane(ref)
            doc.openTransaction("Delete")
            components.remove(doc, wheel, _top=False, _leaving=wheel)
            doc.commitTransaction()
            _settle(doc)
            ref = step.Axis if kind == "circular" else step.MirrorPlane
            datum = ref[0] if ref else None
            owned = component_pattern.stand_ins(step)
            if kind == "circular":
                now = component_pattern.global_axis(ref) if datum is not None else None
            else:
                now = component_pattern.global_plane(ref) if datum is not None else None
            names = timeline_ops.timeline(doc).names()
            ok = (
                datum is not None
                and datum.TypeId in ("Part::DatumLine", "Part::DatumPlane")
                and owned == [datum]
                and now is not None
                and (now[0] - wanted[0]).cross(wanted[1]).Length < 1e-9
                and abs(abs(now[1].dot(wanted[1])) - 1) < 1e-12
                and datum.Name in names
                and step.Name in names
                and names.index(datum.Name) == names.index(step.Name) - 1
                and component_pattern.source_of(step) is pasted
                and _centres(made) == before
                and all(instances.source_of(m) is pasted for m in made)
                and not _broken(doc)
            )
            _out(
                "%s about the deleted original's own %s: a stand-in there, the copies stay"
                % (kind, pattern.ORIGIN_NAMES.get(role, role)),
                ok,
                (datum and datum.Label, now, wanted, _centres(made), before, names, _broken(doc)),
            )
            name = datum.Name if datum is not None else ""
            doc.undo()
            _settle(doc)
            _out(
                "%s: one undo, the original back and no stand-in" % kind,
                doc.getObject(name) is None
                and component_pattern.source_of(step) is doc.getObject(wheel.Name)
                and _centres(made) == before,
                (doc.getObject(name), _centres(made)),
            )
            doc.redo()
            _settle(doc)
            timeline_ops.delete(doc, [step.Name])
            doc.recompute()
            _out(
                "%s: the pattern deleted takes its stand-in with it" % kind,
                doc.getObject(name) is None,
                doc.getObject(name),
            )
        finally:
            _close(doc)


def _png(path, w=4, h=4):
    import struct
    import zlib

    raw = b"".join(b"\x00" + b"\xff\x00\x00\xff" * w for _ in range(h))

    def chunk(tag, data):
        body = tag + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw)))
        f.write(chunk(b"IEND", b""))
    return path


def check_decals_and_drawings_follow():
    """A decal on the original's top face and a drawing with a view of the original, one of
    the copy and a page of every body; the original deleted: the decal goes into the
    occurrence that took over, on its moved-in body, where the copy stood; every view shows
    the occurrence that took over (none goes blank); one undo puts the decal back."""
    from fission180 import components, decal, drawing

    doc = _new("HoDecal")
    try:
        bracket, body = _bracket(doc)
        (copy,) = _copies(doc, bracket, (V(40, 0, 0),))
        image = _png(os.path.join(tempfile.mkdtemp(prefix="handover-"), "logo.png"))
        top = _flat_face(body, 10.0)
        doc.openTransaction("Decal")
        sticker = decal.make(body, top, V(15, 7, 10), image, (4, 4))
        doc.commitTransaction()
        doc.recompute()
        copy_body = components.bodies_in(doc, copy)[0]
        doc.openTransaction("Drawing")
        page = drawing.create_drawing(doc, [body, copy_body], label="Brackets")
        mine = drawing.add_base_view(page, [body], 100.0, 150.0, scale=1.0)
        theirs = drawing.add_base_view(page, [copy_body], 200.0, 150.0, scale=1.0)
        whole = drawing.add_base_view(page, [bracket], 300.0, 150.0, scale=1.0)
        doc.commitTransaction()
        doc.recompute()
        names = (sticker.Name, mine.Name, theirs.Name, whole.Name)
        components.remove(doc, bracket)
        doc.recompute()
        sticker = doc.getObject(names[0])
        moved = components.bodies_in(doc, copy)
        ok = (
            sticker is not None
            and moved
            and sticker.Body is moved[0]
            and components.container_of(sticker) is copy
            and "Error" not in sticker.State
            and "Invalid" not in sticker.State
        )
        _out(
            "the decal goes along, on the moved-in body of the occurrence that took over",
            ok,
            (sticker and sticker.Body and sticker.Body.Label, moved, sticker and sticker.State),
        )
        views = [doc.getObject(n) for n in names[1:]]
        shown = [[s.Name for s in v.Source if s is not None] for v in views]
        ok = (
            all(shown)
            and shown[0] == [moved[0].Name]
            and shown[1] == [moved[0].Name]
            and shown[2] == [copy.Name]
            and [s.Name for s in page.Fission180Sources] == [moved[0].Name]
        )
        _out("every view shows the occurrence that took over (none blank)", ok, shown)
        doc.undo()
        doc.recompute()
        sticker = doc.getObject(names[0])
        _out(
            "one undo: the decal back on the original",
            sticker is not None
            and sticker.Body is body
            and components.container_of(sticker) is doc.getObject(bracket.Name)
            and [s.Name for s in doc.getObject(names[1]).Source] == [body.Name],
            sticker and sticker.Body,
        )
    finally:
        _close(doc)


def check_every_way_of_deleting():
    """The original deleted by the timeline's Delete, the AI's delete_step and Remove of a
    Hardware part (its own places go with it; a copy made by Copy / Paste takes over): each
    leaves an occurrence with the whole definition."""
    from fission180 import components, hardware, instances, timeline_ops
    from fission180.ai import headless

    for how in ("timeline Delete", "the AI's delete_step"):
        doc = _new("HoWays")
        try:
            bracket, _b = _bracket(doc)
            (copy,) = _copies(doc, bracket, (V(40, 0, 0),))
            want = _features(bracket)
            if how == "timeline Delete":
                timeline_ops.delete(doc, [bracket.Name])
            else:
                answer = headless.call("delete_step", {"steps": [bracket.Name]})
                if answer["is_error"]:
                    raise AssertionError(answer["text"])
            doc.recompute()
            _out(
                "%s: the copy keeps the whole definition" % how,
                _features(copy) == want and not instances.is_instance(copy) and not _broken(doc),
                _features(copy),
            )
        finally:
            _close(doc)
    doc = _new("HoRemove")
    try:
        screw, _washer = _screws(doc)
        first = hardware.component_of(screw)
        (dup,) = _copies(doc, first, (V(0, 40, 0),))
        hardware.remove(screw)
        doc.recompute()
        steps = [
            s for s in hardware.steps(doc) if hardware.load_meta(s)["options"]["kind"] == "screw"
        ]
        ok = (
            len(steps) == 1
            and hardware.component_of(steps[0]) is dup
            and hardware.pick_of(steps[0]) is None
            and len(components.bodies_in(doc, dup)) == 1
            and not _broken(doc)
        )
        _out(
            "Remove of a Hardware part: its places go, a pasted copy keeps the part",
            ok,
            ([hardware.component_of(s).Label for s in steps], _broken(doc)),
        )
    finally:
        _close(doc)


def check_a_copy_keeps_its_shape_without_being_computed():
    """A body that began as a copy of one in a component that is deleted (Create Copy into another
    component) stays as it is, and neither it nor the steps on it are computed again."""
    from fission180 import components, move, timeline_ops

    doc = _new("CopyStays")

    class Seen:
        names = []

        def slotRecomputedObject(self, obj):
            self.names.append(obj.Name)

    seen = Seen()
    try:
        comp, body = _bracket(doc)
        other = components.new_component(doc, "Other")
        into = components.new_body_in(doc, other, label="Copy")
        (step,) = move.build({"bodies": [body], "move_type": "translate", "dx": 40, "copy": True, "into": into})
        cut = into.newObject("PartDesign::SubtractiveBox", "Notch")
        cut.Length, cut.Width, cut.Height = 55, 3, 3
        timeline_ops.recompute(doc)
        was, volume = into.Shape, into.Shape.Volume
        ready = not _broken(doc) and step.Source is not None and step.State == ["Up-to-date"]
        _out("a copy of a body in another component, cut", ready and volume < 1750.0 - 1.0, (volume, _broken(doc)))
        App.addDocumentObserver(seen)
        components.remove(doc, comp)
        computed = {step.Name, cut.Name, into.Name} & set(seen.names)
        _out("the component deleted: the copy is not computed again", not computed, computed)
        ok = step.Source is None and into.Shape.isPartner(was) and not _broken(doc)
        _out("... it has the shape it had", ok, (step.Source, into.Shape.Volume, _broken(doc)))
        _out("... and nothing waits to be computed", step.State == ["Up-to-date"], step.State)
        step.touch()
        timeline_ops.recompute(doc)
        same = abs(into.Shape.Volume - volume) < 1e-6 and not _broken(doc)
        _out("... which is what computing it gives", same, (into.Shape.Volume, volume, _broken(doc)))
        doc.undo()
        timeline_ops.recompute(doc)
        back = step.Source is not None and abs(into.Shape.Volume - volume) < 1e-6
        _out("Undo: the copy follows its original again", back and not _broken(doc), (step.Source, _broken(doc)))
    finally:
        App.removeDocumentObserver(seen)
        _close(doc)


def main():
    checks = [v for k, v in sorted(globals().items()) if k.startswith("check_") and callable(v)]
    for check in checks:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("handover done %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
