# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app changes an early step, the steps after it are computed one by one (ai/compute.py), and between two of
them the window lives: what comes due or is clicked while the design is half computed.

At every safe point a different thing happens, in this order: the timers of the recovery copy, the timeline and the
browser are due, and stay due to the end; the recovery copy is asked for without its timer (the person went to another
program, a long work ended); the timeline and the browser are read anew; a step in the timeline is clicked, then
double-clicked, the view is turned, Delete is pressed. (The same click and the same turn first without an AI call:
there they do select the step and turn the view.)

Path 1, the change goes through: nothing of it reached the design (no copy written, no timer ran, no undo step but the
  AI's own, no dialog, the selection and the camera as before), and the answer, the design and the Undo list are those
  of the same change computed in one go.
Path 2, Stop's button in the middle, and Path 3, Ctrl+Z in the middle: the design and the Undo list as before.
After each the copy that was due is written, and the design in it is the whole one.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from Fission180Tests.gui import harness as h
from Fission180Tests.headless.look_cost_check import _other, _stacked
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

s = {}
NONE = QtCore.Qt.NoModifier
LEFT = QtCore.Qt.LeftButton


def call(tool, **args):
    from fission180.ai import bridge

    try:
        return bridge.call(tool, args, from_chat=True)
    except Exception as exc:
        return {"text": "raised %s" % exc, "is_error": True}


def design():
    return App.getDocument(s["doc"])


def shapes(doc):
    out = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and shape.Solids:  # (FreeCAD's planes have no end)
            box = shape.BoundBox
            sides = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            sizes = (shape.Volume, shape.Area) + sides
            out[obj.Name] = (len(shape.Faces),) + tuple(round(v, 5) + 0.0 for v in sizes)
    return out


def state():
    doc = design()
    out, facts = {}, shapes(doc)
    for obj in doc.Objects:  # ("Expanded": its row in the browser is open)
        said = tuple(word for word in obj.State if word != "Expanded")
        out[obj.Name] = said, str(getattr(obj, "Placement", ""))
    return {name: (rest, facts.get(name)) for name, rest in out.items()}


def camera():
    return tuple(round(v, 6) for v in Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)


def picked():
    return [(x.ObjectName, tuple(x.SubElementNames)) for x in Gui.Selection.getSelectionEx()]


def recovery():
    from fission180 import versions_ui

    return versions_ui.recovery()


# -- what a person does, handed to the window as the window system does it ------------------------
def _at(widget, point=None):
    window = widget.window()
    return window.windowHandle(), widget.mapTo(window, point or widget.rect().center())


def click_step(double=False):
    from fission180 import timeline_ui

    button = next(b for b in timeline_ui.widget()._buttons if b.item.name == s["step"])
    window, pos = _at(button)
    (QtTest.QTest.mouseDClick if double else QtTest.QTest.mouseClick)(window, LEFT, NONE, pos)


def turn_view():
    view = h.gl_widget()
    a, shift = QtCore.QPointF(view.rect().center()), QtCore.Qt.ShiftModifier
    QtTest.QTest.mousePress(view, QtCore.Qt.MiddleButton, shift, a.toPoint())
    for k in range(1, 9):
        b = a + QtCore.QPointF(12 * k, 5 * k)
        moved = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, b, view.mapToGlobal(b), QtCore.Qt.NoButton,
                                  QtCore.Qt.MiddleButton, shift)  # fmt: skip
        QtWidgets.QApplication.sendEvent(view, moved)
    QtTest.QTest.mouseRelease(view, QtCore.Qt.MiddleButton, shift, b.toPoint())


def press(key, modifiers=NONE):
    QtTest.QTest.keyClick(Gui.getMainWindow().windowHandle(), key, modifiers)


# -- between two pieces -----------------------------------------------------------------------------
def timers():
    from fission180 import browser_ui, timeline_ui

    return {"recovery copy": recovery().timer, "timeline": timeline_ui.widget()._timer,
            "browser": browser_ui.widget()._timer}  # fmt: skip


def all_due():
    for timer in timers().values():
        timer.start(1)


