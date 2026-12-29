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
#: what the cases run as in a big design, in space, may be off: triangles instead of outlines (mm more
#: that curved parts may stand apart, times as long)
LOOSE, TIMES = [0.0], [1.0]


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
    check("geneva: a step of 5 degrees takes less than 0.1 s", took / 72 < 0.1 * TIMES[0], took / 72)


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
        if abs(follower.Placement.Base.y - want) > 0.02 + LOOSE[0]:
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
    check("study: two turns in less than 6 s", took < 6.0 * TIMES[0], took)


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
    ends = []
    for way in ((5, 10, 15, 20, 25, 30, 35, 40), (40,)):  # (the pointer may also be there at once)
        for angle in way:
            t = math.radians(angle)
            drag.to(V(55 * math.cos(t), 55 * math.sin(t), 8))
        check("two planes: the bar goes with the mouse", abs(turned(bar) - 40) < 0.05, (way, turned(bar)))
        check("two planes: the lever is pushed aside", abs(joints.value(swing)[0]) > 5, way)
        check("two planes: nothing overlaps", apart(bar, lever) < 1e-3, apart(bar, lever))
        ends.append(joints.value(swing)[0])
        if len(way) > 1:
            slowest = drag.slowest
            drag.session.cancel()
            drag = Drag(bar, V(55, 0, 8))
    check("two planes: at once or step by step, the same", abs(ends[0] - ends[1]) < 0.05, ends)
    check("two planes: a move takes less than 1 s", slowest < 1.0, slowest)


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
    path = mechanism.Path(drive, pairs=None)
    if path.mech.watch.later:  # (a big design finds out as they begin to move)
        path.go(None, joints.value(drive)[1] + 1)
    said = contact.ignored_text(path.mech.watch)
    check("overlapping: it is said", "Finger and Block already overlap" in said, said)
    _angle, slide, hit = joints.drive_until_contact(drive, slide=joints.value(drive)[1] + 9)
    check("overlapping: the joint moves freely", hit is None and slide is not None, hit)


# -- big designs: contact.MANY faces and more ------------------------------------------------------
class big:
    """The next moves are treated as those of a design with thousands of faces, however long they
    take (a busy machine); `space`: parts are not taken for ones that move in one plane."""

    KERNEL = (("Bumpers", "_look_at"), ("Bumpers", "_faces"), ("Watcher", "_meet"), ("Watcher", "_drawn"))

    def __init__(self, space=True, clock=None):
        self.space, self.clock, self.asked, self.kernel = space, clock, set(), []

    def __enter__(self):
        from fission180 import contact

        self.contact = contact
        self.many, contact.MANY[0] = contact.MANY[0], -1
        self.time = contact.CLOCK[0]
        contact.CLOCK[0] = self.clock or self.time
        self.was = [(c, n, getattr(getattr(contact, c), n)) for c, n in self.KERNEL]
        self.was += [("Bumpers", "__init__", contact.Bumpers.__init__)]
        self.was += [("Watcher", "spots", contact.Watcher.spots)]
        begin, spots, space = contact.Bumpers.__init__, contact.Watcher.spots, self.space

        def __init__(bumpers, watch, places, body_of, axis=None):
            begin(bumpers, watch, places, body_of, None if space else axis)

        def counted(watch, pairs, seen, *near):
            self.asked |= {frozenset(p.Label for p in pair) for pair in pairs}
            return spots(watch, pairs, seen, *near)

        def heard(name, function):
            def run(*args, **more):
                self.kernel.append(name)
                return function(*args, **more)

            return run

        for owner, name, function in self.was:
            setattr(getattr(contact, owner), name, heard(name, function))
        contact.Bumpers.__init__, contact.Watcher.spots = __init__, counted
        return self

    def __exit__(self, *_exc):
        for owner, name, function in self.was:
            setattr(getattr(self.contact, owner), name, function)
        self.contact.MANY[0], self.contact.CLOCK[0] = self.many, self.time


