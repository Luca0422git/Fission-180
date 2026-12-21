# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chamfer and Fillet on the rim of a tapped hole with a modeled thread, real input (the bug hunt
of 2026-12-21: no such rim took a bevel or a round at any size; fillet_robust._under_threads).

A block 40 x 30 x 15 with one M8 hole, Modeled, in the middle of its top. MODIFY > Chamfer, a
click on the rim where the thread runs out (a short edge the groove made): 0.8 typed, no
complaint, OK: one step, one valid solid, less material; Ctrl+Z (the block with its hole
as it was). Then 40 typed for a Fillet on the same rim: it stops at
a size that fits, says so, and Cancel leaves the part alone.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
HIGH = 15.0


def volume():
    return h.body().Shape.Volume


def rim_edges():
    """[(length, middle)] of the hole's rim, the longest first."""
    found = []
    for edge in h.body().Shape.Edges:
        box = edge.BoundBox
        if box.ZMin > HIGH - 1e-6 and box.XMin > 10 and box.XMax < 30:
            middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            found.append((edge.Length, middle))
    return sorted(found, key=lambda one: -one[0])


def panel():
    return b.blend_panel()


def says(p):
    return p.message.text() if p is not None else "no dialog"


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def setup():
    from fission180 import hole

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("TappedRim")
    part = doc.addObject("Part::Feature", "Block")
    part.Shape = Part.makeBox(40, 30, HIGH)
    body = doc.addObject("PartDesign::Body", "Body")
    body.BaseFeature = part
    doc.recompute()
    faces = body.Tip.Shape.Faces
    top = [i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.z - HIGH) < 1e-6][0]
    options = dict(tap_type="tapped", modeled=True, size="8", designation="M8x1.25", depth=10.0)
    hole.make_single(body, body.Tip, "Face%d" % top, V(20, 15, HIGH), options)
    doc.recompute()
    h.fit()
    s["holed"] = volume()
    h.check("a block with a modeled M8 hole", h.body().Shape.isValid() and len(rim_edges()) >= 3)


setup.timeout_s = 90


def chamfer():
    Gui.Selection.clearSelection()
    h.ribbon("Chamfer")


def pick_rim():
    h.click_edge(rim_edges()[0][1])


def type_size():
    p = panel()
    h.check("Chamfer has the rim's edge", p is not None and len(p.refs) == 1, p and p.refs)
    if p is not None:
        ui.type_into(p.fields["distance"].widget, "0.8")


type_size.timeout_s = 90


def ready():
    p = panel()
    h.check("0.8 mm: no complaint", says(p) == "", says(p))
    h.check("0.8 mm: not held at a smaller size", note(p) == "", note(p))
    h.shot("chamfer")
    h.task_button("OK")


ready.timeout_s = 90


def made():
    s["beveled"] = volume()
    shape = h.body().Shape
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    # (the plain hole's bevel is 14.6 mm3; the grooves had taken some of it already)
    taken = s["holed"] - s["beveled"]
    h.check("the rim is bevelled", 4.0 < taken < 14.6, taken)
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("Ctrl+Z: the hole as it was", abs(volume() - s["holed"]) < 1e-6, volume())


def fillet():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def type_far():
    p = panel()
    h.check("Fillet has the rim's edge", p is not None and len(p.refs) == 1, p and p.refs)
    if p is not None:
        ui.type_into(p.fields["radius"].widget, "40")


type_far.timeout_s = 120


def held():
    p = panel()
    h.check("40 mm: held at a size that fits", "does not fit: limited to" in note(p), note(p))
    h.check("40 mm: no error left", says(p) == "", says(p))
    h.task_button("Cancel")


held.timeout_s = 60


def cancelled():
    h.check("Cancel: the part as it was", abs(volume() - s["holed"]) < 1e-6, volume())


h.run(
    "fillet_tapped_rim",
    [setup, chamfer, pick_rim, type_size, ready, made, undone]
    + [fillet, pick_rim, type_far, held, cancelled],
    paced_by="state",
)
