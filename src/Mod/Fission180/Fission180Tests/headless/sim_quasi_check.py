# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation against formulas a hand can follow: a block pushed along a floor
(friction), a snap hook, a ring pressed on a shaft. The formulas and where they come from:
docs/fission180/dev/research/fusion-event.md, part 7. Real FreeCAD, no window; run by
unit/test_sim_studies_freecad.py.

Prints the same rows as sim_nonlinear_check; "quasi done <n>" at the end. QUASI_ONLY="friction" runs only
those."""

import os

import Part

from fission180 import simulation as sim
from fission180 import simulation_motion as motion
from fission180 import simulation_nonlinear as steps
from Fission180Tests.headless import sim_nonlinear_check as base
from Fission180Tests.headless.sim_nonlinear_check import V, check, flat, hold, make_body, solve
from Fission180Tests.headless.sim_nonlinear_check import materials

KIND = "quasi_static"
CASES = []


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


def main():
    base.run(CASES, "quasi", KIND, os.environ.get("QUASI_ONLY", ""))
