# SPDX-License-Identifier: LGPL-2.1-or-later
"""A component's body selected first, then a command that takes it and waits for another pick
on the same part: the first click counts.

The Lid's body (in a component, the design itself active) selected as its browser row does it:
Mirror, one click on the Lid's side face: it is the mirror plane. Rectangular Pattern, one click
on the Lid's front edge: it is Direction 1. Joint Origin, one click on the top face: it has its
place. (FreeCAD takes a click on a part whose body is selected for the component: Create Sketch
refused the face, see sketch_undo_too_far.)"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
s = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    sweep.build()


def start(command, label):
    def step():
        from fission180 import ribbon_ui

        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(t.doc().getObject(sweep.s["lid"]))
        ribbon_ui.run((command, None), label)
        h.settle(label)
        s["before"] = message()

    step.__name__ = "start %s" % label
    return step


def message():
    from fission180 import taskui

    panel = taskui.current()
    return {
        "waiting": getattr(panel, "waiting", None),
        "message": panel.message.text() if panel is not None else None,
        "active": getattr(panel, "active", None),
    }


def click(point, edge=False):
    def step():
        (h.click_edge if edge else h.click)(point)

    step.__name__ = "click %s" % (tuple(point),)
    return step


def moved_on(label):
    def step():
        now = message()
        h.check("%s: the click was taken" % label, now != s["before"], (s["before"], now))
        h.shot(label)
        h.task_button("Cancel")

    step.__name__ = "after %s" % label
    return step


h.run(
    "pick_after_body_selected",
    [
        setup,
        start("Fission180_Mirror", "Mirror"),
        click(V(40, 60, 2.5)),
        moved_on("Mirror"),
        start("Fission180_RectangularPattern", "Rectangular Pattern"),
        click(V(20, 50, 5), edge=True),
        moved_on("Rectangular Pattern"),
        start("Fission180_JointOrigin", "Joint Origin"),
        click(V(20, 60, 5)),
        moved_on("Joint Origin"),
    ],
    paced_by="state",
)
