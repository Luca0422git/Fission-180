# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sweep keeps to the sketch area it was made from when more is drawn in that sketch
(sketch_profile_keep.py), with real clicks and keys.

A circle of r 2 swept 20 mm up along a line (FreeCAD's own Pipe, which takes the whole sketch).
A  The circle's sketch opened from the timeline, a second circle drawn beside the first (C, two
   clicks), Finish Sketch: the sweep is as it was, the timeline and the browser show nothing
   new. Undo takes the circle away, Redo brings it back: the same.
B  The sweep opened from the timeline: its dialog shows the one profile; Cancel: nothing changed.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

V = App.Vector
TUBE = math.pi * 4 * 20
s = {}


def sketch():
    return App.ActiveDocument.getObject(s["sk"])


def holds(what):
    bad = [o.Name for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check(what, abs(h.solid_volume() - TUBE) < 1e-3 and not bad, (h.solid_volume(), TUBE, bad))


def titles():
    from fission180 import timeline_ui

    widget = timeline_ui.widget()
    widget.refresh()
    QtWidgets.QApplication.processEvents()
    return widget.titles()


def edit(name):
    from fission180 import timeline_ui

    names = titles()
    button = next((b for b in timeline_ui.widget()._buttons if b.item.name == name), None)
    h.check("the timeline has %s" % name, button is not None, names)
    if button is not None:
        w.double_click(button)


def setup():
    from fission180 import commands, sketch_ui, sweep

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SweepFollow")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 2))
    path = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    path.addGeometry(Part.LineSegment(V(0, 0, 0), V(0, 20, 0)))
    doc.recompute()
    s["sk"] = sk.Name
    doc.openTransaction("Sweep")
    step = sweep.build([(sk, "InternalFace1")], [(path, "Edge1")], [], {"operation": "new_body"})
    doc.recompute()
    doc.commitTransaction()
    s["step"], s["type"] = step.Name, step.TypeId
    h.fit()
    holds("the circle swept")
    h.check("FreeCAD's own Pipe", step.TypeId == "PartDesign::AdditivePipe", step.TypeId)
    s["titles"] = titles()
    edit(s["sk"])


# -- A
def draw():
    h.check("A the sketch is open", h.in_sketch() is sketch(), h.in_sketch())
    h.press("c")


def center():
    si.click(V(9, 5, 0))


def rim():
    si.click(V(12, 5, 0))


def escape():
    h.press(QtCore.Qt.Key_Escape)


def finish():
    if h.in_sketch() is not None:
        h.ribbon("Finish Sketch")


def beside():
    n = len(sketch().Geometry)
    h.check("A a circle was drawn beside it", n == 2, n)
    holds("A the sweep is as it was")
    step = App.ActiveDocument.getObject(s["step"])
    h.check("A ... and the same step", step is not None and step.TypeId == s["type"], step)
    h.check("A the timeline shows nothing new", titles() == s["titles"], (titles(), s["titles"]))
    from fission180 import sketch_profile_keep

    hidden = [o for o in App.ActiveDocument.Objects if sketch_profile_keep.is_carrier(o)]
    h.check("A its hidden profile is out of view and out of the browser",
            len(hidden) == 1 and not hidden[0].ViewObject.Visibility
            and not hidden[0].ViewObject.ShowInTree, hidden)  # fmt: skip
    h.shot("1-beside")
    s["undos"] = 0
    Gui.runCommand("Std_Undo")


def undo_until():
    if len(sketch().Geometry) == 2 and s["undos"] < 4:
        s["undos"] += 1
        Gui.runCommand("Std_Undo")


def undone():
    h.check("A Undo took the circle away", len(sketch().Geometry) == 1, len(sketch().Geometry))
    holds("A ... the same")
    for _ in range(s["undos"] + 1):
        Gui.runCommand("Std_Redo")


def redone():
    h.check("A Redo brought it back", len(sketch().Geometry) == 2, len(sketch().Geometry))
    holds("A ... the same again")
    edit(s["step"])


# -- B
def dialog():
    from fission180 import sweep_ui

    panel = sweep_ui.SweepPanel.last
    picked = panel.profiles if panel is not None else None
    h.check("B the dialog shows its one profile",
            picked is not None and len(picked) == 1 and picked[0][0] is sketch(), picked)  # fmt: skip
    h.shot("2-dialog")
    h.task_button("Cancel")


def end():
    holds("B Cancel: as it was")
    h.shot("3-end")


h.run(
    "sketch_sweep_follow",
    [setup, draw, center, rim, escape, finish, beside, undo_until, undo_until, undone, redone,
     dialog, end],
    paced_by="state",
)  # fmt: skip
