# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's Faces box: a click on a face behind a construction plane takes the face, not the
plane (known issue "Construction geometry can be in the way"). Draft's Pull Direction box
still takes planes: a plane is a pull direction there.

Setup (in code): a plate 0..40 x 0..30 x 10 and an Offset Plane 3 out from its front face
(y = -3), shown: from the home view it lies in front of the front face. Then only real input:

  A  MODIFY > Draft. Pull Direction waits: click the plate's top face (not behind the plane).
     The Faces box waits: click the front face through the plane: the front face is picked
     to draft, the pull direction stays the top face (it became the plane).
  B  Pull Direction clicked again, then the plane: the plane is the pull direction (the box
     that takes planes still takes it). Cancel.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
s = {}
FRONT = V(20, 0, 5)  # the plate's front face, behind the plane
TOP = V(20, 15, 10)  # the plate's top face, clear of the plane
PLANE_SPOT = V(20, -3, 5)  # on the plane, in front of the front face


def panel():
    return sd.draft_panel()


def _face(feature, test):
    for i, face in enumerate(feature.Shape.Faces):
        if test(face):
            return "Face%d" % (i + 1)
    return None


def _first_under(point):
    spot = tuple(int(round(c)) for c in h.view().getPointOnViewport(point))
    return [i.get("Object") for i in (h.view().getObjectsInfo(spot) or [])]


def setup():
    from fission180 import commands, construct, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("DraftThrough")
    body = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sk = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sk, 0, 0, 40, 30)
    doc.recompute()
    extrude.make(body, sk, {"distance": 10.0})
    doc.recompute()
    pad = body.Tip
    s["front"] = _face(pad, lambda f: abs(f.CenterOfMass.y) < 1e-6)
    s["top"] = _face(pad, lambda f: abs(f.CenterOfMass.z - 10) < 1e-6)
    s["pad"] = pad
    s["plane"] = construct.make(body, "OffsetPlane", [(pad, s["front"])], {"distance": 3.0})
    doc.recompute()
    h.fit()
    hits = _first_under(FRONT)
    h.check(
        "the plane is the first thing under the pointer at the front face",
        bool(hits) and hits[0] == s["plane"].Name,
        hits,
    )
    hits = _first_under(TOP)
    h.check("the top face is clear of the plane", bool(hits) and hits[0] == pad.Name, hits)


def a_start():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    sd.modify_menu("Draft")


a_start.done = lambda: panel() is not None
a_start.done_what = "the Draft dialog is open"


def a_pull():
    p = panel()
    h.check("A the dialog waits for the pull direction", p is not None and p.active == "plane")
    h.click(TOP)


def a_front():
    p = panel()
    ref = p and p.plane_ref
    h.check(
        "A the top face is the pull direction",
        ref is not None and ref[0] is s["pad"] and ref[1] == s["top"],
        ref and (ref[0].Name, ref[1]),
    )
    h.check("A the Faces box waits", p is not None and p.active == "faces", p and p.active)
    h.click(FRONT)


def a_front_taken():
    p = panel()
    ref = p and p.plane_ref
    h.check(
        "A the pull direction is still the top face (not the plane)",
        ref is not None and ref[0] is s["pad"] and ref[1] == s["top"],
        ref and (ref[0].Name, ref[1]),
    )
    h.check(
        "A the front face is picked to draft, through the plane",
        p is not None and s["front"] in list(p.picked),
        p and list(p.picked),
    )
    h.shot("A-front")


def b_pull_box():
    from Fission180Tests.gui import dialog_input as ui

    ui.click(panel().plane_box.button)


def b_plane():
    p = panel()
    h.check("B the Pull Direction box waits again", p is not None and p.active == "plane")
    h.click(PLANE_SPOT)


def b_plane_taken():
    p = panel()
    ref = p and p.plane_ref
    h.check(
        "B the plane is the pull direction (that box takes planes)",
        ref is not None and ref[0] is s["plane"],
        ref and (ref[0].Name, ref[1]),
    )


def b_cancel():
    h.task_button("Cancel")


def b_cancelled():
    h.check("B the dialog closed", panel() is None)


h.run(
    "construction_click_through_draft",
    [
        setup,
        a_start,
        a_pull,
        a_front,
        a_front_taken,
        b_pull_box,
        b_plane,
        b_plane_taken,
        b_cancel,
        b_cancelled,
    ],
    paced_by="state",
)
