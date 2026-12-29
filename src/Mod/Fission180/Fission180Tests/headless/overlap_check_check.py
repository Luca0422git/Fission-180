# SPDX-License-Identifier: LGPL-2.1-or-later
"""The interference check of a design with many bodies (fission180/overlap_check.py), in real FreeCAD; run by
Fission180Tests/unit/test_overlap_check_freecad.py.

The design here is made up: a tray with posts, pins in its holes, a cover that is too low, a coil round a post, a
waved plate, a case with a loose block inside its closed space, and copies of all that. Every pair is also compared
the plain way (a boolean for each, as it was until 2026-12-28), and must share the same, touching ones too.

How much was worked out is counted (overlap_look.COUNTS), not timed."""

import math
import os
import random
import time
import traceback

import FreeCAD as App
import Part

from fission180 import analysis, body_gap, mass_exact, overlap_check, overlap_pool
from fission180 import overlap_look as look

V = App.Vector
CASES = []
NEAR = [1e-3]  # of an overlap: how far its shape may be from its volume (columns along rays are only near it)


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\noverlaps BAD %s" % text, flush=True)


def plain(a, b, touching=False):
    """(volume, area of the shared faces) by the kernel alone, with the way of before."""
    common = analysis._common(a, b)
    volume = mass_exact.volume(common)
    if volume > analysis.VOLUME_EPS:
        return volume, 0.0
    if touching:
        shared = analysis._touching(body_gap.Measured(a), body_gap.Measured(b))
        if shared is not None:
            return 0.0, shared.Area
    return 0.0, None


def all_plain(named, touching):
    out = {}
    for i, (a, sa) in enumerate(named):
        for b, sb in named[i + 1 :]:
            box = sa.BoundBox
            box.enlarge(1e-3)
            if box.intersect(sb.BoundBox):
                volume, area = plain(sa, sb, touching)
                if volume or area is not None:
                    out[a, b] = volume, area
    return out


def told(named, touching=False, **more):
    rows = analysis.interference(named, touching, **more)
    for a, b, volume, shape in rows:
        if volume and abs(mass_exact.volume(shape) - volume) > NEAR[0] * volume:
            bad("%s and %s: %g mm3, but the shape has %g" % (a, b, volume, mass_exact.volume(shape)))
    return {(a, b): (volume, 0.0 if volume else shape.Area) for a, b, volume, shape in rows}


def same(what, want, got):
    if set(want) != set(got):
        bad("%s: only the plain way %s, only the quick way %s" % (what, set(want) - set(got), set(got) - set(want)))
    for pair in set(want) & set(got):
        for one, other in zip(want[pair], got[pair]):
            if (one is None) != (other is None) or (one and abs(one - other) > 1e-4 * one + 1e-6):
                bad("%s: %s share %s, not %s" % (what, pair, got[pair], want[pair]))


def coil(radius, pitch, height, wire):
    path = Part.makeHelix(pitch, height, radius)
    section = Part.Wire(Part.makeCircle(wire, V(radius, 0, 0), V(0, 1, 0)))
    return Part.Wire(path).makePipeShell([section], True, True)


def waved(x, y, z):
    """A plate with a free-form top."""
    rows = [[V(x + 6 * i, y + 6 * j, z + math.sin(i * 1.3 + j)) for j in range(6)] for i in range(6)]
    top = Part.BSplineSurface()
    top.interpolate(rows)
    return top.toShape().extrude(V(0, 0, -4))


def unit():
    """The bodies of one component, at its own origin."""
    tray = Part.makeBox(60, 40, 6)
    for x in (10, 30, 50):
        tray = tray.cut(Part.makeCylinder(3, 6, V(x, 10, 0)))
    tray = tray.fuse(Part.makeCylinder(4, 20, V(30, 30, 6)).fuse(Part.makeBox(4, 4, 9, V(2, 32, 6)))).removeSplitter()
    pin = Part.makeCylinder(3, 14).fuse(Part.makeCylinder(5, 2, V(0, 0, 14)))
    case_ = Part.makeBox(16, 16, 16, V(42, 22, 6)).cut(Part.makeBox(12, 12, 12, V(44, 24, 8)))
    return [
        ("tray", tray, V()),
        ("pin fits", pin, V(10, 10, -8)),  # (its head's underside lies on the tray's top)
        ("pin too long", pin, V(30, 10, -10)),
        ("pin beside", pin, V(20, 10, -8)),
        ("cover", Part.makeBox(60, 40, 3), V(0, 0, 14)),
        ("coil", coil(5, 3, 7, 0.4), V(30, 30, 6.6)),
        ("wave", waved(0, 0, 0), V(22, 0, 12.5)),
        ("case", case_, V()),
        ("loose block", Part.makeBox(5, 5, 5), V(47, 27, 9)),
        ("sunk block", Part.makeBox(3, 3, 3), V(1, 20, 1)),
        ("block with room", Part.makeBox(4, 4, 6), V(15, 20, 6.04)),
    ]


