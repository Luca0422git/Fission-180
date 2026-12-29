# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture of the design asks for no other picture: with a dialog's arrow or the origin's squares on show,
Coin wrote into a node of theirs each time it drew it, so the 3D view drew without a pause (seen on a big
assembly, where each picture takes a while, 2026-12-28). Counted: what tells the view, while it
is drawn, that something in the scene changed.

By hand: none may, whichever dialog is open."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

SHOWN = [
    ("nothing open", None, None),
    ("Extrude's arrow", "Fission180_Extrude", "Face6"),
    ("Section Analysis' squares", "Fission180_SectionAnalysis", None),
    ("Section Analysis' handles", "Fission180_SectionAnalysis", "Face6"),
    ("Move's handles", "Fission180_Move", "Face6"),
    ("Press Pull's arrow", "Fission180_PressPull", "Face6"),
]


def told_while_drawn(times=3):
    """(pictures drawn, changes the scene told of while they were)."""
    from pivy import coin

    drawn, told = [0], [0]
    widget = h.gl_widget()

    def changed(*_):
        told[0] += 1

    sensor = coin.SoNodeSensor(changed, None)
    sensor.setPriority(0)  # (told at once, not when the program next has nothing to do)
    sensor.attach(h.view().getSceneGraph())
    try:
        for _ in range(times):
            widget.repaint()
            drawn[0] += 1
    finally:
        sensor.detach()
    return drawn[0], told[0]


def design():
    doc = App.newDocument("Rest")
    doc.addObject("Part::Box", "Block")
    doc.recompute()
    h.fit()


def step(name, command, face):
    def look():
        from fission180 import taskui

        Gui.Selection.clearSelection()
        if face:
            Gui.Selection.addSelection("Rest", "Block", face)
        if command:
            Gui.runCommand(command)
        h.settle("the dialog to be there")
        panel = taskui.current()
        h.check("%s: (its dialog is open)" % name, (panel is not None) == bool(command), panel)
        drawn, told = told_while_drawn()
        h.check("%s: a picture asks for no other" % name, drawn == 3 and told == 0, (drawn, told))
        if panel is not None:
            panel.reject()
        h.settle("the dialog to close")

    look.__name__ = "look_" + "".join(c if c.isalnum() else "_" for c in name.lower())
    return look


h.run("view_rest", [design] + [step(*one) for one in SHOWN], paced_by="state")
