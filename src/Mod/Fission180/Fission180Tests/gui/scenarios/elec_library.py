# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor in the real window, with mouse and keys (electronics_library_ui.py).

  A  Library of an electronics design: the tab, its ribbon, the list with a search
  B  New Part: name, pins typed in the table, the box draws itself
  C  Package Generator, Connect by Name and by clicking; a pad put by hand with P; the gap is told; Undo
  D  3D Model: the generator's shape, then a STEP file, dragged in the view from the front
  E  Edit a Copy of one of Fission 180's own
  F  Place in Schematic: the part hangs on the pointer and is placed
  G  saved, closed, opened: the same part with its 3D model, without the file
  H  Dark, Light, Neon Lights
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

G, MM = 2_540_000, 1_000_000
state = {}


def ui():
    from fission180 import electronics_library_ui

    return electronics_library_ui


def ops():
    from fission180.ecad import lib_ops

    return lib_ops


def page():
    return ui().current()


def canvas():
    return page().canvas


def pixel(x, y):
    px, py = canvas().view.to_px(x, y)
    return QtCore.QPoint(round(px), round(py))


def click(x, y, button=QtCore.Qt.LeftButton, mods=QtCore.Qt.NoModifier):
    h.pointer_to(canvas(), pixel(x, y))
    QtTest.QTest.mouseClick(canvas(), button, mods, pixel(x, y))
    h.settle()


def key(which, mods=QtCore.Qt.NoModifier):
    QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget() or canvas(), which, mods)
    h.settle()


def press(button):
    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    h.settle()


def fill(window, label, text):
    """A line of a window, typed."""
    box = window.box.box(label)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
    h.settle()


def ok(window):
    press(window.buttons.button(QtWidgets.QDialogButtonBox.Ok))


def cell(row, column, text):
    """Typed into the pins' table, as a person does: click, type, Enter."""
    table = page().pins.table
    table.setFocus()
    table.setCurrentCell(row, column)
    table.editItem(table.item(row, column))
    h.settle()
    editor = table.viewport().findChild(QtWidgets.QLineEdit)
    if editor is None:
        h.check("B  the cell can be typed in", False, (row, column, table.rowCount()))
        return
    editor.selectAll()
    QtTest.QTest.keyClicks(editor, text)
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)
    h.settle()


def a_new():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ElecLib")
    Gui.runCommand("Fission180_NewElectronicsDesign")


def _in_front():
    from fission180 import electronics_ui

    return electronics_ui.STATE["kind"]


a_new.done = lambda: _in_front() == "elec_schematic"
a_new.done_what = "the schematic is in front"


def a_open():
    Gui.runCommand("Fission180_ElecLibrary")


a_open.done = lambda: page() is not None
a_open.done_what = "the library is in front"


def a_checks():
    h.check("A1 the ribbon shows LIBRARY", _in_front() == "elec_library", _in_front())
    active = [name for name in ui().COMMANDS if name in Gui.listCommands() and Gui.Command.get(name).isActive()]
    h.check("A2 its commands work", len(active) == len(ui().COMMANDS), sorted(set(ui().COMMANDS) - set(active)))
    panel = page().list
    panel.search.setFocus()
    QtTest.QTest.keyClicks(panel.search, "led 0805")
    QtTest.QTest.keyClick(panel.search, QtCore.Qt.Key_Return)
    h.settle()
    h.check("A3 the search finds it", panel.tree.topLevelItemCount() >= 1, panel.words.text())
    panel.choose("LED 0805")
    h.settle()
    h.check("A4 it shows", page().name == "LED 0805" and bool(canvas().scene.items), page().name)
    h.shot("list")


def b_new():
    Gui.runCommand("Fission180_ElecLibComponent")


b_new.done = lambda: page().dialog is not None
b_new.done_what = "the window for the new part is open"


