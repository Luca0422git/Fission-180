# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long save says how far it is and can be stopped (the window side of design_save).

A design of 60 MB on a network drive takes from seconds to minutes to arrive there. The copying
runs on a worker thread while this small window shows the megabytes; it is modal, so the design
cannot be changed under the save. Stop leaves the design on the drive as it was before (the new
file only takes its place once it is whole). A drive that no longer answers at all cannot hold
Fission 180: after Stop the worker is left to itself (it changes nothing any more).

A save quicker than SHOW_AFTER_S shows no window, except a big one (BIG bytes): FreeCAD writes
the design on the window's own thread first, and says so before it starts.
"""

import threading
import time

from . import log
from .compat import QtCore, QtWidgets

SHOW_AFTER_S = 0.7
LEAVE_AFTER_S = 2.0  # after Stop: how long a worker may take to notice before it is left alone
BIG = 8 * 1024 * 1024
STATE = {"shown": 0, "open": None, "labels": []}  # tests
ON_SHOW = None  # tests: called with the window when it first shows


def clock():
    return time.monotonic()


def megabytes(done, total):
    return "%.0f of %.0f MB" % (done / 1e6, max(total / 1e6, 1.0))


class Window:
    """with Window("Saving Bracket", big=True) as window: design_save.save(..., window.run)"""

    def __init__(self, text, big=False, stop=True):
        self.stop = stop  # (False: no Stop button, FreeCAD's own reading cannot be stopped)
        self.text = text
        self.big = big
        self.dialog = None
        self.focus = None

    def __enter__(self):
        if self.big:
            self._open()
            self._pump()
        return self

    def __exit__(self, *_exc):
        STATE["open"] = None
        dialog, self.dialog = self.dialog, None
        try:
            if dialog:
                dialog.reset()
                dialog.close()
                dialog.deleteLater()
                # (the main window takes the keys again where no window manager hands them back)
                import FreeCADGui as Gui

                Gui.getMainWindow().activateWindow()
                if self.focus is not None:
                    self.focus.setFocus()
        except RuntimeError:
            pass
        return False

    def _open(self):
        if self.dialog is not None or QtWidgets.QApplication.instance() is None:
            return
        try:
            import FreeCADGui as Gui

            self.focus = QtWidgets.QApplication.focusWidget()
            dialog = QtWidgets.QProgressDialog(Gui.getMainWindow())
            dialog.setObjectName("Fission180SaveProgress")
            dialog.setWindowTitle("Fission 180")
            dialog.setLabelText(self.text + "...")
            if self.stop:
                dialog.setCancelButtonText("Stop")
            else:
                dialog.setCancelButton(None)  # (an empty text leaves an empty button)
            dialog.setRange(0, 0)
            dialog.setWindowModality(QtCore.Qt.ApplicationModal)
            dialog.setMinimumDuration(0)
            dialog.setMinimumWidth(380)
            dialog.setAutoClose(False)
            dialog.setAutoReset(False)
            self.dialog = dialog
            STATE["open"] = dialog
            STATE["shown"] += 1
            dialog.show()
            if ON_SHOW is not None:
                ON_SHOW(dialog)
        except Exception as exc:  # the save goes on without its window
            log("save progress: no window (%s)" % exc)
            self.dialog = False

    def _pump(self):
        if self.dialog:
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)

    def run(self, work):
        """work(report, stopped) on a worker thread; returns or raises what it did."""
        from .design_save import Stopped

        if QtWidgets.QApplication.instance() is None:
            return work(None, None)
        state = {"done": (0, 0)}
        stop = threading.Event()

        def target():
            try:
                state["value"] = work(
                    lambda done, total: state.__setitem__("done", (done, total)), stop.is_set
                )
            except BaseException as exc:  # handed to the window's thread
                state["error"] = exc

        worker = threading.Thread(target=target, name="Fission180Save", daemon=True)
        started = clock()
        stopped_at = None
        worker.start()
        while worker.is_alive():
            worker.join(0.03)
            if self.dialog is None and clock() - started >= SHOW_AFTER_S:
                self._open()
            if not self.dialog:
                continue
            done, total = state["done"]
            if total and stopped_at is None:
                self.dialog.setRange(0, 1000)
                self.dialog.setValue(int(1000 * done / total))
                label = "%s: %s" % (self.text, megabytes(done, total))
                self.dialog.setLabelText(label)
                STATE["labels"] = (STATE["labels"] + [label])[-200:]
            self._pump()
            if self.dialog.wasCanceled() and stopped_at is None:
                stop.set()
                stopped_at = clock()
            if stopped_at is not None and clock() - stopped_at > LEAVE_AFTER_S:
                raise Stopped("it was stopped (the drive did not answer)")
        if "error" in state:
            raise state["error"]
        return state["value"]
