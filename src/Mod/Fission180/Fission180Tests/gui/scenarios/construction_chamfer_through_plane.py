# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chamfer (and Fillet) an edge behind a construction plane: exactly that edge is picked
(CI 2026-12-18, replay_04_tensegrity: a click through the XZ plane picked the edge AND the
face behind the plane, ['Edge47', 'Face5'], so the 20 mm chamfer was refused).

Fillet and Chamfer look through a plane themselves (fillet_ui.BlendPanel._behind_glyph: the
edge a few pixels away first); selection_ui's own fall-through behind planes (for dialogs that
do not) picked the face under the pointer too. A dialog that looks through planes itself now
says so (its gate's looks_through) and the fall-through stays out.

Setup (in code): an L: a plate 40 x 30 x 10 and a wall 10 x 30 x 20 on it (x 0..10), one body;
its inner corner edge runs along y at x = 10, z = 10. An Offset Plane 3 in front of the front
face (y = -3), shown: from the home view it lies in front of that edge. Then only real input:
  A  MODIFY > Chamfer, click the inner corner edge through the plane: exactly that edge is
     picked (one pick, no face). Cancel.
  B  MODIFY > Fillet, the same: exactly that edge. Cancel.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import blend_steps as b2
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
EDGE_AT = V(10, 2, 10)  # on the inner corner edge, near the front
st = {}


def doc():
    return App.ActiveDocument


def picked_the_edge(p):
    if p is None or len(p.refs) != 1 or not p.refs[0].startswith("Edge"):
        return False
    edge = p.info.shape.getElement(p.refs[0])
    return edge.distToShape(Part.Vertex(V(10, 15, 10)))[0] < 1e-6


def setup():
    from fission180 import construct

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ChamferThrough")
    body = doc().addObject("PartDesign::Body", "Body")
    plate = doc().addObject("PartDesign::AdditiveBox", "Plate")
    body.addObject(plate)
    plate.Length, plate.Width, plate.Height = 40, 30, 10
    wall = doc().addObject("PartDesign::AdditiveBox", "Wall")
    body.addObject(wall)
    wall.Length, wall.Width, wall.Height = 10, 30, 20
    wall.Placement = App.Placement(V(0, 0, 10), App.Rotation())
    doc().recompute()
    tip = body.Tip
    front = next(
        "Face%d" % (i + 1)
        for i, f in enumerate(tip.Shape.Faces)
        if abs(f.CenterOfMass.y) < 1e-6 and f.normalAt(0, 0).y < -0.99
    )
    st["plane"] = construct.make(body, "OffsetPlane", [(tip, front)], {"distance": 3.0}).Name
    doc().recompute()
    h.check("an L of 40 x 30 x 10 and 10 x 30 x 20", abs(body.Shape.Volume - 18000) < 1e-6, body.Shape.Volume)
    Gui.Selection.clearSelection()
    h.fit()
    spot = tuple(int(round(c)) for c in h.view().getPointOnViewport(EDGE_AT))
    hits = [i.get("Object") for i in (h.view().getObjectsInfo(spot) or [])]
    h.check("the plane lies in front of the inner corner edge", hits[:1] == [st["plane"]], hits)


def _steps(command):
    def start():
        h.click_empty()
        h.fit()
        si.menu_item("MODIFY", command)

    start.done = lambda: b2.blend_panel() is not None
    start.done_what = "the %s dialog is open" % command

    def click():
        h.click(EDGE_AT)

    def picked():
        p = b2.blend_panel()
        h.check("%s: exactly the inner corner edge is picked" % command, picked_the_edge(p), p and p.refs)
        h.shot(command.lower())
        h.task_button("Cancel")

    def closed():
        h.check("%s cancelled" % command, b2.blend_panel() is None)

    return [start, click, picked, closed]


h.run("construction_chamfer_through_plane", [setup] + _steps("Chamfer") + _steps("Fillet"), paced_by="state")
