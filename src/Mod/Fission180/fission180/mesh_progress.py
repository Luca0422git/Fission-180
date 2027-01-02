# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long MESH step (Combine, Remesh and Reduce of face groups) says how far it is and can be
stopped (the window side of mesh._corefined and mesh._in_background).

The exact mesh booleans (mesh_boolean_core: plain numbers, no FreeCAD object) run on a
worker thread (`_Run.run`) while the window's own thread keeps drawing: two crossing spheres
of 10,000 faces each take under a second, two big boxes sharing a face about two, two
surfaces that nearly coincide about five. A Combine still running after SHOW_AFTER_S shows a
small window with a bar and Cancel; Cancel stops the worker at the next step it reports
(mesh_boolean_core.Cancelled), the step then says "Cancelled: ...". The result is turned into
a FreeCAD mesh on the window's thread. While the small window is up nothing else in Fission
180 takes clicks or keys (it is modal), so the design cannot be changed under the Combine.

The time is read from `clock` (time.monotonic), which a test may replace to drive it.
"""

import threading
import time

from .compat import QtWidgets

from . import log
from .progress_window import ProgressWindow
from .i18n import tr

SHOW_AFTER_S = 1.0  # a Combine quicker than this shows no window
STATE = {"shown": 0, "cancelled": 0, "open": None, "last_fraction": None, "threads": 0}  # tests
# A test may set this to a function called with the small window when it first shows (to
# press its Cancel, say).
ON_SHOW = None


def clock():
    return time.monotonic()


class _Run:
    """One step's progress: called with how far it is (0..1)."""

    title = tr("Combining the mesh bodies...")

    def __init__(self):
        self.start = clock()
        self.dialog = None
        self.window = None
        self.fraction = 0.0

    def _open(self):
        self.window = ProgressWindow(self.title, name="Fission180MeshCombineProgress")
        self.window.set(0.0)
        self.dialog = dialog = self.window.dialog
        STATE["open"] = dialog
        STATE["shown"] += 1
        if ON_SHOW is not None:
            try:
                ON_SHOW(dialog)
            except Exception as exc:
                log("mesh progress: the test hook failed (%s)" % exc)

    def show(self):
        """The window at once: a step known to take long (mesh.compute)."""
        if QtWidgets.QApplication.instance() is not None and self.dialog is None:
            self._open()
            self.window.pump()

    def __call__(self, fraction):
        from .mesh_boolean_core import Cancelled

        STATE["last_fraction"] = self.fraction = fraction
        if QtWidgets.QApplication.instance() is None:
            return
        if self.dialog is None:
            if clock() - self.start < SHOW_AFTER_S:
                return
            try:
                self._open()
            except Exception as exc:  # no window: the Combine goes on without one
                log("mesh progress: no progress window (%s)" % exc)
                self.dialog = False
        if not self.dialog:
            return
        self.window.set(fraction)
        self.window.pump()
        if self.window.cancelled():
            STATE["cancelled"] += 1
            raise Cancelled()

    def run(self, work, leave=False):
        """work(report) on a worker thread; this thread shows the progress (after
        SHOW_AFTER_S) and passes Cancel on. Returns what work returned or raises what it
        raised (mesh_boolean_core.Cancelled after Cancel). `leave`: work that does not report
        and touches nothing of the design: after Cancel it is left to end by itself."""
        from .mesh_boolean_core import Cancelled

        if QtWidgets.QApplication.instance() is None:
            return work(self)
        state = {"fraction": self.fraction}
        stop = threading.Event()

        def report(fraction):
            state["fraction"] = fraction
            if stop.is_set():
                raise Cancelled()

        def target():
            try:
                state["value"] = work(report)
            except BaseException as exc:  # handed to the window's thread
                state["error"] = exc

        worker = threading.Thread(target=target, name="Fission180MeshCombine", daemon=True)
        STATE["threads"] += 1
        worker.start()
        while worker.is_alive():
            worker.join(0.05)  # (gives the worker the time it needs; no fixed wait)
            fraction = state["fraction"]
            STATE["last_fraction"] = self.fraction = fraction
            if self.dialog is None and clock() - self.start >= SHOW_AFTER_S:
                try:
                    self._open()
                except Exception as exc:
                    log("mesh progress: no progress window (%s)" % exc)
                    self.dialog = False
            if self.dialog:
                self.window.set(fraction)
                self.window.pump()
                if self.window.cancelled() and not stop.is_set():
                    STATE["cancelled"] += 1
                    stop.set()
                    if leave:
                        raise Cancelled()
        if "error" in state:
            raise state["error"]
        return state["value"]

    def close(self):
        STATE["open"] = None
        if self.window is not None:
            self.window.close()


def install():
    from . import mesh

    mesh.PROGRESS = _Run