def copy_without_its_timer():
    recovery().tick()
    recovery().moment(True)
    recovery()._state_changed(QtCore.Qt.ApplicationInactive)


def panels_read_anew():
    from fission180 import browser_ui, timeline_ui

    timeline_ui.widget().refresh(force=True)
    browser_ui.widget().refresh(force=True)


BETWEEN = (
    ("the timers are due", all_due),
    ("a recovery copy without its timer", copy_without_its_timer),
    ("the timeline and the browser read anew", panels_read_anew),
    ("a click on a step", click_step),
    ("a double click on it", lambda: click_step(double=True)),
    ("the view turned", turn_view),
    ("Delete", lambda: press(QtCore.Qt.Key_Delete)),
    ("a recovery copy once more", copy_without_its_timer),
)


class Steps:
    """The undo steps opened, and the steps computed."""

    def __init__(self):
        self.opened, self.computed = [], []

    def slotOpenTransaction(self, _doc, name):
        self.opened.append(name)

    def slotRecomputedObject(self, obj):
        self.computed.append(obj.Name)


def change(end=None):
    """The AI's change, each step a piece of its own, with all of BETWEEN; end(): what ends it after that."""
    from fission180 import design_save, in_pieces
    from fission180.ai import alive, compute, progress

    doc, first, seen = design(), design().getObject("Base"), {"did": [], "fired": [], "dialogs": [], "copies": []}
    kept, write = (in_pieces.FIRST, in_pieces.PIECE_S, progress.SHOW_AFTER, progress.step), design_save.write_copy
    watch, rec, todo = Steps(), recovery(), list(BETWEEN)

    def fired(name, timer):
        seen["fired"].append((name, progress.working()))
        if not progress.working():
            timer.setInterval(s["paces"][name])  # (it ran after the call: its usual pace again)

    links = [(timer, timer.timeout.connect(lambda n=name, t=timer: fired(n, t))) for name, timer in timers().items()]

    def step(what=None, done=None, total=None):
        call_now = progress._state["call"]
        if call_now is not None:
            call_now["next_pump"] = 0.0  # (the window lives at every safe point, however quick the machine is)
        return kept[3](what, done, total)

    def written(copied, *args, **kwargs):  # (it counts as written only when it is packed, which waits for a timer)
        if progress.working():
            seen["copies"].append((copied.Name, len(watch.computed)))
        return write(copied, *args, **kwargs)

    def between(call_now):
        if call_now["what"] != compute.WHAT or not call_now["done"]:
            return
        if Gui.Control.activeDialog() or Gui.ActiveDocument.getInEdit() is not None:
            seen["dialogs"].append(seen["did"][-1:])
        if todo:
            name, do = todo.pop(0)
            waiting = sum(1 for obj in doc.Objects if "Touched" in obj.State or obj.MustExecute)
            seen["did"].append((name, call_now["done"], call_now["total"], waiting))
            do()
        elif end is not None and "ended" not in seen:
            seen["ended"] = len(watch.computed)
            end()

    seen.update(undo=list(doc.UndoNames), redo=list(doc.RedoNames), camera=camera(), written=rec.written)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.getObject(s["other"]))
    seen["picked"] = picked()
    in_pieces.FIRST, in_pieces.PIECE_S, progress.SHOW_AFTER, progress.step = 1, 0.0, 0.0, step
    alive.TEST_TICK, design_save.write_copy = between, written
    App.addDocumentObserver(watch)
    try:
        answer = call("edit_step", step=first.Name, set={"distance": 11.0})
        seen["stats"] = dict(alive.stats() or {})
        seen["fired_in_it"] = [name for name, working in seen["fired"] if working]
    finally:
        App.removeDocumentObserver(watch)
        alive.TEST_TICK, design_save.write_copy = None, write
        in_pieces.FIRST, in_pieces.PIECE_S, progress.SHOW_AFTER, progress.step = kept
    seen.update(answer=answer, opened=watch.opened, computed=watch.computed, todo=todo, links=links,
                camera_after=camera(), picked_after=picked())  # fmt: skip
    s["seen"] = seen


