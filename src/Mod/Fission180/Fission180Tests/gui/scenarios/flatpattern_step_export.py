# SPDX-License-Identifier: LGPL-2.1-or-later
"""FLAT PATTERN > Export STEP, real input only: the U channel with a hole in a wall
(flatpattern_u_channel_dxf's), SHEET METAL > Create Flat Pattern, a click on the floor, OK; the
FLAT PATTERN tab's Export STEP: the dialog proposes "<body> flat pattern.step", the file name
typed, OK: the file read back is one solid of the flat's volume (116.52389 x 20 x 1 less the
hole, 9 pi) lying flat (1 mm high); Export STEP again with the same name: OK warns the file
exists, a second OK replaces it; an empty name is refused."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import flatpattern_steps as fs
from Fission180Tests.gui import harness as h

s = {}
FLAT_VOLUME = fs.U_FLAT * 20 - 9 * 3.14159265358979


def _clear(widget):
    """Click into the box, select everything and press Delete (real keys)."""
    from PySide6 import QtCore, QtTest, QtWidgets

    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)
    widget.setFocus()
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Delete)
    QtWidgets.QApplication.processEvents()


def panel():
    from fission180 import flatpattern_ui

    p = flatpattern_ui.ExportStepPanel.last
    return p if p is not None and not p._closed else None


def setup():
    fs.build("FlatStep", fs.U_STEPS, fs.TOP)
    s["step"] = os.path.join(fs.out_dir(), "flat_u.step")
    if os.path.exists(s["step"]):
        os.remove(s["step"])
    fs.tab("sheet_metal")


def create():
    Gui.Selection.clearSelection()
    h.ribbon("Create Flat Pattern")


def click_floor():
    h.fit()
    h.click(fs.U_TOP)


def press_ok():
    fs.settle()
    fs.ok()


def flat_made():
    fs.settle()
    h.check("FLAT PATTERN tab", fs.current_tab() == "flat_pattern", fs.current_tab())
    v = fs.flat().Shape.Solids[0].Volume
    h.check("the flat with its hole", fs.close(v, FLAT_VOLUME), v)


def export_click():
    h.ribbon("Export STEP")


def export_dialog():
    p = panel()
    h.check("Export STEP dialog open", p is not None and fs.dialog_open())
    if p is None:
        return
    h.check("a name proposed", p.path.text().endswith("flat pattern.step"), p.path.text())
    _clear(p.path)


def empty_ok():
    fs.ok()


def empty_refused():
    p = panel()
    h.check("an empty name is refused", p is not None and "name" in p.message.text())
    if p is not None:
        ui.type_into(p.path, s["step"])


def export_ok():
    fs.ok()


def read_back():
    import Part

    h.check("dialog closed", not fs.dialog_open())
    h.check("STEP written", os.path.exists(s["step"]), s["step"])
    if not os.path.exists(s["step"]):
        return
    shape = Part.read(s["step"])
    h.check("one solid", len(shape.Solids) == 1, len(shape.Solids))
    h.check("the flat's volume", fs.close(shape.Volume, FLAT_VOLUME), shape.Volume)
    bb = shape.BoundBox
    h.check("lying flat, 1 mm high", abs(bb.ZLength - 1.0) < 1e-6, bb)
    s["mtime"] = os.path.getmtime(s["step"])


def export_again():
    h.ribbon("Export STEP")


def same_name():
    p = panel()
    h.check("Export STEP open again", p is not None)
    if p is not None:
        ui.type_into(p.path, s["step"])


def first_ok():
    fs.ok()


def warned():
    p = panel()
    h.check(
        "OK warns the file exists",
        p is not None and "exists" in p.message.text(),
        p and p.message.text(),
    )


def second_ok():
    fs.ok()


def replaced():
    h.check("dialog closed after the second OK", not fs.dialog_open())
    h.check("the file is still there", os.path.exists(s["step"]))
    h.ribbon("Finish Flat Pattern")


h.run(
    "flatpattern_step_export",
    [
        setup,
        create,
        click_floor,
        press_ok,
        flat_made,
        export_click,
        export_dialog,
        empty_ok,
        empty_refused,
        export_ok,
        read_back,
        export_again,
        same_name,
        first_ok,
        warned,
        second_ok,
        replaced,
    ],
    paced_by="state",
)
