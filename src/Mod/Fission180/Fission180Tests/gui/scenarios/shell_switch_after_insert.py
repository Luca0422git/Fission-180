# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell made with FreeCAD's own Thickness becomes Fission 180's shell step when an earlier
edit breaks it (2026-12-18 bug hunt). Only real input.

Box 40 x 30 x 10 (sketch, E, 10, OK). Shell, click the top face, 1.5, OK: FreeCAD's Thickness
(a plain box). The history marker dragged back before "Shell 1"; F, click the top face (its 4
edges), 2, OK: the fillet goes in before the shell. The marker dragged to the end: FreeCAD's
Thickness cannot shell the rounded box open at the top (it ended in error and the part showed
unshelled); the step is switched to Fission 180's shell, with the same name and place in the
timeline, and the part is the rounded box shelled 1.5 mm open at the top. The switch is made
in the fillet's own step (FreeCAD computes the steps after the marker too): Ctrl+Z puts the
marker back, Ctrl+Z again takes the fillet and the switch together (FreeCAD's Thickness on
the plain box again; nothing is switched while undoing), Ctrl+Y twice brings both back.

Volumes by hand (shell_rounded_box): Vf(40, 30, 10, 2) - Vf(37, 27, 7, 0.5) - 36 x 26 x 1.5."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
s = {}
TOP = V(20, 15, 10)


def vf(length, width, height, r):
    return length * width * height - b.spandrel(r) * 2 * (length + width) + 4 * b.corner(r)


SHELLED = vf(40, 30, 10, 2) - vf(37, 27, 7, 0.5) - 36 * 26 * 1.5
PLAIN = 12000 - 37 * 27 * 8.5


def bad():
    return [o.Label for o in App.ActiveDocument.Objects if "Invalid" in o.State]


def shell():
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def shell_top():
    h.click(TOP)


def shell_value():
    p = sd.shell_panel()
    if h.check("Shell took the top", p is not None and len(p.names()) == 1):
        b.type_into(p.inside.widget, "1.5")


def shell_ok():
    h.task_button("OK")


def shelled():
    v = h.solid_volume()
    h.check("the box shelled 1.5 mm, open at the top", b.close(v, PLAIN), (v, PLAIN))
    h.check("FreeCAD's own Thickness", [o.TypeId for o in sd.shells()] == ["PartDesign::Thickness"])
    h.fit()
    tl.drag_marker("Shell 1")


def rolled():
    h.check("marker before the shell: the box", b.close(h.solid_volume(), 12000.0), h.solid_volume())
    Gui.Selection.clearSelection()
    h.press("f")


def fillet_top():
    h.click(TOP)


def fillet_radius():
    p = b.blend_panel()
    if h.check("Fillet open", p is not None):
        b.type_into(p.radius.widget, "2")


def fillet_ok():
    h.task_button("OK")


def filleted():
    v = h.solid_volume()
    h.check("the rounded box (the shell still after the marker)", b.close(v, vf(40, 30, 10, 2)), v)
    s["titles"] = tl.titles()
    h.check("Fillet 1 went in before Shell 1", s["titles"][-2:] == ["Fillet 1", "Shell 1"], s["titles"])
    tl.drag_marker(to_end=True)


def switched():
    from fission180 import shelling

    v = h.solid_volume()
    h.check("the rounded box shelled 1.5 mm, open at the top", b.close(v, SHELLED), (v, SHELLED))
    shells = sd.shells()
    h.check(
        "the step is Fission 180's shell now",
        len(shells) == 1 and shelling.is_own(shells[0]),
        [o.TypeId for o in shells],
    )
    h.check("its name and place are kept", tl.titles() == s["titles"], tl.titles())
    h.check("nothing in error", not bad(), bad())
    h.check("valid solid", h.body().Shape.isValid())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone_marker():
    h.check(
        "Ctrl+Z: the marker back before the shell (the switch stays with the fillet)",
        b.close(h.solid_volume(), vf(40, 30, 10, 2)),
        h.solid_volume(),
    )
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone_fillet():
    shells = sd.shells()
    h.check(
        "Ctrl+Z again: the fillet and the switch go together (one step)",
        [o.TypeId for o in shells] == ["PartDesign::Thickness"] and "Fillet 1" not in tl.titles(),
        ([o.TypeId for o in shells], tl.titles()),
    )
    h.check("nothing switched while undoing", not App.ActiveDocument.UndoNames[0] == "Shell")
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone_fillet():
    from fission180 import shelling

    shells = sd.shells()
    h.check("Ctrl+Y: the fillet, the shell switched", len(shells) == 1 and shelling.is_own(shells[0]))
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone():
    v = h.solid_volume()
    h.check("Ctrl+Y: the shelled rounded box", b.close(v, SHELLED), (v, SHELLED))
    h.check("nothing in error", not bad(), bad())
    h.check("nothing left to redo", not App.ActiveDocument.RedoNames, App.ActiveDocument.RedoNames)


h.run(
    "shell_switch_after_insert",
    b.box_steps("ShellSwitch")
    + [
        shell,
        shell_top,
        shell_value,
        shell_ok,
        shelled,
        rolled,
        fillet_top,
        fillet_radius,
        fillet_ok,
        filleted,
        switched,
        undone_marker,
        undone_fillet,
        redone_fillet,
        redone,
    ],
    paced_by="state",
)
