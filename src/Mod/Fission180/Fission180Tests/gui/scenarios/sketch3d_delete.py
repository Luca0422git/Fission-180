# SPDX-License-Identifier: LGPL-2.1-or-later
"""Deleting a 3D line, spline or point in an open sketch, as in Fusion: click it, Delete (bug
hunt 2026-12-17: a click on a 3D line picked nothing and Delete did nothing; the only way to
get rid of a wrong 3D line was Ctrl+Z straight away). Real input only.

A sketch on XY, 3D Sketch on; the lines of sketch2_3d A: the origin straight up 20 (line 0),
then 15 along X at that height (line 1).

  A  a click on the middle of line 1 (no tool running): it is picked (drawn highlighted);
     Delete: line 1 goes, line 0 stays, the lone end point goes too; one undo step
     "Delete 3D Line"; Ctrl+Z brings it back, Ctrl+Y deletes it again; Ctrl+Z
  B  a click on line 1, Esc: the pick is dropped (the highlight goes); Delete deletes nothing
  C  a click on the top point (the triad), 5 typed, Backspace: the typing is corrected, nothing
     deleted; Esc; a click on the top point, Delete: the point goes with both lines through
     it; one undo step "Delete 3D Point"; Ctrl+Z
  D  a 3D spline (Fit Point Spline: two points on the plane, the ZX plane, one 10 up, Enter);
     a click a quarter along it picks it, Delete deletes the spline only
  E  a box dragged round everything, Delete: the 3D lines go with the sketch's own circle (the
     box took the circle only; the open list of 2026-12-21)
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import sweep_loft_steps as sw

V = App.Vector
s = st.s
TOL = 0.35  # mm: a point placed on a plane between grid lines lands within a pixel


def curves():
    from fission180 import sketch3d

    sk = s.get("sk3d")
    return sketch3d.curves_of(sk) if sk is not None else None


def points():
    from fission180 import sketch3d

    obj = curves()
    return sketch3d.resolved_points(obj, s["sk3d"]) if obj is not None else []


def vnear(p, q, tol=1e-6):
    return all(abs(p[i] - q[i]) <= tol for i in range(3))


def layer():
    from fission180 import sketch3d_ui

    return sketch3d_ui.layer(st.session(), create=False)


def click_global(point):
    """Hover, then click the global point (the sketch lies on XY: sketch = global)."""
    for f in (3.0, 1.5, 0.5, 0.0):
        h.move(h.screen_point(point + V(1.0, 0.6, 0) * f))
    h.view_drawn()
    pos = h.screen_point(point)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def click_manipulator(plane):
    """Click the middle of one of the manipulator's planes."""
    t = st.tool()
    corners = t.manipulator.corners.get(plane) if t is not None else None
    if not corners:
        h.check("the manipulator shows its %s plane" % plane, False)
        return
    mid = V(*[sum(c[i] for c in corners) / 4.0 for i in range(3)])
    click_global(s["sk3d"].getGlobalPlacement().multVec(mid))


# -- setup -------------------------------------------------------------------------------------
def setup_view():
    from fission180 import grid_ui

    s["sk3d"] = s["sk"]
    grid_ui.put("Subdivisions", 10)
    grid_ui.apply_subdivisions()
    h.view().viewIsometric()
    cam = h.view().getCameraNode()
    try:
        cam.height.setValue(90.0)
    except Exception:
        pass
    h.view().getCameraNode().position.setValue(*(V(5, 0, 10) + V(1, -1, 1) * 100))
    QtWidgets.QApplication.processEvents()


def palette_3d():
    h.check("3D Sketch starts off", not st.session() or not layer() or not layer().on)
    si.palette_click("Fission180Palette_sketch3d")


def palette_3d_on():
    h.check("A the palette's 3D Sketch box turned 3D Sketch on", layer() is not None and layer().on)
    h.press("l")


