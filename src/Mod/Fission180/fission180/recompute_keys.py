# SPDX-License-Identifier: LGPL-2.1-or-later
"""Clicks and keys during a recompute while a sketch or a dialog is open wait for its end.

FreeCAD looks at the mouse and the keyboard between the steps of a long recompute and throws away
what it finds (Gui/ProgressBar.cpp). preview.keys_wait() keeps the dialogs' previews and Finish
Sketch from doing that; this does the same for every other recompute (a step made by a tool, a
formula, a follower) while the person is in the middle of something: FreeCAD's own setting
CanAbortRecompute is off for its length, so nothing is read before the end. With nothing open a
long rebuild keeps its progress bar and Esc; with a mouse button down nothing changes
(drag_guard.py).

A recompute can only be stopped while FreeCAD reads the keyboard, so one that waits for its end
cannot be: a design where one of the last RECENT recomputes took LONG_S or more keeps FreeCAD's way
(progress bar, Esc and its question), with a dialog open too. Fission 180's own progress windows
read their Esc and Cancel themselves (progress_window.py), whatever is set here."""

import collections
import time

import FreeCAD as App

from . import in_pieces

PARAMS = "User parameter:BaseApp/Preferences/Document"  # no-tr
KEY = "CanAbortRecompute"
LONG_S = [5.0]  # (a list: the tests set it)
RECENT = 5  # recomputes looked back on: small ones come between the long previews
_took = {}  # design's name -> how long its last recomputes took, seconds


def is_long(doc):
    """This design's recomputes take so long that a person must be able to stop them."""
    return doc is not None and max(_took.get(doc.Name, ()), default=0.0) >= LONG_S[0]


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
        self.began = {}  # design's name -> when its recompute began
        self.pieces = {}  # design's name -> how long the pieces of its recompute took until now (in_pieces.py)

    def slotBeforeRecomputeDocument(self, doc):
        try:
            self._back()
            self.began[doc.Name] = time.monotonic()
            if _busy_person() and not is_long(doc):
                group = App.ParamGet(PARAMS)
                if group.GetBool(KEY, True):
                    group.SetBool(KEY, False)
                    self.off = doc.Name
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            began = self.began.pop(doc.Name, None)
            if began is not None:
                took = time.monotonic() - began + self.pieces.pop(doc.Name, 0.0)
                if in_pieces.unfinished(doc):
                    self.pieces[doc.Name] = took
                else:
                    _took.setdefault(doc.Name, collections.deque(maxlen=RECENT)).append(took)
            if self.off == doc.Name:
                self._back()
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.began.pop(doc.Name, None)
            self.pieces.pop(doc.Name, None)
            _took.pop(doc.Name, None)
        except Exception:
            pass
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
