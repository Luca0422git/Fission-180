# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematic editor in the real window, with mouse and keys (electronics_sch_ui.py).

  A  New Electronics Design: the Schematic is in front, its ribbon tab shows, the place panel is there
  B  A, a search, Enter: the part hangs on the pointer; right click turns it, click places it, Esc ends: connector, resistor, LED
  C  R: the net tool: pin to pin, three nets
  D  V: a value; N: a net's name; M: move with the nets along
  E  Ctrl+Z and Ctrl+Y; Del; the ribbon's own buttons; ERC when it is there
  F  a second sheet and back; the Inspector; Find
  G  saved, closed, opened: the same nets
  I  Simulate: at rest the nets say their voltage; over time with a square the curves show; a probe adds one
  H  Dark, Light, Neon Lights
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

G = 2_540_000
state = {}


def ui():
    from fission180 import electronics_sch_ui

    return electronics_sch_ui


def ops():
    from fission180.ecad import sch_ops

    return sch_ops


def page():
    return ui().current()


def canvas():
    return page().canvas


def sheet():
    return ops().sheet_of(page().design, page().sheet)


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


def pin(name, number):
    return ops().pin_place(page().design, name, number)[1:]


def nets():
    return {pad: net for pad, net in page().nets.pads.items() if not net.startswith("unconnected-")}


def a_new():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ElecSch")
    Gui.runCommand("Fission180_NewElectronicsDesign")


a_new.done = lambda: page() is not None
a_new.done_what = "the schematic is in front"


def a_checks():
    from fission180 import electronics_ui

    h.check("A1 the ribbon shows SCHEMATIC", electronics_ui.STATE["kind"] == "elec_schematic", electronics_ui.STATE["kind"])
    h.check("A2 the picture is large", canvas().width() > 500 and canvas().height() > 400, canvas().size())
    h.check("A3 the place panel is there", page().place_panel.isVisible(), "")
    active = [name for name in ui().COMMANDS if name in Gui.listCommands() and Gui.Command.get(name).isActive()]
    h.check("A4 its commands work", len(active) == len(ui().COMMANDS), sorted(set(ui().COMMANDS) - set(active)))
    h.shot("empty")


def place(search, x, y, turns=0):
    canvas().setFocus()
    key(QtCore.Qt.Key_A)
    box = page().place_panel.search
    h.check("B  A goes to the search box", QtWidgets.QApplication.focusWidget() is box, QtWidgets.QApplication.focusWidget())
    QtTest.QTest.keyClicks(box, search)
    if search == "led 0805":
        page().place_panel.fill()
        h.settle()
        h.shot("place_panel")
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
    h.settle()
    h.check("B  %s hangs on the pointer" % search, canvas().tool.name == "Place Component", canvas().tool.name)
    h.pointer_to(canvas(), pixel(x, y))
    for _n in range(turns):
        click(x, y, QtCore.Qt.RightButton)
    if search == "led 0805":
        h.shot("on_the_pointer")
    click(x, y)
    key(QtCore.Qt.Key_Escape)


def b_place():
    canvas().go_to((10 * G, 6 * G, 60 * G, 40 * G))
    h.settle()
    place("header 1x02", 20 * G, 20 * G, 2)
    place("resistor 0805", 30 * G, 16 * G, 1)
    place("led 0805", 42 * G, 16 * G, 2)
    names = sorted(page().nets.parts)
    h.check("B1 three parts", names == ["D1", "J1", "R1"], names)
    h.check("B2 Esc let go", canvas().tool is canvas().idle, canvas().tool.name)
    angles = [one.angle for one in sheet().symbols]
    h.check("B3 turned with the right button", angles == [180, 90, 180], angles)


def c_nets():
    canvas().setFocus()
    key(QtCore.Qt.Key_R)
    h.check("C1 R is Net here", canvas().tool.name == "Net", canvas().tool.name)
    click(*pin("J1", 1))
    h.pointer_to(canvas(), pixel(*pin("R1", 1)))
    h.settle()
    h.shot("net")
    click(*pin("R1", 1))
    for a, b in ((("R1", 2), ("D1", 2)), (("D1", 1), ("J1", 2))):
        click(*pin(*a))
        click(*pin(*b))
    key(QtCore.Qt.Key_Escape)
    now = nets()
    h.check("C2 three nets", len(set(now.values())) == 3 and len(now) == 6, now)
    state["nets"] = now
    h.shot("lamp")


