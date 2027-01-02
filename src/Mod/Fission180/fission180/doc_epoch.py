# SPDX-License-Identifier: LGPL-2.1-or-later
"""A counter that moves whenever something a panel shows may have changed, so the panels'
polling timers can skip their work while nothing happens.

The timeline (every 400 ms) and the browser (every 500 ms) read the whole design on each
tick to see whether it changed: on a design of 120 steps that was 30 ms and 55 ms a tick,
a quarter of the processor while the person only looks at the part, and a hitch in the
middle of an orbit every half second (Fission 180 speed with big designs, 2026-10-21; Fusion
does not stutter there). Now a tick first compares key(): this counter (moved by FreeCAD's
document signals: an object made, changed, deleted or recomputed, undo / redo, a document
opened, renamed, closed or switched to, an edit started or ended)
and the active document, body and component (FreeCAD signals no change of those). The
whole design is read only when the key changed, and at least every SAFETY seconds in case
something changed without a signal (a flag FreeCAD sets without telling anyone). An
explicit refresh() (after a command, from a test) still always reads the design.

A read that finds nothing new is wasted, and on a big design each one is a hitch (a person's
assembly of many components: 0.3 to 0.7 s for each of the two panels, every 5 seconds while it was
only turned round, 2026-12-28). So the safety read waits longer where a read costs more
(COST_PAUSE), and never comes in the middle of a drag.

The pure part (Gate: the decision) has no FreeCAD in it and is unit tested
(test_doc_epoch.py); install() and key() need FreeCAD.
"""

import contextlib
import sys
import time
import weakref

from . import change_log, turns

SAFETY = 5.0  # seconds: the longest a poll trusts an unchanged key
COST_PAUSE = 100.0  # ... or so many times what the last read cost, if that is longer (1 %)
LOOK_PAUSE = 1000.0  # ... for a poll that looks at a few things all the time (change_log.Kept.look)
LONGEST = 60.0  # ... but never longer than this
HELD_MS = 250  # what is put off looks again then (held)
CALM = 0.35  # seconds without a recompute after which a dialog's preview stands still
PREVIEWS = 2.0  # ... but the longest a panel waits for that

_count = [0]
_eyes = [0]  # how many of them were only something shown or hidden
_moved = [None]  # when a component last moved (monotonic)
_movers = weakref.WeakSet()  # what moves components now, frame by frame (in_motion)
_half_read = [False]  # asked for the count while a file was read (value)
_undos = [0]  # how many of them were an Undo or a Redo
_computed = [None]  # when a document was last recomputed (monotonic)
_observers = {"app": None, "gui": None}


def bump(*_args):
    """Something changed (any FreeCAD signal routed here)."""
    _count[0] += 1


# _GroupTouched: FreeCAD's mark on a component when one of its parts is shown or hidden (a part
# put in or taken out changes Group too)
_EYES = ("Visibility", "_GroupTouched")

# what never makes a step be computed again: its eye, its name, its look
_NO_WORK = _EYES + ("Label", "Fission180Appearance")
_named = [None]  # the names of the objects changed since name_changes() (None: nobody asked)


def name_changes():
    """From now on the changed objects are noted by name: changed_names()."""
    _named[0] = set()


def changed_names():
    """The names of the objects (of any design) in which something that a step is computed from may have
    changed since name_changes(); None: not known."""
    return _named[0] if installed() else None


def _changed_object(obj=None, prop=None):
    if prop in _KEPT:
        return
    _count[0] += 1
    if prop in _EYES:
        _eyes[0] += 1
    elif prop == "Placement" and getattr(obj, "TypeId", "") == "App::Part":
        _moved[0] = time.monotonic()
    change_log.changed(obj, prop)
    if _named[0] is not None and prop not in _NO_WORK:
        try:
            _named[0].add(obj.Name)
        except Exception:
            _named[0] = None  # (then nobody relies on it)


# FreeCAD keeps the shape it put together for a component (reading a component's Shape does it) in a
# hidden property that it adds then: a look at the design, no change of it. (The pointer moving along
# the timeline of many components had both panels read the whole design at every icon.)
_KEPT = ("_Part_ShapeCache",)


