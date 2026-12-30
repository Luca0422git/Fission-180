# SPDX-License-Identifier: LGPL-2.1-or-later
"""Assemblies used carelessly, in real FreeCAD without a window (fission180/joints.py): the
bug hunt of 2026-12-21. Each case is a small assembly of 10 mm boxes, each its own part.

    freecadcmd -c "from Fission180Tests.headless import assembly_hunt_check as c; c.main()"

Prints "assembly hunt OK|BAD <check> <detail>" and "assembly hunt done <count>".
Fission180Tests/unit/test_assembly_hunt_freecad.py runs it."""

import traceback

import FreeCAD as App

V = App.Vector
COUNT = [0]
WARNINGS = []


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("assembly hunt %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)


def boxes(count, gap=30.0):
    """A design of `count` boxes in a row, with Undo on."""
    doc = App.newDocument("AssemblyHunt")
    doc.UndoMode = 1
    doc.openTransaction("boxes")
    out = []
    for i in range(count):
        box = doc.addObject("Part::Box", "Box")
        box.Label = "Part %s" % "ABCDEFGH"[i]
        box.Placement.Base = V(gap * i, 0, 0)
        out.append(box)
    doc.recompute()
    doc.commitTransaction()
    return doc, out


class step:
    """One undo step."""

    def __init__(self, doc, name):
        self.doc, self.name = doc, name

    def __enter__(self):
        self.doc.openTransaction(self.name)

    def __exit__(self, *exc):
        from fission180 import transactions

        self.doc.recompute()
        transactions.close(self.doc)  # (no name left pending: what comes after is no step)


def pick(part, element="Face6", kind=None):
    from fission180 import joints

    p = joints.Pick(part, part, element)
    snaps = joints.snap_candidates(p)
    if kind:
        snaps = [s for s in snaps if s["kind"] == kind]
    return p, snaps[0]


def joined(doc, kind, a, b, first="Face5", second="Face6", **more):
    """A Joint as the dialog makes it: a's face onto b's."""
    from fission180 import joints

    joint = joints.create_joint(doc, kind, *pick(a, first), *pick(b, second), **more)
    joints.align(joint, first=True)
    return joint


def member_locks(group):
    """The pairs of labels a rigid group's hidden locks tie together."""
    from fission180 import joints

    return sorted(
        tuple(sorted((joints.part1(h).Label, joints.part2(h).Label)))
        for h in joints.helpers_of(group)
    )


# -- rigid groups and contact sets -----------------------------------------------------------------
def group_first_member_deleted():
    from fission180 import joints

    doc, (a, b, c) = boxes(3)
    with step(doc, "group"):
        group = joints.create_rigid_group(doc, [a, b, c])
    with step(doc, "delete"):
        doc.removeObject(a.Name)
    check(
        "group: its first member deleted, the others stay locked",
        member_locks(group) == [("Part B", "Part C")],
        member_locks(group),
    )
    plan = joints.drag_plan(b)
    check(
        "group: ...and are dragged together",
        sorted(p.Label for p in plan.get("movers", ())) == ["Part B", "Part C"],
        plan,
    )
    doc.undo()
    group = joints.rigid_groups(doc)[0]
    check(
        "group: Undo brings the member and its locks back",
        member_locks(group) == [("Part A", "Part B"), ("Part A", "Part C")]
        and len(group.Members) == 3,
        (member_locks(group), [m.Label for m in group.Members]),
    )
    doc.redo()
    group = joints.rigid_groups(doc)[0]
    check(
        "group: Redo takes it out again",
        member_locks(group) == [("Part B", "Part C")] and len(group.Members) == 2,
        (member_locks(group), [m.Label for m in group.Members]),
    )


def group_looked_at():
    """The dialog of a group builds its hidden locks as it opens: the ones that are right stay, or a mere look at a
    group would change the design."""
    from fission180 import joints

    doc, (a, b, c, d) = boxes(4)
    group = joints.create_rigid_group(doc, [a, b, c])
    doc.recompute()

    def locks():
        return [h.ID for h in joints.helpers_of(group)]  # (a new one may take the name)

    def again():
        before = locks()
        joints.rebuild_rigid_group(group)
        return before, locks()

    before, after = again()
    check("group: nothing changed: the same locks", len(before) == 2 and before == after, (before, after))
    doc.removeObject(joints.helpers_of(group)[1].Name)
    before, after = again()
    check("group: a lock is missing: all made anew", len(after) == 2 and before[0] not in after, (before, after))
    group.Members = [a, b, d]
    before, after = again()
    check("group: another member: all made anew", len(after) == 2 and not set(before) & set(after), (before, after))
    held = member_locks(group)
    check("group: and they hold it", held == [("Part A", "Part B"), ("Part A", "Part D")], held)
    lock = joints.helpers_of(group)[0]
    elsewhere = joints.as_built_record(App.Placement(App.Vector(0, 0, 9), App.Rotation()), lock.Reference1)
    joints._set_json(lock, joints.PROPS["snap1"], elsewhere)
    before, after = again()
    check("group: a lock that holds elsewhere: all made anew", not set(before) & set(after), (before, after))
    group.Suppressed = True
    before, after = again()
    off = [h.Suppressed for h in joints.helpers_of(group)]
    check("group: switched off: its locks as well", all(off), (before, after))


class _Computed:
    """Names of what is computed in the block, in order."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_exc):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def joints_computed_in_their_turn():
    """A body whose faces are numbered anew (a corner cut off, or a whole side) under two joints: FreeCAD renames the
    faces in the joints while it computes the body, and each joint was computed then, and once more in its turn."""
    from fission180 import components, joints

    doc = App.newDocument("AssemblyHunt")
    doc.UndoMode = 1
    parts, bodies = [], []
    for name in ("Plate", "Arm", "Knob"):
        parts.append(components.new_component(doc, name))
        bodies.append(components.new_body_in(doc, parts[-1], name + "Body"))
        box = bodies[-1].newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = 30, 20, 5
        parts[-1].Placement.Base = App.Vector(0, 0, 10 * len(parts))
        doc.recompute()
    corner = bodies[0].newObject("PartDesign::SubtractiveBox", "Corner")
    corner.Length, corner.Width, corner.Height = 5, 5, 20
    doc.recompute()
    joints.ground(parts[0])

    def far_side():
        """The plate's face at its far end, by the name it has now."""
        faces = bodies[0].Shape.Faces
        return "Face%d" % next(i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.x - 30) < 1e-6)

    made = []
    for part, body in zip(parts[1:], bodies[1:]):
        sides = [joints.Pick(part, body, "Face6"), joints.Pick(parts[0], bodies[0], far_side())]
        picks = [x for side in sides for x in (side, joints.snap_candidates(side)[0])]
        made.append(joints.create_joint(doc, "revolute", *picks))
    doc.recompute()

    def named():
        return [joints.element_name(j.Reference2[1][0]) for j in made]

    def places():
        return [(at.Base, at.Rotation.Q) for j in made for at in (j.Placement1, j.Placement2)]

    def once(what, compute):
        """The change is computed: each joint has the face's new name, was computed once, and as it is now."""
        before = named()
        with _Computed() as computed:
            compute()
        times = [computed.names.count(j.Name) for j in made]
        check("joints: %s: the face has another name in them" % what, named() != before, before)
        check("joints: %s: each is computed once" % what, times == [1, 1], times)
        now = places()
        for joint in made:
            joint.recompute()
            joint.purgeTouched()
        check("joints: %s: computed again, they are the same" % what, places() == now, (now, places()))

    corner.Length = 30
    once("a side cut off", doc.recompute)
    corner.Length = 5
    once("a corner cut off", doc.recompute)
    at = made[0].Placement2.Base
    check("joints: they stand on the far side", named() == [far_side()] * 2 and abs(at.x - 30) < 1e-6, (named(), at))
    corner.Length = 30
    once("only the plate computed", lambda: doc.recompute([bodies[0]]))


