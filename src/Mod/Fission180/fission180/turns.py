# SPDX-License-Identifier: LGPL-2.1-or-later
"""What follows a change of the design, each in a turn of Qt's event loop of its own.

After every recompute (each value typed in a dialog makes one) the steps are settled, the looks and the used-up bodies
gone through, the joints looked at, the timeline and the browser read. Each asked for "the next turn", so on a big
design they stood behind one another in one block: no key, no mouse and in VR no movement of the head came through
until the last was done. `soon` puts them in a line, one in each turn; what a person does comes in between.

`finish` does at once what still waits: for whoever needs the design as it will be (a save, an export, a command of the
AI connector). An Undo needs no such thing: what it leaves to do goes after a settling that waits and before all else,
which then looks at the design as the Undo left it. A design that is closed takes with it what waited for it, and a program that ends all of it.

FreeCAD lets the event loop run in the middle of a long recompute (its progress bar): nothing of this is done there, it
waits until the design is computed. (What an opened design still had to compute was asked for inside the recompute of an old
step made anew: "Recursive calling of recompute", and it was not done.)

Pure Python but for the timer (Line is given its own by the tests, Fission180Tests/unit/test_turns.py)."""

from . import warn


class Line:
    def __init__(self, later, there=lambda doc: True, busy=lambda: False, inside=lambda: False, wait=None):
        self._later = later  # (runs a function in the next turn; False: there are none, only finish does what waits)
        self._there = there  # (whether the design of this name is open)
        self._busy = busy  # (whether a design is being changed just now)
        self._inside = inside  # (whether a design is being computed: this turn came from within that)
        self._wait = wait or later  # (runs a function a little later)
        self._waiting = []  # [(key, function, shows, the design's name or None, first)]
        self._called = self._ended = False
        self._running = 0

    def soon(self, fn, key=None, first=False, shows=False, doc=None):
        """fn() in a turn of its own: after those that wait, or before them (`first`: what the others build on; those
        that are first stay in the order they were asked for: a settling that waits, then what an Undo leaves). One
        that waits under the same `key` is replaced, and its place kept. `shows`: it changes nothing in the design,
        a panel that reads it (finish leaves it in the line). `doc`: the name of the design it is for; not run once
        that is closed."""
        if self._ended:
            return
        for i, there in enumerate(self._waiting):
            if key is not None and there[0] == key:
                self._waiting[i] = (key, fn, shows, doc, there[4])
                return
        at = sum(1 for there in self._waiting if there[4]) if first else len(self._waiting)  # (they are at the front)
        self._waiting.insert(at, (key, fn, shows, doc, first))
        self._call()

    def closed(self, doc):
        """The design of this name is closed: nothing is left to do for it."""
        self._waiting = [there for there in self._waiting if there[3] is None or there[3] != doc]

    def end(self):
        """The program ends: nothing more is done."""
        self._waiting, self._ended = [], True

    def waiting(self):
        return bool(self._waiting)

    def finish(self):
        """All that waits is done now, one after the other, also what that asks for; but for the panels. Nothing that
        goes wrong in one comes out of here. While a design is computed, undone or has an undo step open (an export that
        a command of the AI makes in its own) nothing is done: it would be part of that; it follows in its turn."""
        try:
            if not self._waiting or self._running or self._busy():
                return
        except Exception as exc:
            warn("after a change: %s" % exc)
            return
        for _limit in range(100):
            at = next((i for i, there in enumerate(self._waiting) if not there[2]), None)
            if at is None:
                return
            self._run(self._waiting.pop(at))

    def _computing(self):
        try:
            return self._inside()
        except Exception as exc:
            warn("after a change: %s" % exc)
            return False

    def _call(self, later=None):
        if self._waiting and not self._called:
            self._called = True  # (it may run at once)
            try:
                if (later or self._later)(self._next) is False:
                    self._called = False
            except Exception as exc:
                self._called = False
                warn("after a change, the next turn: %s" % exc)

    def _next(self):
        self._called = False
        if self._waiting and self._computing():
            self._call(self._wait)
        elif self._waiting:
            there = self._waiting.pop(0)
            self._call()  # (before it runs: it may open a box, and the others go on while that stands)
            self._run(there)

    def _run(self, there):
        _key, fn, _shows, doc, _first = there
        self._running += 1
        try:
            if doc is None or self._there(doc):
                fn()
        except Exception as exc:
            warn("after a change: %s" % exc)
        finally:
            self._running -= 1


_state = {"end": False}  # whether the end of the program is told to the line


def _next_turn(fn, ms=0):
    from .compat import QtCore

    app = QtCore.QCoreApplication.instance()
    if app is None:
        return False  # (a script without a window; a timer nobody runs crashed the program's end)
    if not _state["end"]:
        app.aboutToQuit.connect(_line.end)
        _state["end"] = True
    QtCore.QTimer.singleShot(ms, fn)
    return True


def _a_little_later(fn):
    return _next_turn(fn, 20)


def _open(doc):
    import FreeCAD as App

    return doc in App.listDocuments()


def _changing():
    import FreeCAD as App

    return any(
        doc.Recomputing or doc.Transacting or doc.HasPendingTransaction for doc in App.listDocuments().values()
    )


def _computed_now():
    import FreeCAD as App

    return any(doc.Recomputing for doc in App.listDocuments().values())


_line = Line(_next_turn, _open, _changing, _computed_now, _a_little_later)
soon, waiting, finish, closed = _line.soon, _line.waiting, _line.finish, _line.closed