def _property(obj=None, prop=None):
    if prop not in _KEPT:
        _count[0] += 1
        change_log.changed(obj, prop)


def _telling(told):
    """A slot that counts and passes what happened on to the log of changes."""

    def slot(obj=None, *_args):
        _count[0] += 1
        told(obj)

    return slot


def _document(doc=None, prop=None):
    _count[0] += 1
    change_log.document_changed(doc, prop)


def _new_or_closed(doc=None, *_args):
    _count[0] += 1
    change_log.closed(doc)


def _closed(doc=None, *_args):
    _new_or_closed(doc)
    from . import ahead, let_go

    turns.closed(getattr(doc, "Name", None))
    ahead.closed(getattr(doc, "Name", None))
    let_go.closed(doc)


def _undone(*_args):
    _count[0] += 1
    _undos[0] += 1


def _recomputed(doc=None, *_args):
    _count[0] += 1
    _computed[0] = time.monotonic()
    change_log.recomputed_design(doc)


def _opened(doc=None, *_args):
    _count[0] += 1
    change_log.everything(doc)


def value():
    """While a file is read this moves with each question: the watch is not told of each value then (_watcher). It
    moves once more at the first question after that, so nothing made from a design that was half read stays."""
    now = _being_read()
    if now or _half_read[0]:
        _half_read[0] = now
        _count[0] += 1
    return _count[0]


def undos():
    """How often something was undone or redone: a panel that does not follow every change (its
    reading takes too long) still follows these, which are one click each."""
    return _undos[0]


class Gate:
    """Should a poll read the design? ready(key) is True when the key differs from the one
    of the last read, or the last read is older than `safety` seconds (longer where a read costs
    much, and not while a mouse button is held); done(key, cost) records a read and the seconds it
    took. Pure Python (the clock and the buttons can be given, for the tests)."""

    def __init__(self, safety=SAFETY, clock=time.monotonic, held=None, pause=COST_PAUSE):
        self.safety = safety
        self.pause = pause
        self.clock = clock
        self.held = held if held is not None else button_held
        self.key = None
        self.at = None
        self.cost = 0.0
        self.since = None  # when it first waited for a preview (calm)

    def calm(self, running=None):
        """False while a dialog computes its preview again and again (`running`; a value typed, an arrow dragged): the
        poll reads the design once, when it stands still, or after PREVIEWS seconds. What it shows is the same."""
        if not (previewing() if running is None else running):
            self.since = None
            return True
        now = self.clock()
        if self.since is None:
            self.since = now
        if now - self.since < PREVIEWS:
            return False
        self.since = None
        return True

    def ready(self, key):
        if self.at is None or key != self.key:
            return True
        wait = max(self.safety, min(LONGEST, self.pause * self.cost))
        return self.clock() - self.at >= wait and not self.held()

    def done(self, key, cost=0.0):
        self.key = key
        self.at = self.clock()
        self.cost = cost

    def forget(self):
        self.key = self.at = None


def button_held():
    """A mouse button is down (an orbit, a drag): no read that nothing asked for."""
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return False
        from . import pointer

        return bool(pointer.buttons())
    except Exception:
        return False


# -- FreeCAD ----------------------------------------------------------------------------------
_APP_SLOTS = (
    "slotCreatedDocument",
    "slotDeletedDocument",
    "slotRelabelDocument",
    "slotActivateDocument",
    "slotRecomputedDocument",
    "slotUndoDocument",
    "slotRedoDocument",
    "slotCommitTransaction",
    "slotAbortTransaction",
    "slotChangedDocument",
    "slotCreatedObject",
    "slotDeletedObject",
    "slotChangedObject",
    "slotRecomputedObject",
    "slotAppendDynamicProperty",
    "slotRemoveDynamicProperty",
    "slotFinishSaveDocument",
)  # (no slotFinishRestoreDocument: FreeCAD has no such Python slot; doc_opened instead)
_OBJECT_SLOTS = {
    "slotCreatedObject": change_log.created,
    "slotDeletedObject": change_log.deleted,
    "slotRecomputedObject": change_log.recomputed,
}
# No slotCreatedObject / slotChangedObject here: FreeCAD calls them with the view provider
# while it is still being built, and asking for its Python object then fixes that object's
# type for good as a plain one (PartDesign's makeTemporaryVisible was gone: "Fillet could not
# start picking"). FreeCAD's own Visibility follows the view's, and the App watch sees it.
_GUI_SLOTS = (
    "slotCreatedDocument",
    "slotDeletedDocument",
    "slotRelabelDocument",
    "slotRenameDocument",
    "slotActivateDocument",
    "slotDeletedObject",
    "slotInEdit",
    "slotResetEdit",
)


