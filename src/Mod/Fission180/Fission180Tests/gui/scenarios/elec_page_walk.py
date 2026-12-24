# SPDX-License-Identifier: LGPL-2.1-or-later
"""docs/fission180/electronics.md, "Half an hour: a lamp with an LED", done step by step as it is written there: the ribbon's
menus and the keys it names, the mouse, nothing else. A step that cannot be followed fails here, so page and program stay one.

  1-7    the schematic: workspace menu, three parts, a value, nets, names, ERC
  8-13   the board: outline, placing, routing, the pour, DRC
  14     the 3D board; a case round it
  15-16  the files for the maker
  T      "Good to know": Simulate, the net's class, the sheets"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st

G = 2_540_000
MM = 1_000_000
NONE = QtCore.Qt.NoModifier
keep = {"folder": tempfile.mkdtemp(prefix="fission180-elec-page-")}


def lib(name):
    return __import__("fission180.%s" % name, fromlist=["x"])


def front():
    return lib("electronics_ui").editor_in_front()


def page():
    return lib("electronics_sch_ui" if front() == "elec_schematic" else "electronics_pcb_ui").current()


def canvas():
    return page().canvas


def design():
    return lib("electronics").read(lib("electronics").designs(App.ActiveDocument)[0])


def board():
    return page().design.board


def pick(group, label):
    """GROUP > Label, as the page writes it: the group's name under the icons, then the entry."""
    from fission180 import ribbon_ui

    found = [one for one in st.ribbon_ui().findChildren(ribbon_ui.GroupWidget) if one.isVisible() and one.group["title"] == group]
    if not h.check("the ribbon has %s" % group, bool(found), [one.group["title"] for one in st.ribbon_ui().findChildren(ribbon_ui.GroupWidget) if one.isVisible()]):
        return
    h.choose_from(found[0].label.click, [label], "%s > %s" % (group, label))
    h.settle()


def pixel(x, y):
    px, py = canvas().view.to_px(x, y)
    return QtCore.QPoint(round(px), round(py))


def to(x, y):
    h.pointer_to(canvas(), pixel(x, y))
    h.settle()


def click(x, y, button=QtCore.Qt.LeftButton):
    to(x, y)
    QtTest.QTest.mouseClick(canvas(), button, NONE, pixel(x, y))
    h.settle()


def key(which, mods=NONE):
    QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget() or canvas(), which, mods)
    h.settle()


def type_in(text):
    """Into the box that has opened at the pointer, then Enter."""
    box = canvas().box
    if h.check("a box to type %s in" % text, box is not None, canvas().selection):
        box.selectAll()
        QtTest.QTest.keyClicks(box, text)
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()


def window(name):
    return next((one for one in h.top_widgets() if one.objectName() == name and one.isVisible()), None)


def ok(name):
    box = window(name).findChild(QtWidgets.QDialogButtonBox)
    QtTest.QTest.mouseClick(box.button(QtWidgets.QDialogButtonBox.Ok), QtCore.Qt.LeftButton)
    h.settle()


# ------------------------------------------------------------------------------------------------- 1
def s1():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LampCase")
    st.workspace("Electronics")


s1.done = lambda: st.workspace_text().startswith("ELECTRONICS")
s1.done_what = "the ELECTRONICS workspace"


def s1_new():
    h.shot("1 workspace")
    h.check("1  New Electronics Design is there to click", h.ribbon("New Electronics Design"))


s1_new.done = lambda: front() == "elec_schematic"
s1_new.done_what = "the schematic opens"


def title():
    return h.document_tabs().tabText(h.document_tabs().currentIndex())


def s1_name():
    h.check("1  the tab's name", title() == "Electronics Schematic", title())
    st.browser().rename(st.browser_row("Electronics"))  # (what the row's Rename and F2 begin)
    h.settle()
    h.keyboard_text("Lamp\n")


s1_name.done = lambda: title() == "Lamp Schematic"
s1_name.done_what = "the tab is called Lamp Schematic"


