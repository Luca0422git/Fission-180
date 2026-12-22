# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Draft about a construction plane that was made in another part, real input.

Part A: a block of 40 x 30 x 20. Part B, in its own component 70 to the right and turned a
quarter round the X axis: a plate 6 high with an offset plane 9 above it, so the plane lies at
z = 15 in the design (at y = 15 in part B's own numbers). Until 2026-12-22 the click on the plane
was passed over without a word, and the AI's Draft on it read B's numbers as if they were A's.

The plane, the block's front face, 5 degrees, OK. By hand: the front turns about z = 15, thicker
below it and thinner above, 40 tan 5 (15 x 15 / 2 - 5 x 5 / 2) = 349.9546 more than 24000. A
double click in the timeline reads the plane back; Cancel; Ctrl+Z once: the block as it was."""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
S = {}
BLOCK = 40.0 * 30 * 20
DRAFTED = BLOCK + 40 * math.tan(math.radians(5)) * (15**2 / 2.0 - 5**2 / 2.0)


def panel():
    return sd.draft_panel()


def volume():
    return S["a"].Shape.Volume


def _part(doc, name, box, place):
    body = doc.addObject("PartDesign::Body", name)
    solid = body.newObject("PartDesign::Feature", name + "Solid")
    solid.Shape = box
    body.Tip = solid
    component = doc.addObject("App::Part", name + "Component")
    component.addObject(body)
    component.Placement = place
    doc.recompute()
    return body, solid


def setup():
    from fission180 import bodies, construct

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("DraftOtherPart")
    S["a"], _solid = _part(doc, "Block", Part.makeBox(40, 30, 20), App.Placement())
    # (its own x, y, z show as x, -z, y of the design)
    turned = App.Placement(V(70, 30, 0), App.Rotation(V(1, 0, 0), 90))
    plate, solid = _part(doc, "Plate", Part.makeBox(20, 6, 20), turned)
    top = [
        "Face%d" % i for i, f in enumerate(solid.Shape.Faces, 1) if abs(f.CenterOfMass.y - 6) < 1e-6
    ]
    S["plane"] = construct.make(plate, "OffsetPlane", [(solid, top[0])], {"distance": 9})
    doc.recompute()
    bodies.set_active_body(S["a"])
    h.fit()


def start():
    sd.modify_menu("Draft")


def pick_plane():
    p = panel()
    if h.check("Draft waits for the pull direction", p is not None and p.active == "plane"):
        h.click(V(80, 20, 15))


def pick_front():
    p = panel()
    h.check("the other part's plane is taken", p.plane_ref == (S["plane"], ""), p.plane_ref)
    h.click(V(20, 0, 8))


def angle():
    p = panel()
    h.check("the front face is picked", len(p.names()) == 1, p.names())
    h.check("no red text", not p.error, p.error)
    sd.type_into(p.angle.widget, "5")


def turned():
    h.check("the preview turns about the plane", sd.close(volume(), DRAFTED), (volume(), DRAFTED))
    h.shot("draft_other_part")
    h.task_button("OK")


def made():
    h.check("OK closes it", panel() is None)
    h.check("the block, drafted", sd.close(volume(), DRAFTED), (volume(), DRAFTED))
    h.check("a sound solid", S["a"].Shape.isValid() and len(S["a"].Shape.Solids) == 1)
    sd.timeline_double_click("Draft 1")


def edited():
    p = panel()
    if h.check("a double click opens it", p is not None):
        h.check("on the same plane", p.plane_ref == (S["plane"], ""), p.plane_ref)
        h.task_button("Cancel")


def cancelled():
    h.check("Cancel closes it", panel() is None)
    h.check("the draft stays", sd.close(volume(), DRAFTED), volume())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("one Ctrl+Z: the block as it was", sd.close(volume(), BLOCK), volume())
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())
    sd.no_popups("Draft")


h.run(
    "draft_other_part",
    [setup, start, pick_plane, pick_front, angle, turned, made, edited, cancelled, undone],
    paced_by="state",
)
