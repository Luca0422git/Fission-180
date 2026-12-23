# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes static_study_v1.FCStd, a design with a solved Static Stress study saved before the other
study types existed (2026-12-23). Run in FreeCAD without a window, with Fission 180's code of a
commit before that change (it was made at af5c5e7971):

    freecadcmd -c "from Fission180Tests.fixtures import make_old_static_study as m; m.main()"

Run with today's code it writes the new format instead, so the file in the repository is the one
made then. The design: a steel bar of 100 x 10 x 10 mm, fixed at x = 0, 100 N down at x = 100, gravity
on, solved with a coarse mesh: the tip drops about 0.2 mm (F L^3 / 3 E I)."""

import os

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))


def main(out=HERE):
    from Fission180Tests.headless.sim_benchmarks import make_body, near, one_face
    from fission180 import material, simulation

    doc = App.newDocument("OldStudy")
    body = make_body(doc, Part.makeBox(100, 10, 10), "Bar")
    material.assign(body, "steel")
    held = one_face(body, lambda f: near(f.CenterOfMass.x, 0.0))
    free = one_face(body, lambda f: near(f.CenterOfMass.x, 100.0))
    study = simulation.create_study(doc, study_bodies=[body])
    simulation.set_settings(study, {"mesh": {"size_pct": 20.0}})
    simulation.add_item(study, "constraint", "fixed", [(body, held)])
    down = {"magnitude": 100.0, "direction": "vector", "vector": [0.0, 0.0, -1.0]}
    simulation.add_item(study, "load", "force", [(body, free)], down)
    simulation.set_case_gravity(study, simulation.active_case(study), {"on": True})
    done = simulation.solve(study, timeout=600)
    doc.saveAs(os.path.join(out, "static_study_v1.FCStd"))
    print("made: %s nodes, %s" % (done["mesh"]["nodes"], done["stats"]["displacement"]["max"]))
    os._exit(0)
