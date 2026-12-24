# SPDX-License-Identifier: LGPL-2.1-or-later
"""A finished form is drawn finely enough for a smooth gloss (display_detail.FORMS), any other body as before. A design
saved by 0.1.0-beta.6.0, which drew it coarser, is opened: drawn finely too, and it does not count as changed: no star,
nothing to undo. A detail the user chose wins; Adaptive brings the fine one back."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from fission180 import bodies, display_detail, form
from fission180 import form_cage as fc
from Fission180Tests.gui import harness as h

state = {}


def detail(name):
    body = next(b for b in bodies.list_bodies(App.getDocument(state["doc"])) if b.Name == name)
    return {(round(v.Deviation, 4), round(float(v.AngularDeflection), 2)) for v in display_detail._views(body)}


def triangles(name):
    from pivy import coin

    counted = coin.SoGetPrimitiveCountAction()
    counted.apply(App.getDocument(state["doc"]).getObject(name).ViewObject.RootNode)
    return counted.getTriangleCount()


def make():
    Gui.activateWorkbench("Fission180Workbench")
    state["other"] = App.newDocument("Other").Name
    doc = App.newDocument("FormGloss")
    state["doc"] = doc.Name
    made = form.make(doc, [("Pebble", None, fc.box(60, 40, 30, (3, 2, 2)))])
    state["form"] = bodies.body_of(made[0]).Name
    plain = doc.addObject("PartDesign::Body", "Plain")
    ball = plain.newObject("PartDesign::AdditiveSphere", "Ball")
    ball.Radius = 20
    plain.Tip = ball
    doc.recompute()
    state["plain"] = plain.Name


def fine():
    h.check("the form is drawn finely", detail(state["form"]) == {(0.05, 15.0)}, detail(state["form"]))
    h.check("another body as FreeCAD does", detail(state["plain"]) == {display_detail.adaptive()}, detail(state["plain"]))
    state["fine"] = triangles(state["form"])


def save_as_before():
    """As 0.1.0-beta.6.0 left it in the file."""
    doc = App.getDocument(state["doc"])
    display_detail._show(doc.getObject(state["form"]), display_detail.adaptive())
    h.check("coarser before", triangles(state["form"]) < 0.7 * state["fine"], (triangles(state["form"]), state["fine"]))
    state["path"] = os.path.join(tempfile.mkdtemp(), "FormGloss.FCStd")
    doc.saveAs(state["path"])
    App.closeDocument(doc.Name)


def open_it():
    state["doc"] = App.openDocument(state["path"]).Name


def opened():
    doc = App.getDocument(state["doc"])
    h.check("finely after opening", detail(state["form"]) == {(0.05, 15.0)}, detail(state["form"]))
    h.check("the design does not count as changed", not Gui.getDocument(doc.Name).Modified)
    h.check("nothing to undo", not doc.UndoNames, doc.UndoNames)


def choose(level):
    def step():
        display_detail.set_detail([App.getDocument(state["doc"]).getObject(state["form"])], level)
    return step


def chosen(values):
    def step():
        h.check("drawn as chosen", detail(state["form"]) == {values}, detail(state["form"]))
    return step


h.run("form_reopened", [
    make, fine, save_as_before, open_it, opened,
    choose("low"), chosen(display_detail.FIXED["low"]), choose("adaptive"), chosen(display_detail.FORMS[0][1]),
], paced_by="state")  # fmt: skip
