# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless checks of INSERT > Hardware's places on a screw and on a sketch point, and of
Duplicate With Joints on a part put in by Hardware (known issues fixed in 0.1.0-beta.4.5.x),
in real FreeCAD without a window (run by Fission180Tests/unit/test_hardware_stack_freecad.py).
Each check prints one line:

    hwstack OK <name>
    hwstack FAIL <name>: <what was found>

and the run ends with "hwstack done <count>".

The parts: two plates as root bodies, "Top" (5 mm, z 0..5) on "Bottom" (3 mm, z -3..0), with
three 3.4 mm clearance holes through both at x = 10, 30, 50 (y 10), and an M3 x 12 socket
head cap screw put by Hardware on the top rim of the first hole, held by its rigid joint.
"""

import os
import tempfile
import traceback

import FreeCAD as App

V = App.Vector
RESULTS = []
HOLES = (10.0, 30.0, 50.0)


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    if ok:
        print("hwstack OK %s" % name, flush=True)
    else:
        print("hwstack FAIL %s: %s" % (name, detail), flush=True)


def _plate(doc, name, z, height):
    import Part

    body = doc.addObject("PartDesign::Body", name)
    shape = Part.makeBox(60, 20, height, V(0, 0, z))
    for x in HOLES:
        shape = shape.cut(Part.makeCylinder(1.7, height, V(x, 10, z)))
    source = doc.addObject("Part::Feature", name + "Shape")
    source.Shape = shape
    source.Visibility = False
    base = body.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    return body, base


def _rim(base, x, z):
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is None or curve.TypeId != "Part::GeomCircle":
            continue
        if (V(curve.Center) - V(x, 10, z)).Length < 1e-6:
            return "Edge%d" % (i + 1)
    raise AssertionError("no rim at %s, %s" % (x, z))


def _design(name):
    """(doc, top body, top base, bottom body, the screw's Hardware step)."""
    from fission180 import hardware

    doc = App.newDocument(name)
    top, top_base = _plate(doc, "Top", 0.0, 5.0)
    bottom, _bottom_base = _plate(doc, "Bottom", -3.0, 3.0)
    doc.recompute()
    pick = (top_base, _rim(top_base, 10, 5), V(10, 10, 5))
    options = hardware.fit_to_place(
        {"standard": "iso4762", "size": "3", "length": 12}, hardware.spot(*pick)
    )
    screw = hardware.make(doc, pick, options)
    doc.recompute()
    hardware.join(screw)
    doc.recompute()
    return doc, top, top_base, bottom, screw


def _onto(doc, screw, standard, stack="tip", similar=False):
    """A nut or a washer put onto the screw as a click on it does (the dialog's rules):
    stack "head" is a click on the screw's head."""
    from fission180 import hardware, hardware_place

    place = hardware.spot(screw, "Face1", None, stack=stack)
    options = hardware.fit_to_place({"standard": standard, "size": "8"}, place)
    more = hardware_place.similar_screws(screw, place) if similar else None
    part = hardware.make(doc, (screw, "Face1", V(place["center"])), options, more=more)
    doc.recompute()
    made = hardware.join(part)
    doc.recompute()
    return part, made


def _zrange(step):
    from fission180 import hardware

    shape = step.Shape.copy()
    shape.transformShape(hardware.component_of(step).getGlobalPlacement().toMatrix())
    box = shape.BoundBox
    return round(box.ZMin, 4), round(box.ZMax, 4), round(box.Center.x, 4), round(box.Center.y, 4)


def _box(part):
    """The design-space box of a component's bodies (an occurrence included)."""
    from fission180 import components

    box = None
    for body in components.bodies_in(part.Document, part):
        shape = body.Shape.copy()
        parent = body.getParentGeoFeatureGroup()
        if parent is not None:
            shape.transformShape(parent.getGlobalPlacement().toMatrix())
        if box is None:
            box = shape.BoundBox
        else:
            box.add(shape.BoundBox)
    return box


def _hole_snap(body, x, z, kind="circle"):
    from fission180 import joints

    base = body.Group[0]
    pick = joints.Pick(body, body, _rim(base, x, z), V(x, 10, z))
    found = [c for c in joints.snap_candidates(pick) if c["kind"] == kind]
    return pick, found[0]


# -- Duplicate With Joints on a Hardware screw ----------------------------------------------------
def check_duplicate_takes_a_hardware_screw():
    from fission180 import duplicate_joints as dj, hardware, joints

    doc, top, _tb, _bottom, screw = _design("HwDup1")
    part = hardware.component_of(screw)
    joint, side = dj.default_joint([part])
    why = dj.check([part], joint, side) if joint is not None else "no open joint"
    _out("the screw's joint is open and taken", joint is not None and why == "", why)
    pick, snap = _hole_snap(top, 30, 5)
    copies, made = dj.duplicate(doc, [part], joint, side, pick, snap)
    doc.recompute()
    box, first = _box(copies[0]), _box(part)
    _out(
        "the copy stands in the second hole as the screw in the first",
        abs(box.Center.x - 30) < 1e-6
        and abs(box.Center.y - 10) < 1e-6
        and abs(box.ZMin - first.ZMin) < 1e-6
        and abs(box.ZMax - first.ZMax) < 1e-6,
        (box, first),
    )
    new = made[0]
    _out(
        "the copy is held by a rigid joint to the plate, satisfied",
        joints.fusion_type(new) == "rigid"
        and {joints.part1(new).Name, joints.part2(new).Name} == {copies[0].Name, top.Name}
        and joints.satisfied(new),
        [(j.Label, joints.part1(j).Label, joints.part2(j).Label) for j in made],
    )
    record = joints._json(new, joints.PROPS["snap2"])
    _out(
        "its joint is on the second hole's edge (it follows the hole)",
        record.get("kind") == "circle" and record.get("element") == pick.element,
        record,
    )
    from fission180 import instances

    _out(
        "the copy is an occurrence of the screw (one part in the parts list)",
        instances.source_of(copies[0]) is part,
        copies[0].Label,
    )
    App.closeDocument(doc.Name)


def check_duplicate_keeps_the_screw_the_right_way_round():
    """A clicked place whose Z points into the part (a round edge runs either way) is turned
    round; a place on the other face puts the copy in from that side."""
    from fission180 import duplicate_joints as dj, hardware

    doc, top, _tb, _bottom, screw = _design("HwDup2")
    part = hardware.component_of(screw)
    joint, side = dj.default_joint([part])
    first = _box(part)
    pick, snap = _hole_snap(top, 30, 5)
    z = V(0, 0, 1)
    for name, frame in (
        ("its Z out of the part", snap["frame"]),
        (
            "its Z into the part",
            snap["frame"].multiply(App.Placement(V(), App.Rotation(V(1, 0, 0), 180))),
        ),
    ):
        moved = dj._place_as_built(joint, side, pick, dict(snap, frame=frame))
        plc = moved.multiply(part.getGlobalPlacement())
        _out(
            "a place with %s: the copy comes in from outside, head up" % name,
            (plc.Base - V(30, 10, 5)).Length < 1e-6 and (plc.Rotation.multVec(z) - z).Length < 1e-6,
            plc,
        )
    pick, snap = _hole_snap(top, 50, 0)  # the hole's rim on the top plate's underside
    copies, _made = dj.duplicate(doc, [part], joint, side, pick, snap)
    doc.recompute()
    box = _box(copies[0])
    _out(
        "a rim on the underside: the copy goes in from below, head down",
        abs(box.ZMin - (0.0 - (first.ZMax - 5.0))) < 1e-6 and abs(box.Center.x - 50) < 1e-6,
        (box, first),
    )
    App.closeDocument(doc.Name)


def check_duplicate_takes_a_screw_with_its_washer_and_nut():
    from fission180 import duplicate_joints as dj, hardware, joints

    doc, top, _tb, _bottom, screw = _design("HwDup3")
    washer, _ = _onto(doc, screw, "iso7089")
    nut, _ = _onto(doc, screw, "iso4032")
    members = [hardware.component_of(s) for s in (screw, washer, nut)]
    joint, side = dj.default_joint(members)
    _out(
        "screw, washer and nut: one open joint (the screw's), two enclosed",
        joint is not None
        and dj.check(members, joint, side) == ""
        and len(dj.enclosed_joints(members)) == 2,
        (joint and joint.Label, dj.check(members, joint, side) if joint else None),
    )
    pick, snap = _hole_snap(top, 30, 5)
    before = len(joints.joints(doc))
    copies, made = dj.duplicate(doc, members, joint, side, pick, snap)
    doc.recompute()
    boxes = [_box(c) for c in copies]
    firsts = [_box(m) for m in members]
    same = all(
        abs(b.Center.x - 30) < 1e-6 and abs(b.ZMin - f.ZMin) < 1e-6 and abs(b.ZMax - f.ZMax) < 1e-6
        for b, f in zip(boxes, firsts)
    )
    _out("each copy stands at the second hole as its original at the first", same, boxes)
    _out(
        "three joints made (the screw's, the washer's and the nut's), all satisfied",
        len(joints.joints(doc)) == before + 3 and all(joints.satisfied(j) for j in made),
        [(j.Label, joints.part1(j).Label, joints.part2(j).Label) for j in made],
    )
    App.closeDocument(doc.Name)


def check_an_as_built_joint_with_no_geometry_is_still_refused():
    from fission180 import duplicate_joints as dj, hardware, joints

    doc, top, _tb, _bottom, screw = _design("HwDup4")
    part = hardware.component_of(screw)
    for joint in list(joints.joints(doc)):
        joints.delete_joint(joint)
    joints.create_as_built_joint(doc, "rigid", part, top)  # where they stand, no edge
    doc.recompute()
    joint, side = dj.default_joint([part])
    why = dj.check([part], joint, side) if joint is not None else ""
    _out("as built on both sides: refused with the reason", "as-built" in why, why)
    App.closeDocument(doc.Name)


# -- a nut or a washer onto a screw ---------------------------------------------------------------
def check_nut_goes_past_the_plates():
    from fission180 import hardware, joints

    doc, _top, _tb, _bottom, screw = _design("HwNut1")
    nut, made = _onto(doc, screw, "iso4032")
    z0, z1, x, y = _zrange(nut)
    _out(
        "the nut is on the screw's axis, against the bottom plate (M3: 2.4 high)",
        (x, y) == (10.0, 10.0) and abs(z1 + 3.0) < 1e-6 and abs(z0 + 5.4) < 1e-6,
        (z0, z1, x, y),
    )
    options = hardware.load_meta(nut)["options"]
    _out(
        "the screw's size (an M8 asked for), no hole made",
        options["size"] == "3" and not options["make_hole"] and hardware.hole_of(nut) is None,
        options,
    )
    screw_part = hardware.component_of(screw)
    _out(
        "a rigid joint holds the nut to the screw",
        len(made) == 1
        and joints.part2(made[0]) is screw_part
        and joints.part1(made[0]) is hardware.component_of(nut)
        and joints.satisfied(made[0]),
        [(j.Label, joints.part1(j).Label, joints.part2(j).Label) for j in made],
    )
    hardware.update(nut, options={})
    doc.recompute()
    _out("a change leaves it where it is (its own body is no stop)", _zrange(nut)[:2] == (z0, z1))
    App.closeDocument(doc.Name)


def check_washer_then_nut_stack_up():
    doc, _top, _tb, _bottom, screw = _design("HwNut2")
    washer, _ = _onto(doc, screw, "iso7089")
    nut, _ = _onto(doc, screw, "iso4032")
    w, n = _zrange(washer), _zrange(nut)
    _out(
        "the washer against the plate, the nut against the washer",
        abs(w[1] + 3.0) < 1e-6 and abs(w[0] + 3.5) < 1e-6 and abs(n[1] + 3.5) < 1e-6,
        (w, n),
    )
    App.closeDocument(doc.Name)


def check_nut_onto_an_occurrence_and_inch():
    from fission180 import hardware, hardware_place, instances

    doc, _top, _tb, _bottom, screw = _design("HwNut3")
    part = hardware.component_of(screw)
    copy = instances.make_instance(part, placement=App.Placement(V(30, 10, 5), App.Rotation()))
    doc.recompute()
    from fission180 import components

    body = components.bodies_in(doc, copy)[0]
    place = hardware_place.spot(body.Tip, "Face1", None)
    _out(
        "a copy of the screw takes a nut on its own axis",
        place.get("fastener") is not None and (V(place["center"]) - V(30, 10, -3)).Length < 1e-6,
        place.get("center"),
    )
    from fission180 import hardware_core as core

    options = core.fit_to_fastener(
        {"standard": "iso4032"}, {"standard": "asme_shcs", "size": "#10"}
    )
    _out("an inch screw takes an inch nut", options["standard"] == "asme_nut", options["standard"])
    App.closeDocument(doc.Name)


def check_only_nuts_and_washers_go_onto_a_screw():
    from fission180 import hardware, hardware_core as core

    doc, _top, _tb, _bottom, screw = _design("HwNut4")
    place = hardware.spot(screw, "Face1", None)
    try:
        hardware.fit_to_place({"standard": "iso4762"}, place)
        refused = ""
    except core.HardwareError as exc:
        refused = str(exc)
    _out("a screw onto a screw is refused with the reason", "nut or a washer" in refused, refused)
    App.closeDocument(doc.Name)


# -- a washer under the head (Fusion's top stack) -------------------------------------------------
def check_washer_under_the_head_moves_the_screw_out():
    from fission180 import hardware, joints

    doc, _top, _tb, _bottom, screw = _design("HwHead1")
    before = _zrange(screw)
    washer, made = _onto(doc, screw, "iso7089", stack="head")
    w, after = _zrange(washer), _zrange(screw)
    _out(
        "the washer goes under the head, on the plate (M3: 0.5 thick)",
        w == (5.0, 5.5, 10.0, 10.0),
        w,
    )
    _out(
        "the screw moves out by the washer's thickness",
        after[0] == round(before[0] + 0.5, 4) and after[1] == round(before[1] + 0.5, 4),
        (before, after),
    )
    _out(
        "the washer is jointed to the screw, the screw still to the plate",
        len(made) == 1 and all(joints.satisfied(j) for j in joints.joints(doc)),
        [(j.Label, joints.satisfied(j)) for j in joints.joints(doc)],
    )
    nut, _ = _onto(doc, screw, "iso4032")
    _out(
        "a nut after it still goes past the plates", _zrange(nut)[:2] == (-5.4, -3.0), _zrange(nut)
    )
    second, _ = _onto(doc, screw, "iso7089", stack="head")
    joints.solve(doc)
    doc.recompute()
    _out(
        "a second washer right under the head: the screw out again, the first washer and the "
        "nut where they were",
        _zrange(second)[:2] == (5.5, 6.0)
        and _zrange(screw)[1] == round(before[1] + 1.0, 4)
        and _zrange(nut)[:2] == (-5.4, -3.0)
        and _zrange(washer)[:2] == (5.0, 5.5),
        (_zrange(second), _zrange(screw), _zrange(nut), _zrange(washer)),
    )
    hardware.remove(second)
    doc.recompute()
    hardware.update(washer, options={})
    doc.recompute()
    _out(
        "a change of the washer leaves both where they are",
        _zrange(washer) == w and _zrange(screw) == after,
        (_zrange(washer), _zrange(screw)),
    )
    hardware.update(washer, options={"stack": "tip"})
    doc.recompute()
    _out(
        "the washer moved to the end: the screw goes back in",
        _zrange(screw) == before and _zrange(washer)[1] < -5.0,
        (_zrange(screw), _zrange(washer)),
    )
    hardware.update(washer, options={"stack": "head"})
    doc.recompute()
    hardware.remove(washer)
    doc.recompute()
    _out("the washer deleted: the screw goes back in", _zrange(screw) == before, _zrange(screw))
    App.closeDocument(doc.Name)


def _gone(doc, washer, how):
    """Take the washer away one way: as the timeline's Delete, the browser's Delete of its
    component, Remove, the AI's delete_step, FreeCAD's own delete of its objects (Cut / a
    script), or the undo of its insert."""
    from fission180 import hardware, timeline_ops

    part = hardware.component_of(washer)
    if how == "timeline Delete":
        timeline_ops.delete(doc, [washer.Name])
    elif how == "browser Delete":
        timeline_ops.delete(doc, [part.Name])
    elif how == "Remove":
        hardware.remove(washer)  # (its own undo step)
    elif how == "the AI's delete_step":
        answer = _ai("delete_step", {"steps": [washer.Name]})
        if answer["is_error"]:
            raise AssertionError(answer["text"])
    elif how == "FreeCAD's own delete (Cut)":
        body = hardware.body_of(washer)
        doc.openTransaction("Cut")
        for name in (washer.Name, body.Name, part.Name):
            if doc.getObject(name) is not None:
                doc.removeObject(name)
        doc.commitTransaction()
    elif how == "undo of its insert":
        doc.undo()
    doc.recompute()


def check_washer_gone_any_way_puts_the_screw_back():
    """However the washer under the head goes, the screw goes back in, in the same undo
    step: one undo brings both back, redo takes both away again."""
    for how in (
        "timeline Delete",
        "browser Delete",
        "Remove",
        "the AI's delete_step",
        "FreeCAD's own delete (Cut)",
        "undo of its insert",
    ):
        doc, _top, _tb, _bottom, screw = _design("HwGone")
        doc.UndoMode = 1
        before = _zrange(screw)
        doc.openTransaction("Hardware")
        washer, _ = _onto(doc, screw, "iso7089", stack="head")
        doc.commitTransaction()
        doc.recompute()
        out = _zrange(screw)
        name = washer.Name
        _gone(doc, washer, how)
        back = _zrange(screw)
        doc.undo() if how != "undo of its insert" else doc.redo()
        doc.recompute()
        again = _zrange(screw)
        there = doc.getObject(name) is not None
        doc.redo() if how != "undo of its insert" else doc.undo()
        doc.recompute()
        last = _zrange(screw)
        _out(
            "%s: the screw goes back in; undo (redo) both back, redo (undo) both away" % how,
            out[1] == round(before[1] + 0.5, 4)
            and back == before
            and again == out
            and there
            and last == before
            and doc.getObject(name) is None,
            (before, out, back, again, there, last),
        )
        App.closeDocument(doc.Name)


def check_washer_under_every_head_of_an_insert():
    from fission180 import hardware, hardware_place, instances

    doc, top, top_base, _bottom, _screw = _design("HwHead2")
    for step in hardware.steps(doc):
        hardware.remove(step)
    doc.recompute()
    pick = (top_base, _rim(top_base, 10, 5), V(10, 10, 5))
    place = hardware.spot(*pick)
    more = [(top_base, sub, c) for sub, c in hardware_place.similar(top_base, place)]
    options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, place)
    screw = hardware.make(doc, pick, options, more=more)
    doc.recompute()
    hardware.join(screw)
    doc.recompute()
    washer, _ = _onto(doc, screw, "iso7089", stack="head", similar=True)
    copies = [hardware.component_of(washer)] + list(
        instances.instances_of(hardware.component_of(washer))
    )
    boxes = sorted(
        (round(_box(c).ZMin, 4), round(_box(c).ZMax, 4)) for c in copies if c is not None
    )
    screws = [hardware.component_of(screw)] + list(
        instances.instances_of(hardware.component_of(screw))
    )
    lifted = sorted(round(_box(c).ZMax, 4) for c in screws)
    _out(
        "a washer under each of the three heads, every screw moved out",
        len(copies) == 3 and lifted == [8.5, 8.5, 8.5] and all(b == (5.0, 5.5) for b in boxes),
        (boxes, lifted),
    )
    App.closeDocument(doc.Name)


