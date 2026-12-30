# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the first step in a design just opened would have to read, read while nobody waits for it.

Most readers keep what they read of each object and read again only what a change reached (change_log.Kept). Right after
opening nothing is kept yet, so whatever a person did first paid for all of a big design. It is the same reading
whenever it is done: so it is done here, a moment at a time, once the design is open.

    ahead.add(job)   job(doc): a generator, asked for each design that is opened (or reverted) in a window. It reads
                     and changes nothing, each of its steps takes a millisecond or so, and what it reads is kept by
                     the reader itself, who does the rest when he is asked before the end.

It waits while a person does anything (the pointer or the view moves, a button is held, a dialog or a sketch is open)
and while the design is changed. In the headset it goes on only between pictures that come in time.

Queue and on_time are plain Python (Fission180Tests/unit/test_ahead.py)."""

import sys
import time

from . import change_log, doc_epoch, turns, warn

SLICE_S = 0.008  # so long at a time: a key or a click waits no longer than that ...
PAUSE_MS = 15  # ... and so long all else has in between
WAIT_MS = 300  # something else goes first that is over soon: ask again then
LOOK_MS = 1200  # a dialog is open, say, for as long as the person likes: asked now and then (the tests take a shorter
# timer for work that is about to be done, harness.HORIZON_MS, and would wait for it)
SHOWN = 65  # pictures a second: a headset that gets fewer has no time to spare


class Queue:
    """The jobs of the designs that were opened, one after the other."""

    def __init__(self):
        self._of = {}  # design -> [generator]

    def opened(self, name, jobs):
        self.closed(name)
        self._of[name] = list(jobs)

    def closed(self, name):
        for job in self._of.pop(name, ()):
            job.close()

    def first(self):
        """The name of the design whose turn it is, or None: nothing is left."""
        return next(iter(self._of), None)

    def work(self, name, seconds, clock=time.perf_counter):
        """Goes on with the jobs of design `name` for so long. A job that fails is not gone on with."""
        end, jobs = clock() + seconds, self._of.get(name, [])
        while jobs:
            try:
                next(jobs[0])
            except StopIteration:
                del jobs[:1]
            except Exception as exc:
                del jobs[:1]
                if not isinstance(exc, ReferenceError):  # (the design was closed, or what it read deleted)
                    warn("read ahead: %s" % exc)
            if clock() >= end:
                break
        if not jobs:
            self._of.pop(name, None)


def on_time(times):
    """Whether a headset's pictures come in time: often enough, and the last one no later than the others. `times`:
    when they were shown (seconds)."""
    if len(times) < 3:
        return False
    usual = (times[-1] - times[0]) / (len(times) - 1)
    return usual <= 1.0 / SHOWN and times[-1] - times[-2] <= 1.5 * usual


_JOBS = []
_queue = Queue()
_STATE = {"timer": None, "pointer": None}


def add(job):
    if job not in _JOBS:
        _JOBS.append(job)


def headset():
    """vr_view while the headset shows the design, else None."""
    view = sys.modules.get("%s.vr_view" % __package__)  # (loaded with the first look through one)
    return view if view is not None and view.running() else None


def in_the_way(doc):
    """True while a person does something in the design, or it is worked on."""
    import FreeCADGui as Gui

    from . import busy, pointer
    from .compat import QtCore

    shown = Gui.getDocument(doc.Name)
    return (
        pointer.buttons() != QtCore.Qt.NoButton
        or doc_epoch.moving()
        or bool(Gui.Control.activeDialog())
        or doc.Recomputing
        or (shown is not None and shown.getInEdit() is not None)
        or bool(busy.jobs())
    )


def _waits(doc):
    """How long something else goes first (ms), 0: nothing does."""
    from . import doc_opened
    from .compat import QtGui

    view = headset()
    if view is not None:
        rate = view.STATE.get("rate")
        if rate is None or not on_time(rate.times):
            return LOOK_MS
    else:
        before, _STATE["pointer"] = _STATE["pointer"], QtGui.QCursor.pos()
        if before != _STATE["pointer"]:
            return WAIT_MS
    if in_the_way(doc):
        return LOOK_MS
    return WAIT_MS if turns.waiting() or doc_epoch.opening() or doc_opened.at_work(doc) else 0


def _tick():
    import FreeCAD as App

    try:
        name = _queue.first()
        if name is None:
            return
        doc = App.listDocuments().get(name)
        wait = _waits(doc) if doc is not None else 0
        if doc is None:
            _queue.closed(name)
        elif not wait:
            _queue.work(name, min(SLICE_S, change_log.look_time()) if headset() is not None else SLICE_S)
        if _queue.first() is not None:
            _STATE["timer"].start(wait or PAUSE_MS)
    except Exception as exc:  # (whoever needs it reads it himself)
        warn("read ahead: %s" % exc)


def _seen(doc):
    """A design with a 3D view: one opened without (the source of an Insert) is copied from, and nobody works in it."""
    import FreeCADGui as Gui

    return bool(Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor"))


def opened(doc):
    import FreeCAD as App

    if not App.GuiUp:
        return
    try:
        if not _seen(doc):
            return
        from .compat import QtCore

        _queue.opened(doc.Name, [job(doc) for job in _JOBS])
        if _STATE["timer"] is None:
            _STATE["timer"] = QtCore.QTimer()
            _STATE["timer"].setSingleShot(True)
            _STATE["timer"].timeout.connect(_tick)
        _STATE["timer"].start(WAIT_MS)
    except Exception as exc:
        warn("read ahead: %s" % exc)


def closed(name):
    """Design `name` is closed: nothing more is read of it, and what a job was in the middle of is let go."""
    _queue.closed(name)


def install():
    from . import bodies, doc_opened, model_names, picks

    add(model_names.ahead)
    add(picks.ahead)
    add(bodies.boxes_ahead)
    doc_opened.on_opened(opened)