def finger_and_block():
    """A finger between two guides, a block it pushes from 10 mm on, and beside them pairs that
    nobody touches."""
    joints = J()
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(30, -7, 0))
    rail(doc, finger, base, "x")
    rail(doc, block, base, "x")
    for y in (-2.5, 6.5):
        joints.ground(solid(doc, "Guide", Part.makeBox(20, 2, 6), V(0, y, 0)))
    for k in range(3):
        rest = solid(doc, "Rest%d" % k, Part.makeBox(12, 12, 6), V(-120 + 30 * k, 80, 0))
        joints.ground(rest)
        idle = solid(doc, "Idle%d" % k, Part.makeCylinder(4, 9), V(-120 + 30 * k, 80, 0))
        rail(doc, idle, base, "x")
    joints.solve(doc)
    joints.set_contact_mode(doc, "all")
    return doc, finger, block


def right(finger, block):
    return (
        abs(finger.Placement.Base.x - 25) < 0.02 and abs(block.Placement.Base.x - 45) < 0.02,
        (finger.Placement.Base.x, block.Placement.Base.x),
    )


def big_only_what_moves():
    """Only parts that move against each other are looked at."""
    doc, finger, block = finger_and_block()
    with big() as seen:
        drag = Drag(finger, V(5, 3, 6))
        drag.to(V(30, 3, 6))
        check("big: the block goes as far as it is pushed", *right(finger, block))
        pairs = [sorted(pair) for pair in seen.asked]
        idle = [p for p in pairs if not {"Finger", "Block"} & set(p)]
        check("big: what stands still is not looked at", pairs and not idle, idle)
        check("big: the kernel measures nothing", not seen.kernel, seen.kernel[:5])
        skins = [solid._skin for (_doc, _part), (_stamp, solid) in seen.contact._READ.items() if solid._skin]
        read = [skin.part.Label for skin in skins if skin.own._faces is not None or skin.own._ways is not None]
        check("big: ... and no part is taken apart into its faces", skins and not read, (len(skins), read))
        drag.drop()


def lives(session, *does):
    """What the window hears while `session` finds out what is in the way: does[n]() the n-th time.
    -> the times it was asked."""
    heard = []

    def events():
        heard.append(session.waits is not None)
        if len(heard) <= len(does):
            does[len(heard) - 1]()

    session._events = events
    return heard


def big_a_little_at_a_time():
    """What is in the way is found out with the window alive: the parts come to the pointer then, also
    when the button comes up before; Esc calls it off."""
    from fission180 import contact, joints_drag

    slice_, joints_drag.SLICE = joints_drag.SLICE, 0.0
    try:
        doc, finger, block = finger_and_block()
        with big():
            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(30, 3, 6))
            waits = drag.session.waits is not None and finger.Placement.Base.x == 0
            check("bit by bit: it waits, and nothing went anywhere unseen", waits, finger.Placement.Base.x)
            places = []
            heard = lives(drag.session, *[lambda: places.append(finger.Placement.Base.x)] * 5)
            drag.session._go_on()
            check("bit by bit: ...the window lives meanwhile", len(heard) > 5 and all(heard), len(heard))
            check("bit by bit: ...and shows no place before it is known", not any(places), places)
            check("bit by bit: ...then they are where the pointer is", *right(finger, block))
            drag.drop()
            doc.undo()
            contact._READ.clear()  # (as if it was the first one)
            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(30, 3, 6))
            waits = drag.session.waits is not None
            drag.drop()
            good, seen = right(finger, block)
            check("bit by bit: let go before, they go there too", waits and good, (waits, seen))
            doc.undo()

            contact._READ.clear()  # the pointer goes on meanwhile: one after the other
            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(18, 3, 6))
            lives(drag.session, lambda: drag.to(V(20, 3, 6)), lambda: drag.to(V(30, 3, 6)))
            drag.session._go_on()
            check("bit by bit: they come after a pointer that moves on", *right(finger, block))
            drag.drop()
            doc.undo()

            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(30, 3, 6))
            drag.session.cancel()
            drag.session._go_on()
            check("bit by bit: Esc calls it off", abs(finger.Placement.Base.x) < 1e-6)

            contact._READ.clear()
            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(30, 3, 6))
            heard = lives(drag.session, lambda: None, drag.session.cancel, drag.session.finish)
            drag.session._go_on()
            ended = drag.session.done and joints_drag.active() is None and not doc.HasPendingTransaction
            check("bit by bit: Esc in the middle, nothing more is looked at", len(heard) == 2, len(heard))
            check("bit by bit: ...and all is as before", ended and abs(finger.Placement.Base.x) < 1e-6)

            contact._READ.clear()
            drag = Drag(finger, V(5, 3, 6))
            drag.to(V(30, 3, 6))
            asked, look = [], drag.session.whole.go

            def fails(*args, **kw):
                asked.append(1)
                raise ValueError("a test: this look goes wrong")

            waits, drag.session.whole.go = drag.session.waits is not None, fails
            for _ in range(5):
                drag.session._go_on()
            drag.session.whole.go = look
            check("bit by bit: what goes wrong is not asked for ever", waits and len(asked) == 1, asked)
            drag.session.cancel()
    finally:
        joints_drag.SLICE = slice_


