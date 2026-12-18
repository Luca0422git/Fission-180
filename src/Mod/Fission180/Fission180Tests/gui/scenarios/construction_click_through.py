# SPDX-License-Identifier: LGPL-2.1-or-later
"""Clicks go through a construction plane drawn in front of the part, in the tools that do
not take planes (known issue "Construction geometry can be in the way": Joint and Project to
Surface took the first thing under the pointer; replay-d: J took the Piston Body's plane in
front of the End Cap). Fusion's commands pick only what they take.

Setup (in code): Plate = 0..40 x 0..30 x 10 and Block = 50..70 x 0..10 x 20, two bodies; an
Offset Plane 15 above the plate's top face (z = 25), shown: from the home view it lies in
front of the plate's top face. Then only real input:

  A  J: hovering the block's top face lights its snaps; click it (component 1). Hovering the
     plate's top face through the plane lights the plate's snaps (not the plane's); a click
     there takes the plate's top face (component 2): the block lands on the plate, top
     against top, centred on (20, 15). Cancel.
  B  A sketch on XY in the plate's body; Project to Surface; a click on the plate's top face
     through the plane picks that face (not the plane). Esc.
  C  Create Sketch still takes the plane when it is clicked (a tool that wants a plane).
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = {}
PLATE_TOP = V(19, 14, 10)  # the plate's top face near its centre, under the plane
ON_PLATE = [10, 10, 10, 30, 20, 30]  # the block, upside down, centred on the plate's top


def doc():
    return App.ActiveDocument


def _top_face(feature, z):
    for i, face in enumerate(feature.Shape.Faces):
        if abs(face.CenterOfMass.z - z) < 1e-6 and abs(face.normalAt(0, 0).z) > 0.999:
            return "Face%d" % (i + 1)
    return None


def _box(body, x0, y0, x1, y1, height):
    from fission180 import extrude, sketch_ui

    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sk = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sk, x0, y0, x1, y1)
    doc().recompute()
    extrude.make(body, sk, {"distance": float(height)})
    doc().recompute()
    return body.Tip


def setup():
    from fission180 import components, construct

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ClickThrough")
    plate = doc().addObject("PartDesign::Body", "Plate")
    pad = _box(plate, 0, 0, 40, 30, 10)
    block = doc().addObject("PartDesign::Body", "Block")
    _box(block, 50, 0, 70, 10, 20)
    top = _top_face(pad, 10)
    h.check("the plate's top face", top is not None)
    s["plane"] = construct.make(plate, "OffsetPlane", [(pad, top)], {"distance": 15.0})
    doc().recompute()
    components.activate_body(plate)
    s["plate"], s["block"] = plate, block
    h.check("the plane is shown", s["plane"].ViewObject.Visibility)
    h.fit()
    spot = tuple(int(round(c)) for c in h.view().getPointOnViewport(PLATE_TOP))
    hits = [i.get("Object") for i in (h.view().getObjectsInfo(spot) or [])]
    h.check(
        "the plane is the first thing under the pointer at the plate's top",
        bool(hits) and hits[0] == s["plane"].Name,
        hits,
    )


# -- A: Joint -----------------------------------------------------------------------------------
def a_press_j():
    j.press_j()


def a_hover_block():
    p = j.joint_panel()
    h.check("A Joint dialog open, component 1 waits", p is not None and p.active == "comp1")
    j.hover(V(58, 6, 20))


def a_click_block():
    h.click(V(58, 6, 20))


def a_block_taken():
    p = j.joint_panel()
    pick = p and p.picks["comp1"]
    h.check("A component 1 = the block", pick is not None and pick.part is s["block"], pick)
    j.hover(PLATE_TOP)


def a_plate_lit():
    p = j.joint_panel()
    hov = p and p.hover
    pick = hov and hov.pick
    h.check(
        "A the hover shows the plate's top face through the plane",
        pick is not None and pick.part is s["plate"] and pick.element.startswith("Face"),
        pick and (pick.part.Label, pick.obj.Label, pick.element),
    )
    h.check("A its centre is lit", j.hot_kind(p) == "centre", j.hot_kind(p))


def a_click_plate():
    h.click(PLATE_TOP)


def a_joined():
    p = j.joint_panel()
    pick = p and p.picks["comp2"]
    h.check(
        "A component 2 = the plate's top face, not the plane",
        pick is not None and pick.part is s["plate"] and pick.element.startswith("Face"),
        pick and (pick.part.Label, pick.obj.Label, pick.element),
    )
    j.box_is("A the block on the plate", s["block"].Shape.BoundBox, ON_PLATE, 1e-4)
    h.shot("A-joined")


def a_cancel():
    j.cancel()


def a_cancelled():
    h.check("A no joint", not j.joint_list())
    h.check("A the plane can be clicked again", _pickable(s["plane"]))


def _pickable(obj):
    from pivy import coin

    from fission180 import planes_aside

    return all(
        n.style.getValue() != coin.SoPickStyle.UNPICKABLE
        for n in planes_aside._pick_styles(obj.ViewObject)
    )


# -- B: Project to Surface ------------------------------------------------------------------------
def b_sketch():
    from fission180 import sketch_ui

    h.click_empty()
    xy = (sketch_ui.origin_planes(s["plate"])["XY_Plane"], "")
    sk = sketch_ui.create_sketch(s["plate"], xy)
    doc().recompute()
    Gui.ActiveDocument.setEdit(sk.Name)
    s["sk"] = sk


def b_tool():
    h.check("B in the sketch", h.in_sketch() is s["sk"], h.in_sketch())
    h.fit()
    si.menu_item("CREATE", "Project to Surface")


def b_click_face():
    h.check("B Project to Surface runs", st.tool_title() == "Project to Surface", st.tool_title())
    si.click(PLATE_TOP)


def b_face_picked():
    t = st.tool()
    faces = list(t.faces) if t is not None else None
    ok = bool(faces) and len(faces) == 1 and faces[0][1].startswith("Face")
    ok = ok and faces[0][0] is not s["plane"] and faces[0][0] in s["plate"].Group
    h.check(
        "B the plate's top face is picked, through the plane",
        ok,
        faces and [(o.Name, sub) for o, sub in faces],
    )
    h.shot("B-project")
    st.esc()


def b_leave():
    h.check("B the tool ended", st.tool() is None, st.tool_title())
    Gui.ActiveDocument.resetEdit()


# -- C: a tool that takes planes --------------------------------------------------------------------
def c_create_sketch():
    h.click_empty()
    h.fit()
    h.ribbon("Create Sketch")


def c_click_plane():
    h.click(PLATE_TOP)  # the plane is the first thing there


def c_on_plane():
    sk = h.in_sketch()
    z = sk.getGlobalPlacement().Base.z if sk is not None else None
    h.check("C Create Sketch took the plane (z 25)", z is not None and abs(z - 25) < 1e-6, z)


h.run(
    "construction_click_through",
    [
        setup,
        a_press_j,
        a_hover_block,
        a_click_block,
        a_block_taken,
        a_plate_lit,
        a_click_plate,
        a_joined,
        a_cancel,
        a_cancelled,
        b_sketch,
        b_tool,
        b_click_face,
        b_face_picked,
        b_leave,
        c_create_sketch,
        c_click_plane,
        c_on_plane,
    ],
    paced_by="state",
)
