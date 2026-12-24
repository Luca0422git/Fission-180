# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long moving an assembly of 20, 60 and 150 jointed parts takes, in real FreeCAD without a
window: a robot (six arms in a chain, everything else screwed to them with Rigid joints) and a
snake (every part on a Revolute joint of its own).

    freecadcmd -c "from Fission180Tests.headless import assembly_speed_check as c; c.main()"
    ... c.main(['robot-150'])   one of them; ... c.main(profile=True) with where the time goes

Prints "assembly speed <which> <what> <ms>", "assembly speed OK|BAD <check>" and "assembly speed
done <count>". Fission180Tests/unit/test_assembly_speed_freecad.py runs it with loose bounds: it is
there to catch something becoming ten times slower, not a busy machine."""

import cProfile
import pstats
import time
import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from Fission180Tests.headless.mechanism_check import Drag, round_the

V = App.Vector
COUNT = [0]
#: ms allowed: opening a drag, one move of it, letting go, a drive, a solve
BOUNDS = {
    20: (300, 60, 400, 250, 250),
    60: (700, 120, 1200, 700, 700),
    150: (2000, 300, 4000, 2500, 2500),
}


def check(name, ok, detail=""):
    COUNT[0] += 1
    print(
        "assembly speed %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail), flush=True
    )


def bar_shape():
    return (
        Part.makeBox(40, 10, 2, V(-5, -5, 0))
        .cut(Part.makeCylinder(2, 2))
        .cut(Part.makeCylinder(2, 2, V(30, 0, 0)))
    )


def _hinge_pick(part):
    from fission180 import joints

    for i, edge in enumerate(part.Shape.Edges, 1):
        if edge.Curve.TypeId == "Part::GeomCircle":
            c = part.Placement.inverse().multVec(edge.Curve.Center)
            if c.Length < 1e-6:
                pick = joints.Pick(part, part, "Edge%d" % i)
                snaps = joints.snap_candidates(pick)
                return pick, [s for s in snaps if s["kind"] == "circle"][0]
    raise ValueError("no hole")


def assembly(kind, count):
    """(doc, the moving arms, the last one's free end, their joints)."""
    from fission180 import joints

    # (as the window has it: theme.VIEWER_SETTINGS)
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool(
        "SolveOnRecompute", False
    )
    doc = App.newDocument("Speed")
    doc.UndoMode = 1
    shape, screw = bar_shape(), Part.makeCylinder(1, 6)
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = shape
    base.Placement.Base = V(-30, 0, 0)
    joints.ground(base)
    arms, made, tip, angle = [], [], V(), 80.0
    chain = min(6, count - 1) if kind == "robot" else count - 1
    step = -25.0 if kind == "robot" else -330.0 / chain
    last = base
    for k in range(chain):
        arm = doc.addObject("Part::Feature", "Arm")
        arm.Shape = shape
        arm.Placement = App.Placement(tip + V(0, 0, 2 * (k + 1)), App.Rotation(angle, 0, 0))
        arms.append(arm)
        made.append(joints.create_as_built_joint(doc, "revolute", arm, last, *_hinge_pick(arm)))
        tip, angle, last = tip + round_the(angle, 30), angle + step, arm
    for k in range(count - 1 - chain):
        arm = arms[k % chain]
        part = doc.addObject("Part::Feature", "Screw")
        part.Shape = screw
        part.Placement = arm.Placement * App.Placement(
            V(5 + 2.0 * (k // chain), 0, 0), App.Rotation()
        )
        joints.create_as_built_joint(doc, "rigid", part, arm)
    doc.recompute()
    joints.save_baseline(doc)
    return doc, arms, tip, made


def measure(kind, count, profile=False):
    from fission180 import joints

    name = "%s-%d" % (kind, count)
    began = time.time()
    doc, arms, tip, made = assembly(kind, count)
    print("assembly speed %s built %.0f ms" % (name, 1000 * (time.time() - began)), flush=True)
    profiler = cProfile.Profile()

    def timed(what, limit, run):
        start = work_clock.start()
        if profile:
            profiler.enable()
        out = run()
        profiler.disable()
        took = 1000 * work_clock.since(start)
        print("assembly speed %s %s %.1f ms" % (name, what, took), flush=True)
        check("%s: %s within %d ms" % (name, what, limit), took < limit, "%.0f ms" % took)
        return out

    limits = BOUNDS[count]
    code = timed("solve", limits[4], lambda: joints.solve(doc))
    check("%s: the joints hold" % name, code == 0, code)
    drag = timed("opening a drag", limits[0], lambda: Drag(arms[-1], tip))
    goals = [tip + V(3 * k, -2 * k, 0) for k in range(1, 11)]

    def moves():
        for goal in goals:
            drag.to(goal)

    start = time.time()
    timed("ten moves", 10 * limits[1], moves)
    print("assembly speed %s one move %.1f ms" % (name, 100 * (time.time() - start)))
    end = drag.off(goals[-1])
    check("%s: the end is under the pointer" % name, end < 0.05, end)
    timed("letting go", limits[2], drag.drop)
    check("%s: nothing came apart" % name, not joints.broken_joints(doc))
    timed("a drive", limits[3], lambda: joints.drive_until_contact(made[0], angle=10.0))
    timed("Undo", limits[2], doc.undo)
    if kind == "robot":  # (Enable All Contact: up to 10,000 pairs of parts to keep apart)
        joints.set_contact_mode(doc, "all")
        drag = timed("opening a drag with contact", 3 * limits[0], lambda: Drag(arms[-1], tip))
        timed("five moves with contact", 5 * 5 * limits[1], lambda: [drag.to(g) for g in goals[:5]])
        joints.set_contact_mode(doc, "off")
    if profile:
        pstats.Stats(profiler).sort_stats("cumulative").print_stats(40)


CASES = [(k, n) for k in ("robot", "snake") for n in (20, 60, 150)]


def main(only=None, profile=False):
    for kind, count in CASES:
        if only and "%s-%d" % (kind, count) not in only:
            continue
        try:
            measure(kind, count, profile)
        except Exception:
            check("%s-%d ran" % (kind, count), False, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("assembly speed done %d" % COUNT[0], flush=True)
