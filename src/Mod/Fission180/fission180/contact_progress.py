# SPDX-License-Identifier: LGPL-2.1-or-later
"""A window with Cancel while Fission 180 looks at which parts of a big design touch (body_gap.py): it
shows itself only when that takes longer than a moment.

    with contact_progress.window():
        ...  # what measures; body_gap.Stopped when the person pressed Cancel

`counted`: the window's line with how far it is ("Comparing the bodies: %d of %d pairs").

    with contact_progress.moving(watch):
        ...  # what moves joints with contact on; contact.CalledOff when the person pressed Cancel
"""

import contextlib
import time

import FreeCAD as App

from . import body_gap
from .i18n import tfmt, tr

TEXT = tr("Looking at which parts touch...")
STOPPED = tr("Stopped before every part was looked at")
AFTER_MS = 1000
EVERY_S = 0.15
MOVING = tr("Moving the parts")
MOVING_WINDOW = "Fission180MovingProgress"
FIRST_S = 0.3  # s of work before the window lives for the first time in a move (most take less)


@contextlib.contextmanager
def window(counted=None):
    if body_gap.STEP[0] is not None:
        yield  # (inside another one's work)
        return
    from .progress_window import ProgressWindow

    shown = ProgressWindow(TEXT, name="Fission180ContactProgress", after_ms=AFTER_MS)
    looked = [0.0]

    def step(done, whole):
        # (called for each pair: the window is drawn and heard a few times a second, not a thousand times in all)
        if time.monotonic() - looked[0] < EVERY_S:
            return
        shown.set(done / max(whole, 1))
        if counted:
            shown.tell(counted % (done, whole))
        shown.pump()
        looked[0] = time.monotonic()
        if shown.cancelled():
            raise body_gap.Stopped()

    body_gap.STEP[0] = step
    try:
        yield
    finally:
        body_gap.STEP[0] = None
        shown.close()


class _Moving:
    """What `moving` gives: `slice`, the seconds of work between two looks at the window (contact.Watcher
    .begin), and step(what, done, of how many) for the work of the move itself."""

    def __init__(self, slice=None, step=None):
        self.slice = slice
        self.step = step or (lambda *_said: None)
        self.shown = None


class _MovingWindow(_Moving):
    def __init__(self, watches, cancel):
        super().__init__(FIRST_S, self.pump)
        self.watches = watches
        self.cancel = cancel
        self.began = self.looked = time.monotonic()

    def pump(self, what, done, whole):
        now = time.monotonic()
        if now - (self.began if self.slice == FIRST_S else self.looked) < self.slice:
            return
        if self.slice == FIRST_S:
            self.slice = EVERY_S
            for watch in self.watches:
                watch.slice = EVERY_S
        if self.cancel:
            self._heard(what, done, whole)
        else:
            from .compat import QtCore, QtWidgets

            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents, 20)
        self.looked = time.monotonic()

    def _heard(self, what, done, whole):
        from . import contact
        from .ai import progress
        from .progress_window import ProgressWindow

        if self.shown is None:
            after = max(0, AFTER_MS - int(FIRST_S * 1000))
            self.shown = ProgressWindow(MOVING, name=MOVING_WINDOW, after_ms=after, width=420)
        self.shown.set(done / max(whole, 1))
        self.shown.tell(tfmt("{title}: {doing}", title=MOVING, doing=progress.doing_words(what, done, whole)))
        self.shown.pump()
        if self.shown.cancelled():
            raise contact.CalledOff(what, done, whole)


_GOING = [None]


@contextlib.contextmanager
def moving(*watches, cancel=True):
    """Around a move that has to find out first what is in the way (contact.Watcher; half a minute at the
    first one in a big design): the window lives, and from a moment on there is one with Cancel. In an AI
    call its own line says it, and its Stop ends it. `cancel`: False while a handle is held in the view."""
    from .ai import progress

    if _GOING[0] is not None:  # (inside another one's)
        yield _GOING[0]
        return
    if progress.working():
        going = _Moving(EVERY_S, progress.step)
    elif App.GuiUp:
        going = _MovingWindow(watches, cancel)
    else:
        going = _Moving()
    _GOING[0] = going
    watches = [w for w in watches if w is not None]
    for watch in watches:
        watch.pump = going.step
    try:
        yield going
    finally:
        _GOING[0] = None
        for watch in watches:
            watch.pump = watch.slice = None
        if going.shown is not None:
            going.shown.close()


def busy():
    """Whether parts are being looked at now (timers wait: the window lives meanwhile)."""
    return body_gap.STEP[0] is not None or _GOING[0] is not None
