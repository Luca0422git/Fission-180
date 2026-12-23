# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONFIGURE panel (gap G-66) with real input: a configured design made from the ribbon, its
table filled and switched.

The part: a 40 x 20 x 10 block (8000 mm3) with a 4 mm fillet on one upright edge, which takes
(4 x 4 - pi x 4 x 4 / 4) x 10 = 34.336 mm3 away: 7965.664. The user parameter width = 40.

A  CONFIGURE > Create Configured Design: the table opens with one configuration, active.
B  Configure...: tick width and the fillet's Suppress, OK: two columns, 40 mm and Unsuppressed.
C  Add Configurations; in the new row type 60 for width and click the Suppress cell: the part
   stays 7965.664. Click in front of the row: 60 x 20 x 10 without the fillet = 12000.
D  Type 0 in the active row: refused in red, the part unchanged. Type 50: 10000.
E  Right-click the row > Rename, type Long; right-click > Duplicate: "Long (2)" at the bottom.
F  Right-click the fillet column's title > Unsuppress All: the part gets its fillet.
G  Ctrl+Z in the main window: the fillet is off again and the table says so.
H  Change Parameters (by script, as another window would): the active row shows it.
I  Right-click the fillet in the timeline > Configure: the dialog lists only the fillet.
J  Close the table, CONFIGURE > Configuration Table opens it again; click the first row: 7965.664.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

ROUND = (16 - math.pi * 4) * 10
s = {}


def table():
    from fission180 import configurations_ui

    return configurations_ui.current()


def configure():
    from fission180 import configurations_ui

    d = configurations_ui._open["configure"]
    return d if d is not None and d.isVisible() else None


def is_volume(what, wanted):
    got = h.solid_volume()
    h.check(what, abs(got - wanted) < 1e-3, (got, wanted))


def cell(r, c):
    return table().top.item(r, c)


def pos(r, c):
    grid = table().top
    grid.scrollToItem(cell(r, c))
    return grid.visualItemRect(cell(r, c)).center()


def click_cell(r, c):
    front()
    w.click(table().top.viewport(), pos(r, c))


def front():
    table().activateWindow()
    table().raise_()
    QtWidgets.QApplication.processEvents()


def type_cell(r, c, text):
    front()
    w.double_click(table().top.viewport(), pos(r, c))
    type_editor(text)


def type_editor(text):
    editors = [e for e in table().top.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor opened in the cell", bool(editors)):
        return
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)


def button(root, name):
    return root.findChild(QtWidgets.QPushButton, name)


def setup():
    import Sketcher

    from fission180 import parameters

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Bracket")
    body = d.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, 0, 0, 40, 20)
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    across = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 20))
    parameters.add_user(d, "width", "mm", "40")
    parameters.set_expression(sk, ".Constraints[%d]" % across, "Parameters.width")
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sk, 10
    sk.Visibility = False
    d.recompute()
    edge = [
        "Edge%d" % i
        for i, e in enumerate(pad.Shape.Edges, 1)
        if all(abs(v.X) < 1e-6 and abs(v.Y) < 1e-6 for v in e.Vertexes)
    ]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (pad, edge), 4
    pad.Visibility = False
    body.Tip = fillet
    d.recompute()
    d.clearUndos()
    h.fit()
    is_volume("the part", 8000 - ROUND)


def a_create():
    si.menu_item("CONFIGURE", "Create Configured Design")


a_create.done = lambda: table() is not None
a_create.done_what = "the Configuration Table is open"


def b_open():
    top = table().top
    h.check("A: one configuration", top.rowCount() == 1, top.rowCount())
    h.check("A: named after the design, active", cell(0, 1).text() == "Bracket", cell(0, 1).text())
    h.check("A: marked", cell(0, 0).text() != "")
    front()
    w.click(button(table(), "Fission180ConfigurationConfigure"))


b_open.done = lambda: configure() is not None
b_open.done_what = "the Configure dialog is open"


