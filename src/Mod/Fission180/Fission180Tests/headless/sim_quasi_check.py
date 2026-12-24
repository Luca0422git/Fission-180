# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation against formulas a hand can follow: a block pushed along a floor
(friction), a snap hook, a ring pressed on a shaft. The formulas and where they come from:
docs/fission180/dev/research/fusion-event.md, part 7. Real FreeCAD, no window; run by
unit/test_sim_studies_freecad.py.

Prints the same rows as sim_nonlinear_check; "quasi done <n>" at the end. QUASI_ONLY="friction" runs only
those."""

import math
import os
import shutil
import tempfile
import time

import FreeCAD as App
import numpy as np
import Part

from fission180 import simulation as sim
from fission180 import simulation_bends as bends
from fission180 import simulation_contact_core as contact_core
from fission180 import simulation_core as core
from fission180 import simulation_motion as motion
from fission180 import simulation_nonlinear as steps
from fission180 import simulation_nonlinear_core as nl
from fission180 import transactions
from Fission180Tests.headless import sim_nonlinear_check as base
from Fission180Tests.headless.sim_nonlinear_check import V, check, flat, hold, make_body
from Fission180Tests.headless.sim_nonlinear_check import materials

KIND = "quasi_static"
CASES = []
OPEN = []  # runs only when QUASI_ONLY names it: hooks (half an hour or more) and the rings, which do not all pass


def case(function):
    CASES.append(function)
    return function


def solve(study, **how):
    """As the other checks do; and no force may jump and come back."""
    done = base.solve(study, **how)
    print("  (tries: %s; not to trust: %s)" % (done["tries"], done["strayed"]), flush=True)
    if done["strayed"]:
        bad("a force jumps and comes back: %s" % done["strayed"])
    return done


def on_demand(function):
    OPEN.append(function)
    return function


bad = base.bad


def block(doc, name, size, at, key="steel"):
    body = make_body(doc, Part.makeBox(size[0], size[1], size[2], V(*at)), name)
    materials.assign(body, key)
    return body


def near_edge(edge, z):
    return abs(edge.CenterOfMass.z - z) < 1e-6


def study_of(doc, bodies, size, **settings):
    study = sim.create_study(doc, KIND, study_bodies=bodies)
    sim.set_settings(study, dict(settings, mesh={"size_mm": size}))
    return study


@case
def friction(doc):
    """A block pressed on a rigid floor and dragged along it: the drag is friction times the press."""
    floor = block(doc, "Floor", (40, 20, 4), (0, 0, -4))
    slider = block(doc, "Slider", (10, 10, 10), (5, 5, 0))
    study = study_of(doc, [floor, slider], 5.0, friction=0.3, step_intervals=5)
    motion.set_rigid(study, [floor])
    hold(study, [flat(floor, 2, 0.0)])
    drag = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(slider, 2, 10.0)], {"x": 8.0, "y": 0.0, "z": None}
    )
    press = sim.add_item(study, "load", "pressure", [flat(slider, 2, 10.0)], {"magnitude": 10.0})
    steps.set_item_curve(press, [[0, 0], [1, 1]])
    steps.set_item_curve(drag, [[0, 0], [1, 0], [2, 1]])
    done = solve(study)
    last = done["moments"][-1]
    check("Block dragged with friction 0.3 under 1000 N: the drag, N", 300.0, abs(last["reactions"][drag.Label][0]))
    check("Block dragged: what the floor carries, N", 1000.0, abs(last["reactions"]["Fixed 1"][2]))


@case
def pin_pushes(doc):
    """A rigid pin 1 mm away from a springy post meets it and bends it 2 mm: F = 3 E I d / L3."""
    post = block(doc, "Post", (4, 10, 95), (0, -5, 0))
    pin = make_body(doc, Part.makeCylinder(3.0, 14.0, V(-4.0, -7.0, 90.0), V(0, 1, 0)), "Pin")
    materials.assign(pin, "steel")
    study = study_of(doc, [post, pin], 4.0, friction=0.0, step_intervals=3)
    motion.set_rigid(study, [pin])
    steps.set_choice(study, post, {"model": "elastic"})
    hold(study, [flat(post, 2, 0.0)])
    push = sim.add_item(
        study, "constraint", "prescribed_translation", [(pin, "")], {"x": 3.0, "y": 0.0, "z": 0.0}
    )
    steps.set_item_curve(push, [[0, 0], [1, 1], [2, 0]])
    done = solve(study)
    young = base.material(study, post)["youngs_mpa"]
    rows = done["moments"]
    if [r["label"] for r in rows][2:5] != ["Step 0.667", "Step 1", "Step 1.33"]:
        bad("the moments' names: %s" % [r["label"] for r in rows])
    force = 3.0 * young * (10.0 * 4.0**3 / 12.0) * 2.0 / 90.0**3
    check("Pin bends a post 2 mm: force, N", force, abs(rows[3]["reactions"][push.Label][0]), 3.0)
    if abs(rows[1]["reactions"][push.Label][0]) > 1e-3 * force:
        bad("the pin feels a force before it touches: %s" % rows[1]["reactions"])
    if abs(rows[-1]["reactions"][push.Label][0]) > 1e-3 * force or rows[-1]["von_mises"] > 0.1:
        bad("the pin went back and the post does not: %s" % rows[-1])


@case
def bent_onto(doc):
    """A beam that a force bends 30 mm down comes to rest on a block 8 mm under it: the two carry the
    force, and the beam does not pass through."""
    study, root, foot = beam_over_block(doc)
    last = solve(study)["moments"][-1]
    up = [last["reactions"][item.Label][2] for item in (root, foot)]
    check("Beam bent onto a block: both carry, N", 75.0, sum(up), 0.1)
    if not up[1] > 10.0:
        bad("the block carries %s N of the beam that lies on it" % up[1])
    res = sim.results(study, "t4")
    low = min(d.z for p, d in zip(res.points, res.displacements()) if abs(p.z - 20) < 1e-4 and 59 < p.x < 67)
    if low < -8.5:
        bad("the beam went %s mm down, into the block 8 mm under it" % -low)


def beam_over_block(doc):
    """(study, what holds the beam, what holds the block)"""
    beam = block(doc, "Beam", (100, 6, 2), (0, 0, 20))
    under = block(doc, "Block", (6, 6, 12), (60, 0, 0))
    study = study_of(doc, [beam, under], 6.0, friction=0.0, step_intervals=4)
    steps.set_choice(study, beam, {"model": "elastic"})
    root, foot = hold(study, [flat(beam, 0, 0.0)]), hold(study, [flat(under, 2, 0.0)])
    base.push(
        study, "force", [flat(beam, 0, 100.0)], magnitude=75.0, direction="vector", vector=[0, 0, -1]
    )
    return study, root, foot


@case
def stopped(doc):
    """The same beam, stopped by the person on the way: the moments solved by then are results like any."""
    study, root, _foot = beam_over_block(doc)
    job = sim.Job(study)
    if job.stop_early():
        bad("a job that has solved nothing says it keeps something")
    asked, end = False, time.time() + 600
    while job.poll() == "running" and time.time() < end:
        if not asked and job.stage == "solve" and job._side._sta()[0] > 0.3:
            asked = job.stop_early()
        time.sleep(0.05)
    done = job.summary if job.state == "done" else None
    if not asked or not done:
        return bad("stopped on the way: %s, %s, %s" % (asked, job.state, job.message))
    rows = [row for row in done["moments"] if row["seconds"] > 0]
    if not 0.3 < done["reached"] < 1.0 or not rows or rows[0]["seconds"] != 0.25:
        bad("stopped on the way: %s of the way, moments %s" % (done["reached"], [r["seconds"] for r in rows]))
    check("Stopped on the way: what the beam's root carries, N", 18.75, rows[0]["reactions"][root.Label][2], 0.1)
    said = " ".join(nl.sentences(KIND, done))
    if "You stopped" not in said:
        bad("nothing says that the person stopped it: %s" % said)
    if bool(done["missed"]) != ("Nothing touched" in said):
        bad("stopped before the two met (%s), and it says: %s" % (done["missed"], said))


@case
def leaves(doc):
    """Two leaves of a spring that lie on each other from the start and slide: each carries half
    (F L3 / 3 E I). Their ends and sides are flush: a node that slips back from an edge must not catch."""
    length, b, h, force = 100.0, 10.0, 2.0, 10.0
    parts = [block(doc, name, (length, b, h), (0, 0, z)) for name, z in (("Lower", 0), ("Upper", h))]
    study = study_of(doc, parts, 4.0, friction=0.0, step_intervals=2)
    for body in parts:
        steps.set_choice(study, body, {"model": "elastic"})
    hold(study, [flat(p, 0, 0.0) for p in parts])
    base.push(study, "force", [flat(parts[1], 2, 2 * h)], magnitude=force, direction="vector", vector=[0, 0, -1])
    solve(study)
    stiff = 2.0 * base.material(study, parts[0])["youngs_mpa"] * b * h**3 / 12.0
    down = -base.moved(study, "t2", (0, length))[2]
    check("Two leaves that slide: the tip goes down, mm", force * length**3 / (8.0 * stiff), down, 3.0)


@case
def moved_only(doc):
    """A rigid body nothing holds but Prescribed Translations, with a force and its weight on it."""
    part = block(doc, "Part", (10, 10, 10), (5, 5, 2))
    study = study_of(doc, [part], 10.0, step_intervals=1, gravity={"on": True})
    motion.set_rigid(study, [part])
    weight = base.material(study, part)["density"] * 1e-12 * 1000.0 * 9806.65
    sides = sim.add_item(
        study, "constraint", "prescribed_translation", [(part, "")], {"x": 0.0, "y": 0.0, "z": None}
    )
    lift = sim.add_item(
        study, "constraint", "prescribed_translation", [(part, "")], {"x": None, "y": None, "z": 1.0}
    )
    base.push(study, "force", [flat(part, 2, 12.0)], magnitude=100.0, direction="vector", vector=[0, 3, -4])
    last = solve(study)["moments"][-1]["reactions"]
    check("Rigid body with 100 N on it: sideways, N", -60.0, last[sides.Label][1], 0.1)
    check("Rigid body with 100 N on it: what lifts it, N", 80.0 + weight, last[lift.Label][2], 0.1)


@case
def turned(doc):
    """A rigid bar turned by a quarter about an axis at its end, and one held in part that slides."""
    bar = block(doc, "Bar", (40, 6, 6), (0, -3, -3))
    study = study_of(doc, [bar], 6.0, step_intervals=4)
    motion.set_rigid(study, [bar])
    hold(study, [flat(bar, 0, 0.0)])
    sim.add_item(
        study,
        "constraint",
        "prescribed_rotation",
        [(bar, "")],
        {"angle": 90.0, "axis": [0, 0, 1], "point": [0, 0, 0]},
    )
    done = solve(study)
    x, y, _z = base.moved(study, "t4", (0, 40.0))
    check("Bar turned by 90 degrees: its end in X, mm", -40.0, x, 0.1)
    check("Bar turned by 90 degrees: its end in Y, mm", 40.0, y, 0.1)
    if done["moments"][-1]["von_mises"] > 1e-3:
        bad("a rigid body has a stress: %s" % done["moments"][-1])


@case
def thrown(doc):
    """A lever on a pin, pushed by a force towards a wall it does not touch yet: there is no balance, and
    that is said soon. Moved by a distance it meets the wall."""
    shape = Part.makeBox(60, 10, 6, V(-10, -5, -3)).cut(Part.makeCylinder(3, 6, V(0, 0, -3)))
    lever = make_body(doc, shape, "Lever")
    materials.assign(lever, "steel")
    wall = block(doc, "Wall", (6, 6, 6), (40, 5.5, -3))
    study = study_of(doc, [lever, wall], 4.0, friction=0.0, step_intervals=2)
    motion.set_rigid(study, [wall])
    hold(study, [(wall, "Face1")])
    bore = (lever, base.one_face(lever, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
    hold(study, [bore], "pin", radial=True, axial=True, tangential=False)
    end = [flat(lever, 0, 50.0)]
    force = base.push(study, "force", end, magnitude=100.0, direction="vector", vector=[0, 1, 0])
    try:
        sim.solve(study, timeout=300)
        bad("a lever thrown by a force has a result")
    except sim.SimulationError as exc:
        if "flies off" not in str(exc):
            bad("a lever thrown by a force: %s" % exc)
    force.Suppressed = True
    hold(study, end, "prescribed_translation", x=None, y=0.8, z=None)
    last = solve(study)["moments"][-1]
    if not abs(last["reactions"]["Fixed 1"][1]) > 1.0:
        bad("the lever does not push on the wall: %s" % last["reactions"])


@case
def rigid_slider(doc):
    """A rigid block, free to sink, pressed on a soft floor by a force and dragged: friction again."""
    floor = block(doc, "Floor", (40, 20, 6), (0, 0, -6), "aluminium_6061")
    slider = block(doc, "Slider", (10, 10, 10), (5, 5, 0))
    study = study_of(doc, [floor, slider], 5.0, friction=0.2, step_intervals=4)
    motion.set_rigid(study, [slider])
    hold(study, [flat(floor, 2, -6.0)])
    drag = sim.add_item(
        study, "constraint", "prescribed_translation", [(slider, "")], {"x": 6.0, "y": 0.0, "z": None}
    )
    steps.set_item_curve(drag, [[0, 0], [1, 0], [2, 1]])
    base.push(
        study, "force", [flat(slider, 2, 10.0)], magnitude=2000.0, direction="vector", vector=[0, 0, -1]
    )
    last = solve(study)["moments"][-1]
    check("Rigid block dragged under 2000 N, friction 0.2, N", 400.0, abs(last["reactions"][drag.Label][0]))
    check("Rigid block: what the floor carries, N", 2000.0, abs(last["reactions"]["Fixed 1"][2]))


@case
def pressed(doc):
    """A column of two halves under 10 MPa: 10 MPa between them, shown on both; and it shortens by p L / E."""
    low = block(doc, "Low", (10, 10, 20), (0, 0, -20))
    top = block(doc, "Top", (10, 10, 20), (0, 0, 0), "aluminium_6061")
    study = study_of(doc, [low, top], 4.0, friction=0.0, step_intervals=1)
    hold(study, [flat(low, 2, -20.0)], "frictionless")
    sim.add_item(
        study, "constraint", "prescribed_translation", [flat(low, 2, -20.0)], {"x": 0.0, "y": 0.0, "z": None}
    )
    held = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(top, 2, 20.0)], {"x": 0.0, "y": 0.0, "z": -0.02}
    )
    last = solve(study)["moments"][-1]
    youngs = [base.material(study, b)["youngs_mpa"] for b in (low, top)]
    stress = 0.02 / (20.0 / youngs[0] + 20.0 / youngs[1])
    check("Two halves pressed 0.02 mm: force, N", 100.0 * stress, abs(last["reactions"][held.Label][2]), 3.0)
    felt = base.in_plane(study, "t1", "contact_pressure", (2, 0.0))
    check("Two halves: contact pressure on both, MPa", stress, sum(felt) / len(felt), 3.0)
    if min(felt) < 0.8 * stress:
        bad("a node between the two shows only %.1f of %.1f MPa" % (min(felt), stress))


# mm; over: so much too thick is the shaft; round: of the bore's two ends; size: of the elements
RING = {"d": 20.0, "outer": 40.0, "length": 20.0, "over": 0.1, "mu": 0.15, "round": 1.0, "size": 3.0}
# Another in everything, with a thin wall. Written down and pushed before it was solved for the first time (E
# 200 000 MPa; Lame): pressure 138.9 MPa, the ring's inside pulled round by 361 MPa, a push of 8.38 kN at the end
# (a little more, for the shaft is longer than the ring).
RING_TWO = {"d": 16.0, "outer": 24.0, "length": 12.0, "over": 0.04, "mu": 0.1, "round": 0.8, "size": 2.0}
# The third, never solved so far (the first misses two limits, calculix-contact.md). It decides, for the other two
# were changed after they had failed. Lame's numbers: pressure 111.1 MPa, pull round 288.9 MPa, a push of 31.4 kN at the end or a little more.
RING_THREE = {"d": 30.0, "outer": 45.0, "length": 25.0, "over": 0.06, "mu": 0.12, "round": 1.2, "size": 3.0}


def lame(shape, young):
    """(the pressure between ring and shaft, what pulls the ring's inside round) in MPa, of one material."""
    d, outer = shape["d"], shape["outer"]
    squeeze = shape["over"] / d * young * (outer**2 - d**2) / (2.0 * outer**2)
    return squeeze, squeeze * (outer**2 + d**2) / (outer**2 - d**2)


def ring_and_shaft(doc, shape, ahead, friction, **settings):
    """(study, hub, shaft): a quarter of a ring and of a shaft too thick for it. ahead: how far the shaft stands in
    from its place 1 mm in front of the ring."""
    d, outer, length, over = (shape[k] for k in ("d", "outer", "length", "over"))
    size = float(os.environ.get("QUASI_RING_MM", shape["size"]))
    r, r2 = d / 2.0, d / 2.0 + over / 2.0
    hub = Part.makeCylinder(outer / 2.0, length, V(0, 0, 0), V(0, 0, 1), 90)
    hub = hub.cut(Part.makeCylinder(r, length, V(0, 0, 0), V(0, 0, 1), 90)).Solids[0]
    rounded = float(os.environ.get("QUASI_RING_ROUND", shape["round"]))
    if rounded:  # (as real rings have it; a sharp one catches the shaft's nodes: calculix-contact.md)
        ends = [e for e in hub.Edges if near_edge(e, 0.0) or near_edge(e, length)]
        inner = [e for e in ends if abs(e.Length - math.pi * r / 2.0) < 1e-6]
        hub = hub.makeFillet(rounded, inner).Solids[0]
    hub = make_body(doc, hub, "Hub")
    # (from below; its tip, thinner than the hole, starts 1 mm in front of it)
    foot = -length - 11.0
    outline = [(0, foot), (r2, foot), (r2, -3), (r2 - 0.2, -1), (0, -1), (0, foot)]
    outline = [V(x, 0, z + ahead) for x, z in outline]
    shaft = Part.Face(Part.makePolygon(outline)).revolve(V(0, 0, 0), V(0, 0, 1), 90)
    shaft = make_body(doc, shaft.Solids[0] if shaft.Solids else shaft, "Shaft")
    study = study_of(doc, [hub, shaft], size, friction=friction, **settings)
    for body in (hub, shaft):
        materials.assign(body, "steel")
        steps.set_choice(study, body, {"model": "elastic"})
    return study, hub, shaft


def ring_at_rest(doc, shape, ahead, friction=0.0):
    """(the study, the push in N) of a shaft that is in the ring from the start, `ahead` mm from where it waits in
    front of it: what presses the two together times the friction coefficient is that push."""
    study, hub, shaft = ring_and_shaft(doc, shape, ahead, friction, step_intervals=1)
    side = hold(study, [flat(hub, 0, 0.0)], "frictionless")
    hold(study, [flat(hub, 1, 0.0)], "frictionless")
    hold(study, [flat(shaft, 0, 0.0)], "frictionless")
    hold(study, [flat(shaft, 1, 0.0)], "frictionless")
    hold(study, [flat(hub, 2, shape["length"])], x=False, y=False, z=True)
    ways = {"x": None, "y": None, "z": 0.0}
    sim.add_item(study, "constraint", "prescribed_translation", [flat(shaft, 2, ahead - shape["length"] - 11.0)], ways)
    last = solve(study)["moments"][-1]
    # (a quarter's push along X on its cut face is p r L; all round it is 2 pi of that)
    pressed = 2.0 * math.pi * abs(last["reactions"][side.Label][0])
    young = base.material(study, hub)["youngs_mpa"]
    inside = min(ahead - 3.0, shape["length"])
    alone = shape["mu"] * lame(shape, young)[0] * math.pi * shape["d"] * inside
    push = shape["mu"] * pressed
    print("  (%g mm in, at rest: a push of %.0f N; Lame on that length: %.0f)" % (inside, push, alone))
    return study, push


@on_demand
def ring(doc):
    pressed_in(doc, RING)


@on_demand
def ring_two(doc):
    pressed_in(doc, RING_TWO)


@on_demand
def ring_three(doc):
    pressed_in(doc, RING_THREE)


def pressed_in(doc, shape):
    """A shaft with a chamfer pushed into a ring too small for it. A quarter of both: half-way and at the end the
    push is that of a shaft at rest there; pressure and pull round are Lame's: p and p (D2 + d2) / (D2 - d2)."""
    d, length, mu = (shape[k] for k in ("d", "length", "mu"))
    travel = length + 4.0
    study, hub, shaft = ring_and_shaft(doc, shape, 0.0, mu, step_intervals=32)
    for body in (hub, shaft):
        hold(study, [flat(body, 0, 0.0)], "frictionless")
        hold(study, [flat(body, 1, 0.0)], "frictionless")
    hold(study, [flat(hub, 2, length)], x=False, y=False, z=True)
    ways = {"x": None, "y": None, "z": travel}
    push = sim.add_item(study, "constraint", "prescribed_translation", [flat(shaft, 2, -length - 11.0)], ways)
    refused = [text for level, text in bends.checks(study) if level == "error"]
    if len(refused) != 1 or "not solved reliably" not in refused[0]:
        bad("a shaft pressed into a ring, and the pre-check says %s" % refused)
    real, bends.pressed_in = bends.pressed_in, lambda study: []  # (solved here all the same)
    try:
        rows = solve(study, timeout=int(os.environ.get("QUASI_RING_S", "5400")))["moments"]
    finally:
        bends.pressed_in = real
    young = base.material(study, hub)["youngs_mpa"]
    whole = mu * lame(shape, young)[0] * math.pi * d * length
    pushes = [4.0 * abs(row["reactions"][push.Label][2]) for row in rows[1:]]
    for row, force in zip(rows[1:], pushes):
        inside = min(max(travel * row["seconds"] - 3.0, 0.0), length)
        line = whole * inside / length
        print("  (%.2f mm in: push %.0f N, the simple line %.0f)" % (inside, force, line), flush=True)
    # (it grows evenly: no moment stands out from its neighbours. Where the two first meet it starts at once, so
    # there it only may not fall back: 6 % too)
    for before, force, after in zip(pushes, pushes[1:], pushes[2:]):
        off = force / (after if before < whole / 100.0 else (before + after) / 2.0) - 1.0
        if force > whole / 5.0 and (off if before < whole / 100.0 else abs(off)) > 0.06:
            bad("a push that stands out: %.0f, %.0f, %.0f N" % (before, force, after))
    ways = [travel * row["seconds"] - 3.0 for row in rows[1:]]
    half = float(np.interp(length / 2.0, ways, pushes))
    for word, ahead, force in (("half-way in", 3.0 + length / 2.0, half), ("in", travel, pushes[-1])):
        there = ring_at_rest(doc, shape, ahead)[1]
        check("Shaft pushed %s, against one at rest there: the force, N" % word, there, force, 5.0)
    pressed_round(study, shape, len(rows) - 1)


def pressed_round(study, shape, moment):
    """The pressure between ring and shaft and what pulls the ring round, in the middle of its length (Lame)."""
    r, length = shape["d"] / 2.0, shape["length"]
    young = base.material(study, sim.study_bodies(study)[0])["youngs_mpa"]
    squeeze, pulled = lame(shape, young)
    last = sim.results(study, "t%d" % moment)
    felt, round_ = [], []
    values = {key: last.values(key) for key in ("contact_pressure", "sxx", "syy", "sxy")}
    for k, point in enumerate(last.points):
        if abs(math.hypot(point.x, point.y) - r) > 1e-3 or not length / 3.0 < point.z < 2.0 * length / 3.0:
            continue
        a = math.atan2(point.y, point.x)
        if not 0.2 < a < math.pi / 2.0 - 0.2:
            continue
        felt.append(values["contact_pressure"][k])
        x, y, xy = (values[key][k] for key in ("sxx", "syy", "sxy"))
        round_.append(x * math.sin(a) ** 2 + y * math.cos(a) ** 2 - 2.0 * xy * math.sin(a) * math.cos(a))
    check("Ring on a shaft: the pressure between them, MPa", squeeze, sum(felt) / len(felt), 5.0)
    check("Ring on a shaft: the ring's inside pulled round, MPa", pulled, sum(round_) / len(round_), 5.0)


@case
def ring_fits(doc):
    """A shaft drawn where it sits in a ring too small for it by 0.1 mm, not moved, without friction: Lame's
    pressure and hoop. (With friction it needs a second try with elements of 3 mm, and more than 15 minutes with 2 mm.
    Without it, 3 mm: the pressure 6.2 % too low.)"""
    study, _push = ring_at_rest(doc, dict(RING, round=0.0, size=2.0), 24.0)
    pressed_round(study, RING, 1)


class Snap:
    """A snap hook, its catch, and what the beam says of them. Sizes in mm, angles in degrees.

    The arm runs along X from its held root, thick in Z; its nose, `half` to both sides of `length`, stands
    `over` + 0.1 above it, and the stiff catch starts at `at`, 0.1 above the arm. Edges that touch are
    rounded by 0.3.

    simple(): P = 3 E I y / L3, W = P (mu + tan a) / (1 - mu tan a) (Bayer, BASF: snap fit guides).
    force(): the same beam where the force really acts. The part of it along the arm acts above the arm's
    axis: going in it lifts the arm, coming out it presses it down. And the arm tilts its nose as it bends:
    the front ramp gets steeper, the back one flatter."""

    AIR, ROUND = 0.1, 0.3

    def __init__(self, length, thick, wide, over, front, back, mu, at, deep, travel, half=0.3):
        self.length, self.thick, self.wide, self.over, self.mu = length, thick, wide, over, mu
        self.front, self.back, self.at, self.deep = math.radians(front), math.radians(back), at, deep
        self.travel, self.half = travel, half
        self.top = thick + over + self.AIR
        self.foot = length + half + (over + self.AIR) / math.tan(self.front)
        self.heel = length - half - (over + self.AIR) / math.tan(self.back)

    def nose(self):
        """Points of the nose's outline, its two upper edges rounded."""
        out = [np.linspace((self.heel, self.thick), (self.length - self.half, self.top), 4001)]
        out.append(np.linspace((self.length + self.half, self.top), (self.foot, self.thick), 4001))
        for x, side, angle in ((-self.half, -1, self.back), (self.half, 1, self.front)):
            cut = self.ROUND * math.tan(angle / 2.0)
            turn = np.linspace(0.0, angle, 1001)
            middle = self.length + x - side * cut
            round_ = np.column_stack(
                (middle + side * self.ROUND * np.sin(turn), self.top - self.ROUND * (1.0 - np.cos(turn)))
            )
            k = 0 if side < 0 else 1
            keep = (out[k][:, 0] - (self.length + x)) * side >= cut * math.cos(angle)
            out[k] = out[k][keep]
            out.append(round_)
        flat = [self.length + side * (self.half - self.ROUND * math.tan(a / 2.0)) for side, a in
                ((-1, self.back), (1, self.front))]
        out.append(np.linspace((flat[0], self.top), (flat[1], self.top), 2001))
        return np.concatenate(out)

    def gap(self, x, z):
        """(distance of points to the catch, below 0 inside; the way out of it at each)."""
        r, low = self.ROUND, self.thick + self.AIR
        near = np.clip(x, self.at + r, self.at + self.deep - r)
        dx, dz = x - near, np.minimum(z - (low + r), 0.0)
        far = np.maximum(np.hypot(dx, dz), 1e-12)
        return far - r, dx / far, dz / far

    def lift(self, way):
        """How far a nose that does not tilt is pushed down when the arm has gone `way`."""
        nose, low, high = self.nose(), 0.0, 2.0 * self.over
        for _ in range(50):
            y = (low + high) / 2.0
            low, high = (y, high) if self.gap(nose[:, 0] + way, nose[:, 1] - y)[0].min() < 0 else (low, y)
        return low

    def half_way(self, out):
        """How far the arm is in when its nose is half-way up the front ramp, or the back one."""
        low, high = (self.at + self.deep - self.heel, self.at + self.deep / 2.0 - self.length)
        if not out:
            low, high = (self.at - self.foot, high)
        for _ in range(50):
            way = (low + high) / 2.0
            low, high = (way, high) if self.lift(way) < self.over / 2.0 else (low, way)
        return way

    def under(self):
        """(least, most) way at which all of the nose's flat is under the catch's."""
        return (
            self.at + self.ROUND - self.length + self.half,
            self.at + self.deep - self.ROUND - self.length - self.half,
        )

    def simple(self, young, ramp=None):
        inertia = self.wide * self.thick**3 / 12.0
        stiff = 3.0 * young * inertia / self.length**3
        if ramp is None:
            return stiff * self.over
        t = math.tan(self.back if ramp == "out" else self.front)
        return stiff * self.over / 2.0 * (self.mu + t) / (1.0 - self.mu * t)

    def force(self, young, way, out):
        """(N along the arm against its movement, N across it, mm it is bent) at a way."""
        nose, bending = self.nose(), young * self.wide * self.thick**3 / 12.0
        low, high = 0.0, 2.0 * self.over
        for _ in range(60):
            y = (low + high) / 2.0
            k, nx, nz = len(nose) - 1000, 0.0, -1.0  # (a point of the flat, to begin with)
            for _again in range(60):
                arm, above = nose[k][0], nose[k][1] - self.thick / 2.0
                # the catch pushes along (nx, nz), friction at right angles to it against the movement
                turn = -1.0 if out else 1.0
                along, across = nx + turn * self.mu * nz, -(nz - turn * self.mu * nx)
                share = along / across
                push = y * bending / (arm**3 / 3.0 + share * above * arm**2 / 2.0)
                tilt = push * (arm**2 / 2.0 + share * above * arm) / bending
                x = nose[:, 0] + way + tilt * (nose[:, 1] - self.thick / 2.0)
                z = nose[:, 1] - y - tilt * (nose[:, 0] - arm)
                off, ways_x, ways_z = self.gap(x, z)
                before, k = k, int(off.argmin())
                if k == before or ways_z[k] > -0.1:  # (found, or deep inside the catch)
                    break
                nx, nz = float(ways_x[k]), float(ways_z[k])
            low, high = (y, high) if off[k] < 0 else (low, y)
        return (-push * share if not out else push * share), push, y


def snaps(doc, snap, key):
    """A hook pushed under its catch and past it, and pulled out again, statically: four forces.
    QUASI_HOOK_HALF=1: only half of it, cut along its middle, the cut held by Frictionless."""
    size = float(os.environ.get("QUASI_HOOK_MM", "0.5"))
    parts = 2.0 if os.environ.get("QUASI_HOOK_HALF") else 1.0  # so many of these make the hook
    low, mid = snap.thick, snap.length
    outline = [(0, 0), (snap.foot + 0.3, 0), (snap.foot + 0.3, low), (snap.foot, low)]
    outline += [(mid + snap.half, snap.top), (mid - snap.half, snap.top), (snap.heel, low), (0, low)]
    face = Part.Face(Part.makePolygon([V(x, 0, z) for x, z in outline + outline[:1]]))
    solid = face.extrude(V(0, snap.wide / parts, 0))

    def edges(shape, z):
        return [e for e in shape.Edges if near_edge(e, z) and abs(e.tangentAt(0).y) > 0.9]

    arm = make_body(doc, solid.makeFillet(snap.ROUND, edges(solid, snap.top)), "Hook")
    under = low + snap.AIR
    stop = Part.makeBox(snap.deep, snap.wide + 1.0, 1.0, V(snap.at, -0.5, under))
    catch = make_body(doc, stop.makeFillet(snap.ROUND, edges(stop, under)), "Catch")
    study = study_of(doc, [arm, catch], 0.8, friction=snap.mu, step_intervals=60)
    materials.assign(arm, key)
    materials.assign(catch, "steel")
    steps.set_choice(study, arm, {"model": "elastic"})
    motion.set_rigid(study, [catch])
    held = hold(study, [flat(catch, 2, under + 1.0)])
    if parts > 1.0:
        hold(study, [flat(arm, 1, 0.0)], "frictionless")
    nose = [
        (arm, "Face%d" % k)
        for k, f in enumerate(arm.Shape.Faces, 1)
        if f.BoundBox.ZMin > low - 1e-6 and f.BoundBox.ZLength > 1e-3 and bends.rounded(f) is None
    ]  # (its ramps; the rounded edges get their size from the product)
    sim.add_item(study, "mesh", "local", nose, {"size": size})
    moves = {"x": snap.travel, "y": 0.0, "z": 0.0}
    push = sim.add_item(study, "constraint", "prescribed_translation", [flat(arm, 0, 0.0)], moves)
    steps.set_item_curve(push, [[0, 0], [1, 1], [2, 0]])
    young = base.material(study, arm)["youngs_mpa"]
    want = predicted(snap, young)
    for name, (full, simple) in want.items():
        print("  (%s: %.4f N, by the bare formula %.4f N)" % (name, full, simple), flush=True)
    done = solve(study, timeout=int(os.environ.get("QUASI_HOOK_S", "5400")))
    rows = []
    for row in done["moments"][1:]:
        t, force = row["seconds"], row["reactions"].get(held.Label) or [0.0] * 3
        rows.append((snap.travel * min(t, 2.0 - t), t > 1.0 + 1e-9, parts * abs(force[0]), parts * abs(force[2])))
        print("  (%.3f mm %s: along %.4f, across %.4f N)" % (rows[-1][0], "in out".split()[t > 1.0], *rows[-1][2:]))
    first, last = snap.under()
    for out, word in ((False, "in"), (True, "out")):
        own = sorted(r for r in rows if r[1] == out)
        ramp, flat_ = "ramp " + word, "under the catch " + word
        way = snap.half_way(out)
        if not own or own[0][0] > way or own[-1][0] < last:
            bad("hook, %s: the solve did not come that far" % word)
            continue
        found = float(np.interp(way, [r[0] for r in own], [r[2] for r in own]))
        check("Hook %s, half-way: along, N" % ramp, want[ramp][0], found, 15.0)
        down = [r[3] for r in own if first <= r[0] <= last]
        check("Hook %s: across, mean, N" % flat_, want[flat_][0], sum(down) / len(down), 10.0)
        if max(abs(f / want[flat_][0] - 1.0) for f in down) > 0.15:
            bad("hook %s: %.4f to %.4f N for %.4f" % (flat_, min(down), max(down), want[flat_][0]))
    if max(rows[-1][2:]) > 1e-3:
        bad("the hook is out and the catch still feels it: %s" % (rows[-1],))


def predicted(snap, young):
    """{what: (N by the beam as it really stands, N by the bare formula)}."""
    out = {}
    for back, word in ((False, "in"), (True, "out")):
        out["ramp " + word] = (snap.force(young, snap.half_way(back), back)[0], snap.simple(young, word))
        middle = sum(snap.under()) / 2.0
        out["under the catch " + word] = (snap.force(young, middle, back)[1], snap.simple(young))
    return out


# (length, thick, wide, over, front, back, mu, at, deep, travel)
# Another in everything. Its forces were written down and pushed before it was solved for the first time
# (polypropylene, E 1470): ramp in 0.0252 N, under the catch 0.0776 N, ramp out 0.0515 N, under the catch
# going back 0.0755 N.
HOOK_TWO = Snap(30.0, 1.6, 1.5, 0.9, 25.0, 50.0, 0.15, 33.1, 2.5, 7.4)


@on_demand
def hook(doc):
    over = float(os.environ.get("QUASI_HOOK_OVER", "0.667"))
    snaps(doc, Snap(20.0, 2.0, 1.0, over, 30.0, 45.0, 0.3, 22.3, 2.0, 6.0), "abs")


@on_demand
def hook_two(doc):
    snaps(doc, HOOK_TWO, "polypropylene")


@case
def went_in(doc):
    """A block pushed through a gap of 1 mm and on into another one, with the contact taken out of the solver's
    input behind Fission 180's back: the moments with one inside the other are no results."""
    parts = [block(doc, "Anvil", (10, 10, 10), (0, 0, 0)), block(doc, "Ram", (10, 6, 6), (-11, 2, 2))]
    study = study_of(doc, parts, 4.0, step_intervals=10)
    hold(study, [flat(parts[0], 0, 10.0)])
    ways = {"x": 6.0, "y": 0.0, "z": 0.0}
    sim.add_item(study, "constraint", "prescribed_translation", [flat(parts[1], 0, -11.0)], ways)
    real = motion.motion.contact_cards
    motion.motion.contact_cards = lambda *_a, **_k: []
    try:
        done = solve(study, stops=True)
    finally:
        motion.motion.contact_cards = real
    if not done or not done["went_in"] or not 0.15 < done["reached"] < 0.55:
        bad("a block inside another is shown as a result: %s" % (done and (done["reached"], done["went_in"]),))
    said = " ".join(nl.sentences(KIND, done or {}))
    if "inside" not in said:
        bad("nothing says why the results stop: %s" % said)


@case
def press_fits_refused(doc):
    """A round part moved along its axis into a hole too small for it is refused; one that fits, one that only
    turns or stays, a flat press fit and a pin pushed from the side are not. Nothing is solved."""

    def said(diameter, moves, back=False, slant=False):
        ring = Part.makeCylinder(10, 10, V(0, 0, 0)).cut(Part.makeCylinder(5, 10, V(0, 0, 0)))
        pin = Part.makeCylinder(diameter / 2.0, 12, V(0, 0, 0 if back else -13))
        parts = [ring, pin]
        if slant:
            for shape in parts:
                shape.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)
        parts = [make_body(doc, shape, name) for shape, name in zip(parts, ("Ring", "Pin"))]
        study = study_of(doc, parts, 3.0)
        sim.add_item(study, "constraint", "prescribed_translation", [(parts[1], "")], dict(zip("xyz", moves)))
        return [text for level, text in bends.checks(study) if level == "error"]

    for name, want, row in (
        ("0.05 mm too thick, pushed in", 1, (10.05, (0, 0, 14))),
        ("the same along X", 1, (10.05, (14, 0, 0), False, True)),
        ("too thick, but it stops in front of the hole", 0, (10.05, (0, 0, 0.5))),
        ("0.001 mm too thick, as an imported part can be", 1, (10.001, (0, 0, 14))),
        ("it fits exactly", 0, (10.0, (0, 0, 14))),
        ("it has room", 0, (9.98, (0, 0, 14))),
        ("too thick, in its place", 0, (10.05, (0, 0, 0), True)),
        ("too thick, pushed out", 1, (10.05, (0, 0, -14), True)),
        ("too thick, moved past the ring", 0, (10.05, (30, 0, 0))),
    ):
        found = said(*row)
        too = " is %s mm thicker" % core.fmt(row[0] - 10.0)
        if len(found) != want or (found and too not in found[0]):
            bad("a pin in a ring, %s: %s" % (name, found))


