# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog closed without a change does not compute the design again, with real input.

The made-up design has a step in error: FreeCAD computes it, and all that stands on it, again in every
recompute, so each Cancel of any dialog waited for that (20 seconds in a big design, Luca, 2026-12-28).
The scenario counts the recomputes from the click that closes a dialog until it is gone.

D  Design: Appearance, then Cancel, Esc and OK; a look given, then Cancel (the old look is back) and OK (the
   new one is there, Undo takes it back); Physical Material, Fillet, Shell, Move and Hole, each Cancel.
R  Render: Appearance, Cancel; Scene Settings, Cancel (skipped where no renderer is there: it is greyed then)."""

import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k
from Fission180Tests.gui import workspaces_steps as ws

V = App.Vector
OTHERS = ("Fission180_PhysicalMaterial", "Fission180_Fillet", "Fission180_Shell", "Fission180_Move", "Fission180_Hole")
keep = {"count": 0, "ran": 0}


class Bent:
    """A step in error."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyBool", "Straight")
        obj.Straight = True
        obj.Proxy = self

    def execute(self, obj):
        keep["ran"] += 1
        if not obj.Straight:
            raise ValueError("The spring cannot be bent like that")
        obj.Shape = obj.BaseFeature.Shape.fuse(Part.makeBox(5, 5, 20))


class Count:
    def slotRecomputedDocument(self, doc):
        keep["count"] += 1
        keep["who"] = [(f.name, f.lineno) for f in traceback.extract_stack()[-9:-1]]


def body():
    return [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"][0]


def key():
    from fission180 import appearance

    return (appearance.get(body())["body"] or {}).get("label")


def make():
    doc = App.newDocument("Standing")
    for name, at in (("Body", 0), ("Other", 80)):
        new = doc.addObject("PartDesign::Body", name)
        box = new.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        new.Placement.Base = V(at, 0, 0)
    step = new.newObject("PartDesign::FeaturePython", "Bent")
    Bent(step)
    doc.recompute()
    step.Straight = False
    doc.recompute()
    h.view().viewIsometric()
    h.fit(iso=False)
    h.settle("the step in error to be said")
    h.new_errors()  # (FreeCAD says why the step failed: once, here)
    keep["watch"] = Count()
    App.addDocumentObserver(keep["watch"])


def dialog():
    from fission180 import taskui

    return taskui.current()


def opens(command):
    def open_dialog():
        h.check("the step stands in error", "Invalid" in App.ActiveDocument.Bent.State)
        keep["opened"] = (keep["count"], keep["ran"])
        if command == "menu":
            k.open_appearance()
        elif command.startswith("Fission180_"):
            Gui.runCommand(command)
        else:
            h.ribbon(command)

    open_dialog.done, open_dialog.done_what = lambda: dialog() is not None, "the dialog of %s" % command
    return open_dialog


def opened_quietly():
    now = (keep["count"], keep["ran"])
    h.check("opening it with nothing picked computed nothing", now == keep["opened"], (keep["opened"], now, keep.get("who")))


def closes(how, what):
    def close_dialog():
        keep["before"] = (keep["count"], keep["ran"])
        h.press(QtCore.Qt.Key_Escape) if how == "Esc" else h.task_button(how)

    close_dialog.done, close_dialog.done_what = lambda: dialog() is None, "%s closed by %s" % (what, how)

    def nothing_computed():
        now = (keep["count"], keep["ran"])
        h.check("%s, %s: the design is not computed again" % (what, how), now == keep["before"], (keep["before"], now, keep.get("who")))

    return [close_dialog, nothing_computed]


def give():
    k.drop_look("Oak", V(20, 15, 10))
    h.check("the body has the look", key() == "Oak", key())


def old_look():
    h.check("Cancel: the look from before", key() is None, key())


def new_look():
    h.check("OK: the look is there", key() == "Oak", key())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


new_look.done, new_look.done_what = lambda: key() is None, "one Undo takes the look away"


class Listed:
    """The bodies module as the dialog sees it: how often does it ask for the list of bodies?"""

    def __init__(self, bodies):
        self.bodies, self.times = bodies, 0

    def __getattr__(self, name):
        self.times += name == "solid_bodies"
        return getattr(self.bodies, name)


def weigh_in_pieces():
    """The masses of a big design come a few at a time: here each turn weighs one body."""
    from fission180 import material_ui

    keep["weigh"], material_ui.WEIGH_S = material_ui.WEIGH_S, -1.0
    Gui.runCommand("Fission180_PhysicalMaterial")
    said = dialog().masses.text()
    h.check("the dialog is there before every mass is", "more: being worked out" in said, said)
    keep["bodies"], material_ui.bodies = material_ui.bodies, Listed(material_ui.bodies)


def weighed():
    said = dialog().masses.text() if dialog() is not None else ""
    return said.count(" g (") + said.count(" kg (") == 2 and "worked out" not in said


weigh_in_pieces.done, weigh_in_pieces.done_what = weighed, "both masses"


def listed_once():
    from fission180 import material_ui

    times, material_ui.bodies = material_ui.bodies.times, keep["bodies"]
    h.check("the bodies are not listed again for each piece", times == 0, times)


def end():
    from fission180 import material_ui

    material_ui.WEIGH_S = keep["weigh"]
    App.removeDocumentObserver(keep["watch"])
    h.expect_no_errors("dialogs closed without a change")


steps = [make] + ws.leg("menu_design", lambda: ws.menu("design"), "design")
for button in ("Cancel", "Esc", "OK"):
    steps += [opens("menu")] + closes(button, "Appearance")
steps += [opens("menu"), give] + closes("Cancel", "Appearance with a look given") + [old_look]
steps += [opens("menu"), give] + closes("OK", "Appearance with a look given") + [new_look]
for name in OTHERS:
    quiet = [opened_quietly] if name in ("Fission180_PhysicalMaterial", "Fission180_Move") else []
    steps += [opens(name)] + quiet + closes("Cancel", name[11:])
steps += [weigh_in_pieces, listed_once] + closes("Cancel", "Physical Material")
steps += ws.leg("menu_render", lambda: ws.menu("render"), "render")
steps += [opens("Appearance")] + closes("Cancel", "Appearance in Render")
from fission180 import render  # noqa: E402

if render.problem():
    steps += [lambda: h.note("skipped", "Scene Settings (greyed: there is no renderer)")]
else:
    steps += [opens("Scene Settings")] + closes("Cancel", "Scene Settings")
steps += [end]

h.run("dialog_cancel", steps, paced_by="state")
