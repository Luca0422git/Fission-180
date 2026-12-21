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
        self.doc.recompute()
        self.doc.commitTransaction()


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


CASES = (
    group_body_deleted,
    new_part_takes_a_name,
    pin_slot_after_redo,
    component_on_its_own_part,
    both_grounded,
    refused_links,
    loose_bars_linkage,
    loose_solids_land_right,
    group_first_member_deleted,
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
                App.closeDocument(name)
    finally:
        joints.warn = real
    print("assembly hunt done %d" % COUNT[0], flush=True)
