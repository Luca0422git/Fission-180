# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillet and Chamfer in an assembly whose top component has no solid of its own (2026-12-29: the
dialog opened and said "Make a solid first"; no click on any edge was ever taken): the first click
on an edge moves the dialog to the body it is on, OK puts the step into that body, and the others are
as they were. Two components with a block of 40 x 30 x 10 each; the top has a body with a sketch
only. Real input."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h

V = App.Vector
FULL = 12000.0
s = {}


def setup():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("FromTheTop")
    top = doc.addObject("PartDesign::Body", "Top")
    top.newObject("Sketcher::SketchObject", "Lines")
    for name, x in (("First", 0), ("Second", 60)):
        part = components.new_component(doc, name)
        body = doc.addObject("PartDesign::Body", name + "Body")
        part.addObject(body)
        box = body.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        part.Placement.Base = V(x, 0, 0)
        s[name] = body
    doc.recompute()
    components.activate_body(top)
    h.fit()


def fillet():
    h.press("f")


def pick():
    p = b.blend_panel()
    if h.check("the dialog opens, and says nothing is wrong", p is not None and "solid first" not in p.message.text(), p and p.message.text()):
        h.click_edge(V(80, 0, 10))


def picked():
    p = b.blend_panel()
    h.check("the clicked edge is taken", p is not None and len(p.refs) == 1, p and p.refs)
    h.check("on the body it is on", p is not None and p.body is s["Second"], p and p.body.Label)
    b.type_into(p.radius.widget, "2")


def shown():
    h.check("an arrow", len(b.blend_panel().arrows) == 1)
    h.task_button("OK")


def after():
    want = FULL - 40 * b.spandrel(2)
    h.check("the clicked block is round", cs.near(cs.volume(s["Second"]), want), (cs.volume(s["Second"]), want))
    h.check("the other one is as it was", cs.near(cs.volume(s["First"]), FULL), cs.volume(s["First"]))


h.run("fillet_from_the_top", [setup, fillet, pick, picked, shown, after], paced_by="state")