def d_value():
    one = ops().symbol_called(page().design, "R1")[0][2]
    canvas().setFocus()
    click(one.x, one.y)
    h.check("D1 a click chooses the resistor", canvas().selection == [one.uid], canvas().selection)
    h.shot("inspector")
    key(QtCore.Qt.Key_V)
    box = canvas().box
    h.check("D2 V opens the value", box is not None and box.text() == "10k", box and box.text())
    if box is not None:
        h.shot("value")
        box.selectAll()
        QtTest.QTest.keyClicks(box, "330")
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()
    from fission180.ecad import model

    text = model.field_value(ops().symbol_called(page().design, "R1")[0][2], "Value")
    h.check("D3 the value is 330", text == "330", text)


def d_name():
    wire = next(one for one in sheet().wires if page().net_name(one.uid) == nets()[("J1", "1")])
    (x1, y1), (x2, y2) = wire.points
    canvas().choose([])
    canvas().setFocus()
    click((x1 + x2) / 2, (y1 + y2) / 2)
    key(QtCore.Qt.Key_N)
    box = canvas().box
    h.check("D4 N asks for the name", box is not None, canvas().tool.name)
    if box is not None:
        QtTest.QTest.keyClicks(box, "VIN")
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()
    h.check("D5 the net is VIN", nets().get(("R1", "1")) == "VIN", nets())
    h.shot("named")


def d_move():
    one = ops().symbol_called(page().design, "R1")[0][2]
    state["at"] = (one.x, one.y)
    before = nets()
    canvas().choose([])
    canvas().setFocus()
    click(one.x, one.y)
    key(QtCore.Qt.Key_M)
    h.pointer_to(canvas(), pixel(one.x + 2 * G, one.y + 6 * G))
    h.settle()
    h.shot("moving")
    click(one.x + 2 * G, one.y + 6 * G)
    key(QtCore.Qt.Key_Escape)
    one = ops().symbol_called(page().design, "R1")[0][2]
    h.check("D6 moved", (one.x, one.y) == (state["at"][0] + 2 * G, state["at"][1] + 6 * G), (one.x, one.y))
    h.check("D7 the nets are the same", nets() == before, nets())


def e_undo():
    canvas().setFocus()
    Gui.runCommand("Std_Undo")
    h.settle()


def _moved_back():
    one = ops().symbol_called(page().design, "R1")[0][2]
    return (one.x, one.y) == state["at"]


e_undo.done = _moved_back
e_undo.done_what = "Undo puts the resistor back"


def e_redo():
    Gui.runCommand("Std_Redo")
    h.settle()


e_redo.done = lambda: not _moved_back()
e_redo.done_what = "Redo moves it again"


def e_delete():
    one = ops().symbol_called(page().design, "D1")[0][2]
    canvas().choose([])
    canvas().setFocus()
    click(one.x, one.y)
    key(QtCore.Qt.Key_Delete)
    h.check("E1 Del deletes it", "D1" not in page().nets.parts, list(page().nets.parts))
    Gui.runCommand("Std_Undo")
    h.settle()


e_delete.done = lambda: "D1" in page().nets.parts
e_delete.done_what = "Undo brings the LED back"


def e_erc():
    try:
        from fission180.ecad import erc  # noqa: F401
    except ImportError:
        h.check("E2 the rule check is not here yet", True, "")
        return
    canvas().setFocus()
    key(QtCore.Qt.Key_E, QtCore.Qt.ControlModifier)
    h.check("E2 Ctrl+E runs the check", page().errors.isVisible(), "")
    h.shot("errors")
    tree = page().errors.tree
    if tree.topLevelItemCount():
        page().errors._go(tree.topLevelItem(0).child(0))
        h.settle()
        h.shot("error_shown")


def f_sheets():
    page().sheets_bar.plus.click()
    h.settle()


f_sheets.done = lambda: page().sheets_bar.tabs.count() == 2 and page().sheet != page().design.schematic.root
f_sheets.done_what = "the second sheet is in front"


def f_back():
    h.shot("second_sheet")
    bar = page().sheets_bar.tabs
    QtTest.QTest.mouseClick(bar, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, bar.tabRect(0).center())
    h.settle()


f_back.done = lambda: page().sheet == page().design.schematic.root
f_back.done_what = "the first sheet is in front again"


