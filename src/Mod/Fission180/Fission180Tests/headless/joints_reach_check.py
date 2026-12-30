# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far a joint goes, in real FreeCAD without a window (fission180/joints_reach.py and
joints.reach_limits): a closed loop asked for more than its other joints let it stops at the
last place it reaches, and a joint stops where one its motion link takes along is at its limit.

    freecadcmd -c "from Fission180Tests.headless import joints_reach_check as c; c.main()"

Prints "joints reach OK|BAD <check> <detail>" and "joints reach done <count>".
Fission180Tests/unit/test_joints_reach_freecad.py runs it."""

import math
import os
import tempfile
import traceback

import FreeCAD as App

from Fission180Tests.headless.assembly_hunt_check import bar, bottom_hole, boxes, joined, pick

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("joints reach %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)


def linkage(base, crank, rod, rocker, turn):
    """A four-bar linkage of loose bars, the crank standing at `turn` degrees: (document, its
    joints crank-base, rod-crank, rocker-rod, rocker-base)."""
    from fission180 import joints

    doc = App.newDocument("Reach")
    doc.UndoMode = 1
    bars = [
        bar(doc, n, t)
        for n, t in ((base, "Base"), (crank, "Crank"), (rod, "Rod"), (rocker, "Rocker"))
    ]
    p = V(crank * math.cos(math.radians(turn)), crank * math.sin(math.radians(turn)), 0)
    far = V(base, 0, 0) - p
    along = (rod**2 - rocker**2 + far.Length**2) / (2 * far.Length)
    unit = far / far.Length
    q = p + unit * along + V(-unit.y, unit.x, 0) * math.sqrt(max(0.0, rod**2 - along**2))

    def put(obj, at, to, z):
        angle = math.degrees(math.atan2((to - at).y, (to - at).x))
        obj.Placement = App.Placement(at + V(0, 0, z), App.Rotation(V(0, 0, 1), angle))

    put(bars[1], V(), p, 2)
    put(bars[2], p, q, 4)
    put(bars[3], V(base, 0, 0), q, 2)
    doc.recompute()
    joints.ground(bars[0])
    base, first, link, last = bars
    ends = ((first, 0, base), (link, 0, first), (last, rocker, link), (last, 0, base))
    made = [
        joints.create_as_built_joint(doc, "revolute", one, other, *bottom_hole(one, x))
        for one, x, other in ends
    ]
    joints.solve(doc)
    return doc, made


def turn_of(doc, label):
    """How the bar `label` stands, in degrees."""
    part = [o for o in doc.Objects if o.Label == label][0]
    return part.Placement.Rotation.toEulerAngles("XYZ")[2]


def apart(one, other):
    return abs((one - other + 180.0) % 360.0 - 180.0)


def rocker_past_its_reach():
    """The hunt's own linkage: the rocker of 40 reaches from 93.59 to 153.61 degrees."""
    from fission180 import joints

    doc, made = linkage(60, 20, 50, 40, 60)
    rocker = made[3]
    start = turn_of(doc, "Rocker")
    for asked, stands in ((90.0, 93.59), (5.0, 93.59), (-90.0, 153.61)):
        got = joints.drive(rocker, angle=asked)[0]
        check(
            "rocker asked for %g degrees stops at the end of its reach" % asked,
            apart(turn_of(doc, "Rocker"), stands) < 0.1 and abs(got - (start - stands)) < 0.1,
            (got, turn_of(doc, "Rocker")),
        )
        check("rocker at %g: the loop holds" % asked, not joints.broken_joints(doc))
    joints.drive(rocker, angle=0.0)
    check(
        "rocker back at 0: the crank stands where it did",
        apart(turn_of(doc, "Crank"), 60.0) < 0.01,
        turn_of(doc, "Crank"),
    )
    said = joints.past_limits(rocker, 90.0, None, joints.drive(rocker, angle=90.0))
    check("rocker past its reach: Drive Joints says so", "no further than" in said, said)


