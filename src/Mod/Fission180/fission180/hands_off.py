# SPDX-License-Identifier: LGPL-2.1-or-later
"""No command by the keyboard while a design is computed.

FreeCAD lets the window live in the middle of a recompute (its progress bar) and keeps clicks and keys back
itself. But Qt gives a shortcut to its command before a filter sees the key: Ctrl+N made a new design and Ctrl+O
asked for a file inside the recompute of another one, and a design that is closed there ends the program
(2026-12-29). So shortcuts, and a window's Close, are dropped until the design is computed, as its clicks are.

A question asked meanwhile is answered as always, and Esc still stops the recompute."""

from . import warn
from .i18n import tr

_state = {"observer": None, "filter": None, "on": False}


def computing():
    import FreeCAD as App

    try:
        return any(d.Recomputing for d in App.listDocuments().values())
    except Exception:
        return False


def _filter():
    from .compat import QtCore, QtWidgets

    class Filter(QtCore.QObject):
        def eventFilter(self, _obj, event):
            try:
                kind = event.type()
                close = kind == QtCore.QEvent.Close
                if kind != QtCore.QEvent.Shortcut and not (close and event.spontaneous()):
                    return False
                if QtWidgets.QApplication.activeModalWidget() is not None or not computing():
                    return False
                if close:
                    event.ignore()
                _tell()
                return True
            except Exception:
                return False

    return Filter()


def _tell():
    import FreeCADGui as Gui

    Gui.getMainWindow().statusBar().showMessage(tr("The design is being computed: try that again in a moment."), 4000)


def _hold():
    from .compat import QtCore, QtWidgets

    if _state["on"]:
        return
    if _state["filter"] is None:
        _state["filter"] = _filter()
    QtWidgets.QApplication.instance().installEventFilter(_state["filter"])
    _state["on"] = True
    QtCore.QTimer.singleShot(0, _let_go)


def _let_go():
    """Once nothing is computed any more. (A recompute that is stopped tells nobody that it is over, and this timer
    runs in the middle of one too.)"""
    from .compat import QtCore, QtWidgets

    try:
        if computing():
            QtCore.QTimer.singleShot(200, _let_go)
            return
        QtWidgets.QApplication.instance().removeEventFilter(_state["filter"])
        _state["on"] = False
    except Exception as exc:
        warn("keys while a design is computed: %s" % exc)


class _Watch:
    def slotBeforeRecomputeDocument(self, _doc):
        try:
            _hold()
        except Exception:
            pass  # never out of FreeCAD's callback


def install():
    import FreeCAD as App

    if _state["observer"] is None and App.GuiUp:
        _state["observer"] = _Watch()
        App.addDocumentObserver(_state["observer"])
