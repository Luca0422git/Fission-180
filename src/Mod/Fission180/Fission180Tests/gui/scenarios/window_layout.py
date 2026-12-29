# SPDX-License-Identifier: LGPL-2.1-or-later
"""File > View, Enter Full Screen, File > Upload, File > New Drawing Template, and which way
the ViewCube is turned.

  L1 File > View has every part of the window, ticked while it shows. Show Browser and Show
     Timeline: gone, the ticks too; Ctrl+Alt+B brings the browser back.
  L2 Show Navigation Bar off: it stays off after Home was in front.
  L3 Show Text Commands: FreeCAD's Python console opens; Reset to Default Layout closes it and
     puts the bar and the timeline back.
  L4 Ctrl+Shift+F: the whole screen; again: as before.
  C1 From Top, the cube's right-click > Set Current View as Front: the camera stays, the cube
     shows FRONT; a click on its TOP looks along the design's Y; Named Views > Front looks along
     Z; Reset Front: as at first (and not offered again).
  U1 File > Upload copies a design into the folder the Data Panel shows.
  D1 File > New Drawing Template: a sheet with Title Block Layout open; Save as Template: Create
     Drawing's list has it.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import viewcube_input as vc
from Fission180Tests.gui import widget_input as w

ALL = {
    "Show Data Panel": False,
    "Show Browser": True,
    "Show Text Commands": False,
    "Show Navigation Bar": True,
    "Show ViewCube": True,
    "Show Timeline": True,
}
CTRL, ALT, SHIFT = QtCore.Qt.ControlModifier, QtCore.Qt.AltModifier, QtCore.Qt.ShiftModifier
s = {}


def file_menu(path, read=None):
    button = w.quick_access("Menu")
    h.pointer_to(button, button.rect().center())
    return h.choose_from(button.click, path, "File > %s" % " > ".join(path), read=read)


def ticks():
    """{entry: ticked} of File > View."""
    found = {}

    def read(menu):
        file = [a.menu() for a in h.entries(menu) if h.entry_text(a) == "File"][0]
        view = [a.menu() for a in file.actions() if h.entry_text(a) == "View"][0]
        view.aboutToShow.emit()
        for action in view.actions():
            if action.isCheckable():
                found[h.entry_text(action)] = action.isChecked()

    file_menu([], read)
    return found


def dock(name):
    return Gui.getMainWindow().findChild(QtWidgets.QDockWidget, name)


def shown(name):
    found = dock(name)
    return found is not None and found.isVisible()


def bar():
    from fission180 import navbar_ui

    return navbar_ui.bar().isVisible()


def setup():
    vc.setup("Layout")


# -- File > View -------------------------------------------------------------------------------
def l1_open():
    s["high"] = dock("Fission180TimelineDock").height()
    found = ticks()
    h.check("L1 every part is there, ticked while it shows", found == ALL, found)
    file_menu(["File", "View", "Show Browser"])
    file_menu(["File", "View", "Show Timeline"])


def l1_gone():
    h.check("L1 the browser is gone", not shown("Model"))
    h.check("L1 the timeline is gone", not shown("Fission180TimelineDock"))
    found = ticks()
    h.check(
        "L1 their ticks too", not found.get("Show Browser") and not found.get("Show Timeline"), found
    )
    h.press(QtCore.Qt.Key_B, CTRL | ALT)


def l1_back():
    h.check("L1 Ctrl+Alt+B brings the browser back", shown("Model"))


def l2_off():
    file_menu(["File", "View", "Show Navigation Bar"])


def l2_home():
    h.check("L2 the navigation bar is gone", not bar())
    Gui.runCommand("Fission180_Home")


def l2_design():
    from fission180 import home_ui

    h.check("L2 Home is in front", home_ui.is_active())
    area = Gui.getMainWindow().centralWidget()
    for sub in area.subWindowList():
        if sub is not home_ui.subwindow():
            area.setActiveSubWindow(sub)


def l2_still_off():
    h.check("L2 back on the design it is still off", not bar())


def _written():
    """Lines that FreeCAD's steps write into the text commands (each cost 1 to 2 ms, also closed: 2026-12-29)."""
    text = dock("Python console").findChild(QtWidgets.QPlainTextEdit)
    before = text.blockCount()
    for _ in range(3):
        Gui.doCommand("App.ActiveDocument")
    return text.blockCount() - before


def l3_console():
    h.check("L3 nothing is written into the text commands while they are closed", _written() == 0)
    file_menu(["File", "View", "Show Text Commands"])


def l3_reset():
    h.check("L3 the text commands show", shown("Python console"))
    h.check("L3 what is done is written there", _written() >= 3)
    h.shot("L3-console")
    file_menu(["File", "View", "Reset to Default Layout"])


