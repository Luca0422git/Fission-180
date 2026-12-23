# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work to do once a design has finished opening (or was read again from its file: Revert).

FreeCAD 1.1.4 has no "file finished loading" signal for Python: App/DocumentObserverPython.cpp
calls no `slotFinishRestoreDocument`, so the observers that had one (undo_fast's ledger reset,
joints' history-marker cache, Neon Lights, the design change counter) never ran it. What does
happen: an opened design is made (slotCreatedDocument, still empty), filled from its file
(objects made with the document's Restoring flag on), then made the active design at the end
of App.openDocument (slotActivateDocument). FreeCAD runs Qt's events while it reads a file,
so a timer can fire in the middle of the reading: the work waits for Restoring to be off.
Revert (Std_Revert: App.ActiveDocument.restore()) reads the file into the same design: no
new design, no activation; its objects are made with Restoring on.

    doc_opened.on_opened(callback)   callback(doc) once a design is opened or reverted:
                                     at its activation, and once more a moment later (what
                                     FreeCAD's window side does after); after a Revert, a
                                     moment after the reading ends. Exceptions are logged.

Episode (when to call back) is plain Python, unit tested (test_doc_opened.py).
"""

_callbacks = []
_observer = {"app": None}


class Episode:
    """Which designs are being opened or read again, and when to call back. Pure Python."""

    def __init__(self):
        self.fresh = set()  # made, not yet activated: being opened
        self.reading = set()  # objects were made while it was reading its file

    def created(self, name):
        self.fresh.add(name)

    def deleted(self, name):
        self.fresh.discard(name)
        self.reading.discard(name)

    def object_made(self, name, restoring):
        """An object of design `name` was made; True when a call back must be scheduled
        (the first object a Revert reads)."""
        if not restoring or name in self.fresh or name in self.reading:
            return False
        self.reading.add(name)
        return True

    def activated(self, name, restoring):
        """Design `name` became the active one; True when it was just opened (call back
        now and a moment later)."""
        if name not in self.fresh or restoring:
            return False
        self.fresh.discard(name)
        self.reading.discard(name)
        return True

    def read(self, name, restoring):
        """A moment after a Revert began reading `name`: True when it is done (call back),
        False to look again later (still reading, or nothing to do)."""
        if name not in self.reading or restoring:
            return False
        self.reading.discard(name)
        return True


def _run(doc):
    for callback in list(_callbacks):
        try:
            callback(doc)
        except Exception as exc:
            from . import warn

            warn("after opening %s: %s" % (getattr(doc, "Label", "?"), exc))


def _run_untracked(doc):
    """_run on a design at the end of its opening: none of it is a step to undo. (It joined the undo step that was
    open: a source read in the background for Update Derive was given its root Origin, and closing that copy ended
    the step of the design in front: nothing could be undone, 2026-12-23.) A design just read has an empty undo list,
    so switching it off and on loses nothing; one that has undo steps already (a new design whose first activation comes
    when a hidden document is made beside it, without a window) keeps them."""
    try:
        undo = None if doc.UndoCount else doc.UndoMode
        if undo is not None:
            doc.UndoMode = 0
    except Exception:
        undo = None
    try:
        _run(doc)
    finally:
        if undo is not None and _doc(doc.Name) is not None:
            doc.UndoMode = undo


def _doc(name):
    try:
        import FreeCAD as App

        return App.listDocuments().get(name)
    except Exception:
        return None


def _restoring(doc):
    return bool(getattr(doc, "Restoring", False))


def _window():
    import FreeCAD as App

    return bool(App.GuiUp)


def _later(fn):
    """fn in a moment. Not without a window: no event loop runs what is queued there, and a call that
    still waited when the program ended crashed it, after all its work (2026-12-23)."""
    if not _window():
        return
    from .compat import QtCore

    QtCore.QTimer.singleShot(0, fn)


class _Watch:
    def __init__(self):
        self.episode = Episode()

    def slotCreatedDocument(self, doc):
        try:
            self.episode.created(doc.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.episode.deleted(doc.Name)
        except Exception:
            pass

    def slotCreatedObject(self, obj):
        try:
            doc = obj.Document
            if self.episode.object_made(doc.Name, _restoring(doc)):
                name = doc.Name
                _later(lambda: self._reverted(name))
        except Exception:
            pass

    def _reverted(self, name):
        try:
            doc = _doc(name)
            if doc is None:
                self.episode.deleted(name)
                return
            if self.episode.read(name, _restoring(doc)):
                _run(doc)
            elif name in self.episode.reading:
                _later(lambda: self._reverted(name))  # still reading the file
        except Exception as exc:
            from . import warn

            warn("after a revert: %s" % exc)

    def slotActivateDocument(self, doc):
        try:
            if not self.episode.activated(doc.Name, _restoring(doc)):
                return
            name = doc.Name
            _run_untracked(doc)

            def again():
                found = _doc(name)
                if found is not None and not _restoring(found):
                    _run(found)

            _later(again)
        except Exception as exc:
            from . import warn

            warn("after opening: %s" % exc)


def on_opened(callback):
    """callback(doc) after a design is opened or reverted (see the module text). Installs the
    watch the first time. Never raises."""
    try:
        if callback not in _callbacks:
            _callbacks.append(callback)
        if _observer["app"] is None:
            import FreeCAD as App

            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
    except Exception as exc:
        from . import warn

        warn("after opening: %s" % exc)
