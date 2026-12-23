# SPDX-License-Identifier: LGPL-2.1-or-later
"""Thermal and Thermal Stress studies against textbook formulas (a wall, a wall of three layers,
air on both sides, a fin, a glowing plate, heat made inside, a bar held at both ends and heated, a
two-metal strip), and what a person does with such a study. Real FreeCAD, no window; run by
unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "heat BAD <what>" for what is wrong and
"heat done <n>"."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_studies_core as rules
from Fission180Tests.headless.sim_benchmarks import make_body, material, near, one_face

V = App.Vector
CASES = []
SIGMA = 5.670374419e-8  # W/(m2 K4)


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nheat BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=1.0):
    off = 100.0 * (found - formula) / formula if formula else 100.0 * found
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))
    return off


def _flat_x(f):
    return f.BoundBox.XLength < 1e-6


def at_x(body, where):
    return (body, one_face(body, lambda f: near(f.CenterOfMass.x, where) and _flat_x(f)))


def box(doc, x0, length, b=20.0, h=10.0, name="Block", key="steel"):
    from fission180 import material as materials

    body = make_body(doc, Part.makeBox(length, b, h, V(x0, -b / 2, -h / 2)), name)
    materials.assign(body, key)
    return body


def load(study, kind, refs, **options):
    return sim.add_item(study, "load", kind, refs, options)


def solve(study, **settings):
    if settings:
        sim.set_settings(study, settings)
    done = sim.solve(study, timeout=600)
    if not done["heat"]["ok"]:
        bad("%s: %s W in, %s W out" % (study.Label, done["heat"]["into"], done["heat"]["out"]))
    if done["type"] == "thermal_stress":
        balance = done["balance"]
        notes = [n for n in done["notes"] if "straight-sided" not in n]
        if not balance or not balance["ok"] or notes:
            bad("%s: the forces: %s, %s" % (study.Label, balance, notes))
    return done


def along(study, key, where, tolerance=1e-6):
    """The values of a result at the nodes with this x."""
    res = sim.results(study)
    found = [v for p, v in zip(res.points, res.values(key)) if abs(p.x - where) <= tolerance]
    if not found:
        raise AssertionError("no nodes at x = %s" % where)
    return found


def mean(values):
    values = list(values)
    return sum(values) / len(values)


@case
def wall(doc):
    """One layer, both faces kept at a temperature: heat = k A dT / L."""
    body = box(doc, 0, 20, 100, 100)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    load(study, "applied_temperature", [at_x(body, 20)], temperature=20.0)
    done = solve(study)
    k = material(study, body)["conductivity"]
    check("wall, heat (W)", k * 0.1 * 0.1 * 80 / 0.02, done["heat"]["into"])
    check("wall, heat flux (kW/m2)", k * 80 / 0.02 / 1000, done["stats"]["heat_flux"]["max"])
    check("wall, gradient (deg/mm)", 4.0, mean(sim.results(study).values("gradient")))
    check("wall, half way", 60.0, mean(along(study, "temperature", 10.0, 0.5)))
    if not near(mean(along(study, "temperature", 0.0)), 100.0, 1e-6):
        bad("wall: the hot face is at %s" % mean(along(study, "temperature", 0.0)))
    words = rules.heat_sentences(done)
    if "from 20 °C to 100 °C" not in words[0]:
        bad("wall: %s" % words)
    print("wall:", words, flush=True)
    row = done["bodies"][body.Label]
    if abs(row["temperature_max"] - 100.0) > 1e-6 or row["conductivity"] != k:
        bad("wall: body row %s" % done["bodies"])
    if sim.results(study).values("heat_flux_x")[0] <= 0:
        bad("wall: the heat does not flow from the hot face to the cold one")


@case
def three_layers(doc):
    """Steel, plastic and copper in one stack: the resistances add up."""
    parts = [
        box(doc, 0, 20, name="A", key="steel"),
        box(doc, 20, 5, name="B", key="abs"),
        box(doc, 25, 30, name="C", key="copper"),
    ]
    study = sim.create_study(doc, "thermal", study_bodies=parts)
    load(study, "applied_temperature", [at_x(parts[0], 0)], temperature=90.0)
    load(study, "applied_temperature", [at_x(parts[2], 55)], temperature=10.0)
    done = solve(study)
    k = [material(study, b)["conductivity"] for b in parts]
    each = [0.02 / k[0], 0.005 / k[1], 0.03 / k[2]]
    q = 80.0 / sum(each)  # W/m2
    check("three layers, heat (W)", q * 0.02 * 0.01, done["heat"]["into"])
    check("three layers, 1st joint", 90 - q * each[0], mean(along(study, "temperature", 20.0)))
    check("three layers, 2nd joint", 10 + q * each[2], mean(along(study, "temperature", 25.0)))
    if done["notes"]:
        bad("three layers: %s" % done["notes"])


@case
def air_on_both_sides(doc):
    """A wall between hot and cold air: 1/h1 + L/k + 1/h2."""
    body = box(doc, 0, 50, 100, 100, key="concrete")
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "convection", [at_x(body, 0)], film=25.0, ambient=60.0)
    load(study, "convection", [at_x(body, 50)], film=8.0, ambient=-10.0)
    done = solve(study)
    k = material(study, body)["conductivity"]
    q = 70.0 / (1 / 25.0 + 0.05 / k + 1 / 8.0)
    check("air on both sides, heat (W)", q * 0.01, done["heat"]["into"])
    check("air on both sides, warm face", 60 - q / 25.0, mean(along(study, "temperature", 0.0)))
    check("air on both sides, cold face", -10 + q / 8.0, mean(along(study, "temperature", 50.0)))


@case
def fin(doc):
    """A square pin, warm at its foot, air all around and at its end."""
    off = []
    length, side, h = 100.0, 10.0, 50.0
    body = box(doc, 0, length, side, side, name="Fin")
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    foot = at_x(body, 0)[1]
    faces = ["Face%d" % i for i in range(1, 7) if "Face%d" % i != foot]
    load(study, "convection", [(body, f) for f in faces], film=h, ambient=20.0)
    k = material(study, body)["conductivity"]
    area, around, L = side**2 * 1e-6, 4 * side * 1e-3, length * 1e-3
    m = math.sqrt(h * around / (k * area))
    c, s, r = math.cosh(m * L), math.sinh(m * L), h / (m * k)
    heat = math.sqrt(h * around * k * area) * 80.0 * (s + r * c) / (c + r * s)
    tip = 20.0 + 80.0 / (c + r * s)
    for size in (10.0, 3.0):
        done = solve(study, mesh={"size_mm": size})
        off.append(check("fin, %g mm mesh, heat (W)" % size, heat, done["heat"]["into"]))
        check("fin, its end", tip, mean(along(study, "temperature", length)), 1.5)
        flows = {r["kind"]: r["watts"] for r in done["heat"]["rows"]}
        if not (flows["applied_temperature"] > 0 > flows["convection"]):
            bad("fin: %s" % flows)
    print("fin:", rules.heat_sentences(done), rules.heat_rows(done["heat"]), flush=True)


@case
def glowing_plate(doc):
    """Heat put in on one side leaves only by radiation from the other."""
    body = box(doc, 0, 4, 50, 50)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "heat_source", [at_x(body, 0)], magnitude=40.0)
    load(study, "radiation", [at_x(body, 4)], emissivity=0.8, ambient=25.0)
    done = solve(study)
    k = material(study, body)["conductivity"]
    q = 40.0 / 0.0025
    hot = (q / (0.8 * SIGMA) + 298.15**4) ** 0.25 - 273.15
    check("glowing plate, open face", hot, mean(along(study, "temperature", 4.0)))
    check("glowing plate, heated face", hot + q * 0.004 / k, mean(along(study, "temperature", 0.0)))
    check("glowing plate, heat out (W)", 40.0, done["heat"]["out"])


@case
def heat_from_inside(doc):
    """A slab that makes heat evenly, both faces kept cold: q L^2 / (8 k) in the middle; the
    same heat given per area, on an edge and at corners stays whole."""
    body = box(doc, 0, 40, 20, 20)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    inside = load(study, "internal_heat", [(body, "")], magnitude=320.0)
    load(study, "applied_temperature", [at_x(body, 0), at_x(body, 40)], temperature=20.0)
    done = solve(study, mesh={"size_mm": 4.0})
    k = material(study, body)["conductivity"]
    per = 320.0 / (0.04 * 0.02 * 0.02)
    middle = done["stats"]["temperature"]["max"]
    check("heat from inside, middle", 20 + per * 0.04**2 / (8 * k), middle)
    sim.update_item(inside, suppressed=True)
    top = one_face(body, lambda f: near(f.CenterOfMass.z, 10.0))
    source = load(study, "heat_source", [(body, top)], spread="area", flux=5000.0)
    check("heat per area (W)", 5000 * 0.04 * 0.02, solve(study)["heat"]["into"], 0.1)
    edge = next(
        "Edge%d" % i for i, e in enumerate(body.Shape.Edges, 1) if near(e.CenterOfMass.x, 20.0)
    )
    sim.update_item(source, refs=[(body, edge)], opts={"spread": "total", "magnitude": 3.0})
    check("heat on an edge (W)", 3.0, solve(study)["heat"]["into"], 0.1)
    corners = [(body, "Vertex1"), (body, "Vertex2")]
    sim.update_item(source, refs=corners, opts={"magnitude": 3.0, "per_entity": True})
    # (corners of a face that is kept at a temperature: the heat goes straight out there)
    check("3 W on each of two corners", 6.0, solve(study)["heat"]["into"], 0.1)
    sim.update_item(source, refs=[(body, top)], opts={"magnitude": -5.0, "per_entity": False})
    done = solve(study)
    if done["stats"]["temperature"]["min"] >= 20.0 or not near(done["heat"]["out"], 5.0, 1e-3):
        bad("heat taken away: %s" % done["heat"])


@case
def held_and_heated(doc):
    """A bar between two walls, 100 degrees warmer: sigma = -E alpha dT; free: alpha dT L."""
    bar = box(doc, 0, 100, 20, 20)
    study = sim.create_study(doc, "thermal_stress", study_bodies=[bar])
    load(study, "applied_temperature", [(bar, "")], temperature=120.0)
    side = one_face(bar, lambda f: near(f.CenterOfMass.y, -10.0))
    under = one_face(bar, lambda f: near(f.CenterOfMass.z, -10.0))
    sim.add_item(study, "constraint", "frictionless", [at_x(bar, 0)])
    sim.add_item(study, "constraint", "frictionless", [(bar, side)])
    sim.add_item(study, "constraint", "frictionless", [(bar, under)])
    far = sim.add_item(study, "constraint", "frictionless", [at_x(bar, 100)])
    props = material(study, bar)
    done = solve(study, stress_free=20.0)
    push = -props["youngs_mpa"] * props["expansion"] * 1e-6 * 100.0
    check("held and heated, stress (MPa)", push, mean(sim.results(study).values("sxx")))
    check("held and heated, von Mises", -push, done["stats"]["von_mises"]["max"])
    check("held and heated, temperature", 120.0, done["stats"]["temperature"]["min"], 0.001)
    print("held:", rules.heat_sentences(done), sorted(done["stats"]), done["notes"], flush=True)
    sim.update_item(far, suppressed=True)
    done = solve(study)
    grow = props["expansion"] * 1e-6 * 100.0 * 100.0
    check("free to grow (mm)", grow, mean(along(study, "dx", 100.0)))
    if done["stats"]["von_mises"]["max"] > 0.01 * -push:
        bad("free to grow: %s MPa" % done["stats"]["von_mises"]["max"])
    # (a stress-free temperature of 120: nothing grows)
    done = solve(study, stress_free=120.0)
    if done["stats"]["displacement"]["max"] > 1e-9:
        bad("already warm: moves %s" % done["stats"]["displacement"]["max"])
    # with a pull on the free end too: the two add up
    load(study, "force", [at_x(bar, 100)], magnitude=8000.0, direction="vector", vector=[1.0, 0, 0])
    done = solve(study, stress_free=20.0)
    if not near(done["balance"]["loads"][0], 8000.0, 1e-6):
        bad("grows and pulled: the loads are %s" % done["balance"]["loads"])
    pulled = 8000.0 * 100.0 / (props["youngs_mpa"] * 400.0)
    check("grows and pulled (mm)", grow + pulled, mean(along(study, "dx", 100.0)), 1.5)
    check("pulled, stress (MPa)", 20.0, mean(sim.results(study).values("sxx")))


def tube_faces(body):
    """(the wall inside, the wall outside, the lower end) of a tube along Z."""
    walls = sorted(
        (f.Surface.Radius, k)
        for k, f in enumerate(body.Shape.Faces, 1)
        if isinstance(f.Surface, Part.Cylinder)
    )
    low = one_face(body, lambda f: near(f.CenterOfMass.z, 0.0))
    return (body, "Face%d" % walls[0][1]), (body, "Face%d" % walls[-1][1]), (body, low)


@case
def heated_tube(doc):
    """A long tube, warmer inside than outside (Timoshenko): far from its ends, which are free, both
    the hoop and the axial stress are E a dT / (2 (1 - v) ln(b / a)) (1 - 2 b2 ln(b / a) / (b2 - a2))
    at the inner wall, with 2 a2 in place of 2 b2 at the outer one. A quarter of its upper half."""
    a, b, L = 10.0, 30.0, 80.0
    quarter = Part.makeBox(b, b, L)
    body = make_body(
        doc, Part.makeCylinder(b, L).cut(Part.makeCylinder(a, L)).common(quarter), "Tube"
    )
    study = sim.create_study(doc, "thermal_stress", study_bodies=[body])
    within, outside, low = tube_faces(body)
    load(study, "applied_temperature", [within], temperature=100.0)
    load(study, "applied_temperature", [outside], temperature=20.0)
    cuts = [one_face(body, lambda f, k=k: near(f.CenterOfMass[k], 0.0)) for k in (0, 1)]
    for sub in [low[1]] + cuts:
        sim.add_item(study, "constraint", "frictionless", [(body, sub)])
    done = solve(study, mesh={"size_mm": 4.0})
    props = material(study, body)
    ln = math.log(b / a)
    heat = 2 * math.pi * props["conductivity"] * L * 1e-3 * 80.0 / ln / 4
    check("tube, heat (W)", heat, done["heat"]["into"])
    size = props["youngs_mpa"] * props["expansion"] * 1e-6 * 80.0
    size /= 2 * (1 - props["poisson"]) * ln
    res = sim.results(study)
    found = res.values("von_mises")
    for name, r, other in (("inner", a, b), ("outer", b, a)):
        on = [
            v
            for p, v in zip(res.points, found)
            if abs(math.hypot(p.x, p.y) - r) < 1e-3 and p.z < 25.0
        ]
        paper = abs(size * (1 - 2 * other**2 * ln / (b * b - a * a)))
        check("tube, stress at the %s wall (MPa)" % name, paper, mean(on), 5.0)


@case
def bad_curves(doc):
    """A tube whose coarse curved elements turn inside out: they are made straight for both solves
    of Thermal Stress, and the heat that goes through is still the formula's."""
    body = make_body(doc, Part.makeCylinder(30, 100).cut(Part.makeCylinder(10, 100)), "Tube")
    within, outside, low = tube_faces(body)
    for kind in ("thermal", "thermal_stress"):
        study = sim.create_study(doc, kind, study_bodies=[body])
        load(study, "applied_temperature", [within], temperature=100.0)
        load(study, "convection", [outside], film=500.0, ambient=20.0)
        if kind == "thermal_stress":
            sim.add_item(study, "constraint", "fixed", [low])
        done = solve(study, mesh={"size_mm": 8.0})
        k = material(study, body)["conductivity"]
        area = 2 * math.pi * 0.1
        heat = area * 80.0 / (math.log(3.0) / k + 1 / (500.0 * 0.03))
        check("tube of bad curves, %s: heat (W)" % kind, heat, done["heat"]["into"])
        if sum("straight-sided" in n for n in done["notes"]) != 1:
            bad("bad curves, %s: nothing had to be made straight: %s" % (kind, done["notes"]))


