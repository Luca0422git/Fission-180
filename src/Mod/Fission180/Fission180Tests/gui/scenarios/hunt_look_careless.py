# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every look and INSPECT command used carelessly (bug hunt 2026-12-21). For each of Appearance,
Texture Map Controls, Physical Material, Decal, Component Color Swatch, Measure, Interference,
Section Analysis, Center of Mass and the eight surface analyses:

  N  no design open: nothing opens, no pop-up
  E  an empty design: started, OK with nothing picked, Esc: the design as it was
  B  a box: started twice, OK with nothing picked, Esc; what was kept (Center of Mass needs no
     pick) undone: the box, the steps and the undo list as they were
  S  the box's top face selected first; started; the next command of the list started over it
     (the first one is kept when it was complete); Esc; that undone: as they were
  U  started on the box, Undo inside the dialog (the last step before it stays: the dialog is
     what is undone), Esc
  C  started and the design closed: the dialog goes with it, no pop-up
and never an error or a warning (the harness checks after every step).
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
COMMANDS = [
    "Appearance",
    "TextureMapControls",
    "PhysicalMaterial",
    "Decal",
    "ComponentColorSwatch",
    "Measure",
    "Interference",
    "SectionAnalysis",
    "CenterOfMass",
    "ZebraAnalysis",
    "DraftAnalysis",
    "CurvatureCombAnalysis",
    "CurvatureMapAnalysis",
    "IsocurveAnalysis",
    "AccessibilityAnalysis",
    "MinimumRadiusAnalysis",
    "EnvironmentMapAnalysis",
]
st = {}


def state():
    doc = App.ActiveDocument
    if doc is None:
        return None
    return (sorted(o.Name for o in doc.Objects), list(doc.UndoNames), h.solid_volume())


def run(name):
    def step():
        Gui.runCommand("Fission180_" + name)

    step.__name__ = "run_" + name
    return step


def press_ok():
    """OK, when the dialog has one it can be pressed."""
    from PySide import QtWidgets

    from fission180 import taskui

    if not Gui.Control.activeDialog() or taskui.current() is None:
        return
    for button in Gui.getMainWindow().findChildren(QtWidgets.QPushButton):
        if button.isVisible() and button.isEnabled() and button.text().replace("&", "") == "OK":
            button.click()
            return


def escape():
    if Gui.Control.activeDialog():
        ins.press_escape()


def quiet(where):
    def step():
        h.check("%s: no pop-up" % where, not h.popups(), h.popups())
        h.close_popups()

    return step


def as_it_was(where, undo=False):
    """undo: what the dialogs kept is undone first (a command started over a finished dialog
    keeps it, as in Fusion: a Center of Mass needs no pick, the face picked before was enough
    for the others), at most the two of the step."""

    def step():
        h.check("%s: no dialog left" % where, not Gui.Control.activeDialog())
        if undo:
            doc = App.ActiveDocument
            for _ in range(2):
                if len(doc.UndoNames) > len(st["before"][1]):
                    doc.undo()
        now = state()
        h.check("%s: the design as it was" % where, now == st["before"], (st["before"], now))
        h.check("%s: no pop-up" % where, not h.popups(), h.popups())
        h.close_popups()
        st["before"] = now

    return step


def no_design():
    from fission180 import decal_ui

    decal_ui.FILE_PICKER = lambda _what: ""  # Decal asks for a picture: Cancel
    Gui.activateWorkbench("Fission180Workbench")
    for name in list(App.listDocuments()):
        App.closeDocument(name)


def nothing_open(name):
    def step():
        h.check("N %s: no dialog without a design" % name, not Gui.Control.activeDialog())
        h.check("N %s: no design made" % name, not App.listDocuments(), list(App.listDocuments()))
        h.check("N %s: no pop-up" % name, not h.popups(), h.popups())
        h.close_popups()

    return step


def empty_design():
    App.newDocument("Empty")
    st["before"] = state()


def box_design():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    doc = App.newDocument("Box")
    doc.UndoMode = 1
    doc.openTransaction("Box")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    doc.commitTransaction()
    h.fit()
    st["before"] = state()


def pick_top():
    h.fit()
    h.click_empty()
    h.click(V(20, 15, 10))


def undo_inside():
    if Gui.Control.activeDialog():
        ins.undo()


def close_design():
    App.closeDocument(App.ActiveDocument.Name)


def closed(name):
    def step():
        h.check("C %s: its dialog went with the design" % name, not Gui.Control.activeDialog())
        h.check("C %s: no pop-up" % name, not h.popups(), h.popups())
        h.close_popups()

    return step


steps = [no_design]
for name in COMMANDS:
    steps += [run(name), nothing_open(name)]
steps += [empty_design]
for name in COMMANDS:
    steps += [run(name), press_ok, quiet("E " + name), escape, escape, as_it_was("E " + name)]
steps += [box_design]
for name in COMMANDS:
    steps += [run(name), run(name), press_ok, quiet("B " + name), escape, escape]
    steps += [as_it_was("B " + name, undo=True)]
for name, other in zip(COMMANDS, COMMANDS[1:] + COMMANDS[:1]):
    steps += [pick_top, run(name), run(other), escape, escape]
    steps += [as_it_was("S %s then %s" % (name, other), undo=True)]
for name in COMMANDS:
    steps += [run(name), undo_inside, escape, as_it_was("U " + name)]
for name in COMMANDS:
    steps += [box_design, run(name), close_design, closed(name)]

h.run("hunt_look_careless", steps, paced_by="state")