def there_and_back_one_way():
    """A drag past the end and back: one LoopPath, the crank goes back the way it came."""
    from fission180 import joints

    doc, made = linkage(60, 20, 50, 40, 60)
    path = joints.loop_path(made[3])
    seen = {}
    for angle in (0, -10, -20, -30, -40, -50, -70, -90, -50, -40, -30, -20, -10, 0, 20, 60, 0, -30):
        joints.drive(made[3], angle=angle, path=path)
        seen.setdefault(angle, []).append(turn_of(doc, "Crank"))
    bad = {k: v for k, v in seen.items() if any(apart(x, v[0]) > 0.1 for x in v)}
    check("a drag past the end and back goes back the same way", not bad, bad)
    solve, count = joints.solve, []
    joints.solve = lambda *a, **k: count.append(1) or solve(*a, **k)
    try:
        for angle in (-100, -120, -150):
            joints.drive(made[3], angle=angle, path=path)
        first = len(count)
        joints.drive(made[3], angle=-170, path=path)
    finally:
        joints.solve = solve
    check("a pointer still further out costs no solve", len(count) == first, (first, len(count)))


def parallelogram_goes_on():
    """The arms of a parallelogram lie in line at 0 and 180 degrees: it goes on as one."""
    from fission180 import joints

    doc, made = linkage(60, 40, 60, 40, 60)
    path, bad = joints.loop_path(made[0]), []
    for angle in range(7, 740, 7):
        got = joints.drive(made[0], angle=angle, path=path)[0]
        if abs(got - angle) > 1e-3 or apart(turn_of(doc, "Crank"), turn_of(doc, "Rocker")) > 0.1:
            bad.append((angle, got, turn_of(doc, "Crank"), turn_of(doc, "Rocker")))
    check("a parallelogram stays one for two whole turns", not bad, bad[:4])


def crank_and_slider():
    """A crank of 20 and a rod of 50 push a block along a line: it reaches 30 to 70 mm."""
    from fission180 import joints

    doc = App.newDocument("Reach")
    base, crank, rod = [bar(doc, n, t) for n, t in ((60, "Base"), (20, "Crank"), (50, "Rod"))]
    block = bar(doc, 20, "Block")
    q = V(math.sqrt(50**2 - 20**2), 0, 0)  # the crank stands straight up
    crank.Placement = App.Placement(V(0, 0, 2), App.Rotation(90, 0, 0))
    turn = math.degrees(math.atan2(-20, q.x))
    rod.Placement = App.Placement(V(0, 20, 4), App.Rotation(turn, 0, 0))
    block.Placement.Base = q + V(0, 0, 2)
    doc.recompute()
    joints.ground(base)
    side = [
        "Face%d" % i
        for i, f in enumerate(joints.geometry(block)[0].Faces, 1)
        if abs(f.CenterOfMass.x - 25) < 1e-6
    ][0]
    for one, x, other in ((crank, 0, base), (rod, 0, crank), (block, 0, rod)):
        joints.create_as_built_joint(doc, "revolute", one, other, *bottom_hole(one, x))
    slider = joints.create_as_built_joint(doc, "slider", block, base, *pick(block, side))
    check("slider loop: it closes", joints.solve(doc) == 0)
    ends = []
    for asked in (100.0, -100.0):
        joints.drive(slider, slide=asked)
        ends.append(block.Placement.Base.x)
    check(
        "a block pushed past its reach stops at 30 and at 70 mm",
        abs(min(ends) - 30) < 0.02 and abs(max(ends) - 70) < 0.02,
        ends,
    )
    check("slider loop: it still holds", not joints.broken_joints(doc))


def limit_inside_the_loop():
    """Another joint of the loop has a limit: that ends the way too."""
    from fission180 import joints

    doc, made = linkage(60, 20, 50, 40, 60)
    joints.set_limits(made[3], angle={"min": -30.0, "max": 30.0, "rest": None})
    got = joints.drive(made[0], angle=-180.0)[0]
    now = joints.value(made[3])[0]
    check(
        "the crank stops where the rocker is at its limit",
        -180.0 < got < 0.0 and abs(now + 30.0) < 0.05,
        (got, now),
    )


def study_past_the_reach():
    from fission180 import joints

    doc, made = linkage(60, 20, 50, 40, 60)
    data = {"joints": [made[3].Name], "keys": {made[3].Name: [[0, 0.0], [100, 90.0]]}}
    start = joints.placements(doc)
    for step in (50, 100):
        joints.apply_placements(doc, start)
        joints.study_pose(doc, data, step)
        check(
            "a motion study past the reach stops there (step %d)" % step,
            apart(turn_of(doc, "Rocker"), 93.59) < 0.1,
            turn_of(doc, "Rocker"),
        )