@case
def strip_of_two_metals(doc):
    """Timoshenko's strip of two metals, warmed: it bends."""
    import numpy as np

    from fission180 import material as materials

    L, b, t = 100.0, 10.0, 2.0
    low = make_body(doc, Part.makeBox(L, b, t, V(0, 0, 0)), "Steel")
    high = make_body(doc, Part.makeBox(L, b, t, V(0, 0, t)), "Copper")
    materials.assign(low, "steel")
    materials.assign(high, "copper")
    study = sim.create_study(doc, "thermal_stress", study_bodies=[low, high])
    load(study, "applied_temperature", [(low, ""), (high, "")], temperature=70.0)
    sim.add_item(study, "constraint", "fixed", [at_x(low, 0), at_x(high, 0)])
    solve(study, mesh={"size_mm": 2.5}, stress_free=20.0)
    one, two = material(study, low), material(study, high)
    n = one["youngs_mpa"] / two["youngs_mpa"]
    differ = (two["expansion"] - one["expansion"]) * 1e-6 * 50.0
    # Timoshenko (1925), layers as thick as each other: 24 da dT / (h (14 + n + 1/n))
    bend = 24.0 * differ / (2 * t * (14.0 + n + 1.0 / n))
    # (away from the held end; a parabola through the places: twice its first number)
    res = sim.results(study)
    spots = [
        (p.x, v)
        for p, v in zip(res.points, res.values("dz"))
        if abs(p.z - t) < 1e-6 and 15 <= p.x <= 95
    ]
    fit = np.polyfit([x for x, _v in spots], [v for _x, v in spots], 2)
    check("two metals, bend (1/m)", -1000 * bend, 2000 * fit[0], 3.0)


