# SPDX-License-Identifier: LGPL-2.1-or-later
"""Modal, buckling, thermal and thermal stress studies against published benchmarks and textbook
solutions that sim_modes_check.py and sim_heat_check.py do not have, each on a coarse and on a finer
mesh. Every case names its source. Real FreeCAD, no window; run by
unit/test_sim_studies_freecad.py.

Sources in short: NAFEMS = "The Standard NAFEMS Benchmarks" (TNSB) and "Selected Benchmarks for
Natural Frequency Analysis"; Blevins = Formulas for Natural Frequency and Mode Shape; Timoshenko =
Timoshenko and Gere, Theory of Elastic Stability, and Timoshenko and Goodier, Theory of Elasticity;
Incropera = Fundamentals of Heat and Mass Transfer; ISO 10211 = its validation cases.

Prints "| case | source | published | mesh | Fission 180 | off |" rows, "published BAD <what>" for what
is wrong and "published done <n>". PUBLISHED_ONLY="name name" runs some of them."""

import math
import os
import time
import traceback

import FreeCAD as App
import Part

from fission180 import material as materials
from fission180 import simulation as sim
from Fission180Tests.headless.sim_benchmarks import make_body, material, near

V = App.Vector
SIGMA = 5.670374419e-8  # W/(m2 K4)
CASES = []
_MADE = {}


def case(source, *sizes, tolerance=2.0):
    """A case is a function of (doc, mesh size in mm) that returns [(what, published, found)]."""

    def add(function):
        CASES.append((function, source, sizes, tolerance))
        return function

    return add


def bad(text):
    print("\npublished BAD %s" % text, flush=True)


# -- building --------------------------------------------------------------------------------------
def stuff(gpa=200.0, nu=0.3, density=8.0, k=50.0, alpha=12.0):
    """The key of a material with just these values, made the way a person makes one."""
    row = (gpa, nu, density, k, alpha)
    if row not in _MADE:
        _MADE[row] = materials.create_user_material(
            # (other checks run in the same profile at the same time: a name of this one's own)
            "Bench %d %d" % (os.getpid(), len(_MADE) + 1),
            "steel",
            density,
            {
                "YoungsModulus": gpa,
                "PoissonRatio": nu,
                "ThermalConductivity": k,
                "ThermalExpansionCoefficient": alpha,
            },
        )
    return _MADE[row]


def tidy():
    """At the end of every check that uses these: none stays behind in this profile's own materials (list_materials
    lists them, so an example of the documentation gave another answer, 2026-12-24)."""
    for key in _MADE.values():
        materials.delete_user_material(key)
    _MADE.clear()


def body(doc, shape, name="Part", **values):
    made = make_body(doc, shape, name)
    materials.assign(made, stuff(**values))
    return made


def study_of(doc, kind, bodies, size, **settings):
    study = sim.create_study(doc, kind, study_bodies=bodies)
    sim.set_settings(study, {"mesh": {"size_mm": size, "thin_walls": False}, **settings})
    return study


def _flat(face, k):
    return isinstance(face.Surface, Part.Plane) and abs(face.normalAt(0, 0)[k]) > 1 - 1e-9


def on(part, axis, *where):
    """The flat faces of a body across an axis at these places."""
    k = "xyz".index(axis)
    found = [
        (part, "Face%d" % i)
        for i, f in enumerate(part.Shape.Faces, 1)
        if _flat(f, k) and any(near(f.CenterOfMass[k], w, 1e-4) for w in where)
    ]
    if not found:
        raise AssertionError("no face at %s = %s" % (axis, where))
    return found


def round_faces(part, radius):
    return [
        (part, "Face%d" % i)
        for i, f in enumerate(part.Shape.Faces, 1)
        if near(getattr(f.Surface, "Radius", -1.0), radius, 1e-4)
    ]


def edges(part, wanted):
    return [(part, "Edge%d" % i) for i, e in enumerate(part.Shape.Edges, 1) if wanted(e)]


def hold(study, refs, kind="fixed", **options):
    return sim.add_item(study, "constraint", kind, refs, options or None)


def slide(study, *refs):
    """Symmetry planes and smooth supports."""
    for ref in refs:
        hold(study, ref, "frictionless")


def move(study, refs, x=None, y=None, z=None):
    return hold(study, refs, "displacement", x=x, y=y, z=z)


def load(study, kind, refs, **options):
    return sim.add_item(study, "load", kind, refs, options)


def push(study, refs, newton, vector):
    return load(study, "force", refs, magnitude=newton, direction="vector", vector=list(vector))


def solve(study):
    done = sim.solve(study, timeout=1200)
    if done.get("heat") and not done["heat"]["ok"]:
        bad("%s: %s W in, %s W out" % (study.Label, done["heat"]["into"], done["heat"]["out"]))
    return done


def hz(study):
    return [r["hz"] for r in solve(study)["modes"] if not r["rigid"]]


def factor(study):
    return solve(study)["modes"][0]["factor"]


def mean(values):
    values = list(values)
    if not values:
        raise AssertionError("no nodes there")
    return sum(values) / len(values)