# -- a follower at its limit stops its leader ------------------------------------------------------
def three_linked():
    """A hinge that takes a slider along (1 mm for 10 degrees), which takes another hinge
    along the other way round (3 degrees for 1 mm)."""
    from fission180 import joints

    doc, (base, a, b, c) = boxes(4)
    joints.ground(base)
    hinge = joined(doc, "revolute", a, base)
    slider = joined(doc, "slider", b, base, "Face5", "Face2")
    last = joined(doc, "revolute", c, base, "Face5", "Face3")
    doc.recompute()
    joints.create_motion_link(doc, hinge, slider, 360.0, 36.0)
    joints.create_motion_link(doc, slider, last, 10.0, 30.0, reverse=True)
    return doc, hinge, slider, last


def follower_stops_its_leader():
    from fission180 import joints

    doc, hinge, slider, last = three_linked()
    joints.set_limits(slider, slide={"min": -4.0, "max": 6.0, "rest": None})
    for asked, want in ((90.0, 60.0), (-90.0, -40.0), (30.0, 30.0)):
        got = joints.drive(hinge, angle=asked)[0]
        now = joints.value(slider)[1]
        check(
            "the leader asked for %g stops where its follower does" % asked,
            abs(got - want) < 1e-6 and abs(now - want / 10.0) < 1e-6,
            (got, now),
        )
    said = joints.past_limits(hinge, 90.0)
    check("...and the note names the follower", slider.Label in said and "60 " in said, said)
    joints.set_limits(last, angle={"min": -9.0, "max": None, "rest": None})
    got = joints.drive(hinge, angle=90.0)[0]
    check(
        "a follower's follower at its limit stops them all",
        abs(got - 30.0) < 1e-6 and abs(joints.value(last)[0] + 9.0) < 1e-6,
        (got, joints.value(last)),
    )
    got = joints.drive(last, angle=100.0)[0]
    check(
        "...and driven from the other end it stops at the slider's limit",
        abs(got - 12.0) < 1e-6 and abs(joints.value(slider)[1] + 4.0) < 1e-6,
        (got, joints.value(slider)),
    )
    joints.drive(hinge, angle=0.0)
    joints.drive_alone(hinge, angle=90.0)
    check("played alone, the leader is not stopped", abs(joints.value(hinge)[0] - 90) < 1e-6)


def origin_follows_a_parameter():
    """A joint origin whose Offset Z is a parameter goes along when it changes, with the part on it, also without a
    window (until 2026-12-23 only the window's own watch moved it: an AI's design kept the old place)."""
    from fission180 import joints, parameters

    doc, (b,) = boxes(1)
    a = doc.addObject("PartDesign::Body", "Body")
    box = a.newObject("PartDesign::AdditiveBox", "Box")
    a.Placement.Base = V(50, 0, 0)
    doc.recompute()
    parameters.add_user(doc, "gap", "mm", "5")
    joints.assembly(doc, create=True)
    top = joints.Pick(a, box, "Face6")
    origin = joints.create_joint_origin(doc, top, joints.snap_candidates(top)[0], offset={"z": 5.0})
    joints.set_offset_formulas(origin, {"z": "gap"}, {"z": 5.0})
    doc.recompute()
    first = origin.getGlobalPlacement().Base.z
    on_it = joints.Pick(a, origin, "")
    joint = joints.create_joint(doc, "rigid", *pick(b), on_it, joints.snap_candidates(on_it)[0])
    joints.solve(doc)
    doc.recompute()
    part = b.getGlobalPlacement().Base
    parameters.set_user(doc, "gap", "17")
    doc.recompute()
    now = origin.getGlobalPlacement().Base.z
    check("the joint origin follows its parameter", abs(now - first - 12) < 1e-6, (first, now))
    moved = b.getGlobalPlacement().Base - part
    check("and the part on it too", abs(moved.Length - 12) < 1e-6, (moved, joint.Label))


def no_view_yet():
    """Opened in the window after a session without one: a number stands where the view provider will be."""
    from types import SimpleNamespace as Row

    from fission180 import joints

    drawn = []
    view = Row(redrawJointPlacements=lambda joint: drawn.append(joint))
    for proxy in (0, None, view):
        joint = Row(ViewObject=Row(Proxy=proxy))
        joints.JointProxy.redrawJointPlacements(None, joint)
    joints.JointProxy.redrawJointPlacements(None, Row())
    check("a joint without its view provider is computed all the same", len(drawn) == 1, drawn)