def _watcher(slots):
    calls = {name: staticmethod(bump) for name in slots}
    if "slotChangedObject" in calls:  # (the App's watch; the views' passes view providers on)
        calls["slotChangedObject"] = staticmethod(_changed_object)
        for name, told in _OBJECT_SLOTS.items():
            calls[name] = staticmethod(_telling(told))
        for name in ("slotAppendDynamicProperty", "slotRemoveDynamicProperty"):
            calls[name] = staticmethod(_property)
        calls["slotChangedDocument"] = staticmethod(_document)
        calls["slotRecomputedDocument"] = staticmethod(_recomputed)
        calls["slotCreatedDocument"] = staticmethod(_new_or_closed)
        calls["slotDeletedDocument"] = staticmethod(_closed)
        # (core patch 88: FreeCAD does not call it for each value read from a file, which was a second of the opening
        # of a big design; it is told of each object, and at the end that a design was opened)
        calls["quietWhileRestoring"] = True
    for name in ("slotUndoDocument", "slotRedoDocument"):
        if name in calls:
            calls[name] = staticmethod(_undone)
    cls = type("Fission180EpochWatch", (), calls)
    return cls()


def install():
    """Watch FreeCAD's documents (once). Never raises."""
    try:
        import FreeCAD as App

        if _observers["app"] is None:
            _observers["app"] = _watcher(_APP_SLOTS)
            App.addDocumentObserver(_observers["app"])
            if App.GuiUp:
                from . import doc_opened

                doc_opened.on_opened(_opened)
    except Exception as exc:
        _info("design change watch: %s" % exc)  # no-tr
    try:
        import FreeCAD as App

        if _observers["gui"] is None and App.GuiUp:
            import FreeCADGui as Gui

            _observers["gui"] = _watcher(_GUI_SLOTS)
            Gui.addDocumentObserver(_observers["gui"])
    except Exception as exc:
        _info("design change watch (views): %s" % exc)  # no-tr


_READ = [None, None]  # the last object asked for while a file was read, and its design


def _being_read():
    # (an `import` in a function costs 5 us with Qt loaded: twenty times the question)
    asked = getattr(sys.modules.get("FreeCAD"), "isRestoring", None)
    return asked is not None and bool(asked())


def reading(obj):
    """True while the design of `obj` is read from its file (or copies are read into it): what an observer that is
    told of every property of every object asks first. Asking each of them for its design took a second of the
    opening of a big one (2026-12-30). Whether that is still being read is asked each time: FreeCAD goes on opening
    after it, with the work of ours that waits for it, and the last object it had read was taken for one still read."""
    if not _being_read():
        _READ[:] = None, None
        return False
    if obj is not _READ[0]:
        _READ[:] = obj, obj.Document
    return bool(_READ[1].Restoring)


_HELD = [0]
_OPENED = []  # what waits for the end of an opening (held)
_READY = [False]  # whether it is done now, though FreeCAD is not at the end of the opening yet (opened)


@contextlib.contextmanager
def hold():
    """In this block many things are made and the window is kept alive in between (a progress bar): the panels and
    what is drawn beside the bodies look at the design once it is done. (A 3D circuit board of 350 parts: each part was
    followed by a look at all of them, 90 s instead of 9.)"""
    _HELD[0] += 1
    try:
        yield
    finally:
        _HELD[0] -= 1


def held(again):
    """True inside hold() and while a file is opened: `again` is called once that is over instead. (FreeCAD handles
    events all through an opening: the lines of a big design were gone through again and again on the way.)"""
    from .compat import QtCore

    if _HELD[0]:
        QtCore.QTimer.singleShot(HELD_MS, again)
        return True
    if _READY[0] or not opening():
        return False
    if not _OPENED:
        QtCore.QTimer.singleShot(HELD_MS, opened)
    if again not in _OPENED:
        _OPENED.append(again)
    return True


