# SPDX-License-Identifier: LGPL-2.1-or-later
"""The manipulator's handles turn the drawing plane of a 3D sketch (Fusion's do; before, a
slanted line took typing its angle and rise: the open list of 2026-12-22). Real input only.

A sketch on XY, 3D Sketch on, Line; the origin.
  A  the ball of the X handle dragged 30 degrees: the planes turn with it, in steps of 5; the
     hint says so
  B  a click 20 out along the turned plane's Y: the line runs there, 30 degrees up
  C  length 10 and angle 90 typed: 10 more along the same slanted direction
  D  a click on a ball straightens the planes again; the next command starts straight too
  E  with straight planes a click on a ball is a click like any other: the point goes there
"""

import math

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
UP = V(0, math.cos(math.radians(30)), math.sin(math.radians(30)))


def layer():
    from fission180 import sketch3d_ui

    return sketch3d_ui.layer(st.session(), create=False)


def points():
    from fission180 import sketch3d

    obj = sketch3d.curves_of(s["sk3d"])
    return [V(*p) for p in sketch3d.resolved_points(obj, s["sk3d"])] if obj is not None else []


def pixel(point):
    return h.screen_point(s["sk3d"].getGlobalPlacement().multVec(V(*point)))


def click(point):
    pos = pixel(point)
    h.pointer_to(h.gl_widget(), pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def setup():
    from fission180 import grid_ui

    s["sk3d"] = st.sketch()
    grid_ui.set_snap(False)
    view = h.view()
    view.setViewDirection((-0.75, 0.45, -0.5))
    view.getCameraNode().height.setValue(110.0)
    from fission180 import sketch3d_ui

    sketch3d_ui.set_on(st.session(), True)


def line():
    si.menu_item("CREATE", "Line")


def origin():
    h.check("the 3D line runs", st.tool_title() == "3D Line", st.tool_title())
    click((0, 0, 0))


def turn():
    tool = st.tool()
    ball = tool.manipulator.handles.get("X")
    if not h.check("A the X handle is shown", ball is not None, tool.manipulator.handles):
        return
    a = math.radians(30)
    x, y, z = ball
    to = (x, y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a))
    h.drag(pixel(ball), pixel(to), steps=8)


def turned():
    frame = layer().turn
    h.check("A the planes are turned", frame is not None, frame)
    if frame is not None:
        up = V(*frame[1])
        h.check("A by 30 degrees about X", (up - UP).Length < 1e-6, tuple(up))
    h.check("A the hint says so", "turned" in st.tool().hint_text(), st.tool().hint_text())
    h.check("A no point was placed by it", len(st.tool().chain) == 1, st.tool().chain)
    click(tuple(UP * 20))


def slanted():
    pts = points()
    h.check("B a line on the turned plane", len(pts) == 2, pts)
    if len(pts) == 2:
        off = (pts[1] - UP * 20).Length
        h.check("B 20 out and 30 degrees up", off < 0.5, (tuple(pts[1]), off))
    h.pointer_to(h.gl_widget(), pixel(tuple(UP * 32)))
    st.keys("10\t90\n")


def typed():
    pts = points()
    h.check("C a second line", len(pts) == 3, pts)
    if len(pts) == 3:
        d = pts[2] - pts[1]
        h.check("C 10 long", abs(d.Length - 10) < 1e-6, d.Length)
        h.check("C at 90 degrees in the turned plane", (d - UP * 10).Length < 1e-6, tuple(d))
    ball = st.tool().manipulator.handles["Z"]
    pos = pixel(ball)
    h.pointer_to(h.gl_widget(), pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


def straight():
    h.check("D a click on a ball: straight again", layer().turn is None, layer().turn)
    h.check("D and no point was placed", len(points()) == 3, len(points()))
    layer().turn = ((0, 1, 0), (-1, 0, 0), (0, 0, 1))
    st.esc()
    st.esc()


def again():
    h.check("D the next Line starts on straight planes", layer().turn is None, layer().turn)
    click((0, -30, 0))


def on_ball():
    ball = st.tool().manipulator.handles["Z"]
    s["ball"] = V(*ball)
    click(ball)


def drawn():
    chain = [V(*p) for p, _tie in st.tool().chain]
    h.check("E a click on a ball of straight planes draws there",
            len(chain) == 2 and (chain[1] - s["ball"]).Length < 0.5, (chain, s["ball"]))
    st.esc()
    st.esc()


def done():
    h.ribbon("Finish Sketch")


h.run(
    "sketch3d_turned_plane",
    st.start_steps("Sketch3DTurned")
    + [setup, line, origin, turn, turned, slanted, typed, straight, line, again, on_ball, drawn, done],
    paced_by="state",
)