def at(study, key, x=None, y=None, z=None, r=None, near_by=1e-4):
    """The mean of a result over the nodes at this place."""
    res = sim.results(study)
    out = []
    for p, v in zip(res.points, res.values(key)):
        if r is not None and abs(math.hypot(p.x, p.y) - r) > near_by:
            continue
        if all(w is None or abs(c - w) <= near_by for c, w in ((p.x, x), (p.y, y), (p.z, z))):
            out.append(v)
    return mean(out)


def plate(gpa, t, nu=0.3):
    """Bending stiffness of a plate, N mm."""
    return gpa * 1000.0 * t**3 / (12 * (1 - nu * nu))


# -- vibration -------------------------------------------------------------------------------------
@case("NAFEMS FV12", 1000, 500)
def free_thin_plate(doc, size):
    part = body(doc, Part.makeBox(10000, 10000, 50))
    found = hz(study_of(doc, "modal", [part], size, modes=6))
    published = (1.622, 2.360, 2.922, 4.233, 4.233, 7.416)
    return [("mode %d (Hz)" % (k + 7), p, f) for k, (p, f) in enumerate(zip(published, found))]


@case("NAFEMS FV16", 1000, 500)
def held_thin_plate(doc, size):
    part = body(doc, Part.makeBox(10000, 10000, 50))
    study = study_of(doc, "modal", [part], size, modes=6)
    hold(study, on(part, "x", 0))
    published = (0.421, 1.029, 2.582, 3.306, 3.753, 6.555)
    return [("mode %d (Hz)" % k, p, f) for k, (p, f) in enumerate(zip(published, hz(study)), 1)]


@case("NAFEMS FV32", 1000, 400)
def tapered_membrane(doc, size):
    points = [V(0, -2500), V(10000, -500), V(10000, 500), V(0, 2500), V(0, -2500)]
    shape = Part.Face(Part.makePolygon(points)).extrude(V(0, 0, 50))
    part = body(doc, shape)
    study = study_of(doc, "modal", [part], size, modes=6)
    hold(study, on(part, "x", 0))
    slide(study, on(part, "z", 0))
    published = (44.623, 130.03, 162.70, 246.05, 379.90, 391.44)
    return [("mode %d (Hz)" % k, p, f) for k, (p, f) in enumerate(zip(published, hz(study)), 1)]


@case("NAFEMS FV52", 2500, 1000, tolerance=5.0)
def thick_plate(doc, size):
    """Only the lower edges are kept from moving up and down: three free movements."""
    part = body(doc, Part.makeBox(10000, 10000, 1000))
    study = study_of(doc, "modal", [part], size, modes=6)
    move(study, edges(part, lambda e: near(e.CenterOfMass.z, 0) and near(e.Length, 10000)), z=0.0)
    published = (45.897, 109.44, 109.44, 167.89, 193.59, 206.19)
    return [("mode %d (Hz)" % (k + 4), p, f) for k, (p, f) in enumerate(zip(published, hz(study)))]


@case("Leissa, Vibration of Plates: clamped disc", 30, 12)
def clamped_disc(doc, size):
    a, t = 200.0, 4.0
    part = body(doc, Part.makeCylinder(a, t))
    study = study_of(doc, "modal", [part], size, modes=6)
    hold(study, round_faces(part, a))
    unit = math.sqrt(plate(200, t) / (8e-9 * t)) / (2 * math.pi * a * a)
    found = hz(study)
    rows = ((0, 10.2158, "1 drum"), (1, 21.26, "2 one line"), (3, 34.88, "4 two lines"))
    return [("mode %s (Hz)" % name, c * unit, found[k]) for k, c, name in rows]


@case("Blevins: beam held at both ends, held and pinned, on two pins", 10, 5)
def beams(doc, size):
    L, b, h = 400.0, 12.0, 8.0
    unit = math.sqrt(2e5 * h * h / 12 / 8e-9) / (2 * math.pi * L * L)
    out = []
    pinned = (("z", 0.0), ("y", 0.0))
    for name, root, right in (("both held", 4.7300, "fixed"), ("held and pinned", 3.9266, "pin")):
        part = body(doc, Part.makeBox(L, b, h, V(0, -b / 2, -h / 2)))
        study = study_of(doc, "modal", [part], size, modes=2)
        hold(study, on(part, "x", 0))
        if right == "fixed":
            hold(study, on(part, "x", L))
        else:
            move(study, on(part, "x", L), **dict(pinned))
        out.append((name + " (Hz)", root**2 * unit, hz(study)[0]))
    part = body(doc, Part.makeBox(L, b, h, V(0, -b / 2, -h / 2)))
    study = study_of(doc, "modal", [part], size, modes=2)
    move(study, on(part, "x", 0), **dict(pinned))
    move(study, on(part, "x", L), **dict(pinned))
    out.append(("two pins (Hz)", math.pi**2 * unit, hz(study)[0]))
    return out