@case
def rounded_edges(doc):
    """Which faces get small elements because another part runs over them: rounded edges, round ones and
    corners too, that it can reach. Nothing is solved."""
    solid = Part.makeBox(10, 10, 4)
    top = [e for e in solid.Edges if near_edge(e, 4.0) or abs(e.tangentAt(0).z) > 0.9]
    block_ = make_body(doc, solid.makeFillet(0.6, top), "Block")
    post = Part.makeCylinder(3, 6, V(20, 5, 0))
    rim = [e for e in post.Edges if near_edge(e, 6.0) and e.Length > 10]
    post = make_body(doc, post.makeFillet(0.6, rim), "Post")
    slider = block(doc, "Slider", (30, 4, 4), (-32, 3, 3.5))
    study = study_of(doc, [block_, post, slider], 2.0)
    push = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(slider, 0, -32.0)], {"x": 4.0, "y": 0.0, "z": 0.0}
    )

    def found():
        out = {}
        for body, face, size, many in bends.plan(study):
            if abs(size - 0.2) > 1e-9:
                bad("a rounded edge of 0.6 gets %s mm" % size)
            out.setdefault((body.Label, face.Surface.TypeId[10:]), []).append(many)
        return out

    near = found()
    if {name for name, _kind in near} != {"Block"} or ("Block", "Sphere") not in near:
        bad("rounded edges the slider can reach: %s" % near)
    if ("Block", "Cylinder") in near and len(near["Block", "Cylinder"]) > 5:
        bad("edges it cannot reach are taken too: %s" % near)
    options = {"x": 25.0, "y": 0.0, "z": 0.0}
    sim.update_item(push, opts=options)
    if ("Post", "Toroid") not in found():
        bad("the round rim of a post is no rounded edge: %s" % found())
    own = sim.add_item(study, "mesh", "local", [(block_, "")], {"size": 0.5})
    if "Block" in {name for name, _kind in found()}:
        bad("a Local Mesh Control does not count")
    said = [text for _level, text in bends.checks(study)]
    if "takes roughly" in said[-1] or "can take hours" in said[-1]:  # (the post's rim is still there)
        said.pop()
    if len(said) != 1 or own.Label not in said[0] or "0.5 mm" not in said[0]:
        bad("a control too coarse for a rounded edge, and the pre-check says %s" % said)
    own.Suppressed = True
    most, contact_core.MOST_BENDS = contact_core.MOST_BENDS, 10.0
    try:
        said = [text for _level, text in bends.checks(study)]
        if len(said) != 2 or "Local Mesh Control" not in said[0] or "0.2 mm" not in said[0]:
            bad("too many small elements, and the pre-check says %s" % said)
    finally:
        contact_core.MOST_BENDS = most