UNIT = []
UNITS = [App.Placement(V(0, 0, 0), App.Rotation()),
         App.Placement(V(200, 30, 5), App.Rotation(V(1, 2, 3), 40)),
         App.Placement(V(58, 0, 0), App.Rotation())]  # fmt: skip


def design(units=UNITS, moved=None):
    """[(name, solid in design coordinates)]; moved: {unit: placement on top of its own}."""
    if not UNIT:
        UNIT.extend(unit())  # (made once: linked copies of a body, and a body that nobody changed, keep their shape)
    out = []
    for k, place in enumerate(units):
        if moved and k in moved:
            place = moved[k].multiply(place)
        for name, shape, at in UNIT:
            shape = Part.Shape(shape)
            shape.Placement = place.multiply(App.Placement(at, App.Rotation())).multiply(shape.Placement)
            out.append(("%s %d" % (name, k), shape))
    return out


def outside(on):
    overlap_check.OUTSIDE[0], overlap_check.HEAVY = (True, 0) if on else (False, 0)


@case
def every_pair():
    """The same as the plain way: here, in the other programs, with touching ones and without."""
    named = design()
    for touching in (True, False):
        want = all_plain(named, touching)
        for on in (False, True):
            outside(on)
            look.forget()
            look.reset_counts()
            before = overlap_pool.STATE["jobs"]
            same("touching %s, outside %s" % (touching, on), want, told(named, touching))
            if on != (overlap_pool.STATE["jobs"] > before):
                bad("outside %s: %s" % (on, overlap_pool.STATE))
    for pair in (("tray 0", "sunk block 0"), ("tray 0", "pin too long 0"), ("coil 0", "wave 0"), ("case 0", "cover 0")):
        if not want.get(pair, want.get(pair[::-1])):
            bad("%s should overlap" % (pair,))
    if abs(want.get(("tray 0", "sunk block 0"), (0,))[0] - 27.0) > 1e-6:
        bad("the sunk block's 27 mm3 are %s" % (want.get(("tray 0", "sunk block 0")),))
    if ("case 0", "loose block 0") in want or ("tray 0", "block with room 0") in want:
        bad("a block with room round it overlaps")


@case
def only_what_moved():
    """The second check compares nothing, one after a move only the pairs of what moved, copies one time."""
    outside(False)
    look.forget()
    look.reset_counts()
    here = design()
    told(here)
    first = dict(look.COUNTS)
    every = first["kernel"] + first["apart"] + first["inside"]
    if first["meshes"] > len({id(s) for _n, s, _at in unit()}):
        bad("a mesh for each copy: %s" % first)
    if first["kept"] < 0.4 * every:
        bad("copies of the same pair were compared again: %s" % first)
    if first["kernel"] > 0.7 * every:
        bad("the kernel compared most pairs: %s" % first)
    look.reset_counts()
    told(design())
    if look.COUNTS["kernel"] or look.COUNTS["apart"] or look.COUNTS["inside"] or look.COUNTS["meshes"]:
        bad("compared again without a change: %s" % look.COUNTS)
    # everything carried off together: nothing is new (but boxes that meet only now that all of it is turned)
    look.reset_counts()
    away = App.Placement(V(5, -7, 11), App.Rotation(V(0, 1, 1), 25))
    told(design([away.multiply(u) for u in UNITS]))
    if look.COUNTS["kernel"] or look.COUNTS["inside"] or look.COUNTS["apart"] > 0.2 * every:
        bad("compared again though all moved together: %s" % look.COUNTS)
    # one unit moves into the next one: only pairs between the two are new
    look.reset_counts()
    down = {2: App.Placement(V(-6, 0, 1.5), App.Rotation())}
    named = design(moved=down)
    ends = [look.known(s)[0].ends(look.known(s)[1]) for _n, s in named]
    between = sum(1 for i, j in overlap_check._near(ends) if (i < 11) != (j < 11) and j >= 22)
    got = told(named)
    done = look.COUNTS["kernel"] + look.COUNTS["apart"] + look.COUNTS["inside"]
    if not 0 < done <= between:
        bad("one unit moved: %d pairs compared, %d are between the two" % (done, between))
    same("one unit moved", all_plain(named, False), got)


