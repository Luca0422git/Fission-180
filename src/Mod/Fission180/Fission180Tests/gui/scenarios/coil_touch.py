# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coil's round wire that only touches a rod, in the dialog: the preview and OK give the same part (coil_touch.py;
every case without a window: Fission180Tests/headless/coil_touch_check.py).

A rod of radius 10, 30 high, stands on XY. Its top face selected, Coil: centre on its middle, a point at (10, 0):
diameter 20, the rod's own. Height -20 (5 turns of 4), Section Position Outside, Join: the preview is one sound solid of
rod and wire. OK keeps the very same part, Undo and Redo go back and forth. Opened from the timeline, 4 revolutions:
the preview follows; Cancel puts the 5 back. A second coil with Cut, that takes nothing from the rod: the preview leaves
the part as it is; Cancel leaves nothing behind.

By hand (Pappus): the wire's middle is 11 from the axis, its section pi: 5 turns are pi * 2 pi 11 * 5 = 110 pi^2, 4 turns
88 pi^2; the rod 3000 pi. A wire that touches shares nothing with the rod.
"""
import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi

V = App.Vector
PI = math.pi
ROD = 3000.0 * PI
TOP = 30.0
s = {}


def part():
    """(volume, area, faces, solids, sound) of the design's body."""
    shape = pi.bodies()[0].Shape
    return shape.Volume, shape.Area, len(shape.Faces), len(shape.Solids), shape.isValid()


def is_part(what, volume):
    now = part()  # (the wire may be taken 0.002 mm nearer to the rod, coil_touch.HAIRS: 5e-5 of the part)
    h.check(what, pi.near(now[0], volume, 5e-5) and now[3] == 1 and now[4], (now, volume))
    return now


def panel():
    return pi.panel("CoilPanel")


def rod():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Touch")
    body = doc.addObject("PartDesign::Body", "Body")
    step = body.newObject("PartDesign::AdditiveCylinder", "Rod")
    step.Radius, step.Height = 10, TOP
    doc.recompute()
    s["count"] = len(doc.Objects)
    h.fit()


def select_top():
    is_part("the rod", ROD)
    h.click(V(0, 5, TOP))


def start():
    h.check("the rod's top is selected", bool(Gui.Selection.getSelectionEx()))
    pi.menu("Coil")


def centre():
    p = panel()
    h.check("the face is taken at once", p is not None and p.state == "place", p and p.state)
    pl.click_on_plane(V(0, 0, TOP))


def circle():
    pl.click_on_plane(V(10, 0, TOP))


def down():
    p = panel()
    h.check("diameter 20, the rod's own", pi.near(p.diameter.value(), 20.0), p.diameter.value())
    ui.type_into(p.height.widget, "-20")


def outside():
    h.check("Outside", ui.choose(panel().section_position, "Outside"))


def join():
    p = panel()
    if p.operation.currentText() != "Join":
        h.check("Join", ui.choose(p.operation, "Join"), p.operation.currentText())


def preview():
    p = panel()
    h.check("Join, height -20", (p.operation.currentText(), p.height.value()) == ("Join", -20.0),
            (p.operation.currentText(), p.height.value()))
    s["preview"] = is_part("the preview is rod and wire in one", ROD + 110.0 * PI * PI)
    h.check("no yellow words", not getattr(p.target, "Fission180Warning", ""), getattr(p.target, "Fission180Warning", ""))
    h.shot("1-preview")
    h.task_button("OK")


def kept():
    h.check("dialog closed", pi.no_dialog())
    now = is_part("OK keeps it", ROD + 110.0 * PI * PI)
    h.check("the very part of the preview", now[2:] == s["preview"][2:] and all(
        pi.near(a, b, 1e-9) for a, b in zip(now[:2], s["preview"][:2])), (now, s["preview"]))
    h.check("Undo button", ui.quick_access("Undo"))


def undone():
    is_part("Undo: the rod", ROD)
    h.check("Redo button", ui.quick_access("Redo"))


def redone():
    is_part("Redo: rod and wire", ROD + 110.0 * PI * PI)
    titles = [one for one in ui.timeline_titles() if one.startswith("Coil")]
    h.check("one coil in the timeline", len(titles) == 1, ui.timeline_titles())
    s["objects"] = len(App.ActiveDocument.Objects)
    h.check("double-click it", ui.double_click_timeline(titles[0]))


def editing():
    p = panel()
    h.check("editing the coil", p is not None and p.editing)
    ui.type_into(p.revolutions.widget, "4")


def fewer():
    is_part("4 turns: the preview follows", ROD + 88.0 * PI * PI)
    h.task_button("Cancel")


def edit_cancelled():
    h.check("dialog closed after Cancel", pi.no_dialog())
    is_part("Cancel puts the 5 turns back", ROD + 110.0 * PI * PI)
    h.check("Undo button again", ui.quick_access("Undo"))


def rod_again():
    is_part("the rod alone again", ROD)
    s["objects"] = len(App.ActiveDocument.Objects)
    h.click_empty()
    h.click(V(0, 5, TOP))


def cut():
    h.check("Cut", ui.choose(panel().operation, "Cut"), panel().operation.currentText())


def cut_preview():
    p = panel()
    h.check("Cut, Outside", (p.operation.currentText(), p.section_position.currentText()) == ("Cut", "Outside"),
            (p.operation.currentText(), p.section_position.currentText()))
    is_part("a Cut that only touches takes nothing", ROD)
    h.shot("2-cut")
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel closes", pi.no_dialog())
    is_part("Cancel leaves the rod", ROD)
    h.check("and nothing behind", len(App.ActiveDocument.Objects) == s["objects"],
            (len(App.ActiveDocument.Objects), s["objects"]))


h.run(
    "coil_touch",
    [rod, select_top, start, centre, circle, down, outside, join, preview, kept, undone, redone, editing, fewer,
     edit_cancelled, rod_again, start, centre, circle, down, outside, cut, cut_preview, cancelled],
    paced_by="state",
)
