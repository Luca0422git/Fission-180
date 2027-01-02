# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo of a sketch change after Finish Sketch leaves what is shown as it is.

While a sketch is open the design shows as it is at the sketch's place in the timeline
(sketch_ui.show_design_at): the bodies and steps made after it are hidden. As the sketch
closes FreeCAD shows them again, but inside the undo step it records then ("Sketch
recompute"). Ctrl+Z took that step back too, and with it the showing: the sketch's own
extrude, every later body and every linked copy went off the screen, their eyes shut
(edit the first sketch, Finish Sketch, Ctrl+Z: an empty view; the bug hunt of 2026-12-21).
In Fusion Undo there only takes back the change.

So: whatever eye FreeCAD's Undo or Redo of that step turned is put back to how it was just
before it. Nothing else is touched, and no undo step is made. Never lets an exception out.
"""

import FreeCAD as App

from . import warn
from .compat import QtCore

STEP = "Sketch recompute"  # no-tr (sketch_mode.RECOMPUTE_STEP: FreeCAD's name for it)


class _Observer:
    def __init__(self):
        self.eyes = {}  # {design: {object: shown}} as last turned outside an Undo or Redo
        self.turned = {}  # {design: names of the objects the running Undo or Redo turned}

    slotChangedObjectProperties = ("Visibility",)

    def slotChangedObject(self, obj, prop):
        if prop != "Visibility":
            return
        try:
            doc = obj.Document
            if doc.Transacting:
                self.turned.setdefault(doc.Name, set()).add(obj.Name)
            else:
                self.eyes.setdefault(doc.Name, {})[obj.Name] = bool(obj.Visibility)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        self._done(doc, lambda: doc.RedoNames)

    def slotRedoDocument(self, doc):
        self._done(doc, lambda: doc.UndoNames)

    def slotAbortTransaction(self, doc):
        self._done(doc, list)

    def _done(self, doc, steps):
        """The step just undone (redone) is the first of the redo (undo) list."""
        try:
            turned = self.turned.pop(doc.Name, set())
            if not turned:
                return
            eyes = self.eyes.setdefault(doc.Name, {})
            names = steps()
            if names and names[0] == STEP:
                back = {name: eyes[name] for name in turned if name in eyes}
                name = doc.Name
                QtCore.QTimer.singleShot(0, lambda: _put_back(name, back))
                return
            for name in turned:
                obj = doc.getObject(name)
                if obj is not None:
                    eyes[name] = bool(obj.Visibility)
        except Exception as exc:
            warn("sketch undo: what is shown: %s" % exc)

    def slotDeletedDocument(self, doc):
        self.eyes.pop(doc.Name, None)
        self.turned.pop(doc.Name, None)


def _put_back(doc_name, eyes):
    try:
        if doc_name not in App.listDocuments():
            return
        doc = App.getDocument(doc_name)
        for wanted in (False, True):  # (the hidden ones first: a body shows one step)
            for name, shown in eyes.items():
                obj = doc.getObject(name)
                view = obj.ViewObject if obj is not None and shown is wanted else None
                if view is not None and bool(view.Visibility) != shown:
                    view.Visibility = shown
    except Exception as exc:
        warn("sketch undo: what is shown: %s" % exc)


_state = {"observer": None}


def enable():
    if _state["observer"] is None:
        _state["observer"] = _Observer()
        App.addDocumentObserver(_state["observer"])


def disable():
    observer, _state["observer"] = _state["observer"], None
    if observer is not None:
        try:
            App.removeDocumentObserver(observer)
        except Exception:
            pass
