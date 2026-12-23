# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole session as a person has it, mouse and keys only: a 555 blinker with a relay stage on a second sheet.

  A  New Electronics Design; ten parts by typing part of their name; values
  B  power symbols and nets; a mistake is made: the 555's RESET stays open
  C  a second sheet with the + button, its parts; the same name OUT joins the two sheets
  D  ERC finds the open pin and what else is wrong; a click goes there; it is repaired; the list is empty
  E  to the board: every part is there with its nets
"""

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
    App.newDocument("Blinker")
    Gui.runCommand("Fission180_NewElectronicsDesign")


a_new.done = lambda: page() is not None
a_new.done_what = "the schematic is in front"


def place(search, want, spots, turns=0):
    """A, type, Enter, click for each place, Esc. `want`: how the first hit begins."""
    canvas().setFocus()
    key(QtCore.Qt.Key_A)
    box = page().place_panel.search
    box.selectAll()
    QtTest.QTest.keyClicks(box, search)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
    h.settle()
    tool = canvas().tool
    name = page().words.text()
    h.check("A  %s gives %s" % (search, want), tool.name == "Place Component" and want.lower() in name.lower(), (tool.name, name))
    for x, y in spots:
        h.pointer_to(canvas(), pixel(x * G, y * G))
        if (x, y) == spots[0]:
            for _n in range(turns):
                click(x * G, y * G, QtCore.Qt.RightButton)
        click(x * G, y * G)
    key(QtCore.Qt.Key_Escape)


def value(name, text):
    one = ops().symbol_called(page().design, name)[0][2]
    canvas().choose([])
    canvas().setFocus()
    click(one.x, one.y)
    key(QtCore.Qt.Key_V)
    box = canvas().box
    if box is None:
        h.check("A  V opens the value of %s" % name, False, canvas().selection)
        return
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
    h.settle()


def a_parts():
    canvas().go_to((8 * G, 4 * G, 78 * G, 50 * G))
    h.settle()
    place("555", "NE555", [(40, 26)])
    place("resistor 0805", "Resistor 0805", [(26, 14), (26, 24), (56, 26)])
    place("electrolytic 5 mm", "Electrolytic capacitor 5 mm", [(26, 36)])
    place("capacitor 0805", "Capacitor 0805", [(33, 38), (16, 26)])
    place("led 0805 green", "LED 0805 green", [(56, 34)], 1)
    place("screw terminal 2", "Screw terminal 2", [(12, 14)], 2)
    h.shot("a_parts")
    names = sorted(page().nets.parts)
    h.check("A1 nine parts", len(names) == 9, names)
    for name, text in (("R1", "10k"), ("R2", "47k"), ("R3", "330"), ("C1", "10u")):
        value(name, text)
    from fission180.ecad import model

    said = [model.field_value(ops().symbol_called(page().design, n)[0][2], "Value") for n in ("R1", "R2", "R3", "C1")]
    h.check("A2 their values", said == ["10k", "47k", "330", "10u"], said)
    h.shot("a_values")


def wire(*ends):
    """R is in hand: from pin to pin; a pair of numbers is a place in steps of the grid."""
    for one in ends:
        click(*(pin(*one) if isinstance(one[0], str) else (one[0] * G, one[1] * G)))


def below(name, number, dy):
    x, y = pin(name, number)
    return x / G, y / G + dy


def b_power():
    place("+5v", "+5V", [below("R1", 1, -2), below("U1", 8, -3), below("C3", 1, -2)])
    place("gnd", "GND", [below("C1", 2, 2), below("U1", 1, 3), below("C2", 2, 2), below("D1", 1, 2), below("C3", 2, 2)])
    h.shot("b_power")
    canvas().setFocus()
    key(QtCore.Qt.Key_R)
    for a, b in ((("R1", 1), below("R1", 1, -2)), (("U1", 8), below("U1", 8, -3)), (("C3", 1), below("C3", 1, -2)),
                 (("C1", 2), below("C1", 2, 2)), (("U1", 1), below("U1", 1, 3)), (("C2", 2), below("C2", 2, 2)),
                 (("D1", 1), below("D1", 1, 2)), (("C3", 2), below("C3", 2, 2))):
        wire(a, b)
    wire(("R1", 2), ("R2", 1))
    wire(("R2", 2), ("C1", 1))
    wire(("R1", 2), ("U1", 7))
    wire(("C1", 1), ("U1", 2))
    wire(("U1", 2), ("U1", 6))
    wire(("U1", 5), ("C2", 1))
    wire(("U1", 3), ("R3", 1))
    wire(("R3", 2), ("D1", 2))
    key(QtCore.Qt.Key_Escape)
    now = nets()
    state["one"] = now
    h.shot("b_nets")
    h.check("B1 the timing net", now.get(("U1", "2")) == now.get(("U1", "6")) == now.get(("C1", "1")) == now.get(("R2", "2")), now)
    h.check("B1 no wire ran over another pin", len({now.get(("U1", n)) for n in "3567"} | {now.get(("U1", "2"))}) == 4, now)
    h.check("B2 power by name", now.get(("U1", "8")) == now.get(("R1", "1")) == "+5V" and now.get(("U1", "1")) == now.get(("D1", "1")) == "GND", now)


def b_names():
    """OUT gets its name; the terminal is joined by names alone."""
    x, y = pin("U1", 3)
    canvas().choose([])
    canvas().setFocus()
    click(x + G, y)
    key(QtCore.Qt.Key_N)
    box = canvas().box
    h.check("B3 N on a net asks for its name", box is not None, canvas().selection)
    if box is not None:
        QtTest.QTest.keyClicks(box, "OUT")
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()
    place("+5v", "+5V", [below("J1", 1, 0)])
    place("gnd", "GND", [below("J1", 2, 0)])
    now = nets()
    h.check("B4 a symbol on a pin joins it", now.get(("J1", "1")) == "+5V" and now.get(("J1", "2")) == "GND", now)
    h.shot("b_names")


def c_sheet():
    bar = page().sheets_bar
    QtTest.QTest.mouseClick(bar.plus, QtCore.Qt.LeftButton)


c_sheet.done = lambda: page().path.count("/") == 2
c_sheet.done_what = "the new sheet is in front"


def c_parts():
    canvas().go_to((8 * G, 4 * G, 78 * G, 50 * G))
    h.settle()
    place("resistor 0805", "Resistor 0805", [(24, 24)], 1)
    place("bc547", "BC547B", [(36, 24)])
    place("header 1x02", "Pin header 1x02", [(50, 14)])
    place("gnd", "GND", [below("Q1", 3, 2)])
    place("+5v", "+5V", [below("J2", 1, 0)])
    canvas().setFocus()
    key(QtCore.Qt.Key_R)
    wire(("R4", 2), ("Q1", 2))
    wire(("Q1", 1), ("J2", 2))
    wire(("Q1", 3), below("Q1", 3, 2))
    x, y = pin("R4", 1)
    wire(("R4", 1))
    QtTest.QTest.mouseDClick(canvas(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pixel(x - 4 * G, y))
    h.settle()
    key(QtCore.Qt.Key_Escape)
    canvas().setFocus()
    click(x - 2 * G, y)
    key(QtCore.Qt.Key_N)
    box = canvas().box
    h.check("C1 the open net asks for its name", box is not None, canvas().selection)
    if box is not None:
        QtTest.QTest.keyClicks(box, "OUT")
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()
    now = nets()
    h.check("C2 OUT is one net on both sheets", now.get(("R4", "1")) == now.get(("U1", "3")) == "OUT", now)
    h.shot("c_sheet")


def d_erc():
    canvas().setFocus()
    key(QtCore.Qt.Key_E, QtCore.Qt.ControlModifier)
    found = [one.text for one in page().findings]
    h.check("D1 ERC finds the open RESET", any("U1" in text and "4" in text for text in found), found)
    h.shot("d_erc")
    state["found"] = found
    tree = page().errors.tree
    item = next((tree.topLevelItem(0).child(n) for n in range(tree.topLevelItem(0).childCount()) if "U1" in tree.topLevelItem(0).child(n).text(0)), None) if tree.topLevelItemCount() else None
    if item is not None:
        QtTest.QTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, tree.visualItemRect(item).center())


d_erc.done = lambda: page().path.count("/") == 1
d_erc.done_what = "a click on the finding goes to the first sheet"


def d_fix():
    h.shot("d_there")
    canvas().go_to((8 * G, 4 * G, 78 * G, 50 * G))
    h.settle()
    canvas().setFocus()
    canvas().choose([])
    key(QtCore.Qt.Key_R)
    wire(("U1", 4), ("U1", 8))
    key(QtCore.Qt.Key_Escape)
    h.check("D2 RESET is on +5V", nets().get(("U1", "4")) == "+5V", nets().get(("U1", "4")))
    key(QtCore.Qt.Key_E, QtCore.Qt.ControlModifier)
    left = [one.text for one in page().findings]
    h.check("D3 only the power is left", len(left) == 2 and all("Nothing feeds" in t for t in left), left)
    h.shot("d_power")
    panel = page().errors
    for _n in range(2):
        item = panel.tree.topLevelItem(0).child(0)
        QtTest.QTest.mouseClick(panel.tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, panel.tree.visualItemRect(item).center())
        h.settle()
        h.check("D4 a button puts it right", panel.fix.isVisible() and panel.fix.text() == "Add Power Flag", panel.fix.text())
        QtTest.QTest.mouseClick(panel.fix, QtCore.Qt.LeftButton)
        h.settle()
    h.check("D5 the rules are followed", page().findings == [], [one.text for one in page().findings])
    h.shot("d_fixed")


def e_board():
    Gui.runCommand("Fission180_ElecSwitchPCB")


def _board():
    from fission180 import electronics_ui

    return electronics_ui.editor("elec_pcb")


e_board.done = lambda: _board() is not None and bool(page_design().board.footprints)
e_board.done_what = "the board has the parts"


def page_design():
    from fission180 import electronics

    return electronics.read(electronics.designs(App.ActiveDocument)[0])


def e_checks():
    design = page_design()
    names = sorted(one.reference for one in design.board.footprints)
    h.check("E1 every part is on the board", len(names) == 12, names)
    pads = {(one.reference, pad.number): pad.net for one in design.board.footprints for pad in one.pads}
    h.check("E2 with its nets", pads.get(("R4", "1")) == "OUT" and pads.get(("U1", "4")) == "+5V", {k: v for k, v in pads.items() if k[0] in ("R4", "U1")})
    said = _board().words.text() if hasattr(_board(), "words") else ""
    h.check("E3 it says so", "12 parts came" in said, said)
    h.shot("e_board")


h.run("elec_session", [a_new, a_parts, b_power, b_names, c_sheet, c_parts, d_erc, d_fix, e_board, e_checks], paced_by="state")
