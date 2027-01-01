# SPDX-License-Identifier: LGPL-2.1-or-later
"""The handle of a size (a wall, a diameter, a height, an angle that only goes one way) dragged
back through zero with the mouse: it stops at the smallest value and waits there.

Such a value used to count up again on the far side (fission180.taskui.BoxCarrier.stopped).
steps() gives the steps for one handle of an open dialog; the scenarios of the tools put them
after their own drag. Not a scenario itself.
"""

import math

from PySide import QtCore

from Fission180Tests.gui import arrow_input as ai
from Fission180Tests.gui import harness as h

PAST = 80.0  # pixels an arrow is dragged on past zero
PAST_DEGREES = 40.0  # an angle handle


class _Along(ai.HeldDrag):
    """A HeldDrag along a row of pixels (an angle handle's arc)."""

    def __init__(self, pixels, **more):
        super().__init__(pixels[0], pixels[-1], moves=len(pixels) - 1, **more)
        self.pixels = pixels

    def _pos(self, i):
        return QtCore.QPointF(self.pixels[i])


def _pixels(handle):
    """The way of the hand: from where a person grabs the handle to well past zero."""
    if hasattr(handle, "angle"):
        start, end = handle.angle(), -PAST_DEGREES
        count = max(8, int(abs(end - start) / 4.0))
        return [
            h.screen_point(handle.point_at(start + (end - start) * i / count))
            for i in range(count + 1)
        ]
    foot, tip = (h.screen_point(p) for p in ai.arrow_ends(handle))
    zero = h.screen_point(handle.origin)
    grab = h.screen_point(ai.head_point(handle))
    dx, dy = foot.x() - tip.x(), foot.y() - tip.y()
    long = math.hypot(dx, dy) or 1.0
    ex = grab.x() + zero.x() - foot.x() + PAST * dx / long
    ey = grab.y() + zero.y() - foot.y() + PAST * dy / long
    count = 30
    return [
        QtCore.QPoint(
            int(round(grab.x() + (ex - grab.x()) * i / count)),
            int(round(grab.y() + (ey - grab.y()) * i / count)),
        )
        for i in range(count + 1)
    ]


def _stands_at(handle):
    for name in ("angle", "value", "distance"):
        if hasattr(handle, name):
            return getattr(handle, name)()
    return None


def steps(title, handle, read, lowest, after=None):
    """The two steps for the handle handle() of the open dialog, whose field shows read():
    dragged through zero it gives `lowest` and stays there. after() puts the value back."""
    s = {"trace": []}

    def drag_through_zero():
        from fission180 import taskui

        h.caught_up(taskui.current())
        it = handle()
        h.check("%s: its handle is there to drag" % title, it is not None)
        if it is None:
            return
        s["handle"], s["began"] = it, read()
        low = it.lowest() if callable(it.lowest) else it.lowest
        s["low"] = low
        s["drag"] = _Along(
            _pixels(it),
            every_ms=20,
            sample=lambda i: s["trace"].append((round(float(read()), 4), _stands_at(it))),
        )
        s["drag"].run()

    def stopped_there():
        if "drag" not in s:
            return
        drag, shown = s["drag"], [v for v, _at in s["trace"]]
        h.check("%s: dragged by hand" % title, drag.done and drag.error is None,
                (drag.error, drag.pressed_on))
        h.check("%s: it gets smaller, never bigger again" % title,
                all(b <= a + 1e-6 for a, b in zip(shown, shown[1:])) and shown[0] <= s["began"] + 1e-6,
                shown)
        h.check("%s: past zero it stops at %g and waits there" % (title, lowest),
                sum(1 for v in shown if abs(v - lowest) < 1e-6) >= 5 and abs(shown[-1] - lowest) < 1e-6,
                shown)
        at = s["trace"][-1][1]
        h.check("%s: the handle stands there too" % title,
                at is not None and s["low"] is not None and abs(at - s["low"]) < 1e-5, (at, s["low"]))
        h.check("%s: let go, it still says %g" % (title, lowest),
                abs(float(read()) - lowest) < 1e-6, read())
        if after is not None:
            after()

    return [drag_through_zero, stopped_there]
