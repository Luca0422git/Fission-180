# SPDX-License-Identifier: LGPL-2.1-or-later
"""A key held down on Linux (X11), when Qt does not say that it repeats.

X sends a held key as release + press pairs. Qt marks a pair as a repeat only when the press is
already in its queue as it handles the release; otherwise (an idle window, a quick computer) the
press looks like a new one, and QShortcut.setAutoRepeat(False) lets it through: E held a moment
opened Extrude a second time, which dropped the face picked for it (hunt_undo, 2026-12-21).

Both halves of such a pair carry the same X time, to the millisecond; a finger that lets go and
presses again never does it within 0 ms. That is the whole rule: no time window, so a key
pressed twice on purpose, however quickly, is two presses.

A tool key that ran puts the watch on its window; the next key really pressed takes it off.
Windows and Wayland mark their repeats themselves: nothing is watched there.
"""

from . import warn


class Hold:
    """The last release seen, and whether the newest press is the same key still held."""

    def __init__(self):
        self.up = None  # (key, time) of the last release
        self.repeats = False

    def released(self, key, at):
        self.up = (key, at)
        self.repeats = False  # until its press comes (it may go to another window)

    def pressed(self, key, at, marked=False):
        """True when this press is a repeat (`marked`: Qt says so itself). Time 0 is an event
        without one (sent by a program): never a repeat."""
        self.repeats = bool(marked or (at and self.up == (key, at)))
        return self.repeats


_hold = Hold()
_watch = {"filter": None, "window": None, "quit_hook": False}
_kinds = {}  # "release", "press": Qt's event types (looked up at the first watch)


def _filter_class():
    """The event filter's class, made once (a class made per use, or one that uses this
    function's names, is never freed: E8-01)."""
    from .compat import QtCore

    _kinds["release"] = QtCore.QEvent.KeyRelease
    _kinds["press"] = QtCore.QEvent.ShortcutOverride  # (comes before the shortcut itself)

    class _Keys(QtCore.QObject):
        def eventFilter(self, obj, event):
            try:
                kind = event.type()
                if kind == _kinds["release"]:
                    _hold.released(event.key(), event.timestamp())
                elif kind == _kinds["press"]:
                    if not _hold.pressed(event.key(), event.timestamp(), event.isAutoRepeat()):
                        stop()
            except Exception as exc:
                warn("held key: %s" % exc)
            return False

    return _Keys


def repeats():
    """True when the shortcut running now comes from a key still held since the last one."""
    return _watch["window"] is not None and _hold.repeats


def watch():
    """A tool key just ran: look at its window until the next real press. Never raises."""
    try:
        from .compat import QtWidgets

        app = QtWidgets.QApplication.instance()
        if app is None or app.platformName() != "xcb":
            return
        stop()
        window = app.focusWindow()
        if window is None:
            return
        if _watch["filter"] is None:
            _watch["filter"] = _filter_class()()
        if not _watch["quit_hook"]:
            # (a Python filter left on a window being destroyed crashed at exit: titlebar_ui)
            app.aboutToQuit.connect(stop)
            _watch["quit_hook"] = True
        window.installEventFilter(_watch["filter"])
        _watch["window"] = window
    except Exception as exc:
        warn("held key: %s" % exc)


def stop():
    window, _watch["window"] = _watch["window"], None
    _hold.repeats = False
    if window is None:
        return
    try:
        window.removeEventFilter(_watch["filter"])
    except RuntimeError:
        pass  # the window is gone
