# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long timeline whose steps are computed a few at a time (in_pieces_ui.operate), for the scenarios compute_all_pieces
and timeline_pieces: the design, each step a piece of its own, and the button of the small window pressed in the middle.
"""

import FreeCAD as App
from Fission180Tests.gui import harness as h
from Fission180Tests.headless.finish_pieces_check import differ, state
from Fission180Tests.headless.look_cost_check import _stacked
from PySide6 import QtCore, QtTest, QtWidgets

s = {}
LAST = "Stud15"  # the last step of the timeline


def design():
    return App.getDocument(s["doc"])


def calm():
    from fission180 import in_pieces, turns, typed_ahead

    return not turns.waiting() and not in_pieces.going() and not typed_ahead.waiting()


def told():
    from fission180 import commands

    return str(commands._TOLD["msg"])


class Steps:
    def __init__(self):
        self.computed = []

    def slotRecomputedObject(self, obj):
        self.computed.append(obj.Name)


def stop_button(window):
    button = next(b for b in window.findChildren(QtWidgets.QPushButton) if b.isVisible())
    pos = button.mapTo(window, button.rect().center())
    QtTest.QTest.mouseClick(window.windowHandle(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


def esc(window):
    QtTest.QTest.keyClick(window.windowHandle(), QtCore.Qt.Key_Escape)


def undo_key(window):
    QtTest.QTest.keyClick(window.windowHandle(), QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def cut_small(end=None):
    """From now on each step is a piece of its own and the small window is up at once; end(window): what is done to it
    at the fifth point between two."""
    from fission180 import commands, in_pieces, in_pieces_ui

    seen, watch = {"points": 0, "shown": [], "words": [], "on top": [], "pointer": set()}, Steps()

    def between(job, _done, _total):
        window = job.dialog
        seen["points"] += 1
        seen["shown"].append(window.isVisible())
        seen["words"].append(window.labelText())
        seen["on top"].append(QtWidgets.QApplication.activeModalWidget() is window)
        pointer = QtWidgets.QApplication.overrideCursor()
        seen["pointer"].add(None if pointer is None else pointer.shape())
        if seen["points"] == 5 and end is not None:
            end(window)
            seen["ended"] = len(watch.computed)

    s.update(seen=seen, watch=watch, kept=(in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS))
    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS, in_pieces_ui.ON_SAFE_POINT = 1, 0.0, 0, between
    commands._TOLD["msg"] = None
    App.addDocumentObserver(watch)


def as_usual():
    from fission180 import in_pieces, in_pieces_ui

    App.removeDocumentObserver(s["watch"])
    in_pieces_ui.ON_SAFE_POINT = None
    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS = s["kept"]


def went_in_pieces(path, words, in_dialog=False):
    seen = s["seen"]
    h.check("%s: the window was looked at between the steps" % path, seen["points"] >= 5, seen["points"])
    h.check("%s: the small window was up, over all others" % path, all(seen["shown"][1:]) and all(seen["on top"][1:]),
            (seen["shown"], seen["on top"]))  # fmt: skip
    h.check("%s ... and says how far it is" % path, seen["words"][-1].startswith(words) and " of " in seen["words"][-1],
            seen["words"][-1:])  # fmt: skip
    clicks = QtCore.Qt.WaitCursor not in seen["pointer"]
    h.check("%s: the pointer looks as if its button can be clicked" % path, clicks, seen["pointer"])
    left = App.getActiveTransaction() or design().HasPendingTransaction
    h.check("%s: no undo step is left open" % path, in_dialog or not left, left)


def the_same(path, wanted):
    now = state(design())
    h.check(path, now == wanted, differ(wanted, now))


def none_waits(path):
    from fission180 import in_pieces

    waiting = in_pieces.waiting(design())
    h.check("%s: nothing waits" % path, not waiting and not in_pieces.stopped(design()), waiting)


def start():
    from fission180 import components, recovery_core

    s["slow"], recovery_core.SLOW = recovery_core.SLOW, 1e9  # (one that took long waits for a pause)
    doc, _first, _joint = _stacked(16)
    components.keep_root_origin(doc)
    s["doc"] = doc.Name
    App.setActiveDocument(doc.Name)
    h.fit()


def start_done():
    from fission180 import timeline_ui

    return calm() and any(b.item.name == LAST for b in timeline_ui.widget()._buttons)


start.done = start_done
start.done_what = "the design's steps in the timeline"


def end():
    from fission180 import recovery_core

    recovery_core.SLOW = s["slow"]
    App.closeDocument(s["doc"])