def marker_back_at_the_end():
    """The history marker before the third of four joints, then at the end again, where only joints stand
    after it: they work again (they stayed switched off until something else changed)."""
    from fission180 import joints, timeline_ops

    joints.install_delete_watch()
    doc, made = linkage(100.0, 25.0, 90.0, 40.0, 30.0)
    off = lambda: [joints.rolled_back(j) for j in made]
    check("marker: at the end all joints work", off() == [False] * 4, off())
    timeline_ops.roll(doc, {}, before=made[2].Name)
    check("marker: before the third, two of them", off() == [False, False, True, True], off())
    marked = [j.Label for j in made if "Touched" in j.State]
    joints.moving_side(made[0])
    asked = [j.Label for j in made if "Touched" in j.State]
    check("marker: a question marks no joint", asked == marked == [], (marked, asked))
    joints._solve_joints(doc)
    left = [j.Label for j in made[2:] if "Touched" in j.State]
    check("marker: ... nor the solver one it does not see", left == [], left)
    timeline_ops.roll(doc, {}, before=made[1].Name)
    check("marker: before the second, one", off() == [False, True, True, True], off())
    timeline_ops.roll_to_end(doc)
    check("marker: at the end again, all", off() == [False] * 4 and len(joints.active_links(doc)) == 4, off())
    joints.drive(made[0], angle=40.0)
    check("marker: ... and the crank turns", abs(joints.value(made[0])[0] - 40.0) < 1e-3, joints.value(made[0]))


def menus_ask():
    """What the ASSEMBLE menu asks of the design while it is open (twice a second in the headset): looked up once,
    and again at once after a part moved, a joint changed, came or went, an Undo, and with the design opened again."""
    from fission180 import doc_epoch, joints

    doc_epoch.install()
    doc, made = linkage(100.0, 25.0, 90.0, 40.0, 30.0)
    looked = []
    was = joints.last_positions
    joints.last_positions = lambda one: looked.append(one) or was(one)

    def asked(what, moved, moving, doc=doc):
        del looked[:]
        got = {(joints.positions_dirty(doc), joints.have_motion(doc), joints.have_motion(doc, 2)) for _ in range(5)}
        check(what + ": looked up once", len(looked) == 1, len(looked))
        right = joints._moved_since(doc, 1e-6), len([j for j in joints.joints(doc) if joints.fusion_type(j) != "rigid"])
        check(what, right == (moved, moving) and got == {(moved, moving > 0, moving > 1)}, (got, right))

    try:
        joints.capture_position(doc)
        asked("nothing moved", False, 4)
        crank = [o for o in doc.Objects if o.Label == "Crank"][0]
        home = App.Placement(crank.Placement)
        lifted = App.Placement(V(0, 0, 1), App.Rotation()).multiply(home)
        crank.Placement = lifted
        asked("a part moved is seen at once", True, 4)
        crank.Placement = home
        asked("... and that it is back", False, 4)
        doc.openTransaction("Lift")
        crank.Placement = lifted
        doc.commitTransaction()
        asked("moved in an undo step", True, 4)
        doc.undo()
        asked("... undone", False, 4)
        doc.redo()
        asked("... redone", True, 4)
        joints.capture_position(doc)
        asked("... captured there", False, 4)
        doc.openTransaction("Joints")
        for joint in made[:3]:
            setattr(joint, joints.PROPS["fusion"], "rigid")
        asked("three joints are rigid now", False, 1)
        doc.removeObject(made[3].Name)
        asked("the last one with a motion is gone", False, 0)
        doc.commitTransaction()
        doc.undo()
        asked("... undone: four again", False, 4)
        check("four parts, no fifth", joints.have_parts(doc, 4) and not joints.have_parts(doc, 5), len(joints.parts(doc)))
        with tempfile.TemporaryDirectory() as folder:
            name, path = doc.Name, os.path.join(folder, "Reach.FCStd")
            crank.Placement = home
            doc.saveAs(path)
            App.closeDocument(name)
            other = App.newDocument(name)
            check("another design under its name has none", not joints.have_motion(other) and not joints.have_parts(other, 1))
            App.closeDocument(other.Name)
            again = App.openDocument(path)
            asked("opened again, moved as it was saved", True, 4, again)
            check("... with its four parts", joints.have_parts(again, 4) and not joints.have_parts(again, 5))
            App.closeDocument(again.Name)
    finally:
        joints.last_positions = was


