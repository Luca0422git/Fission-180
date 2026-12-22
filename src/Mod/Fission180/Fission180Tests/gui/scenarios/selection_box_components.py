# SPDX-License-Identifier: LGPL-2.1-or-later
"""The selection box in an assembly, real drags: a component holding a loose solid (an imported
part, 20 x 20 x 10) and a body (10 x 10 x 10, 30 to the right), moved 60 along Y.

A  a window round where they stand takes the faces and edges of both: 2 x (6 + 12) = 36 with
   Select Through on (Fusion's default). The loose solid was left out, and the body was looked
   for where it had been modelled.
B  a window round the empty place where they were modelled takes nothing.
C  with the component hidden, the window round them takes nothing."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as si

V = App.Vector
st = {}


def corners(y):
    return [V(x, y + dy, z) for x in (0, 40) for dy in (0, 20) for z in (0, 10)]


def picked():
    """{part: the faces and edges of it that are selected}."""
    return {s.ObjectName: list(s.SubElementNames) for s in Gui.Selection.getSelectionEx()}


def parts():
    from fission180 import components

    doc = App.newDocument("BoxAssembly")
    holder = components.new_component(doc, "Holder")
    loose = doc.addObject("Part::Box", "Loose")
    loose.Length, loose.Width, loose.Height = 20, 20, 10
    holder.addObject(loose)
    body = doc.addObject("PartDesign::Body", "Body")
    holder.addObject(body)
    cube = body.newObject("PartDesign::AdditiveBox", "Cube")
    cube.Length, cube.Width, cube.Height = 10, 10, 10
    body.Placement.Base = V(30, 0, 0)
    holder.Placement.Base = V(0, 60, 0)
    doc.recompute()
    st["holder"] = holder.Name
    h.fit()
    view = h.view()
    camera = view.getCameraNode()
    camera.height.setValue(camera.height.getValue() * 3.0)  # (room for the empty place too)
    h.view_drawn()


def a_window():
    h.check("Select Through is on (Fusion's default)", si.selection_ui().select_through())
    si.box_around(corners(60), margin=8)


a_window.done = lambda: len(picked()) == 2
a_window.done_what = "the window to take both parts"


def a_check():
    found = {k: len(v) for k, v in picked().items()}
    h.check("A 6 faces and 12 edges of each", sorted(found.values()) == [18, 18], found)
    h.check("A the loose solid is one of them", "Loose" in found, found)
    h.shot("1-both")
    Gui.Selection.clearSelection()


def b_window():
    si.box_around(corners(0), margin=8)


def b_check():
    h.check("B nothing where they were modelled", not picked(), picked())
    App.ActiveDocument.getObject(st["holder"]).ViewObject.Visibility = False


def c_window():
    si.box_around(corners(60), margin=8)


def c_check():
    h.check("C nothing of a hidden component", not picked(), picked())


h.run(
    "selection_box_components",
    [parts, a_window, a_check, b_window, b_check, c_window, c_check],
    paced_by="state",
)