@case("Blevins: rod, lengthwise and twisting", 8, 4)
def rod(doc, size):
    """A quarter wave: f = c / (4 L), c = sqrt(E / rho) and sqrt(G / rho)."""
    L = 300.0
    part = body(doc, Part.makeCylinder(8, L))
    study = study_of(doc, "modal", [part], size, modes=14)
    hold(study, on(part, "z", 0))
    found = hz(study)
    stretch = math.sqrt(2e5 / 8e-9) / (4 * L)
    twist = math.sqrt(2e5 / 2.6 / 8e-9) / (4 * L)
    nearest = [min(found, key=lambda f: abs(f - want)) for want in (stretch, twist)]
    return [("lengthwise (Hz)", stretch, nearest[0]), ("twisting (Hz)", twist, nearest[1])]


@case("Blevins: free ring in its plane", 8, 4)
def ring(doc, size):
    R, h, b = 100.0, 6.0, 6.0
    part = body(doc, Part.makeCylinder(R + h / 2, b).cut(Part.makeCylinder(R - h / 2, b)))
    study = study_of(doc, "modal", [part], size, modes=8)
    unit = math.sqrt(2e5 * h * h / 12 / 8e-9) / (2 * math.pi * R * R)
    found = hz(study)
    out = []
    for n in (2, 3):
        want = n * (n * n - 1) / math.sqrt(n * n + 1) * unit
        out.append(("%d waves (Hz)" % n, want, min(found, key=lambda f: abs(f - want))))
    return out


@case("Lame's exact mode of a cube: sqrt(G / 2 rho) / L", 25, 12.5)
def free_cube(doc, size):
    part = body(doc, Part.makeBox(100, 100, 100))
    want = math.sqrt(2e5 / 2.6 / 8e-9 / 2) / 100
    found = hz(study_of(doc, "modal", [part], size, modes=14))
    return [("Lame mode (Hz)", want, min(found, key=lambda f: abs(f - want)))]


# -- buckling --------------------------------------------------------------------------------------
def _pressed(doc, size, a, b, t, both=False, free=False, nu=0.3):
    """The factor on 1 N/mm of a plate a x b x t with simply supported sides (free: but the one at
    y = b), pressed along X (both: and Y)."""
    part = body(doc, Part.makeBox(a, b, t), nu=nu)
    study = study_of(doc, "buckling", [part], size, modes=1)
    middles = [(a / 2, 0), (0, b / 2), (a, b / 2)] + ([] if free else [(a / 2, b)])
    # (held along the lower edge of each side: a whole side held would stay upright)
    move(
        study,
        edges(part, lambda e: any((e.CenterOfMass - V(x, y, 0)).Length < 1e-6 for x, y in middles)),
        z=0.0,
    )
    hold(study, on(part, "x", 0), "remote", x=True, y=False, z=False, rx=False, ry=False,
         rz=True, point=[0, b / 2, t / 2])
    hold(study, on(part, "y", 0), "remote", x=False, y=True, z=False, rx=False, ry=False,
         rz=False, point=[a / 2, 0, t / 2])
    push(study, on(part, "x", a), b, (-1, 0, 0))
    if both:
        push(study, on(part, "y", b), a, (0, -1, 0))
    return factor(study)


def _clamped(doc, size, b, t):
    """The same clamped all round, pressed together by 0.01 mm: the N/mm at which it buckles.
    (Without sideways growth its other two sides can be held whole.)"""
    part = body(doc, Part.makeBox(b, b, t), nu=0.0)
    study = study_of(doc, "buckling", [part], size, modes=1)
    move(study, on(part, "x", 0), x=0.0, y=0.0, z=0.0)
    move(study, on(part, "x", b), x=-0.01, y=0.0, z=0.0)
    move(study, on(part, "y", 0, b), y=0.0, z=0.0)
    return factor(study) * 2e5 * 0.01 / b * t


@case("Timoshenko: plates pressed at their edges, sigma t = k pi2 D / b2", 25, 12, tolerance=4.0)
def plates_pressed(doc, size):
    b, t = 200.0, 2.0

    def line(k, nu=0.3):
        return k * math.pi**2 * plate(200, t, nu) / b**2

    return [
        ("both ways, k = 2 (N/mm)", line(2), _pressed(doc, size, b, b, t, both=True)),
        ("three squares long, k = 4 (N/mm)", line(4), _pressed(doc, size, 3 * b, b, t)),
        ("one side free, k = 1.44 (N/mm)", line(1.44, 0.25),
         _pressed(doc, size, b, b, t, free=True, nu=0.25)),
        ("clamped, k = 10.07 (N/mm)", line(10.07, 0.0), _clamped(doc, size, b, t)),
    ]


@case("Timoshenko: ring pressed from outside, the load keeping its direction: 4 E I / R3", 6, 3,
      tolerance=3.0)