def b_pins():
    window = page().dialog
    fill(window, "Name", "REG1")
    fill(window, "Description", "A little regulator")
    h.shot("new_part")
    ok(window)
    h.check("B1 the part is there", page().name == "REG1" and page().is_own(), page().name)
    for row, (number, name) in enumerate((("1", "VCC"), ("2", "OUT"), ("3", "GND"))):
        cell(row, 0, number)
        cell(row, 1, name)
    pins = {pin.number: pin.name for pin in page().symbol.pins}
    h.check("B2 three pins", pins == {"1": "VCC", "2": "OUT", "3": "GND"}, pins)
    page().do("Pin", ops().set_pin, next(n for n, pin in enumerate(page().symbol.pins) if pin.number == "2"), side="right", kind="output")
    canvas().fit()
    h.settle()
    n, pin = next((n, pin) for n, pin in enumerate(page().symbol.pins) if pin.number == "2")
    click(pin.x, -pin.y)
    h.check("B3 a click chooses the pin", canvas().selection == [("pin", n)], canvas().selection)
    h.shot("symbol")


def c_generator():
    page().dialog = None
    Gui.runCommand("Fission180_ElecLibGenerator")


c_generator.done = lambda: page().dialog is not None
c_generator.done_what = "the generator's window is open"


def c_footprint():
    window = page().dialog
    window.family.setCurrentIndex(window.family.findData("sot23"))
    window.family.activated.emit(window.family.currentIndex())
    h.settle()
    h.shot("generator")
    ok(window)
    h.check("C1 the footprint", page().view == "footprint" and len(page().footprint.pads) >= 3, len(page().footprint.pads) if page().footprint else None)
    page().show_panel(page().joins)
    press(page().joins.by_name)
    h.check("C2 every pin has its pad", not ops().gaps(page().design, "REG1"), ops().gaps(page().design, "REG1"))
    h.shot("connect")


def c_pad():
    count = len(page().footprint.pads)
    canvas().setFocus()
    key(QtCore.Qt.Key_P)
    h.check("C3 P is SMD Pad here", canvas().tool.name == "SMD Pad", canvas().tool.name)
    click(0, 3 * MM)
    key(QtCore.Qt.Key_Escape)
    h.check("C4 a pad more, numbered on", len(page().footprint.pads) == count + 1, [pad.number for pad in page().footprint.pads])
    state["count"] = count
    h.shot("footprint")
    Gui.runCommand("Std_Undo")


c_pad.done = lambda: len(page().footprint.pads) == state["count"]
c_pad.done_what = "Undo takes the pad back"


def d_model():
    import Part

    page().show_view("model")
    h.settle()
    h.check("D1 the generator's own shape", page().models.box is not None, page().model_said)
    canvas().fit()
    h.settle()
    h.shot("model")
    path = os.path.join(tempfile.mkdtemp(), "block.step")
    Part.makeBox(4, 3, 2, App.Vector(7, 7, 7)).exportStep(path)
    page().model_from_file(path)
    os.remove(path)
    canvas().fit()
    h.settle()
    h.check("D2 the file's shape stands on the board", abs(page().models.box[2]) < 1e-3 and abs(page().models.box[5] - 2) < 1e-3, page().models.box)
    x1, y1, _z1, x2, y2, _z2 = page().models.box
    h.check("D2 over the middle of the pads", abs(x1 + x2) < 1e-3 and abs(y1 + y2) < 1e-3, page().models.box)
    spot = page().models.spots()["front"]
    x, y = (spot[0] + spot[2]) / 2, (spot[1] + spot[3]) / 2
    canvas().drag(x, y, x, y - MM)
    h.settle()
    h.check("D3 dragged up by a millimetre", abs(page().models.box[2] - 1) < 0.06, page().models.box)
    h.shot("step")
    App.ActiveDocument.undo()
    h.settle()
    h.check("D4 Undo puts it back on the board", abs(page().models.box[2]) < 1e-3, page().models.box)


