# SPDX-License-Identifier: LGPL-2.1-or-later
"""A painted face stays painted on the screen while the part changes under it (bug hunt
2026-12-21; the matching itself: Fission180Tests/headless/look_inspect_hunt_check.py G, K).

A box 40 x 30 x 10, its top given a red look with the Appearance command's own functions; the
colours are read from the screen.

  A  red on the top, the front as before
  B  a hole 12 wide through the middle of the top: still red round it (it went grey)
  C  Ctrl+Z, Ctrl+Y: red each time
  D  the box made 20 high (Change of its first step): the new top is red
  E  saved, closed, opened: red; made 12 high there: red
"""

import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins
from Fission180Tests.gui import looks_steps as k

V = App.Vector
RED = (0.9, 0.05, 0.05)


def doc():
    return App.ActiveDocument


def new_design():
    s.new_design("FaceLooks")()
    from fission180 import appearance

    d = doc()
    d.openTransaction("Box")
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    d.recompute()
    d.commitTransaction()
    d.openTransaction("Appearance")
    top = [i for i, f in enumerate(box.Shape.Faces, 1) if f.CenterOfMass.z > 9.99][0]
    appearance.set_faces(body, box, ["Face%d" % top], appearance.custom(RED))
    d.commitTransaction()
    d.recompute()
    appearance.sync(d)
    h.fit()


def top_is_red(what, height):
    def check():
        h.click_empty()
        h.fit()
        top = k.screen_rgb(V(6, 6, height))
        h.check("%s: the top is red on the screen" % what, k.hue_like(top, RED), top)
        front = k.screen_rgb(V(20, 0, height / 2.0))
        h.check("%s: the front is not" % what, not k.hue_like(front, RED), front)

    return check


def hole():
    d = doc()
    d.openTransaction("Hole")
    body = d.getObject("Body")
    cut = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
    cut.Radius, cut.Height, cut.Placement.Base = 6, 60, V(20, 15, -5)
    d.recompute()
    d.commitTransaction()


def undo():
    ins.undo()


def redo():
    ins.redo()


def height(value):
    def step():
        d = doc()
        d.openTransaction("Edit")
        d.getObject("Box").Height = value
        d.recompute()
        d.commitTransaction()

    return step


def reopen():
    path = os.path.join(h.OUT_DIR, "hunt_face_looks.FCStd")
    doc().saveAs(path)
    App.closeDocument(doc().Name)
    App.openDocument(path)


h.run(
    "hunt_face_looks",
    [
        new_design,
        top_is_red("A painted", 10),
        hole,
        top_is_red("B a hole through it", 10),
        undo,
        top_is_red("C undone", 10),
        redo,
        top_is_red("C redone", 10),
        height(20),
        top_is_red("D made taller", 20),
        reopen,
        top_is_red("E opened again", 20),
        height(12),
        top_is_red("E changed there", 12),
    ],
    paced_by="state",
)