def ring_pressed(doc, size):
    """(A fluid that follows the wall: 3 E I / R3. The program's note says so.)"""
    R, h, b = 100.0, 4.0, 5.0
    quarters = [
        Part.makeCylinder(R + h / 2, b, V(0, 0, 0), V(0, 0, 1), 90).cut(
            Part.makeCylinder(R - h / 2, b, V(0, 0, 0), V(0, 0, 1), 90)
        )
        for _k in range(4)
    ]
    for k, quarter in enumerate(quarters):
        quarter.rotate(V(0, 0, 0), V(0, 0, 1), 90 * k)
    part = body(doc, quarters[0].fuse(quarters[1:]))
    study = study_of(doc, "buckling", [part], size, modes=2)
    slide(study, on(part, "z", 0))
    # (four corners that may only move in and out: the folded shape's own widest places)
    corner = [
        (axis, [(part, "Vertex%d" % i) for i, v in enumerate(part.Shape.Vertexes, 1)
                if near(v.Point[k], 0.0) and near(v.Point.z, 0.0) and v.Point.Length < R])
        for k, axis in ((0, "x"), (1, "y"))
    ]
    for axis, found in corner:
        move(study, found, **{axis: 0.0})
    load(study, "pressure", round_faces(part, R + h / 2), magnitude=1.0)
    line = 4 * 2e5 * h**3 / 12 / R**3  # N/mm per mm of width on the middle line
    if not any("round face" in t for _l, t in sim.precheck(study)):
        bad("ring pressed: the pre-check does not say what a fluid does")
    return [("pressure (MPa)", line * R / (R + h / 2), factor(study))]


@case("Greenhill: a pole that buckles under its own weight, q L = 7.837 E I / L2", 20, 8)
def own_weight(doc, size):
    L, s = 1000.0, 5.0
    part = body(doc, Part.makeBox(s, s * 2, L), gpa=2.0, density=1.0)
    study = study_of(doc, "buckling", [part], size, modes=1)
    hold(study, on(part, "z", 0))
    sim.set_case_gravity(study, sim.active_case(study), {"on": True})
    weight = 1e-9 * 9806.65 * 2 * s * s * L
    return [("factor", 7.837 * 2000 * 2 * s * s**3 / 12 / L**2 / weight, factor(study))]


@case("Timoshenko: a deep cantilever tips over sideways, F = 4.013 sqrt(E I G J) / L2", 12, 5,
      tolerance=3.0)
def tips_over(doc, size):
    L, t, h = 600.0, 2.0, 20.0
    part = body(doc, Part.makeBox(L, t, h, V(0, -t / 2, -h / 2)))
    study = study_of(doc, "buckling", [part], size, modes=1)
    hold(study, on(part, "x", 0))
    push(study, on(part, "x", L), 100.0, (0, 0, -1))
    bend, twist = 2e5 * h * t**3 / 12, 2e5 / 2.6 * h * t**3 / 3 * (1 - 0.63 * t / h)
    plane = 1 - (t / h) ** 2  # (it is not endlessly stiff the deep way)
    return [
        ("factor on 100 N", 4.013 * math.sqrt(bend * twist / plane) / L**2 / 100.0, factor(study))
    ]


@case("Timoshenko: thin tube pressed on its ends, E t / (R sqrt(3 (1 - nu2)))", 10, 5, tolerance=4.0)
def tube_pressed(doc, size):
    """(Poisson's ratio 0: a tube that swells between its held ends buckles 5 % sooner, which the
    formula leaves out: with 0.3 it comes out 6.5 to 7 % below it.)"""
    R, t, L = 50.0, 2.0, 60.0
    part = body(doc, Part.makeCylinder(R + t / 2, L).cut(Part.makeCylinder(R - t / 2, L)), nu=0.0)
    study = study_of(doc, "buckling", [part], size, modes=1)
    hold(study, on(part, "z", 0))
    move(study, on(part, "z", L), x=0.0, y=0.0)
    area = 2 * math.pi * R * t
    push(study, on(part, "z", L), area, (0, 0, -1))
    return [("stress (MPa)", 2e5 * t / R / math.sqrt(3), factor(study))]


# -- heat ------------------------------------------------------------------------------------------
@case("NAFEMS T2: a bar that glows at its end, 1000 K and 300 K", 25, 5, tolerance=0.1)
def glowing_bar(doc, size):
    part = body(doc, Part.makeBox(100, 10, 10), k=55.6)
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", on(part, "x", 0), temperature=1000 - 273.15)
    load(study, "radiation", on(part, "x", 100), emissivity=0.98, ambient=300 - 273.15)
    solve(study)
    return [("its end (K)", 927.0, at(study, "temperature", x=100) + 273.15)]


@case("NAFEMS T4: a plate cooled on two sides", 100, 40, tolerance=1.5)
def cooled_plate(doc, size):
    # (a corner at the place that is asked for, so that a node is there)
    whole = Part.makeBox(600, 200, 40).fuse(Part.makeBox(600, 800, 40, V(0, 200, 0)))
    part = body(doc, whole, k=52.0)
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", on(part, "y", 0), temperature=100.0)
    load(study, "convection", on(part, "x", 600) + on(part, "y", 1000), film=750.0, ambient=0.0)
    solve(study)
    return [("at E (deg C)", 18.254, at(study, "temperature", x=600, y=200))]


