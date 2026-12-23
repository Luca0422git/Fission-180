# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice's numbers in the Configuration Table with real input (track/together, part 2).

The part: a 20 mm cube filled with a lattice (cells 8 mm, solidity 30 %, skin 1.2 mm), a configured
design. By hand a row weighs 20^3 - (1 - solidity) x (20 - 2 x skin)^3.

A  Right-click the lattice in the timeline > Configure: its sizes are there under their names; tick
   Cell Size, Solidity and Skin Thickness, OK: three columns with what the design has.
B  Add Configurations; type 6, 50 and 2 in the new row, click in front of it: the lattice is that one.
C  Type 14 for the skin of that row: refused in red with the reason; the lattice stays.
D  Type 14 in the first row, which is not active, and click in front of it: it becomes active and
   the table says which step fails and why. Ctrl+Z: the second row is active again.
E  CONFIGURE > Export Configurations, 3MF: one file; the row that cannot be made is named.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

SIDE = 20.0
s = {"out": tempfile.mkdtemp()}


def table():
    from fission180 import configurations_ui

    return configurations_ui.current()


def configure():
    from fission180 import configurations_ui

    found = configurations_ui._open["configure"]
    return found if found is not None and found.isVisible() else None


def cell(r, c):
    return table().top.item(r, c)


def front():
    table().activateWindow()
    table().raise_()
    QtWidgets.QApplication.processEvents()


def pos(r, c):
    grid = table().top
    grid.scrollToItem(cell(r, c))
    return grid.visualItemRect(cell(r, c)).center()


def click_cell(r, c):
    front()
    w.click(table().top.viewport(), pos(r, c))


def type_cell(r, c, text):
    front()
    w.double_click(table().top.viewport(), pos(r, c))
    editors = [e for e in table().top.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor opened in the cell", bool(editors)):
        return
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)


def step():
    from fission180 import lattice, mesh

    return [o for o in App.getDocument(s["doc"]).Objects if mesh.kind(o) == lattice.KIND][0]


def expected():
    """The log's warning about the row that cannot be made: the table says it to the person."""
    h.settle("the log to have the warning")
    said = h.new_errors()
    h.check("only the lattice's own reason is in the log", all("no room" in e for e in said), said)


def weighs(what, solidity, skin):
    from fission180 import mesh

    wanted = SIDE**3 - (1 - solidity) * (SIDE - 2 * skin) ** 3
    got = mesh.signed_volume(step().Mesh)
    h.check(what, abs(got / wanted - 1) < 0.02, (got, wanted))


def setup():
    import Part

    from fission180 import bodies, configurations as conf, lattice, mesh

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Light")
    s["doc"] = doc.Name
    body = doc.addObject("PartDesign::Body", "Body")
    solid = doc.addObject("Part::Feature", "Solid")
    solid.Shape = Part.makeBox(SIDE, SIDE, SIDE)
    solid.Visibility = False
    body.BaseFeature = solid
    doc.recompute()
    one = mesh.new_step(doc, lattice.KIND, body)
    one.CellSize, one.Solidity, one.Skin, one.Refinement = 8, 30, 1.2, "Low"
    doc.recompute()
    bodies.sync_consumed(doc)
    conf.create(doc)
    doc.clearUndos()
    h.fit()
    weighs("the part", 0.30, 1.2)


def a_configure():
    from fission180 import timeline_ui

    strip = timeline_ui._dock.widget()
    icon = [b for b in strip.findChildren(QtWidgets.QWidget)
            if getattr(getattr(b, "item", None), "name", None) == step().Name][0]  # fmt: skip
    w.right_click(icon, icon.rect().center(), "Configure")


a_configure.done = lambda: configure() is not None
a_configure.done_what = "the Configure dialog is open"


def a_tick():
    dialog = configure()
    names = [i.text(0) for i in dialog.items()]
    s["names"] = names
    for word in ("Cell Size", "Solidity", "Skin Thickness"):
        found = [i for i in dialog.items() if i.text(0).split(": ")[0].endswith("%s)" % word)]  # ("d1 (Body Cell Size): 8 mm")
        if not h.check("A: %s is offered" % word, len(found) == 1, names):
            continue
        dialog.tree.scrollToItem(found[0])
        QtWidgets.QApplication.processEvents()
        rect = dialog.tree.visualItemRect(found[0])
        w.click(dialog.tree.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
        h.check("A: ticked %s" % word, found[0].checkState(0) == QtCore.Qt.Checked, rect)
    h.check("A: nothing that is not in use", not any("Thickness at" in n or "Cell Size X" in n for n in names), names)
    h.shot("A-configure")
    w.click(dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok))