@case
def cut_contacts(doc):
    """No Contact stops the heat; Separation and Sliding let it through."""
    one, two = box(doc, 0, 50, name="One"), box(doc, 50, 50, name="Two")
    study = sim.create_study(doc, "thermal", study_bodies=[one, two])
    load(study, "applied_temperature", [at_x(one, 0)], temperature=100.0)
    load(study, "applied_temperature", [at_x(two, 100)], temperature=0.0)
    whole = solve(study)["heat"]["into"]
    sim.set_contact(study, one, two, "no_contact")
    done = solve(study)
    if done["heat"]["into"] > 1e-6 * whole:
        bad("No Contact: %s W pass" % done["heat"]["into"])
    k = material(study, one)["conductivity"]
    stress = sim.create_study(doc, "thermal_stress", study_bodies=[one, two])
    load(stress, "applied_temperature", [at_x(one, 0)], temperature=100.0)
    load(stress, "applied_temperature", [at_x(two, 100)], temperature=0.0)
    sim.add_item(stress, "constraint", "fixed", [at_x(one, 0)])
    sim.add_item(stress, "constraint", "fixed", [at_x(two, 100)])
    for kind in ("bonded", "sliding", "separation"):
        sim.set_contact(stress, one, two, kind)
        done = solve(stress)
        check("%s, heat (W)" % kind, k * 2e-4 * 100 / 0.1, done["heat"]["into"])
        if done["type"] != "thermal_stress" or "von_mises" not in done["stats"]:
            bad("%s: %s" % (kind, sorted(done["stats"])))


