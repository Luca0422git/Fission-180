# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finish Sketch in an early sketch of a long timeline: the steps after it are computed a few at a time with the small
window up (in_pieces_ui.py), and between two of them the window lives: what comes due or is clicked meanwhile.

The plate's outline is made narrower and Finish Sketch pressed.
Path 0: in one go, as it was, and Ctrl+Z.
Path 1: in pieces. At each safe point another thing: the timers of the recovery copy, the timeline and the browser are
  due; a recovery copy is asked for without its timer; something is asked for "at once"; a step in the timeline is
  clicked and double-clicked. Nothing of it reaches the design, which is that of path 0, as are the Undo list and what
  Ctrl+Z gives. E is typed too: Extrude opens when the sketch is closed, and Esc closes it. In the middle of a step
  that says where it may be interrupted the window lives too.
Path 2: Stop in the middle, by its button: the sketch is closed with its change, the steps not computed keep their
  shape and wait, a note says so, nothing is computed by itself and the E does nothing. The next change builds them:
  the design of path 0.
Path 3: Esc is Stop. Path 4: Ctrl+Z in the middle takes the change back.
Path 5: as OK of a dialog does it: work of its own comes first, in pieces too. Stop in it: no step is computed, and the
  dialog is told in place of the person. Work that breaks off leaves it to the steps.
"""

import FreeCAD as App
import FreeCADGui as Gui
from fission180 import piecewise
from Fission180Tests.gui import harness as h
from Fission180Tests.headless.finish_pieces_check import differ, state
from Fission180Tests.headless.look_cost_check import _stacked
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

s = {}
NONE = QtCore.Qt.NoModifier
LEFT = QtCore.Qt.LeftButton
CLICKED = "Stud3"  # a step


def design():
    return App.getDocument(s["doc"])


def lists():
    return list(design().UndoNames), list(design().RedoNames)


def recovery():
    from fission180 import versions_ui

    return versions_ui.recovery()


def timers():
    from fission180 import browser_ui, timeline_ui

    return {"recovery copy": recovery().timer, "timeline": timeline_ui.widget()._timer,
            "browser": browser_ui.widget()._timer}  # fmt: skip


def calm():
    """What follows a change in its own turn is done."""
    from fission180 import in_pieces, turns, typed_ahead

    return not turns.waiting() and not in_pieces.going() and not typed_ahead.waiting()


# -- what a person does, handed to the window as the window system does it ------------------------
def _click(widget, double=False):
    window = widget.window()
    pos = widget.mapTo(window, widget.rect().center())
    (QtTest.QTest.mouseDClick if double else QtTest.QTest.mouseClick)(window.windowHandle(), LEFT, NONE, pos)


def click_step(double=False):
    from fission180 import timeline_ui

    _click(next(b for b in timeline_ui.widget()._buttons if b.item.name == CLICKED), double)


def due():
    for timer in timers().values():
        timer.start(1)


def copy_without_its_timer():
    recovery().tick()
    recovery().moment(True)
    recovery()._state_changed(QtCore.Qt.ApplicationInactive)


def at_once():
    QtCore.QTimer.singleShot(0, lambda: s["at_once"].append(s["going"]()))


BETWEEN = (
    ("the timers are due", due),
    ("a recovery copy without its timer", copy_without_its_timer),
    ("something asked for at once", at_once),
    ("a click on a step", click_step),
    ("a double click on it", lambda: click_step(double=True)),
    ("E", lambda: QtTest.QTest.keyClick(QtWidgets.QApplication.activeModalWidget().windowHandle(), QtCore.Qt.Key_E)),
    ("a recovery copy once more", copy_without_its_timer),
)


class Got(QtCore.QObject):
    """What the window system hands over comes at once when somebody looks."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def customEvent(self, _event):
        self.count += 1


