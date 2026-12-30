# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work to do once a design has finished opening (or was read again from its file: Revert).

FreeCAD 1.1.4 has no "file finished loading" signal for Python: App/DocumentObserverPython.cpp
calls no `slotFinishRestoreDocument`, so the observers that had one (undo_fast's ledger reset,
joints' history-marker cache, Neon Lights, the design change counter) never ran it. What does
happen: an opened design is made (slotCreatedDocument, still empty), filled from its file
(objects made with the document's Restoring flag on), then made the active design at the end
of App.openDocument (slotActivateDocument). FreeCAD runs Qt's events while it reads a file,
so a timer can fire in the middle of the reading: the work waits for Restoring to be off, and for
the end of App.openDocument (doc_epoch.opening).
Revert (Std_Revert: App.ActiveDocument.restore()) reads the file into the same design: no
new design, no activation; its objects are made with Restoring on.
Copies too are made with Restoring on (doc.copyObject writes them out and reads them in): Importing is on as
well then, and off while a file is read. (Every paste was taken for a Revert until 2026-12-29: undo_fast's
ledger was gone, and each Ctrl+Z after it built the whole design again.)

    doc_opened.on_opened(callback)   callback(doc) once a design is opened or reverted:
                                     at its activation, and once more a moment later (what
                                     FreeCAD's window side does after); after a Revert, or
                                     when it was active before its file was read (no other
                                     design was open), once, a moment after the reading ends.
                                     Exceptions are logged.
    doc_opened.on_copied(callback)   callback(doc, objs) a moment after copies of objects were made in it (a
                                     paste, an insert): what a design just opened needs, for the copies alone.
    doc_opened.on_shown(callback)    callback(doc) once after an opening or a Revert, when the design is on the
                                     screen, in a turn of its own (turns.py): for what takes a while and is not
                                     seen. Only with a window.
    doc_opened.at_work(doc)          is some of that still to come?

Episode (when to call back) is plain Python, unit tested (test_doc_opened.py).
"""

from . import doc_epoch, let_go, turns

_callbacks = []
_copied = []  # (of on_copied)
_shown = []  # (of on_shown)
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


def _run(doc, copies=None):
    """What was asked for after an opening; copies: after these objects were copied into `doc`."""
    given = (doc,) if copies is None else (doc, copies)
    for callback in list(_callbacks if copies is None else _copied):
        try:
            callback(*given)
        except Exception as exc:
            from . import warn

            warn("after opening %s: %s" % (getattr(doc, "Label", "?"), exc))


MANY = 100  # objects


def _waiting(doc):
    """{name: object} still to be computed. Not a drawing's own objects: its page, title block and dimensions are
    computed with the sheet when that is opened. (Computed before its views had their lines, they marked a design as
    changed that had only been opened, 2026-12-29.)"""
    return {
        o.Name: o
        for o in doc.Objects
        if "Touched" in o.State and not o.TypeId.startswith("TechDraw::")
    }


def _compute_what_waits(doc):
    """What still waited to be computed when the design was saved is computed as the last of its opening, not in the
    first thing done in it: each dialog that was cancelled computed it, put it back and computed it again
    (3 s for a click on Cancel). Left as it is where that is much of the design (one of an older FreeCAD).
    """
    waiting = _waiting(doc)
    if not waiting or doc.RecomputesFrozen or doc.HasPendingTransaction:
        return
    for obj in list(waiting.values()):
        waiting.update((user.Name, user) for user in obj.InListRecursive)
        if len(waiting) > MANY:
            return
    import FreeCADGui as Gui

    from . import failed_steps, timeline_ops

    if Gui.Control.activeDialog():
        return
    gui_doc = Gui.getDocument(doc.Name)
    modified = gui_doc.Modified
    for _round in range(3):  # (what stands beside a step that fails again waits for the next)
        timeline_ops.recompute(doc)
        timeline_ops.settle(doc)
        left = set(_waiting(doc))
        if not left or left == set(waiting):
            break
        waiting = left
    if not modified:
        gui_doc.Modified = False  # (nothing in it was changed)
        failed_steps.remember(doc)


def _picture(doc):
    """The design on the screen now, before what takes a while (in the headset it is drawn by the headset's own
    pictures, which come between two turns)."""
    try:
        import FreeCADGui as Gui

        from . import ahead

        if ahead.headset() is None:
            Gui.getDocument(doc.Name).ActiveView.graphicsView().viewport().repaint()
    except Exception:
        pass  # (no 3D view in front: there is nothing to show)


def _run_untracked(doc, work=_run):
    """`work` on a design at the end of its opening: none of it is a step to undo. (It joined the undo step that was
    open: a source read in the background for Update Derive was given its root Origin, and closing that copy ended
    the step of the design in front: nothing could be undone, 2026-12-23.) Switching Undo off empties the list, so
    only where it is empty: a NEW design is activated for the first time when one comes back to it from another
    one, with all its steps in the list."""
    undo = None
    try:
        if not (doc.UndoNames or doc.RedoNames or doc.HasPendingTransaction):
            undo = doc.UndoMode
            doc.UndoMode = 0
    except Exception:
        undo = None
    try:
        work(doc)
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


def copying(doc):
    """True while FreeCAD makes copies of objects in `doc`: it reads them as it reads a file, and says so (Restoring),
    but the design itself is not read again."""
    return _restoring(doc) and bool(getattr(doc, "Importing", False))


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
        self.waits = set()  # designs with a call back still to come (at_work)
        self.copies = {}  # design -> [names of the copies made in it] (on_copied)
        self.shows = set()  # designs with work left that comes after their first picture (_show)

    def _soon(self, name, fn):
        if _window():
            self.waits.add(name)
        _later(fn)

    def slotCreatedDocument(self, doc):
        try:
            self.episode.created(doc.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.episode.deleted(doc.Name)
            self.waits.discard(doc.Name)
            self.shows.discard(doc.Name)
            self.copies.pop(doc.Name, None)
        except Exception:
            pass

    def slotCreatedObject(self, obj):
        try:
            doc = obj.Document
            if copying(doc):
                name = doc.Name
                if name in self.copies:
                    self.copies[name].append(obj.Name)
                elif name not in self.episode.fresh:  # (one still being opened is looked at as a whole)
                    self.copies[name] = [obj.Name]
                    self._soon(name, lambda: self._copies_made(name))
            elif self.episode.object_made(doc.Name, _restoring(doc)):
                name = doc.Name
                self._soon(name, lambda: self._reverted(name))
        except Exception:
            pass

    def _reverted(self, name):
        try:
            doc = _doc(name)
            if doc is None:
                self.episode.deleted(name)
                return
            if self.episode.read(name, _restoring(doc) or doc_epoch.opening()):
                doc_epoch.opened()
                let_go.closed(doc)  # (the shapes it had before)
                _run(doc)
                self._show(name)
            elif name in self.episode.reading:
                _later(lambda: self._reverted(name))  # still reading the file
        except Exception as exc:
            from . import warn

            warn("after a revert: %s" % exc)
        finally:
            self._done(name)

    def _done(self, name):
        """What was to be done for this design is, unless some more of it is still to come."""
        if name not in self.episode.reading and name not in self.copies and name not in self.shows:
            self.waits.discard(name)

    def _show(self, name):
        """The design as it was opened on the screen, then what may come after that, each in a turn of its own."""
        work = [_compute_what_waits] + list(_shown)
        self.shows.add(name)

        def last():
            self.shows.discard(name)
            self._done(name)

        _picture(_doc(name))
        # (the keys: a Revert before all of it is done starts it again)
        for one in work:
            turns.soon(lambda one=one: _run_untracked(_doc(name), one), key=("opened", name, one), doc=name)
        turns.soon(last, key=("opened", name, "last"), doc=name)

    def _copies_made(self, name):
        try:
            doc = _doc(name)
            if doc is not None and (_restoring(doc) or getattr(doc, "Recomputing", False) or doc_epoch.opening()):
                _later(lambda: self._copies_made(name))  # (events handled in the middle of the paste)
                return
            made = self.copies.pop(name, ())
            if doc is not None:
                here = [obj for obj in map(doc.getObject, made) if obj is not None]
                _run(doc, here)
                if any("Touched" in obj.State for obj in here):
                    _compute_what_waits(doc)
        except Exception as exc:
            from . import warn

            warn("after a copy: %s" % exc)
        finally:
            self._done(name)

    def slotActivateDocument(self, doc):
        try:
            name, restoring = doc.Name, _restoring(doc)
            fresh = self.episode.activated(name, restoring)
            if not restoring and (fresh or name in self.episode.reading):
                # (with a window FreeCAD makes a design the active one before its file is read, and again after)
                doc_epoch.opened(ready=True)
            if not fresh:
                return
            _run_untracked(doc)

            def again():
                found = _doc(name)
                # (activated before its file was read, and read since: _reverted calls back)
                if name in self.episode.reading:
                    return
                if found is not None and doc_epoch.opening():
                    _later(again)  # (another file of the same Open is read, or a design this one takes from)
                    return
                try:
                    if found is not None and not _restoring(found):
                        doc_epoch.opened()
                        _run(found)
                        self._show(name)
                finally:
                    self._done(name)

            self._soon(name, again)
        except Exception as exc:
            from . import warn

            warn("after opening: %s" % exc)


def at_work(doc):
    """True while some of the work after the opening of `doc` is still to come."""
    watch = _observer["app"]
    return watch is not None and doc.Name in watch.waits


def to_come(doc):
    """True when `doc` is being opened and on_shown's callbacks are still to come (never without a window)."""
    watch = _observer["app"]
    return watch is not None and _window() and (doc.Name in watch.episode.fresh or doc.Name in watch.waits)


def on_opened(callback):
    """callback(doc) after a design is opened or reverted (see the module text). Installs the
    watch the first time. Never raises."""
    _add(_callbacks, callback)


def on_copied(callback):
    """callback(doc, objs) after copies of objects were made in a design. Never raises."""
    _add(_copied, callback)


def on_shown(callback):
    """callback(doc) after the first picture of a design just opened (see the module text). Never raises."""
    _add(_shown, callback)


def _add(callbacks, callback):
    try:
        if callback not in callbacks:
            callbacks.append(callback)
        if _observer["app"] is None:
            import FreeCAD as App

            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
    except Exception as exc:
        from . import warn

        warn("after opening: %s" % exc)
