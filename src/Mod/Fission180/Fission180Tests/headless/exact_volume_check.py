# SPDX-License-Identifier: LGPL-2.1-or-later
"""The exact volumes (volume_exact, and mass_exact and boolean_guard that use it), in real FreeCAD without a
window: run by Fission180Tests/unit/test_exact_volume_freecad.py. Prints "exact volume OK|BAD <what>" and
"exact volume done <n>".

Against numbers from outside: the formulas of plain bodies; a finished form against the volume inside its own
surface (form_subdiv, another way of working it out); pieces that must add up; a shelled form against the area
of its walls, summed over the thickness (a wall t thick takes away the integral of the area from 0 to t)."""

import math

import FreeCAD as App
import numpy as np
import Part

from Fission180Tests.headless import work_clock

DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("exact volume %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""), flush=True)


def _near(what, got, want, share):
    check(what, got is not None and abs(got / want - 1) < share, "%r for %r" % (got, want))


def _formulas(measure):
    pi, v = math.pi, App.Vector
    box = Part.makeBox(10, 10, 10)
    tube = Part.makeCylinder(5, 10)
    tilted = Part.makeCylinder(5, 10, v(3, 4, 5), v(1, 2, 3))
    bodies = {  # name: (shape, volume, area)
        "a box": (box, 1000, 600),
        "a cylinder": (tube, 250 * pi, 150 * pi),
        "a tilted cylinder": (tilted, 250 * pi, 150 * pi),
        "a box with a hole": (box.cut(Part.makeCylinder(3, 10, v(5, 5, 0))), 1000 - 90 * pi, 600 + 42 * pi),
        "a ball": (Part.makeSphere(5), 500 / 3 * pi, 100 * pi),
        "a ring": (Part.makeTorus(10, 3), 180 * pi**2, 120 * pi**2),
        "a cone": (Part.makeCone(5, 2, 9), 117 * pi, pi * (29 + 7 * math.sqrt(90))),
        "an eighth of a ball": (Part.makeSphere(10).common(Part.makeBox(20, 20, 20)), 500 / 3 * pi, 125 * pi),
        "two crossing cylinders": (
            Part.makeCylinder(5, 20, v(0, 0, -10)).common(Part.makeCylinder(5, 20, v(0, -10, 0), v(0, 1, 0))),
            16 / 3 * 125, 16 * 25),
    }  # fmt: skip
    for name, (shape, volume, area) in bodies.items():
        found = measure(shape.Solids[0])
        _near("%s: volume" % name, found and found.volume, volume, 1e-8)
        _near("%s: area" % name, found and found.area, area, 1e-5)
    # its middle and its moments: a cylinder's about its own middle, m (3 r^2 + h^2) / 12 and m r^2 / 2
    found, mass = measure(tilted), 250 * pi
    axis = np.array([1, 2, 3]) / math.sqrt(14)
    middle = np.array([3, 4, 5]) + 5 * axis
    check("a tilted cylinder: its middle", np.abs(np.array(found.center) - middle).max() < 1e-5, found.center)
    across, along = mass * (3 * 25 + 100) / 12, mass * 25 / 2
    want = across * np.eye(3) + (along - across) * np.outer(axis, axis)
    check("a tilted cylinder: its moments", np.abs(np.array(found.inertia) - want).max() < 1e-6 * across)


def _forms(measure):
    from fission180 import boolean_guard, form_brep, mass_exact
    from Fission180Tests.headless import form_solid_measure, form_solid_search

    _edits, cage = form_solid_search.case(97)
    shape = form_brep.build(cage).shape
    want, solid = form_solid_measure.volume_of(cage), shape.Solids[0]
    _near("a rough form: the volume inside its own surface", measure(solid).volume, want, 1e-6)
    _near("the same in Mass", mass_exact.volume(shape), want, 1e-6)
    box = Part.makeBox(40, 40, 40)
    box.translate(shape.BoundBox.Center + App.Vector(3, 2, 1))
    parts = {"join": shape.fuse(box), "cut": shape.cut(box), "intersect": shape.common(box)}
    v = {name: sum(measure(s).volume for s in part.Solids) for name, part in parts.items()}
    _near("cut and shared add up to the form", v["cut"] + v["intersect"], measure(solid).volume, 1e-7)
    _near("joined and shared add up to both", v["join"] + v["intersect"], measure(solid).volume + 64000, 1e-7)
    for name, part in parts.items():  # FreeCAD's numbers made a right join "bigger than both together"
        wrong = boolean_guard.judge(part, boolean_guard._Facts(shape, [box]), name)[0]
        check("%s: not taken for a wrong one" % name, not wrong, wrong)
    wrong = boolean_guard.judge(shape.copy(), boolean_guard._Facts(shape, [box]), "join")[0]
    check("a join that left the box out is still found", bool(wrong))


def _sound_inputs(_measure):
    """Whether the bodies of a boolean are sound takes long on big ones, and says something only about an answer that
    is not sound, or none: a right answer is given without asking it."""
    from fission180 import boolean_guard, form_brep, shape_checks
    from fission180.piecewise import in_pieces
    from Fission180Tests.headless import form_solid_search

    _edits, cage = form_solid_search.case(97)
    form = form_brep.build(cage).shape
    box = Part.makeBox(40, 40, 40)
    box.translate(form.BoundBox.Center + App.Vector(3, 2, 1))
    real, asked, broken = shape_checks.is_valid, [], []

    def is_valid(shape):
        name = "form" if shape.isSame(form) else "box" if shape.isSame(box) else "answer"
        asked.append(name)
        return name not in broken and real(shape)

    def tried():
        """The ways gone through when no answer is a sound one: (fuzzy value, one at a time, was the tool moved)."""
        ways, do = [], boolean_guard._do

        @in_pieces
        def noted(base, tools, operation, fuzzy=0.0, one_by_one=False):
            yield
            ways.append((fuzzy, one_by_one, not tools[0].isSame(box)))
            return do(base, tools, operation, fuzzy, one_by_one)

        boolean_guard._do = noted
        try:
            boolean_guard.run(form, [box], "join")
            return None
        except boolean_guard.BooleanRefused:
            return ways
        finally:
            boolean_guard._do = do

    shape_checks.is_valid = is_valid
    try:
        boolean_guard.run(form, [box], "join")
        check("a right join: only the answer is checked", asked == ["answer"], asked)
        broken[:] = ["answer"]
        ways = tried() or []
        check("no sound answer: the bodies are checked then", {"form", "box"} <= set(asked), sorted(set(asked)))
        check("... and the ways for forms come last", [w[2] for w in ways] == [False] * 5 + [True] * 2, ways)
        check("... after the last fuzzy value", len(ways) == 7 and ways[4][0] == boolean_guard.COARSE, ways)
        broken[:] = ["answer", "box"]
        joined = boolean_guard.run(form, [box], "join")
        check("a body that is not sound itself asks no sound answer", joined.Volume > form.Volume)
    finally:
        shape_checks.is_valid = real


def _beside_a_big_tool(_measure):
    """A small body and a box of 200 mm: the box's size says nothing about how exact the small one is."""
    from fission180 import boolean_guard

    ball, half = Part.makeSphere(3), Part.makeBox(200, 200, 200, App.Vector(-100, 0, -100))
    for operation in ("cut", "intersect"):
        try:
            got = boolean_guard.run(ball, [half], operation).Volume
        except boolean_guard.BooleanRefused as exc:
            got = str(exc)[:90]
        got = got if isinstance(got, float) else None
        _near("half a small ball (%s a big box)" % operation, got, 18 * math.pi, 1e-6)
    facts = boolean_guard._Facts(ball, [half])
    check("a cut that took nothing away is found", bool(boolean_guard.judge(ball.copy(), facts, "cut")[0]))


def _walls(measure):
    from fission180 import form_brep, form_cage as fc, shelling

    cage = fc.box(100, 60, 30, (4, 2, 2))
    shape = form_brep.build(cage).shape
    wall = shelling.build(shape, [], {"inside": 2.0})
    places, weights = np.polynomial.legendre.leggauss(4)
    areas = [measure(shape.makeOffsetShape(-(1 + x), 1e-7, False, False, 0, 0, False).Solids[0]).area for x in places]
    _near("a shelled form: the areas of its walls, summed", measure(wall.Solids[0]).volume, weights @ areas, 1e-5)


def _by_code(measure):
    """Shapes a Code step makes (2026-12-23): a coil, whose wall goes right round in one rational stretch,
    and a lofted wall through 96 points, that took 25 s."""

    from fission180 import code_run

    coil = code_run.run_here("make(circle(2).sweep(helix(20, 5, 30)))").shape
    _near("a coil", measure(coil).volume, math.pi * 6 * math.hypot(20 * math.pi, 5), 1e-6)
    ball = Part.makeSphere(10).toNurbs().Solids[0]
    _near("a ball as one rational patch", measure(ball).volume, 4000 * math.pi / 3, 1e-9)
    shade = code_run.run_here("""def ring(d, z):
    return polygon([((d / 2 + 2 * cos(8 * a)) * cos(a), (d / 2 + 2 * cos(8 * a)) * sin(a))
                    for a in [i * 3.75 for i in range(96)]], smooth=True).move(z=z)
make(loft([ring(90, 0), ring(85, 40), ring(60, 80)]))""").shape
    began = work_clock.start()
    got = measure(shade).volume
    took = work_clock.since(began)
    # (across: pi (r2 + 2) for r + 2 cos 8a; r along the height is the parabola through 45, 42.5 and 30)
    r = np.polyfit([0, 40, 80], [45, 42.5, 30], 2)
    squares = np.polyval(np.polyint(np.polymul(r, r)), 80)
    _near("a wall lofted through 96 points", got, math.pi * (squares + 2 * 80), 2e-4)
    check("it is read in a moment", took < 5.0, "%.2f s" % took)


def _many_faces(measure):
    """A smooth plate full of holes, more faces than the slabs are cut for (mass_exact.MAX_FACES): the number a person
    sees was FreeCAD's own, up to 3 % off on a part with long smooth walls (2026-12-23)."""
    from fission180 import face_facts, mass_exact, volume_exact
    from fission180.ai import spline_def, spline_fit

    ring = [i * math.pi / 14 for i in range(28)]
    around = [[(52 + 9 * math.cos(7 * a)) * math.cos(a), (52 + 9 * math.cos(7 * a)) * math.sin(a)] for a in ring]
    outline = spline_def.build(spline_fit.through(around, closed=True), lambda p: App.Vector(*p, 0))
    at, weights = np.polynomial.legendre.leggauss(8)  # (exact for the polynomial between two knots)
    knots, flat = outline.getKnots(), 0.0
    for a, b in zip(knots, knots[1:]):
        for x, w in zip(at, weights):
            p, d = outline.getD1((a + b) / 2 + x * (b - a) / 2)
            flat += w * (b - a) / 4 * (p.x * d.y - p.y * d.x)
    places = [App.Vector(3 * i, 3 * j, -1) for i in range(-10, 11) for j in range(-10, 11)]
    plate = Part.Face(Part.Wire(outline.toShape())).extrude(App.Vector(0, 0, 6))
    part = plate.cut([Part.makeCylinder(1, 8, p) for p in places]).Solids[0]
    want = (abs(flat) - len(places) * math.pi) * 6
    own = abs(part.Volume / want - 1)
    check("a plate of %d faces: FreeCAD's own number is off" % len(part.Faces), own > 1e-6, own)
    check("... and it has more faces than the slabs take", len(part.Faces) > mass_exact.MAX_FACES)
    _near("... its volume", mass_exact.volume(part), want, 1e-9)
    _near("... in its properties", mass_exact.solid_properties(part)["volume"], want, 1e-9)
    # the next step of its timeline: only the faces it changed are read
    next_ = part.cut(Part.makeCylinder(1.2, 8, App.Vector(40, 0, -1))).Solids[0]
    read, share = [], volume_exact._share
    volume_exact._share = lambda face, origin: read.append(face) or share(face, origin)
    try:
        got = measure(next_)
    finally:
        volume_exact._share = share
    check("one more hole: only the changed faces are read", 0 < len(read) <= 3, len(read))
    _near("... and its volume is right", got.volume, want - 1.44 * math.pi * 6, 1e-9)
    face_facts.forget()
    _near("... as read from nothing", measure(next_).volume, got.volume, 1e-12)


def _pairs(measure):
    """Round bodies that cut into each other (2026-12-23: two rings came out 0.14 % too large, after 1 to 11 s). What
    both have, and what only one has, add up to the body, whose volume and area are a formula; no line of a cut is known
    to one of the numbers only. And every one is read by the quick way."""
    import random

    from fission180 import mass_exact

    dice, pi, v = random.Random(1423), math.pi, App.Vector

    def body():
        kind = dice.choice(("ball", "ring", "cone", "bar"))
        a, b, h = dice.uniform(6, 12), dice.uniform(1.5, 4), dice.uniform(6, 18)
        if kind == "ball":
            shape, volume, area = Part.makeSphere(a / 1.5), 4 / 3 * pi * (a / 1.5) ** 3, 4 * pi * (a / 1.5) ** 2
        elif kind == "ring":
            shape, volume, area = Part.makeTorus(a, b), 2 * pi**2 * a * b * b, 4 * pi**2 * a * b
        elif kind == "cone":
            shape, volume = Part.makeCone(a / 1.5, b, h), pi * h / 3 * ((a / 1.5) ** 2 + a / 1.5 * b + b * b)
            area = pi * ((a / 1.5) ** 2 + b * b + (a / 1.5 + b) * math.hypot(h, a / 1.5 - b))
        else:
            shape, volume, area = Part.makeCylinder(b * 2, h), pi * (2 * b) ** 2 * h, 4 * pi * b * (2 * b + h)
        way = v(dice.uniform(-1, 1), dice.uniform(-1, 1), 1.01)
        at = v(*[dice.uniform(-7, 7) for _ in range(3)])
        shape.Placement = App.Placement(at, App.Rotation(way, dice.uniform(0, 360)))
        return kind, shape, volume, area

    read, slow, worst, faces = 0, [], (0.0, ""), (0.0, "")
    for number in range(60):
        (kind, one, volume, _a1), (other_kind, two, volume2, _a2) = body(), body()
        name = "%s and %s, pair %d" % (kind, other_kind, number)
        parts = [one.common(two), one.cut(two), one.fuse(two), two.cut(one)]
        if not all(p.isValid() and p.Solids for p in parts):
            continue
        both, first, whole, second = (mass_exact.volume(p) for p in parts)
        read += 1
        slow += [name for p in parts for solid in p.Solids if measure(solid) is None]
        off = max(abs(both + first - volume), abs(both + second - volume2), abs(whole + both - volume - volume2))
        worst = max(worst, (off / (volume + volume2), name))
        for p in parts:
            for solid in p.Solids:
                found = measure(solid)
                if found is not None:
                    total = sum(mass_exact.area(f) for f in solid.Faces if f.Orientation in ("Forward", "Reversed"))
                    faces = max(faces, (abs(total / found.area - 1), name))
    check("round pairs: enough of them", read >= 30, read)
    check("round pairs: every solid is read by the quick way", not slow, slow)
    check("round pairs: the parts add up to the bodies", worst[0] < 2e-6, worst)
    check("round pairs: the areas of the faces add up to the solid's", faces[0] < 1e-6, faces)


def main():
    from fission180 import volume_exact

    for part in (_formulas, _pairs, _forms, _sound_inputs, _by_code, _beside_a_big_tool, _walls, _many_faces):
        try:
            part(volume_exact.measure)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc))
    print("exact volume done %d" % DONE[0], flush=True)
