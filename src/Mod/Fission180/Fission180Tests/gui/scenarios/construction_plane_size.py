# SPDX-License-Identifier: LGPL-2.1-or-later
"""A construction plane made on a face is drawn about the size of that face (known issue
"Construction geometry can be in the way": FreeCAD drew it as large as its whole part, so it
lay in front of other parts and took their clicks; replay-d, the Piston Body's plane).

Setup (in code): a plate 100 x 80 x 10 with a post 60..80 x 50..70 standing on it, 20 high,
one body. Then only real input:

  A  CONSTRUCT > Offset Plane, click the post's top face, type 5, OK: a plane at z = 25. It is
     drawn over the post's top (20 x 20) with a small margin, not over the whole plate: its
     square, as the view draws it, lies within x 56..84, y 46..74 and covers the post's top.
  B  The post's sketch moved 10 to the left (a design change, in code): the plane is drawn
     over the post's top where it is now (x 46..74).
  C  Saved, closed, opened again: still drawn over the post's top, not over the plate.
  D  An Offset Plane from the XY plane (no face): FreeCAD's own size, as before.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
s = {}
POST = (60.0, 80.0, 50.0, 70.0)  # x0, x1, y0, y1 of the post's top


def doc():
    return App.ActiveDocument


def drawn(obj):
    """(x0, x1, y0, y1, z0, z1) of what the view draws of `obj`, in the design's frame (the
    view provider's own bounding box: independent of Fission 180's code)."""
    box = obj.ViewObject.getBoundingBox()
    return (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin, box.ZMax)


def over(box, face, slack=4.5):
    """The drawn square covers `face` (x0, x1, y0, y1) and reaches at most `slack` mm past
    it on every side."""
    x0, x1, y0, y1 = face
    return (
        box[0] <= x0 + 1e-6
        and box[1] >= x1 - 1e-6
        and box[2] <= y0 + 1e-6
        and box[3] >= y1 - 1e-6
        and box[0] >= x0 - slack
        and box[1] <= x1 + slack
        and box[2] >= y0 - slack
        and box[3] <= y1 + slack
    )


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PlaneSize")
    body = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    plate = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(plate, 0, 0, 100, 80)
    extrude.make(body, plate, {"distance": 10.0})
    post = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(post, POST[0], POST[2], POST[1], POST[3])
    doc().recompute()
    extrude.make(body, post, {"distance": 20.0})
    doc().recompute()
    s["post"] = post
    s["body"] = body
    h.check("plate and post", abs(h.solid_volume() - (100 * 80 * 10 + 20 * 20 * 10)) < 1e-6)
    h.fit()


# -- A ----------------------------------------------------------------------------------------
def a_open():
    h.click_empty()
    h.fit()
    ins.menu("CONSTRUCT", "Offset Plane")


def a_click_post():
    p = ins.construct_panel()
    h.check("A the Offset Plane dialog is open", p is not None)
    h.fit()
    h.click(V(70, 60, 20))


def a_type():
    p = ins.construct_panel()
    if h.check("A a plane is previewed", p is not None and p.datum is not None):
        ins.type_into(p.distance.widget, "5")


def a_ok():
    h.task_button("OK")


def a_made():
    planes = ins.datums("PartDesign::Plane")
    h.check("A one construction plane", len(planes) == 1, planes)
    if not planes:
        return
    s["plane"] = planes[0]
    z = planes[0].getGlobalPlacement().Base.z
    h.check("A the plane is at z 25", abs(z - 25.0) < 1e-6, z)
    box = drawn(planes[0])
    h.check("A drawn over the post's top, not over the plate", over(box, POST), box)
    h.check("A drawn at z 25", abs(box[4] - 25) < 1e-3 and abs(box[5] - 25) < 1e-3, box)
    h.shot("A-plane")


# -- B ----------------------------------------------------------------------------------------
def b_move_post():
    post = s["post"]
    doc().openTransaction("move the post")
    post.AttachmentOffset = App.Placement(V(-10, 0, 0), App.Rotation())
    doc().commitTransaction()
    doc().recompute()
    h.fit()


def b_followed():
    box = drawn(s["plane"])
    moved = (POST[0] - 10, POST[1] - 10, POST[2], POST[3])
    h.check("B the post moved 10 to the left", _post_top_x0() == POST[0] - 10, _post_top_x0())
    h.check("B the plane is drawn over the post's top where it is now", over(box, moved), box)


def _post_top_x0():
    shape = s["body"].Shape
    tops = [f for f in shape.Faces if abs(f.CenterOfMass.z - 20) < 1e-6]
    return round(min(f.BoundBox.XMin for f in tops), 6) if tops else None


# -- C ----------------------------------------------------------------------------------------
def c_save_close():
    s["folder"] = tempfile.mkdtemp(prefix="fission180-plane-size-")
    s["path"] = os.path.join(s["folder"], "PlaneSize.FCStd")
    doc().saveAs(s["path"])
    App.closeDocument(doc().Name)


def c_open():
    App.openDocument(s["path"])
    h.fit()


def c_still():
    planes = ins.datums("PartDesign::Plane")
    h.check("C the plane is there", len(planes) == 1, planes)
    if not planes:
        return
    s["plane"] = planes[0]
    moved = (POST[0] - 10, POST[1] - 10, POST[2], POST[3])
    box = drawn(planes[0])
    h.check("C opened again: still drawn over the post's top", over(box, moved), box)
    h.shot("C-reopened")


# -- D ----------------------------------------------------------------------------------------
def d_from_xy():
    from fission180 import construct, sketch_ui

    body = s["body"] = doc().getObject("Body")
    xy = sketch_ui.origin_planes(body)["XY_Plane"]
    s["xy_plane"] = construct.make(body, "OffsetPlane", [(xy, "")], {"distance": 40.0})
    doc().recompute()
    h.fit()


def d_freecad_size():
    box = drawn(s["xy_plane"])
    # FreeCAD's own: the body's box (0..90 x 0..80) and the plane's origin, plus its margin
    h.check("D a plane from XY keeps FreeCAD's size", box[0] < 0 and box[1] > 90, box)


h.run(
    "construction_plane_size",
    [
        setup,
        a_open,
        a_click_post,
        a_type,
        a_ok,
        a_made,
        b_move_post,
        b_followed,
        c_save_close,
        c_open,
        c_still,
        d_from_xy,
        d_freecad_size,
    ],
    paced_by="state",
)