class Asked(QtCore.QObject):
    """How often Qt asked for the timers that wait (those "at once" come again in every turn of its loop)."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        self.count += event.type() == QtCore.QEvent.Timer and not isinstance(obj, (QtWidgets.QWidget, QtGui.QWindow))
        return False


@piecewise.in_pieces
def long_step(got):
    """How many of the things that came in the middle of it were taken in the middle of it."""
    before = got.count
    for _call in range(3):
        QtCore.QCoreApplication.postEvent(got, QtCore.QEvent(QtCore.QEvent.User))
        yield
    return got.count - before


class Steps:
    def __init__(self):
        self.opened, self.computed, self.got, self.taken = [], [], Got(), []

    def slotOpenTransaction(self, _doc, name):
        self.opened.append(name)

    def slotRecomputedObject(self, obj):
        self.computed.append(obj.Name)
        if obj.Name == CLICKED:
            self.taken.append(long_step(self.got))


def finish(end=None, few=None):
    """Finish Sketch by its button, each step a piece of its own, with all of BETWEEN; end(dialog): what ends it."""
    from fission180 import design_save, in_pieces, in_pieces_ui

    doc, watch, todo = design(), Steps(), list(BETWEEN)
    seen = {"did": [], "fired": [], "copies": [], "dialogs": 0, "drawn": 0, "shown": [], "words": [], "steps": watch,
            "todo": todo}  # fmt: skip
    s.update(seen=seen, at_once=[], going=in_pieces.going)
    kept = in_pieces.FIRST, in_pieces.PIECE_S, in_pieces.FEWEST, in_pieces_ui.SHOW_MS, design_save.write_copy
    asked = seen["asked"] = Asked()
    links = [
        (timer, timer.timeout.connect(lambda n=name: seen["fired"].append((n, in_pieces.going()))))
        for name, timer in timers().items()
    ]

    def written(copied, *args, **kwargs):
        if in_pieces.going():
            seen["copies"].append(copied.Name)
        return kept[4](copied, *args, **kwargs)

    def between(window, done, total):
        dialog = window.dialog
        if seen["shown"]:
            seen["most asked"] = max(asked.count, seen.get("most asked", 0))
        else:  # (now: Qt asks the filter that came last first, and the job's own keeps the timers to itself)
            QtWidgets.QApplication.instance().installEventFilter(asked)
        seen["shown"].append(dialog.isVisible())
        seen["drawn"] += h.gl_widget().updatesEnabled()
        seen["words"].append(dialog.labelText())
        seen["dialogs"] += Gui.ActiveDocument.getInEdit() is None or Gui.ActiveDocument.getInEdit().Object != sketch
        QtCore.QTimer.singleShot(0, lambda: None)
        asked.count = 0
        if not done or "ended" in seen:
            return
        if todo:
            name, do = todo.pop(0)
            seen["did"].append((name, done, total))
            do()
        elif end is not None:
            seen["ended"] = len(watch.computed)
            end(dialog)

    sketch = h.in_sketch()
    Gui.Selection.clearSelection()
    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS, design_save.write_copy = 1, 0.0, 0, written
    in_pieces.FEWEST = few or kept[2]
    in_pieces_ui.ON_SAFE_POINT = between
    App.addDocumentObserver(watch)
    try:
        h.ribbon("Finish Sketch")
        seen["at the end"] = len(watch.computed)
    finally:
        QtWidgets.QApplication.instance().removeEventFilter(asked)
        App.removeDocumentObserver(watch)
        in_pieces_ui.ON_SAFE_POINT = None
        in_pieces.FIRST, in_pieces.PIECE_S, in_pieces.FEWEST, in_pieces_ui.SHOW_MS, design_save.write_copy = kept
        for timer, link in links:
            timer.timeout.disconnect(link)
        for name, timer in timers().items():
            timer.setInterval(s["paces"][name])
    seen["picked"] = [(x.ObjectName, x.SubElementNames) for x in Gui.Selection.getSelectionEx()]
    s["watch"] = Steps()  # what is computed by itself from now on
    App.addDocumentObserver(s["watch"])
    doc.Name  # (the design is still there)


# -- the steps ----------------------------------------------------------------------------------------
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

    return calm() and any(b.item.name == CLICKED and b.isVisible() for b in timeline_ui.widget()._buttons)


start.done = start_done
start.done_what = "the design's steps in the timeline"


def as_it_is():
    s["paces"] = {name: timer.interval() for name, timer in timers().items()}
    s.update(start=state(design()), lists=lists())


def open_sketch():
    from fission180 import taskui

    taskui.edit_object(design().getObject("BaseSketch"))


open_sketch.done = lambda: h.in_sketch() is not None and calm()


def narrower():
    sketch = h.in_sketch()
    sketch.Document.openTransaction("Move line")
    sketch.moveGeometry(1, 0, App.Vector(-3, 0, 0), True)
    sketch.Document.commitTransaction()


narrower.done = calm


def closed():
    return h.in_sketch() is None and calm()


def finisher(name, **how):
    def finish_it():
        finish(**how)

    finish_it.__name__, finish_it.done, finish_it.done_what = name, closed, "the sketch to close"
    return finish_it


def ctrl_z():
    App.removeDocumentObserver(s["watch"])
    h.keyboard(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


ctrl_z.done = lambda: calm() and lists()[0] == s["lists"][0]
ctrl_z.done_what = "the change to be taken back"


def as_before():
    now = state(design())
    h.check("%s: Ctrl+Z gives the design as before" % s["path"], now == s["start"], differ(s["start"], now))


def p0():
    s["path"] = "P0"
    now = state(design())
    h.check("P0: in one go, without a window", not s["seen"]["shown"], s["seen"]["shown"])
    h.check("P0 ... nor a look at one", s["seen"]["steps"].taken == [0], s["seen"]["steps"].taken)
    h.check("P0: the steps after it are others", now["Stud15"] != s["start"]["Stud15"], "")
    s.update(whole=now, names=list(design().UndoNames))


def nothing_got_in(path):
    seen = s["seen"]
    h.check("%s: all of it happened between two steps" % path, not seen["todo"], [name for name, _do in seen["todo"]])
    h.check("%s: the small window was up" % path, seen["shown"] and all(seen["shown"][1:]), seen["shown"])
    h.check("%s ... and says how far it is" % path, " of " in seen["words"][-1], seen["words"][-1:])
    h.check("%s: no recovery copy was written in it" % path, not seen["copies"], seen["copies"])
    held = [name for name, going in seen["fired"] if going]
    h.check("%s: no timer ran in it" % path, not held, held[:5])
    h.check("%s: what was asked for at once came after it" % path, s["at_once"] == [False], s["at_once"])
    opened = seen["dialogs"] or Gui.Control.activeDialog()
    h.check("%s: nothing else was opened" % path, not opened, seen["dialogs"])
    h.check("%s: nothing was picked" % path, not seen["picked"], seen["picked"])
    left = App.getActiveTransaction() or design().HasPendingTransaction
    h.check("%s: the 3D view kept its picture in it" % path, not seen["drawn"], seen["drawn"])
    h.check("%s ... and is drawn again after it" % path, h.gl_widget().updatesEnabled())
    h.check("%s: no undo step is left open" % path, not left, left)
    h.check("%s: a recovery copy may be written again" % path, not recovery().busy())


def extrude():
    from fission180 import extrude_ui

    found = extrude_ui.ExtrudePanel.last
    return found if found is not None and not found._closed else None


def leave_extrude():
    h.check("P1: the E typed in it opened Extrude after it", extrude() is not None)
    h.keyboard(QtCore.Qt.Key_Escape)


leave_extrude.done = lambda: extrude() is None and calm()
leave_extrude.done_what = "Extrude to close"


def p1():
    s["path"] = "P1"
    nothing_got_in("P1")
    now, taken = state(design()), s["seen"]["steps"].taken
    h.check("P1: the window lives in the middle of a long step", taken == [3], taken)
    most = s["seen"]["most asked"]
    h.check("P1: a look at the window is short, whatever waits", most < 500, most)  # (thousands before)
    h.check("P1: the design of the change in one go", now == s["whole"], differ(s["whole"], now))
    h.check("P1: its Undo list", list(design().UndoNames) == s["names"], (s["names"], list(design().UndoNames)))


def stop_button(dialog):
    _click(next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.isVisible()))


def esc(dialog):
    QtTest.QTest.keyClick(dialog.windowHandle(), QtCore.Qt.Key_Escape)


def undo_key(dialog):
    QtTest.QTest.keyClick(dialog.windowHandle(), QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def stopped(path):
    from fission180 import commands, in_pieces

    s["path"] = path
    seen, doc = s["seen"], design()
    nothing_got_in(path)
    h.check("%s: it ended there" % path, "ended" in seen, seen["did"])
    late = seen["steps"].computed[seen.get("ended", 0) :] + s["watch"].computed
    h.check("%s ... and nothing is computed after it" % path, not late, late[:8])
    waiting, now = in_pieces.waiting(doc), state(doc)
    h.check("%s: the last steps wait" % path, "Stud15" in waiting and in_pieces.stopped(doc), waiting)
    old = all(now[n] == s["start"][n] for n in waiting)
    h.check("%s ... with their old shape" % path, old, differ(s["start"], now))
    h.check("%s: the sketch keeps its change" % path, now["BaseSketch"] == s["whole"]["BaseSketch"], now["BaseSketch"])
    h.check("%s: a note says so" % path, "not built again" in str(commands._TOLD["msg"]), commands._TOLD["msg"])


def p2():
    stopped("P2 Stop")


def next_change():
    App.removeDocumentObserver(s["watch"])
    design().recompute()


next_change.done = calm


def p2_built():
    from fission180 import in_pieces

    now = state(design())
    h.check("P2: the next recompute builds the rest", now == s["whole"], differ(s["whole"], now))
    h.check("P2 ... and nothing waits", not in_pieces.stopped(design()), in_pieces.waiting(design()))
    App.addDocumentObserver(s["watch"])


def p3():
    stopped("P3 Esc")


finish_undone = finisher("finish_undone", end=undo_key)
finish_undone.done = lambda: closed() and lists()[0] == s["lists"][0]
finish_undone.done_what = "the change to be taken back"


def p4():
    s["path"] = "P4 Ctrl+Z in the middle"
    App.removeDocumentObserver(s["watch"])
    nothing_got_in(s["path"])
    as_before()


def with_work_of_its_own(path, stop_at=None, breaks=False):
    """OK of a dialog: the first stop is the first safe point; `stop_at`: Stop there; `breaks`: it raises after two."""
    from fission180 import in_pieces, in_pieces_ui

    doc, watch, seen, told = design(), Steps(), [], []

    def work():
        for turn in range(4):
            if breaks and turn == 2:
                raise ValueError("no such face")
            yield

    def between(window, done, total):
        seen.append((done, len(watch.computed), in_pieces.going()))
        if len(seen) == stop_at:
            stop_button(window.dialog)

    kept = in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS
    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS, in_pieces_ui.ON_SAFE_POINT = 1, 0.0, 0, between
    doc.getObject("Stud14").touch()  # (few steps stand on it)
    App.addDocumentObserver(watch)
    try:
        whole = in_pieces_ui.recompute(doc, "Making the hole", first=work(), stopped=told.append)
    finally:
        App.removeDocumentObserver(watch)
        in_pieces_ui.ON_SAFE_POINT = None
        in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS = kept
    s.update(path=path, whole5=whole, seen5=seen, told=told, computed=watch.computed)


def ok_stopped():
    from fission180 import commands

    commands._TOLD["msg"] = None
    with_work_of_its_own("P5 Stop", stop_at=3)


def p5_stopped():
    from fission180 import commands, in_pieces

    h.check("P5: Stop in the work before the steps", s["whole5"] is False and len(s["seen5"]) == 3, s["seen5"])
    h.check("P5 ... no step was computed", not s["computed"] and in_pieces.stopped(design()), s["computed"])
    h.check("P5 ... the dialog is told, the person not", (s["told"], commands._TOLD["msg"]) == ([False], None),
            (s["told"], commands._TOLD["msg"]))  # fmt: skip


def ok_breaks_off():
    with_work_of_its_own("P5 breaks off", breaks=True)
    said = h.new_errors()  # (a warning belongs to it)
    h.check("P5: a line in the log says so", len(said) == 1 and "no such face" in said[0], said)


def p5_breaks_off():
    h.check("P5: work that breaks off leaves it to the steps", s["whole5"] and "Stud15" in s["computed"], s["computed"])


def ok():
    with_work_of_its_own("P5 OK")


def p5():
    seen = s["seen5"]
    h.check("P5: its stops come before the steps", [at[0] for at in seen[:5]] == [0] * 5, seen)
    h.check("P5 ... nothing is computed in them", not any(at[1] for at in seen[:5]) and all(at[2] for at in seen), seen)
    h.check("P5: few steps, in pieces all the same", s["whole5"] and len(seen) > 5 and len(s["computed"]) < 12, seen)
    h.check("P5: nobody is told of a Stop", not s["told"], s["told"])
    now = state(design())
    h.check("P5: the design is as it was", now == s["start"], differ(s["start"], now))


for step in (ok_stopped, ok_breaks_off, ok):
    step.done = calm


def end():
    from fission180 import recovery_core

    recovery_core.SLOW = s["slow"]
    App.closeDocument(s["doc"])


h.run(
    "sketch_finish_pieces",
    [start, as_it_is,
     open_sketch, narrower, finisher("finish_in_one_go", few=10**9), p0, ctrl_z, as_before,
     open_sketch, narrower, finisher("finish_in_pieces"), leave_extrude, p1, ctrl_z, as_before,
     open_sketch, narrower, finisher("finish_stopped", end=stop_button), p2, next_change, p2_built, ctrl_z, as_before,
     open_sketch, narrower, finisher("finish_escaped", end=esc), p3, ctrl_z, as_before,
     open_sketch, narrower, finish_undone, p4,
     ok_stopped, p5_stopped, ok_breaks_off, p5_breaks_off, ok, p5, end],
    paced_by="state",
)  # fmt: skip
