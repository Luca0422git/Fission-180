# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell on a round rod with a slot across its end, a wall typed on which OpenCASCADE crashes. It took FreeCAD and the
work of the day with it (up to 0.1.0-beta.7.0.4). Now the program beside this one ends, and here the wall is held at the
thickest that fits, as every wall too thick is. Only real input, but for the rod.

The rod is 8 mm in radius and 30 long, the slot 4 wide and 10 deep. Shell, one of the two tops taken away, 1 mm;
3.5 typed: held, the note says at what, the wall shown is whole; OK makes it; Ctrl+Z, Ctrl+Y."""

import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
s = {}


def new_part():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SlottedRod")
    body = doc.addObject("PartDesign::Body", "Body")
    rod = body.newObject("PartDesign::AdditiveCylinder", "Rod")
    rod.Radius, rod.Height = 8, 30
    slot = body.newObject("PartDesign::SubtractiveBox", "Slot")
    slot.Length, slot.Width, slot.Height = 20, 4, 10
    slot.Placement.Base = V(-10, -2, 20)
    body.Tip = slot
    doc.recompute()
    h.fit()


def shell():
    s["rod"] = h.solid_volume()
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def top():
    h.click(V(0, 5, 30))


def one():
    p = sd.shell_panel()
    if not h.check("the Shell dialog, one face taken away", p is not None and len(p.names()) == 1):
        return
    h.check("1 mm: a wall, nothing red", r.red(p) == "" and 0 < h.solid_volume() < s["rod"] / 2, h.solid_volume())
    b.type_into(p.inside.widget, "3.5")


def held():
    p = sd.shell_panel()
    if not h.check("3.5 mm typed: FreeCAD is here, its dialog open", p is not None):
        return
    text = r.note(p)
    said = re.search(r"3\.5 mm does not fit: limited to (?:about )?([\d.]+) mm", text)
    h.check("the note says at which wall it is held", said is not None, (text, r.red(p)))
    h.check("nothing red", r.red(p) == "", r.red(p))
    wall = p.options["inside"]
    h.check("held at a wall a little thinner", 2.5 < wall < 3.5 and said and float(said.group(1)) == wall, (wall, text))
    s["held"] = h.solid_volume()
    h.check("that wall is shown", s["rod"] / 2 < s["held"] < s["rod"], (s["held"], s["rod"]))
    h.check("OK can be clicked", r.ok_enabled())
    h.shot("shell-crashing-wall-held")
    h.task_button("OK")


def made():
    h.check("OK closed the dialog", not Gui.Control.activeDialog())
    h.check("the shell is made as shown", sd.close(h.solid_volume(), s["held"]), (h.solid_volume(), s["held"]))
    h.check("a valid part", h.body().Shape.isValid())
    bad = [o.Label for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check("nothing in error", not bad, bad)
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("Ctrl+Z: the rod", sd.close(h.solid_volume(), s["rod"]), h.solid_volume())
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone():
    h.check("Ctrl+Y: the shell", sd.close(h.solid_volume(), s["held"]), h.solid_volume())


h.run("shell_crashing_wall", [new_part, shell, top, one, held, made, undone, redone], paced_by="state")