def cancel_gives_the_whole_reference():
    """A dialog puts the marker at its step and Cancel takes that back: a joint on the body holds what it held before,
    the longer name included by which FreeCAD finds the element when the body changes."""
    from fission180 import components, joints, preview, still_saved, taskui

    doc = App.newDocument("AssemblyHunt")
    doc.UndoMode = 1
    parts, bodies = [], []
    for name in ("Plate", "Arm"):
        parts.append(components.new_component(doc, name))
        bodies.append(components.new_body_in(doc, parts[-1], name + "Body"))
        box = bodies[-1].newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = 30, 20, 5
        doc.recompute()
    first = bodies[0].Tip
    corner = bodies[0].newObject("PartDesign::SubtractiveBox", "Corner")
    corner.Length, corner.Width, corner.Height = 5, 5, 20
    corner.Placement.Base = App.Vector(27, 17, 0)  # (far from the corner the joint names, Vertex1 with it and without)
    doc.recompute()
    joints.ground(parts[0])
    side = joints.Pick(parts[0], bodies[0], "Face6")
    arm = joints.Pick(parts[1], bodies[1], "Face6")
    picks = [x for one in (arm, side) for x in (one, joints.snap_candidates(one)[0])]
    joint = joints.create_joint(doc, "rigid", *picks)
    doc.recompute()
    built = joints.create_as_built_joint(doc, "rigid", parts[1], parts[0])
    doc.recompute()
    both = (joint, built)

    def held():
        return [still_saved.content(j, prop) for j in both for prop in ("Reference1", "Reference2")]

    def finds():
        """Each reference's longer name is one of the body's."""
        return [
            obj.getSubObject(subs[0]) is not None and all("?" not in sub for sub in subs)
            for obj, subs in (getattr(j, prop) for j in both for prop in ("Reference1", "Reference2"))
        ]

    before, tip = held(), bodies[0].Tip
    for end in (preview.end_transaction, taskui._end_transaction):  # (the two that end the step of a dialog)
        doc.openTransaction("Edit")
        bodies[0].Tip = first
        bodies[0].recompute()
        check("cancel: the joints name their elements by the body at the marker", held() != before, before)
        end(doc, abort=True)
        check("cancel: the body has its last step again", bodies[0].Tip is tip)
        check("cancel: each joint holds what it held before", held() == before, (end.__module__, before, held()))
    corner.Length = 6
    doc.recompute()
    check("cancel: and finds its elements when the body changes", all(finds()), [j.Reference2 for j in both])