def opened(ready=False):
    """A file was opened: what held() put off is done now. doc_opened calls it when the design becomes the active one
    (`ready`: its file is read, and FreeCAD shows it before anything else has its turn: the lines of its seams would
    be in that picture), and once more a moment later; the timer is for a design nobody sees, which is never
    activated."""
    if not ready and opening():
        if _OPENED:
            from .compat import QtCore

            QtCore.QTimer.singleShot(HELD_MS, opened)
        return
    waits, _OPENED[:], _READY[0] = list(_OPENED), [], True
    try:
        for again in waits:
            try:
                again()
            except Exception as exc:
                _info("after opening: %s" % exc)  # no-tr
    finally:
        _READY[0] = False


STILL_AFTER = 0.5  # seconds without a move after which the components stand still again


def in_motion(mover, on):
    """`mover` (a drag, an animation) moves components from now on, or no more. (Kept weakly: one
    that is lost on the way holds nothing up.)"""
    if on:
        _movers.add(mover)
    else:
        _movers.discard(mover)


def playing():
    """True while something moves components frame by frame, also between two frames."""
    return len(_movers) > 0


def moving():
    """True while components move (a drag held still, too). Nothing the browser or the timeline
    shows depends on where a component stands, but each move counted as a change: in a design of
    2500 objects they read it again and again under a drag, half a second each time (2026-12-28).
    They look once it stands."""
    return playing() or (_moved[0] is not None and time.monotonic() - _moved[0] < STILL_AFTER)


def previewing():
    """True while a dialog is open and the design was recomputed a moment ago."""
    try:
        import FreeCADGui as Gui

        return _computed[0] is not None and time.monotonic() - _computed[0] < CALM and bool(Gui.Control.activeDialog())
    except Exception:
        return False


def opening():
    """True until FreeCAD has opened a file for good. A design's own Restoring goes off earlier: FreeCAD handles
    events once more before it makes the design the active one, and a step computed there is not computed as ever
    (FreeCAD and the joints take no change for one while a file is opened; 2026-12-29)."""
    try:
        import FreeCAD as App

        return bool(App.isRestoring())
    except Exception:
        return False


def busy():
    """True while components move, a document recomputes or is being opened. FreeCAD keeps the window alive
    during a long recompute (and while reading a file) by running Qt's events from inside
    it, so the panels' polls came in the middle of one and read a half-built design every
    tick (33 browser and 35 timeline reads, 4 s of a 20 s edit of a 120-step design; 30 reads
    while opening it); they wait for the end instead."""
    if _HELD[0] or moving() or opening():
        return True
    try:
        import FreeCAD as App

        for doc in App.listDocuments().values():
            if getattr(doc, "Recomputing", False) or getattr(doc, "Restoring", False):
                return True
        return False
    except Exception:
        return False


def installed():
    return _observers["app"] is not None


def key(eyes=True):
    """What a panel's poll compares (eyes False: one that does not show what is hidden, the
    timeline: hiding a part made it read an assembly of 2000 again, 0.2 s): the counter, the
    active document, its active body and component slot and the object in edit. None when the watch is not installed (then every
    poll reads the design, as before)."""
    if not installed():
        return None
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        doc = App.ActiveDocument
        gdoc = Gui.ActiveDocument
        body = part = edit = view = None
        if gdoc is not None:
            view = gdoc.ActiveView
            try:
                body = view.getActiveObject("pdbody")
                part = view.getActiveObject("part")
            except Exception:
                pass
            try:
                edit = gdoc.getInEdit()
            except Exception:
                pass
        return (
            value() if eyes else value() - _eyes[0],
            doc.Name if doc is not None else None,
            gdoc.Document.Name if gdoc is not None else None,
            type(view).__name__ if view is not None else None,
            _name(body),
            _name(part),
            _name(getattr(edit, "Object", None)),
        )
    except Exception:
        return None


def _name(obj):
    try:
        return (obj.Document.Name, obj.Name) if obj is not None else None
    except Exception:
        return None


def _info(text):
    try:
        from . import _remember

        _remember("info", text)
    except Exception:
        pass
