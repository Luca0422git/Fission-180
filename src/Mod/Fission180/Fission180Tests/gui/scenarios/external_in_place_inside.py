# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edit In Place of a design that has a component inside (2026-12-22, two of the parity night's
branches together): while Wheel is edited in place, its Hub is one row in the browser (the hidden
copy's row is not listed as well), and after Finish Edit In Place Wheel shows both bodies again.

Real input: the browser's right-click menu."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t


def cart():
    return App.getDocument("Cart") if "Cart" in App.listDocuments() else None


def wheel():
    return x.comp("Wheel", cart())


def bar():
    from fission180 import edit_in_place_ui

    return edit_in_place_ui.bar()


def bar_shown():
    return bar() is not None


def bar_gone():
    return bar() is None


def hubs():
    return [label for label in t.labels() if label.startswith("Hub")]


def volumes():
    from fission180 import design_insert

    found = [design_insert.copy_body(f) for f in design_insert.copy_features(wheel())]
    return sorted(round(b.Shape.Volume, 3) for b in found if b is not None)


def setup():
    from fission180 import components, design_insert

    Gui.activateWorkbench("Fission180Workbench")
    folder = tempfile.mkdtemp(prefix="fission180-eipi-")
    made = App.newDocument("Wheel")
    hub = components.new_component(made, "Hub")
    for name, holder, size in (("Rim", None, 10), ("Core", hub, 5)):
        body = components.new_body_in(made, holder, name)
        box = made.addObject("PartDesign::AdditiveBox", name + "Box")
        body.addObject(box)
        box.Length = box.Width = box.Height = size
    hub.Placement = App.Placement(App.Vector(0, 0, 20), App.Rotation())
    made.recompute()
    made.saveAs(os.path.join(folder, "Wheel.FCStd"))
    doc = App.newDocument("Cart")
    doc.saveAs(os.path.join(folder, "Cart.FCStd"))
    design_insert.insert_linked(doc, made, None)
    doc.recompute()
    doc.save()
    path = doc.FileName
    for name in list(App.listDocuments()):  # (opened again: Wheel is read only for its links)
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    App.openDocument(path)
    h.fit()


def start():
    h.check("both bodies of Wheel are here", volumes() == [125, 1000], volumes())
    t.row_menu("Wheel", "Edit In Place")


start.done = bar_shown
start.done_what = "the Edit In Place bar"


def editing():
    h.check("one Hub in the browser while Wheel is edited", len(hubs()) == 1, t.labels())
    h.shot("1-in-place")
    t.row_menu("Wheel", "Finish Edit In Place")


editing.done = bar_gone
editing.done_what = "the bar to go after Finish Edit In Place"


def finished():
    h.check("both bodies are back", volumes() == [125, 1000], volumes())
    h.check("one Hub in the browser after", len(hubs()) == 1, t.labels())
    h.shot("2-finished")


def cleanup():
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)


h.run("external_in_place_inside", [setup, start, editing, finished, cleanup], paced_by="state")
