# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps after a change, computed while the window lives and the person can stop it (in_pieces.py for a person).

    whole = in_pieces_ui.recompute(doc, "Finishing the sketch")

stands where doc.recompute() does, inside the caller's one undo step, which stays open over all pieces. True: the design
is computed. False: the person pressed Stop or Esc: the change stays, and what was not built waits, marked as changed
(in_pieces.stopped). The caller must not have it computed by the way then. What waits is told here. Ctrl+Z stops it as
well, and does its usual work once the caller is done: it takes back the change.

Between two pieces nothing else may work on the design, which is half old and half new: the small window (after SHOW_MS)
keeps clicks and keys back, and every timer waits, up to the end of the last recompute (an analysis in it shows a window
of its own and lets events through): the recovery copy, what follows a change (turns.py), the polls, an
AI's next call. Also what is asked for "at once" by QTimer.singleShot(0, ...) meanwhile (ai/alive.py makes a timer of
it). A question that a step asks, or a loop it opens, has its timers. FreeCAD's own progress bar, which throws away the
keys it finds and asks a question on Esc, rests; what is typed works afterwards (typed_ahead.py).

With few steps, without a window, in the headset or inside another run it is doc.recompute(); an AI's call has safe
points of its own (ai/compute.py)."""

import contextlib
import functools

import FreeCAD as App

from . import in_pieces, log, warn

SHOW_MS = 700
WINDOW = "Fission180InPieces"
ON_SAFE_POINT = None  # tests: function(window, done, total) at every safe point
_watch = []


def recompute(doc, words):
    from .ai import progress

    if progress.working():
        from .ai import compute

        compute.recompute(doc)
        return True
    names = in_pieces.many(doc) if _can(doc) else ()
    if not names:
        doc.recompute()
        return True
    from . import picks

    undo = []
    with in_pieces.run(), picks.one_recompute(doc), _without_its_bar(), _held(undo):
        whole = _with_window(doc, names, words)
        if whole:
            doc.recompute()
        else:
            in_pieces.stop(doc)
    if not whole:
        _after_stop(doc, bool(undo))
    return whole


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


def _after_stop(doc, undo):
    from .compat import QtCore

    if not _watch:
        _watch.append(in_pieces.Watch())
        App.addDocumentObserver(_watch[0])
    log("%s: stopped, %d steps wait%s" % (doc.Label, len(in_pieces.waiting(doc)), "; then Undo" if undo else ""))
    if App.GuiUp:  # (a check without a window has no next turn)
        QtCore.QTimer.singleShot(0, _undo if undo else _tell)  # (when the sketch or the dialog is closed)


def _tell():
    from . import commands

    commands.tell(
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
def _held(undo):
    """`undo` is no longer empty when Ctrl+Z stopped it."""
    if not App.GuiUp:
        yield
        return
    from .compat import QtWidgets

    app, hold = QtWidgets.QApplication.instance(), _hold_class()(undo)
    app.installEventFilter(hold)
    try:
        yield
    finally:
        app.removeEventFilter(hold)


def _with_window(doc, names, words):
    """The steps `names`, computed with the window of a long job. False when the person stopped it."""
    from .compat import QtWidgets
    from .progress_window import ProgressWindow

    window = ProgressWindow(words, cancel="Stop", name=WINDOW, after_ms=SHOW_MS, width=360)
    bar = window.dialog.findChild(QtWidgets.QProgressBar)
    bar.setRange(0, len(names))

    def safe(done, total):
        window.tell("%s: %d of %d steps" % (words, done, total))
        bar.setValue(done)  # (the dialog's own looks at the window by itself, and lets clicks through before it shows)
        window.pump()
        if ON_SAFE_POINT is not None:
            ON_SAFE_POINT(window, done, total)
        return not window.cancelled()

    try:
        return in_pieces.ahead(doc, names, safe)
    finally:
        window.close()


@functools.lru_cache(maxsize=1)
def _hold_class():
    from .compat import QtCore, QtGui, QtWidgets

    from . import progress_window
    from .ai import alive

    keys = (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress)

    class Hold(QtCore.QObject):
        """No timer but a widget's own runs (Qt asks again at its next turn: put off, not lost). Ctrl+Z is a Stop."""

        def __init__(self, undo):
            super().__init__()
            self.undo, self.timer = undo, QtCore.QEvent.Timer
            self.level = QtCore.QThread.currentThread().loopLevel()

        def eventFilter(self, obj, event):
            try:
                kind = event.type()
                if kind not in keys and kind != self.timer:
                    return False
                asked = QtWidgets.QApplication.activeModalWidget()
                job = next((window for window in progress_window._UP if window.dialog is asked), None)
                if kind != self.timer:
                    if job is None or asked.objectName() != WINDOW or not alive.is_undo(kind, event):
                        return False
                    if not asked.wasCanceled():
                        self.undo.append(True)
                        asked.cancel()
                    return True
                if isinstance(obj, (QtWidgets.QWidget, QtGui.QWindow)) or (asked is not None and job is None):
                    return False
                return QtCore.QThread.currentThread().loopLevel() <= self.level
            except Exception:
                return False

    return Hold
