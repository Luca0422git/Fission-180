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


CASES = (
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
