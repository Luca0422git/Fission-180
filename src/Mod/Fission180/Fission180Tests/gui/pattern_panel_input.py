# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch pattern's panel filled in as a person does (stranger_lattice). Not a scenario."""

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si


def widget(name):
    from fission180 import sketch_panel_buttons

    panel = Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchPatternPanel")
    found = (
        sketch_panel_buttons.find(panel, "Fission180Pattern" + name) if panel is not None else None
    )
    return found if h.check("the pattern panel has %s" % name, found is not None) else None


def _count(name, value):
    w = widget(name)
    if w is not None:
        QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton)
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(w, str(value))
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_Return)
        h.settle()


def fill(counter, across, up):
    """Rectangular: (quantity, spacing) across and up, then OK. `counter`: stranger_input."""
    counter.count["clicks"] += 7
    blend_steps.choose(widget("DistanceType"), "Spacing")
    for suffix, (number, apart) in (("", across), ("2", up)):
        _count("Quantity" + suffix, number)
        counter.count["keys"] += len("%d%g" % (number, apart)) + 2
        w = widget("Distance" + suffix)
        if w is not None:
            si.type_into(w, "%g" % apart)
            h.settle()
    ok = widget("OK")
    if ok is not None:
        QtTest.QTest.mouseClick(ok, QtCore.Qt.LeftButton)
        h.settle()
