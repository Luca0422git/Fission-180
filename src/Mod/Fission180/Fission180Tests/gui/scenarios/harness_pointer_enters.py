# SPDX-License-Identifier: LGPL-2.1-or-later
"""The test harness' own pointer: it comes into the window out of a tooltip that closes under it.

Qt is then told that the pointer came in, at that very pixel, and drops the move that follows as
no move at all. The harness waited 30 s for that move and the scenario failed (plastic_boss_face,
1 run in many, 2026-12-22)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h

A, B = QtCore.QPoint(700, 600), QtCore.QPoint(900, 700)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PointerEnters")


def out_of_a_tooltip():
    main = Gui.getMainWindow()
    h.pointer_to(main, main.mapFromGlobal(A))
    tip = QtWidgets.QLabel("A tooltip", None, QtCore.Qt.ToolTip)
    tip.setGeometry(B.x() - 40, B.y() - 20, 80, 40)
    tip.show()
    h.wait_for(lambda: tip.windowHandle() and tip.windowHandle().isExposed(), "the tooltip")
    real = QtGui.QCursor.setPos

    def closes_it(point):  # the pointer is on the tooltip, which closes at once
        real(point)
        tip.close()

    QtGui.QCursor.setPos = closes_it
    try:
        h.pointer_to(main, main.mapFromGlobal(B))
    finally:
        QtGui.QCursor.setPos = real
    h.check("the pointer is there", QtGui.QCursor.pos() == B, QtGui.QCursor.pos())
    h.check("and Qt has been told of a move there", h._pointer.last == B, h._pointer.last)


h.run("harness_pointer_enters", [setup, out_of_a_tooltip], paced_by="state")
