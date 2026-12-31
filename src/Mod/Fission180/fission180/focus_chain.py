# SPDX-License-Identifier: LGPL-2.1-or-later
"""Looking along a window's Tab order without harm.

QWidget.nextInFocusChain() and previousInFocusChain() have a catch in PySide: the widget they answer becomes the
CHILD, for Python, of the one asked. The order goes through the window itself, so FreeCAD's main window became the
child of the last box of a dialog; when that dialog closed, the Python object of the main window was marked as deleted,
and with it every one found through it and kept: the tabs' area of the navigation bar, of Home... "Internal C++ object
(QMdiArea) already deleted", with the window still there (2026-12-31: the number pad's Next key in VR).

along() is the only place that asks for the chain; it puts the family right again afterwards.
"""

MOST = 2000  # widgets looked at


def along(start, look, back=False):
    """look(widget) for each widget after `start` in its window's Tab order (back: before it), round to it again,
    until it answers something else than None: that answer, else None."""
    ask = "previousInFocusChain" if back else "nextInFocusChain"
    window = start.window()
    try:
        widget = getattr(start, ask)()
        for _ in range(MOST):
            if widget is None or widget is start:
                break
            answer = look(widget)
            if answer is not None:
                return answer
            widget = getattr(widget, ask)()
        return None
    finally:
        _family(window)


def _family(window):
    """For Python every widget of the window is the window's child again (findChildren says so), and the window belongs
    to its first widget, which goes when the window goes, and no longer to one of a dialog."""
    from .compat import QtWidgets

    window.findChildren(QtWidgets.QWidget)
    first = window.nextInFocusChain()
    if first is not None and first is not window:
        first.previousInFocusChain()