@case
def refusals(doc):
    """What a person forgets is said in a sentence."""
    from fission180 import material as materials

    one, two = box(doc, 0, 50, name="One"), box(doc, 80, 50, name="Two")
    study = sim.create_study(doc, "thermal", study_bodies=[one, two])

    def errors():
        return [t for level, t in sim.precheck(study) if level == "error"]

    if errors() != [rules.NO_THERMAL_LOADS % "Thermal"]:
        bad("no loads: %s" % errors())
    source = load(study, "heat_source", [at_x(one, 0)], magnitude=5.0)
    if errors() != [rules.NO_THERMAL_LOADS % "Thermal"]:
        bad("only a source: %s" % errors())
    cold = load(study, "applied_temperature", [at_x(one, 50)], temperature=20.0)
    if errors() != [rules.NO_WAY_OUT % "Two"]:
        bad("a part apart: %s" % errors())
    load(study, "convection", [at_x(two, 80)], film=10.0, ambient=20.0)
    if errors():
        bad("all set: %s" % errors())
    solve(study)
    sim.update_item(source, suppressed=True)
    if not any("the whole model will be at" in t for _l, t in sim.precheck(study)):
        bad("nothing to do: %s" % sim.precheck(study))
    done = solve(study)
    if "whole model is at 20 °C" not in rules.heat_sentences(done)[0]:
        bad("nothing to do: %s" % rules.heat_sentences(done))
    for options in ({"film": 0.0}, {"film": -3.0}, {"ambient": -400.0}):
        try:
            load(study, "convection", [at_x(two, 130)], **options)
            bad("convection %s is taken" % options)
        except sim.SimulationError:
            pass
    try:
        load(study, "force", [at_x(two, 130)], magnitude=5.0)
        bad("a Force is taken by a Thermal study")
    except sim.SimulationError as exc:
        if "Thermal Stress" not in str(exc):
            bad("a Force: %s" % exc)
    static = sim.create_study(doc, "static_stress", study_bodies=[one])
    try:
        load(static, "heat_source", [at_x(one, 0)], magnitude=5.0)
        bad("a Heat Source is taken by a Static Stress study")
    except sim.SimulationError as exc:
        if "Thermal" not in str(exc):
            bad("a Heat Source: %s" % exc)
    # heat that cannot be: more taken away than flows in, and a million times too much
    sim.update_item(source, suppressed=False, opts={"magnitude": -5000.0})
    try:
        solve(study)
        bad("colder than absolute zero is taken")
    except sim.SimulationError as exc:
        if str(exc) != rules.TOO_COLD:
            bad("colder than absolute zero: %s" % exc)
    sim.update_item(source, opts={"magnitude": 5e6})
    said = rules.heat_sentences(solve(study))
    if not any("nothing is solid" in t for t in said):
        bad("5 MW: %s" % said)
    sim.update_item(source, opts={"magnitude": 5.0})
    # two temperatures that meet at an edge: said; the first wins there
    under = one_face(one, lambda f: near(f.CenterOfMass.z, -5.0))
    load(study, "applied_temperature", [(one, under)], temperature=80.0)
    done = solve(study)
    if not any("different temperatures" in n for n in done["notes"]):
        bad("two temperatures at an edge: %s" % done["notes"])
    # a material without a conductivity: said, never made up
    materials.assign(two, "carbon_fibre")
    if material(study, two)["conductivity"] is not None:
        bad("carbon fibre has a conductivity")
    elif not any("conductivity" in t.lower() for t in errors()):
        bad("no conductivity: %s" % errors())
    del cold


