# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does my circuit work? The verdict over the numbers of a simulation (electronics_sim_ui.py, ecad/spice_verdict.py), with the mouse.

  A  a circuit with what beginners get wrong: too small a resistor, a hot one, a capacitor for too little, a button, a chip that takes no part
  B  Simulate: the verdict stands over the numbers, each part against what it stands
  C  a click on a line shows the part; one on a finding opens the rule check's list there
  D  the button is closed: it is worked out again by itself; undo opens it
  E  the drawing changes: the verdict goes
  F  Light, Neon Lights, Dark
  G  a 555 that blinks an LED: the panel starts over time; at rest a line offers it; a click, and the verdict says how often it blinks"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

ROLE = QtCore.Qt.UserRole
LEFT = QtCore.Qt.LeftButton
CIRCUIT = [
    ("Resistor 0805", "R1", {"1": "+5V", "2": "LED_A"}, "47"),
    ("LED 0805", "D1", {"A": "LED_A", "K": "GND"}, None),
    ("Resistor 0805", "R2", {"1": "+12V", "2": "GND"}, "330"),
    ("Capacitor 0805", "C1", {"1": "+12V", "2": "GND"}, "10u/10V"),
    ("Capacitor 0805", "C2", {"1": "+5V", "2": "GND"}, "100n"),
    ("Push button 6 x 6 mm", "SW1", {"1": "+5V", "2": "KEY"}, None),
    ("Resistor 0805", "R3", {"1": "KEY", "2": "LED_B"}, "330"),
    ("LED 0805", "D2", {"A": "LED_B", "K": "GND"}, None),
    ("ATtiny85-20PU", "U1", {"4": "GND", "5": "OUT"}, None),
    ("Resistor 0805", "R4", {"1": "OUT", "2": "GND"}, "10k"),
]


def lib(name):
    return __import__("fission180.%s" % name, fromlist=["x"])


def page():
    return lib("electronics_sch_ui").current()


def panel():
    return page().sim


def ops():
    return lib("ecad.sch_ops")


def lines():
    tree = panel().lines
    return [tree.topLevelItem(n) for n in range(tree.topLevelItemCount())]


def texts():
    return [item.text(0) for item in lines()]


def click_line(item):
    tree = panel().lines
    panel().ensureWidgetVisible(tree)
    tree.scrollToItem(item)
    h.settle()
    where = tree.visualItemRect(item).center()
    h.pointer_to(tree.viewport(), where)
    QtTest.QTest.mouseClick(tree.viewport(), LEFT, QtCore.Qt.NoModifier, where)
    h.settle()


def chosen(reference):
    return list(page().canvas.selection) == [ops().symbol_called(page().design, reference)[0][2].uid]


def a_circuit():
    from fission180 import electronics, transactions
    from fission180.ecad import script_sch

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Verdict")
    with transactions.undo_step(doc, "New Electronics Design"):
        obj = electronics.create(doc, "Lamps")
    with electronics.edit(obj, "Circuit") as design:
        script_sch.run(design, [
            {"do": "place", "part": name, "ref": ref, "nets": nets, **({"value": value} if value else {})} for name, ref, nets, value in CIRCUIT
        ])
    lib("electronics_ui").show_design(obj)


a_circuit.done = lambda: page() is not None and page().isVisible()
a_circuit.done_what = "the schematic is open"


def b_simulate():
    Gui.runCommand("Fission180_ElecSimulate")
    h.settle()
    h.check("B1 the button has its row", list(panel().switch_rows) == ["SW1"], list(panel().switch_rows))
    QtTest.QTest.mouseClick(panel().run_button, LEFT)


def solved():
    return panel() is not None and panel().work is None and panel().verdict is not None


b_simulate.done = solved
b_simulate.done_what = "the verdict is there"


def b_look():
    said = texts()
    h.check("B2 four parts get too much", panel().verdict_head.text().startswith("4 parts get more than they stand."), panel().verdict_head.text())
    for begin, part in (
        ("D1: ", "made for 30 mA. A larger resistor helps"), ("R1: ", "takes 0.125 W"), ("R2: ", "takes 0.125 W"), ("C1: 12 V on a 10 V capacitor", ""),
        ("D2 stays dark", "SW1 is open"), ("U1 was not simulated", "Its wiring: "), ("Not known of C2", "voltage"),
    ):
        h.check("B3 " + begin, any(one.startswith(begin) and part in one for one in said), said)
    h.check("B4 the same head over the values", page().results().verdict.isVisible() and page().results().verdict.text() == panel().verdict_head.text())
    h.check("B5 it does not say that it works", not any("works" in one for one in said))
    page().canvas.fit()
    h.settle()
    h.shot("verdict")