# -- A ----------------------------------------------------------------------------------------
def a_origin():
    h.check("A L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    click_global(V(0, 0, 0))


def a_plane_zx():
    t = st.tool()
    h.check(
        "A the chain starts at the origin",
        t is not None and len(t.chain) == 1 and vnear(t.chain[0][0], (0, 0, 0)),
        t and t.chain,
    )
    h.shot("A-manipulator")
    click_manipulator("ZX")


def a_up():
    h.check("A the ZX plane is the drawing plane", layer().plane == "ZX", layer().plane)
    click_global(V(0, 0, 20))


def a_plane_xy():
    obj = curves()
    h.check(
        "A a 3D line was made", obj is not None and len(obj.Lines) == 2, obj and list(obj.Lines)
    )
    pts = points()
    h.check(
        "A from the origin straight up to 20",
        len(pts) == 2 and vnear(pts[0], (0, 0, 0)) and vnear(pts[1], (0, 0, 20), TOL),
        pts,
    )
    s["top"] = pts[1] if len(pts) > 1 else (0, 0, 20)
    click_manipulator("XY")


def a_along():
    h.check("A the XY plane is the drawing plane again", layer().plane == "XY", layer().plane)
    click_global(V(15, 0, s["top"][2]))


def a_check():
    obj = curves()
    pts = points()
    h.check(
        "A two lines joined at the top point",
        obj is not None and len(obj.Lines) == 4 and list(obj.Lines)[1] == list(obj.Lines)[2],
        obj and list(obj.Lines),
    )
    h.check(
        "A the second line runs 15 along X at that height",
        len(pts) == 3 and vnear(pts[2], (15, 0, s["top"][2]), TOL),
        pts,
    )
    h.check(
        "A the shape: two edges",
        obj is not None and len(obj.Shape.Edges) == 2,
        obj and len(obj.Shape.Edges),
    )
    from fission180 import sketch_companions

    h.check(
        "A the 3D curves belong to the sketch",
        obj is not None and sketch_companions.owner(obj) is s["sk3d"],
    )
    s["end"] = pts[2] if len(pts) > 2 else (15, 0, 20)
    h.shot("A-3d-lines")
    st.esc()





def lines():
    obj = curves()
    return list(obj.Lines) if obj is not None else []


def picked_root():
    from pivy import coin

    sa = coin.SoSearchAction()
    sa.setName("Fission180Sketch3DPicked")
    sa.setInterest(coin.SoSearchAction.FIRST)
    sa.apply(h.view().getSceneGraph())
    return sa.getPath() is not None


def key(k):
    QtTest.QTest.keyClick(h.gl_widget(), k)
    QtWidgets.QApplication.processEvents()


# -- A ------------------------------------------------------------------------------------
def a_pick_line():
    h.check("A the tool ended", st.tool() is None, st.tool_title())
    Gui.Selection.clearSelection()
    s["mid"] = V(7.5, 0, s["top"][2])
    click_global(s["mid"])


def a_picked():
    h.check("A the click picked line 1", layer().picked == ("line", 1), layer().picked)
    h.check("A ...and it is drawn highlighted", picked_root())
    h.check("A ...no triad (no point was clicked)", layer().triad is None)
    s["undo"] = len(App.ActiveDocument.UndoNames)
    key(QtCore.Qt.Key_Delete)


def a_deleted():
    obj = curves()
    h.check("A Delete took line 1 only", lines() == [0, 1], lines())
    h.check("A ...and its lone end point", obj is not None and len(obj.Points) == 2, obj and len(obj.Points))
    h.check("A ...the shape is one edge", obj is not None and len(obj.Shape.Edges) == 1)
    h.check("A the pick and its highlight are gone", layer().picked is None and not picked_root())
    names = App.ActiveDocument.UndoNames
    h.check(
        "A one undo step 'Delete 3D Line'",
        len(names) == s["undo"] + 1 and names[0] == "Delete 3D Line",
        names[:3],
    )
    st.undo()


def a_undone():
    h.check("A Ctrl+Z brings line 1 back", lines() == [0, 1, 1, 2], lines())
    st.redo()


def a_redone():
    h.check("A Ctrl+Y deletes it again", lines() == [0, 1], lines())
    st.undo()


# -- B ------------------------------------------------------------------------------------
def b_pick():
    h.check("B both lines back", lines() == [0, 1, 1, 2], lines())
    click_global(s["mid"])


def b_esc():
    h.check("B picked", layer().picked == ("line", 1), layer().picked)
    st.esc()


def b_delete():
    h.check("B Esc drops the pick", layer().picked is None and not picked_root())
    key(QtCore.Qt.Key_Delete)


def b_nothing():
    h.check("B Delete with nothing picked deletes no 3D curve", lines() == [0, 1, 1, 2], lines())


# -- C ------------------------------------------------------------------------------------
def c_point():
    click_global(V(*s["top"]))


def c_type():
    h.check("C the triad is on the top point", layer().triad is not None and layer().triad.index == 1)
    st.keys("5")
    key(QtCore.Qt.Key_Backspace)


def c_typed():
    t = layer().triad
    h.check("C Backspace corrects the typing", t is not None and t.typing == "", t and t.typing)
    h.check("C ...and deletes nothing", lines() == [0, 1, 1, 2], lines())
    st.esc()


def c_point_again():
    click_global(V(*s["top"]))


def c_delete():
    h.check("C the triad is on the top point", layer().triad is not None)
    s["undo"] = len(App.ActiveDocument.UndoNames)
    key(QtCore.Qt.Key_Delete)


def c_deleted():
    obj = curves()
    h.check("C the point went with both lines through it", lines() == [], lines())
    h.check("C ...no point is left", obj is not None and len(obj.Points) == 0, obj and len(obj.Points))
    h.check("C the triad is gone", layer().triad is None)
    names = App.ActiveDocument.UndoNames
    h.check("C one undo step 'Delete 3D Point'", names[:1] == ["Delete 3D Point"], names[:3])
    st.undo()


def c_undone():
    h.check("C Ctrl+Z brings both lines back", lines() == [0, 1, 1, 2], lines())


# -- D ------------------------------------------------------------------------------------
def d_open():
    si.menu_item("CREATE", "Fit Point Spline")


def d_p1():
    h.check("D the 3D spline tool runs", st.tool_title() == "3D Spline", st.tool_title())
    click_global(V(-20, -10, 0))


def d_p2():
    click_global(V(-10, -10, 0))


def d_plane():
    click_manipulator("ZX")


def d_p3():
    click_global(V(-10, -10, 10))


def d_enter():
    st.enter()


def d_made():
    obj = curves()
    h.check("D a spline", obj is not None and len(obj.Splines) == 1, obj and list(obj.Splines))
    st.esc()
    st.esc()
    from fission180 import sketch3d

    pts = sketch3d.resolved_points(obj, s["sk3d"])
    idx = [int(i) for i in obj.Splines[0].split(",")]
    from fission180.sketch3d_ui import _spline_points

    poly = _spline_points([pts[i] for i in idx])
    s["spline_mid"] = V(*poly[len(poly) // 4])  # (its middle is a fit point: the triad)


def d_pick():
    click_global(s["spline_mid"])


def d_delete():
    h.check("D the spline is picked", layer().picked == ("spline", 0), layer().picked)
    key(QtCore.Qt.Key_Delete)


def d_deleted():
    obj = curves()
    h.check("D the spline went", obj is not None and list(obj.Splines) == [], obj and list(obj.Splines))
    h.check("D the lines stayed", lines() == [0, 1, 1, 2], lines())
    h.check("D ...with their 3 points", obj is not None and len(obj.Points) == 3, obj and len(obj.Points))


# -- E ------------------------------------------------------------------------------------
def e_draw():
    st.esc()
    sk = st.sketch()
    App.ActiveDocument.openTransaction("Circle")
    sk.addGeometry(Part.Circle(V(5, -8, 0), V(0, 0, 1), 3))
    App.ActiveDocument.commitTransaction()
    sk.solve()


def e_box():
    """A box dragged from left to right round everything drawn."""
    seen = [h.screen_point(V(*p)) for p in points()]
    seen += [h.screen_point(V(x, y, 0)) for x in (2, 8) for y in (-11, -5)]
    from Fission180Tests.gui import selection_input

    x, y = min(p.x() for p in seen) - 25, min(p.y() for p in seen) - 25
    right, low = max(p.x() for p in seen) + 25, max(p.y() for p in seen) + 25
    selection_input.drag_box(x, y, right, low)


def e_boxed():
    from fission180 import sketch_curve_picks

    held = sketch_curve_picks.selected_of(s["sk3d"])
    h.check("E the box took both 3D lines", len(held) == 2, [n for _o, n in held])
    key(QtCore.Qt.Key_Delete)


def e_deleted():
    h.check("E Delete took the 3D lines", lines() == [], lines())
    h.check("E ...and the circle", not st.sketch().GeometryCount, st.sketch().GeometryCount)


def done():
    h.ribbon("Finish Sketch")


h.run(
    "sketch3d_delete",
    st.start_steps("Sketch3DDelete")
    + [setup_view, palette_3d, palette_3d_on, a_origin, a_plane_zx, a_up, a_plane_xy, a_along, a_check,
       a_pick_line, a_picked, a_deleted, a_undone, a_redone,
       b_pick, b_esc, b_delete, b_nothing,
       c_point, c_type, c_typed, c_point_again, c_delete, c_deleted, c_undone,
       d_open, d_p1, d_p2, d_plane, d_p3, d_enter, d_made, d_pick, d_delete, d_deleted,
       e_draw, e_box, e_boxed, e_deleted,
       done],
    paced_by="state",
)
