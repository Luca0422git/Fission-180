# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's old menus are let go (fission180/menu_leftovers.py; the performance hunt of
2026-12-21): every workbench switch made a new menu bar and kept the old one's 58 menus, and
opening and finishing a sketch switches twice.

  A  a sketch opened and finished ten times: no more menus and widgets than after the first
     times (it was 116 menus more each time), but for the small workbench lists that are kept.
  B  the menu bar still has its menus with their entries, and an add-on's own menu that is out of
     the bar for now is not touched.
  C  the workbench list changed (FreeCAD then writes to every View > Workbench
     menu it ever made: a deleted one would end FreeCAD): the lists follow.
  D  a workbench chosen in the menu bar's own View > Workbench menu: it opens.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

S = {}


def menus():
    return Gui.getMainWindow().findChildren(QtWidgets.QMenu)


def bar():
    return Gui.getMainWindow().menuBar()


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Menus")
    body = commands.ensure_body()
    S["sketch"] = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    addon = S["addon"] = QtWidgets.QMenu("My add-on", bar())
    addon.setObjectName("MyAddOnMenu")
    addon.addAction("Hello")


def in_and_out():
    from fission180 import commands

    Gui.ActiveDocument.setEdit(S["sketch"].Name)
    h.wait_for(h.in_sketch, "the sketch to open")
    h.settle("the open sketch")
    commands.leave_edit()
    h.wait_for(lambda: not h.in_sketch(), "the sketch to close")
    h.settle("the finished sketch")


def a_warm_up():
    for _ in range(3):
        in_and_out()
    S["menus"], S["widgets"] = len(menus()), len(QtWidgets.QApplication.allWidgets())


def b_ten_sketches():
    for _ in range(10):
        in_and_out()
    more = len(menus()) - S["menus"]
    lists = 2 * 10  # (the workbench list of each switch is kept)
    h.check("A: ten sketches leave no menus behind", more <= lists + 5, more)
    widgets = len(QtWidgets.QApplication.allWidgets()) - S["widgets"]
    h.check("A: nor other widgets", widgets <= lists + 60, widgets)


def c_the_bar():
    titles = [a.text().replace("&", "") for a in bar().actions()]
    h.check("B: the menu bar has its menus", {"File", "Edit", "View"} <= set(titles), titles)
    shown = bar().actions()
    sizes = {m.title(): len(m.actions()) for m in menus() if m.menuAction() in shown}
    h.check("B: with their entries", sizes and min(sizes.values()) > 0, sizes)
    kept = [m for m in bar().findChildren(QtWidgets.QMenu) if m.objectName() == "MyAddOnMenu"]
    h.check("B: an add-on's own menu stays", len(kept) == 1 and len(S["addon"].actions()) == 1, kept)


def workbench_lists():
    """Every View > Workbench list, the kept ones too."""
    found = [m for m in menus() if any(a.objectName() == "PartWorkbench" for a in m.actions())]
    return [m for m in found if m.objectName() != "Fission180OldWorkbenchLists"]


def named(name):
    return [m for m in workbench_lists() if any(a.objectName() == name for a in m.actions())]


class LateWorkbench(Gui.Workbench):
    """An add-on's workbench that comes while FreeCAD runs."""

    MenuText = "Late"
    ToolTip = "Late"

    def Initialize(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"


def d_other_workbenches():
    # FreeCAD tells every list it ever made (as OK in its preferences does)
    lists = len(workbench_lists())
    h.check("C: lists were kept", lists >= 20, lists)
    Gui.addWorkbench(LateWorkbench())
    h.settle("the new workbench")
    h.check("C: every list has the new workbench", len(named("LateWorkbench")) == lists, lists)
    Gui.removeWorkbench("LateWorkbench")
    h.settle("the workbench gone again")
    h.check("C: and loses it again", not named("LateWorkbench"), len(named("LateWorkbench")))
    h.check("C: the lists are all there", len(workbench_lists()) == lists, len(workbench_lists()))


def in_the_bar(menu):
    """The menu is in a menu that the bar shows (not one of the kept, old lists)."""
    above = menu.parent()
    return isinstance(above, QtWidgets.QMenu) and above.menuAction() in bar().actions()


def e_a_workbench_from_the_menu():
    lists = [m for m in workbench_lists() if in_the_bar(m)]
    h.check("D: the menu bar has the workbenches", len(lists) == 1, len(lists))
    next(a for a in lists[0].actions() if a.objectName() == "PartWorkbench").trigger()
    h.settle("the Part workbench")
    h.check("D: Part opened", Gui.activeWorkbench().name() == "PartWorkbench", Gui.activeWorkbench())
    Gui.activateWorkbench("Fission180Workbench")
    h.settle("Fission 180 again")


h.run(
    "sketch_menus_let_go",
    [setup, a_warm_up, b_ten_sketches, c_the_bar, d_other_workbenches, e_a_workbench_from_the_menu],
    paced_by="state",
)
