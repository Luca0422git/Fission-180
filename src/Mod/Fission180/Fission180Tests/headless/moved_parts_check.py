# SPDX-License-Identifier: LGPL-2.1-or-later
"""Components that only moved compute nothing (fission180/moved_parts.py): real FreeCAD, no
window; run by Fission180Tests/unit/test_moved_parts_freecad.py. Prints "moved parts BAD <what>"
for every failed check and "moved parts done <n>" at the end.

A block grounded, an arm on a hinge, a pasted copy of the arm beside them, dragged:

1 letting go, Undo and Redo recompute nothing; the arm, its angle and its copy are right, there
  is one undo step, nothing is left out of date and a recompute afterwards changes nothing.
2 what was out of date before the drag still is after it.
3 what is built from where the arm stands follows: a pasted copy of the subassembly the arm is
  in, its mirror image across a plane, an image of another part across a plane of the arm, a
  formula that reads its place.
4 a drag that was called off (Esc) leaves everything as it was, without a recompute.
5 a joint made while a Step watches is worked out by itself.
6 contact sets (contact.Watcher): which parts are drawn into each other is asked once, not at every
  drag; again when a part changed or stands elsewhere; how far parts are apart is still right.
7 a change of a size lifts a part by its joint (joints.after_rebuild): its Mirror goes along; with
  nothing built from where the part stands, nothing is computed for it;
8 a joint made, undone and redone leaves nothing marked to be computed (moved_parts.ties_alone); a
  joint that waits for a part as well, or that a formula reads, goes on waiting."""

import FreeCAD as App