# ------------------------------------------------------------------------------------------------- 2, 3
def place(search, want, x, y, turn=False):
    box = page().place_panel.search
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, search)
    h.settle()
    h.shot("2 place %s" % search)
    listed = [one for one in page().place_panel.findChildren(QtWidgets.QAbstractButton) if one.isVisible()]
    button = next((one for one in listed if one.text().replace("&", "") == "Place"), None)
    if h.check("2  the panel has Place", button is not None, [one.text() for one in listed]):
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
        h.settle()
    h.check("2  %s is in hand" % want, want in page().words.text(), page().words.text())
    to(x * G, y * G)
    if turn:
        QtTest.QTest.keyClick(canvas(), QtCore.Qt.Key_R)
        h.settle()
    click(x * G, y * G)
    key(QtCore.Qt.Key_Escape)


def symbol(name):
    return lib("ecad.sch_ops").symbol_called(page().design, name)[0][2]


def pin(name, number):
    return lib("ecad.sch_ops").pin_place(page().design, name, number)[1:]


def s2():
    pick("PLACE", "Place Component")
    place("header 1x02", "Pin header 1x02", 20, 20)
    key(QtCore.Qt.Key_A)
    place("resistor 0805", "Resistor 0805", 34, 16)
    key(QtCore.Qt.Key_A)
    place("led 0805", "LED 0805", 48, 20)
    names = sorted(page().nets.parts)
    h.check("3  J1, R1, D1", names == ["D1", "J1", "R1"], names)


def s4():
    canvas().setFocus()
    click(symbol("R1").x, symbol("R1").y)
    key(QtCore.Qt.Key_V)
    type_in("330")
    said = lib("ecad.model").field_value(symbol("R1"), "Value")
    h.check("4  the value is 330", said == "330", said)
    h.shot("4 value")


def s5():
    canvas().choose([])
    pick("CONNECT", "Net")
    pins = {name: sorted(number for (part, number) in page().nets.pads if part == name) for name in ("J1", "R1", "D1")}
    near, far = sorted(pins["R1"], key=lambda n: pin("R1", n)[0])
    click(*pin("J1", "1"))
    click(*pin("R1", near))
    click(*pin("R1", far))
    keep["led"] = {p.name: p.number for p in lib("ecad.lib_ops").symbol_of(page().design, lib("ecad.parts").part("LED 0805")).pins}
    click(*pin("D1", keep["led"]["A"]))
    click(*pin("D1", keep["led"]["K"]))
    click(*pin("J1", "2"))
    key(QtCore.Qt.Key_Escape)
    key(QtCore.Qt.Key_Escape)
    pads = page().nets.pads
    h.check("5  three nets of two pins", len(set(pads.values())) == 3 and len(pads) == 6, pads)
    h.shot("5 nets")


