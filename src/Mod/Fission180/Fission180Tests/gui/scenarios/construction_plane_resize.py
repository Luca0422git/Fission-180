# SPDX-License-Identifier: LGPL-2.1-or-later
"""Resize a construction plane by dragging its edges (plane_resize.py; Fusion's July 2026
update made construction planes resizable).

Setup (in code): a plate 0..40 x 0..30 x 10 and an Offset Plane 15 above its top face, drawn
over the top face with a margin of 4 (x -4..44, y -4..34, z 25). Then only real input:

  A  A click on the plane selects it: four blue arrows, one at the middle of each edge.
     The arrow on its right edge (x 44) dragged 10 mm out: the plane is drawn to x 54, its
     other edges stay; it stays selected; the arrows follow (the right one at x 54).
  B  Ctrl+Z: back to x 44. Ctrl+Y: x 54 again.
  C  Saved, closed, opened again: still x 54.
  D  A click on empty space: the arrows go.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
FACE_SIZED = (-4.0, 44.0, -4.0, 34.0)  # x0, x1, y0, y1 as drawn after the face
TOL = 1.5  # mm: a drag lands on a pixel


def doc():
    return App.ActiveDocument


def plane():
    return doc().getObject(s["plane_name"])


def drawn():
    box = plane().ViewObject.getBoundingBox()
    return (box.XMin, box.XMax, box.YMin, box.YMax)


def near_box(got, want, tol=TOL):
    return all(abs(a - b) <= tol for a, b in zip(got, want))


def grips():
    from fission180 import plane_resize

    return plane_resize.current()


def setup():
    from fission180 import construct, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PlaneResize")
    body = doc().addObject("PartDesign::Body", "Body")
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sk = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sk, 0, 0, 40, 30)
    doc().recompute()
    extrude.make(body, sk, {"distance": 10.0})
    doc().recompute()
    pad = body.Tip
    top = next(
        "Face%d" % (i + 1)
        for i, f in enumerate(pad.Shape.Faces)
        if abs(f.CenterOfMass.z - 10) < 1e-6
    )
    datum = construct.make(body, "OffsetPlane", [(pad, top)], {"distance": 15.0})
    doc().recompute()
    s["plane_name"] = datum.Name
    Gui.Selection.clearSelection()
    h.fit()
    h.check("drawn over the plate's top", near_box(drawn(), FACE_SIZED, 1e-3), drawn())


# -- A ----------------------------------------------------------------------------------------
def a_select():
    h.click(V(20, 15, 25))  # on the plane


def a_grips():
    sel = Gui.Selection.getSelectionEx()
    h.check(
        "the plane is selected",
        len(sel) == 1 and sel[0].Object is plane(),
        [x.Object.Name for x in sel],
    )
    g = grips()
    h.check("four arrows on its edges", g is not None and len(g.handles) == 4, g and g.handles)


def _right_grip():
    g = grips()
    return max(g.handles.values(), key=lambda handle: handle.base_point().x)


def a_drag():
    handle = _right_grip()
    base = handle.base_point()
    h.check("the right arrow stands at x 44", abs(base.x - 44) < 1e-3, base)
    grab = base + handle.direction * (handle.size * 0.5)
    start = h.screen_point(grab)
    end = h.screen_point(grab + V(10, 0, 0))
    h.drag(start, end, steps=16)


def _kept():
    from fission180 import plane_size

    return plane_size.stored(plane()) is not None


a_drag.done = _kept  # (the arrow's release is handled on its next poll)
a_drag.done_what = "the plane keeps the size it was dragged to"


def a_resized():
    got = drawn()
    h.check(
        "drawn to x 54, the other edges stay",
        near_box(got, (-4, 54, -4, 34)) and abs(got[0] + 4) < 1e-3 and abs(got[2] + 4) < 1e-3,
        got,
    )
    from fission180 import plane_size

    given = plane_size.stored(plane())
    h.check("the size is kept with the plane", given is not None, given)
    sel = Gui.Selection.getSelectionEx()
    h.check("it stays selected", len(sel) == 1 and sel[0].Object is plane())
    g = grips()
    right = _right_grip().base_point().x if g is not None else None
    h.check("the arrows follow", right is not None and abs(right - got[1]) < 1e-3, right)
    h.check("one undo step", doc().UndoCount >= 1, doc().UndoCount)
    s["resized"] = got
    h.shot("A-resized")


# -- B ----------------------------------------------------------------------------------------
def b_undo():
    h.click_empty()
    h.press("z", QtCore.Qt.ControlModifier)


def b_undone():
    h.check("Ctrl+Z: the face's size again", near_box(drawn(), FACE_SIZED, 1e-3), drawn())


def b_redo():
    h.press("y", QtCore.Qt.ControlModifier)


def b_redone():
    h.check("Ctrl+Y: resized again", near_box(drawn(), s["resized"], 1e-3), drawn())


# -- C ----------------------------------------------------------------------------------------
def c_save_close():
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-plane-resize-"), "P.FCStd")
    doc().saveAs(s["path"])
    App.closeDocument(doc().Name)


def c_open():
    App.openDocument(s["path"])
    h.fit()


def c_kept():
    h.check("opened again: still resized", near_box(drawn(), s["resized"], 1e-3), drawn())


# -- D ----------------------------------------------------------------------------------------
def d_select_again():
    h.click(V(20, 15, 25))


def d_clear():
    h.check("selected again: the arrows", grips() is not None)
    h.click_empty()


def d_gone():
    h.check("nothing selected: no arrows", grips() is None)


h.run(
    "construction_plane_resize",
    [
        setup,
        a_select,
        a_grips,
        a_drag,
        a_resized,
        b_undo,
        b_undone,
        b_redo,
        b_redone,
        c_save_close,
        c_open,
        c_kept,
        d_select_again,
        d_clear,
        d_gone,
    ],
    paced_by="state",
)
