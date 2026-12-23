# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD's own toolbars stay away, also when FreeCAD shows one late.

FreeCAD's ToolBarManager shows its toolbars again from its own timer, 100 ms after a toolbar
preference was written. On a busy computer that came after Fission 180's last look (0.6 s after a
workbench change): the bar stayed beside the ribbon, which took icons away for want of room.

  A  Long after the start a toolbar preference is written, as FreeCAD does it itself: FreeCAD shows
     the bar, Fission 180 hides it again, and the ribbon has its whole width and all its icons.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

BAR = "Structure"
s = {"shown": 0}


def toolbar():
    return Gui.getMainWindow().findChild(QtWidgets.QToolBar, BAR)


def icons():
    return sorted(b.objectName() for b in h.ribbon_buttons() if b.objectName().startswith("Fission180Big_"))


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Bars")


def a_late():
    h.check("A hidden to start with", toolbar().isHidden())
    s["icons"] = icons()
    h.check("A the ribbon shows Rectangular Pattern", "Fission180Big_Rectangular_Pattern" in s["icons"], s["icons"])

    def seen(shown):
        s["shown"] += bool(shown)

    toolbar().visibilityChanged.connect(seen)
    prefs = App.ParamGet("User parameter:BaseApp/MainWindow/Toolbars")
    prefs.SetBool(BAR, not prefs.GetBool(BAR, False))
    prefs.SetBool(BAR, True)


a_late.done = lambda: s["shown"] > 0
a_late.done_what = "FreeCAD to show the toolbar"


def a_gone():
    h.check("A it is hidden again", toolbar().isHidden())
    h.check("A the ribbon has all its icons", icons() == s["icons"], (s["icons"], icons()))


h.run("toolbars_stay_away", [setup, a_late, a_gone], paced_by="state")
