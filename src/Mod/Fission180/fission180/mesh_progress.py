# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long MESH > Combine says how far it is and can be stopped (the window side of
mesh._corefined).

The exact mesh booleans (mesh_boolean_core) run in the window's own process, in plain
Python: two crossing spheres of 10,000 faces each take about half a second, two big boxes
sharing a face one and a half, two surfaces that nearly coincide much longer. A Combine still
running after SHOW_AFTER_S shows a small window with a bar and Cancel; Cancel stops it at the
next step it reports (mesh_boolean_core.Cancelled), the step then says "Cancelled: ...".
While the small window is up nothing else in Fission 180 takes clicks or keys (it is modal),
so the design cannot be changed under the Combine.

The time is read from `clock` (time.monotonic), which a test may replace to drive it.
"""

import time

from .compat import QtCore, QtWidgets

from . import log

SHOW_AFTER_S = 1.0  # a Combine quicker than this shows no window
STATE = {"shown": 0, "cancelled": 0, "open": None, "last_fraction": None}  # for the tests
# A test may set this to a function called with the small window when it first shows (to
# press its Cancel, say).
ON_SHOW = None


def clock():
    return time.monotonic()


class _Run:
    """One Combine's progress: called with how far it is (0..1)."""

    def __init__(self):
        self.start = clock()
        self.dialog = None
        self.focus = None
        self.main = None

    def _open(self):
        import FreeCADGui as Gui

        self.main = Gui.getMainWindow()
        self.focus = QtWidgets.QApplication.focusWidget()  # it gets the keys back afterwards
        dialog = QtWidgets.QProgressDialog(self.main)
        dialog.setObjectName("Fission180MeshCombineProgress")
        dialog.setWindowTitle("Fission 180")
        dialog.setLabelText("Combining the mesh bodies...")
        dialog.setCancelButtonText("Cancel")
        dialog.setRange(0, 100)
        dialog.setWindowModality(QtCore.Qt.ApplicationModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        self.dialog = dialog
        STATE["open"] = dialog
        STATE["shown"] += 1
        dialog.show()
        if ON_SHOW is not None:
            try:
                ON_SHOW(dialog)
            except Exception as exc:
                log("mesh progress: the test hook failed (%s)" % exc)

    def __call__(self, fraction):
        from .mesh_boolean_core import Cancelled

        STATE["last_fraction"] = fraction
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
        self.dialog.setValue(int(round(100 * max(0.0, min(1.0, fraction)))))
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        if self.dialog.wasCanceled():
            STATE["cancelled"] += 1
            raise Cancelled()

    def close(self):
        STATE["open"] = None
        if not self.dialog:
            return
        try:
            self.dialog.reset()
            self.dialog.close()
            self.dialog.deleteLater()
        except Exception:
            pass
        try:
            # the main window takes the keys again (where no window manager hands them back)
            self.main.activateWindow()
            if self.focus is not None:
                self.focus.setFocus()
        except Exception:
            pass


def install():
    from . import mesh

    mesh.PROGRESS = _Run
