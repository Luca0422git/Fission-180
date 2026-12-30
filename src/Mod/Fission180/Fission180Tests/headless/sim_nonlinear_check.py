# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nonlinear Static Stress against the textbook: a strip bent far, rolled up by a moment and swung on a
pin; a beam bent past its yield point and let go; a thick ball that gives way; rubber pulled long. Then
what a person does with it. The formulas and where they come from:
docs/fission180/dev/research/fusion-nonlinear.md, part 6. Real FreeCAD, no window; run by
unit/test_sim_nonlinear_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "nonlinear BAD <what>" for what is wrong and
"nonlinear done <n>". NONLINEAR_ONLY="elastica rubber" runs only those."""

import math
import os
import tempfile
import time
import traceback

import FreeCAD as App
import Part

from fission180 import material as materials
from fission180 import simulation as sim
from fission180 import simulation_core as core
from fission180 import simulation_meeting as meeting
from fission180 import simulation_meeting_core as meets
from fission180 import simulation_nonlinear as steps
from Fission180Tests.headless.sim_benchmarks import make_body, material, near, one_face

V = App.Vector
KIND = "nonlinear_static"
CASES = []
WORD = "nonlinear"  # (the checks of the event studies use these functions too)


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\n%s BAD %s" % (WORD, text), flush=True)


def check(name, formula, found, tolerance=1.0, whole=None):
    """tolerance: %, of the formula's value or of `whole`."""
    off = 100.0 * (found - formula) / (whole or formula)
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


def box(doc, length, b, h, x0=0.0, name="Strip", key="steel"):
    body = make_body(doc, Part.makeBox(length, b, h, V(x0, -b / 2, -h / 2)), name)
    materials.assign(body, key)
    return body


def flat(body, axis, where):
    """(body, the flat face square to an axis (0..2) at a place)."""

    def there(face):
        if face.Surface.TypeId != "Part::GeomPlane":
            return False
        n = face.normalAt(0, 0)
        return near(abs(n[axis]), 1.0) and near(face.CenterOfMass[axis], where, 1e-5)

    return (body, one_face(body, there))


def study_of(doc, bodies, size, **settings):
    study = sim.create_study(doc, KIND, study_bodies=bodies)
    sim.set_settings(study, dict(settings, mesh={"size_mm": size}))
    return study


def hold(study, refs, kind="fixed", **options):
    return sim.add_item(study, "constraint", kind, refs, options)


def push(study, kind, refs, **options):
    return sim.add_item(study, "load", kind, refs, options)


# (the limit is for a solver that hangs: less than test_sim_studies_freecad._run gives the whole program)
def solve(study, stops=False, timeout=5000):  # (for one that hangs: 1700 s cut off a slow one, 2026-12-30)
    began = time.time()
    done = sim.solve(study, timeout=timeout)
    ended = done["reached"] >= done["end"]
    if ended == stops:
        bad("%s: came to %s of %s" % (study.Label, done["reached"], done["end"]))
    print("  (%s: %.1f s, %d nodes)" % (study.Label, time.time() - began, done["mesh"]["nodes"]))
    return done


def moved(study, moment, where, tolerance=1e-4):
    """The mean movement of the nodes in a plane (axis, place) at a moment."""
    res = sim.results(study, moment)
    axis, at = where
    rows = [d for p, d in zip(res.points, res.displacements()) if abs(p[axis] - at) < tolerance]
    return [sum(d[k] for d in rows) / len(rows) for k in range(3)]


def in_plane(study, moment, key, where, tolerance=1e-4):
    """A result at every node of a plane (axis, place) of the undeformed model."""
    res = sim.results(study, moment)
    axis, at = where
    return [v for v, p in zip(res.values(key), res.points) if abs(p[axis] - at) < tolerance]


def at_point(study, moment, key, point):
    """A result at the node nearest a point."""
    res = sim.results(study, moment)
    k = min(range(len(res.points)), key=lambda i: (res.points[i] - V(*point)).Length)
    return res.values(key)[k]


# -- large bending ---------------------------------------------------------------------------------
@case
def elastica(doc):
    """A strip bent by a force that keeps its direction (Bisshopp and Drucker 1945; Mattiasson 1981)."""
    length, b, h = 200.0, 2.0, 1.0
    body = box(doc, length, b, h)
    study = study_of(doc, [body], 1.6, steps=5)
    steps.set_choice(study, body, {"model": "elastic"})
    hold(study, [flat(body, 0, 0.0)])
    force = 5.0 * material(study, body)["youngs_mpa"] * b * h**3 / 12 / length**2
    push(study, "force", [flat(body, 0, length)], magnitude=force, direction="vector", vector=[0, 0, -1])
    done = solve(study)
    for k, down, inward in ((1, 0.3017, 0.0564), (3, 0.6033, 0.2544), (5, 0.7138, 0.3876)):
        x, _y, z = moved(study, "t%d" % k, (0, length))
        check("Strip, load %d EI/L2: down / length" % k, down, -z / length)
        check("Strip, load %d EI/L2: inward / length" % k, inward, -x / length)
    held = done["reactions"]["Fixed 1"]
    check("Strip: what holds it carries the force", force, held["z"], 0.1)
    if [r["label"] for r in done["moments"]][:3] != ["Start", "20 % of the load", "40 % of the load"]:
        bad("the moments' names: %s" % [r["label"] for r in done["moments"]])


