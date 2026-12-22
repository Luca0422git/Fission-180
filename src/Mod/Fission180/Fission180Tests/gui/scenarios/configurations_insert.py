# SPDX-License-Identifier: LGPL-2.1-or-later
"""A configured design inserted into another (gap G-66) with real input.

Bracket.FCStd: a 40 x 20 x 10 block, user parameter width; configurations Short (width 40,
8000 mm3, active) and Long (width 60, 12000 mm3).

A  Insert into Current Design: Select Configuration asks which one, with its values. Search
   "60": only Long is left and picked; OK: the component "Bracket - Long" (12000 mm3) comes in
   and the Move dialog places it.
B  Right-click it in the browser > Switch Configuration: the list opens on Long; double-click
   Short: 8000 mm3, "Bracket - Short"; Ctrl+Z: Long again.
C  Insert again, Cancel: nothing came in, no undo step, Bracket is not left open.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def select():
    from fission180 import configurations_ui

    d = configurations_ui._open["select"]
    return d if d is not None and d.isVisible() else None


def linked():
    from fission180 import design_insert

    return design_insert.linked_components(App.ActiveDocument)


def volume(comp):
    from fission180 import components

    return sum(b.Shape.Volume for b in components.bodies_in(comp.Document, comp))


def setup():
    import Sketcher

    from fission180 import configurations as conf
    from fission180 import parameters

    Gui.activateWorkbench("Fission180Workbench")
    folder = s["folder"] = tempfile.mkdtemp()
    d = App.newDocument("Bracket")
    body = d.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, 0, 0, 40, 20)
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    across = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40))
    parameters.add_user(d, "width", "mm", "40")
    parameters.set_expression(sk, ".Constraints[%d]" % across, "Parameters.width")
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sk, 10
    d.recompute()
    conf.create(d)
    column = conf.add_columns(d, [conf.aspect_for(d, "parameter", name="width")])[0]
    (long,) = conf.add_rows(d)
    conf.rename_row(d, conf.load(d)["active"], "Short")
    conf.rename_row(d, long, "Long")
    conf.set_cell(d, long, column, "60 mm")
    s["path"] = os.path.join(folder, "Bracket.FCStd")
    d.saveAs(s["path"])
    App.closeDocument(d.Name)
    frame = App.newDocument("Frame")
    frame.saveAs(os.path.join(folder, "Frame.FCStd"))
    s["frame"] = frame.Name


def insert():
    from fission180 import versions_ui

    versions_ui.insert_design(s["path"])


def a_insert():
    insert()


a_insert.done = lambda: select() is not None
a_insert.done_what = "Select Configuration is open"


def a_search():
    d = select()
    names = [r.text(0) for r in d.rows()]
    h.check("A: both configurations", names == ["Short", "Long"], names)
    h.check("A: with their values", [r.text(1) for r in d.rows()] == ["40 mm", "60 mm"])
    h.check("A: the active one is proposed", d.list.currentItem().text(0) == "Short")
    d.activateWindow()
    d.search.setFocus()
    QtTest.QTest.keyClicks(d.search, "60")
    h.check("A: 60 leaves Long", [r.isHidden() for r in d.rows()] == [True, False])
    h.check("A: and picks it", d.list.currentItem().text(0) == "Long")
    h.shot("A-select")
    w.click(d.buttons.button(QtWidgets.QDialogButtonBox.Ok))


a_search.done = lambda: bool(linked()) and Gui.Control.activeDialog()
a_search.done_what = "the component is in, the Move dialog open"


def a_place():
    comp = linked()[0]
    h.check("A: named after both", comp.Label == "Bracket - Long", comp.Label)
    h.check("A: 60 x 20 x 10", abs(volume(comp) - 12000) < 1e-3, volume(comp))
    from fission180 import taskui

    taskui.current().finish()


a_place.done = lambda: not Gui.Control.activeDialog()
a_place.done_what = "the Move dialog closed"


def b_menu():
    tree = Gui.getMainWindow().findChild(QtWidgets.QTreeWidget, "Fission180Browser")
    item = tree.row("Bracket - Long")
    if not h.check("B: in the browser", item is not None):
        return
    tree.scrollToItem(item)
    rect = tree.visualItemRect(item)
    w.right_click(
        tree.viewport(), QtCore.QPoint(rect.left() + 60, rect.center().y()), "Switch Configuration"
    )


b_menu.done = lambda: select() is not None
b_menu.done_what = "Select Configuration is open"


def b_pick():
    d = select()
    h.check("B: on the one it shows", d.list.currentItem().text(0) == "Long")
    rect = d.list.visualItemRect(d.rows()[0])
    w.double_click(d.list.viewport(), rect.center())


b_pick.done = lambda: abs(volume(linked()[0]) - 8000) < 1e-3
b_pick.done_what = "the component is Short"


def b_undo():
    h.check("B: its name follows", linked()[0].Label == "Bracket - Short", linked()[0].Label)
    main = Gui.getMainWindow()
    main.activateWindow()  # (a shortcut needs it; the dialog that just closed had the keyboard)
    h.wait_for(main.isActiveWindow, "the main window has the keyboard again")
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


b_undo.done = lambda: linked()[0].Label == "Bracket - Long"
b_undo.done_what = "Undo brings Long back"


def c_insert():
    comp = linked()[0]
    h.check("B: Long again", abs(volume(comp) - 12000) < 1e-3, volume(comp))
    s["undos"] = list(App.ActiveDocument.UndoNames)
    insert()


c_insert.done = lambda: select() is not None
c_insert.done_what = "Select Configuration is open"


def c_cancel():
    w.key(select(), QtCore.Qt.Key_Escape)


c_cancel.done = lambda: select() is None
c_cancel.done_what = "it closed"


def c_check():
    h.check("C: nothing came in", len(linked()) == 1)
    h.check("C: no undo step", list(App.ActiveDocument.UndoNames) == s["undos"])
    h.check("C: Frame is the active design", App.ActiveDocument.Name == s["frame"])


h.run(
    "configurations_insert",
    [
        setup,
        a_insert,
        a_search,
        a_place,
        b_menu,
        b_pick,
        b_undo,
        c_insert,
        c_cancel,
        c_check,
    ],
    paced_by="state",
)
