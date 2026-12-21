# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Remove with a sketch selected takes nothing away, and Mirror talks of mirroring.

  A  The loose sketch of the block selected, Remove: the block stays, the Remove dialog asks for
     bodies (it took the whole block away). Cancel. The timeline step Extrude selected: the same.
  B  A face of the block selected, Remove: the block goes, one Undo brings it back.
  C  Mirror with nothing selected, Enter: "Select the bodies to mirror", not "to pattern"."""

import FreeCADGui as Gui

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    sweep.build()


def run(command, label):
    from fission180 import ribbon_ui

    ribbon_ui.run((command, None), label)
    h.settle(label)


def removes():
    return [o.Name for o in t.doc().Objects if o.Name.startswith("Remove")]


def panel_title():
    from fission180 import taskui

    return getattr(taskui.current(), "title", None)


def asks(name):
    def step():
        doc = t.doc()
        obj = doc.getObject(sweep.s["sketch"]) if name == "sketch" else doc.getObject("Extrude")
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(obj)
        run("Fission180_Remove", "Remove")
        h.check("%s selected: nothing is removed" % name, not removes(), removes())
        h.check("%s selected: Remove asks for bodies" % name, panel_title() == "Remove", panel_title())
        if panel_title():
            h.task_button("Cancel")

    step.__name__ = "asks_%s" % name
    return step


def face():
    sweep.select("face")
    steps = t.doc().UndoCount
    run("Fission180_Remove", "Remove")
    h.check("a face selected: its body is removed", len(removes()) == 1, removes())
    h.check("...in one undo step", t.doc().UndoCount == steps + 1)
    t.ctrl("Z")
    h.settle("the undo")
    h.check("Undo brings it back", not removes(), removes())


def mirror():
    from fission180 import taskui

    Gui.Selection.clearSelection()
    run("Fission180_Mirror", "Mirror")
    sweep._key("enter")
    h.settle("Enter")
    text = taskui.current().message.text()
    h.check("Mirror asks for what to mirror", "to mirror" in text and "pattern" not in text, text)
    h.task_button("Cancel")


h.run(
    "wrong_selection_remove",
    [setup, asks("sketch"), asks("step"), face, mirror],
    paced_by="state",
)