def listed_twice():
    from fission180 import joints

    doc, (a, b) = boxes(2)
    group = joints.create_rigid_group(doc, [a, b, a, b])
    check(
        "group: a component listed twice counts once",
        [m.Label for m in group.Members] == ["Part A", "Part B"]
        and member_locks(group) == [("Part A", "Part B")],
        ([m.Label for m in group.Members], member_locks(group)),
    )
    contact = joints.create_contact_set(doc, [a, b, a])
    check(
        "contact set: a component listed twice counts once",
        [m.Label for m in contact.Members] == ["Part A", "Part B"],
        [m.Label for m in contact.Members],
    )
    for name, make in (
        ("group", joints.create_rigid_group),
        ("contact set", joints.create_contact_set),
    ):
        try:
            made = make(doc, [a, a])
        except joints.JointError:
            made = None
        check("%s: one component twice is refused" % name, made is None)


# -- motion links and studies ----------------------------------------------------------------------
def study_after_a_new_type():
    """A studied Revolute made a Slider: its 60 degrees do not become 60 mm."""
    from fission180 import joints

    doc, (a, b) = boxes(2)
    joint = joined(doc, "revolute", b, a)
    study = joints.create_motion_study(
        doc, {"joints": [joint.Name], "keys": {joint.Name: [[0, 0], [100, 60]]}}
    )
    joints.set_type(joint, "slider")
    joints.align(joint)
    joints.study_pose(doc, joints.study_data(study), 100)
    check(
        "study: a joint of a new type is not moved by its old angles",
        abs(joints.value(joint)[1]) < 1e-6,
        joints.value(joint),
    )
    joints.set_type(joint, "revolute")
    joints.align(joint)
    joints.study_pose(doc, joints.study_data(study), 100)
    check(
        "study: ...back to the old type they count again",
        abs(joints.value(joint)[0] - 60) < 1e-3,
        joints.value(joint),
    )


def linked_part_deleted():
    from fission180 import joints

    doc, (a, b, c) = boxes(3)
    with step(doc, "joints"):
        j1 = joined(doc, "revolute", b, a)
        j2 = joined(doc, "revolute", c, a, second="Face2")
        joints.create_motion_link(doc, j1, j2, 360, 180)
    del WARNINGS[:]
    with step(doc, "delete"):
        doc.removeObject(b.Name)
    check("link: a jointed part deleted says nothing wrong", not WARNINGS, WARNINGS)
    check(
        "link: ...and takes its joint and the link along",
        len(joints.joints(doc)) == 1 and not joints.motion_links(doc),
        [o.Label for o in joints.joints(doc) + joints.motion_links(doc)],
    )
    doc.undo()
    check(
        "link: Undo brings all three back",
        len(joints.joints(doc)) == 2 and len(joints.motion_links(doc)) == 1,
    )


def study_forgets_deleted_joint():
    from fission180 import joints

    for how in ("joint", "part"):
        doc, (a, b, c) = boxes(3)
        with step(doc, "joints"):
            j1 = joined(doc, "revolute", b, a)
            j2 = joined(doc, "revolute", c, a, second="Face2")
            study = joints.create_motion_study(
                doc,
                {
                    "joints": [j1.Name, j2.Name],
                    "keys": {j1.Name: [[0, 0], [100, 60]], j2.Name: [[0, 0], [100, 30]]},
                },
            )
        old, kept = j1.Name, j2.Name
        with step(doc, "delete"):
            doc.removeObject(old if how == "joint" else b.Name)
        data = joints.study_data(study)
        check(
            "study: a deleted joint (%s deleted) leaves it" % how,
            data["joints"] == [kept] and list(data["keys"]) == [kept],
            data,
        )
        doc.undo()
        data = joints.study_data(study)
        check(
            "study: ...Undo puts it back with its keys (%s)" % how,
            data["joints"] == [old, kept] and data["keys"].get(old) == [[0, 0], [100, 60]],
            data,
        )
        doc.redo()
        if how == "joint":
            with step(doc, "slider"):
                j3 = joined(doc, "slider", b, a)
            before = App.Placement(b.Placement)
            joints.study_pose(doc, joints.study_data(study), 100)
            check(
                "study: a new joint with the old one's name is not driven by it",
                j3.Name != old or b.Placement.isSame(before, 1e-9),
                (j3.Name, before.Base, b.Placement.Base),
            )


