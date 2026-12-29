# SPDX-License-Identifier: LGPL-2.1-or-later
"""A window with Cancel while Fission 180 looks at which parts of a big design touch (body_gap.py): it
shows itself only when that takes longer than a moment.

    with contact_progress.window():
        ...  # what measures; body_gap.Stopped when the person pressed Cancel

`counted`: the window's line with how far it is ("Comparing the bodies: %d of %d pairs").
"""

import contextlib
import time

from . import body_gap

TEXT = "Looking at which parts touch..."
STOPPED = "Stopped before every part was looked at"
AFTER_MS = 1000
EVERY_S = 0.15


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


def busy():
    """Whether parts are being looked at now (timers wait: the window lives meanwhile)."""
    return body_gap.STEP[0] is not None
