# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell Type Sharp where FreeCAD's own Thickness cannot build sharp walls (fix-shell-sharp),
real input: a half pipe R 20 x 60 (a D-shaped profile extruded along X), its flat bottom
clicked from below, then MODIFY > Shell. FreeCAD's Thickness with Join Intersection gives this
part back unshelled, "valid" and without an error (found by plastic-1). Inside Sharp: the part
has no inside corner, so sharp inside walls are the rounded ones (shelling._thick, since the
2026-12-17 bug hunt; it was refused with "choose Rounded"): built, by Fission 180's own step.
Both Sharp: built too since the 2026-12-21 bug hunt (it was refused with "choose Rounded"). Shell Type Rounded: the open half pipe (FreeCAD's Thickness, Join
Arc); OK. Edited from the timeline to Sharp: the same walls, OK; Ctrl+Z (Rounded again),
Ctrl+Z (the half pipe), Ctrl+Y.
  base: pi * 20^2 / 2 * 60
  inside rounded wall t: pi * (400 - (20 - t)^2) / 2 * (60 - 2t) + pi * 400 / 2 * t * 2
  the sharp outside wall t: pi * (20 + t)^2 / 2 * (60 + 2t) less the base
"""
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
s = {}
BOTTOM = V(30, 5, 0)
BASE = math.pi * 400 / 2 * 60


def rounded(t):
    return math.pi * (400 - (20 - t) ** 2) / 2 * (60 - 2 * t) + math.pi * 400 * t


def both(t):
    outer = math.pi * (20 + t) ** 2 / 2 * (60 + 2 * t)
    return rounded(t) + outer - BASE


def msg(p):
    return p.message.text() if p is not None else ""


def doc():
    return App.ActiveDocument


def part_ok(where):
    bad = [o.Label for o in doc().Objects if "Invalid" in o.State or "Error" in o.State]
    h.check("%s: nothing in error" % where, not bad, bad)
    h.check("%s: valid solid" % where, h.body().Shape.isValid())


def setup():
    from fission180 import bodies, extrude

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("SharpPipe")
    body = bodies.new_body(d, "Pipe")
    sk = body.newObject("Sketcher::SketchObject", "Arch")
    sk.MapMode = "Deactivated"
    sk.Placement = App.Placement(V(0, 0, 0), App.Rotation(0.5, 0.5, 0.5, 0.5))  # YZ
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), 0.0, math.pi))
    sk.addGeometry(Part.LineSegment(V(-20, 0, 0), V(20, 0, 0)))
    d.recompute()
    extrude.make(body, sk, {"distance": 60})
    d.recompute()
    bodies.set_active_body(body)
    h.fit()
    v = h.solid_volume()
    h.check("half pipe made (pi 20^2 / 2 x 60)", sd.close(v, BASE), v)


def pick_bottom():
    Gui.Selection.clearSelection()
    h.view().viewBottom()
    h.view().fitAll()
    h.click(BOTTOM)


def shell_with_bottom():
    h.check("the flat bottom is selected", len(sd.selected()) == 1, sd.selected())
    h.ribbon("Shell")


def sharp_inside():
    p = sd.shell_panel()
    h.check("Shell started with the bottom", p is not None and len(p.names()) == 1)
    h.check("Sharp by default", p is not None and p.shell_type.currentText() == "Sharp")
    h.check("Inside Sharp: no warning", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("Inside Sharp: the open half pipe, 1 mm wall", sd.close(v, rounded(1)), (v, rounded(1)))
    h.check(
        "Fission 180's own shell step (FreeCAD's Thickness gives the part back unshelled)",
        [o.TypeId for o in sd.shells()] == ["PartDesign::FeaturePython"],
        [o.TypeId for o in sd.shells()],
    )
    h.shot("1-sharp-inside")
    if p:
        sd.choose(p.direction, "Both")


def both_built():
    """(refused until 2026-12-21: the kernel gives the half pipe up as it is, and builds both
    walls with its round side split in two: shelling._by_splitting)"""
    p = sd.shell_panel()
    h.check("Both Sharp: no complaint", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("Both Sharp: 1 mm inside and 1 mm outside", sd.close(v, both(1)), (v, both(1)))
    h.check("Both Sharp: one valid solid", h.body().Shape.isValid())
    h.shot("2-sharp-both")
    if p:
        sd.choose(p.direction, "Inside")
        sd.choose(p.shell_type, "Rounded")


def rounded_preview():
    p = sd.shell_panel()
    h.check("Rounded: no warning", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("Rounded: the open half pipe, 1 mm wall", sd.close(v, rounded(1)), (v, rounded(1)))
    joins = [getattr(o, "Join", "") for o in sd.shells()]
    h.check("FreeCAD's shell with Join Arc", joins == ["Arc"], joins)
    h.task_button("OK")


def made():
    h.check("OK closed the dialog", not Gui.Control.activeDialog())
    v = h.solid_volume()
    h.check("the rounded shell is kept", sd.close(v, rounded(1)), v)
    part_ok("made")
    s["undo"] = list(doc().UndoNames)
    titles = [t for t in sd.timeline_titles() if t.startswith("Shell")]
    h.check("one Shell in the timeline", len(titles) == 1, sd.timeline_titles())
    if titles:
        sd.timeline_double_click(titles[0])


def edit_open():
    p = sd.shell_panel()
    h.check("edit: the dialog opens", p is not None and p.editing)
    h.check("edit: Rounded", p is not None and p.shell_type.currentText() == "Rounded")
    if p:
        sd.choose(p.shell_type, "Sharp")


def edit_sharp():
    p = sd.shell_panel()
    h.check("edit to Sharp: no warning (no inside corner: the same walls)", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("edit to Sharp: the same open half pipe", sd.close(v, rounded(1)), v)
    h.shot("2-edit-sharp")
    h.task_button("OK")


def edit_ok():
    h.check("edit: OK closes", not Gui.Control.activeDialog())
    v = h.solid_volume()
    h.check("edit: the sharp shell", sd.close(v, rounded(1)), v)
    types = [getattr(o, "ShellType", "") for o in sd.shells()]
    h.check("edit: one shell, Sharp", types == ["Sharp"], types)
    h.check("edit: one undo step added", len(doc().UndoNames) == len(s["undo"]) + 1, doc().UndoNames)
    part_ok("edit")
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def edit_undone():
    joins = [getattr(o, "Join", "") for o in sd.shells()]
    h.check("Ctrl+Z: the rounded shell (Join Arc) again", joins == ["Arc"], joins)
    h.check("Ctrl+Z: its volume", sd.close(h.solid_volume(), rounded(1)), h.solid_volume())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    v = h.solid_volume()
    h.check("Ctrl+Z: the half pipe again", sd.close(v, BASE), v)
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone():
    v = h.solid_volume()
    h.check("Ctrl+Y: the rounded shell again", sd.close(v, rounded(1)), v)
    part_ok("Ctrl+Y")
    h.check("nothing in the Report view", not sd.report_errors(), sd.report_errors())


h.run(
    "shell_draft_qa_sharp",
    [
        setup,
        pick_bottom,
        shell_with_bottom,
        sharp_inside,
        both_built,
        rounded_preview,
        made,
        edit_open,
        edit_sharp,
        edit_ok,
        edit_undone,
        undone,
        redone,
    ],
    paced_by="state",
)
