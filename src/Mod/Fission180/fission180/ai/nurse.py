# SPDX-License-Identifier: LGPL-2.1-or-later
"""The helper beside Fission 180's window while an AI works in it (window_safe.py): it is not in
that program, so it still runs while OpenCASCADE calculates there.

  * the window has not lived for SILENT seconds during an AI's call: a small window of its own
    says what is calculated, for how long, and offers to stop it (the big one cannot be drawn);
  * somebody wants the call stopped (stop.json: that button, or the MCP server) and it is not
    over GRACE seconds later: the program is ended and a new one started, which brings the designs
    back (window_safe.come_back);
  * the program died while an AI's call ran: the same.
It ends with the folder it was given, or when the program is gone and nothing ran. Standard
Python, with Qt when there is one."""

import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(_HERE)))

from fission180 import i18n, os_files  # noqa: E402
from fission180.ai import bridge_core, journal  # noqa: E402
from fission180.i18n import shown, tr  # noqa: E402

LOOK = 0.1
GRACE = 1.0  # seconds a call has to stop by itself
GRACE_READS = 5.0  # one that changes nothing (a check): a new window takes a big design longer
SILENT = 10.0
START = 120.0  # seconds a new window has to be ready
TRIES = 3  # times a new window is started: right after the old one was ended the screen may
AGAIN = 1.0  # refuse it (it quit in 0.3 s); seconds between two tries


def read(folder, name):
    return os_files.read_json(os.path.join(folder, name))


def write(folder, name, data):
    part = os.path.join(folder, "%s.%d.part" % (name, os.getpid()))
    with open(part, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    os_files.replace_file(part, os.path.join(folder, name))


def forget(folder, name):
    os_files.remove_file(os.path.join(folder, name))


class Nurse:
    def __init__(self, folder):
        self.folder = folder
        self.box = None
        self.new = None  # (the window started here, until it is ready, since when, which try)

    def look(self):
        """One look. False: nothing left to do here."""
        if not os.path.isdir(self.folder):
            return False
        window, call = read(self.folder, "window.json"), read(self.folder, "running.json")
        if window is None:
            return True
        if self.new is not None:
            return self._starting()
        if not journal.running(window["pid"]):
            if call is None:  # (closed, or broken with nothing of an AI's going on: its recovery
                journal.drop(self.folder)  # copies are what the person is offered next time)
                return False
            self._again(window, call, "Fission 180 ended by itself while an AI did %s")  # no-tr
            return True
        stop = read(self.folder, "stop.json")
        if stop is not None and call is None:
            forget(self.folder, "stop.json")
        elif stop is not None and stop.get("id") in (None, call["id"]):
            grace = GRACE_READS if call.get("reads") else GRACE
            if call.get("covered") and time.time() - stop.get("at", 0) > grace:
                self._end(window)
                if read(self.folder, "running.json") is None:
                    write(self.folder, "running.json", call)  # (over in that very moment)
                self._again(window, call, "%s was stopped inside a long geometry calculation", True)  # no-tr
        self._tell(call)
        return True

    # -- ending and starting --------------------------------------------------------------------
    def _end(self, window):
        try:
            if os_files.WINDOWS:
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(window["pid"])],
                    capture_output=True,
                    **os_files.no_window(),
                )
            else:
                os.kill(window["pid"], signal.SIGKILL)
        except OSError:
            pass
        end = time.time() + 5
        while journal.running(window["pid"]) and time.time() < end:
            time.sleep(0.02)  # on purpose: until the system has cleared it away
        if window.get("marker"):  # (ended on purpose: no crash to report at the next start)
            forget(*os.path.split(window["marker"]))

    def _again(self, window, call, words, stopped=False):
        """A new window that takes the folder over. A call that broke the program twice in a row
        is not tried a third time: the journal has only what was finished."""
        self._close()
        self._sweep(window)
        rows = journal.rows(self.folder)
        last = [r for r in rows if r.get("k") == "begin"][-1:]
        if stopped and last and last[0]["tool"] == call["tool"] and not journal.unfinished(rows):
            journal.Journal(self.folder).void(last[0]["n"])
        for name in ("stop.json", "ready.json", "window.json.part"):
            forget(self.folder, name)
        words = words % call["tool"]
        write(
            self.folder,
            "again.json",
            {"words": words, "tool": call["tool"], "stopped": stopped, "at": time.time(),
             "nurse": os.getpid()},  # fmt: skip
        )
        forget(self.folder, "running.json")  # (last: one of the two is always there to read)
        self._start(window, 1)

    def _start(self, window, tried):
        env = os_files.program_environment(os.environ)
        env["FISSION180_AI_RESTORE"] = self.folder
        try:
            process = subprocess.Popen(
                [window["program"]],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=not os_files.WINDOWS,
                **os_files.no_window(),
            )
        except OSError:
            process = None
        self.new = (process, time.time(), tried)

    def _starting(self):
        process, since, tried = self.new
        ready = read(self.folder, "ready.json")
        if ready is not None:
            window = read(self.folder, "window.json") or {}
            if window.get("pid") != ready["pid"]:  # (the window writes its own before "ready")
                window["pid"] = ready["pid"]
                write(self.folder, "window.json", window)
            self.new = None
            return True
        if process is not None and process.poll() is None and time.time() - since < START:
            return True
        if (process is None or process.poll() is not None) and tried < TRIES:
            time.sleep(AGAIN)  # on purpose: the screen or the system gets a moment
            self._start(read(self.folder, "window.json"), tried + 1)
            return True
        write(self.folder, "again.json", {"failed": "it does not start", "at": time.time()})  # no-tr
        return False

    def _sweep(self, window):
        """FreeCAD's own leftovers of the ended program: its next start would stumble on them."""
        temp, pid = window.get("temp") or "", window["pid"]
        if not temp:
            return
        for path in glob.glob(os.path.join(glob.escape(temp), "*_%d*" % pid)):
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            elif path.endswith(".lock"):
                forget(temp, os.path.basename(path))

    # -- the person -------------------------------------------------------------------------------
    def _tell(self, call):
        try:
            quiet = time.time() - os.path.getmtime(os.path.join(self.folder, "alive"))
        except OSError:
            quiet = 0.0
        if call is None or quiet < SILENT:
            self._close()
            return
        facts = {
            "tool": call["tool"],
            "seconds": time.time() - call["at"],
            "design": call.get("design"),
        }
        words = bridge_core.person_text(facts, call.get("covered"))
        if self.box is None:
            self.box = _box(words, self._stop if call.get("covered") else None)
            if not isinstance(self.box, _NoBox):  # (busy.py's line goes: one of them at a time)
                write(self.folder, "telling", {"at": time.time()})
        else:
            self.box.tell(words)

    def _stop(self):
        write(self.folder, "stop.json", {"id": None, "why": "the person", "at": time.time()})  # no-tr

    def _close(self):
        if self.box is not None:
            self.box.close()
            self.box = None
            forget(self.folder, "telling")

    def pause(self):
        if self.box is not None:
            self.box.live()
        time.sleep(LOOK)  # on purpose: the pace of looking from outside


