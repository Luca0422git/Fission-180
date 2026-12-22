"""Qt compatibility. FreeCAD ships a `PySide` shim that maps to whichever Qt
binding it was built with (PySide6 in the 1.x series)."""

from PySide import QtCore, QtGui, QtWidgets  # noqa: F401

Signal = QtCore.Signal


def allow_big_pictures(limit_mb=1024):
    """Qt reads no picture that needs more than 256 MB of memory unless told (over about 60
    megapixels: "could not be read", 2026-12-22). limit_mb: about 260 megapixels."""
    try:
        if QtGui.QImageReader.allocationLimit() < limit_mb:
            QtGui.QImageReader.setAllocationLimit(limit_mb)
    except Exception:  # (an older Qt has no limit)
        pass