@case
def rolled(doc):
    """A strip rolled by a moment that goes on turning its end (exact: a circle). Further than about 70
    degrees CalculiX finds no balance on a strip one element thick; the study then says how far it came."""
    length, b, h = 100.0, 4.0, 1.0
    body = box(doc, length, b, h)
    study = study_of(doc, [body], 1.6, steps=4)
    steps.set_choice(study, body, {"model": "elastic"})
    hold(study, [flat(body, 0, 0.0)])
    stiff = material(study, body)["youngs_mpa"] * b * h**3 / 12
    end = flat(body, 0, length)
    push(study, "moment", [end], magnitude=math.pi / 3 * stiff / length, direction="vector", vector=[0, -1, 0])
    solve(study)
    for k, turn in ((2, math.pi / 6), (4, math.pi / 3)):
        x, _y, z = moved(study, "t%d" % k, (0, length))
        check("Strip rolled to %d deg: x" % math.degrees(turn), math.sin(turn) / turn, 1 + x / length)
        check("Strip rolled to %d deg: z" % math.degrees(turn), (1 - math.cos(turn)) / turn, z / length)


@case
def swings(doc):
    """A lever on a pin, its end pushed up: it turns about the pin and nothing bends it."""
    shape = Part.makeBox(60, 10, 6, V(-10, -5, -3)).cut(Part.makeCylinder(3, 6, V(0, 0, -3)))
    body = make_body(doc, shape, "Lever")
    materials.assign(body, "steel")
    study = study_of(doc, [body], 4.0, steps=4)
    bore = (body, one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
    hold(study, [bore], "pin", radial=True, axial=True, tangential=False)
    # (its corner line at x = 50 goes up by 40: 53.1 degrees when it was on the axis' height)
    edge = next(
        "Edge%d" % i
        for i, e in enumerate(body.Shape.Edges, 1)
        if near(e.CenterOfMass.x, 50) and near(e.CenterOfMass.y, 5) and near(e.CenterOfMass.z, 0)
    )
    hold(study, [(body, edge)], "displacement", x=None, y=30.0, z=None)
    done = solve(study)
    r = math.hypot(50, 5)
    turn = math.asin(35 / r) - math.asin(5 / r)
    x, y, _z = moved(study, "t4", (0, 50.0))
    check("Lever on a pin, turned %.1f deg: x" % math.degrees(turn), 50 * (math.cos(turn) - 1), x)
    check("Lever on a pin: y", 50 * math.sin(turn), y)
    if done["stats"]["von_mises"]["max"] > 1.0:
        bad("a lever that turns freely has a stress of %s MPa" % done["stats"]["von_mises"]["max"])


@case
def pushed_where_held(doc):
    """Loads right on the bore a Pin holds and on the face a Remote holds: the reactions carry them."""
    shape = Part.makeBox(60, 10, 6, V(-10, -5, -3)).cut(Part.makeCylinder(3, 6, V(0, 0, -3)))
    for kind, options in (
        ("pin", {"radial": True, "axial": True, "tangential": True}),
        ("remote", {"point": [-20.0, 0.0, 0.0]}),
    ):
        body = make_body(doc, shape, "Lug")
        materials.assign(body, "steel")
        study = study_of(doc, [body], 6.0, steps=2, gravity={"on": True})
        bore = (body, one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
        there = bore if kind == "pin" else flat(body, 0, -10.0)
        held = hold(study, [there], kind, **options)
        load = "bearing" if kind == "pin" else "force"
        push(study, load, [there], magnitude=100.0, direction="vector", vector=[1, 0, 0])
        for row in solve(study)["moments"][1:]:
            x, _y, z = row["reactions"][held.Label]
            check("Load on what a %s holds, N" % kind, -100.0 * row["share"], x, 0.1)
            weight = material(study, body)["density"] * 1e-12 * body.Shape.Volume * 9806.65
            check("The weight a %s carries, N" % kind, weight * row["share"], z, 0.1)


@case
def swings_unheld(doc):
    """"Remove rigid body modes" left on does not hold a lever that a Pin holds already."""
    shape = Part.makeBox(60, 10, 6, V(-10, -5, -3)).cut(Part.makeCylinder(3, 6, V(0, 0, -3)))
    body = make_body(doc, shape, "Lever")
    materials.assign(body, "steel")
    study = study_of(doc, [body], 6.0, steps=2, remove_rigid=True)
    bore = (body, one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
    hold(study, [bore], "pin", radial=True, axial=True, tangential=False)
    edge = next(
        "Edge%d" % i
        for i, e in enumerate(body.Shape.Edges, 1)
        if near(e.CenterOfMass.x, 50) and near(e.CenterOfMass.y, 5) and near(e.CenterOfMass.z, 0)
    )
    hold(study, [(body, edge)], "displacement", x=None, y=5.0, z=None)
    high = solve(study)["stats"]["von_mises"]["max"]
    if high > 1.0:
        bad("the lever is held by nothing but its pin and has a stress of %s MPa" % high)


@case
def shaft_turns(doc):
    """A shaft in a Frictionless bore on a slanted axis, turned by its arm: nothing holds it back. Pulled
    along the bore it stretches as in Static Stress."""
    place = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 0.5), 50))
    arm = Part.makeBox(30, 6, 6, V(0, -3, 20))
    round_face = lambda f: f.Surface.TypeId == "Part::GeomCylinder"
    shaft = make_body(doc, Part.makeCylinder(5, 20).fuse(arm).removeSplitter(), "Shaft")
    materials.assign(shaft, "steel")
    shaft.Placement = place
    doc.recompute()

    def there(elements, point):
        point = place.multVec(V(*point))
        return next(i for i, e in enumerate(elements, 1) if near((e.CenterOfMass - point).Length, 0, 1e-4))

    study = study_of(doc, [shaft], 6.0, steps=2)
    held = hold(study, [(shaft, one_face(shaft, round_face))], "frictionless")
    hold(study, [(shaft, "Face%d" % there(shaft.Shape.Faces, (0, 0, 0)))], "frictionless")
    up = place.Rotation.multVec(V(0, 1, 0))
    k = max(range(3), key=lambda i: abs(up[i]))
    way = {a: None for a in "xyz"}
    way["xyz"[k]] = math.copysign(15.0, up[k])
    hold(study, [(shaft, "Edge%d" % there(shaft.Shape.Edges, (30, -3, 23)))], "displacement", **way)
    done = solve(study)
    if done["stats"]["von_mises"]["max"] > 0.1 or done["reactions"][held.Label]["total"] > 0.1:
        bad("the shaft turns freely but feels %s" % done["reactions"])

    bar = make_body(doc, Part.makeCylinder(5, 20), "Bar")
    materials.assign(bar, "steel")
    found = {}
    for kind in (KIND, "static_stress"):
        study = sim.create_study(doc, kind, study_bodies=[bar])
        sim.set_settings(study, {"mesh": {"size_mm": 5.0}})
        hold(study, [(bar, one_face(bar, round_face))], "frictionless")
        hold(study, [flat(bar, 2, 0.0)], "frictionless")
        hold(study, [(bar, "Vertex1")], "displacement", x=None, y=0.0, z=None)
        push(study, "force", [flat(bar, 2, 20.0)], magnitude=5000.0, direction="vector", vector=[0, 0, 1])
        found[kind] = sim.solve(study, timeout=600)["stats"]["displacement"]["max"]
    check("Bar pulled along its frictionless bore, mm", found["static_stress"], found[KIND], 0.2)