def loose_solids_land_right():
    """A loose solid's shape stands where the solid is: its joint origin must follow it (the
    snaps kept for the shape were those of the place it was first looked at)."""
    from fission180 import joints

    for face, target in (
        ("Face1", V(0, 5, 5)),
        ("Face2", V(10, 5, 5)),
        ("Face3", V(5, 0, 5)),
        ("Face4", V(5, 10, 5)),
        ("Face5", V(5, 5, 0)),
        ("Face6", V(5, 5, 10)),
    ):
        bad = []
        for kind in ("rigid", "revolute", "slider", "cylindrical", "pinslot", "planar", "ball"):
            doc, (a, b, c) = boxes(3)
            joined(doc, "revolute", b, a)
            joint = joints.create_joint(doc, kind, *pick(c, "Face5"), *pick(a, face))
            code = joints.align(joint, first=True)
            at = c.Placement.multVec(V(5, 5, 0))  # its bottom's centre
            if code != 0 or (at - target).Length > 1e-4:
                bad.append((kind, code, tuple(at)))
        check("solids: jointed on %s, on the spot" % face, not bad, bad)


def component(doc, label, at, parent=None):
    """A component with a body: a 10 mm box."""
    from fission180 import components

    part = components.new_component(doc, label, parent)
    body = components.new_body_in(doc, part)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    part.Placement.Base = V(*at)
    doc.recompute()
    return part, body


def body_pick(part, body, top):
    from fission180 import joints

    shape = joints.geometry(body)[0]
    height = {"Face%d" % i: f.CenterOfMass.z for i, f in enumerate(shape.Faces, 1)}
    face = (max if top else min)(height, key=height.get)
    p = joints.Pick(part, body, face)
    return p, joints.snap_candidates(p)[0]


def group_body_deleted():
    """The body the locks were tied to is deleted, its component stays: the others stay locked."""
    from fission180 import joints

    doc = App.newDocument("AssemblyHunt")
    doc.UndoMode = 1
    made = [component(doc, n, (30 * i, 0, 0)) for i, n in enumerate("XYZ")]
    with step(doc, "group"):
        group = joints.create_rigid_group(doc, [m[0] for m in made])
    with step(doc, "delete"):
        doc.removeObject(made[0][1].Name)
    check(
        "group: its first member's only body deleted, the others stay locked",
        member_locks(group) == [("Y", "Z")],
        member_locks(group),
    )
    doc.undo()
    check(
        "group: ...Undo locks all three again",
        member_locks(joints.rigid_groups(doc)[0]) == [("X", "Y"), ("X", "Z")],
        member_locks(joints.rigid_groups(doc)[0]),
    )


def new_part_takes_a_name():
    """A new part can get a deleted one's name: it has not moved, and Revert leaves it."""
    from fission180 import joints

    for captured in (False, True):
        doc, (a, b) = boxes(2)
        with step(doc, "joint"):
            joint = joined(doc, "revolute", b, a)
            joints.drive(joint, angle=720)
            joints.save_baseline(doc)
        if captured:
            with step(doc, "capture"):
                joints.capture_position(doc)
        name, old = b.Name, joint.Name
        with step(doc, "delete"):
            doc.removeObject(name)
        with step(doc, "new"):
            new = doc.addObject("Part::Box", "Box")
            new.Placement.Base = V(200, 0, 0)
        how = "captured" if captured else "baseline"
        check("names: the new part has the old one's name (%s)" % how, new.Name == name, new.Name)
        check("names: ...it did not move", not joints.positions_dirty(doc))
        with step(doc, "revert"):
            joints.revert_position(doc)
        check("names: ...Revert leaves it", new.Placement.Base == V(200, 0, 0), new.Placement)
        with step(doc, "joint"):
            again = joined(doc, "revolute", new, a)
            joints.revert_position(doc)
        check(
            "names: a new joint does not count the old one's turns (%s)" % how,
            again.Name == old and abs(joints.value(again)[0]) < 181,
            (again.Name, joints.value(again)),
        )
        while doc.UndoCount and getattr(doc.getObject(name), "Label", "") != "Part B":
            doc.undo()  # (back to before the delete; an empty step is no step)
        check(
            "names: Undo of the delete knows the old place again (%s)" % how,
            name in joints.last_positions(doc),
            list(joints.last_positions(doc)),
        )


def pin_slot_after_redo():
    from fission180 import joints

    doc, (a, b) = boxes(2)
    with step(doc, "joint"):
        joined(doc, "pinslot", b, a, second="Face2")
    doc.undo()
    doc.redo()
    joint = joints.joints(doc)[0]
    joints.drive(joint, angle=50)
    got = joints.drive(joint, slide=-7)
    check(
        "pin-slot: after Undo and Redo it still slides the whole way",
        abs(got[0] - 50) < 1e-3 and abs(got[1] + 7) < 1e-3,
        got,
    )


