# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy for a mesh body (fission180/mesh_move_ui.py): a scan stood square on the ground.

The scan: a 40 x 30 x 12 block of 2 mm triangles, turned 25 degrees about X and 35 about Z, its
middle at (90, 60, 50).

A  The body selected, M: the mesh Move/Copy dialog with the body in it (not the solids' one).
B  Flat Face, a click on the block's bottom; Side Face, a click on a side: the block's box is
   40 x 30 x 12 (or 30 x 40), its bottom on Z 0. Center: its middle over the origin.
C  X Distance typed 10 mm more: the box moves by 10. OK: one step "Move", one undo step.
D  Ctrl+Z: where it came in; Ctrl+Y: square again.
E  The step opened again: its values are there; Create Copy: two bodies; Cancel: one.
F  Saved and opened: still square.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps as m

V = App.Vector
PLACE = App.Placement(V(90, 60, 50), App.Rotation(V(0, 0, 1), 35).multiply(App.Rotation(V(1, 0, 0), 25)))


def setup():
    import Mesh

    from Fission180Tests.unit.test_mesh_orient_core import grid_box

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Scan")
    points, facets = grid_box((40.0, 30.0, 12.0), 2.0)
    points = points - (20, 15, 6)
    corners = [tuple(PLACE.multVec(V(*points[i]))) for f in facets.tolist() for i in f]
    obj = doc.addObject("Mesh::Feature", "Block")
    obj.Mesh = Mesh.Mesh([corners[k : k + 3] for k in range(0, len(corners), 3)])
    doc.recompute()
    doc.clearUndos()
    h.fit()
    Gui.getMainWindow().activateWindow()


def block():
    shown = [b for b in m.bodies() if m.shown(b)]
    return shown[-1] if shown else None


def box():
    from fission180 import mesh

    return mesh.global_mesh(block()).BoundBox


def look(direction):
    """The view from outside at the block's side facing `direction` (its own axes)."""
    way = panel_move().Rotation.multVec(PLACE.Rotation.multVec(direction)) * -1.0
    view = Gui.ActiveDocument.ActiveView
    up = V(0, 0, 1) if abs(way.z) < 0.9 else V(0, 1, 0)
    right = way.cross(up).normalize()
    view.setCameraOrientation(App.Rotation(right, right.cross(way), way * -1.0).Q)
    view.fitAll()


def panel_move():
    p = m.panel()
    return p.movement() if p is not None and hasattr(p, "movement") else App.Placement()


def click_side(direction, half):
    # beside the middle: the triad stands there
    beside = V(12, 9, 0) if abs(direction.z) > 0.5 else V(13, 0, 3)
    at = panel_move().multVec(PLACE.multVec(direction * half + beside))
    m.click_body(block(), at)


# -- A
def a_select():
    m.mesh_tab()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(block())


def a_key():
    h.press("m")


def a_open():
    p = m.panel()
    h.check("A: M opens Move/Copy for the mesh body", type(p).__name__ == "MeshMovePanel", p)
    h.check("A: the body is in it", p.body is not None and p.step is not None)


# -- B
def b_flat():
    look(V(0, 0, -1))
    m.panel().activate("flat")


def b_flat_click():
    click_side(V(0, 0, -1), 6)


def b_down():
    b = box()
    h.check("B: the bottom on Z 0, 12 high", abs(b.ZMin) < 1e-3 and abs(b.ZLength - 12) < 1e-3, b)
    h.shot("B-flat")
    look(V(0, -1, 0))
    m.panel().activate("side")


def b_side_click():
    click_side(V(0, -1, 0), 15)


def b_square():
    b = box()
    sizes = sorted((round(b.XLength, 3), round(b.YLength, 3)))
    h.check("B: square: 40 x 30", sizes == [30.0, 40.0], sizes)
    h.check("B: still on the ground", abs(b.ZMin) < 1e-3, b.ZMin)
    h.fit()
    m.panel().center()


def b_centred():
    b = box()
    h.check("B: Center: over the origin", math.hypot(b.Center.x, b.Center.y) < 1e-3, b.Center)
    volume = block().Mesh.Volume
    h.check("B: 40 x 30 x 12 = 14400 mm3 still", abs(volume - 14400) < 1.0, volume)
    h.shot("B-square")
    field = m.panel().free_fields["move", 0]
    m.type_field(field, "%.6f" % (field.value() + 10))


# -- C
def c_moved():
    h.check("C: 10 mm along X", abs(box().Center.x - 10) < 1e-3, box().Center)
    h.task_button("OK")


def c_done():
    h.check("C: one Move step", len(m.steps("MeshMove")) == 1)
    h.check("C: it is called Move", m.timeline_title(m.steps("MeshMove")[0]).startswith("Move"),
            m.timeline_title(m.steps("MeshMove")[0]))
    h.check("C: one undo step", len(App.ActiveDocument.UndoNames) == 1, App.ActiveDocument.UndoNames)
    App.ActiveDocument.undo()


# -- D
def d_undone():
    b = box()
    h.check("D: undone: where it came in", abs(b.Center.x - 90) < 1e-2, b.Center)
    h.check("D: no step left", not m.steps("MeshMove"))
    App.ActiveDocument.redo()


def d_redone():
    h.check("D: redone: square", abs(box().Center.x - 10) < 1e-3 and abs(box().ZMin) < 1e-3, box())


# -- E
def e_edit():
    from fission180 import taskui

    taskui.edit_object(m.steps("MeshMove")[0])


def e_open():
    p = m.panel()
    h.check("E: the dialog again", type(p).__name__ == "MeshMovePanel", p)
    h.check("E: with its values", abs(p.free_fields["move", 0].value() + 80) < 1e-3,
            [f.value() for f in p.free_fields.values()])
    m.tick(p.copy, True)


def e_copy():
    count = len([b for b in m.mesh_objects() if m.shown(b)])
    h.check("E: Create Copy: both show", count == 2, count)
    h.press(QtCore.Qt.Key_Escape)


def e_cancelled():
    count = len([b for b in m.mesh_objects() if m.shown(b)])
    h.check("E: Cancel: one body, as it was", count == 1 and abs(box().Center.x - 10) < 1e-3, count)


# -- F
def f_save():
    path = os.path.join(m.OUT, "stood_square.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)


def f_opened():
    App.ActiveDocument.recompute()
    b = box()
    h.check("F: opened: still square", abs(b.ZMin) < 1e-3 and abs(b.Center.x - 10) < 1e-3, b)


def end():
    h.expect_no_errors("Move/Copy of a mesh body")


h.run(
    "scan_stand_square",
    [
        setup, a_select, a_key, a_open, b_flat, b_flat_click, b_down, b_side_click, b_square,
        b_centred, c_moved, c_done, d_undone, d_redone, e_edit, e_open, e_copy, e_cancelled,
        f_save, f_opened, end,
    ],
    paced_by="state",
)
