# SPDX-License-Identifier: LGPL-2.1-or-later
"""Full Round Fillet beyond a straight rib (gap G-45), only real input: the top of a curved rib,
the four joined faces round a slotted link by one click, and a fin that gets thinner. Undo is one
step, Cancel leaves nothing, the step opens again from the timeline with its picks, follows an
earlier change, and survives save and open.

Part A (Body, a sketch extruded 15): a quarter ring, walls at radius 20 and 24.
Part B (a sketch extruded 4): a slotted link, 30 between its ends' centres, radius 10, 60 away.
By hand (Pappus): a square corner's piece at radius 2 has the area 4 (1 - pi/4), its centroid
2 (10 - 3 pi) / (3 (4 - pi)) from each wall."""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
PIECE = 4 * (1 - math.pi / 4)
IN = 2 * (10 - 3 * math.pi) / (3 * (4 - math.pi))
RIB = PIECE * ((20 + IN) + (24 - IN)) * math.pi / 2
LINK = 2 * PIECE * (60 + (10 - IN) * 2 * math.pi)
RIB_TOP = V(22 * math.cos(math.radians(45)), 22 * math.sin(math.radians(45)), 15)
LINK_SIDE = V(75, -10, 2)


def rounds():
    """The Full Round steps of the design (of every body)."""
    return [o for o in App.ActiveDocument.Objects if f2.is_sets(o)]


def new_design():
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("FullRounds")
    z = V(0, 0, 1)

    def made(name, curves, height):
        body = doc.addObject("PartDesign::Body", name)
        sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
        for curve in curves:
            sketch.addGeometry(curve, False)
        pad = body.newObject("PartDesign::Pad", name + "Pad")
        pad.Profile = sketch
        pad.Length = height
        sketch.Visibility = False
        return pad

    quarter = math.pi / 2
    s["rib"] = made(
        "Rib",
        [
            Part.ArcOfCircle(Part.Circle(V(), z, 20), 0, quarter),
            Part.ArcOfCircle(Part.Circle(V(), z, 24), 0, quarter),
            Part.LineSegment(V(20, 0, 0), V(24, 0, 0)),
            Part.LineSegment(V(0, 20, 0), V(0, 24, 0)),
        ],
        15,
    ).Name
    made(
        "Link",
        [
            Part.LineSegment(V(60, -10, 0), V(90, -10, 0)),
            Part.ArcOfCircle(Part.Circle(V(90, 0, 0), z, 10), -quarter, quarter),
            Part.LineSegment(V(90, 10, 0), V(60, 10, 0)),
            Part.ArcOfCircle(Part.Circle(V(60, 0, 0), z, 10), quarter, 3 * quarter),
        ],
        4,
    )
    doc.recompute()
    doc.UndoMode = 1
    h.fit()
    s["v0"] = x.total()


def start():
    h.click_empty()
    h.fit()
    h.press("f")


def full_round():
    p = b.blend_panel()
    if h.check("Fillet open", p is not None):
        b.choose(p.type, "Full Round Fillet")


def click_rib():
    h.click(RIB_TOP)


def rib_round():
    p = b.blend_panel()
    gone = s["v0"] - x.total()
    h.check("the curved rib's top is a round", abs(gone - RIB) < 1e-4, (gone, RIB))
    text = p.round_info.text() if p else ""
    h.check("the dialog says the radius", text.endswith("side faces: 2 mm"), text)
    h.shot("1-rib")
    h.task_button("OK")


def rib_done():
    steps = rounds()
    h.check("one Full Round step", len(steps) == 1, steps)
    faces = steps[0].Shape.Faces if steps else []
    h.check("one face for the round", len(faces) == 6, len(faces))
    h.press("z", QtCore.Qt.ControlModifier)


def undone():
    h.check("one undo takes it back", abs(x.total() - s["v0"]) < 1e-6 and not rounds())
    h.press("y", QtCore.Qt.ControlModifier)


def redone():
    h.check("redo", abs(s["v0"] - x.total() - RIB) < 1e-4, x.total())


def click_link():
    h.click(LINK_SIDE)


def link_round():
    p = b.blend_panel()
    gone = s["v0"] - RIB - x.total()
    h.check("one click rounds all round the link", abs(gone - LINK) < 1e-4, (gone, LINK))
    h.check("its four faces light up", p is not None and len(p._round_chain(0)) == 4, p and p.groups)
    h.shot("2-link")
    h.task_button("Cancel")


def cancelled():
    left = (s["v0"] - RIB - x.total(), [o.Name for o in rounds()])
    h.check("Cancel leaves nothing", abs(left[0]) < 1e-4 and len(left[1]) == 1, left)
    pad = App.ActiveDocument.getObject(s["rib"])
    pad.Length = 25  # an earlier step changes
    App.ActiveDocument.recompute()


def followed():
    area = math.pi / 4 * (24**2 - 20**2)
    h.check("the round follows the taller rib", abs(x.total() - s["v0"] - area * 10 + RIB) < 1e-3)
    h.fit()
    title = [t for t in b.timeline_titles() if "illet" in t or "ound" in t]
    if h.check("the step in the timeline", len(title) == 1, b.timeline_titles()):
        b.timeline_double_click(title[0], click_first=True)


def reopened_dialog():
    p = b.blend_panel()
    if h.check("a double-click opens the same dialog", p is not None):
        h.check("Full Round with its pick", p.mode == "full_round" and len(p.groups[0]) == 3, p.groups)
        h.task_button("OK")


def save():
    s["v"] = x.total()
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-round-"), "rounds.FCStd")
    App.ActiveDocument.saveAs(s["path"])
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(s["path"])


def opened():
    App.ActiveDocument.recompute(None, True)
    h.check("the same after save and open", abs(x.total() - s["v"]) < 1e-4, (x.total(), s["v"]))


h.run(
    "fillet_full_round_curved",
    [
        new_design,
        start,
        full_round,
        click_rib,
        rib_round,
        rib_done,
        undone,
        redone,
        start,
        full_round,
        click_link,
        link_round,
        cancelled,
        followed,
        reopened_dialog,
        save,
        opened,
    ],
    paced_by="state",
)
