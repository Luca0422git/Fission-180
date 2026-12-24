# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design (fission180/generative.py) in real FreeCAD, no window; run by
Fission180Tests/unit/test_generative_freecad.py. Prints "generative BAD <what>" for every failed check and "generative done <n>"
at the end. Here the optimizer, the mesher and the Static Stress check are stand-ins (quick, and the test knows their
answers): what is proven is everything round them. generative_real_check.py has the real ones.

The design: two bosses 20 x 20 x 10 mm with an 8 mm hole, 60 mm apart, and a block to avoid between them."""

import math
import os
import re
import sys
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies, generative as gen, generative_core as core, generative_mill
from fission180 import simulation as sim
from Fission180Tests.headless.sim_benchmarks import material as give_material

os.environ["FISSION180_GENERATIVE"] = "1"  # (what is still kept back is open here)

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("generative %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def near(got, wanted, what, off=1e-6):
    check(got is not None and abs(got - wanted) <= off * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted))


def refused(fn, words, what):
    try:
        fn()
    except (gen.GenerativeError, sim.SimulationError) as exc:
        check(words.lower() in str(exc).lower(), what, "said: %s" % exc)
        return
    check(False, what, "not refused")


def body(doc, name, shape):
    made = doc.addObject("PartDesign::Body", "Body")
    made.Label = name
    step = made.newObject("PartDesign::Feature", "Step")
    step.Shape = shape
    made.Tip = step
    doc.recompute()
    return made


def boss(x):
    return Part.makeBox(20, 20, 10, V(x - 10, -10, 0)).cut(Part.makeCylinder(4, 10, V(x, 0, 0)))


def design(name="Bosses"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    left, right = body(doc, "Left", boss(0)), body(doc, "Right", boss(60))
    away = body(doc, "Tool", Part.makeBox(10, 10, 60, V(25, -5, -30)))
    return doc, left, right, away


def face(thing, test):
    shape = bodies.global_shape(thing)
    return next("Face%d" % (i + 1) for i, f in enumerate(shape.Faces) if test(f))


def hole(thing):
    """The inside of its narrowest hole. (The first cylinder of a ring is its outside: the bracket was held there, 2026-12-24.)"""
    faces = bodies.global_shape(thing).Faces
    inside = [i for i, f in enumerate(faces) if isinstance(f.Surface, Part.Cylinder) and gen._face_words(f) == "the inside of a hole"]
    return thing, "Face%d" % (min(inside, key=lambda i: faces[i].Surface.Radius) + 1)


def top(thing):
    return thing, face(thing, lambda f: isinstance(f.Surface, Part.Plane) and f.normalAt(0, 0).z > 0.9)


def loaded(study, left, right):
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    sim.add_item(study, "load", "force", [hole(right)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})


# -- stand-ins -------------------------------------------------------------------------------------
class Made:
    def __init__(self, shape):
        import numpy as np

        self.shape = shape
        p, t = shape.tessellate(0.1)
        self.points = np.array([tuple(q) for q in p], float)
        if STATE["full"] and STATE["volume"] and len(STATE["asked"]) == 1:  # (the first shape gets no heavier than so much)
            self.facts = {"asked": STATE["volume"], "volume": min(STATE["volume"], STATE["full"]), "shift": 0.0}
        if STATE["thin"]:
            self.facts = STATE["facts"]
        if STATE["said"]:
            self.facts = {"notes": [STATE["said"]]}
        if STATE["rib"]:  # (mm: the thinnest rib, halfway between the bosses)
            self.facts = dict(getattr(self, "facts", None) or {}, volume=STATE["volume"], thinnest=STATE["rib"], thinnest_at=(30.0, 0.0, 5.0))
        self.triangles = np.array(t)


class Setup:
    refused = []

    def __init__(self, props):
        self.material = props


def _finer(level):
    """STATE["finer"]: how many times stronger a body is on a finer mesh, or on each one after the other."""
    steps = STATE["finer"]
    return 1.0 if not level else steps[min(level, len(steps)) - 1] if isinstance(steps, (list, tuple)) else steps


class Check:
    """The "study": the first body gets `ratio` times the safety factor asked, a heavier one more (its mass to the fourth)."""

    ratio, seen = 1.1, []

    def __init__(self, shape, setup, element_size=0.0, like=None, fine=(), rib=None):
        self.shape, self.setup, self.turns, self.size, self.like, self.fine = shape, setup, 0, element_size, like, list(fine)
        self.rib, self.asked = rib, getattr(setup, "asked", None)
        Check.seen.append(self)
        self.message = "no answer"

    def poll(self):
        self.turns += 1
        if self.turns < 3:
            return "running"
        if STATE["breaks"] and len(Check.seen) == STATE["breaks"]:
            raise RuntimeError("the solver is gone")
        if Check.ratio is None or (self.size and STATE["finer"] is None):
            return "failed"
        self.level = 1 + self.like.get("level", 0) if self.size else 0
        volume = STATE["volume"] if STATE["follow"] else self.shape.Volume
        mass = volume * self.setup.material["density"] * 1e-9
        self.result = {
            "level": self.level,
            "safety": Check.ratio * STATE["safety"] * STATE["more"] ** 4 * _finer(self.level),
            "movement": 0.2,
            "stress": 100.0,
            "mass": mass,
            "volume": self.shape.Volume,
            "cases": [{"id": "1", "label": "Load Case 1", "safety": 2.0, "movement": 0.2, "stress": 100.0}],
            "notes": [],
        }
        # (its one load case says what the whole does: with 2.0 there, whatever the body had, no body held a limit above 2)
        self.result["cases"][0]["safety"] = self.result["safety"]
        if STATE["doubt"]:  # (times that: the safety factor without the bound for a crease)
            self.result.update(surely=STATE["doubt"] * self.result["safety"], open="the crease is steep")
        if STATE["sharp"]:  # (times that: the safety factor at a sharp inside corner)
            self.result.update({STATE["kind"]: {"safety": STATE["sharp"] * self.result["safety"], "at": (1.0, 2.0, 3.0)}})
        if STATE["rib"]:
            self.result.update(usual=3.0, element=3.0)
        if self.rib:  # (no mesh gets finer than for 2 mm)
            self.result["rib"] = {"mm": self.rib[1], "size": 0.5 * self.fine[0][1] if self.fine and self.rib[1] > 2.0 else 3.0, "safety": STATE["rib_holds"]}
        if STATE.get("at"):
            self.result["at"] = STATE["at"]
        return "done"

    def cancel(self):
        self.turns = -(10**9)
        self.poll = lambda: "cancelled"


STATE = {"asked": [], "problems": [], "slow": 0.0, "options": [], "refuse": False, "unsound": 0, "bodies": [], "finer": 1.0, "blind": False, "met": True, "breaks": 0}
STATE.update(flat=False, thin=None, said="", shut=None, unlaid=False, full=None, formed=None, thin_shapes=99, over=1.0, rib=None, doubt=None, sharp=None, kind="sharp")  # over: a body comes out so many times heavier than asked
STATE["rib_holds"] = 2.5  # the safety factor at its thinnest rib
STATE["high"] = None  # MPa: the search's own estimate
STATE.update(safety=2.0, first=None, more=1.0, follow=False)  # follow: a heavier body is a stronger one


def stand_in():
    def optimize(problem, options, progress, *_tuning):
        STATE["problems"].append(problem)
        STATE["options"].append(options)
        STATE["asked"].append(options.safety)
        STATE["safety"] = options.safety / core.OVER if options.goal == "light" else STATE["safety"] if STATE["follow"] else 2.0
        if STATE["blind"] and options.goal == "light":
            from fission180.voxel_core import VoxelError

            raise VoxelError("Even the whole part only reaches a safety factor of about 1.2, not 2.")
        if STATE["refuse"] and len(STATE["asked"]) > 1:
            from fission180.voxel_core import VoxelError

            raise VoxelError("Even the whole part is too weak.")
        for i in range(5):
            if not progress(i / 5.0, "round %d" % i, None):
                raise type("Stopped", (Exception,), {})()
            time.sleep(STATE["slow"])

        class Result:
            density = problem.solid.astype(float)
            if options.goal == "stiff" and options.mass and STATE["follow"]:
                cells = options.mass / (problem.density * problem.grid.cell_volume) - problem.keep.sum()
                density[problem.design] = cells / problem.design.sum()
            elif STATE["follow"]:
                density[problem.design] = 0.4
            part, highest = 0.3, STATE["high"]
            notes = ["A note."] if STATE["met"] else ["12 cubes cannot be made the way asked for."]
            met = STATE["met"]
            if STATE["rib"]:  # (the search says that of its ribs)
                met, only_thin, notes = False, STATE["met"], notes[:0 if STATE["met"] else 1] + ["26 % of the shape is thinner than the 4.66 mm its ribs should have: let more."]

        return Result()

    def solid(grid, density, shape, keep, volume, known, progress, *_rule):
        STATE["first"], STATE["volume"] = STATE["first"] or volume, volume
        STATE["more"] = volume / STATE["first"] if STATE["follow"] and not STATE["flat"] else 1.0
        if STATE["thin"]:  # (no body of this study comes out lighter than this part of the first one)
            least = STATE["thin"] * STATE["first"] if len(STATE["asked"]) <= STATE["thin_shapes"] else 0.0
            STATE["facts"] = {"asked": volume, "volume": max(STATE["over"] * volume, least), "shift": 0.0}
            STATE["volume"] = STATE["facts"]["volume"]
        STATE["bodies"].append(volume)
        if STATE["unsound"] or STATE["shut"] and STATE["shut"](volume):
            from fission180.voxel_core import VoxelError

            STATE["unsound"] -= STATE["unsound"] > 0
            raise VoxelError("The body could not be made into a clean solid.")
        slab = Part.makeBox(80, 14 if len(STATE["asked"]) % 2 else 18, 6, V(-10, -7, 2))
        read = []
        for text in [shape] + keep:  # (texts: a thread does not touch the design's shapes)
            read.append(Part.Shape())
            read[-1].importBrepFromString(text)
        return Made(read[0].common(slab).fuse(read[1:]))

    def lay(made, shape, keep, step, tell):
        from fission180 import form_cage

        if STATE["unlaid"]:
            from fission180.voxel_core import VoxelError

            raise VoxelError("This body could not be made into a form.")
        STATE["safety"] = STATE["safety"] if STATE["formed"] is None else STATE["formed"]
        return {"cage": form_cage.box(74.0, 14.0, 6.0, (8, 3, 2), (30.0, 0.0, 5.0)).to_text(), "shape": made.shape.exportBrepToString()}

    gen.ENGINE.update(
        optimize=optimize,
        solid=solid,
        setup=lambda study, keep, row, step: Setup(row),
        cases=lambda setup, grid, solid_: ["case"],
        check=Check,
        form=lay,
    )
    gen._PROBLEM["text"] = None


# -- the checks ------------------------------------------------------------------------------------
def studies_apart():
    doc, left, right, away = design("Apart")
    static = sim.create_study(doc)
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    check(sim.studies(doc) == [static], "a simulation list has no generative study", sim.studies(doc))
    check(gen.studies(doc) == [study], "the generative list has it alone")
    check(study.Label == "Generative Study 1", "its name", study.Label)
    check([b.Label for b in gen.kept(study)] == ["Left", "Right"], "what it keeps")
    gen.set_space(study, avoid=[right])
    check([b.Label for b in gen.kept(study)] == ["Left"], "avoiding a kept body takes it out of the kept ones")
    gen.set_space(study, keep=[left, right], avoid=[away])
    refused(lambda: gen.set_space(study, keep=[left], avoid=[left]), "at once", "kept and avoided at once")
    gen.set_space(study, start=left)
    check(gen.starting(study) is left and gen.kept(study) == [right], "a starting body is not kept as well")
    App.closeDocument(doc.Name)


def checks_before():
    doc, left, right, away = design("Before")
    study = gen.create_study(doc)
    check(any("bodies to keep" in t for _l, t in gen.precheck(study)), "nothing kept is said")
    check(gen.kept(study) == [], "none chosen means none, not every body")
    gen.set_space(study, keep=[left, right], avoid=[away])
    texts = " ".join(t for level, t in gen.precheck(study) if level == "error")
    check("Nothing holds" in texts and "Nothing loads" in texts, "no constraint, no load", texts)
    loaded(study, left, right)
    check(gen.precheck(study) == [], "ready", gen.precheck(study))
    gen.set_space(study, keep=[left])
    check(any("not kept" in t for _l, t in gen.precheck(study)), "a load on a body that is not kept")
    gen.set_space(study, keep=[left, right], avoid=[away])
    wall = body(doc, "Wall", Part.makeBox(2, 400, 400, V(30, -200, -200)))
    gen.set_space(study, avoid=[wall])
    check(any("cut the kept ones off" in t for _l, t in gen.precheck(study)), "a wall between the kept bodies", gen.precheck(study))
    inside = body(doc, "Inside", Part.makeBox(5, 5, 5, V(5, 5, 0)))
    gen.set_space(study, avoid=[inside])
    check(any("overlap" in t for _l, t in gen.precheck(study)), "an avoided body inside a kept one")
    small = body(doc, "Small", Part.makeBox(10, 10, 5, V(-5, -5, 10)))
    gen.set_space(study, avoid=[], start=small)
    check(any("does not touch Right" in t for _l, t in gen.precheck(study)), "a starting shape that misses one", gen.precheck(study))
    gen.set_space(study, start=None)
    refused(lambda: gen.change_settings(study, {"materials": ["unobtainium"]}), "no material", "a material that is not there")
    refused(lambda: gen.change_settings(study, {"light": {"safety": -2}}), "safety", "a negative safety factor")
    gen.change_settings(study, {"light": {"on": False}})
    refused(lambda: gen.generate(study), "objective", "no objective")
    gen.change_settings(study, {"light": {"on": True}, "mirror": [True, False, False]})
    check(gen.precheck(study) == [], "mirrored about the middle", gen.precheck(study))
    gen.change_settings(study, {"planes": [10.0, None, None]})
    check(any("not the same on both sides" in t for _l, t in gen.precheck(study)), "a mirror beside the middle")
    gen.change_settings(study, {"planes": [900.0, None, None]})
    check(any("outside the space" in t for _l, t in gen.precheck(study)), "a mirror outside the space")
    App.closeDocument(doc.Name)


def the_space():
    doc, left, right, away = design("Space")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    gen.change_settings(study, {"margin": 5.0})
    space = gen.Space(study)
    near(space.box[0], -15.0, "the box reaches the margin past the kept bodies")
    near(space.box[5], 15.0, "above too")
    # by hand: the box 90 x 30 x 20 less the tool 10 x 10 x 20, less two holes d 8 that stand 16 mm out on both sides (20 deep),
    # less the room in front of each boss's two end faces, up to the box's end 5 mm on: 20 x 20 at the face, wider on every side by a round
    # of 2.5 cubes that starts level with it, then by a slope of 45 degrees; the box ends 5 mm beside the boss
    cube = core.step_for(space.box, gen.settings(study))
    foot = 2.5 * cube * math.tan(math.pi / 8)
    if 0 < math.hypot(5, 5) - 5 - foot < 0.3 * cube:  # (up to the box's corner, where a sliver would stay)
        foot = math.hypot(5, 5) - 5 + 0.01
    bend, heads, steps = foot / math.tan(math.pi / 8), 0.0, 100000
    for k in range(steps):
        z = 5 * (k + 0.5) / steps
        w = math.sqrt(bend**2 - (bend - z) ** 2) if z < bend * (1 - math.sqrt(0.5)) else foot + z
        # (at each corner a quarter of a disc, cut off by the box: on two sides, and only on one towards the other boss)
        side = min(w, 5.0)
        off = 0.5 * w * w * math.acos(side / w) - 0.5 * side * math.sqrt(w * w - side * side)
        heads += 4 * 5 / steps * (400 + 60 * side + 20 * w + math.pi * w * w - 6 * off - math.pi * 16)
    near(space.shape.Volume, 90 * 30 * 20 - 10 * 10 * 20 - 2 * math.pi * 16 * 20 - heads, "the space's volume", 1e-5)
    screw = Part.makeCylinder(8, 5, V(0, 0, 10))  # (a head with its washer, twice as wide as the hole)
    check(space.shape.common(screw).Volume < 1e-6, "a screw's head has its place on the boss", space.shape.common(screw).Volume)
    gen.change_settings(study, {"holes": False})
    filled = 90 * 30 * 20 - 10 * 10 * 20  # (the holes are free to grow into)
    near(gen.Space(study).shape.Volume, filled, "with the holes given up")
    gen.change_settings(study, {"holes": True, "clearance": 2.0})
    # (14 x 14, its corners rounded by the 2 mm)
    round_ = (14 * 14 - (4 - math.pi) * 4) * 20
    near(gen.Space(study).shape.Volume, 90 * 30 * 20 - round_ - 2 * math.pi * 16 * 20 - heads, "with a clearance of 2 mm", 1e-5)
    gen.change_settings(study, {"clearance": 0.0, "detail": "draft"})
    # an end face round a hole that carries the load itself: the bolt head's room takes nothing of a kept body
    top = right, face(right, lambda f: f.CenterOfMass.z > 9.99)
    pushed = sim.add_item(study, "load", "force", [top], {"magnitude": 10.0, "direction": "vector", "vector": [0, 0, -1]})
    space = gen.Space(study)
    for shape in space.keep:
        near(space.shape.common(shape).Volume, shape.Volume, "a kept body stays whole beside its bolt's room")
    check(not any(s.common(k).Volume > 1e-6 for s in space.taken for k in space.keep if s not in space.holes), "nothing kept is given up")
    doc.removeObject(pushed.Name)
    space = gen.Space(study)
    loaded(study, left, right)
    run = gen.generate(study)
    run.wait(60)
    grid, room, keep = run.place["ground"]
    near(keep.sum() * grid.cell_volume, 2 * (4000 - math.pi * 160), "the kept cubes", 0.13)
    near((room | keep).sum() * grid.cell_volume, space.shape.Volume, "all cubes", 0.12)  # (whole cubes: up to one more each way)
    centres = grid.centers()[room]
    inside = (abs(centres[:, 0] - 30) < 5) & (abs(centres[:, 1]) < 5)
    check(not inside.any(), "no cube where the avoided body is")
    App.closeDocument(doc.Name)


def sheets():
    """A part that is cut comes from one sheet, as thick as what the kept bodies share."""
    doc, left, right, away = design("Sheet")
    study = gen.create_study(doc, keep=[left, right])
    cut = {"way": core.CUT, "along": "z"}
    space = gen.Space(study, cut)
    near(space.box[2], 0.0, "level with the bodies' lower faces")
    near(space.box[5], 10.0, "and with their upper ones")
    check("one sheet 10 mm thick" in space.sheet and not gen.Space(study).sheet, "which the outcome says", space.sheet)
    near(space.shape.Volume, (space.box[3] - space.box[0]) * (space.box[4] - space.box[1]) * 10 - 2 * math.pi * 160, "all of the sheet but the holes")
    left.Tip.Shape = left.Tip.Shape.fuse(Part.makeBox(4, 4, 6, V(-10, -10, 10)))
    doc.recompute()
    space = gen.Space(study, cut)
    near(space.box[5], 16.0, "the room reaches round a taller body")
    near(space.shape.Volume, (space.box[3] - space.box[0]) * (space.box[4] - space.box[1]) * 10 - 2 * math.pi * 160 + 96, "but the sheet stays as thick as what they share")
    left.Tip.Shape = left.Tip.Shape.translated(V(0, 0, 40))
    doc.recompute()
    loaded(study, left, right)
    gen.change_settings(study, {"ways": {core.CUT: {"on": True, "along": ["z"]}}})
    said = [text for _level, text in gen.precheck(study)]
    check(any("share no thickness along Z" in text for text in said), "no sheet that joins them: the pre-check says so", said)
    App.closeDocument(doc.Name)


def round_corners_in_a_cut():
    """A cut part had the avoided body's own corner, 90 degrees all through the sheet, and broke there first at every weight."""
    doc, left, right, away = design("Curves")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    cut = {"way": core.CUT, "along": "z"}
    space = gen.Space(study, cut)
    radius = max(3.0, 1.5 * core.step_for(space.box, gen.settings(study)))
    share = generative_mill.ROUND + 0.02
    wide = 10 + 2 * share * radius
    near(space.taken[-1].Volume, 10 * (wide**2 - (4 - math.pi) * radius**2), "round the avoided body a little more stays free, with round corners")
    tool = bodies.global_shape(away)
    check(tool.common(space.shape).Volume < 1e-6 and tool.common(Part.makeBox(100, 100, 10, V(-20, -50, 0))).cut(space.taken[-1]).Volume < 1e-6, "and the body itself is as free as it was")
    square = [e for e in space.shape.Edges if e.Length > 9.9 and isinstance(e.Curve, Part.Line) and abs(e.CenterOfMass.x - 30) < 8 and abs(e.CenterOfMass.y) < 8]
    turns = [f for f in space.shape.Faces if isinstance(f.Surface, Part.Cylinder) and abs(f.Surface.Radius - radius) < 1e-6]
    check(len(turns) == 4 and len(square) == 8, "four rounds, and only where they run out into the faces is there an edge", (len(turns), len(square)))
    check(not gen.Space(study).shape.isInside(V(25.1, 0, 5), 1e-6, True) and gen.Space(study).shape.isInside(V(24.9, 0, 5), 1e-6, True), "any other way of making has the body as it is")
    gen.change_settings(study, {"clearance": 5.0})
    near(gen.Space(study, cut).taken[-1].Volume, 10 * (20**2 - (4 - math.pi) * 25), "a clearance is round enough by itself")
    App.closeDocument(doc.Name)
    rows = (
        ("a pipe stays as it is", Part.makeCylinder(5, 60, V(0, 0, -30)), 0, None),
        ("a thin pin too", Part.makeCylinder(1, 60, V(0, 0, -30)), 0, None),
        ("a blade, narrower than the rounds", Part.makeBox(1, 20, 60, V(0, 0, -30)), 0, 10 * (20 + 2 * 21 * 3 + math.pi * 9)),
        ("one that ends inside the sheet", Part.makeBox(10, 10, 5), 0, 10 * ((10 + 6 * share) ** 2 - (4 - math.pi) * 9)),
        ("one beside the sheet", Part.makeBox(10, 10, 5, V(0, 0, 20)), 0, None),
    )
    for name, solid, clear, want in rows:
        room = gen._cut_round(solid, 2, 0.0, 10.0, clear, 3.0)
        if want is None:
            check(room is None, name, room)
        else:
            near(room.Volume, want, name)
    slanted = Part.makeBox(10, 10, 60, V(25, -5, -30))
    slanted.rotate(V(30, 0, 5), V(1, 1, 0), 30)
    room = gen._cut_round(slanted, 2, 0.0, 10.0, 0, 3.0)
    check(room.isValid() and slanted.common(Part.makeBox(200, 200, 10, V(-100, -100, 0))).cut(room).Volume < 1e-3, "a slanted body stays free too")


