# SPDX-License-Identifier: LGPL-2.1-or-later
"""The screen a window is on, asked for in the one way that cannot delete it.

Never `widget.screen()` (nor `window.windowHandle().screen()`): PySide then writes down that the
screen belongs to that widget ("the parent of what a method without arguments gives is the
object asked": shiboken's guess for every Qt class). There is one QScreen for the whole program,
and it belongs to Qt. When Python's collector later clears a dialog's Python object that is part
of a loop of references, it first cuts the screen loose from it, the screen counts as Python's
own, and it is deleted: Qt goes on with a freed screen, and FreeCAD crashes a moment later
somewhere else (the next window that opens, moves or draws its text). That was the crash of
parameters_csv (GitHub, 2026-12-23): dialog_fit asked every dialog for its screen, and the
collector's tick (gc_main_thread) came while the second file window was open.

`QGuiApplication.screenAt()`, `.screens()` and `.primaryScreen()` belong to no object, so nothing
is written down. tests: unit/test_screens.py (no `.screen()` in Fission 180's code), the scenario
screen_kept (a loop of references, the collector, and the screen is still Qt's).
"""


def away(rect, point):
    """How far `point` (x, y) is outside `rect` (x, y, width, height), 0 inside. Pure numbers."""
    x, y, w, h = rect
    dx = max(x - point[0], 0, point[0] - (x + w - 1))
    dy = max(y - point[1], 0, point[1] - (y + h - 1))
    return dx * dx + dy * dy


def nearest(rects, point):
    """The index of the rectangle the point is in, else of the nearest one; None without any."""
    if not rects:
        return None
    return min(range(len(rects)), key=lambda i: away(rects[i], point))


def of(widget=None):
    """The QScreen that has the middle of `widget` (or the nearest to it; the first screen
    without a widget). None when there is no screen at all. Never keep it: ask again."""
    from .compat import QtCore, QtGui  # (the numbers above need no Qt: unit tests)

    screens = QtGui.QGuiApplication.screens()
    if widget is None or not screens:
        return QtGui.QGuiApplication.primaryScreen()
    middle = widget.mapToGlobal(QtCore.QPoint(widget.width() // 2, widget.height() // 2))
    rects = []
    for screen in screens:
        area = screen.geometry()
        rects.append((area.x(), area.y(), area.width(), area.height()))
    return screens[nearest(rects, (middle.x(), middle.y()))]