def held_by_rigid_joints():
    """A hinge between two parts that rigid joints hold to each other as well cannot turn: that is known at once.
    FreeCAD's solver was asked for ever smaller steps, each with all the joints of the design (2026-12-29: Animate
    and the dialog of a second joint on a part stood still in a big design). Asked all the same, it says the same."""
    from fission180 import joints, joints_reach, mechanism

    asked = []
    was, limit, known = joints._run_solver, joints.SOLVER_LINKS, joints_reach._stiff
    joints._run_solver = lambda *args: asked.append(1) or was(*args)
    try:
        for name, quick in (("known", True), ("asked", False)):
            doc, (base, arm, plate, _other) = boxes(4)
            joints.ground(base)
            joined(doc, "rigid", arm, base)
            joined(doc, "rigid", plate, arm, "Face5", "Face2")
            hinge = joints.create_as_built_joint(doc, "revolute", plate, base, *pick(plate, "Face5"))
            doc.recompute()
            stood = [App.Placement(p.Placement) for p in (arm, plate)]
            check("stiff, %s: a loop, and every joint holds" % name, joints.in_loop(hinge) and not joints.broken_joints(doc))
            joints_reach._stiff = known if quick else lambda _joint: False
            touched = [o.Name for o in doc.Objects if "Touched" in o.State]
            check("stiff, %s" % name, known(hinge) and mechanism.stiff(hinge) and not touched, touched)
            del asked[:]
            path = joints_reach.LoopPath(hinge)
            got = [path.go(angle=a)[0] for a in (40.0, -40.0, 90.0)] + [joints.drive(hinge, angle=30.0)[0]]
            here = [App.Placement(p.Placement) for p in (arm, plate)]
            # (asked, the solver leaves the parts crooked by what it takes for exact: 0.04 degrees, 0.003 mm)
            most = (1e-9, 1e-9) if quick else (0.05, 0.01)
            still = all((a.Base - b.Base).Length < most[1] for a, b in zip(stood, here))
            check("stiff, %s: it stays where it is" % name, max(map(abs, got)) < most[0] and still, (got, here))
            check("stiff, %s: %s" % (name, "FreeCAD's solver is not asked" if quick else "it was"), bool(asked) != quick, len(asked))
            # with one of the rigid joints off, it turns again
            joints.joints(doc)[0].Suppressed = True
            got = joints.drive(hinge, angle=30.0)[0]
            check("stiff, %s: one rigid joint off, it turns" % name, abs(got - 30.0) < most[0] + 1e-3, got)
            App.closeDocument(doc.Name)
        # two rigid joints that want the part in two places, in a design with many joints
        for name, many in (("ours", 0), ("FreeCAD's", 100)):
            joints.SOLVER_LINKS = many
            doc, (base, arm) = boxes(2)
            joints.ground(base)
            for kind in ("rigid", "revolute"):
                doc, (base, arm) = boxes(2)
                joints.ground(base)
                first = joined(doc, kind, arm, base)
                second = joined(doc, "rigid", arm, base, "Face5", "Face2")
                doc.recompute()
                stood = App.Placement(arm.Placement)
                for held in (None, first):
                    del asked[:]
                    code = joints.solve(doc, hold=held, quiet=True)
                    what = "two places (%s%s), %s solver" % (kind, ", held" if held else "", name)
                    check(what + ": no", code == -2 and arm.Placement.isSame(stood, 1e-9), (code, arm.Placement))
                    check(what + ": asked or not", bool(asked) == bool(many), len(asked))
                left = [j.Label for j in joints.broken_joints(doc)]
                check("two places (%s), %s solver: one does not hold" % (kind, name), left == [second.Label], left)
                arm.Placement.Base.x += 3  # (an old design, where the solver left it between the two)
                here = App.Placement(arm.Placement)
                code = joints.solve(doc, quiet=True)
                check("between two places (%s), %s solver: no" % (kind, name), code == -2 and arm.Placement.isSame(here, 1e-9), (code, arm.Placement))
                App.closeDocument(doc.Name)
    finally:
        joints._run_solver, joints.SOLVER_LINKS, joints_reach._stiff = was, limit, known