def b_tick():
    from fission180 import configurations_ui as cu

    d = configure()
    for item in list(d.items()):
        aspect = item.data(0, cu.ROW)
        if aspect.get("name") == "width" or (
            aspect["kind"] == "suppress" and aspect["object"] == "Fillet"
        ):
            item.parent().setExpanded(True)
            d.tree.scrollToItem(item)
            QtWidgets.QApplication.processEvents()
            rect = d.tree.visualItemRect(item)
            w.click(d.tree.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
            h.check(
                "B: ticked %s" % item.text(0), item.checkState(0) == QtCore.Qt.Checked, rect
            )
    h.shot("B-configure")
    box = d.findChild(QtWidgets.QDialogButtonBox)
    w.click(box.button(QtWidgets.QDialogButtonBox.Ok))


b_tick.done = lambda: configure() is None and table() is not None
b_tick.done_what = "the Configure dialog closed"


def c_add():
    top = table().top
    h.check("B: two columns", top.columnCount() == 4, top.columnCount())
    h.check("B: width has what the design has", cell(0, 2).text() == "40 mm", cell(0, 2).text())
    h.check("B: the fillet is on", cell(0, 3).text() == "Unsuppressed", cell(0, 3).text())
    front()
    w.click(button(table(), "Fission180ConfigurationAddConfigurations"))


c_add.done = lambda: table().top.rowCount() == 2
c_add.done_what = "the table has two rows"


def c_type():
    type_cell(1, 2, "60")


def c_suppress():
    h.check("C: 60 mm", cell(1, 2).text() == "60 mm", cell(1, 2).text())
    click_cell(1, 3)


def c_activate():
    h.check("C: suppressed", cell(1, 3).text() == "Suppressed", cell(1, 3).text())
    is_volume("C: the design is still the first one", 8000 - ROUND)
    click_cell(1, 0)


def c_check():
    is_volume("C: 60 x 20 x 10, no fillet", 12000)
    h.check("C: the mark moved", cell(1, 0).text() != "" and cell(0, 0).text() == "")
    h.shot("C-active")


def d_zero():
    type_cell(1, 2, "0")
    h.settle("FreeCAD to report the trial's failure")
    h.new_errors()  # (expected: the table says it to the person)


def d_check():
    text = table().message.text()
    h.check("D: refused, in red", text.startswith("⚠"), text)
    h.check("D: the cell shows 60 again", cell(1, 2).text() == "60 mm", cell(1, 2).text())
    is_volume("D: the part is unchanged", 12000)
    type_cell(1, 2, "50")


def e_rename():
    is_volume("D: 50 x 20 x 10", 10000)
    h.check("D: no message", table().message.text() == "", table().message.text())
    front()
    w.right_click(table().top.viewport(), pos(1, 1), "Rename")


e_rename.done = lambda: any(
    e.isVisible() for e in table().top.findChildren(QtWidgets.QLineEdit)
)
e_rename.done_what = "the name is being typed"


def e_type():
    type_editor("Long")


def e_copy():
    h.check("E: renamed", cell(1, 1).text() == "Long", cell(1, 1).text())
    front()
    w.right_click(table().top.viewport(), pos(1, 1), "Duplicate")


e_copy.done = lambda: table().top.rowCount() == 3
e_copy.done_what = "the copy is in the table"


def f_all():
    h.check("E: Long (2) at the bottom", cell(2, 1).text() == "Long (2)", cell(2, 1).text())
    front()
    header = table().top.horizontalHeader()
    x = header.sectionViewportPosition(3) + header.sectionSize(3) // 2
    w.right_click(header.viewport(), QtCore.QPoint(x, header.height() // 2), "Unsuppress All")


f_all.done = lambda: cell(1, 3).text() == "Unsuppressed"
f_all.done_what = "the column says Unsuppressed"


def g_undo():
    is_volume("F: the fillet is back", 10000 - ROUND)
    h.check("F: in every row", all(cell(r, 3).text() == "Unsuppressed" for r in range(3)))
    main = Gui.getMainWindow()
    main.activateWindow()
    QtWidgets.QApplication.processEvents()
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


g_undo.done = lambda: cell(1, 3).text() == "Suppressed"
g_undo.done_what = "Undo shows in the table"


def key_in_table(key):
    front()
    QtTest.QTest.keyClick(table().top, key, QtCore.Qt.ControlModifier)


def g_redo():
    key_in_table(QtCore.Qt.Key_Y)


g_redo.done = lambda: cell(1, 3).text() == "Unsuppressed"
g_redo.done_what = "Ctrl+Y works while the table has the keyboard"


def g_again():
    key_in_table(QtCore.Qt.Key_Z)


g_again.done = lambda: cell(1, 3).text() == "Suppressed"
g_again.done_what = "Ctrl+Z works while the table has the keyboard"


def h_parameter():
    is_volume("G: the fillet is off again", 10000)
    from fission180 import parameters, transactions

    d = App.ActiveDocument
    transactions.step(d, "Width", lambda: parameters.set_user(d, "width", "55 mm"))
    d.recompute()


h_parameter.done = lambda: cell(1, 2).text() == "55 mm"
h_parameter.done_what = "the active row follows"


def i_timeline():
    h.check("H: no other row does", cell(0, 2).text() == "40 mm", cell(0, 2).text())
    from fission180 import timeline_ui

    strip = timeline_ui._dock.widget()
    icon = [b for b in strip.findChildren(QtWidgets.QWidget) if _step_of(b) == "Fillet"][0]
    w.right_click(icon, icon.rect().center(), "Configure")


def _step_of(widget):
    return getattr(getattr(widget, "item", None), "name", None)


i_timeline.done = lambda: configure() is not None
i_timeline.done_what = "the Configure dialog is open"


def i_check():
    names = [i.text(0) for i in configure().items()]
    h.check("I: only the fillet", bool(names) and all("Fillet" in n for n in names), names)
    w.key(configure(), QtCore.Qt.Key_Escape)


i_check.done = lambda: configure() is None
i_check.done_what = "the dialog closed"


def j_close():
    s["window"] = table()
    front()
    w.click(table().findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Close))


j_close.done = lambda: table() is None
j_close.done_what = "the table closed"


def gone(window):
    """Off the screen (the module saying so was not enough: a window that refused to close
    kept FreeCAD from quitting, 2026-12-22)."""
    try:
        return not window.isVisible()
    except RuntimeError:
        return True  # (deleted)


def j_open():
    h.check("J: the window is off the screen", gone(s["window"]))
    si.menu_item("CONFIGURE", "Configuration Table")


j_open.done = lambda: table() is not None
j_open.done_what = "the table is open again"


def j_first():
    h.check("J: as it was left", table().top.rowCount() == 3)
    click_cell(0, 0)


def j_check():
    is_volume("J: the first configuration", 8000 - ROUND)
    window = table()
    window.close()  # (the window's own cross)
    h.check("J: its cross closes it too", gone(window))


h.run(
    "configurations_table",
    [
        setup,
        a_create,
        b_open,
        b_tick,
        c_add,
        c_type,
        c_suppress,
        c_activate,
        c_check,
        d_zero,
        d_check,
        e_rename,
        e_type,
        e_copy,
        f_all,
        g_undo,
        g_redo,
        g_again,
        h_parameter,
        i_timeline,
        i_check,
        j_close,
        j_open,
        j_first,
        j_check,
    ],
    paced_by="state",
)