a_tick.done = lambda: configure() is None and table() is not None
a_tick.done_what = "the table is open"


def b_add():
    row = [cell(0, c).text() for c in range(2, 5)]
    h.check("A: three columns with what the design has", row == ["8 mm", "30", "1.2 mm"], row)
    front()
    w.click(table().findChild(QtWidgets.QPushButton, "Fission180ConfigurationAddConfigurations"))


b_add.done = lambda: table().top.rowCount() == 2
b_add.done_what = "the table has two rows"


def b_type():
    for c, text in ((2, "6"), (3, "50"), (4, "2")):
        type_cell(1, c, text)


b_type.done = lambda: cell(1, 4).text() == "2 mm"
b_type.done_what = "the last value is in its cell"


def b_activate():
    row = [cell(1, c).text() for c in range(2, 5)]
    h.check("B: typed", row == ["6 mm", "50", "2 mm"], row)
    weighs("B: the design is still the first one", 0.30, 1.2)
    click_cell(1, 0)


b_activate.done = lambda: cell(1, 0).text() != "" and cell(0, 0).text() == ""
b_activate.done_what = "the second row is active"


def c_wrong():
    weighs("B: the lattice is the second row's", 0.50, 2.0)
    h.shot("B-second")
    type_cell(1, 4, "14")
    expected()


c_wrong.done = lambda: table().message.text() != ""
c_wrong.done_what = "the table says something"


def d_wrong():
    text = table().message.text()
    h.check("C: refused in red, with the reason", text.startswith("⚠") and "no room" in text, text)
    h.check("C: the cell shows 2 mm again", cell(1, 4).text() == "2 mm", cell(1, 4).text())
    weighs("C: the lattice stays", 0.50, 2.0)
    type_cell(0, 4, "14")


d_wrong.done = lambda: cell(0, 4).text() == "14 mm"
d_wrong.done_what = "a row that is not active takes it"


def d_activate():
    h.check("D: a row that is not active takes it", cell(0, 4).text() == "14 mm", cell(0, 4).text())
    click_cell(0, 0)
    expected()


d_activate.done = lambda: cell(0, 0).text() != ""
d_activate.done_what = "the first row is active"


def d_undo():
    text = table().message.text()
    h.check("D: the table says which step fails and why", "Lattice" in text and "no room" in text, text)
    h.shot("D-fails")
    main = Gui.getMainWindow()
    main.activateWindow()
    QtWidgets.QApplication.processEvents()
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


d_undo.done = lambda: cell(1, 0).text() != ""
d_undo.done_what = "Undo shows in the table"


def e_open():
    weighs("D: undone, the second row again", 0.50, 2.0)
    table().close()
    si.menu_item("CONFIGURE", "Export Configurations")


e_open.done = lambda: cs.select() is not None
e_open.done_what = "Export Configurations is open"


def e_export():
    from fission180 import configurations as conf

    # (the first row gets its impossible skin again, as a value of a row that is not active)
    doc = App.getDocument(s["doc"])
    data = conf.load(doc)
    skin = data["columns"][-1]["id"]
    conf.set_cell(doc, data["rows"][0]["id"], skin, "14 mm")
    dialog = cs.select()
    h.check("E: both are ticked", len(dialog.picked()) == 2, dialog.picked())
    d.type_into(dialog.folder, s["out"])
    d.choose(dialog.type, [dialog.type.itemText(i) for i in range(dialog.type.count())
                           if dialog.type.itemText(i).startswith("3MF")][0])  # fmt: skip
    cs.ok(dialog)
    expected()


e_export.done = lambda: any(n.endswith(".3mf") for n in os.listdir(s["out"]))
e_export.done_what = "a file is written"
e_export.timeout_s = 120


def e_check():
    names = sorted(os.listdir(s["out"]))
    h.check("E: only the row that can be made has a file", len(names) == 1 and names[0].endswith(".3mf"), names)
    dialog = cs.select()
    said = dialog.message.text() if dialog is not None and hasattr(dialog, "message") else ""
    h.check("E: the dialog names the other and why", "no room" in said, said)
    h.shot("E-export")
    if dialog is not None:
        w.key(dialog, QtCore.Qt.Key_Escape)
    weighs("E: the design is as it was", 0.50, 2.0)


h.run(
    "lattice_configurations",
    [
        setup,
        a_configure,
        a_tick,
        b_add,
        b_type,
        b_activate,
        c_wrong,
        d_wrong,
        d_activate,
        d_undo,
        e_open,
        e_export,
        e_check,
    ],
    paced_by="state",
)