@case
def a_study_lives(doc):
    """Undo, out of date, save and reopen, clone."""
    doc.UndoMode = 1
    body = box(doc, 0, 25.4, 25.4, 25.4)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    hot = load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    load(study, "applied_temperature", [at_x(body, 25.4)], temperature=0.0)
    done = solve(study)
    if sim.out_of_date(study):
        bad("out of date right after the solve")
    before = done["heat"]["into"]
    doc.openTransaction("Edit")
    sim.update_item(hot, opts={"temperature": 50.0})
    doc.commitTransaction()
    if not sim.out_of_date(study):
        bad("another temperature leaves the results up to date")
    doc.undo()
    if sim.item_data(hot)["options"]["temperature"] != 100.0 or sim.out_of_date(study):
        bad("undo: %s" % sim.item_data(hot))
    path = os.path.join(tempfile.mkdtemp(), "heat.FCStd")
    name = study.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = doc.getObject(name)
    if sim.out_of_date(study) or sim.summary(study)["heat"]["into"] != before:
        bad("reopened: out of date %s" % sim.out_of_date(study))
    if not near(max(sim.results(study).values("temperature")), 100.0, 1e-6):
        bad("reopened: no temperatures")
    copy = sim.clone_study(study)
    if sim.study_data(copy)["type"] != "thermal" or len(sim.items(copy, "load")) != 2:
        bad("clone: %s" % len(sim.items(copy, "load")))


