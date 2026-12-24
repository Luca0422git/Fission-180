# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes saved_by_beta6_0_round.FCStd (with 0.1.0-beta.6.0, commit 407fc7f086) and saved_by_beta6_0_1_round.FCStd
(with 0.1.0-beta.6.0.1, commit 70fb85b973, and ROUND_HIDE=1): a pin 18 mm across and a form, turned, each with a study
that has a result and a mesh, and a toolpath round the pin, all in date; in the second one the pin is hidden. These
versions remembered the parts' boxes as they were drawn (shape_box.py); gui/scenarios/round_parts_reopened.py opens the
files. A window scenario, since the parts must have been drawn: copied into gui/scenarios of a checkout of that commit
and run there with ROUND_FILE=where to save it. Today's code would write today's format."""
import os

import FreeCAD as App
import FreeCADGui as Gui

from fission180 import bodies, form, manufacture as cam, simulation as sim
from fission180 import form_cage as fc
from Fission180Tests.gui import harness as h
from Fission180Tests.headless import cam_safety_hunt as hunt


def make():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("RoundParts")
    pin = doc.addObject("PartDesign::Body", "Pin")
    ring = pin.newObject("PartDesign::AdditiveCylinder", "Ring")
    ring.Radius, ring.Height = 9.0, 20.0
    ring.AttachmentOffset = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 0, 1), 20))
    pin.Tip = ring
    made = form.make(doc, [("Pebble", None, fc.box(60, 40, 30, (3, 2, 2)))])
    pebble = bodies.body_of(made[0])
    pebble.Placement = App.Placement(App.Vector(80, 0, 0), App.Rotation(App.Vector(1, 2, 3), 25))
    doc.recompute()
    h.fit()


def results():
    doc = App.ActiveDocument
    for body in bodies.list_bodies(doc):
        study = sim.create_study(doc, label="Of " + body.Label, study_bodies=[body])
        sim._save(study, sim.RESULT_PROP, {"signature": sim.signature(study), "min_safety": 2.45})
        sim._save(study, sim.MESH_PROP, {"signature": sim.mesh_signature(study), "nodes": 100})
    pin = doc.getObject("Pin")
    setup = cam.create_setup(doc, None, [pin])
    top = next("Face%d" % i for i, f in enumerate(pin.Shape.Faces, 1) if f.CenterOfMass.z > 19.9)
    op = cam.add_operation(setup, "contour2d", [(pin, top)], {"tool": hunt._long("flat", 6)})
    h.check("the toolpath is made", not cam.generate([op]) and cam.state(op) == "valid")


def save():
    doc = App.ActiveDocument
    doc.getObject("Pin").ViewObject.Visibility = os.environ.get("ROUND_HIDE") != "1"
    doc.saveAs(os.environ["ROUND_FILE"])


if os.environ.get("ROUND_FILE"):
    h.run("make_beta6_round", [make, h.idle_step(), results, save], paced_by="state")
