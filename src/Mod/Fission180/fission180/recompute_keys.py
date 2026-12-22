# SPDX-License-Identifier: LGPL-2.1-or-later
"""Clicks and keys during a recompute while a sketch or a dialog is open wait for its end.

FreeCAD looks at the mouse and the keyboard between the steps of a long recompute and throws away
what it finds (Gui/ProgressBar.cpp). preview.keys_wait() keeps the dialogs' previews and Finish
Sketch from doing that; this does the same for every other recompute (a step made by a tool, a
formula, a follower) while the person is in the middle of something: FreeCAD's own setting
CanAbortRecompute is off for its length, so nothing is read before the end. With nothing open a
long rebuild keeps its progress bar and Esc; with a mouse button down nothing changes
(drag_guard.py)."""

import FreeCAD as App

PARAMS = "User parameter:BaseApp/Preferences/Document"
KEY = "CanAbortRecompute"


def _busy_person():
    """A sketch or one of Fission 180's dialogs is open, and no mouse button is down."""
    from . import pointer, sketch_mode, taskui
    from .compat import QtCore

    if pointer.buttons() != QtCore.Qt.NoButton:
        return False
    return sketch_mode.current() is not None or taskui.current() is not None


class _Watch:
    def __init__(self):
        self.off = None  # the document whose recompute runs with the setting off

    def slotBeforeRecomputeDocument(self, doc):
        try:
            self._back()
            if _busy_person():
                group = App.ParamGet(PARAMS)
                if group.GetBool(KEY, True):
                    group.SetBool(KEY, False)
                    self.off = doc.Name
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            if self.off == doc.Name:
                self._back()
        except Exception:
            pass

    def slotDeletedDocument(self, _doc):
        self._back()

    def _back(self):
        if self.off is not None:
            self.off = None
            App.ParamGet(PARAMS).RemBool(KEY)  # (True is what it is without)


_state = {"watch": None}


def install():
    if _state["watch"] is None:
        _state["watch"] = _Watch()
        App.addDocumentObserver(_state["watch"])
