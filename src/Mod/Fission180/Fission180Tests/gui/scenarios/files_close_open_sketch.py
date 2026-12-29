# SPDX-License-Identifier: LGPL-2.1-or-later
"""A saved design is closed by its tab's x while a sketch of it is open, with "Automatic version on close" on (as it
comes): the sketch ends first, as any open command does, so the file has the part as the sketch says. It was written
with the sketch still open and the part as it was before the change."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Sketcher

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si

s = {}


def setup():
    from fission180 import commands, extrude, sketch_ui, versions_ui

    Gui.activateWorkbench("Fission180Workbench")
    s["auto"] = versions_ui.prefs().GetBool("VersionOnClose", True)
    versions_ui.prefs().SetBool("VersionOnClose", True)
    design = App.newDocument("CloseSketch")
    body = commands.ensure_body()
    base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(base, 0, 0, 40, 30)
    index = base.addConstraint([Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0)])[0]
    base.renameConstraint(index, "Wide")
    design.recompute()
    extrude.make(body, base, {"distance": 10.0})
    design.recompute()
    s.update(doc=design.Name, body=body.Name, sketch=base.Name, label=base.Label)
    s["folder"] = tempfile.mkdtemp(prefix="fission180-close-sketch-")
    s["path"] = os.path.join(s["folder"], "Close.FCStd")
    design.saveAs(s["path"])
    h.fit()


def open_it():
    si.browser_double_click(s["label"])


open_it.done = lambda: h.in_sketch() is not None
open_it.done_what = "the sketch to open"


def change():
    design = App.getDocument(s["doc"])
    design.openTransaction("Edit dimension")
    sketch = design.getObject(s["sketch"])
    sketch.setDatum("Wide", App.Units.Quantity("60 mm"))
    sketch.solve()
    design.commitTransaction()


def close_tab():
    p2.close_tab(App.getDocument(s["doc"]))


def closed():
    h.check("the design is closed without a question", p2.dialog("Fission180CloseDialog") is None)
    h.check("no sketch is left open", h.in_sketch() is None)
    # (its copy: the file itself may be on its way into the list of versions)
    copy = shutil.copy(s["path"], os.path.join(s["folder"], "Look.FCStd"))
    kept = App.openDocument(copy, True)
    try:
        wide = kept.getObject(s["body"]).Shape.BoundBox.XLength
        value = kept.getObject(s["sketch"]).getDatum("Wide").Value
        waiting = [o.Name for o in kept.Objects if "Touched" in o.State]
    finally:
        App.closeDocument(kept.Name)
    h.check("the sketch is saved as it was changed", abs(value - 60) < 1e-9, value)
    h.check("and the part as the sketch says", abs(wide - 60) < 1e-6, wide)
    h.check("nothing in the file waits to be computed", not waiting, waiting)


closed.ready = lambda: s["doc"] not in App.listDocuments()


def tidy():
    from fission180 import versions_ui

    versions_ui.prefs().SetBool("VersionOnClose", s["auto"])
    shutil.rmtree(s["folder"], ignore_errors=True)


h.run(
    "files_close_open_sketch",
    si.watched([setup, open_it, change, close_tab, closed, tidy]),
    paced_by="state",
)