def check_no_washer_under_a_countersunk_head():
    from fission180 import hardware, hardware_core as core

    doc, _top, top_base, _bottom, _screw = _design("HwHead3")
    flat = hardware.make(
        doc,
        (top_base, "Face1", None),
        {"standard": "iso10642", "size": "3", "length": 12, "make_hole": False},
    )
    doc.recompute()
    place = hardware.spot(flat, "Face1", None, stack="head")
    try:
        hardware.fit_to_place({"standard": "iso7089"}, place)
        refused = ""
    except core.HardwareError as exc:
        refused = str(exc)
    _out(
        "a washer under a countersunk head is refused with the reason",
        "countersunk" in refused,
        refused,
    )
    App.closeDocument(doc.Name)


# -- the preview on a big part ---------------------------------------------------------------------
def check_preview_reads_a_hole_wall_once():
    """The see-through part under the pointer on a hole's wall: on a plate with 400 holes
    reading the hole took tens of milliseconds and was done again on every move of the
    pointer (30 ms apart); now both openings are read once per wall."""
    import time

    import Part

    from fission180 import hardware_place, hardware_preview

    doc = App.newDocument("HwPreview")
    body = doc.addObject("PartDesign::Body", "Plate")
    holes = [
        Part.makeCylinder(1.7, 6, V(5 + 10 * i, 5 + 10 * j, 0))
        for i in range(20)
        for j in range(20)
    ]
    plate = Part.makeBox(200, 200, 6).cut(Part.makeCompound(holes))
    source = doc.addObject("Part::Feature", "PlateShape")
    source.Shape = plate
    base = body.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    doc.recompute()
    wall = None
    for i, face in enumerate(base.Shape.Faces):
        if face.Surface.TypeId == "Part::GeomCylinder":
            centre = face.Surface.Center
            if abs(centre.x - 105) < 1e-6 and abs(centre.y - 105) < 1e-6:
                wall = "Face%d" % (i + 1)

    class Panel:
        options = {"standard": "iso4762", "size": "3", "length": 10}

        @staticmethod
        def _own_parts():
            return []

    preview = hardware_preview.PointerPreview.__new__(hardware_preview.PointerPreview)
    preview.panel = Panel()
    preview.places = {}
    calls = [0]
    real = hardware_place._hole_place

    def counted(*args, **kwargs):
        calls[0] += 1
        return real(*args, **kwargs)

    hardware_place._hole_place = counted
    try:
        start = time.perf_counter()
        first = preview._place(base, wall, V(106.7, 105, 5.5))
        first_s = time.perf_counter() - start
        reads = calls[0]
        start = time.perf_counter()
        places = []
        for k in range(30):  # the pointer down the wall, past the middle
            places.append(preview._place(base, wall, V(106.7, 105, 5.8 - 0.18 * k)))
        moves_s = time.perf_counter() - start
    finally:
        hardware_place._hole_place = real
    print(
        "hwstack note: 400-hole plate, first read %.1f ms (%d hole reads), 30 moves %.1f ms"
        % (first_s * 1000, reads, moves_s * 1000),
        flush=True,
    )
    _out(
        "30 moves on one hole's wall read the hole no more (both openings read once)",
        calls[0] == reads <= 3,
        (reads, calls[0]),
    )
    tops = [p for p in places[:10]]
    bottoms = [p for p in places[-10:]]
    _out(
        "the place is the opening nearer the pointer: the top, then the bottom",
        all(abs(p["center"].z - 6) < 1e-6 for p in tops)
        and all(abs(p["center"].z) < 1e-6 for p in bottoms)
        and abs(first["center"].z - 6) < 1e-6,
        [round(p["center"].z, 3) for p in places],
    )
    App.closeDocument(doc.Name)


