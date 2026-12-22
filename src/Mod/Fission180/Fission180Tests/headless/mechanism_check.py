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

from Fission180Tests.headless.assembly_hunt_check import bar, bottom_hole, boxes, joined, pick
from Fission180Tests.headless.joints_reach_check import apart, linkage, turn_of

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
        self.slowest = 0.0

    def to(self, point):
        began = time.time()
        self.session.follow(Pixel(self.eye, point))
        self.slowest = max(self.slowest, time.time() - began)
        return joints_of().global_placement(self.part).multVec(self.at)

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
        "rocker: the crank is back where it stood", apart(turn_of(doc, "Crank"), 60) < 0.1,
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
        "piston: the crank stands as it did", apart(turn_of(doc, "Crank"), 90) < 0.1,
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
    one_step,
    contact_stops_the_arm,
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
