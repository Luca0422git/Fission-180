# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser keeps its width when the Data Panel closes (phone pass, 2026-12-14; on the PC
too): after the panel closed the browser stayed about twice as wide (256 -> 498 px on the PC,
256 -> 493 on the phone), the 3D view that much narrower, also for the next design. Real
input:

A  A design open: the browser's width and the 3D view's are noted. The quick-access Data Panel
   button: the panel shows beside the browser, the browser keeps its width.
B  The panel's x: the panel closes; the browser and the 3D view have their widths back.
C  Ctrl+Alt+P opens it again, Ctrl+Alt+P closes it: the same widths again.
D  A new design: the browser and the 3D view still have their widths.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi

s = {}
SLACK = 4  # px: a splitter rounds


def ui():
    from fission180 import versions_ui

    return versions_ui


def dock():
    return ui()._state.get("dock")


def shown():
    d = dock()
    return d is not None and d.isVisible()


def browser():
    from fission180 import browser_ui

    return browser_ui._state.get("dock")


def widths():
    return browser().width(), h.gl_widget().width()


def same_widths(tag):
    (b0, v0), (b1, v1) = s["widths"], widths()
    h.check(
        "%s the browser has its width back" % tag,
        abs(b1 - b0) <= SLACK,
        "browser %d -> %d px" % (b0, b1),
    )
    h.check(
        "%s ... and the 3D view its width" % tag,
        abs(v1 - v0) <= SLACK,
        "3D view %d -> %d px" % (v0, v1),
    )


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PanelWidth")
    h.fit()


new_design.done = lambda: browser() is not None and browser().isVisible()
new_design.done_what = "the browser"


def a_note():
    s["widths"] = widths()
    h.note("widths", "browser %d, 3D view %d" % s["widths"])
    h.check("A the browser is a usual width", 150 <= s["widths"][0] <= 420, s["widths"])


def a_open():
    button = wi.quick_access("Data Panel")
    if h.check("A the quick-access Data Panel button", button is not None):
        wi.click(button)


a_open.done = shown
a_open.done_what = "the Data Panel to show"


def a_beside():
    d = dock()
    main = Gui.getMainWindow()
    h.check("A the panel is on the left", main.dockWidgetArea(d) == QtCore.Qt.LeftDockWidgetArea)
    b0, v0 = s["widths"]
    h.check(
        "A the browser keeps its width beside the panel",
        abs(browser().width() - b0) <= SLACK,
        "browser %d -> %d px" % (b0, browser().width()),
    )
    h.check("A the 3D view gives the room", h.gl_widget().width() < v0, (v0, h.gl_widget().width()))
    h.shot("A-open")


def b_close():
    close = dock().findChild(QtWidgets.QToolButton, "Fission180DataPanelClose")
    if h.check("B the panel's x", close is not None and close.isVisible()):
        wi.click(close)


b_close.done = lambda: not shown()
b_close.done_what = "the panel to close"


def b_widths():
    same_widths("B")
    h.shot("B-closed")


def c_open():
    h.press("p", QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)


c_open.done = shown
c_open.done_what = "the Data Panel to show again"


def c_close():
    h.check(
        "C the browser keeps its width beside the panel",
        abs(browser().width() - s["widths"][0]) <= SLACK,
        (s["widths"][0], browser().width()),
    )
    h.press("p", QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)


c_close.done = lambda: not shown()
c_close.done_what = "the panel to close (Ctrl+Alt+P)"


def c_widths():
    same_widths("C")


def d_new():
    App.newDocument("PanelWidth2")
    h.fit()


d_new.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == "PanelWidth2"
d_new.done_what = "the new design in front"


def d_widths():
    same_widths("D")
    h.shot("D-next-design")


h.run(
    "data_panel_browser_width",
    [
        new_design,
        a_note,
        a_open,
        a_beside,
        b_close,
        b_widths,
        c_open,
        c_close,
        c_widths,
        d_new,
        d_widths,
    ],
    paced_by="state",
)