def component_on_its_own_part():
    """A component's own body jointed with a component inside it: the inner one moves,
    whichever was picked first."""
    from fission180 import joints

    for first in ("inner", "outer"):
        doc = App.newDocument("AssemblyHunt")
        doc.UndoMode = 1
        x, bx = component(doc, "X", (0, 0, 0))
        y, by = component(doc, "Y", (30, 0, 0), parent=x)
        inner, outer = body_pick(y, by, False), body_pick(x, bx, True)
        picks = inner + outer if first == "inner" else outer + inner
        joint = joints.create_joint(doc, "revolute", *picks)
        code = joints.align(joint, first=True)
        check(
            "nested: %s picked first: the inner one moved, the outer one stayed" % first,
            code == 0
            and x.Placement.Base.Length < 1e-6
            and (joints.global_placement(y).Base - V(0, 0, 10)).Length < 1e-6,
            (code, x.Placement, y.Placement),
        )
        got = joints.drive(joint, angle=90)
        check(
            "nested: ...it turns (%s first)" % first,
            abs(got[0] - 90) < 1e-3 and x.Placement.isIdentity(),
            (got, x.Placement),
        )
        plan = joints.drag_plan(y)
        check(
            "nested: ...and dragging the inner one turns the joint (%s first)" % first,
            plan["kind"] == "joint" and [p.Label for p in plan["movers"]] == ["Y"],
            plan,
        )


def both_grounded():
    from fission180 import joints

    doc, (a, b) = boxes(2)
    joint = joined(doc, "rigid", b, a)
    joints.ground(a)
    joints.ground(b)
    joints.set_offset(joint, z=5)
    code = joints.align(joint)
    for _ in range(3):
        joints.solve(doc)
    check(
        "grounded: a joint that cannot move either leaves both where they stand",
        code != 0 and a.Placement.isIdentity()
        and b.Placement.isSame(App.Placement(V(0, 0, 10), App.Rotation()), 1e-9),
        (code, a.Placement, b.Placement),
    )
    text = joints.solve_message(code)
    check("grounded: the message says what to do", "both grounded" in text, text)


def rigid_group_that_fights():
    """A rigid group (no joint: it has no two sides) that cannot hold is named, no error."""
    from fission180 import joints

    doc, (a, b) = boxes(2)
    group = joints.create_rigid_group(doc, [a, b])
    joint = joints.create_joint(doc, "rigid", *pick(b, "Face5"), *pick(a, "Face6"))
    text = joints.solve_message(joints.align(joint, first=True))
    check("group: one that cannot hold is named in the message", group.Label in text, text)


def limits_as_parameters():
    """Change Parameters lists the limits a joint has, by name; not the numbers of FreeCAD's joint
    that do nothing (seven rows of 0 for a hinge)."""
    from fission180 import joints, model_names, parameters

    doc, (a, b) = boxes(2)
    joints.ground(a)
    joint = joined(doc, "revolute", b, a)
    joints.solve(doc)
    doc.recompute()

    def rows():
        found = [r for r in parameters.model_parameters(doc) if r["object"] == joint.Name]
        return [(r["name"], r["label"], r["value"]) for r in found]

    check("parameters: a joint without limits has none", rows() == [], rows())
    joints.set_limits(joint, angle={"min": -10.0, "max": 50.0, "rest": None})
    want = [("d1", "Minimum Angle", -10.0), ("d2", "Maximum Angle", 50.0)]
    check("parameters: its two limits", rows() == want, rows())
    model_names.keep_all(doc)
    joints.set_limits(joint, angle={"min": None, "max": 50.0, "rest": None})
    check("parameters: one switched off is gone, the other keeps d2", rows() == want[1:], rows())
    joints.set_limits(joint, angle={"min": -20.0, "max": 50.0, "rest": None})
    want[0] = ("d1", "Minimum Angle", -20.0)
    check("parameters: switched on again it is d1 as before", rows() == want, rows())


def refused_links():
    from fission180 import joints

    doc, (a, b, c) = boxes(3)
    j1 = joined(doc, "revolute", b, a)
    j2 = joined(doc, "revolute", c, a, second="Face2")
    for values in ((0, 10), (float("nan"), 1), (1, float("inf"))):
        try:
            joints.create_motion_link(doc, j1, j2, *values)
            said = ""
        except joints.JointError as exc:
            said = str(exc)
        check(
            "link: %g : %g is refused, nothing is left behind" % values,
            said and not joints.motion_links(doc),
            (said, joints.motion_links(doc)),
        )


def bar(doc, length, name):
    """A loose bar with a hole at 0 and one at `length`."""
    import Part

    obj = doc.addObject("Part::Feature", "Bar")
    obj.Label = name
    obj.Shape = (
        Part.makeBox(length + 10, 10, 2, V(-5, -5, 0))
        .cut(Part.makeCylinder(2, 2))
        .cut(Part.makeCylinder(2, 2, V(length, 0, 0)))
    )
    return obj


def bottom_hole(obj, x):
    from fission180 import joints

    for i, edge in enumerate(joints.geometry(obj)[0].Edges, 1):
        if edge.Curve.TypeId == "Part::GeomCircle":
            if (edge.Curve.Center - V(x, 0, 0)).Length < 1e-6:
                return pick(obj, "Edge%d" % i, "circle")
    raise ValueError("no hole at %g" % x)