# -- yielding --------------------------------------------------------------------------------------
@case
def bent_past_yield(doc):
    """A beam bent past its yield point, then let go (Chakrabarty): how much of the bend stays."""
    length, b, h, sy = 60.0, 4.0, 10.0, 250.0
    body = box(doc, length, b, h, name="Beam")
    study = study_of(doc, [body], 2.0, steps=10, load_curve="unload")
    e = material(study, body)["youngs_mpa"]
    steps.set_choice(study, body, {"model": "plastic", "numbers": {"yield": sy, "tangent": e / 1000}})
    hold(study, [flat(body, 0, 0.0)], "frictionless")
    hold(study, [flat(body, 1, -b / 2)], "frictionless")
    corner = next(
        "Edge%d" % i
        for i, ed in enumerate(body.Shape.Edges, 1)
        if near(ed.CenterOfMass.x, 0) and near(ed.CenterOfMass.z, -h / 2)
    )
    hold(study, [(body, corner)], "displacement", x=None, y=None, z=0.0)
    first = sy * b * h * h / 6
    push(study, "moment", [flat(body, 0, length)], magnitude=1.375 * first, direction="vector", vector=[0, -1, 0])
    done = solve(study)
    # how it bends with a little hardening: the moment of the stress over the height, by numbers
    slope = 1 / (e / 1000)
    curve = lambda k: _bent(k, e, sy, slope, b, h)
    low, high = 1.0, 5.0
    for _i in range(60):
        mid = (low + high) / 2
        low, high = (low, mid) if curve(mid) > 1.375 * first else (mid, high)
    kappa = low * 2 * sy / (e * h)
    # (the end face stays flat: what it turned by is the curvature times the length)
    for moment, value, name in (
        ("t5", kappa * length, "Beam bent to 1.375 x its first yield: turn of its end"),
        ("t10", (low - 1.375) * 2 * sy / (e * h) * length, "Beam let go: the turn that stays"),
    ):
        top = at_point(study, moment, "dx", (length, 0, h / 2))
        under = at_point(study, moment, "dx", (length, 0, -h / 2))
        # (the end that the moment turns cannot change its shape, which stiffens the beam next to it)
        check(name, value, (under - top) / h, 2.0, whole=kappa * length)
    stays = at_point(study, "t10", "sxx", (length / 2, 0, h / 2))
    check("Beam let go: stress left at its surface, MPa", 0.375 * sy, stays, 3.0, whole=sy)
    row = done["moments"][-1]
    if not row["off"] or row["label"] != "Load off" or not done["yields_at"]:
        bad("the load off: %s, yields at %s" % (row, done["yields_at"]))


