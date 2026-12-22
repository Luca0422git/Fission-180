# SPDX-License-Identifier: LGPL-2.1-or-later
"""SELECT: Select Component Priority, the new filters and Selection Tools (Invert Selection,
Select By Size, Select By Boundary), with real clicks and typing.

A component Wall (moved to x 100, turned a little) with a block Tall; at the root Plate and Pin.
  P1 Select Component Priority: a click on Tall selects Wall; a click on Plate (in no component)
     selects nothing and says so. A box drawn round Tall selects Wall.
  P2 The same entry again: a click takes the face; the same box takes Tall's faces and edges
     where the component stands (it used to look where they would be without the move).
  I1 Plate selected, Invert Selection: Tall and Pin.
  S1 Select By Size from 0 to 13 mm: Pin; Cancel puts the old selection back; OK keeps it.
  B1 Select By Boundary: opens round everything; a box of 60 mm round the plate's middle: Plate
     and Pin; Outside: Tall. A sphere has no Length rows.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

def names():
    from fission180 import selection_tools_ui

    return sorted("%s%s" % (o.Label, "." + e if e else "") for o, e in selection_tools_ui._selected())


def setup():
    Gui.runCommand("Std_New")
    doc = App.ActiveDocument
    doc.openTransaction("setup")
    wall = k.new_component("Wall")
    k.add_box(wall, (0, 0, 10, 30), 50).Label = "Tall"
    wall.Placement = App.Placement(App.Vector(100, 0, 0), App.Rotation(App.Vector(0, 0, 1), 20))
    k.add_box(None, (0, 0, 40, 30), 10).Label = "Plate"
    k.add_box(None, (10, 10, 13, 14), 12).Label = "Pin"
    doc.commitTransaction()
    k.settle_design()
    h.fit()


def body(label):
    return [o for o in k.doc().Objects if o.Label == label][0]


def p1_on():
    Gui.runCommand("Fission180_SelectPriorityComponent")
    from fission180 import selection_ui

    h.check("P1 the priority is on", selection_ui.is_component_priority())
    h.click(k.face_point(body("Tall"), (0, 0, 1)))


def p1_wall():
    h.check("P1 a click on the body selects its component", names() == ["Wall"], names())
    h.shot("P1-component")
    h.click_empty()


def p1_plate():
    h.click(App.Vector(35, 25, 10))


def p1_nothing():
    h.check("P1 a body in no component is not taken", names() == [], names())
    box_round_tall()


def box_round_tall():
    box = k.global_shape(body("Tall")).BoundBox
    points = [h.screen_point(box.getPoint(i)) for i in range(8)]
    xs, ys = [p.x() for p in points], [p.y() for p in points]
    h.drag(
        QtCore.QPoint(int(min(xs)) - 12, int(min(ys)) - 12),
        QtCore.QPoint(int(max(xs)) + 12, int(max(ys)) + 12),
    )


def p1_box():
    h.check("P1 a box round the body selects its component", names() == ["Wall"], names())
    Gui.runCommand("Fission180_SelectPriorityComponent")
    h.click_empty()


def p2_face():
    h.click(k.face_point(body("Tall"), (0, 0, 1)))


def p2_done():
    found = names()
    h.check("P2 the priority off: the face", len(found) == 1 and ".Face" in found[0], found)
    h.click_empty()


def p2_box():
    box_round_tall()


def p2_boxed():
    found = names()
    faces = [n for n in found if ".Face" in n]
    h.check("P2 a box round it: its 6 faces and 12 edges", len(faces) == 6 and len(found) == 18, found)
    h.click_empty()


def i1_pick():
    t.click_row("Plate")


def i1_invert():
    Gui.runCommand("Fission180_InvertSelection")
    h.check("I1 the others are selected", names() == ["Pin", "Tall"], names())
    h.shot("I1-inverted")


def panel():
    from fission180 import taskui

    return taskui.current()


def s1_open():
    Gui.runCommand("Fission180_SelectBySize")


def s1_type():
    h.check("S1 it opens with every body found", names() == ["Pin", "Plate", "Tall"], names())
    panel().high.set_value(13.5)
    panel().update()
    h.check("S1 up to 13.5 mm: the pin", names() == ["Pin"], names())
    h.shot("S1-by-size")
    h.task_button("Cancel")


def s1_cancelled():
    h.check("S1 Cancel: the old selection is back", names() == ["Pin", "Tall"], names())
    h.check("S1 no undo step", k.doc().UndoNames[0] == "setup", k.doc().UndoNames[:2])
    Gui.runCommand("Fission180_SelectBySize")


def s1_again():
    panel().high.set_value(13.5)
    panel().update()
    h.task_button("OK")


def s1_kept():
    h.check("S1 OK keeps the pin selected", names() == ["Pin"], names())
    Gui.runCommand("Fission180_SelectByBoundary")


def b1_box():
    p = panel()
    h.check("B1 it opens round everything", names() == ["Pin", "Plate", "Tall"], names())
    for key, value in (("centre_X", 20), ("centre_Y", 15), ("centre_Z", 5)):
        p.fields[key].set_value(value)
    for key in ("size_X", "size_Y", "size_Z"):
        p.fields[key].set_value(60)
    p.update()
    h.check("B1 a box round the plate", names() == ["Pin", "Plate"], names())
    h.shot("B1-boundary")
    p.where.setCurrentIndex(1)
    h.check("B1 Outside: the wall's body", names() == ["Tall"], names())
    p.shape.setCurrentIndex(2)
    h.check("B1 a sphere has a radius, no lengths", p.fields["radius"].widget.isVisible())
    h.check("B1 ...", not p.fields["size_X"].widget.isVisible())
    h.shot("B1-sphere")
    h.keyboard(QtCore.Qt.Key_Escape)


def b1_done():
    h.check("B1 Esc: the dialog closed", panel() is None, panel())
    h.check("B1 Esc: the old selection is back", names() == ["Pin"], names())
    t.no_popups("B1")


STEPS = [
    setup,
    p1_on,
    p1_wall,
    p1_plate,
    p1_nothing,
    p1_box,
    p2_face,
    p2_done,
    p2_box,
    p2_boxed,
    i1_pick,
    i1_invert,
    s1_open,
    s1_type,
    s1_cancelled,
    s1_again,
    s1_kept,
    b1_box,
    b1_done,
]

h.run("selection_tools", STEPS, paced_by="state")
