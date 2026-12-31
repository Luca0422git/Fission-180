# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's icon, also where it is small (title bar, taskbar, Alt+Tab, dialogs).

FreeCAD gives its window one picture of 64 pixels and lets the system scale it down (Gui/Application.cpp, "AppIcon").
Fission 180's mark has too much detail for that: at SMALL pixels and less the icon has a picture of the simpler mark
(icons/fission180-small.svg, made with the other one by tools/fission180/make_app_icons.py). Only in the Fission 180
program: a quick update inside the official FreeCAD leaves FreeCAD's icon alone."""

import os

from . import warn

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SMALL = 32  # (tools/fission180/app_mark.py SMALL_ICON)
ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")


def file_for(size):
    return os.path.join(ICONS, "fission180-small.svg" if size <= SMALL else "fission180.svg")


def icon():
    """The QIcon with a picture for each size."""
    from PySide import QtCore, QtGui, QtSvg

    found, renderers = QtGui.QIcon(), {}
    for size in SIZES:
        path = file_for(size)
        renderer = renderers.setdefault(path, None) or QtSvg.QSvgRenderer(path)
        renderers[path] = renderer
        if not renderer.isValid():
            continue
        picture = QtGui.QPixmap(size, size)
        picture.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(picture)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        renderer.render(painter)
        painter.end()
        found.addPixmap(picture)
    return found


def apply():
    """At each start of the Fission 180 program: its window and every window after it have the icon."""
    try:
        import FreeCAD as App
        import FreeCADGui as Gui
        from PySide import QtWidgets

        from . import window_title

        if not window_title.is_own_program(App.ConfigGet("Application"), App.ConfigGet("ExeName")):
            return False
        made = icon()
        if made.isNull():
            return False
        QtWidgets.QApplication.setWindowIcon(made)
        main = Gui.getMainWindow()
        if main is not None:
            main.setWindowIcon(made)
        return True
    except Exception as exc:
        warn("window icon: %s" % exc)
        return False
