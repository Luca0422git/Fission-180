# SPDX-License-Identifier: LGPL-2.1-or-later
"""Widgets that lie over one another although a layout holds both: words printed over words. A test that asks the widgets
for their text does not see it (found 2026-12-23 in the simulation's panel, only by eye).

    found(window) -> ["QLabel 'SW1 is open.' over QTreeWidget Fission180ElecSimVerdictList (in SimPanel)"]"""

from fission180.compat import QtCore, QtWidgets

LEAST = 3  # pixels both ways: frames may touch


def _name(widget):
    words = ""
    for ask in ("text", "currentText", "title"):
        try:
            words = str(getattr(widget, ask)())[:40]
        except Exception:
            continue
        if words:
            break
    return " ".join(one for one in (type(widget).__name__, widget.objectName(), repr(words) if words else "") if one)


def _shows(parent, point, pair):
    """True where that place is one of the two on the screen (not scrolled away, not in a tab behind another)."""
    top = QtWidgets.QApplication.widgetAt(parent.mapToGlobal(point))
    return top is not None and any(one is top or one == top or one.isAncestorOf(top) for one in pair)


def found(window):
    told = []
    for parent in [window] + window.findChildren(QtWidgets.QWidget):
        if not parent.isVisible() or parent.layout() is None or isinstance(parent, QtWidgets.QStackedWidget):
            continue
        layouts = [parent.layout()] + parent.layout().findChildren(QtWidgets.QLayout)
        kids = [one for one in parent.findChildren(QtWidgets.QWidget, "", QtCore.Qt.FindDirectChildrenOnly)
                if one.isVisible() and one.width() > 0 and one.height() > 0 and any(lay.indexOf(one) >= 0 for lay in layouts)]  # fmt: skip
        for n, one in enumerate(kids):
            for other in kids[n + 1:]:
                both = one.geometry().intersected(other.geometry())
                if both.width() >= LEAST and both.height() >= LEAST and _shows(parent, both.center(), (one, other)):
                    told.append("%s over %s (in %s)" % (_name(other), _name(one), type(parent).__name__))
    return told