def nothing_got_in(path):
    """What holds for each path: all of it happened with the design half computed, and none of it reached the design."""
    seen, rec = s["seen"], recovery()
    h.check("%s: all of it happened between two steps" % path, not seen["todo"], [name for name, _do in seen["todo"]])
    h.check("%s ... with steps still to compute" % path, all(left for _n, _d, _t, left in seen["did"]), seen["did"])
    h.check("%s: no recovery copy was written in it" % path, not seen["copies"], seen["copies"])
    h.check("%s: no timer ran in it" % path, not seen["fired_in_it"], seen["fired_in_it"][:5])
    h.check("%s: the clicks and keys were refused" % path, seen["stats"].get("presses_dropped", 0) >= 4, seen["stats"])
    h.check("%s: no dialog and no sketch was opened" % path,
            not seen["dialogs"] and not Gui.Control.activeDialog() and Gui.ActiveDocument.getInEdit() is None,
            seen["dialogs"])  # fmt: skip
    h.check("%s: the view was not turned" % path, seen["camera_after"] == seen["camera"],
            (seen["camera"], seen["camera_after"]))  # fmt: skip
    h.check("%s: the selection is as before" % path, seen["picked_after"] == seen["picked"],
            (seen["picked"], seen["picked_after"]))  # fmt: skip
    own = [name for name in seen["opened"] if not name.startswith("AI: ")]
    h.check("%s: no undo step but the AI's own was opened" % path, seen["opened"] and not own, seen["opened"])
    h.check("%s: none is left open" % path, not App.getActiveTransaction() and not design().HasPendingTransaction,
            App.getActiveTransaction())  # fmt: skip
    h.check("%s: a copy is due after it" % path, rec.timer.isActive(), rec.timer.interval())


def due_ones_ran():
    fired = {name for name, _working in s["seen"]["fired"]}
    return _calm() and fired == set(timers()) and recovery().written > s["seen"]["written"] and not recovery()._packing


def copy_is_whole(path):
    from fission180 import versions

    rec, doc = recovery(), design()
    for timer, link in s["seen"]["links"]:
        timer.timeout.disconnect(link)
    copy, _side = versions.recovery_paths(rec.folder, rec.copy_key(doc))
    folder = tempfile.mkdtemp(prefix="fission180_pieces_")
    try:
        there = shutil.copy(copy, os.path.join(folder, "copy.FCStd"))
        other = App.openDocument(there, True)
        try:
            in_it, now = shapes(other), shapes(doc)
            broken = [obj.Name for obj in other.Objects if not obj.isValid()]
            h.check("%s: the copy written after it is the whole design" % path, in_it == now, _other(in_it, now))
            h.check("%s ... and no step in it is in error" % path, not broken, broken)
        finally:
            App.closeDocument(other.Name)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    App.setActiveDocument(doc.Name)


# -- the steps ----------------------------------------------------------------------------------------
def start():
    from fission180 import components, recovery_core

    s["slow"], recovery_core.SLOW = recovery_core.SLOW, 1e9  # (one that took long on a busy machine waits for a pause)
    doc, _first, _joint = _stacked(16)
    components.keep_root_origin(doc)  # (as after each command that puts the bodies in components)
    s.update(doc=doc.Name, step="Stud3", other="Stud5")
    App.setActiveDocument(doc.Name)
    h.fit()


def start_done():
    from fission180 import timeline_ui

    return _calm() and any(b.item.name == s["step"] and b.isVisible() for b in timeline_ui.widget()._buttons)


start.done = start_done
start.done_what = "the design's steps in the timeline"


def the_same_input_without_a_call():
    from fission180 import timeline_ui

    timeline_ui.widget()._scroll.ensureWidgetVisible(
        next(b for b in timeline_ui.widget()._buttons if b.item.name == s["step"])
    )
    s["paces"] = {name: timer.interval() for name, timer in timers().items()}
    s["camera"] = camera()
    Gui.Selection.clearSelection()
    click_step()