def loose_bars_linkage():
    """A four-bar linkage of loose solids: a hinge on a turned solid always read 0 degrees."""
    import math

    from fission180 import joints

    doc = App.newDocument("AssemblyHunt")
    base, crank, rod, rocker = [
        bar(doc, n, t) for n, t in ((60, "Base"), (20, "Crank"), (50, "Rod"), (40, "Rocker"))
    ]
    p = V(20 * math.cos(math.pi / 3), 20 * math.sin(math.pi / 3), 0)
    far = V(60, 0, 0) - p
    along = (50**2 - 40**2 + far.Length**2) / (2 * far.Length)
    unit = far / far.Length
    q = p + unit * along + V(-unit.y, unit.x, 0) * math.sqrt(50**2 - along**2)

    def put(obj, at, to, z):
        turn = math.degrees(math.atan2((to - at).y, (to - at).x))
        obj.Placement = App.Placement(at + V(0, 0, z), App.Rotation(V(0, 0, 1), turn))

    put(crank, V(), p, 2)
    put(rocker, V(60, 0, 0), q, 2)
    put(rod, p, q, 4)
    doc.recompute()
    joints.ground(base)
    made = [
        joints.create_as_built_joint(doc, "revolute", one, other, *bottom_hole(one, x))
        for one, x, other in ((crank, 0, base), (rod, 0, crank), (rocker, 40, rod), (rocker, 0, base))
    ]
    check("linkage: it closes", joints.solve(doc) == 0)
    bad = []
    for angle in range(30, 361, 30):
        got = joints.drive(made[0], angle=angle)[0]
        if abs(got - angle) > 1e-3 or joints.broken_joints(doc):
            bad.append((angle, got))
    check("linkage: the crank turns all the way round", not bad, bad)
    check(
        "linkage: ...and everything is back where it was",
        all(abs((joints.value(j)[0] + 180) % 360 - 180) < 1e-3 for j in made),
        [joints.value(j)[0] for j in made],
    )


# -- bodies moved between components ---------------------------------------------------------------
def body_dragged_in_and_out():
    from fission180 import components, joints

    doc = App.newDocument("AssemblyHunt")
    doc.UndoMode = 1
    (x, bx), (y, by) = component(doc, "X", (0, 0, 0)), component(doc, "Y", (30, 0, 0))
    joint = joints.create_joint(
        doc, "revolute", *(body_pick(y, by, False) + body_pick(x, bx, True))
    )
    joints.align(joint, first=True)
    with step(doc, "in"):
        components.place(by, x)
    check("moved: both bodies in one component: the joint is off", joint.Suppressed)
    with step(doc, "out"):
        components.place(by, y)
    got = joints.drive(joint, angle=40) if not joint.Suppressed else None
    check(
        "moved: the body dragged back: the joint works again",
        got is not None and abs(got[0] - 40) < 1e-3,
        got,
    )


def body_compared_once():
    from fission180 import analysis

    doc = App.newDocument("AssemblyHunt")
    _x, bx = component(doc, "X", (0, 0, 0))
    _y, by = component(doc, "Y", (5, 0, 0))
    made = analysis.make_interference(doc, [bx, by, bx])
    doc.recompute()
    check("interference: a body picked twice is not compared with itself", len(made.Results) == 1,
          made.Results)


# -- inserted designs ------------------------------------------------------------------------------
def inserted_design():
    """(folder, the other design, this design, its base component and body, the linked one)."""
    import os
    import tempfile

    from fission180 import bodies, design_insert

    folder = tempfile.mkdtemp(prefix="assembly_hunt")
    other = App.newDocument("Wheel")
    part, hub = component(other, "Inner", (10, 0, 0))
    hole = hub.newObject("PartDesign::SubtractiveBox", "Hole")  # (a square bore)
    hole.Length = hole.Width = 4
    hole.Height = 10
    hole.Placement.Base = V(2, 3, 0)
    # the hub stands turned in its component, the component turned in its design
    hub.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 0, 0), 90))
    part.Placement.Rotation = App.Rotation(V(0, 0, 1), 30)
    other.recompute()
    other.saveAs(os.path.join(folder, "Wheel.FCStd"))
    doc = App.newDocument("Cart")
    doc.UndoMode = 1
    base, body = component(doc, "Base", (0, 0, 0))
    doc.saveAs(os.path.join(folder, "Cart.FCStd"))
    with step(doc, "insert"):
        comp = design_insert.insert_linked(doc, other)
    assert bodies.has_solid(body)
    return folder, other, doc, base, body, comp


