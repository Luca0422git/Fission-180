# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole mechanisms dragged, in real FreeCAD without a window (fission180/mechanism.py,
mechanism_core.py, joints_drag.DragSession with a stand-in for the 3D view).

    freecadcmd -c "from Fission180Tests.headless import mechanism_check as c; c.main()"

Prints "mechanism OK|BAD <check> <detail>" and "mechanism done <count>".
Fission180Tests/unit/test_mechanism_freecad.py runs it."""

import math
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless import work_clock
from Fission180Tests.headless.assembly_hunt_check import bar, bottom_hole, boxes, joined, pick
from Fission180Tests.headless.joints_reach_check import (
    apart,
    linkage,
    three_linked,
    turn_of,
)

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("mechanism %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)


class Eye:
    """The 3D view seen from above (or along `down`), 0.01 mm to a pixel."""

    def __init__(self, right=V(1, 0, 0), up=V(0, 1, 0)):
        self.right, self.up = right, up

    def getViewDirection(self):
        return self.up.cross(self.right)

    def getCameraType(self):
        return "Orthographic"

    def getPoint(self, x, y):
        return self.right * (x / 100.0) + self.up * (y / 100.0)

    def devicePixelRatioF(self):
        return 1.0

    def height(self):
        return 0


class Pixel:
    def __init__(self, eye, point):
        self._x, self._y = point.dot(eye.right) * 100.0, -point.dot(eye.up) * 100.0

    def x(self):
        return self._x

    def y(self):
        return self._y


class Drag:
    """A component pressed at `grab` and dragged; to(point) moves the pointer over it."""

    def __init__(self, part, grab, eye=None):
        from fission180 import joints_drag

        self.eye = eye or Eye()
        self.part = part
        self.at = joints_of().global_placement(part).inverse().multVec(grab)
        self.session = joints_drag.DragSession(part.Document, self.eye, self.eye, part, grab)
        self.times = []

    def to(self, point):
        began = time.process_time()  # (its own work: not what a busy machine adds to it)
        self.session.follow(Pixel(self.eye, point))
        self.times.append(time.process_time() - began)
        return joints_of().global_placement(self.part).multVec(self.at)

    @property
    def slowest(self):
        """What the slow moves took: the third slowest of many. One or two stand out on a machine
        that does other things beside (65 ms among 50 of 20, on GitHub's, 2026-12-23): slow code
        is slow every time."""
        times = sorted(self.times, reverse=True)
        return times[2 if len(times) > 20 else 0] if times else 0.0

    def off(self, point):
        """How far the pressed point ends beside the pointer."""
        away = self.to(point) - point
        look = self.eye.getViewDirection()
        return (away - look * away.dot(look)).Length

    def drop(self):
        self.session.finish()
        from fission180 import joints_drag

        return joints_drag.last()


def joints_of():
    from fission180 import joints

    return joints


def part_called(doc, label):
    return [o for o in doc.Objects if o.Label == label][0]


def far_from(first, now):
    """The largest difference between two joints.placements."""
    return max(
        abs(a - b)
        for name in first
        if name != joints_of().ANGLES_KEY
        for a, b in zip(first[name], now[name])
    )


def round_the(angle, radius, centre=V()):
    t = math.radians(angle)
    return centre + V(radius * math.cos(t), radius * math.sin(t), 0)


# -- the four-bar linkage --------------------------------------------------------------------------
def four_bar_by_its_crank():
    joints = joints_of()
    doc, made = linkage(60, 20, 50, 40, 60)
    crank = part_called(doc, "Crank")
    drag = Drag(crank, round_the(60, 20) + V(0, 0, 2))
    bad = []
    for angle in range(70, 60 + 721, 10):
        drag.to(round_the(angle, 20))
        if apart(turn_of(doc, "Crank"), angle) > 0.05 or joints.broken_joints(doc):
            bad.append((angle, turn_of(doc, "Crank")))
        stands = turn_of(doc, "Rocker")
        if not 93.58 < stands < 153.62:
            bad.append((angle, "rocker", stands))
    check("four-bar: the crank goes round twice, the rocker in its reach", not bad, bad[:5])
    check("four-bar: a move takes less than 60 ms", drag.slowest < 0.06, drag.slowest)
    last = drag.drop()
    check(
        "four-bar: the crank counts its two turns",
        abs(abs(joints.value(made[0])[0]) - 720.0) < 0.05,
        joints.value(made[0]),
    )
    check("four-bar: the drop says it moved", last["moved"] and last["kind"] == "mechanism", last)


def four_bar_by_its_rod():
    """The middle of the rod is pulled: the crank follows, and comes back where it was."""
    joints = joints_of()
    doc, _made = linkage(60, 20, 50, 40, 60)
    rod = part_called(doc, "Rod")
    start = joints.global_placement(rod).multVec(V(25, 0, 0))
    drag = Drag(rod, start)
    first = joints.placements(doc)
    drag.to(start + V(-15, -10, 0))
    check(
        "rod: pulled aside, the crank turns and nothing comes apart",
        apart(turn_of(doc, "Crank"), 60) > 10 and not joints.broken_joints(doc),
        turn_of(doc, "Crank"),
    )
    drag.to(start)
    check(
        "rod: back at the start everything stands as it did",
        far_from(first, joints.placements(doc)) < 1e-2,
        far_from(first, joints.placements(doc)),
    )
    drag.to(start + V(-15, -10, 0))
    drag.session.cancel()
    now = joints.placements(doc)
    check("rod: Esc puts everything back", far_from(first, now) < 1e-6, far_from(first, now))


def rocker_never_flips():
    joints = joints_of()
    doc, _made = linkage(60, 20, 50, 40, 60)
    rocker = part_called(doc, "Rocker")
    stands = turn_of(doc, "Rocker")
    hub = V(60, 0, 0)
    drag = Drag(rocker, round_the(stands, 40, hub))
    seen = []
    for angle in (100, 60, 0, -60, 60, 100, 130, 170, 200, 130, stands):
        drag.to(round_the(angle, 40, hub))
        seen.append(round(turn_of(doc, "Rocker"), 2))
    good = [100, 93.59, 93.59, 93.59, 93.59, 100, 130, 153.61, 153.61, 130, round(stands, 2)]
    check(
        "rocker pulled far past its reach stops there and comes back",
        all(apart(a, b) < 0.1 for a, b in zip(seen, good)),
        (seen, good),
    )
    check(
        "rocker: the crank is back where it stood",
        apart(turn_of(doc, "Crank"), 60) < 0.1,
        turn_of(doc, "Crank"),
    )
    check("rocker: the loop holds", not joints.broken_joints(doc))


def parallelogram():
    doc, _made = linkage(60, 40, 60, 40, 60)
    crank = part_called(doc, "Crank")
    drag, bad = Drag(crank, round_the(60, 40)), []
    for angle in range(67, 60 + 720, 7):
        drag.to(round_the(angle, 40))
        if apart(turn_of(doc, "Crank"), turn_of(doc, "Rocker")) > 0.05:
            bad.append((angle, turn_of(doc, "Crank"), turn_of(doc, "Rocker")))
    check("parallelogram: it stays one through two turns", not bad, bad[:4])


# -- the crank and slider --------------------------------------------------------------------------
def slider_crank(turned=90.0):
    """A crank of 20 and a rod of 50 push a block along X: (doc, parts, joints)."""
    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base, crank, rod = [bar(doc, n, t) for n, t in ((60, "Base"), (20, "Crank"), (50, "Rod"))]
    block = bar(doc, 20, "Block")
    pin = round_the(turned, 20)
    q = V(pin.x + math.sqrt(50**2 - pin.y**2), 0, 0)
    crank.Placement = App.Placement(V(0, 0, 2), App.Rotation(turned, 0, 0))
    lean = math.degrees(math.atan2(-pin.y, q.x - pin.x))
    rod.Placement = App.Placement(pin + V(0, 0, 4), App.Rotation(lean, 0, 0))
    block.Placement.Base = q + V(0, 0, 2)
    doc.recompute()
    joints.ground(base)
    side = [
        "Face%d" % i
        for i, f in enumerate(joints.geometry(block)[0].Faces, 1)
        if abs(f.CenterOfMass.x - 25) < 1e-6
    ][0]
    made = [
        joints.create_as_built_joint(doc, "revolute", one, other, *bottom_hole(one, 0))
        for one, other in ((crank, base), (rod, crank), (block, rod))
    ]
    made.append(joints.create_as_built_joint(doc, "slider", block, base, *pick(block, side)))
    joints.solve(doc)
    return doc, (base, crank, rod, block), made


def piston():
    joints = joints_of()
    doc, (_base, crank, _rod, block), _made = slider_crank()
    start = V(block.Placement.Base)
    drag, seen = Drag(block, start), []
    for x in (60, 69, 90, 200, 60, 40, 10, -50, 45.8257569):
        drag.to(V(x, 3, 0))
        seen.append(round(block.Placement.Base.x, 2))
    good = [60, 69, 70, 70, 60, 40, 30, 30, 45.83]
    check(
        "piston: it follows between 30 and 70 mm and stops there",
        all(abs(a - b) < 0.03 for a, b in zip(seen, good)),
        seen,
    )
    check(
        "piston: the crank stands as it did",
        apart(turn_of(doc, "Crank"), 90) < 0.1,
        turn_of(doc, "Crank"),
    )
    drag.drop()
    drag = Drag(crank, round_the(90, 20))
    for angle in range(100, 451, 10):
        drag.to(round_the(angle, 35))
        want = 20 * math.cos(math.radians(angle)) + math.sqrt(
            2500 - (20 * math.sin(math.radians(angle))) ** 2
        )
        if abs(block.Placement.Base.x - want) > 0.01:
            check("piston: cranked to %d" % angle, False, (block.Placement.Base.x, want))
            break
    else:
        check("piston: cranked round once it goes where the sums say", True)
    check("piston: nothing came apart", not joints.broken_joints(doc))


def piston_from_the_end():
    """The crank drawn in line with the rod: the piston still comes in when pulled."""
    doc, (_base, _crank, _rod, block), _made = slider_crank(0.0)
    drag = Drag(block, V(block.Placement.Base))
    drag.to(V(55, 0, 0))
    check(
        "piston at the end of its stroke comes in when pulled",
        abs(block.Placement.Base.x - 55) < 0.01,
        block.Placement.Base.x,
    )


# -- the robot arm ---------------------------------------------------------------------------------
def arm(limit=None):
    """Six bars of 30 in a chain, each turned 20 degrees back from the last, on a base."""
    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base = bar(doc, 30, "Base")
    base.Placement.Base = V(-30, 0, 0)
    doc.recompute()
    at, angle, last, bars, made = V(), 90.0, base, [], []
    for i in range(6):
        one = bar(doc, 30, "Arm %d" % (i + 1))
        one.Placement = App.Placement(at + V(0, 0, 2 * (i + 1)), App.Rotation(angle, 0, 0))
        bars.append(one)
        at, angle = at + round_the(angle, 30), angle - 20.0
    doc.recompute()
    joints.ground(base)
    for one in bars:
        made.append(joints.create_as_built_joint(doc, "revolute", one, last, *bottom_hole(one, 0)))
        last = one
        if limit is not None:
            joints.set_limits(made[-1], angle={"min": -limit, "max": limit, "rest": None})
    joints.solve(doc)
    return doc, bars, made, at


def robot_arm():
    joints = joints_of()
    doc, bars, made, tip = arm()
    first = joints.placements(doc)
    drag, off, jumps = Drag(bars[-1], tip), [], []
    was = [joints.value(j)[0] for j in made]
    for i in range(1, 41):  # the hand round a circle that starts and ends at the tip
        goal = tip + round_the(9 * i, 25) - V(25, 0, 0)
        off.append(drag.off(goal))
        now = [joints.value(j)[0] for j in made]
        jumps.append(max(abs(a - b) for a, b in zip(now, was)))
        was = now
    check("arm: the hand stays under the pointer", max(off) < 0.02, max(off))
    check("arm: no joint jumps on the way", max(jumps) < 12.0, max(jumps))
    check("arm: every joint takes part", all(abs(v) > 1e-3 for v in was) or max(jumps) > 0.5, was)
    now = joints.placements(doc)
    check(
        "arm: round and back it stands as it did",
        far_from(first, now) < 0.01,
        far_from(first, now),
    )
    drag.to(tip * 5.0)
    reach = (joints.global_placement(bars[-1]).multVec(V(30, 0, 0)) - V(0, 0, 12)).Length
    check("arm: pulled out of reach it stretches out", abs(reach - 180.0) < 0.2, reach)
    check("arm: and comes in again", drag.off(tip) < 0.02)
    check("arm: a move takes less than 60 ms", drag.slowest < 0.06, drag.slowest)
    drag.drop()


def arm_in_its_limits():
    joints = joints_of()
    doc, bars, made, tip = arm(15.0)
    drag, worst = Drag(bars[-1], tip), 0.0
    for goal in (tip + V(20, 0, 0), V(200, -100, 0), V(-200, 50, 0), tip):
        drag.to(goal)
        worst = max([worst] + [abs(joints.value(j)[0]) for j in made])
    check("arm: every joint keeps its limits", worst < 15.001, worst)
    check("arm: back at the start", drag.off(tip) < 0.02)


# -- gears -----------------------------------------------------------------------------------------
def gears(limit=None):
    """A carrier on the base, a wheel on it, and a second wheel on the base; the wheels are
    tied 2 : -1 by a motion link."""
    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base, arm_, wheel, other = [
        bar(doc, n, t) for n, t in ((60, "Base"), (40, "Carrier"), (15, "Wheel"), (15, "Other"))
    ]
    arm_.Placement.Base = V(0, 0, 2)
    wheel.Placement.Base = V(40, 0, 4)
    other.Placement.Base = V(60, 0, 2)
    doc.recompute()
    joints.ground(base)
    made = [
        joints.create_as_built_joint(doc, "revolute", one, on, *bottom_hole(one, 0))
        for one, on in ((arm_, base), (wheel, arm_), (other, base))
    ]
    joints.create_motion_link(doc, made[1], made[2], 360.0, 720.0, reverse=True)
    if limit is not None:
        joints.set_limits(made[2], angle={"min": -limit, "max": limit, "rest": None})
    joints.solve(doc)
    return doc, (base, arm_, wheel, other), made


def geared_drag():
    joints = joints_of()
    doc, (_base, _arm, wheel, _other), made = gears()
    drag, bad = Drag(wheel, V(55, 0, 0)), []
    for goal in (V(50, 10, 0), V(40, 25, 0), V(10, 45, 0), V(-30, 30, 0)):
        off = drag.off(goal)
        one, two = joints.value(made[1])[0], joints.value(made[2])[0]
        if off > 0.02 or abs(two + 2 * one) > 0.01:
            bad.append((goal, off, one, two))
    check("gears: the wheel goes with the pointer, the other turns twice as far back", not bad, bad)
    drag.drop()
    one, two = joints.value(made[1])[0], joints.value(made[2])[0]
    check("gears: ...and stand so after the drop", abs(two + 2 * one) < 0.01, (one, two))
    doc, (_base, _arm, wheel, _other), made = gears(20.0)
    drag = Drag(wheel, V(55, 0, 0))
    drag.to(V(40, 60, 0))
    one, two = joints.value(made[1])[0], joints.value(made[2])[0]
    check(
        "gears: the other wheel at its limit holds this one too",
        abs(two) < 20.001 and abs(one) < 10.001 and abs(two + 2 * one) < 0.01,
        (one, two),
    )


# -- components inside components -------------------------------------------------------------------
def nested_chain():
    """Three arms in a chain, each a component inside the one before: moving the first moves the
    others' frames, and still each stands where the drag puts it."""
    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base = bar(doc, 30, "Base")
    base.Placement.Base = V(-30, 0, 0)
    parts, inner = [], []
    for i in range(3):
        part = doc.addObject("App::Part", "Part")
        part.Label = "Nested %d" % (i + 1)
        if parts:
            parts[-1].addObject(part)
        one = bar(doc, 30, "Bar %d" % (i + 1))
        part.addObject(one)
        part.Placement.Base = V(30, 0, 2) if parts else V(0, 0, 2)
        parts.append(part)
        inner.append(one)
    doc.recompute()
    joints.ground(base)
    last, made = base, []
    for part, one in zip(parts, inner):
        edge = next(
            "Edge%d" % i
            for i, e in enumerate(one.Shape.Edges, 1)
            if e.Curve.TypeId == "Part::GeomCircle"
            and (e.Curve.Center - one.Placement.Base).Length < 1e-6
        )
        hinge = joints.Pick(part, one, edge)
        snap = [s for s in joints.snap_candidates(hinge) if s["kind"] == "circle"][0]
        made.append(joints.create_as_built_joint(doc, "revolute", part, last, hinge, snap))
        last = part
    check("nested: the joints hold", joints.solve(doc) == 0, joints.broken_joints(doc))
    tip = V(90, 0, 0)
    drag = Drag(parts[-1], tip)
    off = [drag.off(goal) for goal in (V(70, 40, 0), V(20, 60, 0), V(-10, 30, 0))]
    check("nested: the last one stays under the pointer", max(off) < 0.02, off)
    check("nested: nothing comes apart", not joints.broken_joints(doc))
    check("nested: all three turned", all(abs(joints.value(j)[0]) > 2 for j in made))
    drag.off(tip)
    straight = [abs(joints.value(j)[0]) for j in made]
    check("nested: back at the start", max(straight) < 0.5, straight)
    drag.drop()


# -- one undo step, and what stays as it was -------------------------------------------------------
def one_step():
    joints = joints_of()
    doc, bars, _made, tip = arm()
    first, before = joints.placements(doc), doc.UndoCount
    drag = Drag(bars[-1], tip)
    drag.to(tip + V(30, -10, 0))
    drag.to(tip + V(40, -20, 0))
    drag.drop()
    check("a drag of the arm is one undo step", doc.UndoCount == before + 1, doc.UndoCount)
    after = joints.placements(doc)
    doc.undo()
    now = joints.placements(doc)
    check("Undo puts all six bars back", all(now[p.Name] == first[p.Name] for p in bars))
    doc.redo()
    now = joints.placements(doc)
    check(
        "Redo moves them again",
        all(abs(a - b) < 1e-9 for p in bars for a, b in zip(now[p.Name], after[p.Name])),
    )
    check("the joints hold", not joints.broken_joints(doc))
    joints.revert_position(doc)
    now = joints.placements(doc)
    check(
        "Revert Position puts every bar back, not only the one dragged",
        all(abs(a - b) < 1e-6 for p in bars for a, b in zip(now[p.Name], first[p.Name])),
    )


def contact_stops_the_arm():
    joints = joints_of()
    doc, bars, _made, tip = arm()
    wall = doc.addObject("Part::Box", "Box")
    wall.Label = "Wall"
    wall.Placement.Base = tip + V(20, -100, 0)
    wall.Length, wall.Width, wall.Height = 10, 200, 40
    doc.recompute()
    joints.ground(wall)
    joints.create_contact_set(doc, [bars[-1], wall])
    drag = Drag(bars[-1], tip)
    check("arm: contact off, it goes through the wall", drag.off(tip + V(26, 0, 0)) < 0.02)
    drag.session.cancel()
    joints.set_contact_mode(doc, "sets")
    drag = Drag(bars[-1], tip)
    drag.to(tip + V(26, 0, 0))
    edge = joints.part_shape(bars[-1]).BoundBox.XMax
    check("arm: contact on, it stops at the wall", abs(edge - wall.Placement.Base.x) < 0.05, edge)
    last = drag.drop()
    check("arm: the drag says what touched", last.get("contact"), last)


# -- contact along the way -------------------------------------------------------------------------
def swing(thick=0.5):
    """A bar of 60 turning on a base, and a wall `thick` mm thin across its way at 90 degrees;
    both in a contact set, contact on: (doc, bar, wall, hinge)."""
    import Part

    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base, arm_ = bar(doc, 30, "Base"), bar(doc, 60, "Arm")
    arm_.Placement.Base = V(0, 0, 2)
    wall = solid(doc, "Wall", Part.makeBox(thick, 30, 20, V(0, 30, 0)))
    doc.recompute()
    joints.ground(base)
    joints.ground(wall)
    hinge = joints.create_as_built_joint(doc, "revolute", arm_, base, *bottom_hole(arm_, 0))
    joints.solve(doc)
    joints.create_contact_set(doc, [arm_, wall])
    joints.set_contact_mode(doc, "sets")
    return doc, arm_, wall, hinge


def touching_angle():
    """The turn at which the bar's side, 5 mm beside its middle line, comes to the wall's near
    end (0.5, 30)."""
    return math.degrees(math.atan2(30, 0.5) - math.asin(5 / math.hypot(30, 0.5)))


def thin_wall():
    joints = joints_of()
    want = touching_angle()
    doc, arm_, wall, hinge = swing()
    sign = 1.0
    joints.drive(hinge, angle=10.0)
    if turned(arm_) < 0:
        sign = -1.0
    joints.drive(hinge, angle=0.0)
    angle, _slide, hit = joints.drive_until_contact(hinge, angle=sign * 170.0)
    check(
        "a thin wall stops a joint driven far past it",
        hit is not None and abs(turned(arm_) - want) < 0.06,
        (angle, turned(arm_), want, hit),
    )
    joints.drive(hinge, angle=0.0)
    drag = Drag(arm_, V(55, 0, 0))
    drag.to(round_the(150, 55))
    check("a thin wall stops a drag in one jump", abs(turned(arm_) - want) < 0.06, turned(arm_))
    drag.to(round_the(40, 55))
    check("...and back it goes", abs(turned(arm_) - 40) < 0.05, turned(arm_))
    for angle in (-60, -160, 110, 60):
        drag.to(round_the(angle, 55))
    back = 90 + math.degrees(math.asin(5 / 30))
    check("...the other way round it meets the wall's back", abs(turned(arm_) - back) < 0.06)
    last = drag.drop()
    check("...and says so", last.get("contact"), last)
    joints.drive(hinge, angle=0.0)
    path = joints.loop_path(hinge)
    began = work_clock.start()
    seen = []
    for k in range(48):  # an animation: 48 frames there and back
        asked = 120.0 * math.sin(2 * math.pi * k / 48)
        path.go(sign * asked, None)
        seen.append(turned(arm_))
    took = work_clock.since(began)
    check("an animation never goes through it", max(seen) < want + 0.06, max(seen))
    check("...and touches it", max(seen) > want - 0.1, max(seen))
    check("...48 frames in less than 3 s", took < 3.0, took)


def study_with_contact():
    from fission180 import contact

    joints = joints_of()
    want = touching_angle()
    doc, arm_, wall, hinge = swing()
    joints.drive(hinge, angle=10.0)
    sign = 1.0 if turned(arm_) > 0 else -1.0
    joints.drive(hinge, angle=0.0)
    data = {
        "joints": [hinge.Name],
        "keys": {hinge.Name: [[0, 0.0], [50, sign * 150.0], [100, 0.0]]},
    }
    start = joints.placements(doc)
    run = contact.StudyRun(doc, data, start)
    run.pose(50)
    check("study: at step 50 it stands at the wall", abs(turned(arm_) - want) < 0.06, turned(arm_))
    check("study: ...and says what touches", run.hit is not None and run.hit_step is not None)
    check("study: ...from step 27 on (3 degrees a step)", run.hit_step == 27, run.hit_step)
    run.pose(90)
    check("study: at step 90 it is back at 30", abs(turned(arm_) - 30) < 0.01, turned(arm_))
    run.pose(10.5)
    check("study: between steps", abs(turned(arm_) - 31.5) < 0.01, turned(arm_))
    joints.set_contact_mode(doc, "off")
    contact.StudyRun(doc, data, start).pose(50)
    check("study: contact off, it goes through", abs(turned(arm_) - 150) < 0.01, turned(arm_))


def linked_part_touches():
    """The part a motion link takes along runs into something: the leader stops too."""
    joints = joints_of()
    doc, hinge, slider, _last = three_linked()
    stop = solid(doc, "Stop", __import__("Part").makeBox(100, 100, 0.4), V(-20, -20, 0))
    moved = joints.part1(slider)
    up = joints.global_placement(moved).Base
    joints.drive(hinge, angle=90.0)
    way = joints.global_placement(moved).Base - up
    joints.drive(hinge, angle=0.0)
    box = joints.part_shape(moved).BoundBox
    # the stop 3 mm ahead of the slider's part on its way
    flat = App.Rotation(V(0, 0, 1), way)
    stop.Placement = App.Placement(box.Center + way * (1.0 / way.Length) * (5 + 3), flat)
    stop.Placement.Base -= flat.multVec(V(50, 50, 0))
    doc.recompute()
    joints.ground(stop)
    joints.create_contact_set(doc, [moved, stop])
    joints.set_contact_mode(doc, "sets")
    _angle, _slide, hit = joints.drive_until_contact(hinge, angle=90.0)
    gone = (joints.global_placement(moved).Base - up).Length
    check(
        "a linked part stops its leader where it touches",
        hit is not None and abs(gone - 3.0) < 0.01,
        (gone, joints.value(hinge), hit),
    )


# -- tangent relationships -------------------------------------------------------------------------
def solid(doc, label, shape, at=V()):
    obj = doc.addObject("Part::Feature", "Solid")
    obj.Label, obj.Shape = label, shape
    obj.Placement.Base = at
    return obj


def face_like(obj, test):
    """ "FaceN" of the first face `test(face)` likes."""
    return next("Face%d" % i for i, f in enumerate(obj.Shape.Faces, 1) if test(f))


def round_face(obj):
    return face_like(obj, lambda f: f.Surface.TypeId != "Part::GeomPlane")


def on_face(obj, element):
    from fission180 import joints

    return joints.Pick(obj, obj, element)


def cam(outline, height):
    """A cam turning about Z on a base and a block above it that slides along Y, its flat
    underside on the cam: (doc, cam, block, hinge, slider, the relationship)."""
    import Part

    from fission180 import tangent

    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    base = solid(doc, "Base", Part.makeBox(80, 80, 2, V(-40, -40, -2)))
    wheel = solid(doc, "Cam", Part.Face(Part.Wire(outline)).extrude(V(0, 0, 6)))
    block = solid(doc, "Block", Part.makeBox(60, 10, 6, V(-30, 0, 0)), V(0, height, 0))
    doc.recompute()
    joints.ground(base)
    top = joints.Pick(base, base, face_like(base, lambda f: f.CenterOfMass.z > -1e-6))
    middle = [s for s in joints.snap_candidates(top) if s["point"].Length < 1e-6][0]
    hinge = joints.create_as_built_joint(doc, "revolute", wheel, base, top, middle)
    side = joints.Pick(base, base, face_like(base, lambda f: f.CenterOfMass.y > 39))
    slider = joints.create_as_built_joint(
        doc, "slider", block, base, side, joints.snap_candidates(side)[0]
    )
    joints.solve(doc)
    low = block.Shape.BoundBox.YMin
    under = on_face(block, face_like(block, lambda f: f.CenterOfMass.y < low + 1e-6))
    made = tangent.create(doc, under, on_face(wheel, round_face(wheel)))
    code = tangent.bring_together(made)
    check("tangent: the block comes onto the cam", code == 0, (code, joints.solve_message(code)))
    return doc, wheel, block, hinge, slider, made


def turned(part):
    """The angle (degrees) a part has turned about Z."""
    x = part.Placement.Rotation.multVec(V(1, 0, 0))
    return math.degrees(math.atan2(x.y, x.x))


def round_cam():
    """A disc of radius 10 turning about a point 4 beside its centre: a flat follower stands
    at 10 + 4 sin(angle of the centre)."""
    import Part

    joints = joints_of()
    circle = Part.Circle(V(4, 0, 0), V(0, 0, 1), 10).toShape()
    doc, wheel, block, hinge, slider, made = cam([circle], 25)

    def off():
        t = math.radians(turned(wheel))
        return abs(block.Placement.Base.y - (10 + 4 * math.sin(t)))

    check("round cam: at the start", off() < 1e-3, block.Placement.Base.y)
    bad = []
    for angle in (30, 90, 135, 200, 270, 359, 400, -60):
        joints.drive(hinge, angle=angle)
        if off() > 1e-3 or abs(joints.value(hinge)[0] - angle) > 1e-3:
            bad.append((angle, turned(wheel), block.Placement.Base.y))
    check("round cam: driven, the block stands where the sums say", not bad, bad)
    joints.drive(hinge, angle=0)
    drag, bad = Drag(wheel, wheel.Placement.multVec(V(12, 0, 0))), []
    grab = wheel.Placement.multVec(V(12, 0, 0))
    first = math.degrees(math.atan2(grab.y, grab.x))
    for angle in range(15, 375, 15):
        drag.to(round_the(first + angle, 12))
        if off() > 1e-3:
            bad.append((angle, turned(wheel), block.Placement.Base.y))
    check("round cam: dragged round once, the block goes along", not bad, bad[:3])
    check("round cam: a move takes less than 100 ms", drag.slowest < 0.1, drag.slowest)
    drag.drop()
    start = block.Placement.Base.y
    drag = Drag(block, block.Placement.multVec(V(0, 5, 0)))
    drag.to(block.Placement.multVec(V(0, 5, 0)) + V(0, 2, 0))
    check(
        "round cam: the block pulled up turns the cam",
        abs(block.Placement.Base.y - start - 2) < 0.01 and off() < 1e-3,
        (block.Placement.Base.y, start),
    )
    drag.to(V(0, 100, 0))
    check("round cam: ...as far as the cam lifts it", abs(block.Placement.Base.y - 14) < 0.02)
    drag.drop()
    check("round cam: nothing apart", not joints.needs_solve(doc))
    joints.set_limits(slider, slide={"min": None, "max": None, "rest": None})
    made.Suppressed = True
    was = block.Placement.Base.y
    joints.drive(hinge, angle=joints.value(hinge)[0] + 90)
    check("round cam: suppressed, the block stays", abs(block.Placement.Base.y - was) < 1e-6)
    made.Suppressed = False
    joints.solve(doc)
    check("round cam: on again, it touches again", off() < 1e-3, block.Placement.Base.y)


def flipped_cam():
    """Flip: the follower's face touches the far side of the disc, at 4 sin(angle) - 10."""
    import Part

    from fission180 import tangent

    joints = joints_of()
    circle = Part.Circle(V(4, 0, 0), V(0, 0, 1), 10).toShape()
    _doc, wheel, block, hinge, _slider, made = cam([circle], 25)
    made.Flip = True
    code = tangent.bring_together(made)
    bad = []
    for angle in (0, 70, 200, 350):
        joints.drive(hinge, angle=angle)
        want = 4 * math.sin(math.radians(turned(wheel))) - 10
        if abs(block.Placement.Base.y - want) > 2e-3:
            bad.append((angle, block.Placement.Base.y, want))
    check("flipped: the block at the cam's far side", code == 0 and not bad, (code, bad))


def oval_cam():
    """An ellipse of 14 x 8: a flat follower stands at sqrt(14^2 sin^2 + 8^2 cos^2)."""
    import Part

    joints = joints_of()
    ellipse = Part.Ellipse(V(), 14, 8).toShape()
    _doc, wheel, block, hinge, _slider, _made = cam([ellipse], 9)
    bad, slowest = [], 0.0
    for angle in range(0, 361, 20):
        began = work_clock.start()
        joints.drive(hinge, angle=angle)
        slowest = max(slowest, work_clock.since(began))
        t = math.radians(turned(wheel))
        want = math.hypot(14 * math.sin(t), 8 * math.cos(t))
        if abs(block.Placement.Base.y - want) > 2e-3:
            bad.append((angle, turned(wheel), block.Placement.Base.y, want))
    check("oval cam: the block stands where the sums say", not bad, bad[:4])
    check("oval cam: a drive of 20 degrees takes less than 0.5 s", slowest < 0.5, slowest)
    study = {"joints": [hinge.Name], "keys": {hinge.Name: [[0, 0.0], [100, 90.0]]}}
    joints.drive(hinge, angle=0)
    joints.study_pose(hinge.Document, study, 100)
    t = math.radians(turned(wheel))
    want = math.hypot(14 * math.sin(t), 8 * math.cos(t))
    check(
        "oval cam: a motion study keeps them together",
        abs(joints.value(hinge)[0] - 90) < 1e-3 and abs(block.Placement.Base.y - want) < 2e-3,
        (joints.value(hinge), block.Placement.Base.y, want),
    )


def free_component_touches():
    """A loose cylinder lying askew comes onto a plate's top; it rolls nowhere, slides on it,
    and Undo, Delete and a deleted plate leave nothing behind."""
    import Part

    from fission180 import tangent

    joints = joints_of()
    doc = App.newDocument("Mechanism")
    doc.UndoMode = 1
    doc.openTransaction("parts")
    plate = solid(doc, "Plate", Part.makeBox(100, 100, 5))
    roll = solid(doc, "Roll", Part.makeCylinder(4, 30), V(50, 50, 40))
    roll.Placement.Rotation = App.Rotation(V(1, 2, 0), 35)
    doc.recompute()
    doc.commitTransaction()
    first = joints.placements(doc)
    doc.openTransaction("Tangent")
    top = face_like(plate, lambda f: f.CenterOfMass.z > 4.999)
    made = tangent.create(doc, on_face(roll, round_face(roll)), on_face(plate, top))
    code = tangent.bring_together(made)
    doc.commitTransaction()
    axis = roll.Placement.Rotation.multVec(V(0, 0, 1))
    check(
        "roll: it lies on the plate",
        code == 0 and abs(axis.z) < 1e-6 and abs(roll.Placement.Base.z - 9) < 1e-3,
        (code, axis, roll.Placement),
    )
    check("roll: the plate stays", joints.placements(doc)[plate.Name] == first[plate.Name])
    grab = roll.Placement.multVec(V(0, 0, 15)) + V(0, 0, 4)
    drag = Drag(roll, grab)
    drag.to(grab + V(12, -7, 0))
    check(
        "roll: dragged, it slides on the plate and stays down",
        abs(roll.Placement.Base.z - 9) < 1e-3 and drag.off(grab + V(12, -7, 0)) < 0.01,
        roll.Placement,
    )
    drag.drop()
    side = Drag(roll, roll.Placement.multVec(V(0, 0, 15)), Eye(V(1, 0, 0), V(0, 0, 1)))
    side.to(V(60, 0, 50))
    check(
        "roll: pulled up it does not leave the plate",
        abs(roll.Placement.Base.z - 9) < 1e-3,
        roll.Placement,
    )
    side.session.cancel()
    doc.undo()
    doc.undo()
    check(
        "roll: Undo takes the relationship and the move back",
        not tangent.tangents(doc) and far_from(first, joints.placements(doc)) < 1e-9,
    )
    doc.redo()
    check("roll: Redo brings it back, touching", not tangent.broken(doc) and tangent.active(doc))
    path = App.getTempPath() + "fission180_tangent.FCStd"
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    roll, plate = part_called(doc, "Roll"), part_called(doc, "Plate")
    check("roll: saved and opened again it holds", len(tangent.active(doc)) == 1)
    joints.ground(plate)
    roll.Placement.Base.z += 3
    joints.solve(doc)
    check("roll: lifted off by hand it comes back", abs(roll.Placement.Base.z - 9) < 1e-3)
    plate.Shape = Part.makeBox(100, 100, 8)
    doc.recompute()
    joints.solve(doc)
    check("roll: a thicker plate lifts it", abs(roll.Placement.Base.z - 12) < 1e-3, roll.Placement)
    doc.removeObject(plate.Name)
    check("roll: the plate deleted, the relationship goes too", not tangent.tangents(doc))


class Writes:
    """How often the Placement of each object is written."""

    def __init__(self):
        self.seen = {}

    def slotChangedObject(self, obj, prop):
        if prop == "Placement":
            self.seen[obj.Name] = self.seen.get(obj.Name, 0) + 1


def _loose(case):
    """(design, the part to press, all parts of its group): parts jointed to each other and to no ground, beside
    others. `case`: "in a turned component", "apart" (one joint does not hold), "a wall" (contact counts)."""
    joints = joints_of()
    doc, (a, b, c, beside, held) = boxes(5)
    held.Placement.Base = V(0, 200, 0)
    joints.ground(held)
    joined(doc, "revolute", beside, held)
    bodies = [a, b, c]
    if case == "in a turned component":  # (each a component of its own in it)
        holder = doc.addObject("App::Part", "Holder")
        for i, body in enumerate(bodies):
            one = doc.addObject("App::Part", "Part")
            holder.addObject(one)
            one.addObject(body)
            bodies[i] = (one, body)
        holder.Placement = App.Placement(V(7, -3, 2), App.Rotation(V(1, 2, 3), 50))
        doc.recompute()
        a, b, c = (one for one, _body in bodies)

    def pressed(which, element):
        one, body = which if isinstance(which, tuple) else (which, which)
        found = joints.Pick(one, body, element)
        return found, joints.snap_candidates(found)[0]

    for one, other, kind in ((1, 0, "rigid"), (2, 1, "revolute")):
        made = joints.create_joint(doc, kind, *pressed(bodies[one], "Face5"), *pressed(bodies[other], "Face6"))
        joints.align(made, first=True)
    if case == "a wall":
        wall = doc.addObject("Part::Box", "Box")
        wall.Length, wall.Width, wall.Height = 5, 400, 60
        wall.Placement.Base = V(30, -150, -20)
        joints.create_contact_set(doc, [a, b, c, wall])
        joints.set_contact_mode(doc, "sets")
    doc.recompute()
    joints.solve(doc)
    if case == "apart":
        c.Placement.Base += V(0, 3, 0)
    return doc, joints.anchor_of(a), [a, b, c]


def loose_group():
    """A group that hangs on nothing goes with the pointer as one block: each part is put there once for each move,
    and stands where setting all back first and asking every joint puts it (joints.riding)."""
    joints = joints_of()
    riding = joints.riding
    for case in ("beside others", "in a turned component", "apart", "a wall"):
        ends = []
        for way in (riding, lambda doc, targets: ()):
            joints.riding = way
            try:
                doc, press, group = _loose(case)
                stood = joints.placements(doc)
                grab = joints.global_placement(press).multVec(V(5, 5, 10))
                drag = Drag(press, grab)
                check("loose %s: the whole group is free" % case, drag.session.kind == "free" and
                      len(drag.session.plan["movers"]) == 3, drag.session.plan)  # fmt: skip
                drag.to(grab + V(4, 1, 0))
                seen = Writes()
                App.addDocumentObserver(seen)
                places = [joints.placements(doc)]
                for k in range(1, 11):
                    drag.to(grab + V(4.5 * k, 2.0 * k, 0))
                    places.append(joints.placements(doc))
                App.removeDocumentObserver(seen)
                quick = way is riding and case in ("beside others", "in a turned component")
                if quick:
                    check("loose %s: each part is put there once" % case,
                          seen.seen == {part.Name: 10 for part in group}, seen.seen)  # fmt: skip
                if case == "apart":
                    check("loose apart: not as a block", not drag.session.rides, drag.session.rides)
                    check("loose apart: the joint holds again", not joints.broken_joints(doc))
                drag.drop()
                places.append(joints.placements(doc))
                doc.undo()
                places.append(joints.placements(doc))
                check("loose %s: Undo puts it back" % case, far_from(stood, places[-1]) < 1e-9)
                drag = Drag(press, grab)
                drag.to(grab + V(20, 9, 0))
                drag.session.cancel()
                check("loose %s: Esc puts it back" % case, far_from(stood, joints.placements(doc)) < 1e-6 or
                      case == "apart", far_from(stood, joints.placements(doc)))  # fmt: skip
                ends.append(places)
                App.closeDocument(doc.Name)
            finally:
                joints.riding = riding
        off = max(far_from(one, other) for one, other in zip(*ends))
        check("loose %s: every place as the long way" % case, off < 1e-9, off)
        gone = far_from(ends[0][0], ends[0][-2])
        check("loose %s: it moved, and stopped only at the wall" % case,
              gone > (0.5 if case == "a wall" else 30) and (case != "a wall" or gone < 30), gone)  # fmt: skip


def refusals():
    from fission180 import tangent

    joints = joints_of()
    doc, (a, b, _c) = boxes(3)
    for name, picks, said in (
        ("one component", (on_face(a, "Face1"), on_face(a, "Face2")), "another component"),
        ("an edge", (on_face(a, "Edge1"), on_face(b, "Face2")), "Pick a face"),
    ):
        try:
            tangent.create(doc, *picks)
            check("tangent refuses " + name, False)
        except joints.JointError as exc:
            check("tangent refuses " + name, said in str(exc), exc)
    joints.ground(a)
    joints.ground(b)
    made = tangent.create(doc, on_face(a, "Face1"), on_face(b, "Face2"))
    try:
        tangent.bring_together(made)
        check("tangent: both grounded is refused", False)
    except joints.JointError as exc:
        check("tangent: both grounded is refused", "both grounded" in str(exc), exc)


# -- a locked joint --------------------------------------------------------------------------------
def locked():
    joints = joints_of()
    doc, bars, made, tip = arm()
    joints.drive(made[2], angle=25.0)
    joints.set_locked(made[2])
    drag = Drag(bars[-1], joints.global_placement(bars[-1]).multVec(V(30, 0, 0)))
    drag.to(tip + V(-30, 20, 0))
    drag.drop()
    doc.openTransaction("Unlock")
    joints.set_locked(made[2], False)
    doc.commitTransaction()
    doc.undo()
    check("locked: Undo of an Unlock locks it again", joints.is_locked(made[2]))
    values = [joints.value(j)[0] for j in made]
    check("locked: the arm bends everywhere but there", abs(values[2] - 25) < 1e-4, values)
    check("locked: ...and the others do bend", sum(abs(v) > 0.5 for v in values) >= 5, values)
    joints.drive(made[2], angle=60.0)
    check("locked: it cannot be driven", abs(joints.value(made[2])[0] - 25) < 1e-4)
    for joint in made:
        joints.set_locked(joint)
    plan = joints.drag_plan(bars[-1])
    check("locked: all locked, a drag says so", plan["kind"] == "held" and "locked" in plan["why"])
    was = joints.placements(doc)
    check("locked: solving moves nothing", joints.solve(doc) == 0)
    check("locked: ...at all", far_from(was, joints.placements(doc)) < 1e-6)
    for joint in made:
        joints.set_locked(joint, False)
    joints.drive(made[2], angle=60.0)
    check("unlocked, it moves again", abs(joints.value(made[2])[0] - 60) < 1e-4)
    doc, linked = linkage(60, 20, 50, 40, 60)
    joints.set_locked(linked[3])
    joints.drive(linked[0], angle=40.0)
    got = joints.value(linked[0])[0]
    check("a locked joint stops its whole loop", abs(got) < 0.05, got)
    doc, (base, a, b, c) = boxes(4)
    joints.ground(base)
    for kind, one in (("ball", a), ("planar", b), ("pinslot", c)):
        joint = joined(doc, kind, one, base)
        joints.set_locked(joint)
        was = joints.global_placement(one)
        code = joints.solve(doc)
        check(
            "a locked %s joint holds" % kind,
            code == 0 and joints.same_place(was, joints.global_placement(one), 1e-6),
            (code, was, joints.global_placement(one)),
        )


def locked_kinds():
    """Every kind of joint, locked: pulled by its component nothing moves; what hangs on a free
    joint further along takes its parts with it as one; a drive, Animate and a motion link
    leave it; it is still locked, there, after saving and opening."""
    import os
    import tempfile

    from fission180 import commands, joints_ui

    commands.finish_open_dialog = lambda *a, **k: True  # (there is no window)
    commands.tell = lambda *a, **k: None
    joints = joints_of()
    for kind in ("revolute", "slider", "cylindrical", "pinslot", "planar", "ball"):
        doc, (base, a, b) = boxes(3)
        doc.UndoMode = 1
        joints.ground(base)
        free = joined(doc, "revolute", a, base)
        joint = joined(doc, kind, b, a)
        check("%s: locked by the menu" % kind, joints_ui.toggle_lock(joint), joints.is_locked(joint))
        there = joints.global_placement(a).inverse().multiply(joints.global_placement(b))

        def held():
            now = joints.global_placement(a).inverse().multiply(joints.global_placement(b))
            return joints.same_place(now, there, 1e-4)

        grab = joints.global_placement(b).multVec(V(12, 3, 0))
        drag = Drag(b, grab)
        turned = []
        for angle in (10, 25, 40):
            drag.to(App.Rotation(V(0, 0, 1), angle).multVec(grab))
            turned.append(joints.value(free)[0])
        drag.drop()
        check(
            "%s: locked, the free joint before it turns and it goes along" % kind,
            held() and max(abs(v) for v in turned) > 3,
            (turned, held()),
        )
        was = joints.placements(doc)
        joints.drive(joint, angle=15.0, slide=4.0)
        joints.solve(doc)
        check("%s: locked, a drive does not move it" % kind, far_from(was, joints.placements(doc)) < 1e-4)
        check("%s: locked, Animate says so" % kind, joints_ui.animate(joint) is None)
        joints.set_locked(free)
        plan = joints.drag_plan(b)
        check("%s: both locked, a drag says so" % kind, plan["kind"] == "held" and "locked" in plan["why"], plan)
        joints.set_locked(free, False)
        path = os.path.join(tempfile.mkdtemp(prefix="lock-"), "Lock.FCStd")
        doc.saveAs(path)
        names = joint.Name, a.Name, b.Name, free.Name
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        joint, a, b, free = [doc.getObject(n) for n in names]
        joints.drive(free, angle=70.0)
        check("%s: opened again, still locked where it was" % kind, joints.is_locked(joint) and held())
        joints.set_locked(joint, False)
        was = joints.placements(doc)
        drag = Drag(b, joints.global_placement(b).multVec(V(12, 3, 0)), Eye(V(1, 0, 0), V(0, 0.6, 0.8)))
        drag.to(joints.global_placement(b).multVec(V(0, 14, 9)))
        check("%s: unlocked, it moves again" % kind, not held(), far_from(was, joints.placements(doc)))
        App.closeDocument(doc.Name)


CASES = (
    four_bar_by_its_crank,
    four_bar_by_its_rod,
    rocker_never_flips,
    parallelogram,
    piston,
    piston_from_the_end,
    robot_arm,
    arm_in_its_limits,
    geared_drag,
    nested_chain,
    one_step,
    contact_stops_the_arm,
    thin_wall,
    study_with_contact,
    linked_part_touches,
    round_cam,
    flipped_cam,
    oval_cam,
    free_component_touches,
    loose_group,
    refusals,
    locked,
    locked_kinds,
)


def main(only=None):
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("mechanism done %d" % COUNT[0], flush=True)
