# SPDX-License-Identifier: LGPL-2.1-or-later
"""The one small window every long piece of work shows: what is done, a bar, Cancel.

Used by the mesh steps (mesh_progress.py), Convert Mesh (mesh_fit.py), patterns
(pattern_progress.py) and Save (save_progress.py). While it is up nothing else in Fission 180
takes clicks or keys (it is modal), so the design cannot be changed under the work. What is typed
meanwhile works when the work is done, unless it was stopped (typed_ahead.py).

Esc and a click on Cancel stop the work (cancelled()); a window without Cancel stays up on Esc. This
is why it has a filter of its own (_Stops): while a design is worked out FreeCAD's own progress
bar watches every key and click of the program. It answered Esc with its question "Do you
really wish to abort the current operation?" and could swallow the click. The filter is set
later than FreeCAD's, so it is asked first.
"""

import time

from . import busy, log, stood, typed_ahead
from .compat import QtCore, QtWidgets
from .i18n import tr


_UP = []  # the work going on now (ProgressWindows not closed yet), also before its window shows


def working():
    """True in the middle of a long piece of work. Qt's modal window keeps the desktop's clicks out of
    it; what does not come through Qt has to ask here first: VR's own menus and the Quest's Quit closed
    a design whose lattice was being worked out, and FreeCAD crashed (2026-12-23)."""
    return bool(_UP)


def stop_all():
    """Cancel, for all that is going on (what cannot be cancelled ends by itself)."""
    for window in list(_UP):
        try:
            if window.can_cancel and not window.dialog.wasCanceled():
                window.dialog.cancel()
        except Exception as exc:
            log("progress window: %s" % exc)


class _Stops(QtCore.QObject):
    """Esc and Cancel of `dialog`, before anything else sees them. `undo`: called when Ctrl+Z stops it (None: it does
    not)."""

    def __init__(self, dialog, can_cancel, undo=None):
        super().__init__()
        self.dialog = dialog
        self.can_cancel = can_cancel
        self.undo = undo
        QtWidgets.QApplication.instance().installEventFilter(self)

    def _stop(self):
        if self.can_cancel and not self.dialog.wasCanceled():
            self.dialog.cancel()

    def _is_undo(self, kind, event):
        from .ai import alive

        return QtWidgets.QApplication.activeModalWidget() is self.dialog and alive.is_undo(kind, event)

    def _on_button(self, event):
        spot = event.globalPosition().toPoint()
        return any(
            button.isVisible() and button.rect().contains(button.mapFromGlobal(spot))
            for button in self.dialog.findChildren(QtWidgets.QPushButton)
        )

    def eventFilter(self, _obj, event):
        try:
            kind = event.type()
            if kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
                if event.key() == QtCore.Qt.Key_Escape:
                    event.accept()
                    self._stop()
                    return True
                if self.undo is not None and self._is_undo(kind, event):
                    event.accept()
                    if not self.dialog.wasCanceled():
                        self.undo()
                        self._stop()
                    return True
            elif kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
                if event.button() == QtCore.Qt.LeftButton and self._on_button(event):
                    if kind == QtCore.QEvent.MouseButtonRelease:
                        self._stop()
                    return True
        except Exception as exc:
            log("progress window: %s" % exc)
        return False

    def remove(self):
        try:
            QtWidgets.QApplication.instance().removeEventFilter(self)
        except Exception:
            pass


class ProgressWindow:
    """`cancel`: the button's text, None: it cannot be stopped. `after_ms`: how long the work may
    take before the window shows (0: at once). `undo`: called when Ctrl+Z stops the work too."""

    def __init__(self, text, cancel=tr("Cancel"), name="Fission180Progress", after_ms=0, width=0, undo=None):
        import FreeCADGui as Gui

        self.main = Gui.getMainWindow()
        self.focus = QtWidgets.QApplication.focusWidget()  # it gets the keys back afterwards
        self.can_cancel = cancel is not None
        dialog = QtWidgets.QProgressDialog(self.main)
        dialog.setObjectName(name)
        dialog.setWindowTitle("Fission 180")  # no-tr
        dialog.setLabelText(text)
        if self.can_cancel:
            dialog.setCancelButtonText(cancel)
        else:
            dialog.setCancelButton(None)  # (an empty text leaves an empty button)
        dialog.setRange(0, 0)  # a busy bar until set() says how far
        dialog.setWindowModality(QtCore.Qt.ApplicationModal)
        # (Qt starts its own wait of 4 s with the dialog, and with a busy bar never this shorter one: pump() shows it)
        dialog.setMinimumDuration(after_ms)
        self.show_at = time.monotonic() + after_ms / 1000.0
        if width:
            dialog.setMinimumWidth(width)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        self.dialog = dialog
        typed_ahead.begin(dialog)
        self.stops = _Stops(dialog, self.can_cancel, undo)
        _UP.append(self)
        self.job = busy.begin(text)  # (busy's line says it until this window shows, and never with it)
        if not after_ms:
            dialog.show()
            busy.refresh()

    def tell(self, text):
        self.dialog.setLabelText(text)
        busy.reword(self.job, text)

    def set(self, fraction):
        """How far the work is, 0..1."""
        if self.dialog.maximum() != 1000:
            self.dialog.setRange(0, 1000)
        self.dialog.setValue(int(round(1000 * max(0.0, min(1.0, fraction)))))

    def pump(self, more=None):
        """The window drawn, its clicks and keys taken (at most 50 ms). `more`: called after each turn of Qt's loop, it
        says whether there may be another. (Where a timer is held back Qt has always something to do.)"""
        if self.dialog.isHidden() and time.monotonic() >= self.show_at and not self.dialog.wasCanceled():
            self.dialog.show()
            busy.refresh()
        # (before it shows nothing holds clicks and keys back: they wait in the queue)
        kinds = QtCore.QEventLoop.ExcludeUserInputEvents if self.dialog.isHidden() else QtCore.QEventLoop.AllEvents
        with stood.of(None):  # (what asks where a part stands asks for now, not for the step that is being computed)
            self._turn(kinds, more)

    def _turn(self, kinds, more):
        if more is None:
            QtWidgets.QApplication.processEvents(kinds, 50)
            return
        until = time.monotonic() + 0.05
        QtWidgets.QApplication.processEvents(kinds)
        while more() and time.monotonic() < until:
            QtWidgets.QApplication.processEvents(kinds)

    def cancelled(self):
        return self.can_cancel and self.dialog.wasCanceled()

    def close(self):
        if self in _UP:
            _UP.remove(self)
        self.stops.remove()
        stopped = self.cancelled()
        try:
            self.dialog.reset()
            self.dialog.close()
            self.dialog.deleteLater()
        except Exception:
            pass
        busy.end(self.job)
        try:
            # the main window takes the keys again (without this the next Ctrl+Z went nowhere
            # where no window manager hands the focus back)
            self.main.activateWindow()
            if self.focus is not None:
                self.focus.setFocus()
        except Exception:
            pass
        typed_ahead.over(self.dialog, stopped)
