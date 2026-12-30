# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps after a change, computed while the window lives and the person can stop it (in_pieces.py for a person).

    whole = in_pieces_ui.recompute(doc, "Finishing the sketch")
    in_pieces_ui.operate(doc, "Computing all steps", lambda: timeline_ops.recompute(doc))

The first stands where doc.recompute() does, inside the caller's one undo step, which stays open over all pieces. True:
the design is computed. False: the person pressed Stop or Esc: the change stays, and what was not built waits, marked as
changed (in_pieces.stopped). The caller must not have it computed by the way then. What waits is told here. Ctrl+Z stops
it as well, and does its usual work once the caller is done: it takes back the change.

It can end only between two pieces, but the window is looked at after a step in the middle of one too, and in the middle
of a long step where the step says that it may (piecewise.py). Only one long call of the kernel keeps it waiting.

Nothing else may work on the design meanwhile, which is half old and half new: the small window (after SHOW_MS)
keeps clicks and keys back, and every timer waits, up to the end of the last recompute (an analysis in it shows a window
of its own and lets events through): the recovery copy, what follows a change (turns.py), the polls, an
AI's next call. Also what is asked for "at once" by QTimer.singleShot(0, ...) meanwhile (ai/alive.py makes a timer of
it). A question that a step asks, or a loop it opens, has its timers. FreeCAD's own progress bar, which throws away the
keys it finds and asks a question on Esc, rests; what is typed works afterwards (typed_ahead.py). The 3D view keeps its
picture until the design is whole.