def s6():
    for number, name in (("1", "+5V"), ("2", "GND")):
        x, y = pin("J1", number)
        lines = [one for one in lib("ecad.sch_ops").sheet_of(page().design, page().sheet).wires]
        ends = [(p, q) for one in lines for p, q in zip(one.points, one.points[1:]) if (x, y) in (tuple(p), tuple(q))]
        (x1, y1), (x2, y2) = ends[0]
        canvas().choose([])
        canvas().setFocus()
        click((x1 + x2) // 2, (y1 + y2) // 2)
        key(QtCore.Qt.Key_N)
        type_in(name)
    pads = page().nets.pads
    h.check("6  +5V and GND", pads[("J1", "1")] == "+5V" and pads[("J1", "2")] == "GND", pads)
    h.shot("6 names")


def s7():
    canvas().setFocus()
    canvas().choose([])
    pick("VALIDATE", "ERC")
    said = [w.text() for w in page().errors.findChildren(QtWidgets.QLabel) if w.isVisible()]
    h.check("7  nothing is found, and it says so", page().findings == [] and any("Nothing found" in one for one in said), (said, [one.text for one in page().findings]))
    h.shot("7 erc")


# ------------------------------------------------------------------------------------------------- 8, 9
def s8():
    h.expect_no_errors("the schematic")
    pick("SWITCH", "Switch to PCB Document")


s8.done = lambda: front() == "elec_pcb" and len(board().footprints) == 3
s8.done_what = "the three parts on the board"


def pad(name, number):
    one = lib("ecad.board_ops").footprint(page().design, name)
    return lib("ecad.place").pad_position(one, next(p for p in one.pads if p.number == number))


def s9():
    h.check("8  three airwires", page().open_count == 3, page().open_count)
    h.shot("8 parts")
    canvas().go_to((-30 * MM, -10 * MM, 50 * MM, 40 * MM))
    h.settle()
    pick("PLACE", "Board Shape")
    asked = [one.text() for one in page().inspector.findChildren(QtWidgets.QPushButton) if one.isVisible()]
    h.check("9  From a Sketch... is in the Inspector", "From a Sketch..." in asked, asked)
    click(0, 0)
    to(20 * MM, 15 * MM)
    key(QtCore.Qt.Key_3)
    box = canvas().box
    if h.check("9  typing opens a box", box is not None):
        QtTest.QTest.keyClicks(box, "0 x 20")
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        h.settle()
    size = lib("ecad.board_ops").outline_box(page().design)
    h.check("9  30 x 20 mm", size and [round(v / MM) for v in size] == [0, 0, 30, 20], size)


# ------------------------------------------------------------------------------------------------- 10, 11
def s10():
    canvas().go_to((-30 * MM, -10 * MM, 50 * MM, 40 * MM))
    h.settle()
    pick("PLACE", "Move")
    for name, x, y in (("J1", 4, 9), ("R1", 14, 6), ("D1", 24, 10)):
        spot = pad(name, "1")
        click(*spot)
        to(x * MM, y * MM)
        if name == "D1":
            click(x * MM, y * MM, QtCore.Qt.RightButton)
            click(x * MM, y * MM, QtCore.Qt.RightButton)
        click(x * MM, y * MM)
    key(QtCore.Qt.Key_Escape)
    where = {fp.reference: (fp.x / MM, fp.y / MM, fp.angle) for fp in board().footprints}
    h.check("10  all on the board", all(0 < x < 30 and 0 < y < 20 for x, y, _a in where.values()), where)
    h.shot("10 placed")


def s11():
    canvas().setFocus()
    pick("ROUTE", "Route Manual")
    by = {}
    for fp in board().footprints:
        for p in fp.pads:
            by.setdefault(p.net, []).append((fp.reference, p.number))
    net = next(one for one in by if one not in ("+5V", "GND"))
    a, b = by[net]
    click(*pad(*a))
    click(*pad(*b))
    key(QtCore.Qt.Key_Escape)
    key(QtCore.Qt.Key_Escape)
    h.check("11  one is routed by hand", page().open_count == 2, page().open_count)
    h.shot("11 routed")
    pick("QUICK ROUTE", "Autorouter")


s11.done = lambda: window("Fission180ElecAutorouter") is not None
s11.done_what = "the Autorouter's window"


def s11_auto():
    h.shot("11 autorouter")
    ok("Fission180ElecAutorouter")


s11_auto.done = lambda: page().open_count == 0
s11_auto.done_what = "the autorouter does what is left"


# ------------------------------------------------------------------------------------------------- 12, 13
def s12():
    one = window("Fission180ElecAutorouter")
    if one is not None:
        h.shot("11 autorouter done")
        words = [b.text() for b in one.findChildren(QtWidgets.QPushButton) if b.isVisible()]
        h.note("autorouter", words)
        one.close()
    pick("COPPER POUR", "Copper Pour from Outline")


s12.done = lambda: window("Fission180ElecPour") is not None
s12.done_what = "the Copper Pour window"


def s12_take():
    h.shot("12 pour")
    form = window("Fission180ElecPour").box
    signal = form.box("Signal")
    h.check("12  net GND", signal.currentText() == "GND", signal.currentText())
    for box in window("Fission180ElecPour").findChildren(QtWidgets.QCheckBox):
        if box.text() in ("Top", "Bottom"):  # (Top off, Bottom on)
            QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton, NONE, QtCore.QPoint(9, box.height() // 2))
    h.settle()
    ok("Fission180ElecPour")


s12_take.done = lambda: len(board().zones) == 1 and board().zones[0].fresh and list(board().zones[0].layers) == ["B.Cu"]
s12_take.done_what = "the back is poured"


def s13():
    h.shot("12 poured")
    canvas().setFocus()
    pick("RULES", "DRC")


s13.done = lambda: page().found is not None
s13.done_what = "the rule check has run"


def s13_look():
    h.check("13  no error is left", not [one for one in page().found if one.severity == "error"], [one.text for one in page().found])
    h.shot("13 drc")
    h.expect_no_errors("the board")
    pick("SWITCH", "Push to 3D PCB")


# ------------------------------------------------------------------------------------------------- 14
def obj():
    return lib("electronics").designs(App.ActiveDocument)[0]


s13_look.done = lambda: front() is None and lib("electronics_board3d").component(obj()) is not None
s13_look.done_what = "the 3D board"


def s14():
    h.fit()
    h.shot("14 board in 3d")
    h.expect_no_errors("the 3D board")
    pick("CREATE", "Create Enclosure from Board")


s14.done = lambda: lib("taskui").current() is not None
s14.done_what = "the dialog of the case"


def s14_ok():
    h.shot("14 case dialog")
    lib("taskui").press_dialog_button("accept")


s14_ok.done = lambda: lib("taskui").current() is None and len(lib("electronics_enclosure").enclosures(obj())) == 1
s14_ok.done_what = "the case"


# ------------------------------------------------------------------------------------------------- 15, 16
def s15():
    h.fit()
    h.shot("14 case")
    pick("MANUFACTURING", "Export Gerber, NC Drill, Assembly and Drawing Outputs")


s15.done = lambda: window("Fission180ElecFabrication") is not None
s15.done_what = "the window with the files"


def s15_look():
    h.shot("15 files")
    keep["buttons"] = [b.text() for b in window("Fission180ElecFabrication").findChildren(QtWidgets.QPushButton) if b.isVisible()]
    h.check("16  Save Files", "Save Files" in keep["buttons"], keep["buttons"])
    where = [one for one in window("Fission180ElecFabrication").findChildren(QtWidgets.QLineEdit) if one.isVisible()]
    where[0].selectAll()
    QtTest.QTest.keyClicks(where[0], keep["folder"])
    save = next(b for b in window("Fission180ElecFabrication").findChildren(QtWidgets.QPushButton) if b.text() == "Save Files")
    QtTest.QTest.mouseClick(save, QtCore.Qt.LeftButton)


def files():
    return sorted(name for _r, _d, names in os.walk(keep["folder"]) for name in names)


s15_look.done = lambda: any(one.endswith("-gerbers.zip") for one in files())
s15_look.done_what = "the files are written"


def s16():
    h.shot("16 saved")
    h.check("16  the zip and the drawing", any(one.endswith("-drawing.pdf") for one in files()), files())
    window("Fission180ElecFabrication").close()
    h.expect_no_errors("the files")
    pick("PCB", "Schematic")


s16.done = lambda: front() == "elec_schematic"
s16.done_what = "back in the schematic"


# ------------------------------------------------------------------------------------------------- "Good to know"
def sim():
    return page().sim


def t1():
    pick("SIMULATE", "Simulate")


t1.done = lambda: sim() is not None and sim().isVisible()
t1.done_what = "the simulation's panel"


def t1_run():
    if sim().work is None and sim().result is None:
        QtTest.QTest.mouseClick(sim().run_button, QtCore.Qt.LeftButton)


t1_run.done = lambda: sim().result is not None and sim().work is None
t1_run.done_what = "the circuit is worked out"


def t1_look():
    result = sim().result
    amps = abs(result["I(D1)"][0]) if "I(D1)" in result.values else abs(result["I(R1)"][0])
    h.check("T  about 9 mA, as the page says", 0.008 < amps < 0.0105, amps)
    h.shot("t simulate")
    read = {}
    x, y = pin("R1", "1")
    h.choose_from(lambda: click(x, y, QtCore.Qt.RightButton), [], "the right click's menu", read=lambda menu: read.setdefault("all", [a.text() for a in menu.actions()]))
    h.check("T  a net's Class is in its menu", "Class" in read.get("all", []), read)
    QtTest.QTest.mouseClick(page().sheets_bar.plus, QtCore.Qt.LeftButton)


t1_look.done = lambda: page().path.count("/") == 2
t1_look.done_what = "the + makes a sheet"


def end():
    h.shot("t sheets")
    h.expect_no_errors("the simulation and the sheet")


h.run("elec_page_walk", [s1, s1_new, s1_name, s2, s4, s5, s6, s7, s8, s9, s10, s11, s11_auto, s12, s12_take, s13, s13_look, s14, s14_ok, s15, s15_look, s16, t1, t1_run, t1_look, end], paced_by="state")