from Fission180Tests.fixtures.make_old_copy_joint import _block, top_face
from Fission180Tests.headless.mechanism_check import Drag, round_the

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("moved parts %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


class Recomputes:
    """How often a design was recomputed, and what."""

    def __init__(self):
        self.times, self.objects = 0, []

    def slotRecomputedDocument(self, _doc):
        self.times += 1

    def slotRecomputedObject(self, obj):
        self.objects.append(obj.Name)

    def since(self):
        out = self.times, self.objects
        self.times, self.objects = 0, []
        return out


def nothing(seen, what):
    from fission180 import moved_parts

    found = seen.since()
    check(found == (0, []), what, (found, moved_parts.stats))


def after_undo(doc):
    """What the window does after an Undo or a Redo (timeline_ui.after_undo)."""
    from fission180 import undo_fast

    if not undo_fast.settle_without_rebuild(doc):
        doc.recompute()


def out_of_date(doc):
    from fission180 import undo_fast

    return [name for name, _shape, _broken in undo_fast.touched(doc)]


def middle(body):
    from fission180 import bodies

    return bodies.global_shape(body).CenterOfMass


def near(a, b, tol=1e-6):
    return (a - b).Length < tol


def design(parent=False):
    """{name: object}: the block, the arm (40 x 6 x 4, hinged at its corner), its joint. `parent`:
    both in a component Unit."""
    from fission180 import components, joints

    doc = App.newDocument("Moved")
    doc.UndoMode = 1
    unit = components.new_component(doc, "Unit") if parent else None
    inside = {"parent": unit} if parent else {}
    base = components.new_component(doc, "Block", **inside)
    base_body = _block(doc, base, (0, 0, 20, 20), 5, z=-5)
    arm = components.new_component(doc, "Arm", **inside)
    arm_body = _block(doc, arm, (0, 0, 40, 6), 4)
    doc.recompute()
    joints.ground(base)
    first = joints.Pick(arm, arm_body, "Vertex1")
    snap = joints.snap_candidates(first)[0]
    joint = joints.create_as_built_joint(doc, "revolute", arm, base, first, snap)
    doc.recompute()
    joints.save_baseline(doc)
    doc.recompute()
    return {
        "doc": doc, "unit": unit, "base": base, "base_body": base_body,
        "arm": arm, "arm_body": arm_body, "joint": joint,
    }  # fmt: skip


def drag(made, angles=(10, 20, 30)):
    from fission180 import joints

    centre = joints.jcs_global(made["joint"], 1).Base
    held = Drag(made["arm"], centre + V(30, 0, 0))
    for angle in angles:
        held.to(centre + round_the(angle, 30))
    return held


def nothing_built():
    from fission180 import instances, joints

    made = design()
    doc, arm = made["doc"], made["arm"]
    copy = instances.make_instance(arm, placement=App.Placement(V(0, 100, 0), App.Rotation()))
    doc.recompute()
    copied = instances.copy_features(copy)[0][1]
    stood, was, steps = middle(copied), App.Placement(arm.Placement), doc.UndoCount
    seen = Recomputes()
    App.addDocumentObserver(seen)
    try:
        held = drag(made)
        last = held.drop()
        check(last["moved"], "1 the arm moved", last)
        nothing(seen, "1 letting go recomputes nothing")
        angle = joints.value(made["joint"])[0]
        check(abs(abs(angle) - 30) < 1e-3, "1 the angle", angle)
        check(abs(joints.stored_angle(made["joint"]) - angle) < 1e-6, "1 the stored angle")
        check(doc.UndoCount == steps + 1, "1 one undo step", (steps, doc.UndoCount))
        check(near(middle(copied), stood), "1 the copy stands", middle(copied))
        check(not out_of_date(doc), "1 nothing out of date", out_of_date(doc))
        there = App.Placement(arm.Placement)
        doc.undo()
        after_undo(doc)
        nothing(seen, "1 Undo recomputes nothing")
        check(arm.Placement.isSame(was, 1e-9), "1 Undo puts it back", arm.Placement)
        check(not out_of_date(doc), "1 nothing out of date after Undo", out_of_date(doc))
        doc.redo()
        after_undo(doc)
        nothing(seen, "1 Redo recomputes nothing")
        check(arm.Placement.isSame(there, 1e-9), "1 Redo moves it again", arm.Placement)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        check(arm.Placement.isSame(there, 1e-6), "1 a recompute of all leaves the arm")
        check(near(middle(copied), stood), "1 ... and the copy", middle(copied))
        seen.since()

        made["base_body"].touch()  # (as a step in error stays)
        drag(made, (40, 50)).drop()
        nothing(seen, "2 no recompute")
        check(out_of_date(doc) == [made["base_body"].Name], "2 still out of date", out_of_date(doc))
        doc.recompute()
        seen.since()

        was, steps = App.Placement(arm.Placement), doc.UndoCount
        held = drag(made, (70, 80))
        held.session.cancel()
        nothing(seen, "4 Esc recomputes nothing")
        check(arm.Placement.isSame(was, 1e-9), "4 the arm is back", arm.Placement)
        check(doc.UndoCount == steps, "4 no undo step", (steps, doc.UndoCount))
        check(not out_of_date(doc), "4 nothing out of date", out_of_date(doc))
    finally:
        App.removeDocumentObserver(seen)
    App.closeDocument(doc.Name)


def built_from_it():
    from fission180 import component_pattern, components, instances, moved_parts, timeline_ops

    # a pasted copy of the unit shows its arm where the original's is
    made = design(parent=True)
    doc = made["doc"]
    away = V(0, 200, 0)
    copy = instances.make_instance(made["unit"], placement=App.Placement(away, App.Rotation()))
    doc.recompute()
    instances.sync(doc)
    doc.recompute()
    drag(made).drop()
    want = middle(made["arm_body"]) + away
    found = [middle(body) for _f, body in instances.copy_features(copy)]
    check(any(near(at, want, 1e-4) for at in found), "3 the copy of the unit follows", (want, found))
    doc.undo()
    after_undo(doc)
    want = middle(made["arm_body"]) + away
    found = [middle(body) for _f, body in instances.copy_features(copy)]
    check(any(near(at, want, 1e-4) for at in found), "3 ... and its Undo", (want, found))
    App.closeDocument(doc.Name)

    # a mirror image of the arm across the design's YZ plane
    made = design()
    doc = made["doc"]
    plane = [o for o in doc.findObjects("App::Plane") if o.Role == "YZ_Plane"][0]
    options = {
        "pattern_type": "components", "objects": [(made["arm"], "")], "plane": (plane, ""),
    }  # fmt: skip
    step = component_pattern.build("mirror", options)
    doc.recompute()
    image = components.bodies_in(doc, component_pattern.copies(step)[0])[0]
    drag(made).drop()
    check(moved_parts.stats["why"], "3 a mirror image is a reason to recompute")
    at, seen = middle(made["arm_body"]), middle(image)
    check(near(V(-at.x, at.y, at.z), seen, 1e-4), "3 the mirror image follows", (at, seen))
    App.closeDocument(doc.Name)

    # a mirror image of the block across a plane of the arm: FreeCAD does not say that the plane goes with the arm
    made = design()
    doc, arm = made["doc"], made["arm"]
    plane = [f for f in arm.Origin.OriginFeatures if f.Role == "XZ_Plane"][0]
    options = {"pattern_type": "components", "objects": [(made["base"], "")], "plane": (plane, "")}
    step = component_pattern.build("mirror", options)
    doc.recompute()
    image = components.bodies_in(doc, component_pattern.copies(step)[0])[0]

    def across():
        at, normal = middle(made["base_body"]), arm.Placement.Rotation.multVec(V(0, 1, 0))
        return at - normal * (2 * normal.dot(at - arm.Placement.Base))

    before = middle(image)
    check(near(before, across(), 1e-4), "3 mirrored across the arm's plane", (before, across()))
    drag(made).drop()
    check(not near(across(), before, 1), "3 the plane goes with the arm", across())
    check(near(middle(image), across(), 1e-4), "3 ... and the image across it", (middle(image), across()))
    check(not out_of_date(doc), "3 ... nothing out of date", out_of_date(doc))
    doc.undo()
    after_undo(doc)
    check(near(middle(image), before, 1e-4), "3 ... and its Undo", (middle(image), before))
    arm.Placement = App.Placement(V(), App.Rotation(V(0, 0, 1), 50))  # (as a joint or the move of a part leaves it)
    timeline_ops.recompute(doc)
    check(near(middle(image), across(), 1e-4), "3 ... and after any other move", (middle(image), across()))
    App.closeDocument(doc.Name)

    # a formula
    made = design()
    doc, arm = made["doc"], made["arm"]
    values = doc.addObject("App::VarSet", "Values")
    values.addProperty("App::PropertyFloat", "Turned")
    values.setExpression("Turned", "%s.Placement.Rotation.Angle" % arm.Name)
    doc.recompute()
    drag(made).drop()
    check(abs(values.Turned - 30) < 1e-3, "3 a formula follows", values.Turned)
    App.closeDocument(doc.Name)


def a_joint_made():
    from fission180 import components, joints, moved_parts

    made = design()
    doc = made["doc"]
    third = components.new_component(doc, "Third")
    body = _block(doc, third, (100, 0, 110, 10), 10)
    doc.recompute()
    seen = Recomputes()
    App.addDocumentObserver(seen)
    step = moved_parts.Step(doc)
    doc.openTransaction("Joint")
    first = joints.Pick(third, body, top_face(body))
    second = joints.Pick(made["base"], made["base_body"], top_face(made["base_body"]))
    joint = joints.create_joint(
        doc, "rigid", first, joints.snap_candidates(first)[0],
        second, joints.snap_candidates(second)[0],
    )  # fmt: skip
    joints.align(joint, first=True)
    seen.since()
    settled = step.settle()
    doc.commitTransaction()
    check(settled, "5 settled", moved_parts.stats)
    check(seen.since()[0] == 0, "5 no recompute")
    check(not out_of_date(doc), "5 nothing out of date", out_of_date(doc))
    ends = [joints.jcs_global(joint, side).Base for side in (0, 1)]
    stood = App.Placement(third.Placement)
    check(near(*ends), "5 its two sides meet", ends)
    App.removeDocumentObserver(seen)
    joint.touch()
    doc.recompute()
    again = [joints.jcs_global(joint, side).Base for side in (0, 1)]
    check(near(ends[0], again[0]) and near(ends[1], again[1]), "5 as a recompute has it")
    check(third.Placement.isSame(stood, 1e-9), "5 and the component stands", third.Placement)
    App.closeDocument(doc.Name)


def contact_asked_once():
    from fission180 import contact, joints

    doc = App.newDocument("Contact")

    def box(name, size, at):
        import Part

        made = doc.addObject("Part::Feature", name)
        made.Shape = Part.makeBox(*size)
        made.Placement.Base = V(*at)
        return made

    big = box("Big", (40, 40, 40), (0, 0, 0))
    into = box("Into", (20, 20, 20), (30, 30, 30))  # its corner 10 mm deep in Big
    touching = box("Touching", (20, 20, 20), (40, 0, 0))
    within = box("Within", (5, 5, 5), (10, 10, 10))
    apart = box("Apart", (20, 20, 20), (0, 0, 43))
    others = [into, touching, within, apart]
    asked, common = [], contact.Watcher._common

    def counted(a, b, pa, pb):
        asked.append((a.part.Name, b.part.Name))
        return common(a, b, pa, pb)

    contact.Watcher._common = staticmethod(counted)
    try:

        def drawn():
            asked.clear()
            watch = contact.Watcher([(big, other) for other in others])
            return watch, sorted(b.Name for _a, b in watch.ignored)

        watch, names = drawn()
        check(names == ["Into", "Within"], "6 drawn into each other", names)
        check(len(asked) == 2, "6 only near faces are compared", asked)
        check(watch.blocked() is None, "6 touching is allowed", watch.hit)
        room = watch._surfaces(
            watch.solids["Big"], watch.solids["Apart"],
            joints.global_placement(apart).inverse() * joints.global_placement(big),
        )  # fmt: skip
        check(abs(room - 3) < 1e-6, "6 how far apart", room)
        down = App.Placement(V(0, 0, 39), App.Rotation())
        hit = watch.blocked({"Apart": down})
        check(hit is not None and hit[1] is apart, "6 it runs into it", hit)
        hit = watch.blocked({"Apart": App.Placement(V(5, 5, 5), App.Rotation())})
        check(hit is not None and hit[1] is apart, "6 it is within it", hit)
        _watch, names = drawn()
        check(names == ["Into", "Within"] and not asked, "6 not asked again", (names, asked))
        into.Placement.Base = V(41, 41, 41)
        _watch, names = drawn()
        check(names == ["Within"], "6 a part that moved away", names)
        import Part

        touching.Shape = Part.makeBox(20, 20, 20, V(-5, 0, 0))
        touching.Placement.Base = V(40, 0, 0)
        watch, names = drawn()
        check(names == ["Touching", "Within"], "6 a part that changed", names)
        apart.Placement = down
        _watch, names = drawn()
        check(names == ["Apart", "Touching", "Within"], "6 a part that moved into it", names)
    finally:
        contact.Watcher._common = staticmethod(common)
    App.closeDocument(doc.Name)


def a_size_lifts_a_part():
    from fission180 import bodies, component_pattern, components, joints, moved_parts

    doc = App.newDocument("Lifted")
    doc.UndoMode = 1
    plate, arm = (components.new_component(doc, name) for name in ("Plate", "Arm"))
    plate_body = _block(doc, plate, (0, 0, 60, 20), 5)
    arm_body = _block(doc, arm, (0, 0, 4, 4), 10)
    doc.recompute()
    joints.ground(plate)
    under, top = joints.Pick(arm, arm_body, "Face5"), joints.Pick(plate, plate_body, top_face(plate_body))
    joints.create_joint(doc, "rigid", under, joints.snap_candidates(under)[0], top, joints.snap_candidates(top)[0])
    doc.recompute()
    joints.after_rebuild(doc)

    def foot(body):
        return round(bodies.global_shape(body).BoundBox.ZMin, 6) + 0.0

    def thick(value):
        plate_body.Tip.Length = value
        doc.recompute()
        seen.since()
        joints.after_rebuild(doc)

    seen = Recomputes()
    App.addDocumentObserver(seen)
    try:
        stood = foot(arm_body)
        thick(8)
        check(foot(arm_body) == stood + 3, "7 the arm is lifted", (foot(arm_body), stood))
        found = seen.since()
        check(found == (0, ["Joint"]), "7 nothing is built from where it stands: only the joint is worked out", found)
        check(not out_of_date(doc), "7 nothing out of date", out_of_date(doc))
        plane = [f for f in plate.Origin.OriginFeatures if f.Role == "YZ_Plane"][0]
        options = {"pattern_type": "components", "objects": [(arm, "")], "plane": (plane, "")}
        step = component_pattern.build("mirror", options)
        doc.recompute()
        image = components.bodies_in(doc, component_pattern.copies(step)[0])[0]
        for value in (5, 12):
            thick(value)
            check(foot(arm_body) == foot(image) == stood + value - 5, "7 its Mirror goes along", (foot(arm_body), foot(image)))
            check(not out_of_date(doc), "7 ... nothing out of date", out_of_date(doc))
        check(moved_parts.stats["why"] == "", "7 ... and it is asked again", moved_parts.stats)
    finally:
        App.removeDocumentObserver(seen)
    App.closeDocument(doc.Name)


def joints_leave_no_marks():
    from fission180 import components, edit_marker, joints, moved_parts, undo_fast

    doc = App.newDocument("Marks")
    doc.UndoMode = 1
    plate, arm = (components.new_component(doc, name) for name in ("Plate", "Arm"))
    plate_body = _block(doc, plate, (0, 0, 60, 20), 5)
    arm_body = _block(doc, arm, (0, 0, 4, 4), 10)
    doc.recompute()
    joints.ground(plate)  # (the first one makes the hidden assembly: that is computed)
    joints.save_baseline(doc)
    doc.recompute()

    def waiting():
        return [o.Name for o in edit_marker._to_compute(doc)]

    doc.openTransaction("joint")
    step = moved_parts.Step(doc)  # (the dialog's)
    under, top = joints.Pick(arm, arm_body, "Face5"), joints.Pick(plate, plate_body, top_face(plate_body))
    joint = joints.create_joint(doc, "revolute", under, joints.snap_candidates(under)[0], top, joints.snap_candidates(top)[0])
    joints.align(joint, first=True)
    check(step.settle(), "8 the dialog computes nothing", moved_parts.stats)
    joints.save_baseline(doc)
    doc.commitTransaction()
    check(not waiting(), "8 made: nothing waits", waiting())
    seen = Recomputes()
    App.addDocumentObserver(seen)
    for what, go in (("undone", doc.undo), ("redone", doc.redo)) * 2:
        go()
        check(undo_fast.settle_without_rebuild(doc), "8 %s without a rebuild" % what, undo_fast.touched(doc))
        joints.after_rebuild(doc)
        check(not waiting(), "8 %s: nothing waits" % what, waiting())
    found = seen.since()
    check(found[0] == 0, "8 ... and the design was not computed", found)
    App.removeDocumentObserver(seen)
    joint = joints.joints(doc)[0]
    joint.touch()
    arm.touch()
    moved_parts.ties_alone(doc)
    check({joint.Name, arm.Name} <= set(waiting()), "8 a joint waits with its part", waiting())
    doc.recompute()
    reader = doc.addObject("App::VarSet", "Reader")
    reader.addProperty("App::PropertyFloat", "Angle")
    reader.setExpression("Angle", "%s.%s" % (joint.Name, joints.ANGLE_PROP))
    doc.recompute()
    joint.touch()
    moved_parts.ties_alone(doc)
    check(joint.Name in waiting(), "8 a joint that a formula reads waits", waiting())
    App.closeDocument(doc.Name)


def main():
    from fission180 import undo_fast

    # as the app sets it (theme.py): Fission 180 runs the solver itself
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool(
        "SolveOnRecompute", False
    )
    undo_fast.install()
    nothing_built()
    built_from_it()
    a_joint_made()
    contact_asked_once()
    a_size_lifts_a_part()
    joints_leave_no_marks()
    print("moved parts done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