With few steps, without a window, in the headset or inside another run it is doc.recompute(); an AI's call has safe
points of its own (ai/compute.py)."""

import contextlib
import functools
import time
import types

import FreeCAD as App

from . import in_pieces, log, piecewise, warn

SHOW_MS = 700
LOOK = 0.4  # of what a piece should take: the window is looked at so often in the middle of one
ON_SAFE_POINT = None  # tests: function(window, done, total) at every safe point
_watch = []


def recompute(doc, words, first=None, stopped=None):
    """`first`: a generator, work of the caller's own that the steps then find done (extrude_bodies.work_ahead.pieces);
    it runs before them, each of its stops is a point like those between two pieces, and few steps are enough for the
    window. It is left out where all is computed in one go: the steps do that work then. `stopped`: called with True
    (Ctrl+Z) or False (Stop) in place of what is told or undone here, when the caller is through."""
    from .ai import progress

    if progress.working():
        from .ai import compute

        compute.recompute(doc)
        return True
    names = in_pieces.many(doc, None if first is None else 1) if _can(doc) else ()
    if not names:
        doc.recompute()
        return True
    from . import picks

    undo = []
    with in_pieces.run(), picks.one_recompute(doc), _without_its_bar(), _held() as hold:
        whole = _with_window(doc, names, words, lambda: undo.append(True), first, hold)
        if whole:
            doc.recompute()
        else:
            in_pieces.stop(doc)
    if not whole:
        _after_stop(doc, bool(undo), stopped)
    return whole


# -- work that computes the design by timeline_ops.recompute -----------------------------------------
_OPERATION = []  # the one running


def operate(doc, words, work, stopped=None):
    """What work() returns: a person's operation, in which ai.compute.recompute(doc) computes the design (as
    timeline_ops.recompute does), once or several times. Where many steps wait, they are computed in pieces, with one
    window for all of the operation; with few there is no window. Stop leaves the rest waiting, as in recompute(), and
    `stopped` is called then in place of what is told here."""
    if _OPERATION or not _can(doc):
        return work()
    this = _Operation(doc, words)
    _OPERATION.append(this)
    try:
        with this.held:
            return work()
    finally:
        _OPERATION.remove(this)
        if this.over:
            _after_stop(doc, False, stopped and (lambda _undo: stopped()))


def compute(doc):
    """doc.recompute(), in pieces in a person's operation (ai.compute.recompute, outside an AI's call)."""
    if _OPERATION and _OPERATION[-1].doc.Name == doc.Name:
        _OPERATION[-1].compute()
    else:
        doc.recompute()


class _Operation:
    def __init__(self, doc, words):
        self.doc, self.words = doc, words
        self.job, self.over = None, False
        self.held = contextlib.ExitStack()

    def compute(self):
        """One recompute of the operation."""
        doc = self.doc
        if self.over:  # (stopped: the rest waits)
            return
        names = in_pieces.many(doc)
        if not names:
            doc.recompute()
            return
        from . import picks

        if self.job is None:
            self.held.enter_context(in_pieces.run())
            self.held.enter_context(_without_its_bar())
            hold = self.held.enter_context(_held())
            self.job = self.held.enter_context(_window(self.words, None, hold))
        with picks.one_recompute(doc):
            if self.job.ahead(doc, names):
                doc.recompute()
            else:
                self.over = True
                in_pieces.stop(doc)


def _say(text):
    from . import commands

    commands.tell(text)


def _can(doc):
    if in_pieces.going() or not App.GuiUp or doc.Recomputing or doc.RecomputesFrozen:
        return False
    from . import vr_view

    return not vr_view.running()  # (its pictures come from a timer)


@contextlib.contextmanager
def _without_its_bar():
    from . import recompute_keys

    group = App.ParamGet(recompute_keys.PARAMS)
    ours = group.GetBool(recompute_keys.KEY, True)
    if ours:
        group.SetBool(recompute_keys.KEY, False)
    try:
        yield
    finally:
        if ours:
            group.RemBool(recompute_keys.KEY)  # (True is what it is without)


def _after_stop(doc, undo, then=None):
    from .compat import QtCore

    if not _watch:
        _watch.append(in_pieces.Watch())
        App.addDocumentObserver(_watch[0])
    log("%s: stopped, %d steps wait%s" % (doc.Label, len(in_pieces.waiting(doc)), "; then Undo" if undo else ""))
    if App.GuiUp:  # (a check without a window has no next turn)
        after = functools.partial(then, undo) if then is not None else _undo if undo else _tell
        QtCore.QTimer.singleShot(0, after)  # (when the sketch or the dialog is closed)


def _tell():
    _say(
        "Stopped. The steps after this change are not built again and show their old shape: your next change builds "
        "them, or Compute All (Ctrl+B)."
    )


def _undo():
    from . import commands, sketch_mode

    try:
        if commands.make_way_for("Std_Undo"):
            sketch_mode._run_shortcut("Std_Undo")
    except Exception as exc:
        warn("Undo after a stop: %s" % exc)


@contextlib.contextmanager
def _held():
    if not App.GuiUp:
        yield None
        return
    import FreeCADGui as Gui

    from .compat import QtWidgets

    app, hold = QtWidgets.QApplication.instance(), _hold_class()()
    views = Gui.getMainWindow().centralWidget()
    drawn = views is not None and views.updatesEnabled()
    app.installEventFilter(hold)
    if drawn:  # (it was drawn again after each piece, half old and half new: most of what a piece cost by itself)
        views.setUpdatesEnabled(False)
    try:
        yield hold
    finally:
        if drawn:
            views.setUpdatesEnabled(True)
        app.removeEventFilter(hold)


def _with_window(doc, names, words, undo, first, hold):
    """`first` and the steps `names`, computed with the window of a long job. False when the person stopped it; undo()
    was called before when it was Ctrl+Z."""
    with _window(words, undo, hold) as job:
        return job.ahead(doc, names, first)


class _window:
    """The small window of a long job, for one recompute after the other, and who looks at it."""

    def __init__(self, words, undo, hold):
        self.words, self.undo, self.hold = words, undo, hold
        self.steps = types.SimpleNamespace(slotRecomputedObject=self.between)  # (a document observer)
        self.seen = 0.0, 0.0

    def __enter__(self):
        from .compat import QtWidgets
        from .progress_window import ProgressWindow

        self.window = ProgressWindow(
            self.words, "Stop", name="Fission180InPieces", after_ms=SHOW_MS, width=360, undo=self.undo
        )
        self.bar = self.window.dialog.findChild(QtWidgets.QProgressBar)
        App.addDocumentObserver(self.steps)
        piecewise.BETWEEN.append(self.between)
        return self

    def __exit__(self, *_error):
        piecewise.BETWEEN.remove(self.between)
        App.removeDocumentObserver(self.steps)
        self.window.close()

    def look(self):
        self.window.pump(self.hold.more)
        self.seen = time.thread_time(), time.monotonic()

    def between(self, _obj=None):
        """In the middle of a piece or a step: Stop is taken now, and holds when the piece is through."""
        if in_pieces.share(time.thread_time() - self.seen[0], time.monotonic() - self.seen[1]) >= LOOK:
            self.look()

    def ahead(self, doc, names, first=None):
        """in_pieces.ahead(), after the generator `first`. False when the person stopped it."""

        def safe(done, total):
            self.window.tell("%s: %d of %d steps" % (self.words, done, total))
            self.bar.setValue(done)  # (the dialog's own looks at the window by itself, and lets clicks through before
            # it shows)
            self.look()
            if ON_SAFE_POINT is not None:
                ON_SAFE_POINT(self.window, done, total)
            return not self.window.cancelled()

        self.bar.setRange(0, len(names))
        if first is not None and not _before(first, lambda: safe(0, len(names))):
            return False
        return in_pieces.ahead(doc, names, safe)


def _before(first, safe):
    """The generator `first` run through: False when safe() ended it. The steps do what it did not come to."""
    try:
        for _stop in first:
            if not safe():
                return False
    except Exception as exc:
        warn("work before the steps: %s" % exc)
    finally:
        first.close()
    return True


@functools.lru_cache(maxsize=1)
def _hold_class():
    from .compat import QtCore, QtGui, QtWidgets

    from . import progress_window

    class Hold(QtCore.QObject):
        """No timer but a widget's own runs (Qt asks again at its next turn: put off, not lost)."""

        def __init__(self):
            super().__init__()
            self.timer = QtCore.QEvent.Timer
            self.level = QtCore.QThread.currentThread().loopLevel()
            self.others = 0  # events that were not held back

        def more(self):
            """Something but a held timer came since it was asked last (one of 0 ms comes in every turn)."""
            others, self.others = self.others, 0
            return others > 0

        def eventFilter(self, obj, event):
            try:
                if event.type() != self.timer:
                    self.others += 1
                    return False
                if isinstance(obj, (QtWidgets.QWidget, QtGui.QWindow)):
                    return False
                asked = QtWidgets.QApplication.activeModalWidget()
                if asked is not None and not any(window.dialog is asked for window in progress_window._UP):
                    return False  # (a question)
                return QtCore.QThread.currentThread().loopLevel() <= self.level
            except Exception:
                return False

    return Hold
