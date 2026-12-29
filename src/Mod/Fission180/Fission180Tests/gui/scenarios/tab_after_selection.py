# SPDX-License-Identifier: LGPL-2.1-or-later
"""Another tab comes to the front right after something was selected: it stays there.

FreeCAD's own model tree lives on, hidden behind Fission 180's browser. Its Sync View brought the
design with the selection back to the front 0.1 s after every change of the selection (a timer of
its own; exchange_get_latest's Open failed so on GitHub, once in many runs). Here the other tab
is asked for in the same moment as the selection; the step ends when that timer has run.

A  A body selected in One, then Two opened as the Data Panel, a linked component's Open and a
   drawing's Open do it: Two is in front and has the keyboard.
B  The same with a click on Two's tab.
C  The same with the Home tab.
D  Fission 180 off: FreeCAD's Sync View is as the user had it (on, and off when he had it off), and its tree marks what
   is selected; hidden behind the browser it marks nothing (3 s of Select All in a design of 2,500 objects).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h

TREE = "User parameter:BaseApp/Preferences/TreeView"
s = {}


def tab():
    bar = h.document_tabs()
    return bar.tabText(bar.currentIndex()).rstrip("*")


def sync_view():
    """(set at all, on)"""
    group = App.ParamGet(TREE)
    return "SyncView" in group.GetBools(), group.GetBool("SyncView", True)


def tree():
    from fission180 import browser_ui

    old = browser_ui._state["original"]
    return old if isinstance(old, QtWidgets.QTreeWidget) else old.findChildren(QtWidgets.QTreeWidget)[0]


def tree_looked():
    """FreeCAD's tree has seen what is selected: the timer it starts with each selection has run."""
    return not any(t.isActive() for t in tree().findChildren(QtCore.QTimer) if t.isSingleShot())


def marked():
    return [item.text(0) for item in tree().selectedItems()]


def setup():
    from fission180 import home_ui

    home_ui.show()
    s["folder"] = tempfile.mkdtemp()
    for name in ("One", "Two"):
        doc = home_ui.new_design()
        doc.Label = name
        box = doc.addObject("Part::Box", "Box")
        box.Label = name + " box"
        doc.recompute()
        doc.saveAs(os.path.join(s["folder"], name + ".FCStd"))
        s[name] = doc
    s["box"] = s["One"].Box


def to_one():
    bl.click_tab("One")
    Gui.Selection.clearSelection(s["One"].Name)  # (each design keeps its own)


def one_ready():
    return tab() == "One" and tree_looked()


def leave(how):
    """Select the box, and ask for another tab in the same moment."""

    def step():
        Gui.Selection.addSelection(s["One"].Name, "Box")
        how()

    step.__name__ = "leave_" + how.__name__
    step.done = tree_looked
    step.done_what = "FreeCAD's own tree has seen the selection"
    return step


def open_two():
    from fission180 import versions_ui

    versions_ui.open_design(s["Two"].FileName)


def click_two():
    bl.click_tab("Two")


def click_home():
    bl.click_tab("Home")


def stays(label, what):
    def step():
        h.check("%s: %s stays in front" % (what, label), tab() == label, tab())
        if label != "Home":
            h.check("%s: it is the active design" % what, App.ActiveDocument.Label == label, App.ActiveDocument.Label)
            focus = QtWidgets.QApplication.focusWidget()
            area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea).activeSubWindow()
            h.check("%s: its view has the keyboard" % what, focus is not None and area.isAncestorOf(focus), focus)
        h.check("%s: the hidden tree marks no rows" % what, marked() == [], marked())

    step.__name__ = "stays_" + label.lower()
    return step


def d_off():
    h.check("D Sync View is off while Fission 180 is on", sync_view() == (True, False), sync_view())
    Gui.activateWorkbench("PartWorkbench")


d_off.done = lambda: sync_view() != (True, False)
d_off.done_what = "FreeCAD's own setting back"


def d_select():
    h.check("D Fission 180 off: not set, as before", sync_view()[0] is False, sync_view())
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["One"].Name, "Box")


d_select.done = lambda: marked() == [s["box"].Label]
d_select.done_what = "FreeCAD's tree marks what is selected"


def d_given_back():
    App.ParamGet(TREE).SetBool("SyncView", False)  # (a user who has it off)
    Gui.activateWorkbench("Fission180Workbench")
    Gui.activateWorkbench("PartWorkbench")
    h.check("D ... off when the user had it off", sync_view() == (True, False), sync_view())
    App.ParamGet(TREE).RemBool("SyncView")
    Gui.activateWorkbench("Fission180Workbench")


to_one.done = one_ready
to_one.done_what = "One in front, nothing selected"
steps = [setup]
for how, label, what in ((open_two, "Two", "A Open"), (click_two, "Two", "B a click on its tab"), (click_home, "Home", "C the Home tab")):
    steps += [to_one, leave(how), stays(label, what)]
h.run("tab_after_selection", steps + [d_off, d_select, d_given_back], paced_by="state")
