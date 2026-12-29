# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z in an open sketch computes the sketch alone; what is made from it waits for the sketch to
close, and whatever closes it (or writes the design meanwhile) then has it as the sketch is
(2026-12-29: each Ctrl+Z under the first sketch of a big design built every step after it again).

Setup (in code): a 40 x 30 block 10 high, a sketch on its top face and a 5 high boss from it, saved.
In each case the block's sketch is opened from the browser and made 10 wider twice, the second time
with an inferred constraint (which goes in the same Ctrl+Z), and Ctrl+Z pressed: 10 wider is left,
neither the block nor the boss was computed for it and both are still as they were.

  A  Finish Sketch: block and boss are as the sketch says
  B  Ctrl+Z twice, Ctrl+Y, Finish Sketch: the same
  C  Export with the sketch open: the design is up to date behind the dialog
  D  a recovery copy written with the sketch open: opened and computed, it is as the sketch says
  E  Ctrl+S with the sketch open: the saved file is as the sketch says
  F  the design closed by its tab's x with the sketch open, Save: so is that file
Before them, one change and Ctrl+Z, the sketch as it opened: Finish Sketch computes nothing either; and
a circle drawn beside the block: Finish Sketch computes nothing made from the sketch, as its area is the same.
"""

import os
import shutil
import tempfile
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Sketcher
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as looks
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as wi

V = App.Vector
INFERENCE = "User parameter:BaseApp/Preferences/Mod/Fission180/SketchInference"
s = {"computed": []}


class Computed:
    def slotRecomputedObject(self, obj):
        s["computed"].append(obj.Name)
        s["by"] = [f.name for f in traceback.extract_stack()[-8:-1]]


def doc():
    return App.getDocument(s["doc"])


def sketch():
    return doc().getObject(s["sketch"])


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = App.ParamGet(INFERENCE).GetBool("AutoProject", True)
    App.ParamGet(INFERENCE).SetBool("AutoProject", False)  # (the boss is its own square alone)
    design = App.newDocument("UndoWaits")
    s["doc"] = design.Name
    body = commands.ensure_body()
    base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(base, 0, 0, 40, 30)
    index = base.addConstraint([Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0)])[0]
    base.renameConstraint(index, "Wide")
    design.recompute()
    # (its area, as a click takes it: a whole sketch would have the circle drawn beside it too)
    extrude.ensure_regions(base)
    block = extrude.make(body, [(base, "InternalFace1")], {"distance": 10.0})
    design.recompute()
    top = sketch_ui.create_sketch(body, (body.Tip, looks.face_named(body, V(20, 15, 10))))
    h.draw_rectangle(top, 2, 2, 12, 12)
    design.recompute()
    s["boss"] = -body.Shape.Volume
    extrude.make(body, top, {"distance": 5.0})
    design.recompute()
    s["boss"] += body.Shape.Volume
    s["body"], s["sketch"], s["label"] = body.Name, base.Name, base.Label
    s["steps"] = [o.Name for o in body.Group if o.TypeId.startswith("PartDesign::") and o is not base]
    h.check("setup: two steps", len(s["steps"]) >= 2, (s["steps"], getattr(block, "Name", block)))
    h.check("setup: a block 40 wide with a boss", now() == 40.0 and s["boss"] > 100, (now(), s["boss"]))
    s["folder"] = tempfile.mkdtemp(prefix="fission180-undo-waits-")
    s["path"] = os.path.join(s["folder"], "Waits.FCStd")
    design.saveAs(s["path"])
    App.addDocumentObserver(s.setdefault("observer", Computed()))
    h.fit()


def wide(shape):
    """How wide a block with its boss is, or None when its volume is not that of such a part."""
    x = shape.BoundBox.XLength
    return round(x, 6) if abs(shape.Volume - (x * 30 * 10 + s["boss"])) < 1e-3 else None


def now():
    return wide(doc().getObject(s["body"]).Shape)


def in_file(path, compute=False):
    active = App.ActiveDocument.Name if App.ActiveDocument else None
    # (a copy: opening the file of a design that is open gives that design)
    other = App.openDocument(shutil.copy(path, os.path.join(s["folder"], "Look.FCStd")), True)
    try:
        waiting = [o.Name for o in other.Objects if "Touched" in o.State]
        if compute:
            other.recompute()
        return wide(other.getObject(s["body"]).Shape), waiting
    finally:
        App.closeDocument(other.Name)
        if active is not None:
            App.setActiveDocument(active)


def open_it():
    s["was"] = now()
    s["value"] = sketch().getDatum("Wide").Value
    si.browser_double_click(s["label"])


open_it.done = lambda: h.in_sketch() is not None
open_it.done_what = "the sketch to open"


def step(title, work):
    doc().openTransaction(title)
    work()
    sketch().solve()
    doc().commitTransaction()


def edit():
    from fission180 import sketch_infer

    def wider(by):
        sketch().setDatum("Wide", App.Units.Quantity("%r mm" % (s["value"] + by)))

    step("Edit dimension", lambda: wider(10))
    step("Edit dimension", lambda: wider(20))
    step(
        sketch_infer.INFER_STEP,
        lambda: sketch().addConstraint([Sketcher.Constraint("Parallel", 0, 2)]),
    )
    s["constraints"] = len(sketch().Constraints)
    s["computed"].clear()


def edit_once():
    step(
        "Edit dimension",
        lambda: sketch().setDatum("Wide", App.Units.Quantity("%r mm" % (s["value"] + 10))),
    )
    s["computed"].clear()


def taken_back():
    h.check("taken back: as wide as it opened", sketch().getDatum("Wide").Value == s["value"])


taken_back.ready = lambda: sketch().getDatum("Wide").Value == s["value"]


def nothing_built():
    from fission180 import sketch_put_back

    made = [n for n in s["computed"] if n in s["steps"]]
    h.check("taken back: Finish Sketch computed nothing made from it", not made, (made, sketch_put_back.ended))
    h.check("taken back: the part is as it was", now() == s["was"], (now(), s["was"]))
    left = [o.Name for o in doc().Objects if "Touched" in o.State or "Invalid" in o.State]
    h.check("taken back: nothing waits", not left, left)


def beside():
    import Part

    step("Circle", lambda: sketch().addGeometry(Part.Circle(V(20, -50, 0), V(0, 0, 1), 4), False))
    s["computed"].clear()


def block_is_the_same():
    from fission180 import sketch_put_back

    made = [n for n in s["computed"] if n in s["steps"]]
    h.check("beside: the sketch was computed", s["sketch"] in s["computed"], s["computed"])
    h.check("beside: nothing made from it was", not made, (made, sketch_put_back.ended))
    h.check("beside: the part is as it was", now() == s["was"], (now(), s["was"]))
    left = [o.Name for o in doc().Objects if "Touched" in o.State or "Invalid" in o.State]
    h.check("beside: nothing waits", not left, left)


def undo():
    Gui.runCommand("Std_Undo")


def redo():
    Gui.runCommand("Std_Redo")


def waits(tag):
    def look():
        value = sketch().getDatum("Wide").Value
        h.check("%s: Ctrl+Z left the first change" % tag, value == s["value"] + 10, value)
        h.check(
            "%s: with its inferred constraint gone" % tag,
            len(sketch().Constraints) == s["constraints"] - 1,
        )
        made = [n for n in s["computed"] if n in s["steps"]]
        h.check("%s: nothing made from the sketch was computed" % tag, not made, (made, s.get("by")))
        h.check("%s: the part is still as it was" % tag, now() == s["was"], (now(), s["was"]))

    look.ready = lambda: len(sketch().Constraints) == s["constraints"] - 1
    return look


def finish():
    h.ribbon("Finish Sketch")


def follows(tag):
    def look():
        wanted = s["value"] + 10
        h.check("%s: block and boss are as the sketch says" % tag, now() == wanted, (now(), wanted))
        left = [o.Name for o in doc().Objects if "Touched" in o.State or "Invalid" in o.State]
        h.check("%s: nothing waits" % tag, not left, left)

    return look


def export():
    Gui.runCommand("Fission180_Export")


def no_export():
    h.press(QtCore.Qt.Key_Escape)


def recovery_copy():
    from fission180 import versions_ui
    from fission180 import versions as core

    saver = versions_ui.recovery()
    written = saver.save_all(forced=True)
    copy, _side = core.recovery_paths(saver.folder, saver.copy_key(doc()))
    h.check("D the copy is written", written >= 1 and os.path.isfile(copy), (written, copy))
    got = in_file(copy, compute=True)
    h.check("D the copy, computed, is as the sketch says", got[0] == s["value"] + 10, got)
    h.check("D the sketch is still open", h.in_sketch() is not None)


def save():
    Gui.runCommand("Fission180_Save")


def save_ok():
    wi.click(p2.dialog("Fission180VersionDialog").save)


save_ok.ready = lambda: p2.dialog("Fission180VersionDialog") is not None


def saved(tag):
    def look():
        got = in_file(s["path"])
        h.check("%s: the saved file is as the sketch says" % tag, got[0] == s["value"] + 10, got)
        h.check("%s: and nothing in it waits" % tag, not got[1], got[1])

    look.ready = lambda: not _is_saving()
    return look


def _is_saving():
    from fission180 import design_save

    return design_save.saving() or p2.dialog("Fission180VersionDialog") is not None


def back_in():
    h.check("E the sketch is open again after Ctrl+S", h.in_sketch() is not None)


back_in.ready = lambda: h.in_sketch() is not None


def close_tab():
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", False)  # (it asks)
    p2.close_tab(doc())


def close_save():
    dialog = p2.dialog("Fission180CloseDialog")
    h.check("F it asks", dialog is not None)
    wi.click(dialog.save)


close_save.ready = lambda: p2.dialog("Fission180CloseDialog") is not None


def closed():
    h.check("F the design is closed", s["doc"] not in App.listDocuments())


closed.ready = lambda: s["doc"] not in App.listDocuments()


def tidy():
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", True)
    App.ParamGet(INFERENCE).SetBool("AutoProject", s["project"])
    App.removeDocumentObserver(s["observer"])
    shutil.rmtree(s["folder"], ignore_errors=True)


def case(tag, *rest):
    return [open_it, edit, undo, waits(tag)] + list(rest)


h.run(
    "sketch_undo_waits",
    si.watched(
        [setup, open_it, edit_once, undo, taken_back, finish, nothing_built]
        + [open_it, beside, finish, block_is_the_same]
        + case("A", finish, follows("A"))
        + case("B", undo, redo, finish, follows("B"))
        + case("C", export, follows("C"), no_export)
        + case("D", recovery_copy, finish, follows("D"))
        + case("E", save, save_ok, saved("E"), back_in, finish, follows("E"))
        + case("F", close_tab, close_save, closed, saved("F"), tidy)
    ),
    paced_by="state",
)
