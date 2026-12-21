# SPDX-License-Identifier: LGPL-2.1-or-later
"""Esc ends Project, also after it projected something (the bug hunt of 2026-12-21): FreeCAD
then left the tool's cursor on the view, Fission 180 read from it that Project still ran, and
the next click on a face, meant to select, projected its edges.

Setup (in code): a block 40 x 30 x 20 and an open sketch on XY; its top's front edge projected.

  A  P, a click on the block's right side (its edges come in), Esc, a click on the top face:
     nothing more is projected
     The same ended with Enter, after a click on the front
  B  the Circle tool, the pointer on the top face, Esc, a click right there with the mouse kept
     still, then one elsewhere: nothing is drawn
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
TOP = V(30, 20, 20)


def sketch():
    return s["sketch"]


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("EscClick")
    body = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    base = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(base, 0, 0, 40, 30)
    doc.recompute()
    block = extrude.make(body, base, {"distance": 20.0})
    doc.recompute()
    edge = next(
        i
        for i, e in enumerate(block.Shape.Edges)
        if (e.CenterOfMass - V(20, 0, 20)).Length < 1e-6
    )
    s["sketch"] = sketch_ui.create_sketch(body, xy)
    sketch().addExternal(block.Name, "Edge%d" % (edge + 1))
    doc.recompute()
    sketch_ui.open_sketch(sketch())
    h.view().viewIsometric()
    h.view().fitAll()


def tool(key):
    def step():
        s["before"] = state()
        h.press(key)

    return step


def state():
    return len(sketch().ExternalGeo), len(sketch().Geometry), len(App.ActiveDocument.UndoNames)


def rest():
    h.move(h.screen_point(TOP))
    h.view_drawn()


def side():
    h.click(V(40, 18, 10))


def front():
    h.click(V(20, 0, 10))


def enter():
    h.press(QtCore.Qt.Key_Return)


def side_in():
    h.check("A the face's edges are projected", state()[0] > s["before"][0], state())
    s["before"] = state()


def click_top():
    h.click(TOP)


def esc():
    from fission180 import sketch_mode

    h.check("the tool runs", sketch_mode.current().tool_running())
    h.press(QtCore.Qt.Key_Escape)


def click_there():
    """The button alone: no move comes with it, as from a hand that keeps still."""
    pos = h.screen_point(TOP)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def nothing(letter, what):
    def check():
        h.check("%s %s" % (letter, what), state() == s["before"], (state(), s["before"]))

    return check


def click_elsewhere():
    si.click(V(-10, -6, 0))


def finish():
    h.press(QtCore.Qt.Key_Escape)
    h.ribbon("Finish Sketch")


h.run(
    "sketch_esc_click",
    si.watched(
        [
            setup,
            tool("p"),
            side,
            side_in,
            esc,
            click_top,
            nothing("A", "nothing projected by the click after Esc"),
            tool("p"),
            front,
            side_in,
            enter,
            click_top,
            nothing("A", "nothing projected by the click after Enter"),
            tool("c"),
            rest,
            esc,
            click_there,
            click_elsewhere,
            nothing("B", "nothing drawn by the clicks after Esc"),
            finish,
        ]
    ),
    paced_by="state",
)
