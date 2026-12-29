# SPDX-License-Identifier: LGPL-2.1-or-later
"""The safety copies before an AI's call (fission180/ai/window_safe.py), in real FreeCAD without a
window: what is copied when, after a slow copy, and after one that was refused; and what a program
that takes over says when there was no copy. Run by Fission180Tests/unit/test_ai_window_safe_freecad.py."""

import os
import tempfile
from unittest import mock

import FreeCAD as App

_done = [0]


def check(ok, what):
    _done[0] += 1
    print("window safe %s: %s" % ("ok" if ok else "BAD", what), flush=True)


def kinds(journal, folder):
    return [r["k"] for r in journal.rows(folder) if r["k"] in ("base", "gap")]


def main():
    from fission180 import design_save
    from fission180.ai import journal, recorder, window_safe

    root = tempfile.mkdtemp(prefix="fission180-safe-")
    os.environ["FISSION180_AI_SESSIONS"] = root
    clock = [1000.0]
    took = [0.1]
    real = recorder.save_copies

    def slow_copies(must=False, write=None):
        clock[0] += took[0]
        return real(must=must, write=write)

    fakes = (
        mock.patch.object(window_safe, "_touch", lambda: None),
        mock.patch.object(window_safe, "_nurse", lambda: None),
        mock.patch.object(window_safe, "_window", lambda consent: {"consent": consent}),
        mock.patch.object(window_safe.time, "monotonic", lambda: clock[0]),
        mock.patch.object(recorder, "save_copies", slow_copies),
    )
    for fake in fakes:
        fake.start()
    try:
        doc = App.newDocument("Safe")
        doc.UndoMode = 1

        def by_hand(name):
            doc.openTransaction(name)
            doc.addObject("Part::Box", name)
            doc.commitTransaction()
            doc.recompute()

        def call():
            window_safe.before("rename", "a-1", True)
            covered = window_safe._state["covered"]
            window_safe.after()
            return covered

        by_hand("One")
        check(call(), "the person's step is copied before the AI's call")
        folder = recorder.folder()
        check(kinds(journal, folder) == ["base"], "once: %s" % kinds(journal, folder))
        copy = [r for r in journal.rows(folder) if r["k"] == "base"][-1]["copies"][0]["copy"]
        check(design_save.whole(copy) and not design_save._is_packed(copy), "a whole file, no time spent on packing it")
        check(call() and kinds(journal, folder) == ["base"], "nothing new: no second copy")
        took[0] = 4.0
        by_hand("Two")
        check(call(), "a slow copy counts too")
        by_hand("Three")
        check(not call(), "right after it there is none: the call cannot be stopped from outside")
        check(kinds(journal, folder)[-1] == "gap", "... and what was before it is no use")
        check(not call() and kinds(journal, folder).count("gap") == 1, "... written down once")
        base, calls, undo = journal.plan(journal.rows(folder))
        check((base, calls, undo) == (None, [], False), "nothing to start from")
        back = recorder.restore(folder, None)
        check(back["stopped_at"] == journal.NO_COPIES, "a new program says so: %s" % back)
        check("did not come back" in journal.not_back_text(back["stopped_at"]), "in words")
        took[0] = 0.1
        clock[0] += 20 * 4.0 - 1
        check(not call(), "still none shortly before the rest is over (20 times the 4 s it took)")
        clock[0] += 2.0
        check(call(), "after it there is a copy again, with nothing new done")
        check(kinds(journal, folder)[-1] == "base", "... %s" % kinds(journal, folder))
        by_hand("Four")
        check(call(), "and from then on as before")
        App.closeDocument(doc.Name)
        back = recorder.restore(folder, None)
        found = [o.Name for d in App.listDocuments().values() for o in d.Objects]
        check(found == ["One", "Two", "Three", "Four"], "all of it comes back: %s" % found)
        check(not back["stopped_at"], "... and that is said: %s" % back)
    finally:
        for fake in fakes:
            fake.stop()
        recorder.stop()
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("window safe done %d" % _done[0], flush=True)
