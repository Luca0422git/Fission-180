# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that push each other (contact sets on), in real FreeCAD without a window
(fission180/contact.py Bumpers, mechanism.py): each checked against places worked out by hand.

    freecadcmd -c "from Fission180Tests.headless import pushing_check as c; c.main()"

Prints "pushing OK|BAD <check> <detail>" and "pushing done <count>".
Fission180Tests/unit/test_pushing_freecad.py runs it."""

import math
import time
import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from Fission180Tests.headless.mechanism_check import Drag, solid, turned

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("pushing %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)


def J():
    from fission180 import joints

    return joints


def design(name="Pushing"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    base = solid(doc, "Base", Part.makeBox(300, 300, 2, V(-150, -150, -4)))
    J().ground(base)
    return doc, base


def hinge(doc, part, base, at):
    """A Revolute joint about Z at `at`, where the part stands (a small post marks the place)."""
    joints = J()
    post = solid(doc, "Post", Part.makeCylinder(1, 1, V(at.x, at.y, -2)))
    doc.recompute()
    joints.ground(post)
    top = next(
        "Face%d" % i for i, f in enumerate(post.Shape.Faces, 1) if f.CenterOfMass.z > -1.0 - 1e-6
    )
    pick = joints.Pick(post, post, top)
    snap = [
        s for s in joints.snap_candidates(pick) if (s["point"] - V(at.x, at.y, -1)).Length < 1e-6
    ]
    return joints.create_as_built_joint(doc, "revolute", part, post, pick, snap[0])


def rail(doc, part, base, along):
    """A Slider joint along X or Y ("x", "y")."""
    joints = J()
    face = next(
        "Face%d" % i
        for i, f in enumerate(base.Shape.Faces, 1)
        if getattr(f.CenterOfMass, along) > 149
    )
    pick = joints.Pick(base, base, face)
    snap = joints.snap_candidates(pick)[0]
    return joints.create_as_built_joint(doc, "slider", part, base, pick, snap)


def contact_on(doc, *members):
    joints = J()
    joints.solve(doc)
    joints.create_contact_set(doc, list(members))
    joints.set_contact_mode(doc, "sets")


def apart(a, b):
    """mm of overlap (as a volume) of two parts: 0 when none ran into the other."""
    joints = J()
    return joints.part_shape(a).common(joints.part_shape(b)).Volume


def pushed_block():
    """A finger pushes a block along its slider: the block goes exactly as far, and stays there
    when the finger goes back; at its limit it stops the finger."""
    joints = J()
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(30, -7, 0))
    rail(doc, finger, base, "x")
    slide = rail(doc, block, base, "x")
    contact_on(doc, finger, block)
    drag = Drag(finger, V(5, 3, 6))
    seen = []
    for x in (10, 14, 15, 25, 60, 20):
        drag.to(V(5 + x, 3, 6))
        seen.append((round(finger.Placement.Base.x, 2), round(block.Placement.Base.x, 2)))
    want = [(10, 30), (14, 34), (15, 35), (25, 45), (60, 80), (20, 80)]
    good = all(abs(a - c) < 0.02 and abs(b - d) < 0.02 for (a, b), (c, d) in zip(seen, want))
    check("block: it goes as far as it is pushed and stays there", good, seen)
    check("block: a move takes less than 0.15 s", drag.slowest < 0.15, drag.slowest)
    drag.drop()
    check("block: nothing overlaps", apart(finger, block) < 1e-6)
    zero = joints.value(slide)[1]
    sign = 1.0
    joints.set_limits(slide, slide={"min": zero - 15, "max": zero + 15, "rest": None})
    drag = Drag(finger, finger.Placement.Base + V(5, 3, 6))
    drag.to(V(200, 3, 6))
    check(
        "block: at its limit it stops the finger",
        abs(block.Placement.Base.x - 95) < 0.02 and abs(finger.Placement.Base.x - 75) < 0.02,
        (finger.Placement.Base.x, block.Placement.Base.x, sign),
    )
    last = drag.drop()
    check("block: ...and the drag says what touches", last.get("contact"), last)
    doc.undo()


def flush_block():
    """The block starts right against the finger."""
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(20, -7, 0))
    rail(doc, finger, base, "x")
    rail(doc, block, base, "x")
    contact_on(doc, finger, block)
    drag = Drag(finger, V(5, 3, 6))
    drag.to(V(17, 3, 6))
    check(
        "flush: a block that touches from the start is pushed too",
        abs(finger.Placement.Base.x - 12) < 0.02 and abs(block.Placement.Base.x - 32) < 0.02,
        (finger.Placement.Base.x, block.Placement.Base.x),
    )
    drag.to(V(-5, 3, 6))
    check("flush: it is not pulled back", abs(block.Placement.Base.x - 32) < 0.02)


def corner_on_corner():
    """A lid as large as its box, hinged on the edge they share, stands on it face to face: it
    opens freely (their corners do not hold each other), and it cannot go into the box. The box
    stands away from the origin; its lid has a boss, which no outline tells."""
    joints = J()
    doc = App.newDocument("Lid")
    doc.UndoMode = 1
    box = solid(doc, "Box", Part.makeBox(10, 20, 10), V(100, 40, 7))
    boss = Part.makeCone(2, 1, 5, V(5, 5, 10))
    lid = solid(doc, "Lid", Part.makeBox(10, 20, 10).fuse(boss), V(100, 40, 17))
    doc.recompute()
    joints.ground(box)
    edge = next(
        "Edge%d" % i
        for i, e in enumerate(box.Shape.Edges, 1)
        if (e.CenterOfMass - V(105, 40, 17)).Length < 1e-6
    )
    pick = joints.Pick(box, box, edge)
    snap = min(joints.snap_candidates(pick), key=lambda s: (s["point"] - V(105, 40, 17)).Length)
    turn = joints.create_as_built_joint(doc, "revolute", lid, box, pick, snap)
    contact_on(doc, lid, box)
    got = [joints.drive_until_contact(turn, angle=a)[0] for a in (40, 0, -40, 0)]
    out, back, wrong, shut = got if abs(got[0]) > 1 else (got[2], got[3], got[0], got[1])
    check("lid: it opens", abs(abs(out) - 40) < 1e-3, got)
    check("lid: it shuts again (0.004 mm at its far end: 0.012 degrees)", abs(back) < 0.02, got)
    check("lid: it does not go into its box", max(abs(wrong), abs(shut)) < 0.02, got)
    check("lid: shut, nothing overlaps", apart(lid, box) < 1e-3, apart(lid, box))


def geneva(centre=50.0, slots=4, pin=3.0, play=0.1):
    """A Geneva drive: a pin on a crank enters a slot at a right angle, turns the wheel a quarter
    and leaves it: (doc, crank, wheel, the crank's hinge)."""
    half = math.pi / slots
    crank_r, wheel_r = centre * math.sin(half), centre * math.cos(half)
    shape = Part.makeCylinder(wheel_r, 6)
    deep = centre - crank_r - pin - 1.0
    for k in range(slots):
        slot = Part.makeBox(wheel_r, 2 * (pin + play), 6, V(deep, -(pin + play), 0))
        slot.rotate(V(), V(0, 0, 1), math.degrees(half) + 360.0 / slots * k)
        shape = shape.cut(slot)
    doc, base = design("Geneva")
    wheel = solid(doc, "Wheel", shape)
    # the arm under the wheel, its pin up through the slot; drawn away from the wheel
    arm = Part.makeBox(crank_r + 5, 6, 1.5, V(0, -3, -1.8)).fuse(
        Part.makeCylinder(pin, 7.5, V(crank_r, 0, -1.8))
    )
    crank = solid(doc, "Crank", arm.removeSplitter(), V(centre, 0, 0))
    turn = hinge(doc, crank, base, V(centre, 0, 0))
    hinge(doc, wheel, base, V())
    contact_on(doc, crank, wheel)
    return doc, crank, wheel, turn


def geneva_turns():
    joints = J()
    _doc, crank, wheel, turn = geneva()
    path = joints.loop_path(turn)
    joints.drive(turn, angle=5.0)
    sign = 1.0 if turned(crank) > 0 else -1.0
    joints.drive(turn, angle=0.0)
    began, worst, wrong = work_clock.start(), 0.0, []
    r, c = 50 * math.sin(math.pi / 4), 50.0
    for angle in range(5, 361, 5):
        path.go(sign * angle, None)
        t = math.radians(angle)
        # the pin's direction seen from the wheel's centre, while it is in the slot (135..225)
        pin = math.degrees(math.atan2(r * math.sin(t), c + r * math.cos(t)))
        now = turned(wheel)
        worst = max(worst, apart(crank, wheel))
        if angle <= 130 and abs(now) > 0.01:
            wrong.append((angle, now, 0))
        if 145 <= angle <= 215 and abs(now - (pin - 45)) > 0.6:
            wrong.append((angle, now, pin - 45))
        if angle >= 230 and abs(now + 90) > 0.6:
            wrong.append((angle, now, -90))
    took = work_clock.since(began)
    check("geneva: a turn of the crank turns the wheel a quarter", not wrong, wrong[:6])
    check("geneva: the pin never runs into the wheel", worst < 1e-4, worst)
    check("geneva: the crank came round", abs(joints.value(turn)[0] - sign * 360) < 1e-3)
    check("geneva: a step of 5 degrees takes less than 0.1 s", took / 72 < 0.1, took / 72)


def cam_and_spring():
    """An eccentric disc lifts a flat follower with a spring (its joint's Rest far below): it
    stands at 10 + 4 sin(angle), up and down again."""
    joints = J()
    doc, base = design()
    cam = solid(doc, "Cam", Part.makeCylinder(10, 6, V(4, 0, 0)))
    follower = solid(doc, "Follower", Part.makeBox(50, 8, 6, V(-25, 0, 0)), V(0, 11, 0))
    turn = hinge(doc, cam, base, V())
    slide = rail(doc, follower, base, "y")
    now = joints.value(slide)[1]
    joints.drive(slide, slide=now + 1.0)
    down = 1.0 if follower.Placement.Base.y < 11 else -1.0
    joints.drive(slide, slide=now)
    contact_on(doc, cam, follower)
    joints.set_limits(slide, slide={"min": None, "max": None, "rest": now + 60.0 * down})
    path = joints.loop_path(turn)
    wrong = []
    for angle in range(0, 721, 15):
        path.go(float(angle), None)
        want = 10 + 4 * math.sin(math.radians(turned(cam)))
        if abs(follower.Placement.Base.y - want) > 0.02:
            wrong.append((angle, follower.Placement.Base.y, want))
    check("cam: a follower with a spring rides up and down", not wrong, wrong[:5])


def ratchet():
    """A pawl with a spring lets a ratchet wheel turn one way, clicks over its teeth and stops it
    the other way."""
    joints = J()
    doc, base = design()
    teeth, count = [], 12
    for k in range(count):  # a tooth: 16 mm at the root, 20 at the tip, its steep side radial
        a = math.radians(360.0 / count * k)
        teeth += [
            V(20 * math.cos(a), 20 * math.sin(a), 0),
            V(16 * math.cos(a), 16 * math.sin(a), 0),
        ]
    wheel = solid(doc, "Wheel", Part.Face(Part.makePolygon(teeth + teeth[:1])).extrude(V(0, 0, 6)))
    # the pawl leans from its pivot at (-30, 24) into the notch left of the steep side at x = 0
    outline = [(-0.3, 16.9), (-0.3, 20), (-30, 27), (-33, 23), (-6, 19.5), (-0.3, 16.9)]
    pawl = solid(
        doc,
        "Pawl",
        Part.Face(Part.makePolygon([V(x, y, 0) for x, y in outline])).extrude(V(0, 0, 6)),
    )
    turn = hinge(doc, wheel, base, V())
    swing = hinge(doc, pawl, base, V(-30, 24, 0))
    contact_on(doc, wheel, pawl)
    joints.drive(swing, angle=5.0)
    down = 1.0 if joints.part_shape(pawl).BoundBox.YMin < 16.9 else -1.0
    joints.drive(swing, angle=0.0)
    joints.set_limits(swing, angle={"min": None, "max": None, "rest": 40.0 * down})
    path = joints.loop_path(turn)
    joints.drive(turn, angle=1.0)
    plus = 1.0 if turned(wheel) > 0 else -1.0
    joints.drive(turn, angle=0.0)
    seen = {}
    for name, way in (("one way", 1.0), ("the other", -1.0)):
        begin = turned(wheel)
        lifts, last = [], None
        for k in range(1, 31):
            path.go(joints.value(turn)[0] + plus * way * 3.0, None)
            lifts.append(joints.value(swing)[0])
            last = turned(wheel)
        seen[name] = (round(last - begin, 1), round(max(lifts) - min(lifts), 2))
    free = [n for n, (gone, _l) in seen.items() if abs((abs(gone) % 360) - 90) < 0.5]
    # (held: it was clicked on to a notch's start, so it can turn back 30 degrees at the most)
    held = [n for n, (gone, _l) in seen.items() if abs(gone) < 30.5]
    check(
        "ratchet: it turns one way and is held the other", len(free) == 1 and len(held) == 1, seen
    )
    check("ratchet: nothing overlaps", apart(wheel, pawl) < 1e-4)


def study_of_a_geneva():
    """A motion study of the crank, two turns: the wheel goes on a quarter with each; looked at out
    of order it is the same."""
    from fission180 import contact

    joints = J()
    doc, _crank, wheel, turn = geneva()
    joints.drive(turn, angle=5.0)
    sign = 1.0 if turned(_crank) > 0 else -1.0
    joints.drive(turn, angle=0.0)
    data = {"joints": [turn.Name], "keys": {turn.Name: [[0, 0.0], [100, sign * 720.0]]}}
    began = work_clock.start()
    run = contact.StudyRun(doc, data, joints.placements(doc))
    seen = []
    for step in (100, 50, 25, 100, 10.5):
        run.pose(step)
        seen.append(round(turned(wheel) % 360, 1))
    want = [180, 270, 315, 180, 0]  # (at step 25 the crank is half way through: 45 degrees)
    good = all(min(abs(a - b), 360 - abs(a - b)) < 0.7 for a, b in zip(seen, want))
    check("study: the wheel goes on with each turn, in any order", good, (seen, want))
    took = work_clock.since(began)
    check("study: two turns in less than 6 s", took < 6.0, took)


def springs_come_back():
    """A sprung block pushed aside comes back when the finger is let go, and pushes the finger
    back too when it has nothing else to do."""
    joints = J()
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(30, -7, 0))
    rail(doc, finger, base, "x")
    slide = rail(doc, block, base, "x")
    contact_on(doc, finger, block)
    joints.set_limits(slide, slide={"min": None, "max": None, "rest": joints.value(slide)[1]})
    drag = Drag(finger, V(5, 3, 6))
    drag.to(V(35, 3, 6))
    check("spring: pushed to 50", abs(block.Placement.Base.x - 50) < 0.03, block.Placement.Base.x)
    drag.to(V(20, 3, 6))
    check(
        "spring: it follows the finger back",
        abs(block.Placement.Base.x - 35) < 0.03,
        block.Placement.Base.x,
    )
    drag.drop()
    check(
        "spring: let go, it pushes the finger out of its way",
        abs(block.Placement.Base.x - 30) < 0.03 and abs(finger.Placement.Base.x - 10) < 0.03,
        (block.Placement.Base.x, finger.Placement.Base.x),
    )


