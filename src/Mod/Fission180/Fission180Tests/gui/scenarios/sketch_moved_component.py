# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketching in a component that was moved and turned (the bug hunt of 2026-12-21): the sketch
opened back at the design's origin, off the part, with the camera looking the wrong way, and
every click landed somewhere else in it.

Setup (in code): a block 40 x 30 x 20 in a component Lid, itself in a component Case; Case
moved, Lid turned 90 degrees about X in it. Then real input:

  A  the block's sketch opened from the browser: the view looks squarely at it where the block
     stands; C, a circle from (20, 15) to (25, 15): it is drawn there; its curve under the
     pointer, a click selects it, Delete takes it away; Undo brings it back
  B  a double-click on a line of the rectangle selects its four lines
  C  a crossing box over the rectangle's right side selects that line
  D  Create Sketch on the block's top: open on it, looked at squarely; a line from the corner of
     the projected edges is tied to that corner; Finish Sketch
  E  Edit it again, Undo, Redo: nothing broken
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
CASE = App.Placement(V(60, -20, 15), App.Rotation(V(0, 0, 1), 30))
LID = App.Placement(V(15, 25, 5), App.Rotation(V(1, 0, 0), 90))
STANDS = CASE.multiply(LID)


def doc():
    return App.ActiveDocument


def setup():
    from fission180 import commands, components, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SketchMoved")
    body = s["body"] = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sketch = s["sketch"] = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    doc().recompute()
    extrude.make(body, sketch, {"distance": 20.0})
    case = components.new_component(doc(), "Case")
    lid = components.new_component(doc(), "Lid", parent=case)
    components.place(body, lid)
    case.Placement = CASE
    lid.Placement = LID
    doc().recompute()
    components.activate_body(body)
    h.check("the block stands turned", body.getGlobalPlacement().isSame(STANDS, 1e-9))
    h.fit()


def at(x, y, z=0.0):
    """A point of the block, where it stands in the design."""
    return STANDS.multVec(V(x, y, z))


def click(x, y, z=0.0):
    def step():
        si.click(at(x, y, z), approach=STANDS.Rotation.multVec(V(1.0, 0.6, 0)))

    return step


def squarely(name):
    seen = V(*h.view().getViewDirection())
    up = V(*h.view().getUpDirection())
    away, y = (STANDS.Rotation.multVec(v) for v in (V(0, 0, 1), V(0, 1, 0)))
    h.check(name, (seen + away).Length < 1e-4 and (up - y).Length < 1e-4, (seen, up))


def a_open():
    si.browser_double_click(s["sketch"].Label)


def a_opened():
    h.check("A the sketch is open", h.in_sketch() is s["sketch"])
    squarely("A ...looked at squarely, where the block stands")
    s["n"] = len(s["sketch"].Geometry)
    h.press("c")


def circles():
    return [c for _i, c in si.circles(s["sketch"], construction=False)]


def a_drawn():
    h.press(QtCore.Qt.Key_Escape)
    found = circles()
    h.check("A one circle", len(found) == 1, s["sketch"].Geometry)
    if found:
        c = found[0]
        h.check("A ...drawn where it was clicked", (c.Center - V(20, 15, 0)).Length < 0.3, c)
        h.check("A ...radius 5", abs(c.Radius - 5) < 0.3, c)
    h.shot("circle")


def picked():
    from fission180 import sketch_select

    return sorted(sketch_select.selected_names(s["sketch"]))


def a_picked():
    h.check("A a click on the circle selects it", picked() == ["Edge%d" % (s["n"] + 1)], picked())
    h.press(QtCore.Qt.Key_Delete)


def a_deleted():
    h.check("A Delete takes it away", not circles(), s["sketch"].Geometry)
    h.ribbon("Undo") if "Undo" in h.ribbon_buttons() else Gui.runCommand("Std_Undo")


def a_undone():
    h.check("A Undo brings it back", len(circles()) == 1, s["sketch"].Geometry)
    h.click_empty()


def b_double():
    h.double_click(at(20, 0))


def b_check():
    h.check("B the rectangle's chain", picked() == ["Edge1", "Edge2", "Edge3", "Edge4"], picked())


def c_box():
    h.drag(h.screen_point(at(44, 20)), h.screen_point(at(36, 10)))


def c_check():
    lines = [
        "Edge%d" % (i + 1)
        for i, g in enumerate(s["sketch"].Geometry)
        if g.TypeId == "Part::GeomLineSegment" and abs(g.StartPoint.x + g.EndPoint.x - 80) < 1e-6
    ]
    h.check("C a crossing box takes the right side", picked() == lines, (picked(), lines))


def finish():
    h.press(QtCore.Qt.Key_Escape)
    h.ribbon("Finish Sketch")


def d_create():
    h.check("closed", h.in_sketch() is None)
    h.check("the block still stands there", s["body"].getGlobalPlacement().isSame(STANDS, 1e-9))
    h.fit()
    h.ribbon("Create Sketch")


def d_face():
    h.click(at(4, 5, 20))


def d_opened():
    s["top"] = h.in_sketch()
    h.check("D a sketch on the block's top", s["top"] is not None)
    squarely("D ...looked at squarely")
    h.press("l")


def d_line():
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)
    lines = [g for _i, g in si.lines(s["top"])]
    h.check("D one line", len(lines) == 1, s["top"].Geometry)
    if lines:
        h.check("D ...from the corner", lines[0].StartPoint.Length < 1e-6, lines[0])
        h.check("D ...to the click", (lines[0].EndPoint - V(12, 8, 0)).Length < 0.5, lines[0])
    h.check(
        "D ...tied to the projected corner",
        "Coincident" in si.constraint_types(s["top"]),
        si.constraint_types(s["top"]),
    )
    h.shot("top")


def e_edit():
    h.check("D Finish Sketch", h.in_sketch() is None)
    from fission180 import sketch_ui

    sketch_ui.edit_sketch(s["top"])


def e_check():
    h.check("E open again", h.in_sketch() is s["top"])
    squarely("E ...looked at squarely")


def e_undo():
    Gui.runCommand("Std_Undo")


def e_redo():
    Gui.runCommand("Std_Redo")


def e_done():
    bad = [o.Label for o in doc().Objects if "Invalid" in o.State]
    h.check("E nothing broken", not bad, bad)
    h.check("E the block still stands there", s["body"].getGlobalPlacement().isSame(STANDS, 1e-9))


h.run(
    "sketch_moved_component",
    si.watched(
        [
            setup,
            a_open,
            a_opened,
            click(20, 15),
            click(25, 15),
            a_drawn,
            click(20, 20),
            a_picked,
            a_deleted,
            a_undone,
            b_double,
            b_check,
            h.click_empty,
            c_box,
            c_check,
            finish,
            d_create,
            d_face,
            d_opened,
            click(0, 0, 20),
            click(12, 8, 20),
            d_line,
            finish,
            e_edit,
            e_check,
            finish,
            e_undo,
            e_redo,
            e_done,
        ]
    ),
    paced_by="state",
)