@case("ISO 10211 case 2: a wall of concrete, wood, insulation and aluminium", 12, 5, tolerance=1.0)
def thermal_bridge(doc, size):
    W, deep = 500.0, 5.0

    def block(x0, x1, y0, y1):
        return Part.makeBox(x1 - x0, y1 - y0, deep, V(x0, y0, 0))

    # y from the warm side up: 1.5 aluminium, 40 insulation (wood 5 at its top), 6 concrete
    metal = block(0, W, 0, 1.5).fuse(block(0, 1.5, 1.5, 36.5)).fuse(block(0, 15, 35, 36.5))
    metal = metal.removeSplitter()
    wood = block(0, 15, 36.5, 41.5)
    fill = block(0, W, 1.5, 41.5).cut(metal).cut(wood).removeSplitter()
    parts = [
        body(doc, block(0, W, 41.5, 47.5), "Concrete", k=1.15),
        body(doc, wood, "Wood", k=0.12),
        body(doc, fill, "Insulation", k=0.029),
        body(doc, metal, "Aluminium", k=230.0),
    ]
    study = study_of(doc, "thermal", parts, size)
    load(study, "convection", on(parts[0], "y", 47.5), film=1 / 0.06, ambient=0.0)
    load(study, "convection", on(parts[3], "y", 0), film=1 / 0.11, ambient=20.0)
    done = solve(study)
    return [("heat (W/m)", 9.5, done["heat"]["into"] / (deep * 1e-3))]


@case("Laplace: a square with one hot side, a quarter of it in the middle", 25, 10, tolerance=0.5)
def one_hot_side(doc, size):
    half = Part.makeBox(50, 100, 10)
    part = body(doc, half.fuse(Part.makeBox(50, 100, 10, V(50, 0, 0))))
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", on(part, "y", 100), temperature=100.0)
    sides = on(part, "x", 0) + on(part, "x", 100) + on(part, "y", 0)
    load(study, "applied_temperature", sides, temperature=0.0)
    solve(study)
    res = sim.results(study)
    where = min(range(len(res.points)), key=lambda k: abs(res.points[k].x - 50)
                + abs(res.points[k].y - 50))
    p = res.points[where]
    # (the series at the node nearest the middle)
    want = sum(
        400 / (n * math.pi) * math.sin(n * math.pi * p.x / 100)
        * math.sinh(n * math.pi * p.y / 100) / math.sinh(n * math.pi)
        for n in range(1, 60, 2)
    )
    return [("the middle (deg C)", want, res.values("temperature")[where])]


@case("Incropera: a hollow ball, 4 pi k dT / (1/a - 1/b)", 15, 6, tolerance=1.0)
def hollow_ball(doc, size):
    a, b = 20.0, 60.0
    corner = Part.makeBox(100, 100, 100)
    part = body(doc, Part.makeSphere(b).cut(Part.makeSphere(a)).common(corner))
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", round_faces(part, a), temperature=80.0)
    load(study, "applied_temperature", round_faces(part, b), temperature=20.0)
    want = 4 * math.pi * 50 * 60 / (1 / 0.02 - 1 / 0.06) / 8
    return [("heat of an eighth (W)", want, solve(study)["heat"]["into"])]


@case("Incropera, shape factors: a pipe off the middle of another", 15, 6, tolerance=1.0)
def pipe_off_middle(doc, size):
    D, d, off, L = 100.0, 40.0, 20.0, 20.0
    part = body(doc, Part.makeCylinder(D / 2, L).cut(Part.makeCylinder(d / 2, L, V(off, 0, 0))))
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", round_faces(part, d / 2), temperature=100.0)
    load(study, "applied_temperature", round_faces(part, D / 2), temperature=0.0)
    shape = 2 * math.pi * L * 1e-3 / math.acosh((D * D + d * d - 4 * off * off) / (2 * D * d))
    return [("heat (W)", shape * 50 * 100, solve(study)["heat"]["into"])]


@case("Incropera: insulated pipe, hot water inside and air outside", 12, 5, tolerance=1.0)
def lagged_pipe(doc, size):
    a, b, c, L = 20.0, 25.0, 50.0, 30.0
    pipe = body(doc, Part.makeCylinder(b, L).cut(Part.makeCylinder(a, L)), "Pipe", k=15.0)
    lag = body(doc, Part.makeCylinder(c, L).cut(Part.makeCylinder(b, L)), "Lagging", k=0.2)
    study = study_of(doc, "thermal", [pipe, lag], size)
    load(study, "convection", round_faces(pipe, a), film=800.0, ambient=90.0)
    load(study, "convection", round_faces(lag, c), film=8.0, ambient=15.0)
    done = solve(study)
    round_ = 2 * math.pi * L * 1e-3
    resist = [1 / (800 * 0.02), math.log(b / a) / 15, math.log(c / b) / 0.2, 1 / (8 * 0.05)]
    heat = 75.0 * round_ / sum(resist)
    skin = 15 + heat / round_ * resist[3]
    return [
        ("heat (W)", heat, done["heat"]["into"]),
        ("outside (deg C)", skin, at(study, "temperature", r=c)),
    ]