def l3_default():
    found = ticks()
    h.check("L3 everything as at first", found == ALL, found)
    h.check("L3 nothing is written into the closed panel", _written() == 0)
    h.check("L3 ... in the window too", bar() and shown("Model") and shown("Fission180TimelineDock"))
    high = dock("Fission180TimelineDock").height()
    h.check("L3 the timeline is as low as at first", abs(high - s["high"]) <= 2, (high, s["high"]))
    h.shot("L3-reset")


def l4_full():
    s["state"] = Gui.getMainWindow().isMaximized()
    h.press(QtCore.Qt.Key_F, CTRL | SHIFT)


def l4_is_full():
    h.check("L4 Ctrl+Shift+F: full screen", Gui.getMainWindow().isFullScreen())
    h.press(QtCore.Qt.Key_F, CTRL | SHIFT)


def l4_window():
    h.check("L4 again: a window", not Gui.getMainWindow().isFullScreen())


# -- the ViewCube --------------------------------------------------------------------------------
def c1_top():
    vc.click("top")


def c1_front():
    s["menu"] = [text for text, _on in vc.menu_texts(on="top")["texts"]]
    vc.choose(["Set Current View as Front"], on="top")


def c1_turned():
    h.check(
        "C1 the menu has Front, Top and Reset Front",
        s["menu"][-3:] == ["Set Current View as Front", "Set Current View as Top", "Reset Front"],
        s["menu"],
    )
    h.check("C1 the camera stays", vc.looks_along((0, 0, -1)), vc.describe())
    h.check("C1 the cube shows FRONT", vc.cube().face == "front", vc.cube().face)
    h.shot("C1-front")
    vc.click("turn-up")


def c1_along_y():
    h.check("C1 its TOP looks along the design's Y", vc.looks_along((0, -1, 0)), vc.describe())
    h.check("C1 ... and is TOP on the cube", vc.cube().face == "top", vc.cube().face)
    t.click_row("FRONT")


def c1_named():
    h.check("C1 Named Views > Front looks along Z", vc.looks_along((0, 0, -1)), vc.describe())
    vc.choose(["Reset Front"], on="front")


def c1_reset():
    h.check("C1 Reset Front: the cube shows TOP again", vc.cube().face == "top", vc.cube().face)
    t.click_row("FRONT")


def c1_done():
    h.check("C1 Front looks along the design's Y again", vc.looks_along((0, 1, 0)), vc.describe())


# -- Upload --------------------------------------------------------------------------------------
def u1_file():
    from fission180 import versions_ui

    folder = tempfile.mkdtemp()
    s["file"] = os.path.join(folder, "Uploaded.FCStd")
    App.ActiveDocument.saveCopy(s["file"])
    versions_ui.UPLOAD_PICKER = lambda: s["file"]


def u1_upload():
    file_menu(["File", "Upload"])


def u1_there():
    from fission180 import versions_ui

    versions_ui.UPLOAD_PICKER = None
    h.check("U1 the Data Panel opens", versions_ui.panel_visible())
    copied = os.path.join(versions_ui.panel().folder, "Uploaded.FCStd")
    h.check("U1 the copy is in its folder", os.path.isfile(copied), copied)
    h.check("U1 the file itself stays", os.path.isfile(s["file"]))
    versions_ui.hide_panel()


# -- New Drawing Template --------------------------------------------------------------------------
def d1_new():
    file_menu(["File", "New Drawing Template"])


def panel():
    from fission180 import taskui

    return taskui.current()


def d1_open():
    p = panel()
    h.check("D1 Title Block Layout is open", getattr(p, "title", None) == "Title Block Layout", p)
    h.check("D1 no navigation bar over the sheet", not bar())
    h.shot("D1-template")
    p.name.setText("My block")
    w.click(p.save_button, p.save_button.rect().center())


def d1_saved():
    from fission180 import drawing_templates

    h.check(
        "D1 Create Drawing's list has it",
        "My block" in drawing_templates.choices(),
        drawing_templates.choices(),
    )
    h.keyboard(QtCore.Qt.Key_Escape)


def d1_done():
    t.no_popups("D1")


d1_new.done = lambda: panel() is not None
STEPS = [
    setup,
    l1_open,
    l1_gone,
    l1_back,
    l2_off,
    l2_home,
    l2_design,
    l2_still_off,
    l3_console,
    l3_reset,
    l3_default,
    l4_full,
    l4_is_full,
    l4_window,
    c1_top,
    c1_front,
    c1_turned,
    c1_along_y,
    c1_named,
    c1_reset,
    c1_done,
    u1_file,
    u1_upload,
    u1_there,
    d1_new,
    d1_open,
    d1_saved,
    d1_done,
]


h.run("window_layout", STEPS, paced_by="state")