def _bent(ratio, e, sy, slope, b, h):
    """The moment of a beam bent to `ratio` x its first yield curvature, some hardening."""
    kappa, total, n = ratio * 2 * sy / (e * h), 0.0, 2000
    for i in range(n):
        z = (i + 0.5) * h / 2 / n
        strain = kappa * z
        total += 2 * b * z * (e * strain if strain < sy / e else sy + (strain - sy / e) / slope) * h / 2 / n
    return total


@case
def stretched(doc):
    """A bar past its yield point: the tangent modulus counts (true stress over true strain)."""
    length = 30.0
    body = box(doc, length, 10.0, 10.0, name="Bar")
    study = study_of(doc, [body], 5.0, steps=4)
    e = material(study, body)["youngs_mpa"]
    steps.set_choice(study, body, {"model": "plastic", "numbers": {"yield": 250.0, "tangent": 2000.0}})
    hold(study, [flat(body, 0, 0.0)], "frictionless")
    hold(study, [flat(body, 1, -5.0)], "frictionless")
    hold(study, [flat(body, 2, -5.0)], "frictionless")
    strain = 250.0 / e + 50.0 / 2000.0
    hold(study, [flat(body, 0, length)], "displacement", x=length * (math.exp(strain) - 1), y=None, z=None)
    done = solve(study)
    check("Bar stretched by %.4g %%: true stress, MPa" % (100 * strain), 300.0, done["stats"]["von_mises"]["max"], 0.3)
    check("Bar: permanent strain", strain - 300.0 / e, done["stats"]["plastic_strain"]["max"], 0.5)
    nu = material(study, body)["poisson"]
    area = 100.0 * math.exp(-2 * (nu * 300.0 / e + 0.5 * (strain - 300.0 / e)))
    check("Bar: the force that stretches it, N", 300.0 * area, done["reactions"]["Prescribed Displacement 1"]["x"], 0.5)


@case
def ball_gives_way(doc):
    """A thick ball under pressure from inside (Hill 1950): how it grows, and where it gives way."""
    a, b, sy = 10.0, 20.0, 240.0
    whole = Part.makeSphere(b).cut(Part.makeSphere(a)).common(Part.makeBox(b, b, b))
    body = make_body(doc, whole, "Ball")
    materials.assign(body, "steel")
    study = study_of(doc, [body], 4.0, steps=10)
    props = material(study, body)
    e, nu = props["youngs_mpa"], props["poisson"]
    steps.set_choice(study, body, {"model": "plastic", "numbers": {"yield": sy, "tangent": 0.0}})
    for axis in range(3):
        hold(study, [flat(body, axis, 0.0)], "frictionless")
    collapse = 2 * sy * math.log(b / a)
    inner = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomSphere" and near(f.Surface.Radius, a))
    push(study, "pressure", [(body, inner)], magnitude=1.2 * collapse)
    done = solve(study, stops=True)
    check("Thick ball: gives way at, MPa", collapse, 1.2 * collapse * done["reached"], 2.0)
    # how far the yielding has come at 70 % of the asked pressure, and the outside's growth there
    p, low, high = 0.7 * 1.2 * collapse, a, b
    for _i in range(60):
        c = (low + high) / 2
        there = 2 * sy * math.log(c / a) + 2 * sy / 3 * (1 - c**3 / b**3)
        low, high = (low, c) if there > p else (c, high)
    grown = sy * (1 - nu) * low**3 / (e * b * b)
    check("Thick ball at %.0f MPa: the outside moves, mm" % p, grown, at_point(study, "t7", "displacement", (0, 0, b)), 1.0)
    if "gives way" not in " ".join(steps.nl.sentences(KIND, done)):
        bad("the ball gave way: %s" % steps.nl.sentences(KIND, done))