@case
def without_the_kernel():
    """What is said without the kernel is never wrong: bodies at random places."""
    rng = random.Random(5)
    shapes = [s for _n, s, _at in unit()] + [Part.makeSphere(9), Part.makeTorus(14, 3), Part.makeCone(8, 2, 20)]
    shapes += [Part.makeBox(80, 80, 80, V(-40, -40, -40)), Part.makeSphere(2)]
    known = [look.Known(s.copy()) for s in shapes]
    said = {look.APART: 0, look.FIRST: 0, look.SECOND: 0, None: 0}
    for _k in range(260):
        i, j = rng.randrange(len(shapes)), rng.randrange(len(shapes))
        turn = App.Rotation(V(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)), rng.uniform(0, 360))
        a, b = known[i], known[j]
        way = App.Placement(V(*[rng.uniform(-1, 1) * 22 for _ in range(3)]), turn)
        verdict = look.relation(a, b, way)
        said[verdict] += 1
        if verdict is None:
            continue
        one, other = look.standing(a, App.Placement()), look.standing(b, way)
        volume = abs(one.common(other).Volume)
        want = {look.APART: 0.0, look.FIRST: a.volume, look.SECOND: b.volume}[verdict]
        if abs(volume - want) > 1e-4 * max(want, 1.0):
            bad("shapes %d and %d at %s: %s, but they share %g" % (i, j, way, verdict, volume))
    if not said[look.APART] or not said[look.FIRST] + said[look.SECOND]:
        bad("nothing was said without the kernel: %s" % said)
    # nearly touching, touching, hardly in each other: none of it is said from the meshes
    block, ball = look.Known(Part.makeBox(10, 10, 10)), look.Known(Part.makeSphere(5))
    for gap in (-0.05, 0.0, 1e-6, 0.05):
        if look.relation(block, ball, App.Placement(V(5, 5, 15 + gap), App.Rotation())) is not None:
            bad("a ball %g mm above a block was not compared" % gap)
    if look.relation(block, ball, App.Placement(V(5, 5, 15.5), App.Rotation())) != look.APART:
        bad("a ball half a millimetre above a block is clear of it")


@case
def stopped():
    """Cancel in the middle: at once, the programs at work are ended, and the next check is right."""
    named = design()
    outside(True)
    look.forget()
    told(named[:11])  # (the programs are there)
    look.forget()
    before = overlap_pool.STATE["dropped"]
    seen = []

    def stop(done, whole):
        seen.append((done, whole))
        if done:
            raise body_gap.Stopped()

    body_gap.STEP[0] = stop
    began = time.monotonic()
    try:
        told(named)
        bad("Cancel was not heard")
    except body_gap.Stopped:
        pass
    finally:
        body_gap.STEP[0] = None
    pool = overlap_pool._POOL["pool"]
    if overlap_pool.STATE["dropped"] != before + 1 or pool.busy():
        bad("the comparing went on after Cancel: %s" % overlap_pool.STATE)
    if not seen or seen[-1][1] < 100 and seen[-1][1] < len(named):
        bad("how far it is was not said: %s" % seen[-3:])
    print("\nstopped after %.1f s" % (time.monotonic() - began), flush=True)
    outside(True)
    same("after a Cancel", all_plain(named[:11], False), {k: v for k, v in told(named).items() if k[0][-1] == k[1][-1] == "0"})


@case
def too_long():
    """OpenCASCADE does not come back: the pair is counted along rays, and the check ends."""
    outside(True)
    look.forget()
    a, b = look.Known(Part.makeBox(10, 10, 10)), look.Known(Part.makeCylinder(4, 20, V(5, 5, 5)))
    here, beside = App.Placement(), App.Placement(V(0.5, 0, 0), App.Rotation())
    keep, overlap_pool.LIMIT_S[0], NEAR[0] = overlap_pool.LIMIT_S[0], 0.0, 0.01
    before = overlap_pool.STATE["too_long"]
    try:
        got = told([("a", (a, here)), ("b", (b, here))])
        if overlap_pool.STATE["too_long"] == before:
            bad("no pair took too long")
        rays = overlap_pool.STATE["too_long"]
        again = told([("a", (a, here)), ("b", (b, beside))])
        if overlap_pool.STATE["too_long"] > rays + 1:
            bad("the pair was tried again at its next place")
    finally:
        overlap_pool.LIMIT_S[0], NEAR[0] = keep, 1e-3
    want = math.pi * 16 * 5
    for found in (got, again):
        if abs(found.get(("a", "b"), (0,))[0] - want) > 0.02 * want:
            bad("counted along rays: %s, not %g" % (found, want))


