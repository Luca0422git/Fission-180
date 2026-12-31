# SPDX-License-Identifier: LGPL-2.1-or-later
"""What waited to be computed when a design was saved is computed as part of opening it, and a step that
fails is tried then and not again by each dialog (2026-12-29: on a design of 2,500 objects every dialog computed
14 objects and tried one pipe in vain, and every Cancel put them back and computed them again: 3 s a click).

The made-up design is headless/failed_steps_check.py's: its steps count how often they are computed. The second
one has a fillet that does not fit and was saved by another version: it is tried at the first opening, not at the
next ones, though the file was never saved again.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.headless import failed_steps_check as made

S = {}


def _state():
    doc = App.ActiveDocument
    return [o.Name for o in doc.Objects if "Touched" in o.State]


def saved():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import timeline_ops

    doc = made._design()
    doc.recompute()
    doc.Leg.Bend = 120
    timeline_ops.recompute(doc)  # (without FreeCAD's message of the step that fails)
    doc.MoreBox1.Length = 33  # (not computed before it is saved)
    S["path"] = os.path.join(tempfile.mkdtemp(prefix="waiting-steps-"), "a.FCStd")
    doc.saveAs(S["path"])
    h.check("steps wait to be computed", "MoreBox1" in _state() and "Leg" in _state(), _state())
    App.closeDocument(doc.Name)


def opened():
    made.runs.clear()
    App.openDocument(S["path"])


def looked():
    doc = App.ActiveDocument
    h.check("nothing waits any more", _state() == [], _state())
    size = round(doc.More1.Shape.BoundBox.XLength, 6)
    h.check("what waited was computed", size == 33, size)
    h.check("the step in error is red", made._red(doc.Leg), doc.Leg.State)
    h.check("it was tried", 1 <= made.runs.get("Leg", 0) <= 3, made.runs)
    h.check(
        "what stands after it is right",
        made._posts(doc.Other.Shape) == [131],
        made._posts(doc.Other.Shape),
    )
    h.check("there is nothing to undo", not doc.UndoNames, doc.UndoNames)
    h.check("the design is as it was saved", not Gui.ActiveDocument.Modified)
    made.runs.clear()


def plane():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.MoreBox2, "Face1")
    Gui.runCommand("Fission180_Construct_OffsetPlane")


def cancelled():
    from fission180 import taskui

    panel = taskui.current()
    h.check("a dialog that makes something is open", panel is not None)
    if panel is not None:
        S["tried"] = dict(made.runs)
        panel.reject()


def compared():
    h.check("the dialog did not try the step in error", S.get("tried") == {}, S.get("tried"))
    h.check("nor did its Cancel", made.runs == {}, made.runs)
    h.check("nothing waits", _state() == [], _state())


def put_right():
    App.ActiveDocument.openTransaction("Bend")
    App.ActiveDocument.Leg.Bend = 10
    App.ActiveDocument.recompute()
    App.ActiveDocument.commitTransaction()


def there():
    h.check("the step put right is there", made._posts(App.ActiveDocument.Body.Shape) == [11, 31])
    App.closeDocument(App.ActiveDocument.Name)


def saved_by_another():
    from fission180 import failed_steps, timeline_ops

    doc = App.newDocument("Another")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 10, 5
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Round")
    fillet.Base, fillet.Radius = (box, ["Edge1"]), 30
    timeline_ops.recompute(doc)
    real, failed_steps._maker = failed_steps._maker, lambda: "another version"
    try:
        doc.saveAs(os.path.join(os.path.dirname(S["path"]), "b.FCStd"))
    finally:
        failed_steps._maker = real
    S["path"] = doc.FileName
    App.closeDocument(doc.Name)
    S["note"], S["tries"] = failed_steps._note, []

    def counted(obj):
        S["tries"].append(obj.Name)
        S["note"](obj)

    failed_steps._note = counted


def _red_as_it_was(times):
    from fission180 import timeline_ops

    doc = App.ActiveDocument
    said = timeline_ops.problem(doc.Round)
    h.check("red with its reason, %s" % times, made._red(doc.Round) and said[0] == "error" and bool(said[1]), said)
    h.check("nothing waits, %s" % times, _state() == [], _state())
    h.check("as it was saved, %s" % times, not Gui.ActiveDocument.Modified)
    App.closeDocument(doc.Name)


def first_time():
    h.check("the first opening tries the fillet", "Round" in S["tries"], S["tries"])
    _red_as_it_was("the first time")
    S["tries"].clear()


def next_time():
    from fission180 import failed_steps

    failed_steps._note = S["note"]
    h.check("the next opening does not", S["tries"] == [], S["tries"])
    _red_as_it_was("the next time")


h.run(
    "open_waiting_steps",
    [
        saved,
        opened,
        looked,
        plane,
        cancelled,
        compared,
        plane,
        cancelled,
        compared,
        put_right,
        there,
        saved_by_another,
        opened,
        first_time,
        opened,
        next_time,
    ],
    paced_by="state",
)