@case
def stays_on_its_curve(doc):
    """A clamped bar of steel that yields at 207 MPa and gets no stronger, bent far: no node shows more,
    also at the clamped edge, where the numbers carried out of the elements overshoot."""
    body = box(doc, 60.0, 10.0, 5.0)
    study = study_of(doc, [body], 6.0, steps=2)
    steps.set_choice(study, body, {"model": "plastic", "numbers": {"yield": 207.0, "tangent": 0.0}})
    hold(study, [flat(body, 0, 0.0)])
    hold(study, [flat(body, 0, 60.0)], "displacement", x=None, y=None, z=-2.0)
    done = solve(study)
    check("Bar past its yield point: its highest stress, MPa", 207.0, done["stats"]["von_mises"]["max"], 0.1)
    check("Bar past its yield point: its safety factor", 1.0, done["stats"]["safety"]["min"], 0.1)


# -- rubber ----------------------------------------------------------------------------------------
@case
def rubber(doc):
    """A rubber block pulled to twice its length and pressed to three quarters (Treloar, Rivlin)."""
    side = 10.0
    body = box(doc, side, side, side, name="Rubber")
    for model, c10, c01 in (("neo_hooke", 0.5, 0.0), ("mooney", 0.4, 0.1)):
        for stretch in (0.75, 1.5, 2.0):
            study = study_of(doc, [body], 5.0, steps=4)
            numbers = {"c10": c10, "d1": 0.002}
            if model == "mooney":
                numbers["c01"] = c01
            steps.set_choice(study, body, {"model": model, "numbers": numbers})
            hold(study, [flat(body, 0, 0.0)], "frictionless")
            hold(study, [flat(body, 1, -side / 2)], "frictionless")
            hold(study, [flat(body, 2, -side / 2)], "frictionless")
            pulled = hold(study, [flat(body, 0, side)], "displacement", x=side * (stretch - 1), y=None, z=None)
            done = solve(study)
            force = 2 * (stretch - stretch**-2) * (c10 + c01 / stretch) * side**2
            check("%s to %g x its length, N" % (core.fmt(c10) + "/" + core.fmt(c01), stretch), force, done["reactions"][pulled.Label]["x"], 0.5)
            sim.delete_study(study)


# -- contact ---------------------------------------------------------------------------------------
@case
def pressed(doc):
    """Steel on aluminium, pressed together with a smooth contact: each shortens by its own p L / E."""
    parts = [
        box(doc, 20.0, 10.0, 10.0, 0.0, "Steel"),
        box(doc, 30.0, 10.0, 10.0, 20.0, "Aluminium", "aluminium_6061"),
    ]
    study = study_of(doc, parts, 5.0, steps=2)
    for body in parts:
        steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, parts[0], parts[1], "separation", friction=0.0)
    hold(study, [flat(parts[0], 0, 0.0)], "frictionless")
    for body in parts:
        hold(study, [flat(body, 1, -5.0)], "frictionless")
        hold(study, [flat(body, 2, -5.0)], "frictionless")
    push(study, "pressure", [flat(parts[1], 0, 50.0)], magnitude=100.0)
    solve(study)
    youngs = [material(study, b)["youngs_mpa"] for b in parts]
    short = 100.0 * (20.0 / youngs[0] + 30.0 / youngs[1])
    check("Steel on aluminium, 100 MPa: how much shorter, mm", short, -moved(study, "t2", (0, 50.0))[0])
    felt = in_plane(study, "t2", "contact_pressure", (0, 20.0))  # (the nodes of both bodies there)
    check("Steel on aluminium: contact pressure, MPa", 100.0, sum(felt) / len(felt), 2.0)
    if min(felt) < 70.0:
        bad("a node between the two shows only %.1f MPa" % min(felt))
    check("Steel on aluminium: stress, MPa", 100.0, at_point(study, "t2", "von_mises", (40.0, 0.0, 0.0)))


@case
def leaves(doc):
    """Two leaves of a spring, one on the other, free to slide: each carries half (F L3 / 3 E I)."""
    length, b, h, force = 100.0, 10.0, 2.0, 10.0
    parts = [box(doc, length, b, h, 0.0, "Lower"), box(doc, length, b, h, 0.0, "Upper")]
    parts[1].Placement.Base = parts[1].Placement.Base + V(0, 0, h)
    doc.recompute()
    study = study_of(doc, parts, 4.0, steps=2)
    for body in parts:
        steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, parts[0], parts[1], "separation", friction=0.0)
    hold(study, [flat(p, 0, 0.0) for p in parts])
    push(study, "force", [flat(parts[1], 2, 1.5 * h)], magnitude=force, direction="vector", vector=[0, 0, -1])
    solve(study)
    stiff = 2.0 * material(study, parts[0])["youngs_mpa"] * b * h**3 / 12.0
    down = -moved(study, "t2", (0, length))[2]
    check("Two leaves that slide: the tip goes down, mm", force * length**3 / (8.0 * stiff), down, 2.0)


