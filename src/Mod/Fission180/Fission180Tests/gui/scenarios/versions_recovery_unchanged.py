# SPDX-License-Identifier: LGPL-2.1-or-later
"""Recovery copies of unchanged designs are not written again (versions_ui.Recovery,
Fission 180 speed with big designs; review finding F2, 2026-10-22).

Writing a recovery copy of a big design freezes the window for seconds, so a design that did
not change since its last copy is skipped. Writing one design's copy moved the change counter
(doc_epoch) that the other designs' copies compare with, so with two changed designs open
every tick rewrote both. The recovery timer is stopped and the ticks are made by hand:
1. one changed design: the first tick writes it, the second writes nothing;
2. a second changed design: the next tick writes it, the two ticks after it write nothing;
3. a real change to the first design: the next tick writes its copy again (at least it);
4. a design whose copy takes long gets it when something the person waited for has ended;
5. FreeCAD's own autosave, set going at every start, writes nothing beside them; it does when
   Fission 180 is off.
"""

import os
import time

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

S = {}


def rec():
    from fission180 import versions_ui

    return versions_ui.recovery()


def make(name):
    from Fission180Tests.golden.builder import Builder
    from fission180 import versions_ui

    doc = App.newDocument(name)
    b = Builder(doc)
    b.run({"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 30]}]})
    b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
    doc.recompute()
    versions_ui.set_modified(doc, True)
    S["pad_" + name] = b.objects["e1"]
    return doc


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    rec().timer.stop()  # the ticks are made by hand below
    S["a"] = make("RecUnchangedA")


def tick(tag):
    def step():
        from fission180 import doc_epoch

        r = rec()
        before = r.written
        n = r.save_all(forced=False)
        print(
            "[Fission 180] recovery tick %s: wrote %s (written %d -> %d), epoch %d"
            % (tag, n, before, r.written, doc_epoch.value()),
            flush=True,
        )
        S[tag] = r.written - before

    step.__name__ = "tick_" + tag
    return step


def one_checks():
    h.check("one design: the first tick writes it", S["one_1"] == 1, S["one_1"])
    h.check("one design: unchanged, the second tick writes nothing", S["one_2"] == 0, S["one_2"])


def second():
    S["b"] = make("RecUnchangedB")


def two_checks():
    h.check("two designs: the first tick writes the new one", S["two_1"] >= 1, S["two_1"])
    h.check("two designs: unchanged, the next tick writes nothing", S["two_2"] == 0, S["two_2"])
    h.check("two designs: unchanged, the tick after writes nothing", S["two_3"] == 0, S["two_3"])


def change_a():
    doc = S["a"]
    pad = S["pad_RecUnchangedA"]
    doc.openTransaction("taller")
    pad.Length = 15
    doc.recompute()
    doc.commitTransaction()


def changed_checks():
    h.check("a real change: the next tick writes the copy again", S["changed_1"] >= 1, S["changed_1"])
    h.check("after it, unchanged again: nothing written", S["changed_2"] == 0, S["changed_2"])


def long_work():
    """The interval is taken to be over far enough; the work began 5 s ago."""
    from fission180 import busy, recovery_core

    change_a()
    r = rec()
    # (below 0: Qt sets so long a timer to the full second, so up to half a second MORE may be left of it than all)
    S["early"], recovery_core.EARLY = recovery_core.EARLY, -1.0
    r._took[S["a"].Name] = 3.0
    r.timer.start(10**8)
    S["written"] = r.written
    job = busy._begin("Working", since=time.monotonic() - 5)
    busy._end(job)
    h.wait_for(lambda: rec().written > S["written"], "the copy after long work")


def long_work_checks():
    from fission180 import recovery_core

    r = rec()
    r.timer.stop()
    recovery_core.EARLY = S["early"]
    # (at least this one: a change in one design makes the copies of all count as old, and the second is put in its place
    # a moment after the first)
    new = r.written - S["written"]
    h.check("work ended: a copy that takes long is written then", new in (1, 2) and r._unchanged_since_copy(S["a"]), new)


def freecads_own():
    """Its timer for this design, run out by hand (it takes 15 minutes)."""
    from fission180 import versions_ui
    from fission180.compat import QtCore, QtWidgets

    saver = [c for c in QtWidgets.QApplication.instance().children() if c.metaObject().className() == "Gui::AutoSaver"][0]
    timers = QtCore.QAbstractEventDispatcher.instance().registeredTimers(saver)
    h.check("FreeCAD's autosave waits for these designs", len(timers) >= 2, len(timers))
    file = os.path.join(S["a"].TransientDir, "fc_recovery_file.fcstd")

    def run_out():
        for timer in timers:
            QtCore.QCoreApplication.sendEvent(saver, QtCore.QTimerEvent(timer.timerId))
        return os.path.exists(file)

    h.check("... and writes none while Fission 180 is on", not run_out(), file)
    versions_ui._state["on"] = False
    try:
        h.check("... and does when it is off", run_out(), file)
    finally:
        versions_ui._state["on"] = True


def cleanup():
    from fission180 import versions

    r = rec()
    for entry in versions.list_recovery(r.folder):
        try:
            versions.discard_recovery(r.folder, entry["key"])
        except Exception:
            pass
    for name in ("RecUnchangedA", "RecUnchangedB"):
        try:
            App.closeDocument(name)
        except Exception:
            pass
    r.start()


h.run(
    "versions_recovery_unchanged",
    [
        setup,
        tick("one_1"),
        tick("one_2"),
        one_checks,
        second,
        tick("two_1"),
        tick("two_2"),
        tick("two_3"),
        two_checks,
        change_a,
        tick("changed_1"),
        tick("changed_2"),
        changed_checks,
        long_work,
        long_work_checks,
        freecads_own,
        cleanup,
    ],
    paced_by="state",
)