the_same_input_without_a_call.done = lambda: any(s["step"] in name for name, _subs in picked())
the_same_input_without_a_call.done_what = "the clicked step to be selected"


def view_turned():
    turn_view()


view_turned.done = lambda: camera() != s["camera"]
view_turned.done_what = "the view to turn"


def _calm():
    """What follows a change in its own turn is done (a jointed part moves with what it stands on)."""
    from fission180 import turns

    return not turns._line.waiting()


def in_one_go():
    from fission180 import in_pieces

    h.check("without a call the click selects the step", picked() and s["step"] in picked()[0][0], picked())
    h.check("... and the view turns", camera() != s["camera"], camera())
    Gui.Selection.clearSelection()
    s.update(before=state(), undo=list(design().UndoNames))
    few, in_pieces.FEWEST = in_pieces.FEWEST, 10**9
    try:
        s["answer"] = call("edit_step", step="Base", set={"distance": 11.0})
    finally:
        in_pieces.FEWEST = few


in_one_go.done = _calm


def _back(path):
    answer = call("undo")
    h.check("%s: Undo of it" % path, not answer["is_error"], answer["text"][:200])


def one_go_read():
    h.check("the change in one go", not s["answer"]["is_error"], s["answer"]["text"][:300])
    s.update(whole=state(), names=list(design().UndoNames))
    h.check("... changes the steps after it", s["whole"]["Stud15"] != s["before"]["Stud15"])
    h.check("... and is one undo step", s["names"][1:] == s["undo"], (s["undo"], s["names"]))
    _back("in one go")


one_go_read.done = _calm


def as_before():
    h.check("the design is as before", state() == s["before"], _other(state(), s["before"]))
    h.check("... and the Undo list", list(design().UndoNames) == s["undo"], (s["undo"], list(design().UndoNames)))


def p1_goes_through():
    change()


p1_goes_through.done = due_ones_ran
p1_goes_through.done_what = "the timers that waited, and the recovery copy"


def p1_checked():
    seen = s["seen"]
    nothing_got_in("P1")
    said, whole = seen["answer"]["text"], s["answer"]["text"]
    h.check("P1: the answer of the change in one go", said == whole, (whole[:300], said[:300]))
    h.check("P1: its design", state() == s["whole"], _other(state(), s["whole"]))
    h.check("P1: its Undo list", list(design().UndoNames) == s["names"], (s["names"], list(design().UndoNames)))
    copy_is_whole("P1")
    _back("P1")


p1_checked.done = _calm


def _stop_button():
    from fission180.ai import alive

    window, pos = _at(alive._state["bar"].stop_button)
    QtTest.QTest.mouseClick(window, LEFT, NONE, pos)


def _ended_early(path, words):
    seen = s["seen"]
    nothing_got_in(path)
    text = seen["answer"]["text"]
    h.check("%s: the call ended there" % path, seen["answer"]["is_error"] and words in text, text[:300])
    late = [name for name in seen["computed"][seen.get("ended", 0) :] if name != "Interference"]
    h.check("%s ... and computed no step after it" % path, "ended" in seen and not late, late)
    as_before()
    copy_is_whole(path)


def p2_stop():
    change(_stop_button)


p2_stop.done = due_ones_ran
p2_stop.done_what = p1_goes_through.done_what


def p2_checked():
    _ended_early("P2 Stop", "Nothing was changed")


def p3_undo():
    change(lambda: press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier))


p3_undo.done = due_ones_ran
p3_undo.done_what = p1_goes_through.done_what


def p3_checked():
    _ended_early("P3 Ctrl+Z", "the person pressed Undo")


def end():
    from fission180 import recovery_core

    recovery_core.SLOW = s["slow"]
    App.closeDocument(s["doc"])


h.run(
    "ai_pieces_window",
    [start, the_same_input_without_a_call, view_turned, in_one_go, one_go_read, as_before, p1_goes_through, p1_checked,
     as_before, p2_stop, p2_checked, p3_undo, p3_checked, end],
    paced_by="state",
)  # fmt: skip
