# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch opened on a view that already looks at it: its two axis lines have their ends (FreeCAD
sets them only when the camera moves; until then it drew and picked the lines through whatever memory
followed their one point), and a click on the upright axis lands on it, not at the origin.

By hand: an ellipse from its middle (0, 0), a first axis to (30, 0) and a click at (0, 15): radii
30 and 15 (to the pixel: nothing is there to snap to)."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def lines():
    """(the ends of the level and the upright axis line in the open sketch, how many each has)."""
    from fission180 import sketch_mode

    root = Gui.ActiveDocument.ActiveView.getSceneGraph()
    ends, _parent = sketch_mode.find_node(root, "RootCrossCoordinate")
    count, _parent = sketch_mode.find_node(root, "RootCrossLineSet")
    if ends is None or count is None:
        return [], []
    return [tuple(ends.point[i].getValue()) for i in range(ends.point.getNum())], list(count.numVertices.getValues(0))


def finish():
    s["camera"] = Gui.ActiveDocument.ActiveView.getCameraOrientation()
    h.ribbon("Finish Sketch")


def again():
    h.check("left the sketch", h.in_sketch() is None)
    Gui.ActiveDocument.ActiveView.setCameraOrientation(s["camera"])
    h.view_drawn()
    Gui.ActiveDocument.setEdit(s["sk"])


def measured():
    h.wait_for(lambda: len(lines()[0]) == 4 and lines()[0][0][0] < 0.0 < lines()[0][1][0], "FreeCAD measured the axis lines")
    ends, count = lines()
    h.check("one level line, one upright line, both through the origin", count == [2, 2]
            and ends[0][1] == ends[1][1] == 0.0 and ends[2][0] == ends[3][0] == 0.0
            and ends[0][0] < -30 and ends[1][0] > 30 and ends[2][1] < -15 and ends[3][1] > 15, (ends, count))


def one_point():
    """As FreeCAD 1.1.4 makes the two lines: one point for all four ends."""
    from fission180 import sketch_mode

    ends, _parent = sketch_mode.find_node(Gui.ActiveDocument.ActiveView.getSceneGraph(), "RootCrossCoordinate")
    ends.point.setNum(1)
    sketch_mode.current().axes.apply()
    h.check("one point becomes four ends at once", len(lines()[0]) == 4, lines())


def ellipse():
    si.menu_item("CREATE", "Ellipse")


def lit(point):
    st.hover(point)
    return tuple(Gui.Selection.getPreselection().SubElementNames)


def hovered():
    h.check("the upright axis lights up as itself", lit(V(0, 15, 0)) == ("V_Axis",), lit(V(0, 15, 0)))
    h.check("the level axis lights up as itself", lit(V(30, 0, 0)) == ("H_Axis",), lit(V(30, 0, 0)))


def clicks():
    for point in (V(0, 0, 0), V(30, 0, 0), V(0, 15, 0)):
        st.click(point)


def drawn():
    curves = [c for c in st.sketch().Geometry if c.TypeId == "Part::GeomEllipse"]
    h.check("the ellipse is 30 and 15 in radius", len(curves) == 1 and abs(curves[0].MajorRadius - 30.0) < 0.5
            and abs(curves[0].MinorRadius - 15.0) < 0.5, [str(c) for c in st.sketch().Geometry])
    st.esc()


h.run("sketch_axis_lines", si.watched(st.start_steps("SketchAxisLines") + [
    finish, again, measured, one_point, measured, ellipse, hovered, clicks, drawn]), paced_by="state")