def mouths():
    """The room in front of a hole's end, against volumes by hand: 8 mm deep, a slope to half of that, then upright, 4 mm of round between
    the two and 2 mm at the rim; for any shape it leaves the level of the face in a round of 5 mm."""

    def turned(least, lean=45.0, bend=0.0):
        turn = math.radians(90.0 - lean)  # (from the slope to upright)
        foot = bend * math.tan(0.5 * math.radians(lean))
        aside, cut = foot + 4 / math.tan(math.radians(lean)), 4 * math.tan(0.5 * turn)

        def wide(z):
            if z < bend * (1 - math.cos(math.radians(lean))):
                return least + math.sqrt(bend**2 - (bend - z) ** 2)
            if z < 4 - cut * math.cos(turn):
                return least + foot + z * math.tan(turn)
            if z < 4 + cut:
                return least + aside - 4 + math.sqrt(16 - (4 + cut - z) ** 2)
            return least + aside - (2 - math.sqrt(4 - (z - 6) ** 2) if z > 6 else 0)

        steps = 200000
        return math.pi * 8 / steps * sum(wide(8 * (k + 0.5) / steps) ** 2 for k in range(steps))

    def how(way, lean=45.0, build="-z"):
        return gen._Rooms({"way": way, "along": "z", "up": build}, lean)

    up, top = V(0, 0, 1), V(0, 0, 10)
    hole = Part.makeCylinder(4, 10)
    boss = Part.makeCylinder(9, 10).cut(hole)
    near(sum(s.Volume for s in gen._mouth([boss], top, up, 4.0, how("print"))), turned(9), "a round boss: all of its end face")
    near(sum(s.Volume for s in gen._mouth([boss], top, up, 4.0, how("print", 60.0))), turned(9, 60.0), "as steep as the printer needs")
    near(sum(s.Volume for s in gen._mouth([boss], top, up, 4.0, how("cut"))), math.pi * 81 * 8, "straight for cutting")
    # (12.2 mm wide, a round of 2.88 mm taken off its foot and one of 3.2 mm off its rim: Pappus)
    off = sum(2 * math.pi * (12.2 - r * (10 - 3 * math.pi) / (12 - 3 * math.pi)) * (1 - math.pi / 4) * r**2 for r in (2.88, 3.2))
    near(sum(s.Volume for s in gen._mouth([boss], top, up, 4.0)), turned(9, bend=5), "any shape: a slope on every side, level with the face at first")
    near(sum(s.Volume for s in gen._mouth([boss], top, up, 4.0, how("print", 45.0, "+z"))), math.pi * 12.2**2 * 8 - off, "where a print goes up from the face: a round that starts flush with it")
    check(how("print", 45.0, "+z").key != how("print").key, "each build direction has rooms of its own")
    plate = Part.makeBox(80, 60, 10, V(-20, -30, 0)).cut(hole)
    near(sum(s.Volume for s in gen._mouth([plate], top, up, 4.0)), turned(8, bend=5), "a hole in a plate: a ring round it")
    wall = Part.makeBox(4, 60, 20, V(10, -30, 10))
    room = gen._mouth([boss, wall], top, up, 4.0)
    check(all(s.isValid() and s.common(wall).Volume < 1e-6 for s in room), "another kept body beside it stays whole")