@case
def slides_far(doc):
    """A block pressed on a plate and pulled along it, almost its own length: the friction stays."""
    plate = make_body(doc, Part.makeBox(40, 10, 5, V(0, 0, -5)), "Plate")
    block = make_body(doc, Part.makeBox(10, 10, 5, V(5, 0, 0)), "Block")
    study = study_of(doc, [plate, block], 5.0, steps=4)
    for body in (plate, block):
        materials.assign(body, "steel")
        steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, plate, block, "separation", friction=0.3)
    hold(study, [flat(plate, 2, -5.0)])
    pulled = hold(study, [flat(block, 2, 5.0)], "displacement", x=9.0, y=0.0, z=None)
    steps.set_item_curve(pulled, [[0.25, 0], [1, 1]])
    pressed = push(study, "pressure", [flat(block, 2, 5.0)], magnitude=10.0)
    steps.set_item_curve(pressed, [[0, 0], [0.25, 1]])
    for row in solve(study)["moments"][2:]:
        held = row["reactions"]["Fixed 1"]
        check("Block pulled along a plate, moment %d: friction, N" % row["number"], -300.0, held[0], 1.0)
        check("Block pulled along a plate, moment %d: weight on it, N" % row["number"], 1000.0, held[2], 0.1)


@case
def leaves_slide(doc):
    """Two leaves with a Sliding contact, bent far together: they slide along each other and stay on each
    other. Bent a little they do what Static Stress says."""
    length, b, h = 60.0, 6.0, 2.0
    lower, upper = box(doc, length, b, h, name="Lower"), box(doc, length, b, h, name="Upper")
    upper.Placement.Base = upper.Placement.Base + V(0, 0, h)
    doc.recompute()
    small = {}
    for kind, force in ((KIND, 1200.0), (KIND, 1.0), ("static_stress", 1.0)):
        study = sim.create_study(doc, kind, study_bodies=[lower, upper])
        sim.set_settings(study, {"mesh": {"size_mm": 6.0}})
        if kind == KIND:
            sim.set_settings(study, {"steps": 2})
            for body in (lower, upper):
                steps.set_choice(study, body, {"model": "elastic"})
        sim.set_contact(study, lower, upper, "sliding")
        hold(study, [flat(lower, 0, 0.0), flat(upper, 0, 0.0)])
        push(study, "force", [flat(upper, 0, length)], magnitude=force, direction="vector", vector=[0, 0, -1])
        done = sim.solve(study, timeout=600)
        if force == 1.0:
            small[kind] = done["stats"]["displacement"]["max"]
            continue
        for moment in ("t1", "t2"):
            apart = _apart(sim.results(study, moment), h / 2)
            print("| Leaves that slide: farthest apart, mm | 0 | %.4f | |" % apart, flush=True)
            if apart > 0.05:
                bad("the leaves are %.3f mm apart or in each other (%s)" % (apart, moment))
    check("Leaves that slide, bent a little, mm", small["static_stress"], small[KIND], 0.2)


def _journal(doc, kind=KIND):
    """(study, shaft, the edge at the end of its arm): a shaft with an arm in a ring, a Sliding contact."""
    ring = make_body(doc, Part.makeCylinder(8, 2).cut(Part.makeCylinder(5, 2)), "Ring")
    arm = Part.makeBox(12, 4, 2, V(0, -2, 2))
    shaft = make_body(doc, Part.makeCylinder(5, 2).fuse(arm).removeSplitter(), "Shaft")
    for body in (ring, shaft):
        materials.assign(body, "steel")
    study = sim.create_study(doc, kind, study_bodies=[ring, shaft])
    sim.set_settings(study, {"mesh": {"size_mm": 4.0}})
    if kind == KIND:
        sim.set_settings(study, {"steps": 2})
        for body in (ring, shaft):
            steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, ring, shaft, "sliding")
    hold(study, [(ring, one_face(ring, lambda f: near(getattr(f.Surface, "Radius", 0), 8)))])
    hold(study, [flat(shaft, 2, 0.0)], "frictionless")
    edges = enumerate(shaft.Shape.Edges, 1)
    end = next(i for i, e in edges if near((e.CenterOfMass - V(12, -2, 3)).Length, 0, 1e-4))
    return study, shaft, "Edge%d" % end


