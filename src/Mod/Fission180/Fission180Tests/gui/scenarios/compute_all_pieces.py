# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compute All and Change Parameters in a long timeline: the steps are computed a few at a time with the small window up
(in_pieces_ui.operate), and Stop leaves the rest waiting. Real keys and clicks.

Path 1: Ctrl+B: the small window says how far it is, the design is the same one, and the note says that all is computed.
Path 2: Ctrl+B and Stop by its button: a note says so, no summary, the rest waits and nothing computes it by itself.
  Ctrl+B once more computes all.
Path 3: MODIFY > Change Parameters, the height of the first step typed in its cell, Esc in the middle: the dialog stays
  open and says that it was stopped, the value is the new one, the rest waits. OK closes the dialog and the rest still
  waits. Ctrl+Z gives the design as before.
Path 4: the same with the Stop button. Path 5: the same to the end: one undo step.
"""

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w
from Fission180Tests.gui.pieces_steps import (
    LAST,
    as_usual,
    calm,
    cut_small,
    design,
    end,
    esc,
    none_waits,
    s,
    start,
    stop_button,
    the_same,
    told,
    went_in_pieces,
)
from Fission180Tests.headless.finish_pieces_check import differ, state
from PySide6 import QtCore, QtTest, QtWidgets


def dialog():
    from fission180 import parameters_ui

    found = parameters_ui.ParametersDialog.last
    return found if found is not None and found.isVisible() else None


def summary():
    from fission180 import compute_ui

    return compute_ui._state["dialog"]


def rest_waits(path):
    """After a Stop, once everything has come to rest."""
    from fission180 import in_pieces

    seen, computed, waiting, now = s["seen"], s["watch"].computed, in_pieces.waiting(design()), state(design())
    h.check("%s: it ended at the next step" % path, "ended" in seen and seen["points"] == 5, seen["points"])
    h.check("%s ... and nothing is computed after it" % path, len(computed) == seen["ended"], computed[seen["ended"] :])
    h.check("%s: the last steps wait" % path, LAST in waiting and in_pieces.stopped(design()), waiting)
    old = all(now[name] == s["start"][name] for name in waiting)
    h.check("%s ... with their old shape" % path, old, differ(s["start"], now))


# -- Compute All ----------------------------------------------------------------------------------------
def compute_all():
    s.update(start=state(design()), undo=list(design().UndoNames))
    cut_small()
    h.keyboard(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)


compute_all.done = lambda: calm() and told() != "None"
compute_all.done_what = "the note of Compute All"


def p1():
    as_usual()
    went_in_pieces("P1", "Computing all steps")
    h.check("P1: all is computed", LAST in s["watch"].computed and told().endswith("all computed."), told())
    the_same("P1: the design is the same", s["start"])
    h.check("P1: no undo step more", list(design().UndoNames) == s["undo"], design().UndoNames)
    none_waits("P1")


def compute_all_stopped():
    cut_small(stop_button)
    h.keyboard(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)


compute_all_stopped.done = compute_all.done
compute_all_stopped.done_what = "the note of the Stop"


def p2():
    as_usual()
    went_in_pieces("P2 Stop", "Computing all steps")
    rest_waits("P2 Stop")
    h.check("P2: a note says so", told().startswith("Compute All was stopped"), told())
    h.check("P2: no summary", summary() is None)


def compute_all_again():
    from fission180 import commands

    commands._TOLD["msg"] = None
    h.keyboard(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)


compute_all_again.done = compute_all.done
compute_all_again.done_what = compute_all.done_what


def p2_again():
    none_waits("P2 Ctrl+B again")
    the_same("P2: the design is the same", s["start"])


# -- Change Parameters ------------------------------------------------------------------------------------
def open_parameters():
    si.menu_item("MODIFY", "Change Parameters")


open_parameters.done = lambda: dialog() is not None
open_parameters.done_what = "Change Parameters"


def _height_cell():
    """The cell with the first step's height (its Expression)."""
    tree, owner = dialog().model, design().getObject("Base").Label
    group = next(g for g in map(tree.topLevelItem, range(tree.topLevelItemCount())) if g.text(0) == owner)
    group.setExpanded(True)
    rows = map(group.child, range(group.childCount()))
    item = next(i for i in rows if (i.data(0, QtCore.Qt.UserRole) or {}).get("label") == "Distance")
    tree.scrollToItem(item)
    rect = tree.visualItemRect(item)
    return QtCore.QPoint(tree.header().sectionViewportPosition(2) + 15, rect.center().y())


def type_height(end=None):
    tree = dialog().model
    w.double_click(tree.viewport(), _height_cell())
    editor = next((e for e in tree.findChildren(QtWidgets.QLineEdit) if e.isVisible()), None)
    h.check("the cell takes the keyboard", editor is not None)
    cut_small(end)
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editor, "8")
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)


def typer(name, end=None):
    def type_it():
        type_height(end)

    type_it.__name__, type_it.done, type_it.done_what = name, lambda: s["seen"]["points"] and calm(), "the value"
    return type_it


def typed(path):
    went_in_pieces(path, "Building the steps after the change", in_dialog=True)
    h.check("%s: the dialog is still open" % path, dialog() is not None)
    height = design().getObject("Base").Length.Value
    h.check("%s: the value is the new one" % path, height == 8.0, height)


def ok():
    box = dialog().findChild(QtWidgets.QDialogButtonBox)
    w.click(box.button(QtWidgets.QDialogButtonBox.Ok))


ok.done = lambda: dialog() is None and calm()
ok.done_what = "the dialog to close"


def stopped_step(path):
    def check():
        typed(path)
        rest_waits(path)
        said = dialog().message.text()
        h.check("%s: the dialog says so" % path, said.startswith("Stopped.") and told() == "None", (said, told()))

    check.__name__ = "stopped"
    return check


def closed_step(path):
    def check():
        as_usual()
        rest_waits(path + ", OK")
        h.check("%s, OK: one undo step" % path, len(design().UndoNames) == len(s["undo"]) + 1, design().UndoNames)

    check.__name__ = "closed"
    return check


def ctrl_z():
    h.keyboard(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


ctrl_z.done = lambda: list(design().UndoNames) == s["undo"] and calm()
ctrl_z.done_what = "the change to be taken back"


def as_before():
    the_same("Ctrl+Z gives the design as before", s["start"])
    none_waits("Ctrl+Z")


def p5():
    typed("P5")
    h.check("P5: all is computed", LAST in s["watch"].computed and not dialog().message.text(), dialog().message.text())
    none_waits("P5")


def p5_closed():
    as_usual()
    now = state(design())
    h.check("P5: the steps after it are others", now[LAST] != s["start"][LAST], now[LAST])
    h.check("P5: one undo step", len(design().UndoNames) == len(s["undo"]) + 1, design().UndoNames)


h.run(
    "compute_all_pieces",
    [start, compute_all, p1, compute_all_stopped, p2, compute_all_again, p2_again,
     open_parameters, typer("type_and_esc", esc), stopped_step("P3 Esc"), ok, closed_step("P3"), ctrl_z, as_before,
     open_parameters, typer("type_and_stop", stop_button), stopped_step("P4 Stop"), ok, closed_step("P4"), ctrl_z,
     as_before,
     open_parameters, typer("type"), p5, ok, p5_closed, ctrl_z, as_before, end],
    paced_by="state",
)  # fmt: skip