class _NoBox:
    def tell(self, _words):
        pass

    close = live = lambda self: None


def _box(words, stop):
    try:
        try:
            from PySide6 import QtCore, QtWidgets
        except ImportError:
            from PySide2 import QtCore, QtWidgets
        return _Box(QtCore, QtWidgets, words, stop)
    except Exception:
        return _NoBox()  # (no Qt in this Python, or no screen)


class _Box:
    """The small window: what runs, and Stop."""

    def __init__(self, qtcore, qt, words, stop):
        self.app = qt.QApplication.instance() or qt.QApplication(["Fission 180"])
        self.app.setQuitOnLastWindowClosed(False)
        if i18n.right_to_left():
            self.app.setLayoutDirection(qtcore.Qt.RightToLeft)
        self.window = qt.QWidget(None, qtcore.Qt.WindowStaysOnTopHint)
        self.window.setObjectName("Fission180NurseWindow")
        self.window.setWindowTitle("Fission 180")  # no-tr
        layout = qt.QVBoxLayout(self.window)
        self.label = qt.QLabel(shown(words))
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(360)
        layout.addWidget(self.label)
        if stop is not None:
            button = qt.QPushButton(shown(tr("Stop it")))
            button.setObjectName("Fission180NurseStop")
            button.clicked.connect(lambda: (button.setEnabled(False), stop()))
            layout.addWidget(button)
        self.window.show()
        self.live()

    def tell(self, words):
        if self.label.text() != shown(words):
            self.label.setText(shown(words))

    def live(self):
        self.app.processEvents()

    def close(self):
        self.window.close()
        self.app.processEvents()


def main():
    if len(sys.argv) < 2:
        return
    if len(sys.argv) > 2:
        i18n.use(sys.argv[2])  # (the language of the window it looks after)
    nurse = Nurse(sys.argv[1])
    while nurse.look():
        nurse.pause()


if __name__ == "__main__":
    main()