def ties_kept():
    """Which joints work and what hangs on what (joints._TIED): worked out once while only places change (a drag,
    an animation), and after each other change what a fresh look says."""
    from fission180 import components, doc_epoch, joints, timeline_ops

    doc_epoch.install()
    joints.install_delete_watch()
    doc, made = linkage(100.0, 25.0, 90.0, 40.0, 30.0)
    bars = []
    for bar_ in [o for o in doc.Objects if o.TypeId == "Part::Feature"]:
        bars.append(components.new_component(doc, "With " + bar_.Label))
        bars[-1].addObject(bar_)
    doc.recompute()
    looked = []
    was = {name: getattr(joints, name) for name in ("_active_links", "_held_now", "_downstream", "_graph_now", "is_part")}
    for name, fn in was.items():
        setattr(joints, name, lambda *args, _n=name, _f=fn: looked.append(_n) or _f(*args))

    def graph(found):
        return {k: sorted((other.Name, link.Name) for other, link in v) for k, v in found.items()}

    def all_said(anew):
        if anew:
            joints._TIED.forget()
        out = [[p.Name for p in joints.parts(doc)], [j.Name for j in joints.active_links(doc)], graph(joints._graph(doc))]
        for joint in joints.joints(doc):
            out.append((joint.Name, joints.in_loop(joint)))
            for one in filter(None, (joints.part1(joint), joints.part2(joint))):
                hangs = [p.Name for p in joints.downstream(one, joint)]
                out.append((one.Name, joints.connected(one), joints.connected(one, joint), hangs))
        return out

    def same(what, change=None):
        """The change, then what is said, again, and anew."""
        before = all_said(False)
        if change is not None:
            change()
        now = all_said(False)
        del looked[:]
        again, asked = all_said(False), len(looked)
        check("ties: " + what, now == again == all_said(True) and not asked, (asked, now, all_said(True)))
        return now != before

    try:
        crank = bars[1]
        home = App.Placement(crank.Placement)
        all_said(False)
        del looked[:]
        for n in range(20):
            crank.Placement = App.Placement(V(0, 0, n), App.Rotation()).multiply(home)
            all_said(False)
        check("ties: twenty places of a part, nothing is worked out again", not looked, looked[:5])
        crank.Placement = home
        same("a part put back")
        check("ties: a loop is there, and four parts that hang on each other", joints.in_loop(made[0]), all_said(True))
        check("ties: a joint switched off is seen", same("one off", lambda: setattr(made[1], "Suppressed", True)))
        check("ties: ... and on again", same("on again", lambda: setattr(made[1], "Suppressed", False)))
        doc.openTransaction("Gone")
        check("ties: a joint deleted", same("one deleted", lambda: doc.removeObject(made[2].Name)))
        doc.commitTransaction()
        check("ties: ... undone", same("undone", doc.undo))
        check("ties: ... redone", same("redone", doc.redo))
        doc.undo()
        same("undone once more")
        ground = joints.grounds(doc)[0]
        there = ground.ObjectToGround
        check("ties: the ground taken away", same("no ground", lambda: joints.unground(there)))
        check("ties: ... and given back", same("grounded", lambda: joints.ground(there)))
        middle = lambda: timeline_ops.roll(doc, {}, before=made[2].Name)
        check("ties: the marker before the last joints", same("rolled back", middle))
        check("ties: ... at the end again", same("rolled to the end", lambda: timeline_ops.roll_to_end(doc)))
        inside = components.new_component(doc, "Around")
        check(
            "ties: a body into another component",
            same("a body moved", lambda: inside.addObject(bars[2].Group[0])),
        )
        check("ties: a new component", same("one more", lambda: components.new_component(doc, "New")))
        check("ties: a body at the top", same("a body", lambda: doc.addObject("PartDesign::Body", "Alone")))
        for said in (joints.active_links(doc), joints.parts(doc)):
            said.clear()
        check("ties: the list is the asker's own", bool(joints.active_links(doc)) and bool(joints.parts(doc)))
        name = doc.Name
        App.closeDocument(name)
        other = App.newDocument(name)
        check("ties: another design under its name has none", joints.active_links(other) == [] and not joints._graph(other))
        App.closeDocument(other.Name)
    finally:
        for name, fn in was.items():
            setattr(joints, name, fn)


CASES = (
    no_view_yet,
    marker_back_at_the_end,
    menus_ask,
    held_by_rigid_joints,
    ties_kept,
    rocker_past_its_reach,
    there_and_back_one_way,
    parallelogram_goes_on,
    crank_and_slider,
    limit_inside_the_loop,
    study_past_the_reach,
    follower_stops_its_leader,
    origin_follows_a_parameter,
)


def main(only=None):
    from fission180 import joints

    joints.own_solver_off()  # (as in Fission itself; a fresh profile has it on)
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("joints reach done %d" % COUNT[0], flush=True)
