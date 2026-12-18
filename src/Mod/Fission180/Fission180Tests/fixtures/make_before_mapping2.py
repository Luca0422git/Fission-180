# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes before_mapping2_looks.FCStd and before_mapping2_looks.json: a design saved by the
code before patterns had a mapping version (develop 1d2b2360, 0.1.0-beta.4.5.0's arithmetic),
with typed offsets and rotations, and the texture coordinates that code drew on each body.
appearance_texture_old_designs checks the drawing is identical after opening it today.

Made once by copying this file into Fission180Tests/gui/scenarios of a checkout of 1d2b2360
and running `tools/fission180/run_tests.sh --scenario make_before_mapping2`; the two files
land in .fission180-cache/test-output. Kept for the record, not run by the tests."""

import json
import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h

V = App.Vector


def looks():
    from fission180 import appearance

    first, second = s.bodies()[:2]
    oak = dict(appearance.find("wood_oak"))
    appearance.set_body(first, oak)
    appearance.set_map(
        first,
        {"projection": "automatic", "axis": "z", "offset_u": 7.5, "offset_v": -3.0,
         "rotation": 25.0, "scale": 80.0},
    )
    leather = dict(appearance.find("leather_brown"))
    leather["rotation"] = 15.0
    appearance.set_body(second, leather)
    appearance.set_map(
        second,
        {"projection": "planar", "axis": "x", "offset_u": -4.0, "offset_v": 6.5,
         "rotation": -40.0, "scale": 120.0},
    )
    tip = first.Tip
    top = [n for n, f in zip(["Face%d" % (i + 1) for i in range(len(tip.Shape.Faces))], tip.Shape.Faces)
           if abs(f.normalAt(0.5, 0.5).z - 1.0) < 1e-6]
    appearance.set_faces(first, tip, top, dict(appearance.find("carbon_twill") or appearance.find("leather_black")))
    App.ActiveDocument.recompute()
    for body in (first, second):
        appearance.apply(body, force=True)


def save():
    from fission180 import appearance_draw

    out = {}
    for body in s.bodies()[:2]:
        out[body.Name] = sorted(appearance_draw.uvs(body.Tip))
    path = os.path.join(h.OUT_DIR, "before_mapping2_looks.FCStd")
    App.ActiveDocument.saveAs(path)
    with open(os.path.join(h.OUT_DIR, "before_mapping2_looks.json"), "w") as handle:
        json.dump(out, handle)
    h.check("uvs recorded", all(out.values()), {k: len(v) for k, v in out.items()})


h.run(
    "make_before_mapping2",
    [s.new_design("BeforeMapping2")]
    + s.box_steps("box", (0, 0, 40, 30), 10, V(6, -6, 0))
    + s.box_steps("box2", (60, 0, 90, 20), 15, V(66, -6, 0), new_body=True)
    + [looks, save],
)
