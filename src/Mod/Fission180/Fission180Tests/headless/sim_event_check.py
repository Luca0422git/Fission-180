# SPDX-License-Identifier: LGPL-2.1-or-later
"""Event Simulation against formulas a hand can follow: a body thrown up, a bar that flies against a
wall, a load that is there at once, a mass that falls on a beam, a block that slides to rest, a ball that
bounces, a drop that leaves a dent; the energies all the while. Then what a person does with it. The
formulas and where they come from: docs/fission180/dev/research/fusion-event.md, part 7. Real FreeCAD, no
window; run by unit/test_sim_event_freecad.py.

Prints the same rows as sim_nonlinear_check; "event done <n>" at the end. EVENT_ONLY="throw" runs only
those."""

import math
import os
import shutil
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies
from fission180 import simulation as sim
from fission180 import simulation_event as dropping
from fission180 import simulation_event_core as event
from fission180 import simulation_motion as motion
from fission180 import simulation_motion_core as motion_core
from fission180 import simulation_nonlinear as steps
from Fission180Tests.headless import sim_nonlinear_check as base
from Fission180Tests.headless.sim_nonlinear_check import V, check, flat, hold, make_body, near, push, solve
from Fission180Tests.headless.sim_nonlinear_check import materials, one_face
from Fission180Tests.headless.sim_event_solver_check import lets_go
from Fission180Tests.headless.sim_published_check import stuff

KIND = "event"
CASES = []
G = 9806.65  # mm/s2


def case(function):
    CASES.append(function)
    return function


bad = base.bad


def block(doc, name, size, at, key="steel"):
    body = make_body(doc, Part.makeBox(size[0], size[1], size[2], V(*at)), name)
    materials.assign(body, key)
    return body


def study_of(doc, bodies, size, **settings):
    study = sim.create_study(doc, KIND, study_bodies=bodies)
    sim.set_settings(study, dict(settings, mesh={"size_mm": size, "thin_walls": False}))
    return study


def thrown(study, body, vector):
    return sim.add_item(study, "load", "linear_velocity", [(body, "")], {"vector": list(vector)})


def at_moment(study, number):
    """The results at moment `number` (0: the start). A name the study does not know would show another
    moment, and a check against 0 would pass on it: so it is looked for first."""
    known = sim._solved_sets(study, bodies.load_meta(study, sim.RESULT_PROP))
    if "t%d" % number not in known:
        raise AssertionError("no moment t%d in %s" % (number, known))
    return sim.results(study, "t%d" % number)


def middle(study, moment, body):
    """The mean movement of a body at moment number `moment`, over its volume."""
    res = at_moment(study, moment)
    share, total = shares(res, body), [0.0, 0.0, 0.0]
    for w, d in zip(share, res.displacements()):
        for k in range(3):
            total[k] += w * d[k]
    return [t / sum(share) for t in total]


def shares(res, body):
    """What part of a body's volume each node stands for (10-node tetrahedra: V/5 at the middles of the
    edges, -V/20 at the corners)."""
    nodes, box = res.mesh.Nodes, body.Shape.BoundBox
    box.enlarge(1e-6)
    at = {n: k for k, n in enumerate(res.node_ids)}
    out = [0.0] * len(at)
    for volume in res.mesh.Volumes:
        row = res.mesh.getElementNodes(volume)
        a, b, c, d = (nodes[n] for n in row[:4])
        if not all(box.isInside(p) for p in (a, b, c, d)):
            continue
        size = abs((b - a).cross(c - a).dot(d - a)) / 6.0
        for k, n in enumerate(row):
            out[at[n]] += -size / 20.0 if k < 4 else size / 5.0
    if not near(sum(out), body.Shape.Volume, 0.03 * body.Shape.Volume):
        raise AssertionError("the mesh of %s has %s mm3" % (body.Label, sum(out)))
    return out


@case
def throw(doc):
    """A body thrown up with 980.7 mm/s: 49.03 mm high after 0.1 s, back after 0.2 s (v t - g t2/2)."""
    body = block(doc, "Block", (20, 20, 20), (0, 0, 0))
    study = study_of(doc, [body], 20.0, event_duration=0.2, event_intervals=20)
    thrown(study, body, (0, 0, 980.665))
    sim.set_settings(study, {"gravity": {"on": True}})
    done = solve(study)
    rows = done["moments"]
    half = rows[10]
    check("Thrown up: time of the top, s", 0.1, half["seconds"])
    check("Thrown up: height, mm", 980.665**2 / 2 / G, middle(study, 10, body)[2], 0.1)
    check("Thrown up: speed at the start, mm/s", 980.665, rows[0]["velocity"], 0.1)
    check("Thrown up: speed at the end, mm/s", 980.665, rows[20]["velocity"], 0.1)
    check("Thrown up: height at the end, mm", 0.0, middle(study, 20, body)[2], 0.1, whole=49.03)
    check("Thrown up: acceleration, mm/s2", G, max(at_moment(study, 10).values("acceleration")), 0.1)
    check("Thrown up: energy lost, %", 0.0, 100 * done["energy"]["drift"], 0.5, whole=100)


