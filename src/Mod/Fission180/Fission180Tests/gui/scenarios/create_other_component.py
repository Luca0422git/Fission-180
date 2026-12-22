# SPDX-License-Identifier: LGPL-2.1-or-later
"""A new, empty component is active and the sketches in view belong to the design itself (the bug
hunt of 2026-12-21, features-create): Revolve, Sweep, Loft and Pipe open and take them, as Extrude
does. They said "needs a sketch: use Create Sketch first" with the sketch in plain view.

C1  Each of the four opens from the CREATE menu.
C2  Revolve: the one area in view is picked by itself, its axis is clicked, OK makes it (a square of 20 x 10 beside its
    own side: a cylinder of radius 20, 10 high).
"""
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input

V = App.Vector


def dialog():
    from fission180 import taskui

    return taskui.current() if Gui.Control.activeDialog() else None


def setup():
    from fission180 import commands, components, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Other")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    area = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(area, 0, 0, 20, 10)
    path = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    path.addGeometry(Part.LineSegment(V(30, 0, 0), V(30, 20, 0)), False)
    doc.recompute()
    commands.keep_made_body(doc)
    components.set_active(components.new_component(doc), doc)
    Gui.Selection.clearSelection()
    h.fit()
    h.check("the active component has no body", commands.find_body() is None)


def opens(name):
    def step():
        h.click_empty()
        sketch_input.menu_item("CREATE", name)

    step.__name__ = "open_%s" % name.lower()
    step.done = lambda: dialog() is not None
    step.done_what = "the %s dialog is open" % name
    return step


def cancel():
    h.check("C1 the dialog is open", dialog() is not None)
    h.task_button("Cancel")


cancel.done = lambda: dialog() is None
cancel.done_what = "the dialog is closed"


def profile():
    p = dialog()
    h.check("C2 the one area in view is picked by itself", len(p.profiles) == 1, p.profiles)
    h.check("C2 nothing to complain about", p.message.text() == "", p.message.text())


def axis():
    h.click(V(0, 5, 0))


axis.done = lambda: dialog().axis is not None and dialog().target is not None
axis.done_what = "the axis is picked and the revolve is shown"


def made():
    p = dialog()
    volume = p.target.Shape.Volume
    want = math.pi * 400 * 10
    h.check("C2 the revolve is right", abs(volume - want) < 1e-2, (volume, want))
    h.task_button("OK")


made.done = lambda: dialog() is None
made.done_what = "the dialog is closed"


def end():
    steps = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Revolution"]
    h.check("C2 the revolve is made", len(steps) == 1 and steps[0].isValid(), steps)


h.run(
    "create_other_component",
    [setup, opens("Sweep"), cancel, opens("Loft"), cancel, opens("Pipe"), cancel]
    + [opens("Revolve"), profile, axis, made, end],
    paced_by="state",
)
