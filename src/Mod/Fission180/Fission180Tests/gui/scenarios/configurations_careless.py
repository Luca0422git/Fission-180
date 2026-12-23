# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONFIGURE as a careless beginner uses it, in a main window 1000 px wide, with real input
(a stranger's test, 2026-12-22).

The part: a 40 x 20 x 10 block, Short (width 40, 8000 mm3, active) and Long (60, 12000 mm3).

A  Window 1000 px wide: CONFIGURE > Configuration Table is still reached; the whole table is on
   the screen.
B  Nonsense in the active row's width ("-", "abc", "10 kg", nothing at all): refused or left as
   it was, the part unchanged. A value typed and then Esc: unchanged.
C  Click in front of Long, Short, Long, Short quickly, then Undo four times and Redo four
   times: each time the part is what the marked row says.
D  The extrusion (which the column's width drives) deleted in the timeline, then Long clicked:
   no error leaves the program; Undo brings the part back, and the rows work.
E  Save, close, open: the table, its rows and the active one are there; Long: 12000.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w

S = {}
VOLUMES = {"short": 8000.0, "long": 12000.0}


def grid():
    return cs.table().top


def volume():
    from fission180 import bodies

    found = [b.Shape for b in bodies.list_bodies(App.ActiveDocument) if b.Shape.Solids]
    return sum(shape.Volume for shape in found)


def stands(what, which):
    from fission180 import configurations as conf

    active = conf.load(App.ActiveDocument)["active"]
    h.check("%s: %s is active" % (what, which), active == S[which], active)
    h.check("%s: its part" % what, abs(volume() - VOLUMES[which]) < 1e-3, volume())
    if cs.table() is not None:
        h.wait_for(lambda: marked() == [S[which]], "%s: the table to mark %s" % (what, which))


def marked():
    rows = {grid().cell_of(S[which], "").row(): S[which] for which in VOLUMES}
    return [rows.get(r) for r in range(grid().rowCount()) if grid().item(r, 0).text()]


def keeps(what):
    h.wait_for(
        lambda: cs.text(grid(), S["short"], S["width"]) in ("40", "40 mm"),
        "%s to leave the size as it was" % what,
    )


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    main = Gui.getMainWindow()
    main.showNormal()
    main.resize(1000, 800)
    _doc, ids = cs.bracket()
    S.update(ids)
    h.fit()


def a_open():
    si.menu_item("CONFIGURE", "Configuration Table")


a_open.done = lambda: cs.table() is not None
a_open.done_what = "the Configuration Table is open"


def b_nonsense():
    from fission180 import screens

    window = Gui.getMainWindow().width()
    h.check("A: the window is 1000 px wide", window <= 1010, window)
    room = screens.of(cs.table()).availableGeometry()
    h.check("A: the table is on the screen", room.contains(cs.table().frameGeometry()), cs.table().frameGeometry())
    h.shot("A-table")
    for text in ("-", "abc", "10 kg", ""):
        typed(text, QtCore.Qt.Key_Return)
        keeps("B: %r" % text)
    typed("77", QtCore.Qt.Key_Escape)
    keeps("B: Esc")
    h.check("B: and the table open", cs.table() is not None and cs.table().isVisible())
    stands("B", "short")


def typed(text, key):
    cs.front(cs.table())
    w.double_click(grid().viewport(), cs.center(grid(), S["short"], S["width"]))
    editors = [e for e in grid().findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor opened in the cell", bool(editors)):
        return
    editors[0].selectAll()
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Delete)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], key)
    QtWidgets.QApplication.processEvents()


def show_row(which):
    cs.front(cs.table())
    rect = grid().visualItemRect(grid().item(grid().cell_of(S[which], "").row(), 0))
    w.click(grid().viewport(), rect.center())


def c_switch():
    for which in ("long", "short", "long", "short"):
        show_row(which)
        stands("C: click", which)
    for which in ("long", "short", "long", "short"):
        ti.undo()
        stands("C: Undo", which)
    for which in ("long", "short", "long", "short"):
        ti.redo()
        stands("C: Redo", which)


def d_delete():
    from fission180 import timeline_ops

    timeline_ops.delete(App.ActiveDocument, ["Pad"])
    App.ActiveDocument.recompute()
    show_row("long")
    h.check("D: no part, no error", volume() == 0, volume())
    ti.undo()
    ti.undo()


def d_back():
    stands("D: Undo", "short")
    show_row("long")
    stands("D: after it", "long")


def e_reopen():
    path = os.path.join(tempfile.mkdtemp(), "Careless.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    h.wait_for(lambda: cs.table() is None, "the table to close with its design")
    App.openDocument(path)


e_reopen.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.getObject("Pad") is not None
e_reopen.done_what = "the design is open again"


def e_table():
    si.menu_item("CONFIGURE", "Configuration Table")


e_table.done = a_open.done
e_table.done_what = a_open.done_what


def e_check():
    stands("E: reopened", "long")
    show_row("short")
    stands("E: the other row", "short")
    h.shot("E-end")
    cs.table().close()


h.run(
    "configurations_careless",
    [
        setup,
        a_open,
        b_nonsense,
        c_switch,
        d_delete,
        d_back,
        e_reopen,
        e_table,
        e_check,
    ],
    paced_by="state",
)