@case("Incropera: a wire with heat made inside, q r2 / 4 k", 4, 2, tolerance=1.0)
def hot_wire(doc, size):
    r, L, watt = 10.0, 20.0, 400.0
    part = body(doc, Part.makeCylinder(r, L), k=15.0)
    study = study_of(doc, "thermal", [part], size)
    load(study, "internal_heat", [(part, "")], magnitude=watt)
    load(study, "convection", round_faces(part, r), film=2000.0, ambient=20.0)
    done = solve(study)
    skin = 20 + watt / (2000 * 2 * math.pi * r * L * 1e-6)
    return [
        ("its skin (deg C)", skin, at(study, "temperature", r=r)),
        ("its middle", skin + watt / (4 * math.pi * 15 * L * 1e-3),
         done["stats"]["temperature"]["max"]),
    ]


@case("Incropera: a round fin on a pipe (Bessel functions)", 6, 2.5, tolerance=1.0)
def round_fin(doc, size):
    import numpy as np

    a, b, t, h = 15.0, 45.0, 2.0, 60.0
    part = body(doc, Part.makeCylinder(b, t).cut(Part.makeCylinder(a, t)))
    study = study_of(doc, "thermal", [part], size)
    load(study, "applied_temperature", round_faces(part, a), temperature=120.0)
    load(study, "convection", on(part, "z", 0, t), film=h, ambient=20.0)
    m = math.sqrt(2 * h / (50 * t * 1e-3))
    turn, far = np.linspace(0, math.pi, 4001), np.linspace(0, 12, 8001)

    def I(n, x):
        y = np.exp(x * np.cos(turn)) * np.cos(n * turn) / math.pi
        return float(((y[1:] + y[:-1]) / 2 * np.diff(turn)).sum())

    def K(n, x):
        y = np.exp(-x * np.cosh(far)) * np.cosh(n * far)
        return float(((y[1:] + y[:-1]) / 2 * np.diff(far)).sum())

    p, q = m * a * 1e-3, m * b * 1e-3
    heat = 2 * math.pi * 50 * a * 1e-3 * t * 1e-3 * 100 * m
    heat *= (K(1, p) * I(1, q) - I(1, p) * K(1, q)) / (K(0, p) * I(1, q) + I(0, p) * K(1, q))
    return [("heat (W)", heat, solve(study)["heat"]["into"])]


@case("Energy balance: a hot plate cooled by air and by its glow", 20, 8, tolerance=0.5)
def air_and_glow(doc, size):
    part = body(doc, Part.makeBox(100, 100, 5))
    study = study_of(doc, "thermal", [part], size)
    load(study, "heat_source", on(part, "z", 0), magnitude=60.0)
    load(study, "convection", on(part, "z", 5), film=12.0, ambient=20.0)
    load(study, "radiation", on(part, "z", 5), emissivity=0.85, ambient=5.0)
    done = solve(study)
    low, high = 20.0, 3000.0
    for _step in range(80):
        t = (low + high) / 2
        out = 0.01 * (12 * (t - 20) + 0.85 * SIGMA * ((t + 273.15) ** 4 - 278.15**4))
        low, high = (t, high) if out < 60 else (low, t)
    flows = {r["kind"]: -r["watts"] for r in done["heat"]["rows"]}
    return [
        ("open face (deg C)", low, at(study, "temperature", z=5)),
        ("air takes (W)", 0.12 * (low - 20), flows["convection"]),
        ("glow takes (W)", 60 - 0.12 * (low - 20), flows["radiation"]),
    ]


# -- the stress heat makes -------------------------------------------------------------------------
GROW = 12e-6 * 2e5  # E alpha, MPa per degree


@case("Timoshenko: a bar between walls, hot at one end: E alpha times the mean warming", 10, 5,
      tolerance=1.0)
def bar_between_walls(doc, size):
    part = body(doc, Part.makeBox(100, 10, 10))
    study = study_of(doc, "thermal_stress", [part], size, stress_free=20.0)
    load(study, "applied_temperature", on(part, "x", 0), temperature=120.0)
    load(study, "applied_temperature", on(part, "x", 100), temperature=20.0)
    slide(study, on(part, "x", 0, 100), on(part, "y", 0), on(part, "z", 0))
    solve(study)
    res = sim.results(study)
    middle = [v for p, v in zip(res.points, res.values("sxx")) if 30 < p.x < 70]
    # (free to grow, its half way point moves by alpha x integral of T - mean over half)
    return [
        ("stress (MPa)", -GROW * 50, mean(middle)),
        ("half way moves (mm)", 12e-6 * 100 * 100 / 8, at(study, "dx", x=50, near_by=3)),
    ]


@case("Timoshenko: a wall warm on one side and kept flat, E alpha dT / (2 (1 - nu))", 4, 2,
      tolerance=1.5)