def hole_joint(doc, comp, base, body):
    """The linked component's square bore hinged on the base's top. Returns the joint."""
    from fission180 import components, joints

    linked = components.bodies_in(doc, comp, recursive=True)[0]
    for i in range(1, len(linked.Shape.Faces) + 1):
        p = joints.Pick(comp, linked, "Face%d" % i)
        loops = [s for s in joints.snap_candidates(p) if s["kind"] == "loop"]
        if loops:
            joint = joints.create_joint(doc, "revolute", p, loops[0], *body_pick(base, body, True))
            joints.align(joint, first=True)
            joints.repair_references(doc)  # (what the window does after every rebuild)
            return joint
    raise ValueError("the bore has no snap")


def break_link_keeps_joints():
    import shutil

    from fission180 import bodies, components, design_insert, joints

    folder, _other, doc, base, body, comp = inserted_design()
    with step(doc, "joint"):
        joint = hole_joint(doc, comp, base, body)
        far, _far_body = component(doc, "Far", (100, 0, 0))
        group = joints.create_rigid_group(doc, [comp, far])
        linked = components.bodies_in(doc, comp, recursive=True)[0]
        ref = components.reference_binder(body, linked.Tip, ["Face3"])
    place, frame = App.Placement(comp.Placement), joints.jcs_global(joint, 0)
    ref_at, solid_at = ref.Shape.BoundBox.Center, bodies.global_shape(linked).BoundBox.Center
    with step(doc, "break"):
        design_insert.break_link(comp)
    check(
        "Break Link: the joint and the rigid group stay",
        len(joints.joints(doc)) == 1 and member_locks(group) == [("Far", "Wheel")],
        ([j.Label for j in joints.joints(doc)], member_locks(group)),
    )
    if joints.joints(doc):
        joints.repair_references(doc)
        joints.refresh_placements(joint)
        now = joints.jcs_global(joint, 0)
        check(
            "Break Link: the joint stays in its hole, the part where it is",
            now.isSame(frame, 1e-7) and comp.Placement.isSame(place, 1e-9)
            and not joints.lost_joints(doc) and joints.solve(doc) == 0,
            (now, frame, joints.lost_joints(doc)),
        )
        got = joints.drive(joint, angle=33)
        check("Break Link: ...and it turns", abs(got[0] - 33) < 1e-3, got)
        joints.drive(joint, angle=0)
    doc.recompute()
    new = components.bodies_in(doc, comp, recursive=True)[0]
    check(
        "Break Link: the solid has not moved",
        (bodies.global_shape(new).BoundBox.Center - solid_at).Length < 1e-5,
    )
    check(
        "Break Link: a face projected into another part follows the new body, in its place",
        bodies.body_of(ref.Source[0]) is new
        and (ref.Shape.BoundBox.Center - ref_at).Length < 1e-5,
        (ref.Source, ref.Shape.BoundBox.Center, ref_at),
    )
    while doc.UndoCount and not design_insert.is_linked(comp):
        doc.undo()
    check(
        "Break Link: Undo: linked again, jointed, nothing broken",
        design_insert.is_linked(comp) and len(joints.joints(doc)) == 1 and joints.solve(doc) == 0,
    )
    shutil.rmtree(folder, ignore_errors=True)


def get_latest_brings_and_takes_bodies():
    import shutil

    from fission180 import bodies, components, design_insert, timeline_ops

    folder, other, doc, _base, _body, comp = inserted_design()
    doc.save()

    def labels():
        return sorted(b.Label for b in components.bodies_in(doc, comp, recursive=True))

    hub = labels()
    tyre = bodies.new_body(other, "Tyre")
    box = tyre.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 5
    other.recompute()
    other.save()
    changed = design_insert.get_latest(comp)
    check(
        "Get Latest: a body made in the other design comes in",
        changed and labels() == sorted(hub + ["Tyre"]),
        labels(),
    )
    other = [d for d in App.listDocuments().values() if d.FileName.endswith("Wheel.FCStd")][0]
    gone = [b for b in design_insert.source_bodies(other) if b.Label != "Tyre"][0]
    timeline_ops.delete_bodies(other, [gone.Name])
    other.recompute()
    other.save()
    changed = design_insert.get_latest(comp)
    check(
        "Get Latest: a body deleted there goes",
        changed and labels() == ["Tyre"] and not design_insert.broken(doc),
        (labels(), design_insert.broken(doc)),
    )
    check("Get Latest: nothing more to take", design_insert.get_latest(comp) is False)
    doc.undo()
    doc.undo()
    check("Get Latest: Undo brings the deleted body back", hub[0] in labels(), labels())
    shutil.rmtree(folder, ignore_errors=True)


# -- the geometry under a joint changes ------------------------------------------------------------
def settle(doc):
    """What the window does after every rebuild (joints_ui's watch)."""
    from fission180 import joints

    joints.repair_references(doc)
    joints.follow_geometry(doc)
    return joints.solve(doc) if joints.needs_solve(doc) else 0


def off(joint, wanted):
    from fission180 import joints

    return max(abs(a - b) for a, b in zip(joints.value(joint), wanted))