# -- the AI's insert_hardware and duplicate_with_joints --------------------------------------------
def _ai(tool, args):
    from fission180.ai import headless

    answer = headless.call(tool, args)
    return answer


def check_ai_puts_nut_and_washer_onto_a_screw():
    from fission180 import hardware

    doc, _top, _tb, _bottom, screw = _design("HwAi1")
    label = hardware.component_of(screw).Label
    washer = _ai("insert_hardware", {"onto": label, "standard": "iso7089", "stack": "head"})
    nut = _ai("insert_hardware", {"onto": label, "standard": "iso4032", "size": "8"})
    kinds = {}
    for step in hardware.steps(doc):
        kinds[hardware.load_meta(step)["options"]["kind"]] = step
    ok = not washer["is_error"] and not nut["is_error"] and "washer" in kinds and "nut" in kinds
    _out("insert_hardware onto: a washer and a nut", ok, (washer["text"][:300], nut["text"][:300]))
    if ok:
        _out(
            "the AI's washer under the head, its nut past the plates, in the screw's size",
            _zrange(kinds["washer"]) == (5.0, 5.5, 10.0, 10.0)
            and _zrange(kinds["nut"])[:2] == (-5.4, -3.0)
            and hardware.load_meta(kinds["nut"])["options"]["size"] == "3"
            and hardware.joints_of(kinds["nut"]),
            (_zrange(kinds["washer"]), _zrange(kinds["nut"])),
        )
    bad = _ai("insert_hardware", {"onto": "Top", "standard": "iso4032"})
    _out(
        "onto something that is no screw: refused with the reason",
        bad["is_error"] and "screw" in bad["text"],
        bad["text"][:300],
    )
    App.closeDocument(doc.Name)


