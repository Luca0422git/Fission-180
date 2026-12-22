# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pipe thread cut for real (gap G-46), only real input, on a 40 x 30 x 20 box: Hole on the top,
Taper Tapped (1/8-27 NPT), Depth 12, Flat, Modeled ticked: the grooves are cut into the tapering
wall and no thread is drawn besides. OK, one undo, redo. Save and open: the same part after a
recompute. The step opens with Modeled ticked; unticked it is the plain cone again. Cancel keeps it.

By hand: the cone of depth 12 from 8.737 mm (ASME B1.20.1) is pi 4 (R^2 + R r + r^2) with
r = R - 12/32; a groove of the 60 degree form takes at most half the ring between the ridges
(8.737) and the grooves (10.10) more, at least a third of it."""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs

V = App.Vector
s = {}
BOX = 24000.0
R = 8.736924 / 2
CONE = math.pi * 4 * (R * R + R * (R - 0.375) + (R - 0.375) ** 2)
RING = math.pi * ((10.1005 / 2 - 0.1875) ** 2 - (R - 0.1875) ** 2) * 12


def panel():
    return hs.hole_panel()


def drawn():
    from fission180 import thread_ui

    return thread_ui.CosmeticThreads.count(App.ActiveDocument.Name)


def start():
    Gui.Selection.clearSelection()
    h.fit()
    h.ribbon("Hole")


def place():
    h.click(V(20, 15, 20))


def taper():
    p = panel()
    if h.check("the hole is placed", p is not None and p.target is not None, hs.message(p)):
        b.choose(p.tap_type, "Taper Tapped")


def fields():
    p = panel()
    h.check("Modeled is offered for a pipe thread", p.modeled.isVisible())
    b.choose(p.drill_point, "Flat")
    hs.type_into(p.depth.widget, "12")


def plain():
    h.check("not ticked: the plain cone", abs(BOX - h.solid_volume() - CONE) < 0.05, h.solid_volume())
    h.check("the thread is drawn", drawn() == 1, drawn())
    f2.click_check(panel().modeled)


def modeled():
    more = BOX - h.solid_volume() - CONE
    h.check("ticked: the grooves are cut", RING / 3 < more < RING / 2, (more, RING))
    h.check("one valid solid", h.body().Shape.isValid() and len(h.body().Shape.Solids) == 1)
    h.check("no thread drawn besides", drawn() == 0, drawn())
    h.check("no message", not hs.message(panel()), hs.message(panel()))
    h.shot("1-npt")
    s["v"] = h.solid_volume()
    h.task_button("OK")


def done():
    h.check("OK", panel() is None and abs(h.solid_volume() - s["v"]) < 1e-3)
    h.press("z", QtCore.Qt.ControlModifier)


def undone():
    h.check("one undo takes it away", not hs.holes() and abs(h.solid_volume() - BOX) < 1e-6)
    h.press("y", QtCore.Qt.ControlModifier)


def redone():
    h.check("redo", abs(h.solid_volume() - s["v"]) < 1e-3)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-pipe-"), "pipe.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)


def opened():
    hs.holes()[0].touch()
    App.ActiveDocument.recompute()
    h.check("the same after opening", abs(h.solid_volume() - s["v"]) < 1e-3, (h.solid_volume(), s["v"]))
    h.fit()
    b.timeline_double_click("Hole 1", click_first=True)


def reopened():
    p = panel()
    if h.check("the step opens", p is not None):
        h.check("Modeled is ticked", p.modeled.isChecked() and p.tap_type.currentData() == "taper")
        f2.click_check(p.modeled)


def unticked():
    h.check("unticked: the plain cone", abs(BOX - h.solid_volume() - CONE) < 0.05, h.solid_volume())
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel keeps the thread", abs(h.solid_volume() - s["v"]) < 1e-3, h.solid_volume())


h.run(
    "hole_pipe_modeled",
    b.box_steps("PipeModeled", height=20)
    + [
        start,
        place,
        taper,
        fields,
        plain,
        modeled,
        done,
        undone,
        redone,
        opened,
        reopened,
        unticked,
        cancelled,
    ],
    paced_by="state",
)
