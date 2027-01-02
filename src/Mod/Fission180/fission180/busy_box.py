# SPDX-License-Identifier: LGPL-2.1-or-later
"""The small program beside Fission 180's window that shows "Opening Drone (12 s)" while the window
itself is held by one long calculation and can draw nothing (busy.py starts it and has the story).

It looks at the shared memory (busy_core.py) ten times a second. Its line takes no focus, no click
and no key, has no place in the taskbar, and shows only where Fission 180's own window is in sight.
It ends at once when Fission 180 does, also when that broke down: the pipe it holds is then closed.

Started as a program, with this build's own Python and Qt; standard Python otherwise."""

import sys

if __name__ == "__main__":  # (this folder has modules named as Python's own: text, code ...)
    sys.path.pop(0)

import json  # noqa: E402
import mmap  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fission180 import busy_core as core, busy_look  # noqa: E402
from fission180.i18n import shown  # noqa: E402

IDLE_MS = 100
MOVING_MS = 40
FADE_S = 0.2
WINDOWS = os.name == "nt"
TELL = bool(os.environ.get("FISSION180_BUSY_LOG"))


# -- is Fission 180 in sight? ----------------------------------------------------------------------
class _Windows:
    """user32: Fission 180 is the program in front, or its window is what is seen at the line's place."""

    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes

        self.pid, self.c, self.w = pid, ctypes, wintypes
        user = self.user = ctypes.WinDLL("user32")
        handle = wintypes.HWND
        for name, takes, gives in (
            ("GetForegroundWindow", [], handle),
            ("GetWindowThreadProcessId", [handle, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            ("GetClassNameW", [handle, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            ("GetWindowRect", [handle, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            ("WindowFromPoint", [wintypes.POINT], handle),
            ("GetWindow", [handle, wintypes.UINT], handle),
            ("IsWindowVisible", [handle], wintypes.BOOL),
        ):
            function = getattr(user, name)
            function.argtypes, function.restype = takes, gives

    def _whose(self, window):
        """The process a window belongs to. A window that does not answer is shown by Windows
        itself (its "Ghost" window): it counts as the one it stands for."""
        if not window:
            return 0
        name = self.c.create_unicode_buffer(64)
        self.user.GetClassNameW(window, name, 64)
        if name.value == "Ghost":
            try:
                real = self.user.HungWindowFromGhostWindow
                real.argtypes, real.restype = [self.w.HWND], self.w.HWND
                window = real(window) or window
            except AttributeError:
                return self.pid
        pid = self.w.DWORD(0)
        self.user.GetWindowThreadProcessId(window, self.c.byref(pid))
        return pid.value

    def _seen_at(self, x, y):
        window = self.user.WindowFromPoint(self.w.POINT(x, y))
        whose = self._whose(window)
        while window and whose == os.getpid():  # (the line itself: what is under it)
            window = self.user.GetWindow(window, 2)  # GW_HWNDNEXT
            box = self.w.RECT()
            if window and self.user.IsWindowVisible(window) and self.user.GetWindowRect(window, self.c.byref(box)):
                if box.left <= x < box.right and box.top <= y < box.bottom:
                    whose = self._whose(window)
        return whose

    def in_sight(self, line, _facts):
        if self._whose(self.user.GetForegroundWindow()) == self.pid:
            return True
        box = self.w.RECT()
        if not self.user.GetWindowRect(int(line), self.c.byref(box)):
            return False
        y = (box.top + box.bottom) // 2
        return all(
            self._seen_at(x, y) == self.pid for x in (box.left + 2, (box.left + box.right) // 2, box.right - 3)
        )


class _X11:
    """The window in front is Fission 180's (no window manager: it always is)."""

    def __init__(self, pid):
        import ctypes

        self.pid, self.c = pid, ctypes
        x = self.x = ctypes.CDLL("libX11.so.6")
        word, whole, there = ctypes.c_ulong, ctypes.c_int, ctypes.c_void_p
        x.XOpenDisplay.argtypes, x.XOpenDisplay.restype = [ctypes.c_char_p], there
        x.XDefaultRootWindow.argtypes, x.XDefaultRootWindow.restype = [there], word
        x.XInternAtom.argtypes, x.XInternAtom.restype = [there, ctypes.c_char_p, whole], word
        x.XGetWindowProperty.argtypes = [
            there, word, word, ctypes.c_long, ctypes.c_long, whole, word, ctypes.POINTER(word), ctypes.POINTER(whole),
            ctypes.POINTER(word), ctypes.POINTER(word), ctypes.POINTER(there)
        ]  # fmt: skip
        x.XFree.argtypes = [there]
        self.quiet = ctypes.CFUNCTYPE(whole, there, there)(lambda *_: 0)  # (a window that just went)
        x.XSetErrorHandler.argtypes, x.XSetErrorHandler.restype = [there], there
        x.XSetErrorHandler(ctypes.cast(self.quiet, there))
        self.display = x.XOpenDisplay(None)
        if not self.display:
            raise OSError("no display")  # no-tr
        self.root = x.XDefaultRootWindow(self.display)

    def _number(self, window, name):
        c = self.c
        kind, form, count, left, data = c.c_ulong(), c.c_int(), c.c_ulong(), c.c_ulong(), c.c_void_p()
        self.x.XGetWindowProperty(
            self.display, window, self.x.XInternAtom(self.display, name, 0), 0, 1, 0, 0,
            c.byref(kind), c.byref(form), c.byref(count), c.byref(left), c.byref(data),
        )  # fmt: skip
        if not data.value:
            return None
        found = c.cast(data, c.POINTER(c.c_ulong))[0] if count.value and form.value == 32 else None
        self.x.XFree(data)
        return found

    def in_sight(self, _line, facts):
        front = self._number(self.root, b"_NET_ACTIVE_WINDOW")
        if front is None:
            return True if self._number(self.root, b"_NET_SUPPORTING_WM_CHECK") is None else bool(facts.get("front"))
        return bool(front) and self._number(front, b"_NET_WM_PID") == self.pid


class _AsTold:
    def in_sight(self, _line, facts):
        return bool(facts.get("front"))


def _sight(pid):
    try:
        return _Windows(pid) if WINDOWS else _X11(pid)
    except Exception:
        return _AsTold()  # (as the window last said itself)


# -- the line ------------------------------------------------------------------------------------
def _line_class(QtCore, QtGui, QtWidgets):
    class Line(QtWidgets.QWidget):
        def __init__(self):
            Qt = QtCore.Qt
            flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
            flags |= Qt.WindowTransparentForInput | Qt.NoDropShadowWindowHint
            # (X11: a window the window manager leaves alone, or some of them give it the focus)
            flags |= Qt.Tool if WINDOWS else Qt.ToolTip | Qt.BypassWindowManagerHint
            super().__init__(None, flags)
            self.setObjectName("Fission180BusyLine")
            self.setWindowTitle("Fission 180 is working")  # no-tr (nobody sees it)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WA_TranslucentBackground, WINDOWS)
            self.setFocusPolicy(Qt.NoFocus)
            self.look, self.words, self.full, self.widest = busy_look.DARK, "", 0, 0
            self.since = 0.0

        def tell(self, facts, words, on_bar):
            self.look = dict(busy_look.DARK, **(facts.get("look") or {}))
            if not self.isVisible():
                self.widest = 0
            if on_bar:  # over the AI's own line, up to its Stop button
                x, y, wide, high, stop = facts["bar"]
                self.full, wide = wide, stop - 6
            else:
                left, y, room = facts.get("place") or (0, 60, 800)
                wide, high = busy_look.size(QtGui, self.look, words, room - busy_look.MOST)
                wide = self.full = self.widest = max(wide, self.widest)  # (it does not shrink as the words change)
                x, y = left + (room - wide) // 2, y + busy_look.TOP
            place = QtCore.QRect(int(x), int(y), int(wide), int(high))
            if place != self.geometry():
                self.setGeometry(place)
                if not WINDOWS:  # round corners (nothing blends windows on a plain X screen)
                    bits = QtGui.QBitmap(place.size())
                    bits.clear()
                    painter = QtGui.QPainter(bits)
                    painter.setBrush(QtCore.Qt.color1)
                    r = busy_look.RADIUS
                    painter.drawRoundedRect(0, 0, self.full - 1, place.height() - 1, r, r)
                    painter.end()
                    self.setMask(bits)
            self.words = words
            self.update()

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            if not WINDOWS:
                painter.fillRect(self.rect(), QtGui.QColor(self.look["back"]))
            busy_look.paint(
                QtCore, QtGui, painter, self.look, self.full, self.height(), self.words, time.monotonic() - self.since
            )
            painter.end()

    return Line


class Box:
    def __init__(self, job, memory, app, qt):
        QtCore, _QtGui, _QtWidgets = qt
        self.memory, self.app = memory, app
        self.line = _line_class(*qt)()
        self.line.winId()  # (made now, at its place when it is needed: no wait then)
        self.sight = _sight(job["pid"])
        self.watch, self.seen, self.facts = core.Watch(), 0, {}
        self.timer = QtCore.QTimer()
        self.timer.setTimerType(QtCore.Qt.PreciseTimer)
        self.timer.timeout.connect(self.look)
        self.timer.start(IDLE_MS)
        self.sighted = (0.0, False)
        self.told = None

    def look(self):
        self._look()
        if TELL:  # (tests: what is on the screen, from when to when)
            says = self.line.words if self.line.isVisible() else ""
            if says != self.told:
                self.told = says
                box = list(self.line.geometry().getRect())
                print("%.3f %s %s" % (time.monotonic(), box, says), file=sys.stderr, flush=True)

    def _look(self):
        now = time.monotonic()
        core.put_there(self.memory, now)
        new = core.get(self.memory, self.seen)
        if new is not None:
            self.seen, self.facts = new
        due = self.watch.look(now, core.beat(self.memory), self.facts)
        if due is not None and self.facts.get("nurse") and os.path.exists(self.facts["nurse"]):
            due = None  # (the AI's helper shows its own window by now, with Stop: ai/nurse.py)
        if due is None:
            if self.line.isVisible():
                self.line.hide()
            self._pace(IDLE_MS)
            return
        text, detail, seconds, on_bar = due
        self.line.tell(self.facts, shown(core.line(text, seconds, detail)), on_bar)
        if now - self.sighted[0] > 0.2 or not self.line.isVisible():
            self.sighted = (now, self.sight.in_sight(self.line.winId(), self.facts))
        if self.sighted[1] != self.line.isVisible():
            if self.sighted[1]:
                self.line.since = now
                self.line.setWindowOpacity(1.0 if on_bar else 0.0)
                self.line.show()
                self.line.raise_()
            else:
                self.line.hide()
        if self.line.isVisible() and not on_bar:
            self.line.setWindowOpacity(min(1.0, (now - self.line.since) / FADE_S + 0.2))
        self._pace(MOVING_MS)

    def _pace(self, ms):
        if self.timer.interval() != ms:
            self.timer.setInterval(ms)


def _end_with_the_window():
    """The window's program holds the other end of this pipe and never writes: it closes when that
    program ends, in whatever way."""
    try:
        while sys.stdin.buffer.read(1):
            pass
    except Exception:
        pass
    os._exit(0)


def _memory(job):
    if WINDOWS:  # (memory with a name: no file, gone with the two programs)
        return mmap.mmap(-1, core.SIZE, tagname=job["memory"])
    with open(job["memory"], "r+b") as handle:
        memory = mmap.mmap(handle.fileno(), core.SIZE)
    os.unlink(job["memory"])
    return memory


def main():
    job = json.loads(sys.argv[1])
    threading.Thread(target=_end_with_the_window, daemon=True).start()
    memory = _memory(job)
    from PySide6 import QtCore, QtGui, QtWidgets

    try:  # the window's own way of rounding the screen's scale: places mean the same in both
        policy = QtCore.Qt.HighDpiScaleFactorRoundingPolicy(job["rounding"])
        QtGui.QGuiApplication.setHighDpiScaleFactorRoundingPolicy(policy)
    except Exception:
        pass
    app = QtWidgets.QApplication(["Fission 180", "-platform", job["platform"]])
    app.setQuitOnLastWindowClosed(False)
    box = Box(job, memory, app, (QtCore, QtGui, QtWidgets))
    app.exec()
    del box


if __name__ == "__main__":
    main()
