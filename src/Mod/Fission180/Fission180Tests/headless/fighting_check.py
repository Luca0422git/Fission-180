# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints that cannot hold together say which joints they fight with, in real FreeCAD without a
window (fission180/mechanism.py rivals, joints.solve_message).

    freecadcmd -c "from Fission180Tests.headless import fighting_check as c; c.main()"

Prints "fighting OK|BAD <check> <detail>" and "fighting done <count>".
Fission180Tests/unit/test_fighting_freecad.py runs it."""

import traceback

import FreeCAD as App

from Fission180Tests.headless import work_clock
from Fission180Tests.headless.assembly_hunt_check import boxes, joined

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    print("fighting %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True)


def says(doc, name, words):
    """Solve, and compare the first sentence of the message; nothing may move."""
    from fission180 import joints

    before = joints.placements(doc)
    code = joints.solve(doc)
    text = joints.solve_message(code)
    print("fighting text %s: %s" % (name, text), flush=True)
    check("%s: it says so" % name, code == -2 and words in text, "%s %s" % (code, text))
    after = joints.placements(doc)
    far = max(
        abs(a - b)
        for part in before
        if part != joints.ANGLES_KEY
        for a, b in zip(before[part], after[part])
    )
    check("%s: every part stays where it was" % name, far < 1e-6, far)


def tower(count):
    """Boxes standing on each other, each held by a Rigid joint; the first is grounded."""
    from fission180 import joints

    doc, parts = boxes(count)
    joints.ground(parts[0])
    for below, above in zip(parts, parts[1:]):
        joined(doc, "rigid", above, below)
        check("tower: the joints hold", joints.solve(doc) == 0)
    return doc, parts


def three_rigid():
    """C stands on B, B on A (a box that hangs on it, D, has no part in it): C onto A too."""
    doc, (a, b, c, d) = tower(4)
    joined(doc, "rigid", c, a, "Face1", "Face2")
    says(doc, "a triangle", "together: Rigid 4 fights Rigid 1 and Rigid 2. Change one of them")


def one_of_two():
    """B turns on A and is held by a Rigid joint as well. A second Rigid joint that wants it a
    quarter turn round: without the first one it could, without the Revolute it could not."""
    from fission180 import joints

    doc, (a, b) = boxes(2)
    joints.ground(a)
    joined(doc, "revolute", b, a)
    joined(doc, "rigid", b, a)
    check("two that agree hold", joints.solve(doc) == 0)
    joined(doc, "rigid", b, a, offset={"angle": 90.0})
    says(doc, "one of two", "together: Rigid 2 fights Rigid 1. Change one of them")


def locked():
    """The same with one Revolute that is locked: it says that that is what holds it."""
    from fission180 import joints

    doc, (a, b) = boxes(2)
    joints.ground(a)
    turning = joined(doc, "revolute", b, a)
    check("it turns", joints.solve(doc) == 0)
    joints.set_locked(turning, True)
    joined(doc, "rigid", b, a, offset={"angle": 90.0})
    says(doc, "a locked joint", "Rigid 1 fights Revolute 1 (locked). Change one of them")


def held_twice():
    """Two Rigid joints say the same; a third says something else: no single one is to blame."""
    from fission180 import joints

    doc, (a, b) = boxes(2)
    joints.ground(a)
    joined(doc, "rigid", b, a)
    joined(doc, "rigid", b, a)
    check("twice the same holds", joints.solve(doc) == 0)
    joined(doc, "rigid", b, a, offset={"angle": 90.0})
    says(doc, "held twice", "together: Rigid 3 fights Rigid 1")


def wrong_way_round():
    """Bars on each other in a loop, the last joint picked on two faces that both look up: it
    would have to turn a bar over. Flip, and the loop closes."""
    from fission180 import joints
    from Fission180Tests.headless import mechanisms_check as m

    doc = m.design("WrongWay")
    base, crank = m.bar(doc, "Base", 60), m.bar(doc, "Crank", 20, (10, 35), 25)
    rod, rocker = m.bar(doc, "Rod", 50, (-10, 65), -10), m.bar(doc, "Rocker", 40, (15, -30), 15)
    joints.ground(base)

    def up(part, x):
        way = joints.global_placement(part).Rotation.multVec(V(0, 0, 1)).z
        return m.rim(part, x, top=way > 0)

    m.joint(doc, "revolute", up(crank, 0), up(base, 0))
    m.joint(doc, "revolute", up(rod, 0), up(crank, 20))
    m.joint(doc, "revolute", up(rocker, 40), up(rod, 50))
    last = joints.create_joint(doc, "cylindrical", *up(rocker, 0), *up(base, 60))
    says(
        doc,
        "the wrong way round",
        "Cylindrical 1 fights Revolute 1, Revolute 2 and Revolute 3. Flip Cylindrical 1 and it holds;",
    )
    joints.set_offset(last, flip=True)
    code = joints.align(last)
    check("flipped it holds", code == 0 and not joints.broken_joints(doc), code)


def put_back():
    """In an assembly of 30 parts a hinged arm is thrown away and turned over (as a drag of the
    wrong thing or an edit leaves it): all its joints come together again, and soon."""
    from fission180 import joints
    from Fission180Tests.headless.assembly_speed_check import assembly

    for kind, k in (("robot", 5), ("robot", 2), ("snake", 28)):
        doc, arms, tip, _made = assembly(kind, 30)
        base = doc.getObject("Base")
        stood = App.Placement(base.Placement)
        arms[k].Placement = App.Placement(tip + V(70, 40, 90), App.Rotation(50, 130, 20))
        broken = len(joints.broken_joints(doc))
        began = work_clock.start()
        code = joints.solve(doc)
        took = work_clock.since(began)
        name = "%s, arm %d thrown away" % (kind, k + 1)
        check("%s: its joints were torn" % name, broken >= 1, broken)
        check("%s: they hold again" % name, code == 0 and not joints.broken_joints(doc), code)
        check("%s: the base stays" % name, joints.same_place(stood, base.Placement, 1e-6))
        check("%s: within 3 s" % name, took < 3.0, took)
        App.closeDocument(doc.Name)


def big():
    """An impossible joint in an assembly of 150 parts: the names come soon."""
    from fission180 import joints
    from Fission180Tests.headless.assembly_speed_check import assembly

    for kind in ("robot", "snake"):
        doc, arms, _tip, _made = assembly(kind, 150)
        base = doc.getObject("Base")
        joined(doc, "rigid", arms[2], base, "Face1", "Face2", offset={"z": 5000.0})
        began = work_clock.start()
        code = joints.solve(doc)
        took = work_clock.since(began)
        text = joints.solve_message(code)
        print("fighting text %s, %.1f s: %s" % (kind, took, text), flush=True)
        check(
            "%s of 150 parts: the three hinges between are named" % kind,
            "Rigid" in text and "fights Revolute 1, Revolute 2 and Revolute 3." in text,
            text,
        )
        check("%s of 150 parts: within 8 s" % kind, took < 8.0, took)
        App.closeDocument(doc.Name)


CASES = [three_rigid, one_of_two, locked, held_twice, wrong_way_round, put_back, big]


def main(only=None):
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            case()
        except Exception:
            check("%s ran" % case.__name__, False, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("fighting done %d" % COUNT[0], flush=True)
