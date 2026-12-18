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


def _onto(doc, screw, standard):
    """A nut or a washer put onto the screw as a click on it does (the dialog's rules)."""
    from fission180 import hardware

    place = hardware.spot(screw, "Face1", None)
    options = hardware.fit_to_place({"standard": standard, "size": "8"}, place)
    part = hardware.make(doc, (screw, "Face1", V(place["center"])), options)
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