def across_two_planes():
    """A bar turning about Z pushes a lever that turns about X: no plane holds both, so the kernel
    compares the faces."""
    joints = J()
    doc, base = design()
    bar = solid(doc, "Bar", Part.makeBox(60, 8, 8, V(0, -4, 0)))
    lever = solid(doc, "Lever", Part.makeBox(6, 6, 60, V(40, 20, -30)))
    hinge(doc, bar, base, V())
    # the lever hangs on an axle along X at (43, 23, 40)
    axle = solid(doc, "Axle", Part.makeCylinder(1, 5, V(60, 23, 40), V(1, 0, 0)))
    doc.recompute()
    joints.ground(axle)
    end = next(
        "Face%d" % i for i, f in enumerate(axle.Shape.Faces, 1) if abs(f.CenterOfMass.x - 60) < 1e-6
    )
    pick = joints.Pick(axle, axle, end)
    snap = joints.snap_candidates(pick)[0]
    swing = joints.create_as_built_joint(doc, "revolute", lever, axle, pick, snap)
    contact_on(doc, bar, lever)
    drag = Drag(bar, V(55, 0, 8))
    for angle in (5, 10, 15, 20, 25, 30, 35, 40):
        t = math.radians(angle)
        drag.to(V(55 * math.cos(t), 55 * math.sin(t), 8))
    check("two planes: the bar goes with the mouse", abs(turned(bar) - 40) < 0.05, turned(bar))
    check("two planes: the lever is pushed aside", abs(joints.value(swing)[0]) > 5)
    check("two planes: nothing overlaps", apart(bar, lever) < 1e-3, apart(bar, lever))
    check("two planes: a move takes less than 1 s", drag.slowest < 1.0, drag.slowest)


def drawn_into_each_other():
    """Parts that overlap from the start: contact cannot count, and that is said."""
    from fission180 import contact, mechanism

    joints = J()
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(15, -7, 0))
    drive = rail(doc, finger, base, "x")
    rail(doc, block, base, "x")
    contact_on(doc, finger, block)
    watch = mechanism.Path(drive, pairs=None).mech.watch
    said = contact.ignored_text(watch)
    check("overlapping: it is said", "Finger and Block already overlap" in said, said)
    _angle, slide, hit = joints.drive_until_contact(drive, slide=joints.value(drive)[1] + 9)
    check("overlapping: the joint moves freely", hit is None and slide is not None, hit)


CASES = (pushed_block, flush_block, corner_on_corner, geneva_turns, cam_and_spring, ratchet)
CASES += (study_of_a_geneva, springs_come_back, across_two_planes, drawn_into_each_other)


def main(only=None):
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        began = time.time()
        try:
            case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        print("pushing time %s %.1f s" % (case.__name__, time.time() - began), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("pushing done %d" % COUNT[0], flush=True)