@case
def shaft_in_a_ring(doc):
    """A shaft turned by 30 degrees in a ring it slides in feels nothing. The elements follow a round face
    only roughly: small ones are made there, what stays is said, and with large ones there is no result."""
    study, shaft, end = _journal(doc)
    held = hold(study, [(shaft, end)], "displacement", x=None, y=6.0, z=None)
    done = solve(study)
    high = done["stats"]["von_mises"]["max"]
    print("| Shaft turned in a ring: stress that is not real, MPa | 0 | %.3g | |" % high, flush=True)
    if high > 10.0 or done["reactions"][held.Label]["total"] > 0.1:
        bad("the shaft turns freely but shows %.3g MPa, %s" % (high, done["reactions"]))
    if not any("is not real" in n for n in done["notes"]):
        bad("nothing says that a part of the stress is not real: %s" % done["notes"])
    round_face = (shaft, one_face(shaft, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
    sim.add_item(study, "mesh", "local", [round_face], {"size": 4.0})
    try:
        done = sim.solve(study, timeout=600)
        bad("a shaft with large elements turned and showed %s MPa" % done["stats"]["von_mises"]["max"])
    except sim.SimulationError as exc:
        if "no result" not in str(exc) or "1 mm or less" not in str(exc):
            bad("a shaft with large elements turned: %s" % exc)


@case
def pin_in_a_ring(doc):
    """A pin pulled against the ring it slides in moves as in Static Stress."""
    found = {}
    for kind in (KIND, "static_stress"):
        study, shaft, end = _journal(doc, kind)
        round_face = (shaft, one_face(shaft, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
        sim.add_item(study, "mesh", "local", [round_face], {"size": 1.0})
        hold(study, [(shaft, end)], "displacement", x=None, y=0.0, z=None)
        push(study, "force", [flat(shaft, 0, 12.0)], magnitude=1000.0, direction="vector", vector=[1, 0, 0])
        found[kind] = sim.solve(study, timeout=600)["stats"]["displacement"]["max"]
    check("Pin pulled in a ring, mm", found["static_stress"], found[KIND], 2.0)


@case
def round_faces_fit(doc):
    """Meshed only: where nobody set a size, the elements of a round Sliding face follow it well enough for a
    result: in a small fit, beside a keyway, round a hole across the shaft, and on a shaft far longer than the
    ring (small elements only where they touch, unless it is pulled through)."""
    real = meeting.Meeting._curved_contact

    def look(side, contact):
        real(side, contact)
        for row in side.curved:
            found.append(meets.worst(side.job._plain, row["rows"], row["nearest"])[0] / meets.COARSE)
        raise sim.SimulationError("far enough")

    fits = (("small", 1.5, 6.0), ("keyway", 15.0, 45.0), ("hole", 10.0, 20.0), ("long", 5.0, 15.0))
    for name, radius, height in fits:
        found = []
        ring = Part.makeCylinder(1.6 * radius, height).cut(Part.makeCylinder(radius, height))
        shaft = Part.makeCylinder(radius, height + (60.0 if name == "long" else 0.0))
        if name == "keyway":
            shaft = shaft.cut(Part.makeBox(radius, radius / 2, height, V(0.7 * radius, -radius / 4, 0)))
        elif name == "hole":
            across = V(-2 * radius, 0, height / 2)
            shaft = shaft.cut(Part.makeCylinder(radius / 4, 4 * radius, across, V(1, 0, 0)))
        parts = [make_body(doc, ring, "Ring"), make_body(doc, shaft, "Shaft")]
        for part in parts:
            materials.assign(part, "steel")
        study = sim.create_study(doc, KIND, study_bodies=parts)
        sim.set_contact(study, parts[0], parts[1], "sliding")
        hold(study, [flat(part, 2, 0.0) for part in parts])
        plan = meeting.round_plan(study)
        if [row["touching"] for row in plan] != [name == "long"]:
            bad("%s: small elements where: %s" % (name, plan))
        if name == "long":
            pulled = hold(study, [flat(parts[1], 2, height + 60.0)], "displacement", x=None, y=None, z=5.0)
            if meeting.round_plan(study)[0]["touching"]:
                bad("a shaft that is pulled through has large elements outside the ring")
            pulled.Suppressed = True
        meeting.Meeting._curved_contact = look
        try:
            sim.solve(study, timeout=300)
        except sim.SimulationError as exc:
            if "far enough" not in str(exc):
                bad("%s: %s" % (name, exc))
        finally:
            meeting.Meeting._curved_contact = real
        print("| Round face, %s: off it, of what is allowed | 1 | %.2f | |" % (name, max(found or [9.0])), flush=True)
        if not found or max(found) > 0.9:
            bad("%s: its elements do not follow the round face: %s" % (name, found))


def _apart(res, height):
    """The farthest that a node of the upper leaf is from the lower leaf's face, both at `height` at the
    start and seen from the side; those past its end are left out."""
    twins = {}
    for p, d in zip(res.points, res.displacements()):
        if near(p.z, height):
            twins.setdefault((round(p.x, 3), round(p.y, 3)), []).append(p + d)
    pairs = [(x, both) for (x, _y), both in sorted(twins.items()) if len(both) == 2]
    lower = sorted((both[0].x, both[0].z) for _x, both in pairs)
    worst = 0.0
    for _x, both in pairs:
        q = (both[1].x, both[1].z)
        for a, c in zip(lower, lower[1:]):
            if a[0] <= q[0] <= c[0] and c[0] - a[0] > 1e-6:
                along = (c[0] - a[0], c[1] - a[1])
                worst = max(
                    worst, abs((q[0] - a[0]) * along[1] - (q[1] - a[1]) * along[0]) / math.hypot(*along)
                )
                break
    return worst


# -- what a person does with it --------------------------------------------------------------------
@case
def used(doc):
    """Undo, a load's own curve, Clone Study, save and open again."""
    from fission180 import transactions

    body = box(doc, 60.0, 6.0, 2.0)
    study = study_of(doc, [body], 3.0, steps=4)
    hold(study, [flat(body, 0, 0.0)])
    down = push(study, "force", [flat(body, 0, 60.0)], magnitude=2.0, direction="vector", vector=[0, 0, -1])
    side = push(study, "force", [flat(body, 0, 60.0)], magnitude=1.0, direction="vector", vector=[0, 1, 0])
    doc.UndoMode = 1
    with transactions.undo_step(doc, "Load Curve"):
        steps.set_item_curve(side, [[0, 0], [0.5, 1], [1, 0]])
    done = solve(study)
    mid, last = moved(study, "t2", (0, 60.0)), moved(study, "t4", (0, 60.0))
    if not (mid[1] > 0.01 and abs(last[1]) < 0.02 * mid[1] and last[2] < 1.9 * mid[2] < 0):
        bad("a load with a curve of its own: %s, then %s" % (mid, last))
    check("Two curves: what holds it at the end, N", 2.0, done["reactions"]["Fixed 1"]["z"], 0.2)
    half = done["by_case"]["t2"]["reactions"]["Fixed 1"] if "by_case" in done else {}
    if half:
        check("Two curves: sideways in the middle, N", -1.0, half["y"], 0.2)
    if sim.out_of_date(study):
        bad("just solved and out of date")
    doc.undo()
    if steps.item_curve(side) is not None or not sim.out_of_date(study):
        bad("Undo did not take the curve back")
    doc.redo()
    if steps.item_curve(side) is None or sim.out_of_date(study):
        bad("Redo did not bring the curve back")
    copy = sim.clone_study(study)
    if [steps.item_curve(i) is not None for i in sim.items(copy, "load")] != [False, True]:
        bad("Clone Study lost the curve")
    sim.set_settings(study, {"load_curve": "table", "load_table": [[0, 0], [1, -1]]})
    path = os.path.join(tempfile.mkdtemp(), "nonlinear.FCStd")
    names = study.Name, side.Name, body.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study, side, body = (doc.getObject(n) for n in names)
    if steps.item_curve(side) is None or sim.settings(study)["load_table"] != [[0, 0], [1, -1]]:
        bad("opened again: the curves are gone")
    if sim.solved_cases(study) != ["t%d" % k for k in range(5)]:
        bad("opened again: %s" % sim.solved_cases(study))
    if len(sim.results(study, "t4").values("plastic_strain")) != done["mesh"]["nodes"]:
        bad("opened again: no plastic strain")
    sim.set_settings(study, {"load_table": [[0, 0], [0, 1]]})
    if not any(level == "error" and "go up" in t for level, t in sim.precheck(study)):
        bad("a table that goes back in time: %s" % sim.precheck(study))
    try:
        steps.set_choice(study, body, {"model": "plastic", "numbers": {"yield": -5.0}})
        bad("a yield strength below zero was taken")
    except sim.SimulationError:
        pass
    os.remove(path)


@case
def loose(doc):
    """A body nothing holds: a sentence, no result."""
    body = box(doc, 30.0, 6.0, 4.0)
    study = study_of(doc, [body], 4.0, steps=3)
    hold(study, [flat(body, 0, 0.0)], "frictionless")
    push(study, "force", [flat(body, 0, 30.0)], magnitude=5.0, direction="vector", vector=[0, 1, 0])
    try:
        done = sim.solve(study, timeout=300)
        bad("a loose body was solved: %s" % done["moments"])
    except sim.SimulationError as exc:
        print("  (said: %s)" % exc)


def run(cases, word, kind, only):
    global WORD
    WORD, done = word, 0
    core.STUDY_TYPES = tuple((k, t, ok or k == kind) for k, t, ok in core.STUDY_TYPES)
    only = only.split()
    for function in [f for f in cases if not only or f.__name__ in only]:
        doc = App.newDocument("Steps")
        try:
            function(doc)
            done += 1
        except Exception:
            why = traceback.format_exc()  # (what it was first: only this line is quoted when the test fails)
            bad("%s: %s\n%s" % (function.__name__, why.strip().splitlines()[-1], why))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\n%s done %d" % (word, done), flush=True)
    os._exit(0)


def main():
    run(CASES, "nonlinear", KIND, os.environ.get("NONLINEAR_ONLY", ""))