def check_ai_puts_a_part_on_a_sketch_point():
    from fission180 import hardware, joints

    doc, top, _tb, _bottom, _screw = _design("HwAi2")
    _sketch(doc, top, 40, 12, 5)
    answer = _ai(
        "insert_hardware",
        {"sketch": "Sketch", "point": [40, 12], "standard": "iso4762", "size": "3", "length": 10},
    )
    steps = [s for s in hardware.steps(doc) if hardware.pick_of(s)[0].Name == "Sketch"]
    ok = not answer["is_error"] and len(steps) == 1
    _out("insert_hardware on a sketch point", ok, answer["text"][:300])
    if ok:
        part = hardware.component_of(steps[0])
        made = hardware.joints_of(steps[0])
        record = joints._json(made[0], joints.PROPS["snap2"]) if made else {}
        _out(
            "on the point, its hole made, jointed to the point",
            (part.getGlobalPlacement().Base - V(40, 12, 5)).Length < 1e-6
            and hardware.hole_of(steps[0]) is not None
            and record.get("kind") == "vertex",
            (part.getGlobalPlacement(), record),
        )
    App.closeDocument(doc.Name)


def check_ai_duplicates_a_hardware_screw():
    from fission180 import hardware, instances

    doc, _top, _tb, _bottom, screw = _design("HwAi3")
    part = hardware.component_of(screw)
    edge = {
        "type": "circle",
        "at": [
            {"axis": "x", "value": 30},
            {"axis": "y", "value": 10},
            {"axis": "z", "value": "max"},
        ],
        "count": 1,
    }
    answer = _ai(
        "duplicate_with_joints",
        {"components": [part.Label], "at": [{"component": "Top", "edge": edge, "snap": "circle"}]},
    )
    copies = instances.instances_of(part)
    box = _box(copies[0]) if copies else None
    _out(
        "duplicate_with_joints copies a Hardware screw into the next hole",
        not answer["is_error"]
        and len(copies) == 1
        and box is not None
        and abs(box.Center.x - 30) < 1e-6
        and abs(box.ZMax - _box(part).ZMax) < 1e-6,
        (answer["text"][:300], box),
    )
    App.closeDocument(doc.Name)


