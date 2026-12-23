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


def main():
    base.run(CASES, "quasi", KIND, os.environ.get("QUASI_ONLY", ""))
