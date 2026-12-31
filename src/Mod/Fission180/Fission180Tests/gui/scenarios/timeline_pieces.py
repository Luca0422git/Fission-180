# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the timeline does with a step that many others come after (Suppress, Unsuppress, Delete, a drag, the history
marker): these are computed a few at a time with the small window up (in_pieces_ui.operate), and Cancel takes the whole
of it back. Real clicks, drags and keys.

Each is done twice. First with Cancel in the middle (its button, Esc or Ctrl+Z): the design, the timeline and the Undo
list are as before, and a note says so. Then to the end: the design is another one, with one undo step, and Ctrl+Z
gives it back.

Suppress and Unsuppress by the step's menu; Delete by the key in the timeline, by the key in the 3D view and by the
menu of the browser (a sketch: its extrude fails, and what comes after that is computed one by one); the step dragged
on by three; the
marker dragged to the end over steps that a Stop in Compute All left waiting, which wait again after Cancel.
"""

import FreeCADGui as Gui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as tl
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
    undo_key,
    went_in_pieces,
)
from Fission180Tests.headless.finish_pieces_check import differ, state
from PySide6 import QtCore

STEP = "Stud0"  # the step it is done with
KEYS = {"its button": stop_button, "Esc": esc, "Ctrl+Z": undo_key}


def title(name):
    return next(i.display for i in tl.tl().items() if i.name == name)


def row():
    """The timeline: its steps in order and how each stands."""
    from fission180 import timeline_ops

    return [(i.name, i.state, i.status, i.suppressed) for i in timeline_ops.timeline(design()).items]


# -- what a person does -----------------------------------------------------------------------------------
def suppress():
    tl.menu(title(STEP), "Suppress Features")


def unsuppress():
    tl.menu(title(STEP), "Unsuppress Features")


def delete_in_timeline():
    tl.click(title(STEP))
    h.keyboard(QtCore.Qt.Key_Delete)


def delete_in_view():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(design().Name, STEP)
    h.press(QtCore.Qt.Key_Delete)


def delete_in_browser():
    tl.row_menu(design().getObject(STEP + "Sketch").Label, "Delete")


def drag_on():
    tl.drag_step(title(STEP), before_title=title("Stud4Sketch"))


def marker_to_end():
    tl.drag_marker(to_end=True)


# -- each of them -----------------------------------------------------------------------------------------
def trial(name, do, words, key):
    """The steps of the scenario for one of them."""

    def cancelled():
        s.update(before=state(design()), row=row(), undo=list(design().UndoNames))
        cut_small(KEYS[key])
        do()

    def is_as_before():
        as_usual()
        path, seen, computed = "%s, %s" % (name, key), s["seen"], s["watch"].computed
        went_in_pieces(path, words)
        h.check("%s: it ended at the next step" % path, "ended" in seen and seen["points"] == 5, seen["points"])
        # (the extrude without its sketch had failed: it is computed once for that)
        steps = [n for n in computed[seen.get("ended", 0) :] if n.startswith("Stud") and n != STEP]
        h.check("%s ... and no step is computed after it" % path, not steps, steps)
        the_same("%s: the design is as before" % path, s["before"])
        others = [pair for pair in zip(s["row"], row()) if pair[0] != pair[1]]
        h.check("%s: the timeline is as before" % path, len(row()) == len(s["row"]) and not others, others[:3])
        shown = [i.name for i in tl.tl().items()]
        h.check("%s ... as it shows it" % path, shown == [at[0] for at in s["row"]], shown[:8])
        h.check("%s: no undo step more" % path, list(design().UndoNames) == s["undo"], design().UndoNames)
        h.check("%s: a note says so" % path, told().startswith("Cancelled. The design is as it was"), told())
        none_waits(path)

    def to_the_end():
        cut_small()
        do()

    def is_done():
        as_usual()
        went_in_pieces(name, words)
        h.check("%s: the last step is computed" % name, LAST in s["watch"].computed, s["watch"].computed[-5:])
        h.check("%s: the design is another one" % name, state(design()) != s["before"])
        h.check("%s: one undo step" % name, len(design().UndoNames) == len(s["undo"]) + 1, design().UndoNames)
        none_waits(name)

    cancelled.done = lambda: s["seen"]["points"] and calm() and told() != "None"
    cancelled.done_what = "the note of the Cancel"
    to_the_end.done = lambda: s["seen"]["points"] and calm() and list(design().UndoNames) != s["undo"]
    to_the_end.done_what = "%s to be done" % name
    for step in (cancelled, is_as_before, to_the_end, is_done):
        step.__name__ = "%s_%s" % (name.lower().replace(" ", "_"), step.__name__)
    return [cancelled, is_as_before, to_the_end, is_done]


def ctrl_z():
    h.keyboard(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


ctrl_z.done = lambda: list(design().UndoNames) == s["undo"] and calm()
ctrl_z.done_what = "the change to be taken back"


def as_before():
    the_same("Ctrl+Z gives the design as before", s["before"])
    none_waits("Ctrl+Z")


def as_at_the_start():
    the_same("Unsuppress gives the design of the start", s["start"])


def keep_start():
    s["start"] = state(design())


# -- the marker ----------------------------------------------------------------------------------------------
def marker_back():
    tl.drag_marker(before_title=title("Stud1Sketch"))


marker_back.done = lambda: any(i.state == "rolled_back" for i in tl.tl().items()) and calm()
marker_back.done_what = "the marker"


def stop_compute_all():
    cut_small(stop_button)
    h.keyboard(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)


stop_compute_all.done = lambda: told() != "None" and calm()
stop_compute_all.done_what = "the note of the Stop"


def marker_on():
    from fission180 import in_pieces

    as_usual()
    h.check("Compute All stopped at the marker: the rest waits", in_pieces.stopped(design()))
    s.update(before=state(design()), row=row(), undo=list(design().UndoNames))
    cut_small(stop_button)
    marker_to_end()


marker_on.done = lambda: s["seen"]["points"] and calm() and told() != "None"
marker_on.done_what = "the note of the Cancel"


def marker_is_back():
    from fission180 import in_pieces

    as_usual()
    went_in_pieces("Marker, its button", "Moving the history marker")
    h.check("Marker, its button: a note says so", told().startswith("Cancelled. The design is as it was"), told())
    the_same("Marker, its button: the design is as before", s["before"])
    h.check("Marker, its button: it stands where it stood", row() == s["row"], row()[:6])
    h.check("Marker, its button: no undo step more", list(design().UndoNames) == s["undo"], design().UndoNames)
    h.check("Marker, its button: what the Stop left waits", in_pieces.stopped(design()))


def marker_on_again():
    cut_small()
    marker_to_end()


marker_on_again.done = lambda: s["seen"]["points"] and calm() and list(design().UndoNames) != s["undo"]
marker_on_again.done_what = "the marker at the end"


def marker_is_at_the_end():
    as_usual()
    went_in_pieces("Marker", "Moving the history marker")
    now = {name: at for name, at in state(design()).items() if name in s["start"]}  # (the design's notes are new)
    h.check("Marker: the design of the start", now == s["start"], differ(s["start"], now))
    h.check("Marker: all steps are before it", not [i for i in tl.tl().items() if i.state != "done"])
    none_waits("Marker")


name_of = "Extrude 2"  # (the step STEP, as the timeline calls it)
h.run(
    "timeline_pieces",
    [start, keep_start,
     *trial("Move", drag_on, "Moving " + name_of, "its button"), ctrl_z, as_before,
     *trial("Delete", delete_in_timeline, "Deleting " + name_of, "Esc"), ctrl_z, as_before,
     *trial("Delete in the view", delete_in_view, "Deleting ", "Ctrl+Z"), ctrl_z, as_before,
     *trial("Delete in the browser", delete_in_browser, "Deleting ", "its button"), ctrl_z, as_before,
     *trial("Suppress", suppress, "Suppressing " + name_of, "its button"),
     *trial("Unsuppress", unsuppress, "Unsuppressing " + name_of, "Esc"), as_at_the_start,
     marker_back, stop_compute_all, marker_on, marker_is_back, marker_on_again, marker_is_at_the_end, end],
    paced_by="state",
)  # fmt: skip