def big_again():
    """What was found of two parts is kept from one drag to the next: only parts that stand to each
    other as they never did before are measured."""
    from fission180 import contact_mesh

    doc, finger, block = finger_and_block()
    measured, spots = [], contact_mesh.spots

    def counted(asked, near, breathe=None):
        measured.append(len(asked))
        return spots(asked, near, breathe)

    contact_mesh.spots = counted
    try:
        with big():
            many = []
            for _ in range(2):
                drag = Drag(finger, V(5, 3, 6))
                drag.to(V(20, 3, 6))
                drag.drop()
                check("again: it goes there", abs(finger.Placement.Base.x - 15) < 1e-6)
                doc.undo()
                many.append(len(measured))
            check("again: the same drag once more measures nothing", many[0] == many[1] > 0, many)
    finally:
        contact_mesh.spots = spots


def big_there_and_back():
    """A finger drawn touching a stop behind it is pushed on to a block, let go there, and dragged back:
    it comes home to where it touched the stop, and without looking for long."""
    from fission180 import contact_mesh, joints_drag

    joints = J()
    doc, base = design()
    # (the stop is round where it touches: what triangles say of it may be wrong a little)
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    stop = solid(doc, "Stop", Part.makeCylinder(5, 6), V(-5, 3, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(20.6, -7, 0))
    joints.ground(stop)
    joints.ground(block)
    rail(doc, finger, base, "x")
    joints.solve(doc)
    joints.set_contact_mode(doc, "all")
    measured, spots = [], contact_mesh.spots

    def counted(asked, near, breathe=None):
        measured.append(len(asked))
        return spots(asked, near, breathe)

    contact_mesh.spots = counted
    slice_, joints_drag.SLICE = joints_drag.SLICE, 1e9
    try:
        with big():
            for turn in range(2):
                drag = Drag(finger, V(5, 3, 6))
                drag.to(V(9, 3, 6))
                drag.drop()
                x = finger.Placement.Base.x
                check("there and back: it goes to the block", 0.55 < x < 0.6, (turn, x))
                measured.clear()
                drag = Drag(finger, V(5 + x, 3, 6))
                drag.to(V(3, 3, 6))
                drag.drop()
                x = finger.Placement.Base.x
                check("there and back: it comes home to the stop", abs(x) < 0.02, (turn, x))
                check("there and back: it does not look for long", len(measured) < 60, len(measured))
    finally:
        contact_mesh.spots, joints_drag.SLICE = spots, slice_


def big_alone():
    """A part no joint holds, dragged between others in a big design: it stops where it touches, and
    what is in its way is found out a little at a time too."""
    from fission180 import joints_drag

    joints, slice_ = J(), joints_drag.SLICE
    doc, base = design()
    block = solid(doc, "Block", Part.makeBox(10, 10, 6), V(0, 0, 0))
    for y in (-10, 9, 30):  # (one it touches, one it is drawn into, one far off)
        joints.ground(solid(doc, "Post", Part.makeBox(30, 10, 6), V(-10, y, 0)))
    wall = solid(doc, "Wall", Part.makeBox(5, 60, 6), V(40, -20, 0))
    joints.ground(wall)
    joints.solve(doc)
    joints.set_contact_mode(doc, "all")
    joints_drag.SLICE = 0.0
    try:
        with big():
            drag = Drag(block, V(5, 5, 6))
            drag.to(V(60, 5, 6))
            waits = drag.session.waits is not None and abs(block.Placement.Base.x) < 1e-6
            check("alone: it waits where it was", waits, block.Placement.Base.x)
            places = []
            lives(drag.session, *[lambda: places.append(block.Placement.Base.x)] * 9)
            drag.session._go_on()
            check("alone: it is not shown where it only tries", places and max(places) < 1e-6, places)
            x = block.Placement.Base.x
            check("alone: it stops at the wall", abs(x - 30) < 0.02, x)
            check("alone: what it was drawn into is said", len(drag.session.contact.ignored) == 1)
            drag.drop()
    finally:
        joints_drag.SLICE = slice_


def egg(middle, sizes):
    """A sculpted (B-spline) solid."""
    m = App.Matrix()
    m.scale(*sizes)
    shape = Part.makeSphere(1.0).transformGeometry(m)
    shape.translate(middle)
    return Part.makeSolid(Part.makeShell(shape.Faces))


def big_ready():
    """What contact_ahead found out while nobody dragged: the drag asks the same, gets the same and works
    nothing of it out again; also when it came in the middle. Parts held together are not looked at."""
    from fission180 import contact, contact_ahead, contact_mesh, joints_drag

    joints, slice_ = J(), joints_drag.SLICE
    doc, base = design()
    block = solid(doc, "Block", Part.makeBox(10, 10, 6), V(0, 0, 0))
    still = [solid(doc, "Post", Part.makeBox(30, 10, 6), V(-10, y, 0)) for y in (-10, 9, 30)]
    still.append(solid(doc, "Wall", Part.makeBox(5, 60, 6), V(40, -20, 0)))
    still.append(solid(doc, "Round", egg(V(33, 5, 3), (4, 3, 3)), V(0, 0, 0)))
    for part in still:  # (the wall and the last post touch, the first two are near the block)
        joints.ground(part)
    joints.solve(doc)
    joints.set_contact_mode(doc, "all")
    counts, was = {}, {}

    def counted(owner, name):
        was[owner, name] = work = getattr(owner, name)

        def call(*args):
            counts[name] = counts.get(name, 0) + 1
            return work(*args)

        setattr(owner, name, call)

    def dragged():
        counts.clear()
        drag = Drag(block, V(5, 5, 6))
        drag.to(V(60, 5, 6))
        watch = drag.session.contact
        room = [[(b.part.Name, sorted(t.items())) for b, t in s.touched.items()] for s in watch.solids.values()]
        said = tuple(block.Placement.Base), [(a.Name, b.Name) for a, b in watch.ignored], room
        drag.drop()
        doc.undo()
        return said, dict(counts)

    joints_drag.SLICE = 1e9
    for owner, name in ((contact_mesh.Net, "reading"), (contact_mesh, "crossing"), (contact_mesh, "looking")):
        counted(owner, name)
    try:
        with big():
            contact._READ.clear()
            plain, asked = dragged()
            check("ready: (the drag alone works it out)", asked["reading"] == 4 and asked["crossing"] == 2, asked)
            contact._READ.clear()
            counts.clear()
            stops = sum(1 for _ in contact_ahead.steps(doc))
            check("ready: only what can meet is looked at", counts["crossing"] == 2, counts)
            check("ready: all parts are read", counts["reading"] == 7, counts)
            solids = [kept[1] for kept in contact._READ.values()]
            check("ready: nothing is decided yet", not any(len(s.drawn_net) or len(s.touched) for s in solids))
            found, asked = dragged()
            check("ready: the drag ends the same", found == plain, (found, plain))
            check("ready: it reads nothing again", not asked.get("reading") and not asked.get("crossing"), asked)
            counts.clear()
            list(contact_ahead.steps(doc))
            check("ready: nothing is left to do", not counts, counts)
            for stop in (1, 8, stops // 4, stops // 2):
                contact._READ.clear()
                counts.clear()
                ahead = contact_ahead.steps(doc)
                for _ in range(stop):
                    next(ahead)
                begun = counts.get("reading", 0)
                found, asked = dragged()
                check("ready: the same from the middle", found == plain, (stop, found, plain))
                check("ready: each part is read once", begun + asked.get("reading", 0) == 4, (begun, asked))
                for _ in ahead:
                    pass
            block.Placement.Base = V(0, 0, 0.5)
            contact._READ.clear()
            plain, _asked = dragged()
            block.Placement.Base = V(0, 0, 0)
            contact._READ.clear()
            list(contact_ahead.steps(doc))
            block.Placement.Base = V(0, 0, 0.5)
            found, asked = dragged()
            check("ready: moved since, it is looked at anew", found == plain and asked["crossing"] >= 1, asked)
        contact._READ.clear()
        counts.clear()
        list(contact_ahead.steps(doc))
        check("ready: a small design needs none of it", not counts, counts)
        joints.set_contact_mode(doc, "off")
        with big():
            check("ready: nor does contact that is off", not list(contact_ahead.steps(doc)))
    finally:
        joints_drag.SLICE = slice_
        for (owner, name), work in was.items():
            setattr(owner, name, work)


def big_same_place():
    """The same drag ends at the same place, held, let go at once or on a machine that is slow; and
    that is where the sculpted parts touch, to what their triangles leave open."""
    from fission180 import contact_mesh, joints_drag

    joints, slice_ = J(), joints_drag.SLICE
    nose, stone = egg(V(0, 0, 0), (9, 6, 5)), egg(V(40, 5, 1), (7, 8, 6))
    low, high = 0.0, 40.0  # (where the kernel says that they touch)
    for _ in range(40):
        x = 0.5 * (low + high)
        there = nose.copy()
        there.translate(V(x, 0, 0))
        low, high = (x, high) if there.distToShape(stone)[0] > 1e-6 else (low, x)
    ticks = [0.0]

    def slow():
        ticks[0] += 1.0
        return ticks[0]

    for held_by in ("a joint", "nothing"):
        ends = {}
        for name, clock, wait, many in (
            ("held", None, True, 8),
            ("at one go", None, True, 1),
            ("let go at once", None, False, 1),
            ("on a slow machine", slow, True, 8),
            ("let go there", slow, False, 3),
        ):
            doc, base = design()
            finger = solid(doc, "Finger", nose, V(0, 0, 0))
            joints.ground(solid(doc, "Stone", stone, V(0, 0, 0)))
            if held_by == "a joint":
                rail(doc, finger, base, "x")
            joints.solve(doc)
            joints.set_contact_mode(doc, "all")
            joints_drag.SLICE = 0.0 if clock or not wait else slice_
            try:
                with big(clock=clock) as seen:
                    drag = Drag(finger, V(0, 0, 5))
                    for k in range(many):
                        drag.to(V(60.0 * (k + 1) / many, 0, 5))
                        if wait:
                            drag.session._go_on()
                    drag.drop()
                    check("same place: the kernel is not asked", not seen.kernel, seen.kernel[:5])
            finally:
                joints_drag.SLICE = slice_
            ends[name] = finger.Placement.Base.x
            App.closeDocument(doc.Name)
        apart = max(ends.values()) - min(ends.values())
        check("same place: held by %s, however it is dragged" % held_by, apart < 1e-3, ends)
        off = [low - x for x in ends.values()]
        # (it comes at the stone on the slant: a little more along the way than between the two)
        check(
            "same place: held by %s, where they touch" % held_by,
            min(off) > 0.0 and max(off) < 2.2 * contact_mesh.FINE * 1.4,
            (ends, low),
        )


CASES = (pushed_block, flush_block, corner_on_corner, geneva_turns, cam_and_spring, ratchet)
CASES += (study_of_a_geneva, springs_come_back, across_two_planes, drawn_into_each_other)
BIG = (big_only_what_moves, big_a_little_at_a_time, big_again, big_there_and_back)
def big_called_off():
    """Drive Joints and a motion study in a big design, stopped while it is found out what is in the way
    (Cancel in the window of contact_progress.moving): nothing has moved, and asked again everything goes
    where it goes when nobody stops it."""
    from fission180 import contact, contact_progress

    joints, plain = J(), contact_progress._Moving
    doc, base = design()
    finger = solid(doc, "Finger", Part.makeBox(20, 6, 6), V(0, 0, 0))
    block = solid(doc, "Block", Part.makeBox(10, 20, 6), V(30, -7, 0))
    drives = rail(doc, finger, base, "x")
    rail(doc, block, base, "x")
    contact_on(doc, finger, block)
    before = joints.placements(doc)
    calls = {"n": 0, "at": None, "moved": 0}

    def lives(what, done, whole):
        calls["n"] += 1
        if calls["n"] == calls["at"]:
            raise contact.CalledOff(what, done, whole)

    def drive():
        path = joints.loop_path(drives)
        try:
            path.go(None, 25.0)
        except contact.CalledOff:
            if joints.placements(doc) != before:
                calls["moved"] += 1
            path.go(None, 25.0)

    def study():
        data = {"joints": [drives.Name], "keys": {drives.Name: [[0, 0.0], [20, 25.0]]}}
        run = contact.StudyRun(doc, data, joints.placements(doc))
        for step in (7, 20):
            stood = joints.placements(doc)
            try:
                run.pose(step)
            except contact.CalledOff as exc:
                if joints.placements(doc) != stood or "stay where they were" not in str(exc):
                    calls["moved"] += 1
                run.pose(step)

    def ends(work, at):
        contact._READ.clear()
        calls.update(n=0, at=at, moved=0)
        work()
        there = finger.Placement.Base.x, block.Placement.Base.x
        joints.apply_placements(doc, before)
        return there

    contact_progress._Moving = lambda slice=None, step=None: plain(0.0, lives)
    try:
        with big():
            for name, work in (("drive", drive), ("study", study)):
                free = ends(work, None)
                asked = calls["n"]
                check("called off, %s: the window lives on the way" % name, asked > 8, asked)
                for at in (1, asked // 3, asked // 2, asked - 1):
                    there = ends(work, at)
                    check("called off, %s at %d: nothing moved" % (name, at), calls["moved"] == 0)
                    same = max(abs(a - b) for a, b in zip(there, free)) < 0.02
                    check("called off, %s at %d: then it goes there" % (name, at), same, (there, free))
            good = abs(abs(free[0]) - 25) < 0.02 and abs(free[1] - free[0] - 20) < 0.06
            check("called off: the block was pushed", good, free)
    finally:
        contact_progress._Moving = plain
    check("called off: nothing is left of it", contact_progress._GOING[0] is None and not contact_progress.busy())


def big_up_against():
    """A joint with one way to go that comes up against a part: the parts are not looked at back from
    there to see whether that leads on, each look takes long in a big design."""
    from fission180 import contact

    joints = J()
    doc, base = design()
    finger = solid(doc, "Finger", egg(V(0, 0, 0), (9, 6, 5)), V(0, 0, 0))
    joints.ground(solid(doc, "Stone", egg(V(40, 5, 1), (7, 8, 6)), V(0, 0, 0)))
    drives = rail(doc, finger, base, "x")
    joints.solve(doc)
    joints.set_contact_mode(doc, "all")
    places, look = [], contact.Bumpers.look

    def looked(self, poses):
        places.append(self.places(poses)[finger.Name].Base.x)
        return look(self, poses)

    contact.Bumpers.look = looked
    try:
        with big():
            joints.loop_path(drives).go(None, 60.0)
    finally:
        contact.Bumpers.look = look
    x = finger.Placement.Base.x
    check("up against: it stops at the stone", 22.0 < x < 26.0, x)
    back = max(a - b for a, b in zip(places, places[1:]))
    check("up against: nothing is looked at behind it", back < 0.1, (back, [round(p, 2) for p in places]))


BIG += (big_alone, big_called_off, big_ready, big_same_place, big_up_against)


def main(only=None):
    from fission180 import joints_drag

    slice_ = joints_drag.SLICE
    runs = [(case, None) for case in CASES + BIG]
    # (the same places in a big design, where parts are looked at as they begin to move)
    runs += [(case, False) for case in CASES]
    runs += [(case, True) for case in CASES]
    for case, space in runs:
        if only and case.__name__ not in only:
            continue
        began = time.time()
        joints_drag.SLICE = 1e9  # (no timer comes here, and no clock decides; some set their own)
        if space is not None:
            print("pushing as in a big design%s" % (", in space" if space else ""), flush=True)
        try:
            if space is None:
                case()
            else:
                LOOSE[0], TIMES[0] = (0.05, 5.0) if space else (0.0, 1.0)
                with big(space):
                    case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        LOOSE[0], TIMES[0], joints_drag.SLICE = 0.0, 1.0, slice_
        print("pushing time %s %.1f s" % (case.__name__, time.time() - began), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("pushing done %d" % COUNT[0], flush=True)