# -- a sketch point -------------------------------------------------------------------------------
def _sketch(doc, body, x, y, z):
    import Part
    import Sketcher

    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]  # XY
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    sketch.addGeometry(Part.Point(V(x, y, 0)))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 1, float(x)))
    sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 1, float(y)))
    doc.recompute()
    return sketch


def check_part_on_a_sketch_point():
    from fission180 import hardware, joints

    doc, top, _tb, _bottom, _screw = _design("HwSketch1")
    sketch = _sketch(doc, top, 40, 12, 5)
    place = hardware.spot(sketch, "Vertex1", None)
    _out(
        "a sketch point: on the point, along the sketch's normal, on the face",
        (V(place["center"]) - V(40, 12, 5)).Length < 1e-6
        and (V(place["normal"]) - V(0, 0, 1)).Length < 1e-9
        and place["face_point"] is not None,
        (place["center"], place["normal"], place["face_point"]),
    )
    step = hardware.make(
        doc, (sketch, "Vertex1", V(40, 12, 5)), {"standard": "iso4762", "size": "3", "length": 10}
    )
    doc.recompute()
    made = hardware.join(step)
    doc.recompute()
    part = hardware.component_of(step)
    _out(
        "the screw stands on the point with its hole made there",
        (part.getGlobalPlacement().Base - V(40, 12, 5)).Length < 1e-6
        and hardware.hole_of(step) is not None,
        part.getGlobalPlacement(),
    )
    record = joints._json(made[0], joints.PROPS["snap2"]) if made else {}
    _out(
        "its joint is on the sketch point",
        bool(made)
        and record.get("kind") == "vertex"
        and made[0].Reference2[1][0].endswith("Sketch.Vertex1"),
        (record, made and made[0].Reference2[1]),
    )
    joints.ground(top)
    sketch.setDatum(0, App.Units.Quantity("44 mm"))
    sketch.setDatum(1, App.Units.Quantity("14 mm"))
    doc.recompute()
    joints.solve(doc)
    doc.recompute()
    _out(
        "the point moves: the screw goes with it",
        (part.getGlobalPlacement().Base - V(44, 14, 5)).Length < 1e-6,
        part.getGlobalPlacement(),
    )
    App.closeDocument(doc.Name)