def joints_keep_their_values():
    """The base longer (its top a rectangle now, its centre elsewhere) or higher, the jointed
    part longer: the part goes along, turned and slid as it was."""
    from fission180 import joints

    for kind in ("rigid", "revolute", "slider", "cylindrical", "pinslot", "planar", "ball"):
        bad = []
        for who in (0, 1):
            for size in ("Length", "Height"):
                doc = App.newDocument("AssemblyHunt")
                made = [component(doc, "X", (0, 0, 0)), component(doc, "Y", (30, 0, 0))]
                (x, bx), (y, by) = made
                joint = joints.create_joint(
                    doc, kind, *(body_pick(y, by, False) + body_pick(x, bx, True))
                )
                joints.align(joint, first=True)
                if joints.has_angle(joint):
                    joints.drive(joint, angle=30)
                if joints.has_slide(joint):
                    joints.drive(joint, slide=4)
                was, turned = joints.value(joint), App.Rotation(y.Placement.Rotation)
                box = [o for o in made[who][1].Group if o.isDerivedFrom("PartDesign::Box")][0]
                setattr(box, size, 37)
                doc.recompute()
                code = settle(doc)
                if (
                    code
                    or off(joint, was) > 1e-3
                    or not y.Placement.Rotation.isSame(turned, 1e-9)
                    or not x.Placement.isIdentity()
                    or joints.positions_dirty(doc)
                ):
                    bad.append(("XY"[who], size, code, was, joints.value(joint), y.Placement))
                App.closeDocument(doc.Name)
        check("edit: a %s joint keeps its value when a part changes size" % kind, not bad, bad)


def undo_of_an_edit_under_joints():
    """X carries Y on a slider, Y carries Z on a hinge. X higher, undone, redone: both follow
    each time (the window moves them after the edit's undo step closed)."""
    from fission180 import joints

    for remembered in (True, False):
        doc = App.newDocument("AssemblyHunt")
        doc.UndoMode = 1
        (x, bx), (y, by), (z, bz) = [component(doc, n, (30 * i, 0, 0)) for i, n in enumerate("XYZ")]
        with step(doc, "joints"):
            slider = joints.create_joint(
                doc, "slider", *(body_pick(y, by, False) + body_pick(x, bx, True))
            )
            joints.align(slider, first=True)
            hinge = joints.create_joint(
                doc, "revolute", *(body_pick(z, bz, False) + body_pick(y, by, True))
            )
            joints.align(hinge, first=True)
            joints.drive(slider, slide=4)
            joints.drive(hinge, angle=25)
        if not remembered:  # a design made before joints remembered how they stood
            for joint in (slider, hinge):
                setattr(joint, joints.SEATED_PROP, "")
                for key in ("snap1", "snap2"):
                    record = joints._json(joint, joints.PROPS[key])
                    record.pop("x", None)
                    joints._set_json(joint, joints.PROPS[key], record)
            settle(doc)
        box = [o for o in bx.Group if o.isDerivedFrom("PartDesign::Box")][0]
        how = "new" if remembered else "old design"
        heights = []

        def look(name, wanted):
            settle(doc)
            heights.append((name, y.Placement.Base.z, z.Placement.Base.z))
            return (
                abs(y.Placement.Base.z - wanted) < 1e-6
                and abs(z.Placement.Base.z - wanted - 10) < 1e-6
                and off(slider, (0, 4)) < 1e-3
                and off(hinge, (25, 0)) < 1e-3
            )

        with step(doc, "higher"):
            box.Height = 37
        ok = look("edit", 41)
        doc.undo()
        doc.recompute()
        ok = look("undo", 14) and ok
        doc.redo()
        doc.recompute()
        ok = look("redo", 41) and ok
        check("edit: a chain follows an edit, its Undo and its Redo (%s)" % how, ok, heights)


CASES = (
    joints_keep_their_values,
    undo_of_an_edit_under_joints,
    study_after_a_new_type,
    body_dragged_in_and_out,
    body_compared_once,
    break_link_keeps_joints,
    get_latest_brings_and_takes_bodies,
    group_body_deleted,
    new_part_takes_a_name,
    pin_slot_after_redo,
    component_on_its_own_part,
    both_grounded,
    rigid_group_that_fights,
    limits_as_parameters,
    refused_links,
    loose_bars_linkage,
    loose_solids_land_right,
    group_first_member_deleted,
    group_looked_at,
    joints_computed_in_their_turn,
    cancel_gives_the_whole_reference,
    listed_twice,
    linked_part_deleted,
    study_forgets_deleted_joint,
)


def main(only=None):
    from fission180 import joints

    real = joints.warn

    def warn(text):
        WARNINGS.append(text)
        real(text)

    joints.warn = warn
    try:
        for case in CASES:
            if only and case.__name__ not in only:
                continue
            try:
                case()
            except Exception:
                check(case.__name__ + " ran", False, traceback.format_exc())
            for name in list(App.listDocuments()):
                if name in App.listDocuments():  # (a linked design closes with its user)
                    App.closeDocument(name)
    finally:
        joints.warn = real
    print("assembly hunt done %d" % COUNT[0], flush=True)