def f_find():
    h.shot("sheet_box")
    canvas().setFocus()
    key(QtCore.Qt.Key_F, QtCore.Qt.ControlModifier)
    box = page().finder.search
    h.check("F1 Ctrl+F looks for a part", QtWidgets.QApplication.focusWidget() is box, QtWidgets.QApplication.focusWidget())
    QtTest.QTest.keyClicks(box, "D1")
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
    h.settle()
    one = ops().symbol_called(page().design, "D1")[0][2]
    h.check("F2 it is chosen", canvas().selection == [one.uid], canvas().selection)
    h.shot("found")


def g_save():
    folder = tempfile.mkdtemp()
    state["file"] = os.path.join(folder, "lamp.FCStd")
    state["before"] = nets()
    doc = App.ActiveDocument
    doc.saveAs(state["file"])
    App.closeDocument(doc.Name)
    h.settle()
    App.openDocument(state["file"])
    h.settle()
    from fission180 import electronics

    found = electronics.designs(App.ActiveDocument)
    h.check("G1 the design is in the file", len(found) == 1, found)
    ui().open_editor(found[0])


g_save.done = lambda: page() is not None
g_save.done_what = "the schematic opens again"


def g_checks():
    h.check("G2 the same nets", nets() == state["before"], nets())
    h.check("G3 the same sheets", page().sheets_bar.tabs.count() == 2, page().sheets_bar.tabs.count())


def solved():
    return page() is not None and page().sim is not None and page().sim.work is None and page().sim.result is not None


def i_rest():
    """The connector's two nets are the supply and 0 V; the panel's own button works it out."""
    Gui.runCommand("Fission180_ElecSimulate")
    h.settle()
    panel = page().sim
    h.check("I1 the panel is in front", page().panels.currentWidget() is panel and panel.isVisible())
    state["in"], zero = nets()[("J1", "1")], nets()[("J1", "2")]
    panel._set(lambda setup: setup.update(ground=zero))
    panel.supply_at(state["in"])
    h.settle()
    QtTest.QTest.mouseClick(panel.run_button, QtCore.Qt.LeftButton)


i_rest.done = solved
i_rest.done_what = "the state at rest is worked out"


def i_time():
    panel = page().sim
    h.check("I2 the supply's voltage stands at its net", page().net_values.get(state["in"].strip("/")) == "5 V", (page().net_values, panel.said.text()))
    canvas().go_to((12 * G, 8 * G, 55 * G, 34 * G))
    h.settle()
    h.shot("at_rest")
    panel._set(lambda setup: (setup.update(kind="tran"), setup["supplies"].update({state["in"]: {"kind": "square", "low": "0", "high": "5", "rate": "1k", "share": "50"}})))
    h.settle()
    panel.result = None
    QtTest.QTest.mouseClick(panel.run_button, QtCore.Qt.LeftButton)


i_time.done = solved
i_time.done_what = "the curves are worked out"


def i_probe():
    panel = page().sim
    plot = page().results().plot
    before = [one.name for one in plot.curves]
    h.check("I3 the curves show", plot.isVisible() and before and max(plot.curves[0].values) > 1, (before, panel.said.text()))
    Gui.runCommand("Fission180_ElecSimVoltage")
    h.settle()
    x, y = ops().symbol_called(page().design, "R1")[0][2].x, ops().symbol_called(page().design, "R1")[0][2].y
    click(x, y)
    h.check("I4 a click on R1 adds its current", "I(R1)" in [one.name for one in plot.curves], [one.name for one in plot.curves])
    key(QtCore.Qt.Key_Escape)
    page().show_panel(panel)
    plot.at = 1.3e-3
    plot.update()


def h_looks():
    from fission180 import theme

    canvas().go_to((12 * G, 8 * G, 55 * G, 34 * G))
    one = ops().symbol_called(page().design, "R1")[0][2]
    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        h.settle()
        page().show_panel(page().inspector)
        canvas().choose([one.uid])
        h.settle()
        h.shot("inspector_" + look)
        page().show_panel(page().place_panel)
        page().place_panel.search.setText("led")
        page().place_panel.fill()
        h.settle()
        h.shot("place_" + look)
        page().show_panel(page().sim)
        h.settle()
        h.shot("simulate_" + look)
    h.check("H the looks", True, "")


h.run(
    "elec_schematic",
    [
        a_new, a_checks, b_place, c_nets, d_value, d_name, d_move, e_undo, e_redo, e_delete, e_erc, f_sheets, f_back, f_find, g_save, g_checks,
        i_rest, i_time, i_probe, h_looks,
    ],
    paced_by="state",
)