@case
def edge_on(doc):
    """A rigid square bar on its edge pressed into a plate with elements far wider than the edge: it does
    not sink in between the nodes, and by symmetry nothing pushes it sideways."""
    plate = block(doc, "Plate", (18, 12, 6), (-9, -6, -6))
    shape = Part.makeBox(6, 12, 6, V(0, -6, 0))
    shape.rotate(V(0, 0, 0), V(0, 1, 0), -45)
    shape.translate(V(0, 0, 0.02 - shape.BoundBox.ZMin))
    tool = make_body(doc, shape, "Tool")
    materials.assign(tool, "steel")
    study = study_of(doc, [plate, tool], 3.0, friction=0.0, step_intervals=1)
    motion.set_rigid(study, [tool])
    hold(study, [flat(plate, 2, -6.0)])
    down = sim.add_item(
        study, "constraint", "prescribed_translation", [(tool, "")], {"x": 0.0, "y": 0.0, "z": -0.07}
    )
    x, y, z = solve(study)["moments"][-1]["reactions"][down.Label]
    if abs(z) < 5000.0:
        bad("the edge sinks in: only %.0f N" % abs(z))
    if max(abs(x), abs(y)) > 0.06 * abs(z):
        bad("the edge is pushed sideways: %.0f and %.0f N of %.0f" % (x, y, z))