def flat_wall(doc, size):
    part = body(doc, Part.makeBox(40, 40, 10))
    study = study_of(doc, "thermal_stress", [part], size, stress_free=50.0)
    load(study, "applied_temperature", on(part, "z", 0), temperature=100.0)
    load(study, "applied_temperature", on(part, "z", 10), temperature=0.0)
    slide(study, on(part, "x", 0, 40), on(part, "y", 0, 40), on(part, "z", 0))
    solve(study)
    want = GROW * 50 / 0.7
    return [
        ("warm side (MPa)", -want, at(study, "sxx", z=0)),
        ("cold side (MPa)", want, at(study, "sxx", z=10)),
    ]


@case("Timoshenko: a disc warm in its middle", 8, 4, tolerance=3.0)
def warm_disc(doc, size):
    """Heat made evenly inside, its rim kept cold: T = T0 (1 - r2 / b2); a thin disc has
    -E alpha T0 / 4 in its middle and + E alpha T0 / 2 round its rim."""
    b, t = 60.0, 3.0
    part = body(doc, Part.makeCylinder(b, t).common(Part.makeBox(b, b, t)))
    study = study_of(doc, "thermal_stress", [part], size, stress_free=20.0)
    load(study, "internal_heat", [(part, "")], magnitude=100.0)
    load(study, "applied_temperature", round_faces(part, b), temperature=20.0)
    slide(study, on(part, "x", 0), on(part, "y", 0), on(part, "z", 0))
    done = solve(study)
    top = 100.0 / (math.pi / 4 * t * 1e-3) / (4 * 50)  # (q b2 / 4 k)
    res = sim.results(study)
    rim = [v for p, v in zip(res.points, res.values("sxx")) if near(p.x, 0, 1e-4)
           and near(p.y, b, 1e-3)]
    return [
        ("middle, warmer by (deg)", top, done["stats"]["temperature"]["max"] - 20),
        ("middle (MPa)", -GROW * top / 4, at(study, "sxx", x=0, y=0)),
        ("rim (MPa)", GROW * top / 2, mean(rim)),
    ]


@case("Timoshenko: a hollow ball, hot inside", 12, 6, tolerance=5.0)
def hot_ball(doc, size):
    a, b, dT = 30.0, 60.0, 80.0
    part = body(doc, Part.makeSphere(b).cut(Part.makeSphere(a)).common(Part.makeBox(99, 99, 99)))
    study = study_of(doc, "thermal_stress", [part], size, stress_free=20.0)
    load(study, "applied_temperature", round_faces(part, a), temperature=20 + dT)
    load(study, "applied_temperature", round_faces(part, b), temperature=20.0)
    slide(study, on(part, "x", 0), on(part, "y", 0), on(part, "z", 0))
    solve(study)

    def ring_stress(r):
        c = GROW * dT / (1 - 0.3) * a * b / (b**3 - a**3)
        return c * (a + b - (b * b + a * b + a * a) / (2 * r) - a * a * b * b / (2 * r**3))

    res = sim.results(study)
    out = []
    for name, r in (("inside", a), ("outside", b)):
        found = [v for p, v in zip(res.points, res.values("von_mises")) if near(p.Length, r, 1e-2)]
        out.append(("%s (MPa)" % name, abs(ring_stress(r)), mean(found)))
    return out


@case("Timoshenko 1925: a strip of two metals of different thickness", 4, 2, tolerance=2.0)
def uneven_strip(doc, size):
    import numpy as np

    L, w, t1, t2 = 120.0, 8.0, 1.0, 3.0
    low = body(doc, Part.makeBox(L, w, t1), "Low", gpa=70.0, alpha=23.0)
    high = body(doc, Part.makeBox(L, w, t2, V(0, 0, t1)), "High", gpa=200.0, alpha=12.0)
    study = study_of(doc, "thermal_stress", [low, high], size, stress_free=20.0)
    load(study, "applied_temperature", [(low, ""), (high, "")], temperature=120.0)
    hold(study, on(low, "x", 0) + on(high, "x", 0))
    solve(study)
    m, n, h = t1 / t2, 70 / 200, t1 + t2
    want = 6 * 11e-6 * 100 * (1 + m) ** 2
    want /= h * (3 * (1 + m) ** 2 + (1 + m * n) * (m * m + 1 / (m * n)))
    res = sim.results(study)
    spots = [(p.x, v) for p, v in zip(res.points, res.values("dz"))
             if near(p.z, t1, 1e-6) and 20 < p.x < 110]
    fit = np.polyfit([x for x, _v in spots], [v for _x, v in spots], 2)
    return [("bend (1/m)", want * 1000, 2000 * fit[0])]


