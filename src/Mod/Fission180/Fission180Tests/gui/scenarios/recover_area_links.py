# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design brought back after a crash stays marked as changed until it is saved, also when links to sketch areas were
found again as it opened (sketch_area_id._saved took the mark off: closing the design asked nothing, and the recovered
work was gone with its recovery copy).

Setup (in code): a crank arm of three areas whose links FreeCAD marks as lost while it reads the file (the same as in
headless/sketch_area_id_check.crank), and the recovery copy of it left by a program that is gone.

  A  recovered: links were found again, the design is marked as changed, its recovery copy is there
  B  its tab closed (Automatic version on close off): asked about saving, the recovery copy still there; Don't Save
"""

import json
import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import widget_input as w

V = App.Vector
GONE = "%d-abc123" % (2**22 + 7)  # the session of a program that is not running
s = {"healed": 0}


def setup():
    from fission180 import commands, extrude, sketch_area_id, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    s["folder"] = tempfile.mkdtemp(prefix="fission180-recover-areas-")
    App.ParamGet(p2.PREFS).SetString("ProjectFolder", s["folder"])
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", False)
    doc = App.newDocument("Crank")
    body = commands.ensure_body()
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), False)
    sk.addGeometry(Part.Circle(V(100, 0, 0), V(0, 0, 1), 12), False)
    for side in (1, -1):
        sk.addGeometry(Part.LineSegment(V(1.6, 19.936 * side, 0), V(100.96, 11.9616 * side, 0)), False)
    c = Sketcher.Constraint
    sk.addConstraint(
        [
            c("Diameter", 0, 40),
            c("Coincident", 0, 3, -1, 1),
            c("Diameter", 1, 24),
            c("PointOnObject", 1, 3, -1),
            c("Tangent", 2, 1, 0),
            c("Tangent", 3, 1, 0),
            c("Tangent", 2, 2, 1),
            c("Tangent", 3, 2, 1),
            c("Distance", -1, 1, 1, 3, 100),
        ]
    )
    doc.recompute()
    names = [name for name, _face in extrude.regions(sk)]
    extrude.build([(sk, name) for name in names], {"distance": 24.0, "operation": "new_body"})
    doc.recompute()
    sk.setDatum(8, App.Units.Quantity("120 mm"))
    doc.recompute()
    sk.setDatum(2, App.Units.Quantity("30 mm"))
    doc.recompute()

    real = sketch_area_id._saved

    def saved(doc):  # (called where links were found again as a design opened)
        s["healed"] += 1
        real(doc)

    sketch_area_id._saved = saved


def crash():
    """The design's recovery copy, left by a program that is gone; the design is closed."""
    from fission180 import versions, versions_ui

    doc = App.ActiveDocument
    rec = versions_ui.recovery()
    versions_ui.set_modified(doc, True)
    key = rec.copy_key(doc)
    h.check("a recovery copy is written", rec.save_copy(doc))
    s["paths"] = versions.recovery_paths(rec.folder, key)
    for path in s["paths"]:
        shutil.copy2(path, s["folder"])
    versions_ui.set_modified(doc, False)
    App.closeDocument(doc.Name)
    for path in s["paths"]:
        shutil.copy2(os.path.join(s["folder"], os.path.basename(path)), path)
    with open(s["paths"][1], encoding="utf-8") as handle:
        data = json.load(handle)
    data["session"] = GONE
    with open(s["paths"][1], "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    s["healed"] = 0


crash.done = lambda: not App.listDocuments()
crash.done_what = "the design gone"


def copy_there():
    return os.path.isfile(s["paths"][0])


def marked():
    return bool(Gui.getDocument(s["doc"]).Modified)


def recover():
    from fission180 import versions_ui

    entries = versions_ui.recovery().leftovers()
    h.check("A one copy left", len(entries) == 1, entries)
    s["doc"] = versions_ui.recover_entry(entries[0]).Name


recover.done = lambda: s["healed"] > 0
recover.done_what = "the links to the areas found again"


def recovered():
    h.check("A links were found again", s["healed"] > 0)
    h.check("A the recovered design is marked as changed", marked())
    h.check("A its recovery copy is there", copy_there())


def question():
    return p2.dialog("Fission180CloseDialog")


def gone():
    return s["doc"] not in App.listDocuments()


def close():
    p2.close_tab(App.getDocument(s["doc"]))


close.done = lambda: gone() or question() is not None
close.done_what = "the design closed, or a question asked"


def asked():
    box = question()
    h.check("B asked about saving", box is not None)
    h.check("B the recovery copy is still there", copy_there())
    if box is not None:
        w.click(p2.child(box, "Fission180CloseDiscard"))


asked.done = gone
asked.done_what = "the design closed"


h.run("recover_area_links", [setup, crash, recover, recovered, close, asked], paced_by="state")