@case
def glued(doc):
    """Two halves of a beam glued in the Contact Manager bend as one beam: F = 3 E I d / L3."""
    parts = [block(doc, "Root", (50, 10, 5), (0, -5, 0)), block(doc, "Tip", (50, 10, 5), (50, -5, 0))]
    study = study_of(doc, parts, 5.0, step_intervals=2)
    for body in parts:
        steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, parts[0], parts[1], "bonded")
    hold(study, [flat(parts[0], 0, 0.0)])
    down = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(parts[1], 0, 100.0)], {"x": None, "z": -1.0}
    )
    last = solve(study)["moments"][-1]
    young = base.material(study, parts[0])["youngs_mpa"]
    force = 3.0 * young * (10.0 * 5.0**3 / 12.0) / 100.0**3  # (moved in Z only, the end may tilt)
    check("Glued halves bent by 1 mm: force, N", force, abs(last["reactions"][down.Label][2]), 3.0)


@case
def used(doc):
    """What a person does with it: undo, contacts switched off, wrong inputs, save and open again."""
    doc.UndoMode = 1
    plate = block(doc, "Plate", (12, 12, 3), (0, 0, 0))
    tool = block(doc, "Tool", (4, 4, 4), (4, 4, 3.5))
    study = study_of(doc, [plate, tool], 4.0, step_intervals=2)
    hold(study, [flat(plate, 2, 0.0)])

    def said(text):
        return any(text in t for level, t in sim.precheck(study) if level == "error")

    if not said("Nothing holds Tool") or not said("Nothing moves"):
        bad("a loose body is not told: %s" % sim.precheck(study))
    with transactions.undo_step(doc, "Rigid Bodies"):
        motion.set_rigid(study, [tool])
    doc.undo()
    if motion.rigid_names(study):
        bad("undo kept the rigid body")
    doc.redo()
    if motion.rigid_names(study) != [tool.Name]:
        bad("redo lost the rigid body")
    motion.set_rigid(study, [plate, tool])
    way = sim.add_item(study, "constraint", "prescribed_translation", [(tool, "")], {"z": -1.0})
    if not any("both rigid" in t for _level, t in sim.precheck(study)):
        bad("two rigid bodies pass through each other and nobody says so: %s" % sim.precheck(study))
    doc.removeObject(way.Name)
    motion.set_rigid(study, [tool])
    turn = sim.add_item(study, "constraint", "prescribed_rotation", [(plate, "")], {"angle": 5.0})
    if not said("turns rigid bodies only"):
        bad("a soft body can be turned: %s" % sim.precheck(study))
    doc.removeObject(turn.Name)
    for kind, category in (("displacement", "constraint"), ("linear_velocity", "load")):
        try:
            sim.add_item(study, category, kind, [flat(plate, 2, 3.0)])
            bad("%s was taken" % kind)
        except sim.SimulationError as exc:
            print("  (said: %s)" % exc)
    press = sim.add_item(
        study, "constraint", "prescribed_translation", [(tool, "")], {"x": 0.0, "y": 0.0, "z": -0.51}
    )
    old = sim.signature(study)
    done = solve(study)
    force = abs(done["moments"][-1]["reactions"][press.Label][2])
    if not force > 100.0 or done["moments"][-1]["von_mises"] < 10.0:
        bad("the tool does not press: %s" % done["moments"][-1])
    if sim.signature(study) != old:
        bad("solving changed the study")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_quasi_"), "quasi.FCStd")
    doc.saveAs(path)
    name = study.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = doc.getObject(name)
    if motion.rigid_names(study) != [tool_name(doc)] or sim.out_of_date(study):
        bad("opened again: %s, out of date %s" % (motion.rigid_names(study), sim.out_of_date(study)))
    if len(sim.results(study, "t2").values("von_mises")) != done["mesh"]["nodes"]:
        bad("opened again: the results are gone")
    bodies = sim.study_bodies(study)
    sim.set_contact(study, bodies[0], bodies[1], "no_contact")
    if not sim.out_of_date(study):
        bad("contacts off: the results still count")
    if not any("pass through" in t for _level, t in sim.precheck(study)):
        bad("contacts off is not told")
    last = solve(study)["moments"][-1]
    if last["von_mises"] > 1e-3:
        bad("contacts off: the plate feels %s MPa" % last["von_mises"])
    shutil.rmtree(os.path.dirname(path))


def tool_name(doc):
    return next(o.Name for o in doc.Objects if o.Label == "Tool")


@case
def misses(doc):
    """A pusher that stops 1 mm before the post: the first words say so, not that nothing yields."""
    from Fission180Tests.headless.sim_event_check import says_nothing_met

    post = block(doc, "Post", (4, 10, 20), (0, -5, 0))
    pusher = block(doc, "Pusher", (4, 10, 4), (-6, -5, 14))
    study = study_of(doc, [post, pusher], 5.0, step_intervals=2)
    motion.set_rigid(study, [pusher])
    hold(study, [flat(post, 2, 0.0)], "fixed")
    sim.add_item(study, "constraint", "prescribed_translation", [(pusher, "")], {"x": 1.0, "y": 0.0, "z": 0.0})
    solve(study)
    says_nothing_met(study, "Nothing touched")


def main():
    only = os.environ.get("QUASI_ONLY", "")
    cases = CASES + [f for f in OPEN if f.__name__ in only.split()]
    base.run(cases, "quasi", KIND, only)