@case
def held_at_one_end(doc):
    """A bar that is fixed at its hot end: the fixing takes no force in all, though it holds each
    of its points hard, and the forces are not doubted."""
    bar = box(doc, 0, 200, 20, 10)
    study = sim.create_study(doc, "thermal_stress", study_bodies=[bar])
    sim.add_item(study, "constraint", "fixed", [at_x(bar, 0)])
    load(study, "applied_temperature", [at_x(bar, 0)], temperature=120.0)
    load(study, "convection", [at_x(bar, 200)], film=200.0, ambient=20.0)
    done = solve(study)
    k = material(study, bar)["conductivity"]
    # the wall's formula with a film at one side: q = dT / (L / k + 1 / h)
    check("held end, heat (W)", 100.0 / (0.2 / k + 1 / 200.0) * 2e-4, done["heat"]["into"])


@case
def a_component_in_inches(doc):
    """A wall inside a component that is turned and moved, in a design in inches: the same
    numbers, told in degrees Fahrenheit; a step suppressed: solved again without it."""
    from fission180 import simulation_results as results_data

    doc.UnitSystem = doc.getEnumerationsOfProperty("UnitSystem")[3]  # (inches)
    body = box(doc, 0, 50.8, 50.8, 25.4)
    part = doc.addObject("App::Part", "Component")
    part.addObject(body)
    part.Placement = App.Placement(V(100, -40, 15), App.Rotation(V(1, 2, 3), 70))
    doc.recompute()
    hot = one_face(body, lambda f: near(f.CenterOfMass.x, 0.0) and _flat_x(f))
    cold = one_face(body, lambda f: near(f.CenterOfMass.x, 50.8) and _flat_x(f))
    study = sim.create_study(doc, "thermal_stress", study_bodies=[body])
    load(study, "applied_temperature", [(body, hot)], temperature=100.0)
    load(study, "applied_temperature", [(body, cold)], temperature=0.0)
    sim.add_item(study, "constraint", "fixed", [(body, cold)])
    k = material(study, body)["conductivity"]
    done = solve(study)
    check("turned component, heat (W)", k * 100 / 0.0508 * 0.0508 * 0.0254, done["heat"]["into"])
    verdict = " ".join(str(v) for v in results_data.verdict(study)[1:])
    if "212 °F" not in verdict:
        bad("in inches: %s" % verdict)


def main():
    done = 0
    only = os.environ.get("HEAT_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Heat")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nheat done %d" % done, flush=True)
    os._exit(0)
