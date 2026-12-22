# SPDX-License-Identifier: LGPL-2.1-or-later
"""The memory a big mesh needed only for a moment goes back to the computer.

What is freed stays with the program: glibc keeps blocks of up to 32 MB for the next time, and a
design with a mesh of a million triangles left 300 to 480 MB behind when it was closed, and up to
200 MB after the first picture. malloc_trim hands them back (5 to 30 ms). Windows returns blocks
that big by itself, so there is nothing to do there.

soon() is asked after such work; it is done once the program has been quiet for a moment.
"""

from . import log

WAIT_MS = 1200
STATE = {"armed": False, "big": False, "done": 0}


def _trim():
    """glibc's malloc_trim, or None where there is none (Windows, macOS)."""
    if "trim" not in STATE:
        try:
            import ctypes

            STATE["trim"] = ctypes.CDLL(None).malloc_trim
        except Exception:  # (no such library or name on this system)
            STATE["trim"] = None
    return STATE["trim"]


def now():
    """Gives back what is free. True when this system can."""
    STATE["armed"] = False
    try:
        trim = _trim()
        if trim is None:
            return False
        trim(0)
        STATE["done"] += 1
        return True
    except Exception as exc:
        log("memory: %s" % exc)
        return False


def soon():
    """Work on a big mesh is done: now() in a moment (once, however often it is asked)."""
    STATE["big"] = True
    if STATE["armed"] or _trim() is None:
        return
    try:
        import FreeCAD as App

        from .compat import QtCore

        if not App.GuiUp or QtCore.QCoreApplication.instance() is None:
            return
        STATE["armed"] = True
        QtCore.QTimer.singleShot(WAIT_MS, now)
    except Exception as exc:
        STATE["armed"] = False
        log("memory: %s" % exc)


def design_closed():
    """A design is closed: asked for when there was a big mesh in this session."""
    if STATE["big"]:
        soon()
