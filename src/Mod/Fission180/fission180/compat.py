"""Qt compatibility. FreeCAD ships a `PySide` shim that maps to whichever Qt
binding it was built with (PySide6 in the 1.x series)."""

import os
import sys

from PySide import QtCore, QtGui, QtWidgets  # noqa: F401

Signal = QtCore.Signal
_APP = []  # (the Qt application running_qt started: Qt needs it kept)


def running_qt():
    """The running Qt application. Without a window (headless) there is none: one that shows nothing
    is started, and kept. Always one that has fonts and pictures: Qt takes one application per run,
    and a QCoreApplication started for a drawing's events left the AI's pictures of a circuit without
    texts for the rest of the run (2026-12-24)."""
    app = QtCore.QCoreApplication.instance()
    if app is None:
        before = os.environ.get("QT_QPA_PLATFORM")
        if sys.platform.startswith("linux"):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
        try:
            app = QtGui.QGuiApplication(["fission180"])
        finally:  # (a program started from here may have a window)
            if before is None:
                os.environ.pop("QT_QPA_PLATFORM", None)
            else:
                os.environ["QT_QPA_PLATFORM"] = before
        _APP.append(app)
    return app


def allow_big_pictures(limit_mb=1024):
    """Qt reads no picture that needs more than 256 MB of memory unless told (over about 60
    megapixels: "could not be read", 2026-12-22). limit_mb: about 260 megapixels."""
    try:
        if QtGui.QImageReader.allocationLimit() < limit_mb:
            QtGui.QImageReader.setAllocationLimit(limit_mb)
    except Exception:  # (an older Qt has no limit)
        pass