@case("Two springs: a warm sleeve held by a cooler-growing rod", 12, 7, tolerance=2.0)
def rod_in_sleeve(doc, size):
    """An aluminium sleeve and a steel rod glued to stiff end plates, 100 degrees warmer: the rod is
    pulled by d alpha dT / (1 / E1 A1 + 1 / E2 A2)."""
    L = 400.0
    inner = body(doc, Part.makeCylinder(10, L), "Rod")
    sleeve = Part.makeCylinder(20, L).cut(Part.makeCylinder(14, L))
    outer = body(doc, sleeve, "Sleeve", gpa=70.0, alpha=23.0)
    study = study_of(doc, "thermal_stress", [inner, outer], size, stress_free=20.0)
    load(study, "applied_temperature", [(inner, ""), (outer, "")], temperature=120.0)
    top = on(inner, "z", L)
    slide(study, on(inner, "z", 0) + on(outer, "z", 0))
    # (the far end moves as one along Z: a Rigid Body Connector; its anchor is only a place)
    sim.add_item(
        study,
        "constraint",
        "rigid_connector",
        edges(inner, lambda e: near(e.CenterOfMass.z, L) and hasattr(e.Curve, "Radius")) + top + on(outer, "z", L),
        {"subtype": "rigid", "x": False, "y": False},
        roles=["anchor", "to", "to"],
    )
    for part, r in ((inner, 10), (outer, 20)):
        rim = edges(part, lambda e: near(e.CenterOfMass.z, 0) and near(e.Curve.Radius, r))
        move(study, rim, x=0.0, y=0.0)
    solve(study)
    a1, a2 = math.pi * 100, math.pi * (400 - 196)
    pull = 11e-6 * 100 / (1 / (2e5 * a1) + 1 / (7e4 * a2))
    res = sim.results(study)
    rod_ = [v for p, v in zip(res.points, res.values("szz"))
            if math.hypot(p.x, p.y) < 10.01 and 150 < p.z < 250]
    return [("stress in the rod (MPa)", pull / a1, mean(rod_))]


@case("Shigley, cone of pressure: a steel bolt in a flange that grows more than it does", 8, 6,
      tolerance=5.0)
def bolted_flange(doc, size):
    """Two very stiff plates of an alloy that grows as aluminium does, 100 degrees warmer: the bolt
    is stretched by what they grow more, and its tightening comes on top."""
    hole = Part.makeCylinder(5, 20, V(20, 20, 0))
    low = body(doc, Part.makeBox(40, 40, 10).cut(hole), "Low", gpa=2000.0, alpha=23.0)
    high = body(doc, Part.makeBox(40, 40, 10, V(0, 0, 10)).cut(hole), "High", gpa=2000.0,
                alpha=23.0)
    study = study_of(doc, "thermal_stress", [low, high], size, stress_free=20.0)
    load(study, "applied_temperature", [(low, ""), (high, "")], temperature=120.0)
    slide(study, on(low, "z", 0), on(low, "x", 0) + on(high, "x", 0),
          on(low, "y", 0) + on(high, "y", 0))
    sim.set_contact(study, low, high, "sliding")

    def rim(part, z):
        return edges(part, lambda e: near(e.CenterOfMass.z, z) and hasattr(e.Curve, "Radius"))

    bolt = sim.add_item(study, "constraint", "bolt_connector", rim(high, 20) + rim(low, 0),
                        {"preload": "none"}, roles=["head", "nut"])
    bolt_k = 210000 * math.pi * 25 / 20
    cone = 0.5774 * 20
    plates_k = 0.5774 * math.pi * 2e6 * 10 / 2 / math.log(5 * (cone + 5) / (cone + 25))
    more = (23e-6 - 12e-6) * 100 * 20 / (1 / bolt_k + 1 / plates_k)
    out = []
    for name, tight in (("not tightened", 0.0), ("tightened with 5 kN", 5000.0)):
        if tight:
            sim.update_item(bolt, opts={"preload": "axial", "force": tight})
        done = solve(study)
        out.append((name + " (N)", more + tight, done["bolts"][bolt.Label]["axial"]))
        if not any("grows as its material does" in n for n in done["notes"]):
            bad("bolted flange: %s" % done["notes"])
    return out


def main():
    done, only = 0, os.environ.get("PUBLISHED_ONLY", "").split()
    sizes_wanted = int(os.environ.get("PUBLISHED_MESHES", "2"))
    for function, source, sizes, tolerance in CASES:
        name = function.__name__
        if only and name not in only:
            continue
        before, start = {}, time.time()
        for size in sizes[-sizes_wanted:]:
            doc = App.newDocument("Published")
            try:
                for what, want, found in function(doc, size):
                    off = 100.0 * (found - want) / abs(want)
                    print("| %s: %s | %s | %.5g | %g mm | %.5g | %+.2f %% |"
                          % (name, what, source, want, size, found, off), flush=True)
                    if size == sizes[-1] and not abs(off) <= tolerance:
                        bad("%s, %s: %.6g is not %.6g (%.2f %%)" % (name, what, found, want, off))
                    if abs(off) > abs(before.get(what, 100.0)) + 1.0:
                        bad("%s, %s: a finer mesh is farther off" % (name, what))
                    before[what] = off
            except Exception:
                bad("%s: %s" % (name, traceback.format_exc()))
            for open_ in list(App.listDocuments()):
                App.closeDocument(open_)
        done += 1
        print("(%s: %.0f s)" % (name, time.time() - start), flush=True)
    tidy()
    print("\npublished done %d" % done, flush=True)
    os._exit(0)