@case
def wall(doc):
    """A steel bar flies at a wall with 5 m/s: pressure rho c v, contact for 2 L / c, off again with the
    same speed (no Poisson's ratio: one dimension)."""
    e, rho, length, speed = 210000.0, 7850.0, 100.0, 5000.0
    c = math.sqrt(e / (rho * 1e-12))
    there = 2 * length / c
    bar = block(doc, "Bar", (10, 10, length), (0, 0, 0), stuff(e / 1000.0, 0.0, rho / 1000.0))
    floor = block(doc, "Wall", (20, 20, 5), (-5, -5, -5))
    study = study_of(doc, [bar, floor], 5.0, event_duration=1.5 * there, event_intervals=30, friction=0.0)
    steps.set_choice(study, bar, {"model": "elastic"})
    motion.set_rigid(study, [floor])
    stop = hold(study, [flat(floor, 2, floor.Shape.BoundBox.ZMin)])
    thrown(study, bar, (0, 0, -speed))
    done = solve(study)
    force = done["forces"][stop.Label]
    area, full = 100.0, rho * 1e-12 * c * speed
    level = [abs(f[3]) / area for f in force if 0.2 * there < f[0] < 0.8 * there]
    check("Bar at a wall: pressure rho c v, MPa", full, sum(level) / len(level), 2)
    # (what the person sees there too: the stress in the middle of the face that hits; it swings from moment to
    # moment, so the mean of the same time)
    seen = []
    for k, moment in enumerate(done["moments"]):
        if 0.2 * there < moment["seconds"] < 0.8 * there:
            res = at_moment(study, k)
            own = [i for i, w in enumerate(shares(res, bar)) if w > 0]
            node = min(own, key=lambda i: (res.points[i] - V(5, 5, 0)).Length)
            seen.append((moment["seconds"], -res.values("szz")[node]))
    print("  (in the middle of the face, MPa: %s)" % " ".join("%.0f" % v for _t, v in seen))
    # (over the time: the moments lie closer together where the hit begins)
    mean = sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(seen, seen[1:])) / (seen[-1][0] - seen[0][0])
    check("Bar at a wall: stress in the middle of its face, MPa", full, mean, 5)
    push = sum((b[0] - a[0]) * (abs(a[3]) + abs(b[3])) / 2 for a, b in zip([[0] * 4] + force, force))
    mass = rho * 1e-12 * area * length
    check("Bar at a wall: push over time, N s", 2 * mass * speed, push, 2)
    # (it touches the wall from the start)
    off = lets_go([(f[0], abs(f[3])) for f in force], 0.5 * full * area)
    check("Bar at a wall: contact time 2 L / c, us", there * 1e6, off * 1e6, 4)
    late = (len(done["moments"]) - 3, len(done["moments"]) - 1)
    ways = [middle(study, k, bar)[2] for k in late]
    times = [done["moments"][k]["seconds"] for k in late]
    check("Bar at a wall: rebound, mm/s", speed, (ways[1] - ways[0]) / (times[1] - times[0]), 3)
    check("Bar at a wall: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)


@case
def dropped(doc):
    """Drop Test: a bar dropped upright. It comes with sqrt(2 g h) and presses with rho c v on the floor for
    2 L / c; what the floor pushes in all that time is twice the bar's mass x speed."""
    e, rho, length, height = 210000.0, 7850.0, 100.0, 1000.0
    bar = block(doc, "Bar", (10, 10, length), (0, 0, 0), stuff(e / 1000.0, 0.0, rho / 1000.0))
    c, speed = math.sqrt(e / (rho * 1e-12)), math.sqrt(2 * G * height)
    there = 2 * length / c
    study = study_of(doc, [], 5.0, event_duration=1.5 * there, event_intervals=30, friction=0.0)
    steps.set_choice(study, bar, {"model": "elastic"})
    dropping.drop_test(study, height)
    done = solve(study)
    check("Bar dropped from 1 m: speed, mm/s", speed, done["moments"][0]["velocity"], 0.1)
    force = done["forces"][done["peak"]["label"]]
    first = next(f[0] for f in force if abs(f[3]) > 0.0)
    level = [abs(f[3]) for f in force if first + 0.2 * there < f[0] < first + 0.8 * there]
    full = rho * 1e-12 * c * speed * 100.0
    check("Bar dropped from 1 m: force rho c v A, N", full, sum(level) / len(level), 3)
    push = sum((b[0] - a[0]) * abs(a[3] + b[3]) / 2 for a, b in zip([[0] * 4] + force, force))
    check("Bar dropped from 1 m: push, N s", 2 * rho * 1e-12 * 100.0 * length * speed, push, 3)
    check("Bar dropped from 1 m: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)


@case
def lands_flat(doc):
    """A round bar dropped upright lands on its flat end: the force of a square bar, and no word about too few
    elements across a round spot (its rim is on the round face too)."""
    e, rho, length, radius, height = 210000.0, 7850.0, 50.0, 6.0, 1000.0
    bar = make_body(doc, Part.makeCylinder(radius, length), "Round bar")
    materials.assign(bar, stuff(e / 1000.0, 0.0, rho / 1000.0))
    c, speed = math.sqrt(e / (rho * 1e-12)), math.sqrt(2 * G * height)
    there = 2 * length / c
    study = study_of(doc, [], 3.0, event_duration=1.5 * there, event_intervals=20, friction=0.0)
    steps.set_choice(study, bar, {"model": "elastic"})
    dropping.drop_test(study, height)
    done = solve(study)
    whole = 2 * rho * 1e-12 * math.pi * radius**2 * length * speed
    force = done["forces"][done["peak"]["label"]]
    got = sum((b[0] - a[0]) * abs(a[3] + b[3]) / 2 for a, b in zip([[0] * 4] + force, force))
    check("Round bar lands flat: push, N s", whole, got, 5)
    if done["spot"] is not None:
        bad("a flat end is taken for a round one: %s" % done["spot"])
    if any("across" in text and "round" in text for text in event.sentences(done)):
        bad("said of a flat end: %s" % event.sentences(done))


@case
def spun(doc):
    """A block thrown while it turns, once soft and once rigid: it turns by speed x time about its
    middle, which flies straight on."""
    for name, rigid in (("soft", False), ("rigid", True)):
        body = block(doc, "Block" + name.title(), (20, 10, 10), (0, 0, 0))
        study = study_of(doc, [body], 20.0, event_duration=0.01, event_intervals=5)
        if rigid:
            motion.set_rigid(study, [body])
        thrown(study, body, (1000.0, 0, 0))
        sim.add_item(study, "load", "angular_velocity", [(body, "")], {"velocity": 100.0, "axis": [0, 0, 1]})
        solve(study)
        res = at_moment(study, 5)
        start, after = res.points, [p + V(*d) for p, d in zip(res.points, res.displacements())]
        a = min(range(len(start)), key=lambda i: (start[i] - V(0, 0, 0)).Length)
        b = min(range(len(start)), key=lambda i: (start[i] - V(20, 0, 0)).Length)
        way = after[b] - after[a]
        check("Block thrown and turned, %s: angle, rad" % name, 1.0, math.atan2(way.y, way.x), 0.5)
        check("Block thrown and turned, %s: way, mm" % name, 10.0, middle(study, 5, body)[0], 0.5)


@case
def sudden(doc):
    """A load that is there at once stretches a bar twice as far as one that comes slowly, and it is back
    after 4 L / c (a wave there and back, twice)."""
    e, rho, length, force = 210000.0, 7850.0, 100.0, 10000.0
    bar = block(doc, "Bar", (length, 10, 10), (0, 0, 0), stuff(e / 1000.0, 0.0, rho / 1000.0))
    there = 2 * length / math.sqrt(e / (rho * 1e-12))
    study = study_of(doc, [bar], 6.0, event_duration=2 * there, event_intervals=20)
    steps.set_choice(study, bar, {"model": "elastic"})
    stop = hold(study, [flat(bar, 0, 0.0)])
    end = flat(bar, 0, length)
    push(study, "force", [end], magnitude=force, direction="vector", vector=[1, 0, 0])
    done = solve(study)
    slow = force * length / (e * 100.0)
    check("Load at once: stretch at 2 L / c, mm", 2 * slow, base.moved(study, "t10", (0, length))[0], 3)
    back = base.moved(study, "t20", (0, length))[0]
    check("Load at once: stretch at 4 L / c, mm", 0.0, back, 5, whole=2 * slow)
    held = done["forces"][stop.Label]
    mean = sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip([[0] * 4] + held, held)) / (2 * there)
    check("Load at once: mean force on the hold, N", force, abs(mean), 2)
    check("Load at once: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)


@case
def thin(doc):
    """A sheet of 20 x 20 x 1 mm dropped flat from 100 mm. Sound is through it and back in 0.4 us: rho c v
    on its whole face for that long, and the push of all of the hit is twice its mass x speed."""
    e, rho, thick, height = 210000.0, 7850.0, 1.0, 100.0
    sheet = block(doc, "Sheet", (20, 20, thick), (0, 0, 0), stuff(e / 1000.0, 0.0, rho / 1000.0))
    c, speed = math.sqrt(e / (rho * 1e-12)), math.sqrt(2 * G * height)
    there = 2 * thick / c
    # (the event is 50 times as long as the hit: moments written evenly would miss it)
    study = study_of(doc, [], 2.0, event_duration=50 * there, event_intervals=10, friction=0.0)
    steps.set_choice(study, sheet, {"model": "elastic"})
    dropping.drop_test(study, height)
    done = solve(study)
    force = done["forces"][done["peak"]["label"]]
    full = rho * 1e-12 * c * speed * 400.0
    print("  (force rho c v A %.6g N, highest %.6g N, touching %s)" % (full, done["peak"]["force"], done["hits"]))
    push = sum((b[0] - a[0]) * abs(a[3] + b[3]) / 2 for a, b in zip([[0] * 4] + force, force))
    # (2 m v is of a sheet that does not ring after the hit. This one keeps a tenth of its energy in it, more
    # than a bar on the same contact spring would (2 %): the few nodes under one element of thickness press
    # unevenly. With elements of 0.5 mm the push is 4.5 % short instead of 8.5 %.)
    check("Sheet dropped flat: push, N s", 2 * rho * 1e-12 * 400.0 * thick * speed, push, 10)
    check("Sheet dropped flat: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)
    if done["hardly"] or not max(m["von_mises"] for m in done["moments"]) > 0.8 * full / 400.0:
        bad("the hit is not among the moments: %s, %s" % (done["hardly"], [m["label"] for m in done["moments"]]))


@case
def crushed(doc):
    """The bar at the wall again, 1.5 times as fast as it can take without yielding. The wave stops at the
    yield strength; the bar leaves with 2 v_y - v, v_y = yield / (rho c), and the rest of its energy stays
    in the dent (waves in a bar that yields without hardening)."""
    e, rho, length, strength = 210000.0, 7850.0, 100.0, 250.0
    bar = block(doc, "Bar", (10, 10, length), (0, 0, 0), stuff(e / 1000.0, 0.0, rho / 1000.0))
    floor = block(doc, "Wall", (20, 20, 5), (-5, -5, -5))
    c = math.sqrt(e / (rho * 1e-12))
    there, limit = 2 * length / c, strength / (rho * 1e-12 * c)
    speed = 1.5 * limit
    study = study_of(doc, [bar, floor], 5.0, event_duration=1.5 * there, event_intervals=30, friction=0.0)
    steps.set_choice(study, bar, {"model": "plastic", "numbers": {"yield": strength, "tangent": 100.0}})
    motion.set_rigid(study, [floor])
    stop = hold(study, [flat(floor, 2, floor.Shape.BoundBox.ZMin)])
    thrown(study, bar, (0, 0, -speed))
    done = solve(study)
    level = [abs(f[3]) / 100.0 for f in done["forces"][stop.Label] if 0.2 * there < f[0] < 0.8 * there]
    check("Bar that yields: pressure on the wall, MPa", strength, sum(level) / len(level), 3)
    late = (len(done["moments"]) - 3, len(done["moments"]) - 1)
    ways = [middle(study, k, bar)[2] for k in late]
    times = [done["moments"][k]["seconds"] for k in late]
    left = (ways[1] - ways[0]) / (times[1] - times[0])
    check("Bar that yields: rebound, mm/s", 2 * limit - speed, left, 5, whole=speed)
    check("Bar that yields: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)
    if not max(at_moment(study, late[1]).values("plastic_strain")) > 1e-4:
        bad("the bar did not yield")


@case
def on_a_beam(doc):
    """1 kg falls from 100 mm on the end of a beam that gives 100 N/mm: m g h + m g d = k d2 / 2 for a beam
    without mass (4.53 mm). This one has some: 33/140 of it counts at the end of a cantilever (Rayleigh), and
    a weight that stays on it shares its speed with that much more: m / (m + 33/140 of the beam) of the energy
    is left. Poisson's ratio 0: the formula's beam is free to get narrower where it is held, this wide one is
    not, and would be stiffer than the formula says."""
    length, b, k, mass = 100.0, 20.0, 100.0, 1e-3
    h = (4 * k * length**3 / (210000.0 * b)) ** (1 / 3.0)
    beam = block(doc, "Beam", (length + 1, b, h), (0, -b / 2, -h), stuff(210.0, 0.0, 7.85))
    # (narrow: one that is wide tips on its inner edge and presses nearer to the hold)
    weight = block(
        doc, "Weight", (2, b, 30), (length - 1, -b / 2, 0), stuff(210.0, 0.3, mass / (2 * b * 30) * 1e9)
    )
    study = study_of(doc, [beam, weight], 12.0, event_duration=6e-3, event_intervals=24, friction=0.0)
    steps.set_choice(study, beam, {"model": "elastic"})
    motion.set_rigid(study, [weight])
    hold(study, [flat(beam, 0, 0.0)])
    thrown(study, weight, (0, 0, -motion_core.drop(100.0)))
    sim.set_settings(study, {"gravity": {"on": True}})
    done = solve(study)
    down = max(-base.at_point(study, "t%d" % i, "dz", (length, 0, 0)) for i in range(10, len(done["moments"])))
    share = 1.0 / (1.0 + 33.0 / 140.0 * 7850e-12 * length * b * h / mass)
    full, plain = ((mass * G + math.sqrt((mass * G) ** 2 + 2 * k * mass * G * 100.0 * s)) / k for s in (share, 1))
    check("1 kg from 100 mm on a beam: way down, mm", full, down, 3)
    print("  (a beam without mass: %.4g mm, off %.2f %%)" % (plain, 100 * (down / plain - 1)))
    print("  (energy %.2f %%)" % (100 * done["energy"]["drift"]))


@case
def slides(doc):
    """A block sliding on a floor stops after v2 / (2 mu g) (gravity four thousand times stronger, so
    that it is a matter of half a millisecond)."""
    if _slides(doc, 0.3, 3.0, 3.0).get("rough"):
        bad("a friction of 0.3 is told to be too rough")


@case
def rough_slides(doc):
    """The same with a friction of 0.6: up to about 3 % on the way and 4 % on the force, and it says so."""
    done = _slides(doc, 0.6, 3.0, 4.0)
    said = event.rough_sentence(done.get("rough"))
    print("  (said: %s)" % said)
    if done["way"] == event.EXPLICIT and "friction of 0.6" not in said:
        bad("nothing is said of the friction: %s" % done.get("rough"))
    study = next(o for o in doc.Objects if sim.is_study(o))
    for mu, told in ((0.6, False), (0.8, True)):
        sim.set_settings(study, {"friction": mu})
        if any("friction can come out too weak" in t for _level, t in sim.precheck(study)) != told:
            bad("before the solve, at a friction of %s: %s" % (mu, sim.precheck(study)))


def _slides(doc, mu, way_within, drag_within):
    g, speed = 4000 * G, 5000.0
    slider = block(doc, "Slider", (10, 10, 10), (0, 0, 0))
    floor = block(doc, "Floor", (30, 20, 4), (-5, -5, -4))
    end = speed / mu / g
    study = study_of(doc, [slider, floor], 10.0, event_duration=1.2 * end, event_intervals=12, friction=mu)
    motion.set_rigid(study, [floor])
    stop = hold(study, [flat(floor, 2, floor.Shape.BoundBox.ZMin)])
    thrown(study, slider, (speed, 0, 0))
    sim.set_settings(study, {"gravity": {"on": True, "g": g}})
    done = solve(study)
    name = "Block sliding to rest, friction %s: " % mu
    check(name + "way, mm", speed**2 / (2 * mu * g), middle(study, len(done["moments"]) - 1, slider)[0], way_within)
    force = [f for f in done["forces"][stop.Label] if f[0] < 0.9 * end]
    pushes = [sum((b[0] - a[0]) * abs(a[k] + b[k]) / 2 for a, b in zip(force, force[1:])) for k in (1, 3)]
    check(name + "drag / weight", mu, pushes[0] / pushes[1], drag_within)
    print("  (energy %.2f %%)" % (100 * done["energy"]["drift"]))
    return done


@case
def flush(doc):
    """Two equal blocks lying on each other, their edges flush, without friction: the upper one slides off
    with the speed it was given. (Contact over the whole skin can catch at such an edge.)"""
    low = block(doc, "Low", (10, 10, 5), (0, 0, -5))
    high = block(doc, "High", (10, 10, 5), (0, 0, 0))
    study = study_of(doc, [high, low], 12.0, event_duration=1e-4, event_intervals=10, friction=0.0)
    hold(study, [flat(low, 2, -5.0)])
    thrown(study, high, (10000.0, 0, 0))
    done = solve(study)
    check("Flush blocks: way of the upper one, mm", 1.0, middle(study, len(done["moments"]) - 1, high)[0], 2)
    check("Flush blocks: way across, mm", 0.0, middle(study, len(done["moments"]) - 1, high)[1], 1, whole=1.0)
    check("Flush blocks: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)


def _quarter_ball(r, turn):
    """A quarter of a ball that stands on the origin, with a face of its own round the lowest point."""

    def at(angle):
        return V(r * math.sin(angle), 0, r - r * math.cos(angle))

    low = Part.Arc(at(0), at(turn / 2), at(turn)).toShape()
    rest = Part.Arc(at(turn), at((turn + math.pi) / 2), at(math.pi)).toShape()
    axis = Part.makeLine(at(math.pi), at(0))
    return Part.makeSolid(Part.Face(Part.Wire([low, rest, axis])).revolve(V(0, 0, 0), V(0, 0, 1), 90))


@case
def ball(doc):
    """A soft ball bounces off a rigid floor (Hertz): the largest force, how long it touches, and it
    leaves as fast as it came. A quarter of it."""
    e, nu, rho, r, speed = 1000.0, 0.3, 1200.0, 10.0, 3000.0
    body = make_body(doc, _quarter_ball(r, math.radians(15)), "Ball")
    materials.assign(body, stuff(e / 1000.0, nu, rho / 1000.0))
    floor = block(doc, "Floor", (12, 12, 3), (-1, -1, -3))
    mass, stiff = rho * 1e-12 * 4 / 3 * math.pi * r**3, e / (1 - nu**2)
    deep = (15 * mass * speed**2 / (16 * stiff * math.sqrt(r))) ** 0.4
    most, there = 4 / 3 * stiff * math.sqrt(r) * deep**1.5, 2.9432 * deep / speed
    study = study_of(doc, [body, floor], 3.0, event_duration=1.4 * there, event_intervals=28, friction=0.0)
    steps.set_choice(study, body, {"model": "elastic"})
    # (where they touch, on a circle of 1.3 mm at the most, the elements have to be much smaller than that)
    cap = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomSphere" and f.BoundBox.ZMax < r / 2)
    fine = float(os.environ.get("EVENT_BALL_MM", 0.5))
    sim.add_item(study, "mesh", "local", [(body, cap)], {"size": fine})
    motion.set_rigid(study, [floor])
    stop = hold(study, [flat(floor, 2, floor.Shape.BoundBox.ZMin)])
    hold(study, [flat(body, 0, 0.0)], x=True, y=False, z=False)
    hold(study, [flat(body, 1, 0.0)], x=False, y=True, z=False)
    thrown(study, body, (0, 0, -speed))
    done = solve(study)
    print("  (elements across the spot: %s)" % done["spot"])
    if (done["spot"] is None or done["spot"]["across"] < event.ACROSS) == (fine <= 0.5):
        bad("Ball on a floor: %s across the spot" % done["spot"])
    check("Ball on a floor (Hertz): largest force, N", most, 4 * done["peak"]["force"], 3)
    if done["peak"]["label"] != stop.Label:
        bad("the largest force is not on the floor: %s" % done["peak"])
    on = [f[0] for f in done["forces"][stop.Label] if abs(f[3]) > 0.01 * most / 4]
    check("Ball on a floor (Hertz): time it touches, us", there * 1e6, (on[-1] - on[0]) * 1e6, 5)
    late = (len(done["moments"]) - 3, len(done["moments"]) - 1)
    ways = [middle(study, k, body)[2] for k in late]
    times = [done["moments"][k]["seconds"] for k in late]
    check("Ball on a floor: it leaves with, mm/s", speed, (ways[1] - ways[0]) / (times[1] - times[0]), 2)


SIDES_OF_10 = (((0, 1, 2), (4, 5, 6)), ((0, 1, 3), (4, 8, 7)), ((1, 2, 3), (5, 9, 8)), ((2, 0, 3), (6, 7, 9)))


def _friction_work(kept):
    """(mJ, misfit of the areas): friction force x slip, added up over every node that presses and every step
    written. Each side of the contact carries a part of the force. kept: {"nodes", "volumes", "contact",
    "speeds": [(time, ids, values)], "force": [(time, N)]}."""
    import numpy as np
    from scipy.interpolate import griddata

    nodes, speeds = kept["nodes"], {t: (ids, v) for t, ids, v in kept["speeds"]}
    times = np.array([t for t, _i, _v in kept["contact"]])
    press = [{n: v for n, v in zip(ids, values) if v[3] > 0} for _t, ids, values in kept["contact"]]
    heights = sorted({round(nodes[n][2], 5) for row in press for n in row})
    if len(heights) != 2:
        raise ValueError("the contact is not one flat pair: %s" % heights)
    behind = {}  # middle node -> the area behind it (the solver gives a face's force to those)
    faces = [[v[k] for k in a + b] for v in kept["volumes"] for a, b in SIDES_OF_10]
    faces = {tuple(sorted(face)): face for face in faces}
    for face in faces.values():
        x = np.array([nodes[n] for n in face], float)
        if any(np.all(np.abs(x[:, 2] - h) < 1e-5) for h in heights):
            (a, b), (c, d) = (x[1] - x[0])[:2], (x[2] - x[0])[:2]
            for n in face[3:]:
                behind[n] = behind.get(n, 0.0) + abs(a * d - b * c) / 6.0
    side = {n: heights.index(round(nodes[n][2], 5)) for row in press for n in row}
    carried = np.array(
        [
            [sum(v[3] * behind.get(n, 0.0) for n, v in row.items() if side[n] == s) for s in (0, 1)]
            for row in press
        ]
    )
    given = np.interp(times, *zip(*kept["force"]))
    weights = np.linalg.lstsq(carried, given, rcond=None)[0]
    misfit = float(np.linalg.norm(carried @ weights - given) / np.linalg.norm(given))
    upper = sorted(n for n, s in side.items() if s == 1)
    where, work, steps_ = np.array([nodes[n][:2] for n in upper]), 0.0, np.gradient(times)
    for t, step, row in zip(times, steps_, press):
        if not row:
            continue
        ids, values = speeds[t]
        at = {n: k for k, n in enumerate(ids)}
        moves = np.array([values[at[n]][:2] for n in upper])
        for s in (0, 1):
            own = [n for n in row if side[n] == s and n in behind]
            if not own:
                continue
            # (the lower part is the floor, which stands still: what slides past its nodes is the part above)
            places = np.array([nodes[n][:2] for n in own])
            slip = np.stack([np.nan_to_num(griddata(where, moves[:, k], places)) for k in (0, 1)], 1)
            shear = np.array([row[n][4:6] * behind[n] * weights[s] for n in own])
            # (the floor feels the opposite force; its normal points the other way too, which turns the second
            # direction of its shear round once more)
            work += step * float((shear * slip * ((-1, 1) if s == 0 else (1, 1))).sum())
    return abs(work), misfit


@case
def rubs(doc):
    """The cube of used() with the usual friction: the solver's energies miss some of it. What is missing must
    be the work of friction (force x slip at the nodes, added up here), and nothing else."""
    block(doc, "Part", (10, 10, 10), (0, 0, 30), "aluminium_6061")
    study = study_of(doc, [], 6.0, event_duration=1.2e-5, event_intervals=4)
    dropping.drop_test(study, 2000.0)
    kept, finer, read = {}, event.finer, dropping.Event._read

    def look(self):
        import glob

        path = max(glob.glob(os.path.join(self.job.work, "*.frd")), key=os.path.getmtime)
        for key, name in (("contact", "CONTACT"), ("speeds", "VELO")):
            times = []
            rows = dropping.sio.read_fields(path, (name,), None, times)
            kept[key] = [(t, ids, values) for (_n, _s, ids, values), t in zip(rows, times)]
        kept["nodes"], kept["volumes"] = dict(self.job._plain.nodes), list(self.job._plain.volumes.values())
        read(self)
        force = max(self.pin_forces.values(), key=lambda rows: max(abs(f[2]) for _t, f in rows))
        kept["force"] = [(t, abs(f[2])) for t, f in force]

    event.finer, dropping.Event._read = (lambda *_a: 100), look  # (every step is written)
    try:
        done = solve(study)
    finally:
        event.finer, dropping.Event._read = finer, read
    end = done["energy"]["rows"][-1]
    missing = end["start"] + end["work"] - end["kinetic"] - end["internal"] - end["contact"]
    work, misfit = _friction_work(kept)
    print("  (the solver tells %.3f mJ of friction; areas fit to %.1f %%)" % (end["friction"], 100 * misfit))
    if misfit > 0.05:
        bad("the areas behind the nodes do not fit: %.3f" % misfit)
    check("Cube with friction: missing energy = friction's work, mJ", work, missing, 15)
    said = event.energy_sentence(done["energy"]["drift"], done["energy"]["at"], done["energy"]["rubs"])
    if "only a part of the heat of friction" not in said:
        bad("friction's missing heat is not told: %s" % said)


@case
def used(doc):
    """What a person does with it: Drop Test and undo, wrong inputs, save and open again."""
    doc.UndoMode = 1
    block(doc, "Part", (10, 10, 10), (0, 0, 30), "aluminium_6061")
    # (friction 0: only then the energies tell what the arithmetic loses; rubs() has it with friction)
    study = study_of(doc, [], 6.0, event_duration=2e-5, event_intervals=4, friction=0.0)

    def said(text):
        return any(text in t for _level, t in sim.precheck(study))

    if not said(event.NOTHING_HAPPENS):
        bad("nothing happens is not told: %s" % sim.precheck(study))
    for height in (0.0, -5.0, float("nan"), 1e9, "high"):
        try:
            dropping.drop_test(study, height)
            bad("a drop from %s was taken" % height)
        except sim.SimulationError as exc:
            print("  (said: %s)" % exc)
    count = len(doc.Objects)
    dropping.drop_test(study, 1000.0)
    if [b.Label for b in sim.study_bodies(study)] != ["Part", "Floor"]:
        bad("Drop Test: the bodies are %s" % [b.Label for b in sim.study_bodies(study)])
    doc.undo()
    if len(doc.Objects) != count or motion.rigid_names(study) or dropping.drop_of(study):
        bad("Drop Test is not one undo step")
    doc.redo()
    dropping.drop_test(study, 2000.0)  # (again, higher: it replaces the first)
    items = {sim.item_data(i)["kind"]: i for i in sim.items(study)}
    if len(sim.items(study)) != 2 or len(sim.study_bodies(study)) != 2:
        bad("Drop Test twice: %s" % [i.Label for i in sim.items(study)])
    speed = math.sqrt(2 * G * 2000.0)
    given = sim.item_data(items["linear_velocity"])["options"]["vector"]
    check("Drop Test from 2 m: speed, mm/s", speed, -given[2], 0.01)
    floor = next(b for b in sim.study_bodies(study) if b.Label == "Floor")
    top = floor.Shape.BoundBox.ZMax
    if not 0 < 30.0 - top < 0.1 * speed * 2e-5:
        bad("the floor is %s under the part" % (30.0 - top))
    done = solve(study)
    print("  (energy %+.2f %%)" % (100 * done["energy"]["drift"]))
    if not done["energy"]["rows"] or abs(done["energy"]["drift"]) > 0.05:
        bad("the energies: %s" % done["energy"]["drift"])
    if not done["peak"] or not done["peak"]["force"] > 100.0:
        bad("nothing hits the floor: %s" % done["peak"])
    # (another solve, cancelled while the solver runs: the results of the one before stay)
    told, began, job = set(), time.time(), sim.Job(study)
    while job.poll() == "running" and time.time() - began < 300:
        time.sleep(0.02)
        if job.message.startswith("Following the event"):
            told.add(job.message)
            if "in all" in job.message:
                break
    folder = job.work
    job.cancel()
    job.wait(30)
    print("  (said: %s)" % sorted(told))
    if job.state != "cancelled" or not any("in all" in text for text in told):
        bad("cancelled: %s, %s, said %s" % (job.state, job.message, told))
    if sim.out_of_date(study) or sim.summary(study).get("peak") != done["peak"]:
        bad("cancelled: the results of the solve before are gone")
    if folder and os.path.isdir(folder):
        bad("cancelled: its folder is left behind")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_event_"), "event.FCStd")
    doc.saveAs(path)
    name = study.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = doc.getObject(name)
    if sim.out_of_date(study):
        bad("opened again: the results are out of date")
    for key in ("velocity", "acceleration", "von_mises"):
        if len(sim.results(study, "t2").values(key)) != done["mesh"]["nodes"]:
            bad("opened again: %s is gone" % key)
    if (sim.summary(study) or {}).get("peak") != done["peak"]:
        bad("opened again: the largest force is gone")
    shutil.rmtree(os.path.dirname(path))


@case
def misses(doc):
    """Falls that hit nothing are refused before the solve, and one that was solved all the same says so
    first (it read "Nothing yields" in blue)."""
    part = block(doc, "Part", (20, 20, 20), (0, 0, 500))
    table = block(doc, "Table", (100, 100, 10), (-40, -40, -10))
    aside = block(doc, "Aside", (100, 100, 10), (200, 0, -10))

    def study_with(floor, vector=None):
        study = study_of(doc, [part, floor], 20.0, event_duration=2e-5, event_intervals=4)
        motion.set_rigid(study, [floor])
        hold(study, [(floor, "Face5")], "fixed")
        if vector:
            thrown(study, part, vector)
        return study

    def told(study, level, text):
        rows = sim.precheck(study)
        if not any(lv == level and text in t for lv, t in rows):
            bad(ascii("%s was not told: %s" % (text, rows)))
        print("  (said: %s)" % ascii([t for lv, t in rows if text in t]))

    def refused(work, text):
        count = len(doc.Objects)
        try:
            work()
            bad("taken: %s" % text)
        except sim.SimulationError as exc:
            print("  (said: %s)" % ascii(str(exc)))
            if text not in str(exc):
                bad(ascii("%s does not say %s" % (exc, text)))
        if len(doc.Objects) != count:
            bad("%s left something behind" % text)

    late = study_with(table, (0, 0, -4429))
    told(late, "error", "only after 0.1")
    told(study_with(table, (0, 0, 4429)), "error", "never comes to")
    told(study_with(aside, (0, 0, -4429)), "error", "never comes to")
    turning = study_with(aside, (0, 0, -4429))
    sim.add_item(turning, "load", "angular_velocity", [(part, "")], {"axis": [0, 0, 1], "velocity": 10.0})
    told(turning, "warning", "never comes to")
    for floor, text in ((table, "only after"), (aside, "never comes to")):
        study = study_of(doc, [part, floor], 20.0)
        refused(lambda study=study, floor=floor: dropping.drop_test(study, 1000.0, floor), text)
        if dropping.drop_of(study) or sim.items(study):
            bad("a refused Drop Test left its items")
    soon = study_of(doc, [part, table], 20.0, event_duration=0.2)
    dropping.drop_test(soon, 1000.0, table)
    if any("comes to" in t for _lv, t in sim.precheck(soon)):
        bad(ascii("a fall that lands is refused: %s" % sim.precheck(soon)))
    long_ = study_of(doc, [part, table], 20.0, event_duration=1.0)
    hold(long_, [(table, "Face5")], "fixed")
    thrown(long_, part, (0, 0, -0.001))
    sim.set_settings(long_, {"gravity": {"on": True, "direction": [0, 0, -1]}})
    told(long_, "warning", "is on its way for 0.319 s before it hits Table")
    for floor in (None, table):
        near = study_of(doc, [part] + ([floor] if floor else []), 20.0)
        if floor:
            part.Placement.Base.z -= 499.99
            doc.recompute()
        dropping.drop_test(near, 1000.0, floor)
        if any("on its way" in t for _lv, t in sim.precheck(near)):
            bad("a Drop Test is told that it flies too long")
    part.Placement.Base.z += 499.99
    doc.recompute()
    study = study_with(table, (0, 0, -4429))
    refused(lambda: thrown(study, part, (0, 0, -2e6)), "2000 m/s")
    spun_ = study_with(table, (0, 0, -4429))
    turn = sim.add_item(spun_, "load", "angular_velocity", [(part, "")], {"axis": [0, 0, 1], "velocity": 1e5})
    told(spun_, "error", "The outermost point of Part goes at 1410 m/s")
    sim.delete_item(turn)
    sim.add_item(spun_, "load", "angular_velocity", [(part, "")], {"axis": [0, 0, 1], "velocity": 5e4})
    if any("outermost" in t for _lv, t in sim.precheck(spun_)):
        bad("a turn below the limit is refused")
    for seconds in (0, -1, 1e-9, 11.0, 1e9, float("nan"), "x"):
        refused(lambda seconds=seconds: sim.set_settings(study, {"event_duration": seconds}), "goes from 1")
    if sim.settings(study)["event_duration"] != 2e-5:
        bad("a refused duration changed the old one")
    # (the check before the solve may not know every case: what the solve itself says)
    look, dropping.no_hit = dropping.no_hit, lambda *_a: ("", "")
    try:
        solve(late)
    finally:
        dropping.no_hit = look
    says_nothing_met(late, "Nothing was hit")


@case
def starts(doc):
    """What the pre-check says of parts that are inside each other at the start (they were solved for minutes
    and lost), of parts that only touch (never refused) and of rubber."""
    table = block(doc, "Table", (60, 60, 10), (-20, -20, -10))
    ball = make_body(doc, Part.makeSphere(10.0, V(0, 0, 10.0)), "Ball")
    pin = make_body(doc, Part.makeCylinder(5.0, 20.0, V(100, 0, 0)), "Pin")
    ring = make_body(doc, Part.makeCylinder(9.0, 20.0, V(100, 0, 0)).cut(Part.makeCylinder(5.0, 20.0, V(100, 0, 0))), "Ring")
    thick = make_body(doc, Part.makeCylinder(5.04, 20.0, V(100, 0, 0)), "Thick")
    for body in (ball, pin, ring, thick):
        materials.assign(body, "steel")
    rows = [("flush", block(doc, "Flush", (20, 20, 20), (0, 0, 0)), table, False)]
    rows += [("a ball on the floor", ball, table, False), ("a pin in its hole", pin, ring, False)]
    rows += [("a press fit of 0.04 mm", thick, ring, False)]
    rows += [("2 mm in", block(doc, "Deep", (20, 20, 20), (0, 0, -2)), table, True)]
    rows += [("0.3 mm in", block(doc, "Slight", (20, 20, 20), (0, 0, -0.3)), table, True)]
    for name, one, other, wrong in rows:
        study = study_of(doc, [one, other], 10.0)
        thrown(study, one, (0, 0, -1000))
        said = [lv for lv, t in sim.precheck(study) if "inside each other" in t]
        if said != (["error"] if wrong else []):
            bad(ascii("%s: %s" % (name, sim.precheck(study))))
        if name == "flush" and any("hours" in t for _lv, t in sim.precheck(study)):
            bad("steel is taken for rubber")
    for key in ("rubber", "rubber_soft", "silicone"):
        study = study_of(doc, [block(doc, key, (20, 20, 20), (0, 0, 0), key), table], 10.0)
        thrown(study, sim.study_bodies(study)[0], (0, 0, -1000))
        if not any(lv == "warning" and "can take hours" in t for lv, t in sim.precheck(study)):
            bad(ascii("%s: %s" % (key, sim.precheck(study))))


@case
def misses_alone(doc):
    """A body that flies with nothing to hit does not read as one that holds either."""
    study = study_of(doc, [block(doc, "Part", (20, 20, 20), (0, 0, 0))], 20.0, event_duration=2e-5, event_intervals=4)
    thrown(study, sim.study_bodies(study)[0], (0, 0, 1000))
    solve(study)
    says_nothing_met(study, "Nothing was hit")


def says_nothing_met(study, text):
    from fission180 import simulation_results as results

    state, head, _more = results.verdict(study)
    few = results.short_verdict(study, None, None)
    print("  (said: %s | %s)" % (head, few))
    if state != "meets" or text not in head or few[0] != "meets" or "yield" in few[1]:
        bad("%s: %s, %s, %s" % (text, state, head, few))
    done, rows = sim.summary(study), results.body_rows(study)
    if results.min_safety(study) is not None or any(r["safety_min"] is not None for r in rows):
        bad("%s, and a safety factor all the same: %s" % (text, rows))
    told_ = str(results.report_data(study))
    if "Bonded" in told_ or "Separation, unless" not in told_:
        bad("%s: the report calls the contacts bonded" % text)
    if any(r.get("safety") is not None for r in done["moments"]):
        bad("%s, and a safety factor at a moment" % text)


def main():
    base.run(CASES, "event", KIND, os.environ.get("EVENT_ONLY", ""))
