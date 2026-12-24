# SPDX-License-Identifier: LGPL-2.1-or-later
"""How finely a part is drawn does not put its results out of date (shape_box). Designs that 0.1.0-beta.6.0 and
0.1.0-beta.6.0.1 saved (fixtures/make_beta6_round.py: a pin and a form with results, a toolpath on the pin; in the
second one the pin is hidden, so it has not been drawn yet) are opened: everything in date, and the design does not
count as changed. A finer Display Detail and showing the pin change nothing. A pin 0.01 mm thicker: its study and
toolpath are out of date, the form's study is not."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from fission180 import bodies, display_detail
from fission180 import manufacture as cam
from fission180 import shape_box
from fission180 import simulation as sim
from Fission180Tests.gui import harness as h

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fixtures")
state = {}


def says():
    """{what: is it in date}"""
    doc = App.getDocument(state["doc"])
    out = {}
    for study in sim.studies(doc):
        out[study.Label] = not sim.out_of_date(study)
        out["the mesh of " + study.Label] = not sim.mesh_summary(study).get("stale")
    for setup in cam.setups(doc):
        for op in cam.operations(setup):
            out[op.Label] = cam.state(op, setup) == "valid"
    return out


def all_in_date(when):
    found = says()
    h.check("%s: two studies, their meshes and a toolpath" % when, len(found) == 5, found)
    h.check("%s: all in date" % when, all(found.values()), [k for k, fine in found.items() if not fine])


def opener(name):
    def open_it():
        Gui.activateWorkbench("Fission180Workbench")
        if not App.listDocuments():
            App.newDocument("Other")
        path = os.path.join(tempfile.mkdtemp(), name + ".FCStd")
        shutil.copy(os.path.join(FIXTURES, name + ".FCStd"), path)
        state["doc"] = App.openDocument(path).Name

    return open_it


def caught_up():
    doc = App.getDocument(state["doc"])
    kept = [bodies.load_meta(s, sim.RESULT_PROP)["signature"] for s in sim.studies(doc)]
    kept += [cam.result(op)["fingerprint"] for setup in cam.setups(doc) for op in cam.operations(setup)]
    return len(kept) == 3 and all(k.endswith(shape_box.NOW) for k in kept)


def wait_caught_up():
    h.wait_for(caught_up, "the results are kept as today's")


def opened():
    all_in_date("opened")
    h.check("the design does not count as changed", not Gui.getDocument(state["doc"]).Modified)
    h.check("nothing to undo", not App.getDocument(state["doc"]).UndoNames)


def as_seen():
    """A result kept while the pin was hidden and the form shown: the one's box undrawn, the other's drawn."""
    doc = App.getDocument(state["doc"])
    numbers = lambda b: [round(v, 9) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]  # noqa: E731
    for body in bodies.list_bodies(doc):
        shape = bodies.global_shape(body, copy=False)
        seen, drawn, bare = (numbers(f(shape, body)) for f in (shape_box._as_seen, shape_box._as_shown, shape_box.plain))
        h.check("%s: drawn, its box is another one" % body.Label, drawn != bare, bare)
        h.check("%s: as it is seen" % body.Label, seen == (drawn if bodies.is_shown(body) else bare), seen)
    h.check("the pin is hidden, the form is not", [bodies.is_shown(b) for b in bodies.list_bodies(doc)] == [False, True])


def finer():
    doc = App.getDocument(state["doc"])
    pin = doc.getObject("Pin")
    before = pin.ViewObject.Deviation
    doc.openTransaction("Display Detail")
    display_detail.set_detail(bodies.list_bodies(doc), "high")
    doc.commitTransaction()
    pin.ViewObject.Visibility = True
    h.check("the pin is drawn finer", pin.ViewObject.Deviation < before, (pin.ViewObject.Deviation, before))


def finer_too():
    all_in_date("drawn finer")


def thicker():
    doc = App.getDocument(state["doc"])
    doc.getObject("Ring").Radius = 9.01
    doc.recompute()
    found = says()
    for what, fine in found.items():
        if "Pebble" in what:
            h.check("pin changed: %s is in date" % what, fine)
        else:
            h.check("pin changed: %s is out of date" % what, not fine)


def close():
    App.closeDocument(state["doc"])


steps = []
for name in ("saved_by_beta6_0_round", "saved_by_beta6_0_1_round"):
    steps += [opener(name), wait_caught_up, opened] + ([as_seen] if "6_0_1" in name else [])
    steps += [finer, h.idle_step(), finer_too, thicker, close]
h.run("round_parts_reopened", steps, paced_by="state")
