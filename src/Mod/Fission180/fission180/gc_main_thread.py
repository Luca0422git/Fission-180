# SPDX-License-Identifier: LGPL-2.1-or-later
"""Python's garbage collector runs on the window's thread only.

Python collects reference loops in whichever thread allocates when a threshold is reached.
When that is a worker thread (Home's file look-ups, a network folder's look, an update check)
and the garbage holds a PySide object whose signal connection is still live, the worker
disconnects it: Qt's connection lock is taken on the worker, which then waits for Python's
lock, while the window's thread holds Python's lock and waits for Qt's to connect a new label.
FreeCAD froze for good (CI surface4_presspull, 2026-12-18; gdb showed the window's thread in
QObject::connect making a QLabel, a worker thread in QObject::disconnect called from the
collector's weak-reference callbacks).

The usual cure for Qt applications in Python (pyqtgraph's GarbageCollector does the same):
automatic collection off, and the window's thread collects on a timer, generation by
generation as Python would have. Loops of references made during a long step on the window's
thread wait for the next tick (a second after it ends); everything else is freed at once by
reference counting, as before.
"""

import gc

INTERVAL_MS = 1000
_state = {"timer": None, "threshold": None, "collections": 0, "re_disabled": 0}


def check(collector=None):
    """One tick: collect the generations Python would have collected by now (their counts
    past their thresholds). Returns the generations collected. collector: Python's gc module
    (tests give a stand-in)."""
    collector = collector or gc
    if collector.isenabled():
        # (something turned automatic collection on again: off, so it stays on this thread)
        collector.disable()
        _state["re_disabled"] += 1
    threshold = _state["threshold"] or collector.get_threshold()
    counts = collector.get_count()
    done = []
    for generation in range(3):
        if threshold[generation] <= 0 or counts[generation] <= threshold[generation]:
            break
        done.append(generation)
    if done:
        collector.collect(done[-1])  # (a generation is collected with the younger ones)
        _state["collections"] += 1
    return done


def _tick():
    try:
        check()
    except Exception:  # never out of a timer
        pass


def install():
    """Once FreeCAD's window runs (InitGui.py). True when collection is on this thread now.
    Never raises; nothing happens without a window (FreeCAD without its GUI has no worker
    threads of Fission 180's)."""
    try:
        if _state["timer"] is not None:
            return True
        from PySide import QtCore, QtWidgets

        app = QtWidgets.QApplication.instance()
        if app is None:
            return False
        _state["threshold"] = gc.get_threshold()
        timer = QtCore.QTimer(app)
        timer.setObjectName("Fission180GarbageCollector")
        timer.timeout.connect(_tick)
        timer.start(INTERVAL_MS)
        _state["timer"] = timer
        gc.disable()
        return True
    except Exception as exc:
        try:
            from . import log

            log("garbage collection stays automatic: %s" % exc)
        except Exception:
            pass
        return False


def installed():
    return _state["timer"] is not None and not gc.isenabled()