def e_copy():
    page().list.search.clear()
    page().list.fill()
    page().show_panel(page().list)
    page().list.choose("LED 0805")
    h.settle()
    page().dialog = None
    press(page().list.edit)


e_copy.done = lambda: page().dialog is not None
e_copy.done_what = "it asks for the copy's name"


def e_checks():
    ok(page().dialog)
    h.check("E1 the copy is the design's own", page().is_own() and page().name != "LED 0805", page().name)
    h.shot("copy")
    page().list.choose("REG1")
    h.settle()


def f_place():
    page().show_panel(page().about)
    h.settle()
    h.shot("part")
    press(page().about.place)


def sch():
    from fission180 import electronics_sch_ui

    return electronics_sch_ui.current()


f_place.done = lambda: sch() is not None and sch().canvas.tool.name == "Place Component"
f_place.done_what = "the part hangs on the pointer in the schematic"


def f_checks():
    sheet = sch().canvas
    px, py = sheet.view.to_px(30 * G, 20 * G)
    spot = QtCore.QPoint(round(px), round(py))
    h.pointer_to(sheet, spot)
    QtTest.QTest.mouseClick(sheet, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    key(QtCore.Qt.Key_Escape)
    h.check("F1 it is placed", sorted(sch().nets.parts) == ["U1"], sorted(sch().nets.parts))
    h.check("F2 Place Component lists it too", sch().place_panel.choose("REG1"), "")
    h.settle()
    h.shot("placed")


def g_save():
    from fission180 import electronics

    state["file"] = os.path.join(tempfile.mkdtemp(), "lib.FCStd")
    doc = App.ActiveDocument
    state["before"] = electronics.read(electronics.designs(doc)[0]).library.to_dict()
    doc.saveAs(state["file"])
    App.closeDocument(doc.Name)
    h.settle()
    App.openDocument(state["file"])
    h.settle()
    found = electronics.designs(App.ActiveDocument)
    h.check("G1 the library is the same", electronics.read(found[0]).library.to_dict() == state["before"])
    ui().open_editor(found[0])


g_save.done = lambda: page() is not None
g_save.done_what = "the library opens again"


def g_checks():
    page().show_part("REG1", "model")
    h.settle()
    h.check("G2 its 3D model is there", page().models.box is not None and not page().model_said, page().model_said)


def g_file():
    """File > Import Electronics (and a drop) of a library: this tab asks what of it, under which license, from where."""
    from fission180 import electronics, electronics_files

    path = os.path.join(tempfile.mkdtemp(), "Bought.kicad_sym")
    with open(path, "w", encoding="utf-8") as file:
        file.write('(kicad_symbol_lib (version 20241209) (generator "x") (symbol "Thing" (property "Reference" "U" (at 0 0 0)) (symbol "Thing_1_1" (pin input line (at 0 0 0) (length 2.54) (name "A") (number "1")))))')
    electronics_files.import_into(App.ActiveDocument, path)
    h.settle()
    window = page().dialog
    window.license.setText("CC0")
    h.shot("import")
    said = ok(window)
    part = ops().find(page().design, "Thing")
    h.check("G3 File > Import asks and keeps the license", not said and part.origin.get("license") == "CC0", (said, part.origin))
    h.check("G4 with the file as its source", part.origin.get("source") == "Bought.kicad_sym", part.origin)
    if page().dialog is not None:
        page().dialog.reject()
    App.ActiveDocument.undo()
    h.check("G5 Undo takes it out", all(one.name != "Thing" for one in electronics.read(page().obj).library.parts))
    page().show_part("REG1")


def h_looks():
    from fission180 import theme

    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        for view in ("symbol", "footprint", "model"):
            page().show_view(view)
            h.settle()
            h.shot("%s_%s" % (look, view))


h.run(
    "elec_library",
    [a_new, a_open, a_checks, b_new, b_pins, c_generator, c_footprint, c_pad, d_model, e_copy, e_checks, f_place, f_checks, g_save, g_checks, g_file, h_looks],
    paced_by="state",
)