def check_sketch_point_off_the_part():
    from fission180 import hardware

    doc, top, _tb, _bottom, _screw = _design("HwSketch2")
    sketch = _sketch(doc, top, 40, 12, 20)  # 15 mm above the top plate
    place = hardware.spot(sketch, "Vertex1", None)
    _out("a point off the part's faces: no face to drill", place["face_point"] is None, place)
    step = hardware.make(
        doc,
        (sketch, "Vertex1", V(40, 12, 20)),
        {"standard": "iso4032", "size": "3", "make_hole": False, "flip": True},
    )
    doc.recompute()
    z0, z1, x, y = _zrange(step)
    _out(
        "a nut on it, flipped: under the point",
        (x, y) == (40.0, 12.0) and abs(z1 - 20.0) < 1e-6 and abs(z0 - 17.6) < 1e-6,
        (z0, z1, x, y),
    )
    App.closeDocument(doc.Name)


# -- saved and opened again -----------------------------------------------------------------------
def check_saved_and_opened_again():
    from fission180 import duplicate_joints as dj, hardware, joints

    doc, top, _tb, _bottom, screw = _design("HwSave")
    nut, _ = _onto(doc, screw, "iso4032")
    part = hardware.component_of(screw)
    joint, side = dj.default_joint([part, hardware.component_of(nut)])
    pick, snap = _hole_snap(top, 30, 5)
    dj.duplicate(doc, [part, hardware.component_of(nut)], joint, side, pick, snap)
    doc.recompute()
    before = sorted((j.Label, round(joints.jcs_global(j, 0).Base.z, 6)) for j in joints.joints(doc))
    nut_z = _zrange(nut)
    path = os.path.join(tempfile.mkdtemp(prefix="hwstack-"), "stack.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    after = sorted((j.Label, round(joints.jcs_global(j, 0).Base.z, 6)) for j in joints.joints(doc))
    again = hardware.steps(doc)
    nut2 = [s for s in again if hardware.load_meta(s)["options"]["kind"] == "nut"]
    _out(
        "after save and open: the joints and the nut as they were",
        before == after and nut2 and _zrange(nut2[0]) == nut_z,
        (before, after),
    )
    screw2 = [s for s in again if hardware.load_meta(s)["options"]["kind"] == "screw"][0]
    part2 = hardware.component_of(screw2)
    found = [
        (j, k)
        for j, k in dj.open_joints([part2])
        if "Top" in (joints.part1(j).Label, joints.part2(j).Label)
    ]
    joint2, side2 = found[0] if found else (None, 0)
    _out(
        "the screw can still be duplicated",
        joint2 is not None and dj.check([part2], joint2, side2) == "",
        joint2 and dj.check([part2], joint2, side2),
    )
    App.closeDocument(doc.Name)


def main():
    checks = [v for k, v in sorted(globals().items()) if k.startswith("check_") and callable(v)]
    for check in checks:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("hwstack done %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
