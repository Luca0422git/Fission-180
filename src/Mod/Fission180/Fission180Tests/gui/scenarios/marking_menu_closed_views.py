# SPDX-License-Identifier: LGPL-2.1-or-later
"""Closed designs leave nothing of their 3D views behind in the right-click menu's list of
views (marking_menu._filters, E5-09): it kept the Python wrapper of every view Qt had deleted,
one more for every design opened and closed.

Open three designs and close them, then open a fourth: the list holds only views that still
exist, the fourth design's view among them, and a right click on it still opens the marking
menu."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

NAMES = ["ClosedViews1", "ClosedViews2", "ClosedViews3"]


def _alive(widget):
    import shiboken6

    return shiboken6.isValid(widget)


def setup():
    Gui.activateWorkbench("Fission180Workbench")


def open_three():
    for name in NAMES:
        App.newDocument(name)


open_three.done = lambda: all(n in App.listDocuments() for n in NAMES)


def views_listed():
    from fission180 import marking_menu

    def listed():
        # what a view's activation does (a new view's drawing area can be replaced once
        # after it is made: the activation after that lists the new one)
        marking_menu._install()
        return len([v for v in marking_menu._filters if _alive(v)]) >= len(NAMES)

    h.wait_for(listed, "each open design's view to have the right-click filter")


def close_three():
    for name in NAMES:
        App.closeDocument(name)


close_three.done = lambda: not any(n in App.listDocuments() for n in NAMES)


def open_fourth():
    App.newDocument("ClosedViewsAfter")


open_fourth.done = lambda: "ClosedViewsAfter" in App.listDocuments()


def only_live_views():
    from fission180 import marking_menu

    def clean():
        # the list is tidied when a view is activated (Qt deletes closed views a moment later)
        marking_menu._install()
        return all(_alive(v) for v in marking_menu._filters)

    h.wait_for(clean, "the right-click menu's list holds only views that exist")
    h.check(
        "the open design's view is in the list",
        any(v is h.gl_widget() for v in marking_menu._filters),
        len(marking_menu._filters),
    )


def right_click_opens_menu():
    from fission180 import marking_menu

    marking_menu._last_menu["widget"] = None
    gl = h.gl_widget()
    w.click(gl, QtCore.QPoint(gl.width() // 2, gl.height() // 2), button=QtCore.Qt.RightButton)


def menu_open():
    from fission180 import marking_menu

    menu = marking_menu._last_menu["widget"]
    h.check("a right click opens the marking menu", menu is not None and menu.isVisible())
    if menu is not None and menu.isVisible():
        menu.close()


h.run(
    "marking_menu_closed_views",
    [
        setup,
        open_three,
        views_listed,
        close_three,
        open_fourth,
        only_live_views,
        right_click_opens_menu,
        menu_open,
    ],
    paced_by="state",
)