def faces_that_stay():
    """What is held or loaded has to be there in the finished part: said before Generate, and looked at after it."""
    doc = App.newDocument("Stay")
    doc.UndoMode = 1
    rings = [body(doc, "Ring %d" % n, Part.makeCylinder(12, 9, V(x, 0, 0)).cut(Part.makeCylinder(5, 9, V(x, 0, 0)))) for n, x in ((1, 0), (2, 70))]
    study = gen.create_study(doc, keep=rings)
    outside = next("Face%d" % (i + 1) for i, f in enumerate(bodies.global_shape(rings[0]).Faces) if isinstance(f.Surface, Part.Cylinder) and f.Surface.Radius > 11)
    check(hole(rings[0])[1] != outside, "the hole's inside is taken, not the ring's outside", (hole(rings[0]), outside))
    held = sim.add_item(study, "constraint", "fixed", [(rings[0], outside)])
    sim.add_item(study, "load", "force", [hole(rings[1])], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    found = gen.precheck(study)
    check([level for level, _t in found] == ["error"] and held.Label in found[0][1] and "the round outside of Ring 1" in found[0][1] and "inside of the hole" in found[0][1],
          "a hold on a ring's outside: refused, with the face and the cure", found)
    refused(lambda: gen.generate(study), "can grow over", "and Generate does not start")
    collar = Part.makeBox(60, 60, 60, V(-30, -30, -25)).cut([Part.makeCylinder(12, 60, V(0, 0, -25)), Part.makeBox(40, 8, 60, V(0, -4, -25))])
    gen.set_space(study, avoid=[body(doc, "Collar", collar)])
    found = gen.precheck(study)
    check([level for level, _t in found] == ["warning"] and "grow over 1" in found[0][1], "all but a slot of 8 mm kept free: a note", found)
    gen.set_space(study, avoid=[])
    doc.removeObject(held.Name)
    sim.add_item(study, "constraint", "fixed", [hole(rings[0])])
    check(gen.precheck(study) == [], "on the hole's inside: nothing to say", gen.precheck(study))

    side = next(f for f in bodies.global_shape(rings[1]).Faces if isinstance(f.Surface, Part.Cylinder) and f.Surface.Radius > 11)
    inner = bodies.global_shape(rings[1]).getElement(hole(rings[1])[1])
    whole = gen.Space(study).keep
    cover = whole[1].fuse(Part.makeBox(40, 40, 9, V(70, -20, 0)).cut(Part.makeCylinder(5, 9, V(70, 0, 0))))

    class Asked(Setup):
        items = [{"category": "load", "kind": "force", "label": "Force 1", "options": {}, "elements": [side]}, {"category": "constraint", "kind": "fixed", "label": "Fixed 1", "options": {}, "elements": [inner]}]

    check(gen.lost_faces(whole[1], Asked({})) == [], "both faces are whole")
    lost = gen.lost_faces(cover, Asked({}))
    check(len(lost) == 1 and lost[0][0] == "Force 1" and abs(lost[0][1] - 0.5) < 0.01, "half of one is covered", lost)
    before = gen.ENGINE["setup"], gen.ENGINE["solid"]
    gen.ENGINE["setup"] = lambda study_, keep, row, step: Asked(row)
    gen.ENGINE["solid"] = lambda *_a: Made(Part.makeCompound([whole[0].fuse([cover, Part.makeBox(53, 6, 9, V(8, -3, 0))])]).Solids[0])
    try:
        Check.ratio = 1.5
        gen.generate(study).wait(60)
    finally:
        gen.ENGINE["setup"], gen.ENGINE["solid"] = before
    row = gen.rows(study)[0]
    check(row["state"] == core.UNCHECKED and row["safety"] is None, "a part that lost half of a loaded face has no verdict", (row["state"], row["safety"]))
    check("% of the face that Force 1 is on" in row["why"] and "Only 4" in row["why"], "and says why", row["why"])
    check(core.reasons(gen.rows(study))[0] is None, "and is not recommended")
    App.closeDocument(doc.Name)


def no_strips():
    """No face of the space is a strip, for every way of making: strips end up in the finished part. (Rounds that began 0.05 mm before the
    space's side.)"""
    doc, left, right, away = design("Strips")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    ways = [{"way": core.MILL, "ways": ["+z", "-z"], "tool": t} for t in (1, 3, 5, 6, 7, 8, 10, 12)] + [{"way": core.FREE}, {"way": core.CUT, "along": "z"}]
    ways += [{"way": core.PRINT, "up": up, "angle": 45.0} for up in ("+z", "-z", "+y")]
    for margin in (None, 3.0, 5.0, 9.0):
        gen.change_settings(study, {"margin": margin})
        found = []
        for making in ways:
            space = gen.Space(study, making)
            cube = core.step_for(space.box, gen.settings(study))
            found += [(making["way"], making.get("tool"), making.get("up"), row) for row in gen.strips(space, 0.1 * cube)]
            alone = sum(s.Volume for s in space.keep)
            if len(space.shape.Solids) != 1 or space.shape.Volume < 2 * alone:  # (a cut that went wrong left the kept bodies alone)
                found.append((making["way"], making.get("tool"), making.get("up"), len(space.shape.Solids), space.shape.Volume / alone))
        check(not found, "no strip of a face in the space, whatever the way of making (margin %s)" % margin, found[:4])
    thin = Part.makeBox(20, 0.05, 1, V(-10, 9.95, 10))
    left.Tip.Shape = left.Tip.Shape.fuse(thin)
    doc.recompute()
    space = gen.Space(study)
    check(any(2 * f.Area / f.Length < 0.1 for f in space.shape.Faces) and not gen.strips(space, 0.2), "one that a kept body has itself is not the space's fault", gen.strips(space, 0.2))
    App.closeDocument(doc.Name)


def outcomes_made():
    doc, left, right, away = design("Made")
    before = [bodies.global_shape(b).Volume for b in (left, right)]
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(
        study,
        {"detail": "draft", "ways": {"print": {"on": True, "up": ["+z", "+y"]}, "mill": {"on": True}}, "materials": ["steel", "aluminium"]},
    )
    doc.clearUndos()
    Check.ratio, STATE["asked"] = 1.1, []
    run = gen.generate(study)
    check(len(run.tasks) == 8, "four ways, two materials", len(run.tasks))
    refused(lambda: gen.generate(study), "still being worked out", "a second one meanwhile")
    check(run.wait(120) == "done", "all worked out", [(t.state, t.words) for t in run.tasks])
    check(doc.UndoCount == 0, "outcomes are no undo steps", doc.UndoNames)
    found = gen.rows(study)
    # (the stand-in's body has sharp inner corners, which no round cutter reaches: strong enough, but not to be milled)
    check(len(found) == 8 and all(r["state"] == (core.UNMADE if r["making"]["way"] == core.MILL else core.MEETS) for r in found),
          "all meet the limits, the milled ones cannot be made", [(r["making"]["way"], r["state"], r["why"]) for r in found])  # fmt: skip
    near(found[0]["safety"], 2.2, "the safety factor is the check's")
    check(not any(r["stale"] for r in found), "none out of date")
    names = {r["material"] for r in found}
    check(len(names) == 2, "two materials", names)
    heavy = [r for r in found if r["material"] == found[0]["material"]]
    near(heavy[0]["mass"], gen.solid_of(doc.getObject(heavy[0]["name"])).Volume * 7.9e-6 if heavy[0]["material"] == "Steel" else heavy[0]["mass"], "its mass", 0.02)
    points, triangles = gen.mesh_of(doc.getObject(found[0]["name"]))
    near(core.volume(points, triangles), found[0]["volume"], "the kept surface is the solid's", 0.01)
    best, why = core.reasons(found)
    check(best is not None and best["material"] == "Aluminium", "the lightest is recommended", why)
    check([bodies.global_shape(b).Volume for b in (left, right)] == before, "the kept bodies are as they were")
    check(len(bodies.solid_bodies(doc)) == 3, "outcomes are no bodies")
    check(any("A note." in r["notes"] for r in found), "what the optimizer said is kept")
    again(doc, study, left, right)


def again(doc, study, left, right):
    """Generate again, change, save, open."""
    first = {r["key"]: r["name"] for r in gen.rows(study)}
    keys = list(first)[:2]
    run = gen.generate(study, only=keys)
    run.wait(60)
    check(len(run.tasks) == 2, "only the ones chosen", len(run.tasks))
    now = {r["key"]: r["name"] for r in gen.rows(study)}
    check(now == first, "the new outcome takes the old one's place")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-gen-"), "gen.FCStd")
    doc.saveAs(path)
    size = os.path.getsize(path)
    check(size < 2_000_000, "eight outcomes in the file", size)
    before = gen.rows(study)
    name = doc.Name
    App.closeDocument(name)
    # a headset has no SciPy: the design opens there, is recomputed and keeps its outcomes
    kept = {n: sys.modules.pop(n) for n in list(sys.modules) if n.partition(".")[0] == "scipy"}
    sys.modules["scipy"] = None
    try:
        doc = App.openDocument(path)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        study = gen.studies(doc)[0]
        check(gen.rows(study) == before, "read back the same, without SciPy too")
        wrong = [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        check(not wrong and gen.solid_of(gen.outcomes(study)[0]).isValid(), "nothing in the design needs it", wrong)
    finally:
        del sys.modules["scipy"]
        sys.modules.update(kept)
    check([b.Label for b in gen.kept(study)] == ["Left", "Right"] and len(gen.avoided(study)) == 1, "and what it keeps and avoids")
    obj = gen.outcomes(study)[0]
    check(gen.solid_of(obj) is not None and gen.solid_of(obj).isValid(), "the solid too")
    check(sim.studies(doc) == [], "still no simulation study")
    left = gen.kept(study)[0]
    left.Tip.Shape = Part.makeBox(20, 20, 12, V(-10, -10, 0)).cut(Part.makeCylinder(4, 12))
    doc.recompute()
    check(all(r["stale"] for r in gen.rows(study)), "a changed kept body makes them out of date")
    check(core.reasons(gen.rows(study))[0] is None, "and none is recommended")
    left.Tip.Shape = boss(0)
    doc.recompute()
    check(not any(r["stale"] for r in gen.rows(study)), "changed back: they hold again")
    gen.change_settings(study, {"materials": ["steel"]})
    check(all(r["stale"] == (r["material"] != "Steel") for r in gen.rows(study)), "a material that is not asked for any more: out of date, the others are not", [(r["material"], r["stale"]) for r in gen.rows(study)])
    item = sim.items(study, "load")[0]
    sim.update_item(item, opts=dict(sim.item_data(item)["options"], magnitude=900.0))
    check(all(r["stale"] for r in gen.rows(study)), "another force does")
    copy = gen.clone_study(study)
    check(copy.Label == "Generative Study 2" and gen.outcomes(copy) == [], "a copy asks the same and has no outcome", copy.Label)
    check(gen.settings(copy) == gen.settings(study) and len(sim.items(copy)) == 2, "its settings, constraints and loads")
    count = len(doc.Objects)
    gen.delete_study(study)
    check(len(doc.Objects) == count - 1 - 2 - 8, "deleted with its outcomes", count - len(doc.Objects))
    App.closeDocument(doc.Name)


def corrected():
    """The lightest part: the real study decides, and the optimizer is asked again."""
    doc, left, right, away = design("Corrected")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft"})
    STATE["follow"] = True

    def go(ratio, refuse=False, searches=core.SEARCHES):
        Check.ratio = ratio
        STATE.update(asked=[], first=None, refuse=refuse)
        core.SEARCHES, most = searches, core.SEARCHES
        run = gen.generate(study)
        run.wait(60)
        core.SEARCHES = most
        mine = [r for r in gen.rows(study) if r["key"] == run.tasks[0].wish["key"]]  # (another objective's outcome stays beside it)
        return run, (mine or gen.rows(study))[0]

    run, row = go(0.98, searches=1)
    check(len(STATE["asked"]) == 1 and row["tries"] in (2, 3), "a little too weak: the same shape again, a little thicker", (STATE["asked"], row["tries"]))
    near(row["safety"], 0.98 * 2.0 * STATE["more"] ** 4, "the last one is the outcome", 0.001)
    check(row["state"] == core.MEETS and 2.0 <= row["safety"] < 2.9, "and it holds", row["safety"])
    run, row = go(0.3)
    check(len(STATE["asked"]) > 1 and STATE["options"][-1].goal == "stiff" and STATE["options"][-1].mass, "much too weak: another shape of a mass", STATE["asked"])
    check(row["state"] == core.MEETS and 2.0 <= row["safety"] < 2.9, "a little above what was asked at the end", row["safety"])
    run, row = go(2.0)
    check(STATE["more"] < 1 and row["state"] == core.MEETS and 2.0 <= row["safety"] < 2.9, "much too strong: lighter", (STATE["more"], row["safety"]))
    Check.seen.clear()
    run, row = go(1.6)
    check(len(STATE["asked"]) > 1 and STATE["options"][-1].goal == "stiff" and row["tries"] > 1, "one that holds is not the end: another search with less", (STATE["asked"], row["tries"]))
    held = [c.result["mass"] for c in Check.seen if c.result["safety"] >= 2.0]
    check(row["state"] == core.MEETS and row["mass"] == min(held) and len(held) > 1, "the lightest that holds is kept", (row["mass"], held))
    check(row["safety"] < 2.0 * core.ENOUGH or any("stronger than asked" in n for n in row["notes"]), "near what was asked, or why not", (row["safety"], row["notes"]))
    check("on this computer the last time" in gen.how_long(study), "how long it may take is said before the next one", gen.how_long(study))
    check(any("%d weights were tried" % row["tries"] in n for n in row["notes"]), "how many were tried is said", row["notes"])
    STATE["said"] = "An opening of the shape grew shut, because of the material asked for."
    run, row = go(1.6)
    STATE["said"] = ""
    check(sum("grew shut" in n for n in row["notes"]) == 1, "what the body's making says is passed on", row["notes"])
    from fission180.ai.actions import generative_actions

    check(any("grew shut" in str(n) for n in generative_actions._row(row).get("notes", [])), "to the AI too", row["notes"])
    run, row = go(1e-4)
    check(row["state"] == core.BELOW and len(STATE["asked"]) <= core.TRIES, "never strong enough is said", (row["state"], STATE["asked"]))
    check("was found where 2 was asked" in row["why"], "with the numbers", row["why"])
    check("used up" in row["why"] or "no room" in row["why"] or "any heavier" in row["why"], "and why it got no stronger", row["why"])
    check(core.reasons(gen.rows(study))[0] is None, "and not recommended")
    run, row = go(0.3, refuse=True)
    check(run.tasks[0].state == gen.DONE and row["state"] == core.BELOW and row["tries"] == 1, "no stronger one possible: the first stays, marked", row)
    check(any("Even the whole part" in n for n in row["notes"]), "with the reason", row["notes"])
    run, row = go(0.98, searches=1)
    tried = STATE["volume"]
    STATE["full"], count = 1.001 * STATE["first"], len(Check.seen)
    run, row = go(0.98, searches=2)
    check(tried > STATE["first"] and len(STATE["asked"]) == 2 and row["state"] == core.MEETS, "a shape that gets no thicker: another search at once", (STATE["asked"], row["tries"]))
    masses = [c.result["mass"] for c in Check.seen[count:] if c.result and not c.size]
    check(sum(abs(m / masses[0] - 1) < 0.005 for m in masses) == 1, "and the body that missed its weight is no try", masses)
    STATE["full"] = None
    gen.change_settings(study, {"light": {"on": False}, "stiff": {"on": True}})
    STATE["safety"] = 2.0
    run, row = go(0.6)
    check(row["state"] == core.MEETS and row["safety"] >= 2.0 and row["tries"] > 1, "the stiffest without a mass gets heavier until it holds", (row["state"], row["safety"], row["tries"]))
    check(sum("With 30 % of the space, " in n and "until it held: it has %s g." % core.fmt(1e3 * row["mass"], 3) in n for n in row["notes"]) == 1 and not any("evenly" in n for n in row["notes"]), "which is said once, in weights", row["notes"])
    run, row = go(1.5)
    check(row["state"] == core.MEETS and row["tries"] == 1, "one that holds stays as stiff as it is", row["tries"])
    STATE["high"] = gen.materials(study)[0]["yield_mpa"] / 1.0  # (an estimate of 1 where 2 is asked)
    run, row = go(1.5)
    check(len(STATE["asked"]) == 2 and STATE["options"][-1].mass and row["tries"] == 1, "far too weak by the search's own estimate: searched once more with more before any body is made", (STATE["asked"], row["tries"]))
    STATE["high"] = None
    gen.change_settings(study, {"stiff": {"mass": 0.12}})
    run, row = go(0.6)
    check(row["state"] == core.BELOW and row["tries"] == 1, "a mass that was typed stays", (row["state"], row["tries"]))
    said = re.search(r"try about ([0-9.]+) g", row["why"])
    check(said and float(said.group(1)) > 1e3 * row["mass"], "and what may hold is said", row["why"])
    gen.change_settings(study, {"light": {"on": True}, "stiff": {"on": False, "mass": None}})
    Check.seen.clear()
    STATE["finer"] = 0.95
    run, row = go(1.2, searches=1)
    check(row["state"] == core.MEETS and row["tries"] == 1 and len(Check.seen) == 4 and not Check.seen[2].size and Check.seen[3].size > 0 and Check.seen[1].like == Check.seen[0].result and Check.seen[1].size > 0, "a narrow pass is checked again with smaller elements, and so is its form", (row, len(Check.seen)))
    check([c.asked for c in Check.seen] == [2.0] * 4, "and each check knows the safety factor asked for", [c.asked for c in Check.seen])
    near(row["safety"], 2.4 * 0.95, "and the lower number counts")
    check(any("made twice" in n and "2.4" in n and "2.28" in n for n in row["notes"]), "both can be read", row["notes"])
    run, row = go(1.05, searches=1)
    check(row["state"] == core.MEETS and row["tries"] >= 2, "too weak on the finer mesh: another try", (row["tries"], row["safety"]))
    check(any("ribs were made evenly thicker" in n and " g to %s g" % core.fmt(1e3 * row["mass"], 3) in n for n in row["notes"]), "how much was added is said", row["notes"])
    STATE.update(flat=True, finer=1.0)
    Check.seen.clear()
    run, row = go(1.6, searches=1)
    steps = [c.result["mass"] for c in Check.seen if c.result and c.level == 0][:-1]
    check(len(steps) > 3 and steps[-1] < 0.8 * steps[0] and row["mass"] == min(steps), "a strength that does not answer to the weight: down in weight all the same", (steps, row["mass"]))
    label, body = run.space.kept_names[0], run.space.keep[0]
    STATE["at"] = list(body.Vertexes[0].Point)
    Check.seen.clear()
    run, row = go(1.12)  # (three searches, near enough to the limit by the number, and always decided at a kept body)
    STATE["at"] = None
    check(row["tries"] == core.TRIES and row["mass"] == min(c.result["mass"] for c in Check.seen if c.result), "a kept body decides: every weight is used", (row["tries"], row["mass"]))
    check(all(c.like is not None for c in Check.seen[1::2]) and len(Check.seen) == 2 * (core.TRIES + 1), "and each one is checked on a finer mesh too, the form of the chosen one as well", len(Check.seen))
    check(any("%s, a body you keep, decides it" % label in n for n in row["notes"]), "and it is said", row["notes"])
    STATE["thin"] = 0.93
    Check.seen.clear()
    run, row = go(1.6, searches=1)
    STATE.update(flat=False, thin=None)
    check(row["state"] == core.MEETS and any("this shape gets no lighter" in n for n in row["notes"]), "a shape at its lightest is said", (row["mass"], row["notes"]))
    Check.seen.clear()
    STATE["finer"] = [0.9, 0.895]
    run, row = go(1.2, searches=1)
    check(row["state"] == core.MEETS and [c.level for c in Check.seen[:3]] == [0, 1, 2] and Check.seen[2].like == Check.seen[1].result, "a pass that could still fail: a third mesh, and there it has settled", (row["safety"], [c.level for c in Check.seen]))
    check(any("made 3 times" in n for n in row["notes"]), "all three can be read", row["notes"])
    STATE["finer"] = [0.9, 0.84]
    core.TRIES, tries = 1, core.TRIES
    run, row = go(1.2, searches=1)
    check(row["state"] == core.UNCHECKED and row["why"].startswith("Close to the limit") and "got worse with every finer mesh" in row["why"] and core.reasons([row])[0] is None, "worse with every finer mesh: no pass", (row["state"], row["safety"], row["why"]))
    core.TRIES = tries
    run, row = go(1.2, searches=1)
    check(row["tries"] > 1 and STATE["more"] > 1, "and a heavier one is tried", (row["tries"], STATE["more"], row["state"]))
    STATE["finer"] = None
    core.TRIES, tries = 1, core.TRIES
    run, row = go(1.05)
    core.TRIES = tries
    check(row["state"] == core.UNCHECKED and row["why"].startswith("Close to the limit: safety factor 2.1, wanted 2,") and "no answer" in row["why"] and core.reasons([row])[0] is None, "no second check, no pass", (row["state"], row["why"]))
    STATE.update(finer=1.0, met=False)
    run, row = go(1.3)
    check(row["state"] == core.UNMADE and not row["met"] and core.reasons([row])[0] is None, "a search that did not keep what was asked is never recommended", (row["state"], row["met"]))
    check("12 cubes" in core.reasons([row])[1], "the advice says what was missed", core.reasons([row])[1])
    check(any("12 cubes" in n for n in row["notes"]) and "not recommended" in row["why"] and "12 cubes" in row["why"], "and what it was is said", (row["notes"], row["why"]))
    STATE.update(met=True, blind=True)
    run, row = go(1.3)
    check(row["state"] == core.MEETS and STATE["options"][-1].goal == "stiff" and "1.2" not in str(row["why"]) + str(row["notes"]), "the search's own guess of the strength stops nothing and is not shown", (row["state"], row["notes"]))
    STATE.update(unsound=2, bodies=[], blind=False)
    run, row = go(1.0, searches=1)
    check(row["state"] == core.MEETS and len(STATE["asked"]) == 2, "no sound solid: the same shape with thicker ribs, then another shape", (row, STATE["asked"]))
    near(STATE["bodies"][1] / STATE["bodies"][0], core.THICKER_BY, "a step thicker")
    near(STATE["bodies"][2] / STATE["bodies"][0], core.OTHERS[0], "and the other one heavier")
    check(any("2 more bodies did not come out sound" in n for n in row["notes"]), "it is said how many failed", row["notes"])
    STATE["bodies"] = []
    STATE["shut"] = lambda volume: len(STATE["bodies"]) > 1 and volume < 0.93 * STATE["first"]
    Check.seen.clear()
    run, row = go(1.6)
    held = [c.result["mass"] for c in Check.seen if c.result and not c.size]
    check(row["state"] == core.MEETS and row["mass"] < 0.99 * held[0] and len(STATE["bodies"]) > 3, "a lighter body that is refused does not end the search: one in between is found", (row["mass"], held, STATE["bodies"]))
    check(len(STATE["bodies"]) <= core.TRIES + core.UNSOUND, "the first refused ones are extra, the others count as tries", STATE["bodies"])
    STATE.update(bodies=[], shut=lambda volume: len(STATE["bodies"]) > 1)
    run, row = go(1.6)
    check(row["state"] == core.MEETS and row["tries"] == 1, "all others refused: the first one stays", (row["state"], row["tries"]))
    STATE["shut"] = None
    STATE["unsound"] = 99
    run = gen.generate(study)
    run.wait(60)
    check(run.tasks[0].state == "failed" and core.TRIES <= 99 - STATE["unsound"] <= core.TRIES + core.UNSOUND and "clean solid" in run.tasks[0].words, "but not for ever", (run.tasks[0].state, run.tasks[0].words, STATE["unsound"]))
    STATE.update(unsound=0, breaks=2)
    Check.seen.clear()
    run, row = go(2.1)  # (one mesh is enough: the second check is the second try's)
    check(run.tasks[0].state == gen.DONE and row["state"] == core.MEETS and row["tries"] == 1, "a second try that breaks off takes nothing from the first", (run.tasks[0].state, row["tries"]))
    check(any("the solver is gone" in n for n in row["notes"]), "and it is said", row["notes"])
    Check.seen.clear()
    core.TRIES = 1
    run, row = go(1.2, searches=1)
    core.TRIES = tries
    check(run.tasks[0].state == gen.DONE and row["state"] == core.UNCHECKED and "the solver is gone" in row["why"], "nor one of the finer check, which leaves it unchecked", (run.tasks[0].state, row["state"], row["why"]))
    STATE["breaks"] = 0
    real, core.makeability = core.makeability, lambda *_a, **_k: 1 / 0
    run = gen.generate(study)
    state = run.wait(60)
    core.makeability = real
    check(state == gen.DONE and run.tasks[0].state == "failed", "measuring that breaks ends the outcome, not in a circle", (state, run.tasks[0].state))
    STATE.update(refuse=False, follow=False)
    Check.ratio = None
    gen.generate(study).wait(60)
    row = gen.rows(study)[0]
    check(row["state"] == core.UNCHECKED and row["safety"] is None, "a check that failed shows no strength", row)
    Check.ratio = 1.1
    App.closeDocument(doc.Name)


def poor_ones():
    """The real optimizer on a small study with nothing but the part's own weight, where it calls every shape poor: such an outcome may
    be strong enough and is never recommended."""
    from fission180 import shape_opt_core

    doc, left, right, away = design("Poor")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    sim.set_case_gravity(study, sim.active_case(study), {"on": True, "direction": [0, 0, -1], "g": 9810.0})
    gen.change_settings(study, {"detail": "draft", "light": {"on": False}, "stiff": {"on": True}})
    before, cubes, softness, share = dict(gen.ENGINE), core.DETAILS["draft"], shape_opt_core._softness, []

    def soft(result, least, tuning, kept=0.0, heavy=0.0):
        share.append(heavy)
        return 2.0

    gen.ENGINE.update(optimize=shape_opt_core.optimize, setup=gen._setup, cases=gen._cases, check=lambda shape, setup, size=0.0, like=None, **more: Check(
        shape, Setup(gen.materials(study)[0]), size, like, **more))  # fmt: skip
    core.DETAILS["draft"], shape_opt_core._softness = 700, soft
    STATE.update(follow=False, first=None, safety=2.0)
    Check.ratio = 1.5
    try:
        run = gen.generate(study)
        run.wait(100)
    finally:
        gen.ENGINE.update(before)
        core.DETAILS["draft"], shape_opt_core._softness = cubes, softness
    rows = gen.rows(study)
    check(len(rows) == 1 and share and min(share) > 0.9, "a part under its own weight alone", ([t.words for t in run.tasks], share))
    if rows:
        row = rows[0]
        check(row["safety"] >= 2.0 and row["state"] == core.UNMADE and not row["met"], "strong enough, but a poor shape", (row["safety"], row["state"]))
        check("This shape is poor: under its own weight" in row["why"], "with the reason", row["why"])
        check(core.reasons(rows)[0] is None, "and not recommended", core.reasons(rows))
    App.closeDocument(doc.Name)


def cancelled():
    doc, left, right, away = design("Cancel")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft", "ways": {"print": {"on": True}, "mill": {"on": True}}})
    STATE["slow"] = 0.02
    run = gen.generate(study)
    while run.tasks[0].state == gen.WAITING:
        run.poll()
    run.cancel(run.tasks[0])
    run.cancel(run.tasks[1])
    run.wait(60)
    check([t.state for t in run.tasks] == ["cancelled", "cancelled", "done"], "two of three cancelled", [t.state for t in run.tasks])
    check(len(gen.outcomes(study)) == 1, "one outcome")
    run = gen.generate(study)
    run.cancel()
    check(run.wait(60) == "cancelled" and len(gen.outcomes(study)) == 1, "cancelled at once: the old outcome stays", run.state)
    # a command's undo step is open: the outcome waits for it
    run = gen.generate(study, only=[run.tasks[0].wish["key"]])
    doc.openTransaction("Somebody's command")
    left.Label = "Left side"
    end = time.time() + 5
    while time.time() < end and run._ready is None:
        run.poll()
        time.sleep(0.005)
    for _ in range(5):
        run.poll()
    check(run.state == gen.WORKING and len(gen.outcomes(study)) == 1, "it waits while a command is open", run.tasks[0].words)
    doc.abortTransaction()
    App.closeActiveTransaction(True)
    run.wait(20)
    check(len(gen.outcomes(study)) == 2 and left.Label == "Left", "and is kept after the command was cancelled")
    run = gen.generate(study)
    while run.tasks[0].state == gen.WAITING:
        run.poll()
    App.closeDocument(doc.Name)
    run.wait(20)
    check(run.state == "cancelled" and gen.busy() is None, "a closed design ends it")
    STATE["slow"] = 0.0


def undone():
    doc, left, right, away = design("Undone")
    doc.openTransaction("New Generative Study")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    doc.commitTransaction()
    doc.openTransaction("Settings")
    gen.change_settings(study, {"light": {"safety": 3.0}})
    doc.commitTransaction()
    doc.undo()
    near(gen.settings(study)["light"]["safety"], 2.0, "a setting undone")
    doc.redo()
    near(gen.settings(study)["light"]["safety"], 3.0, "and redone")
    doc.undo()
    doc.undo()
    check(gen.studies(doc) == [], "the study undone")
    doc.redo()
    check(len(gen.studies(doc)) == 1 and len(gen.kept(gen.studies(doc)[0])) == 2, "and back")
    App.closeDocument(doc.Name)


def the_real_study():
    """The loads on the cubes and the Static Stress study are the real ones here; only the shape is a stand-in."""
    doc, left, right, away = design("Real")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft", "materials": ["aluminium"], "light": {"safety": 1.5}})
    mine = {k: gen.ENGINE[k] for k in ("setup", "cases", "check")}
    gen.ENGINE.update(setup=gen._setup, cases=gen._cases, check=gen._check)
    STATE["problems"].clear()
    try:
        run = gen.generate(study)
        run.wait(120)
    finally:
        gen.ENGINE.update(mine)
    row = gen.rows(study)[0] if gen.rows(study) else {}
    check(row.get("safety") and row.get("movement"), "a real study checked it", [t.words for t in run.tasks])
    case = STATE["problems"][0].cases[0]
    pushed = [round(float(f), 6) for f in case.forces.sum(axis=0)]
    print("generative real", row.get("safety"), row.get("movement"), row.get("mass"), pushed, flush=True)
    check(max(abs(f) for f in pushed) > 1 and len(case.held) > 0, "the load and the support are on the cubes", pushed)
    check(len(App.listDocuments()) == 1, "no scratch design is left", list(App.listDocuments()))
    App.closeDocument(doc.Name)


def a_form():
    """An outcome as a form: one undo step, the kept bodies exact and the rest of the study's rooms free, however it is pulled."""
    from fission180 import form_cage

    doc, left, right, away = design("Form")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft"})
    STATE.update(follow=False, asked=[], first=None)
    Check.ratio, STATE["safety"] = 1.5, 2.0
    gen.generate(study).wait(60)
    obj = gen.outcomes(study)[0]
    check(not gen.no_form(obj), "a part that holds can become a form", gen.no_form(obj))
    row = gen.rows(study)[0]
    check(row["form"]["safety"] is not None and "below" not in core.form_text(row), "it was checked by itself", core.form_text(row))
    space = gen.Space(study)
    solids = [gen.bodies.global_shape(b) for b in (left, right)]

    def sound(body, what):
        shape = gen.bodies.global_shape(body)
        check(shape.isValid() and len(shape.Solids) == 1, "%s: one sound solid" % what)
        check(sum(k.cut(shape).Volume for k in solids) < 1e-3, "%s: the kept bodies are whole in it" % what)
        check(sum(t.common(shape).Volume for t in space.taken) < 1e-3, "%s: what stays free is free" % what)
        return shape.Volume

    before = doc.UndoCount
    body = gen.create(obj, "form")
    check(doc.UndoCount == before + 1, "one undo step", doc.UndoNames)
    was = sound(body, "the form")
    lead = next(o for o in body.Group if getattr(o, "Proxy", None) is not None and any(isinstance(getattr(o, p), str) and '"points"' in getattr(o, p) for p in o.PropertiesList))
    prop = next(p for p in lead.PropertiesList if isinstance(getattr(lead, p), str) and '"points"' in getattr(lead, p))
    cage = form_cage.Cage.from_text(getattr(lead, prop))
    setattr(lead, prop, cage.copy([(x, y * 1.5, z * 1.6 - 3) for x, y, z in cage.points]).to_text())
    doc.recompute()
    check(sound(body, "pulled wider") > 1.1 * was, "and pulled it is another part")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_generative_"), "form.FCStd")
    name, wide, label = body.Name, body.Shape.Volume, obj.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    near(doc.getObject(name).Shape.Volume, wide, "saved and opened again")
    doc.recompute()
    near(doc.getObject(name).Shape.Volume, wide, "and recomputed")
    check(not gen.no_form(doc.getObject(label)), "the outcome can still become a form")
    App.closeDocument(doc.Name)
    os.remove(path)
    os.rmdir(os.path.dirname(path))
    doc, left, right, away = design("No Form")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    STATE["unlaid"] = True
    gen.generate(study).wait(60)
    STATE["unlaid"] = False
    obj, count = gen.outcomes(study)[0], len(doc.Objects)
    try:
        gen.create(obj, "form")
        check(False, "no form was laid: it is refused")
    except gen.GenerativeError as exc:
        check("solid body" in str(exc) and len(doc.Objects) == count, "no form was laid: refused in words, nothing is left behind", str(exc))
    check(gen.create(obj, "solid") is not None, "the solid is there all the same")
    App.closeDocument(doc.Name)


def renumbered():
    """A change of the design that gives the faces other numbers: the loads and the room in front of them follow."""
    doc, left, right, away = design("Renumbered")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    end = next("Face%d" % (i + 1) for i, f in enumerate(bodies.global_shape(right).Faces) if f.normalAt(0, 0).x > 0.9 and isinstance(f.Surface, Part.Plane))
    load = sim.add_item(study, "load", "force", [(right, end)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(study, {"detail": "draft"})

    def room():
        return sorted(round(s.CenterOfMass.x, 3) for s in gen._in_front(study, gen.Space(study).keep))

    before = room()
    right.Tip.Shape = Part.makeBox(20, 20, 10, V(50, -10, 0)).cut([Part.makeCylinder(4, 10, V(60, 0, 0)), Part.makeBox(3, 3, 10, V(50, -10, 0))])
    doc.recompute()
    now = next("Face%d" % (i + 1) for i, f in enumerate(bodies.global_shape(right).Faces) if f.normalAt(0, 0).x > 0.9 and isinstance(f.Surface, Part.Plane) and f.CenterOfMass.x > 69)
    check(now != end, "the faces have other numbers now", (end, now))
    check(room() == before and before == [77.071], "the room stays in front of the loaded face", (before, room()))
    check(gen._on(load) == [(right, now)] and not [t for level, t in gen.precheck(study) if level == "error"], "and nothing is missing", gen.precheck(study))
    gen.generate(study).wait(60)
    check(gen.rows(study) and not gen.rows(study)[0]["stale"], "its outcome is up to date after the faces were found again")
    right.Tip.Shape = Part.makeSphere(9, V(60, 0, 5)).cut(Part.makeCylinder(4, 20, V(60, 0, -5)))
    doc.recompute()
    lost = [t for level, t in gen.precheck(study) if level == "error"]
    check(any("what it was on is gone" in t for t in lost), "a face that is gone is said", lost)
    refused(lambda: gen.generate(study), "is gone", "and stops Generate")
    App.closeDocument(doc.Name)


def bolts_get_in():
    """Milled from above: over a bolt's head nothing grows, all the way up. Milled from the side, as far as the head needs."""
    doc, left, right, away = design("Bolts")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    sim.add_item(study, "load", "force", [hole(right)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(study, {"detail": "draft", "margin": 25.0})
    box, radius = bodies.global_shape(left).BoundBox, 4.0
    middle = V(0.5 * (box.XMin + box.XMax), 0.5 * (box.YMin + box.YMax), box.ZMax)
    for ways, over in ((["+z", "-z"], False), (["+z"], False), (["+y", "-y"], True)):
        space = gen.Space(study, {"way": "mill", "ways": ways, "tool": 6.0, "depth": None})
        solid = [space.shape.isInside(middle + V(6.0, 0, high), 1e-6, False) for high in (1.0, 2 * radius - 0.5, 2 * radius + 1.0, 24.0)]
        check(solid == [False, False, over, over], "milled from %s: the room over a bolt" % ways, solid)
        check(space.shape.isValid(), "and the space is sound")
    under = gen.Space(study, {"way": "mill", "ways": ["+z"], "tool": 6.0, "depth": None}).shape.isInside(V(middle.x + 6.0, middle.y, box.ZMin - 2 * radius - 1.0), 1e-6, False)
    check(under, "under the other end material may stand: no cutter comes from there")
    App.closeDocument(doc.Name)


def shut_in():
    """A bolt that nobody gets in is said: here the slab the stand-in makes is put over and under the boss."""
    doc, left, right, away = design("Shut")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    sim.add_item(study, "constraint", "fixed", [hole(left)])
    sim.add_item(study, "load", "force", [hole(right)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(study, {"detail": "draft", "margin": 30.0, "materials": ["aluminium"]})
    Check.ratio, real = 1.05, gen.ENGINE["solid"]
    core.TRIES, tries = 1, core.TRIES

    def covered(*args, **more):
        made = real(*args, **more)
        box = bodies.global_shape(left).BoundBox
        lids = [Part.makeBox(box.XLength, box.YLength, 2, V(box.XMin, box.YMin, z)) for z in ((box.ZMax + 12, box.ZMin - 14) if STATE["lids"] else (box.ZMax + 12,))]
        return Made(made.shape.fuse(lids))

    gen.ENGINE["solid"] = covered
    try:
        for STATE["lids"], want in ((True, True), (False, False)):
            gen.generate(study).wait(60)
            said = [n for n in gen.rows(study)[0]["notes"] if "straight into a hole of Left" in n]
            check(bool(said) == want, "a lid over %s" % ("both ends of the hole: said" if want else "one end: the bolt goes in from the other"), gen.rows(study)[0]["notes"])
    finally:
        gen.ENGINE["solid"], core.TRIES = real, tries
    App.closeDocument(doc.Name)


def flat_strip():
    """Beside a flat face that is held, new material keeps a cube away as far out as the face is. (It grew to the face's edge and stood
    there in a sharp notch, where the hold ends: 3.59 of 2 became 1.37 in a part of 20 g; a print's 1.63 became 2.08 with the strip,
    each on its second mesh, 2026-12-24.)"""
    doc, left, right, away = design("Strip")
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    end = next("Face%d" % (i + 1) for i, f in enumerate(bodies.global_shape(left).Faces) if isinstance(f.Surface, Part.Plane) and f.normalAt(0, 0).x < -0.9)
    sim.add_item(study, "constraint", "fixed", [(left, end)])
    sim.add_item(study, "load", "force", [hole(right)], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    gen.change_settings(study, {"detail": "draft", "margin": 12.0, "ways": {"free": {"on": True}, "print": {"on": True, "up": ["+z"]}}})
    box = bodies.global_shape(left).BoundBox
    for making in core.makings(gen.settings(study)):
        space = gen.Space(study, making)
        cube = core.step_for(space.box, gen.settings(study))
        print("[Fission 180] flat strip, %s: a cube %.2f mm" % (making["way"], cube))
        for name, at, out in (("under", V(box.XMin - 0.05, 0, box.ZMin), V(0, 0, -1)), ("over", V(box.XMin - 0.05, 0, box.ZMax), V(0, 0, 1)),
                              ("beside", V(box.XMin - 0.05, box.YMax, 0.5 * (box.ZMin + box.ZMax)), V(0, 1, 0))):
            free = [space.shape.isInside(at + out * (share * cube), 1e-6, False) for share in (0.1, 0.5, 0.95)]
            check(not any(free), "%s: a cube %s a held flat face stays free" % (making["way"], name), free)
    App.closeDocument(doc.Name)


def thin_ones():
    """A wall thinner than the cubes, kept or avoided, is there for the search too; the strength is what the study divides."""
    doc, left, right, away = design("Thin")
    wall = body(doc, "Wall", Part.makeBox(0.2, 60, 60, V(30, -30, -20)))
    study = gen.create_study(doc, keep=[left, right], avoid=[wall])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft", "margin": 40.0})
    run = gen.Run(study)
    grid, free, _keep = run._cubes()
    i = int((30.1 - grid.origin[0]) / grid.step)
    middle = [int((v - grid.origin[a]) / grid.step) for a, v in ((1, 0.0), (2, 5.0))]
    check(not free[i, middle[0], middle[1]] and free[i - 3, middle[0], middle[1]], "a thin avoided wall blocks its cubes")
    check(any(n.startswith("Wall is thinner") for n in run.space.notes), "and it is said", run.space.notes)
    plate = body(doc, "Plate", Part.makeBox(0.3, 20, 20, V(30, -10, 0)))
    gen.set_space(study, keep=[left, right, plate], avoid=[])
    run = gen.Run(study)
    grid, _free, keep = run._cubes()
    check(keep[int((30.1 - grid.origin[0]) / grid.step), int((0 - grid.origin[1]) / grid.step), int((10 - grid.origin[2]) / grid.step)], "a thin kept wall too")
    check(any(n.startswith("Plate is thinner") for n in run.space.notes), "and it is said", run.space.notes)
    row = dict(gen.materials(study)[0], yield_mpa=300.0, ultimate_mpa=450.0)
    near(gen._strength(study, row), 300.0, "the yield strength at first")
    before = gen.fingerprint(study)
    for one in gen.kept(study):
        sim.set_body_basis(study, one, "ultimate")
    near(gen._strength(study, row), 450.0, "the ultimate one when the study says so")
    check(gen.fingerprint(study) != before, "and outcomes from before are out of date")
    near(gen._strength(study, dict(row, ultimate_mpa=200.0)), 200.0, "the lower one of what breaks first")
    now = gen.fingerprint(study)
    gen.change_settings(study, {"planes": [5.0, None, None], "clearance": 3.0})
    check(gen.fingerprint(study) == now, "a setting that does nothing makes nothing out of date")
    refused(lambda: gen.change_settings(study, {"light": {"safety": 12.0}}), "10 at most", "more than the check can show")
    App.closeDocument(doc.Name)


def turned():
    """A ring of four holes turned by 20 degrees: the same volume, middle and second moments, another body all the same."""
    doc, left, right, away = design("Turned")

    def flange(turn):
        out = Part.makeCylinder(20, 10)
        holes = [Part.makeCylinder(2.5, 10, V(13, 0, 0)) for _ in range(4)]
        for i, one in enumerate(holes):
            one.rotate(V(0, 0, 0), V(0, 0, 1), turn + 90 * i)
        return out.cut(holes)

    left.Tip.Shape = flange(0)
    doc.recompute()
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    before = gen.fingerprint(study)
    left.Tip.Shape = flange(20)
    doc.recompute()
    check(gen.fingerprint(study) != before, "a ring of holes turned by 20 degrees makes the outcomes out of date")
    left.Tip.Shape = flange(0)
    doc.recompute()
    check(gen.fingerprint(study) == before, "turned back they hold again")
    App.closeDocument(doc.Name)


def others_stay():
    """A Static Stress study of the whole design does not take the new body in."""
    doc, left, right, away = design("Others")
    static = sim.create_study(doc)
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    loaded(study, left, right)
    gen.change_settings(study, {"detail": "draft"})
    gen.generate(study).wait(60)
    before = [b.Name for b in sim.study_bodies(static)]
    made = gen.create(gen.outcomes(study)[0])
    check([b.Name for b in sim.study_bodies(static)] == before and made.Name not in before, "a study of the whole design keeps its bodies", before)
    doc.undo()
    check(not static.SimBodies and [b.Name for b in sim.study_bodies(static)] == before, "undone with the body")
    App.closeDocument(doc.Name)


def refusal():
    """The FreeCAD beside this one refuses a body: it arrives as what makes the run try thicker ribs, not as the end of it."""
    from fission180.voxel_core import Grid, VoxelError

    grid = Grid((0, 0, 0), 2.0, (6, 6, 6))
    box = Part.makeBox(12, 12, 12).exportBrepToString()
    try:
        gen._solid(grid, grid.centers()[..., 0] * 0.0, box, [], None, None, lambda *_a: True)
        check(False, "an empty body is refused")
    except VoxelError as exc:
        check("Nothing is left" in str(exc), "a refused body is known as one", exc)


def run(parts):
    """The parts one after the other: one that stops is a failed check, and the others still run."""
    import traceback

    for one in parts:
        start = time.time()
        try:
            one()
            print("generative %s: %.1f s" % (one.__name__, time.time() - start))
        except Exception:
            traceback.print_exc()
            check(False, one.__name__, "stopped: %s" % traceback.format_exc().replace("\n", " | "))
    print("generative done %d" % _count[0], flush=True)


def main():
    import inspect

    try:
        inspect.signature(gen.ENGINE["optimize"]).bind("problem", "options", "progress")
        check(True, "the real optimizer takes what a try gives it")
    except TypeError as exc:
        check(False, "the real optimizer takes what a try gives it", exc)
    stand_in()
    run((studies_apart, checks_before, the_space, sheets, round_corners_in_a_cut, mouths, no_strips, faces_that_stay, outcomes_made, corrected, poor_ones, cancelled, the_real_study, undone, a_form, renumbered, turned, bolts_get_in, shut_in, flat_strip, thin_ones, others_stay, refusal))
