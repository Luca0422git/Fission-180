# SPDX-License-Identifier: LGPL-2.1-or-later
"""Event Simulation against formulas a hand can follow: a body thrown up, a bar that flies against a
wall, a load that is there at once, a mass that falls on a beam, a block that slides to rest, a ball that
bounces, a drop that leaves a dent; the energies all the while. Then what a person does with it. The
formulas and where they come from: docs/fission180/dev/research/fusion-event.md, part 7. Real FreeCAD, no
window; run by unit/test_sim_studies_freecad.py.

Prints the same rows as sim_nonlinear_check; "event done <n>" at the end. EVENT_ONLY="throw" runs only
those."""

import math
import os

import Part

from fission180 import simulation as sim
from fission180 import simulation_motion as motion
from fission180 import simulation_nonlinear as steps
from Fission180Tests.headless import sim_nonlinear_check as base
from Fission180Tests.headless.sim_nonlinear_check import V, check, flat, hold, make_body, solve
from Fission180Tests.headless.sim_nonlinear_check import materials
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
    sim.set_settings(study, dict(settings, mesh={"size_mm": size}))
    return study


def thrown(study, body, vector):
    return sim.add_item(study, "load", "linear_velocity", [(body, "")], {"vector": list(vector)})


def middle(study, moment, key="displacement"):
    """The mean of a vector result over a body's volume (the shares of its nodes)."""
    res = sim.results(study, moment)
    share, total = shares(res), [0.0, 0.0, 0.0]
    for w, d in zip(share, res.displacements()):
        for k in range(3):
            total[k] += w * d[k]
    return [t / sum(share) for t in total]


def shares(res):
    """What part of the volume each node stands for (10-node tetrahedra: V/5 at the middles of the
    edges, -V/20 at the corners)."""
    nodes = res.mesh.Nodes
    at = {n: k for k, n in enumerate(res.node_ids)}
    out = [0.0] * len(at)
    for volume in res.mesh.Volumes:
        row = res.mesh.getElementNodes(volume)
        a, b, c, d = (nodes[n] for n in row[:4])
        size = abs((b - a).cross(c - a).dot(d - a)) / 6.0
        for k, n in enumerate(row):
            out[at[n]] += -size / 20.0 if k < 4 else size / 5.0
    return out


@case
def throw(doc):
    """A body thrown up with 980.7 mm/s: 49.03 mm high after 0.1 s, back after 0.2 s (v t - g t2/2)."""
    body = block(doc, "Block", (20, 20, 20), (0, 0, 0))
    study = study_of(doc, [body], 10.0, event_duration=0.2, event_intervals=20)
    thrown(study, body, (0, 0, 980.665))
    sim.set_settings(study, {"gravity": {"on": True}})
    done = solve(study)
    rows = done["moments"]
    half = rows[10]
    check("Thrown up: time of the top, s", 0.1, half["seconds"])
    check("Thrown up: height, mm", 980.665**2 / 2 / G, middle(study, 10)[2], 0.1)
    check("Thrown up: speed at the start, mm/s", 980.665, rows[0]["velocity"], 0.1)
    check("Thrown up: speed at the end, mm/s", 980.665, rows[20]["velocity"], 0.1)
    check("Thrown up: height at the end, mm", 0.0, middle(study, 20)[2], 0.1, whole=49.03)
    check("Thrown up: acceleration, mm/s2", G, max(sim.results(study, 10).values("acceleration")), 0.1)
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
    motion.set_rigid(study, [floor])
    stop = hold(study, [(floor, "")])
    thrown(study, bar, (0, 0, -speed))
    done = solve(study)
    force = done["forces"][stop.Label]
    area, full = 100.0, rho * 1e-12 * c * speed
    level = [abs(f[3]) / area for f in force if 0.2 * there < f[0] < 0.8 * there]
    check("Bar at a wall: pressure rho c v, MPa", full, sum(level) / len(level), 2)
    push = sum((b[0] - a[0]) * (abs(a[3]) + abs(b[3])) / 2 for a, b in zip([[0] * 4] + force, force))
    mass = rho * 1e-12 * area * length
    check("Bar at a wall: push over time, N s", 2 * mass * speed, push, 2)
    on = [f[0] for f in force if abs(f[3]) / area > 0.5 * full]
    check("Bar at a wall: contact time 2 L / c, us", there * 1e6, (on[-1] - on[0]) * 1e6, 5)
    ways = [middle(study, k)[2] for k in (28, 30)]
    times = [done["moments"][k]["seconds"] for k in (28, 30)]
    check("Bar at a wall: rebound, mm/s", speed, (ways[1] - ways[0]) / (times[1] - times[0]), 3)
    check("Bar at a wall: energy lost, %", 0.0, 100 * done["energy"]["drift"], 3, whole=100)


def main():
    base.run(CASES, "event", KIND, os.environ.get("EVENT_ONLY", ""))