def c_click():
    click_line(next(item for item in lines() if item.text(0).startswith("D1: ")))
    h.check("C1 the part is chosen, the panel stays", chosen("D1") and page().panels.currentWidget() is panel(), page().canvas.selection)
    left = next(item for item in lines() if item.text(0).startswith("U1 "))
    left.setExpanded(True)
    h.settle()
    finding = left.child(0)
    key = finding.data(0, ROLE)[1]
    h.shot("findings")
    click_line(finding)
    tree = page().errors.tree
    h.check("C2 the finding is open in the rule check's list", page().panels.currentWidget() is page().errors and [one.data(0, ROLE) for one in tree.selectedItems()] == [key])
    h.shot("the finding")
    page().show_panel(panel())
    h.settle()
    box = panel().switch_rows["SW1"]
    panel().ensureWidgetVisible(box)
    box.setFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Down)


c_click.done = lambda: solved() and panel().ready.deck.switches == {"SW1": "closed"}
c_click.done_what = "it is worked out with the closed button"


def d_closed():
    h.check("D1 the second lamp is lit", not any(one.startswith("D2") for one in texts()) and abs(panel().result["I(D2)"][0]) > 5e-3, texts())
    h.shot("closed")
    App.ActiveDocument.undo()
    h.settle()
    h.check("D2 undo opens the button and takes the verdict away", panel().switch_rows["SW1"].currentData() == "open" and panel().verdict is None and not panel().verdict_head.isVisible())
    QtTest.QTest.mouseClick(panel().run_button, LEFT)


d_closed.done = solved
d_closed.done_what = "worked out again"


def e_looks():
    from fission180 import theme

    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        h.settle()
        h.shot("look " + look)
    page().do("Value", ops().set_value, ops().symbol_called(page().design, "R1")[0][2].uid, "150")
    h.settle()
    h.check("E1 the drawing has changed: no verdict", panel().verdict is None and "changed" in panel().said.text(), panel().said.text())
    QtTest.QTest.mouseClick(panel().run_button, LEFT)


e_looks.done = solved
e_looks.done_what = "worked out with the new resistor"


def e_better():
    h.check("E2 with what the verdict proposed the lamp is right", not any(one.startswith(("D1", "R1")) for one in texts()), texts())


def g_blinker():
    from fission180 import electronics, transactions
    from fission180.ecad import script_sch
    from Fission180Tests.unit.test_ecad_script import BLINK

    doc = App.newDocument("Blinker")
    with transactions.undo_step(doc, "New Electronics Design"):
        obj = electronics.create(doc, "Blinker")
    with electronics.edit(obj, "Circuit") as design:
        script_sch.run(design, BLINK)
        script_sch.run(design, [{"do": "place", "part": "Pin header 1x02", "ref": "J2", "nets": {"1": "OUT", "2": "GND"}}])
    lib("electronics_ui").show_design(obj)


g_blinker.done = lambda: page() is not None and page().isVisible() and page().obj.Document.Name == "Blinker"
g_blinker.done_what = "the blinker's schematic is open"


def g_rest():
    Gui.runCommand("Fission180_ElecSimulate")
    h.settle()
    h.check("G1 it starts over time, some blinks long", panel().kind.currentData() == "tran" and panel().rows["stop"].text() == "3 s", panel().kind.currentText())
    panel().kind.setFocus()
    QtTest.QTest.keyClick(panel().kind, QtCore.Qt.Key_Home)
    h.settle()
    h.check("G2 at rest, as the person wants it", panel().setup()["kind"] == "op", panel().kind.currentText())
    QtTest.QTest.mouseClick(panel().run_button, LEFT)


g_rest.done = solved
g_rest.done_what = "the blinker's rest is worked out"


def g_offer():
    said = texts()
    h.check("G3 no lamp is called dark", not any("dark" in one for one in said) and said[0].startswith("At rest cannot show whether D1 blinks"), said)
    h.check("G4 the connectors in one line", "J1, J2: connectors, nothing to simulate." in said, said)
    page().canvas.fit()
    h.settle()
    h.shot("blinker at rest")
    click_line(lines()[0])


g_offer.done = lambda: solved() and panel().ready.setup["kind"] == "tran"
g_offer.done_what = "the click has worked it out over time"
g_offer.timeout_s = 90


def g_blinks():
    said = texts()
    h.check("G5 it says how often the lamp blinks", said[0].startswith("D1 blinks: 1.4 times a second, "), said)
    h.check("G6 and so does the head over the curves", "D1 blinks." in page().results().verdict.text(), page().results().verdict.text())
    h.shot("blinker over time")
    h.expect_no_errors("the verdict")


h.run("elec_verdict", [a_circuit, b_simulate, b_look, c_click, d_closed, e_looks, e_better, g_blinker, g_rest, g_offer, g_blinks], paced_by="state")