@case
def only_some_pairs():
    """A component put in is compared with the others, not the others among themselves."""
    outside(False)
    look.forget()
    named = design()[:11]
    whole = told(named)
    look.reset_counts()
    some = told(named, wanted=lambda i, j: i == 0)
    if some != {k: v for k, v in whole.items() if k[0] == named[0][0]} or not some:
        bad("only the first body's pairs: %s" % some)


@case
def made_anew():
    """Compute All and Undo make every body anew: equal ones are not compared again, others are."""
    outside(False)
    look.forget()
    named = design()[:11]
    before = told(named)
    kept = list(UNIT)
    try:
        UNIT[:] = unit()
        look.reset_counts()
        again = design()[:11]
        if any(a.isPartner(b) for (_n, a), (_m, b) in zip(named, again)):
            bad("the shapes are not new")
        if told(again) != before or look.COUNTS["kernel"] or look.COUNTS["apart"] or look.COUNTS["inside"]:
            bad("equal bodies were compared again: %s" % look.COUNTS)
        one, _place = look.known(Part.makeBox(5, 5, 5))
        other, _place = look.known(Part.makeBox(5, 5, 5.000001))
        if one is other or look.known(Part.makeBox(5, 5, 5))[0] is not one:
            bad("a body a hair higher is taken for the same one")
    finally:
        UNIT[:] = kept


@case
def told_to_each_other():
    """The other programs get the triangles that are here, and tell each other what one of them found out about a
    body; a file of that nobody can read is found out again."""
    outside(True)
    overlap_pool.close()  # (new programs, with a folder of their own)
    look.forget()
    named = design()[:11]
    want = all_plain(named, False)
    same("the first time", want, told(named))
    pool = overlap_pool._POOL["pool"]
    files = os.listdir(pool.folder)
    bodies, facts = ({f[len(k) :].split(".")[0] for f in files if f.startswith(k)} for k in ("body", "facts"))
    meshes = {f[4:].split(".")[0] for f in files if f.startswith("mesh")}
    if not bodies or meshes != bodies or not facts or not facts <= bodies:
        bad("the programs share %s" % sorted(files))
    for name in files:
        if name.startswith("facts"):
            with open(os.path.join(pool.folder, name), "w") as file:
                file.write("[1")
    look._PAIRS.clear()
    same("with files nobody can read", want, told(named))


@case
def walls_of_splines():
    """The box of a wall pulled from a spline holds it and is no wider than that of its control points, without
    making a spline surface of the wall."""
    curve = Part.BSplineCurve()
    curve.interpolate([V(5 * i, 4 * math.sin(1.7 * i), 0) for i in range(9)])
    wall = curve.toShape().extrude(V(1, 2, 12)).Faces[0]
    trimmed = curve.toShape(0.2, 0.6).extrude(V(0, 0, 7)).Faces[0]
    for face in (wall, trimmed):
        face.Placement = App.Placement(V(3, -20, 8), App.Rotation(V(1, 2, 3), 50))
        kind = type(face.Surface).__name__
        box = body_gap._face_box(face)
        places = [p for row in face.toNurbs().Faces[0].Surface.getPoles() for p in row]
        exact = [f(p[k] for p in places) for f in (min, max) for k in range(3)]
        if kind != "SurfaceOfExtrusion" or max(abs(x - y) for x, y in zip(box, exact)) > 1e-5:
            bad("the box of a %s: %s, not %s" % (kind, box, exact))
        points = face.copy(False).tessellate(0.02)[0]
        if any(p[k] < box[k] - 1e-6 or p[k] > box[3 + k] + 1e-6 for p in points for k in range(3)):
            bad("a wall reaches out of its box")

    class NoSpline:
        """The face, but nobody may make a spline surface of it."""

        Surface, ParameterRange, Edges = trimmed.Surface, trimmed.ParameterRange, trimmed.Edges

        def toNurbs(self):
            raise AssertionError("a spline surface was made of a wall")

    body_gap._face_box(NoSpline())


def main():
    done = 0
    only = os.environ.get("OVERLAPS_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        began = time.monotonic()
        try:
            function()
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        print("\n%s %.0f s %s" % (function.__name__, time.monotonic() - began, look.COUNTS), flush=True)
    overlap_pool.close()
    print("\noverlaps done %d" % done, flush=True)
    os._exit(0)
