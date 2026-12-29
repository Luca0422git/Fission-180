# SPDX-License-Identifier: LGPL-2.1-or-later
"""The line that says what Fission 180 is doing while its window stands still (fission180/busy.py).

The work here holds the window's thread and lets no event run, as one long call of the kernel does,
until the program beside the window says what it shows (its own log): nothing waits for a time.

A  Compute All with a step that takes long: the line is really on the screen (a picture of the whole
   screen, taken while the window's thread is held), with its words and the step, over the 3D view,
   and takes neither the focus nor the active window. It goes when the work ends.
   "step 3 of 9, Fillet3" is what FreeCAD then works out, in its order.
B  A freeze nobody announced says "Fission 180 is working". Work another program does is said while the
   window lives (busy.aside).
C  A window with Cancel (ProgressWindow) says it alone: the line goes while it is up.
D  The program is killed: it comes back. Fission 180's end of the pipe closes: the program ends.
E  Where there is no such program the same line is drawn in the window, at the points where it can be.
   The AI's line turns and counts without the 3D view under it being drawn anew each time.
   No click and no key arrives while a design is read (hold_input), but a question gets its answer.
F  Preferences > Show when Fission 180 is working, off: no program, no line."""

import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

LIMIT_S = 60.0  # (only a hang gets there)
seen = {}


def log_lines():
    with open(seen["log"], encoding="utf-8", errors="replace") as handle:
        return handle.read().splitlines()


def shown():
    """(the line's box, its words) as the program last said it; words "": it is not on the screen."""
    for line in reversed(log_lines()):
        found = re.match(r"[\d.]+ \[(\d+), (\d+), (\d+), (\d+)\] ?(.*)", line)
        if found:
            return [int(n) for n in found.groups()[:4]], found.group(5)
    return None, ""


def hold(until):
    """The window's thread, held without an event until until(what the line says)."""
    end = time.monotonic() + LIMIT_S
    while time.monotonic() < end:
        if until(shown()[1]):
            return True
        time.sleep(0.02)  # wait primitive: the app under test stands still
    return False


def on_screen(box):
    """The line's own colour all along its upper part, in a picture of the whole screen."""
    from fission180 import theme

    x, y, wide, _high = box
    picture = QtWidgets.QApplication.primaryScreen().grabWindow(0).toImage()
    back = QtGui.QColor(theme.CHROME).getRgb()[:3]
    row = [QtGui.QColor(picture.pixel(x + n, y + 4)).getRgb()[:3] for n in range(12, wide - 12, 7)]
    seen["row"] = (back, row[:3])
    return sum(1 for c in row if all(abs(a - b) < 12 for a, b in zip(c, back))) > 0.9 * len(row)


class Slow:
    """A step that takes until the line says it is being worked out."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        if obj.Name != "Slow" or not seen.get("hold"):
            return
        seen["came"] = hold(lambda words: "step" in words or seen["hold"] == "any" and words)
        seen["box"], seen["words"] = shown()
        seen["drawn"] = hold(lambda _words: on_screen(seen["box"]))
        seen["focus"] = QtWidgets.QApplication.focusWidget()


def start():
    from fission180 import busy

    seen["log"] = os.path.join(tempfile.mkdtemp(prefix="fission180-busy-"), "line.log")
    open(seen["log"], "w").close()
    os.environ["FISSION180_BUSY_LOG"] = seen["log"]
    h.check("a GUI test that does not ask for it has no line", not busy._state["on"])
    os.environ[busy.ASK] = "1"
    busy.install()


start.done = lambda: __import__("fission180.busy").busy.box_there()
start.done_what = "the program that draws the line"


def slow_design():
    doc = App.ActiveDocument
    before = None
    for name in ("First", "Slow", "Last"):
        obj = doc.addObject("App::FeaturePython", name)
        obj.addProperty("App::PropertyLink", "After")
        obj.After = before
        Slow(obj)
        before = obj
    doc.recompute()
    h.check("a quick rebuild shows nothing", not shown()[1], shown())


class _Order:
    """What a rebuild works out, and what was foreseen after its first step."""

    def __init__(self):
        self.real, self.foreseen = [], None

    def slotRecomputedObject(self, obj):
        from fission180 import busy

        self.real.append(obj.Name)
        if self.foreseen is None:
            self.foreseen = list(busy._plan(obj.Document, {obj.Name}))


def the_order():
    """ "step 3 of 9, Fillet3": the count and the names are those FreeCAD then works out."""
    rnd = random.Random(4)
    doc = App.newDocument("Order", hidden=True, temp=True)
    try:
        steps = []
        for n in range(60):
            obj = doc.addObject("App::FeaturePython", "O%d" % n)
            obj.addProperty("App::PropertyLinkList", "After")
            obj.After = rnd.sample(steps, min(n, rnd.randint(0, 3)))
            Slow(obj)
            steps.append(obj)
        doc.recompute()
        for turn in range(6):
            watch = _Order()
            App.addDocumentObserver(watch)
            try:
                for obj in rnd.sample(steps, 3):
                    obj.touch()
                doc.recompute()
            finally:
                App.removeDocumentObserver(watch)
            h.check("rebuild %d: foreseen as it went" % turn, watch.real[1:] == watch.foreseen,
                    [watch.real, watch.foreseen])
    finally:
        App.closeDocument(doc.Name)


def compute_all():
    from fission180 import busy, compute_ui

    seen.update(hold="any", active=QtWidgets.QApplication.activeWindow())
    busy.PLAN_S = 0.0  # (so that the first step done already counts what is left)
    try:
        compute_ui.run()
    finally:
        seen["hold"] = None
        busy.PLAN_S = 0.4


compute_all.done = lambda: not shown()[1]
compute_all.done_what = "the line to go when the work has ended"


def on_the_screen():
    from fission180 import busy

    h.check("the line came while the window stood still", seen["came"], log_lines()[-5:])
    h.check("it says what is going on", seen["words"].startswith("Computing all steps ("), seen["words"])
    x, y, wide, high = seen["box"]
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    corner = area.mapToGlobal(QtCore.QPoint(0, 0))
    over = QtCore.QRect(corner, area.size()).contains(QtCore.QRect(x, y, wide, high))
    h.check("it lies over the 3D view", over, [seen["box"], corner, area.size()])
    h.check("it is really on the screen", seen["drawn"], seen["row"])
    h.check("it took no focus", QtWidgets.QApplication.activeWindow() is seen["active"], seen["active"])
    h.check("nothing is going on any more", busy.jobs() == [], busy.jobs())


def _forgotten():
    """What comes right after a piece of work keeps its words: not any more."""
    from fission180 import busy_core

    return time.monotonic() - float(log_lines()[-1].split()[0]) > busy_core.GO_ON_WITHIN_S


on_the_screen.done = _forgotten
on_the_screen.done_what = "the words of the work before to be forgotten"


def unannounced():
    seen["came"] = hold(bool)
    seen["words"] = shown()[1]


    h.check("a freeze nobody announced is said", "Fission 180 is working" in seen["words"], seen["words"])


unannounced.done = lambda: not shown()[1]
unannounced.done_what = "the line to go"


def beside():
    """Work another program does while the window lives: said too, until it has ended."""
    from fission180 import busy

    seen["aside"] = busy.aside("Measuring")


beside.done = lambda: shown()[1].startswith("Measuring (")
beside.done_what = "the line for work beside the window"


def beside_ended():
    from fission180 import busy

    busy.end(seen["aside"])


beside_ended.done = lambda: not shown()[1]
beside_ended.done_what = "the line to go"


def with_cancel():
    from fission180.progress_window import ProgressWindow

    window = ProgressWindow("Making the pattern...", after_ms=int(LIMIT_S * 1000))
    try:
        h.check("the line first", hold(lambda words: words.startswith("Making the pattern (")), shown())
        window.show_at = 0.0  # (its time has come)
        window.pump()
        h.check("then only the window with Cancel", window.dialog.isVisible() and hold(lambda w: not w), shown())
    finally:
        window.close()


def kill_it():
    from fission180 import busy

    seen["process"] = busy._state["process"]
    seen["process"].kill()


def _back():
    from fission180 import busy

    return busy._state["process"] is not seen["process"] and busy.box_there()


kill_it.done = _back
kill_it.done_what = "a new program after the first was killed"


def ends_with_us():
    """The other end of its pipe closes, as when Fission 180 ends or breaks down."""
    from fission180 import busy

    process = busy._state["process"]
    busy._state["process"] = None
    process.stdin.close()
    try:
        code = process.wait(LIMIT_S)
    except subprocess.TimeoutExpired:
        code = "still there"
    h.check("the program ends with Fission 180", code == 0, code)
    busy._state["process"] = process
    busy._stop()
    busy._state["own"] = False


def in_the_window():
    from fission180 import busy, busy_core

    busy_core.SHOW_S, before = 0.0, busy_core.SHOW_S
    try:
        with busy.doing("Exporting a cap"):
            busy.step("writing bodies", 1, 3)
            bar = busy._state["bar"]
            up = bar is not None and bar.isVisible()
            h.check("no such program: the line in the window", up)
            if up:
                h.check("the same words", re.match(r"Exporting a cap \(\d+ s\): .+", bar.words), bar.words)
                corner = bar.mapToGlobal(QtCore.QPoint(0, 0))
                picture = QtWidgets.QApplication.primaryScreen().grabWindow(0).toImage()
                there = QtGui.QColor(picture.pixel(corner.x() + bar.width() // 2, corner.y() + 4))
                h.check("drawn without an event", there.name() == QtGui.QColor(bar.look["back"]).name(), there.name())
        h.check("gone with the work", not bar.isVisible())
    finally:
        busy_core.SHOW_S = before


def hands_off():
    """While a design is read no click and no key arrives; a question the work asks is answered."""
    from fission180 import busy

    box = QtWidgets.QLineEdit(Gui.getMainWindow())
    asked = QtWidgets.QDialog(Gui.getMainWindow())
    answer = QtWidgets.QLineEdit(asked)
    box.show()
    hold = busy.hold_input()
    try:
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_A)
        h.check("no key arrives while a design is read", box.text() == "", box.text())
        before = list(App.listDocuments())
        QtTest.QTest.keyClick(Gui.getMainWindow().windowHandle(), QtCore.Qt.Key_N, QtCore.Qt.ControlModifier)
        h.check("... nor Ctrl+N", list(App.listDocuments()) == before, list(App.listDocuments()))
        asked.setModal(True)
        asked.show()
        QtTest.QTest.keyClick(answer, QtCore.Qt.Key_B)
        h.check("a question can be answered", answer.text() == "b", answer.text())
    finally:
        asked.close()
        busy.let_input(hold)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_C)
    h.check("afterwards they arrive again", box.text() == "c", box.text())
    box.deleteLater()
    asked.deleteLater()


class Paints(QtCore.QObject):
    """How often the 3D view is drawn."""

    count = 0

    def eventFilter(self, _obj, event):
        self.count += event.type() == QtCore.QEvent.Paint
        return False


def the_view_is_not_drawn():
    """The AI's line turns and counts over the 3D view without Qt drawing that anew each time: in a
    big design that takes a second."""
    from fission180.ai import alive

    main = Gui.getMainWindow()
    bar = alive.WorkingBar(main)
    paints, view = Paints(), h.gl_widget()
    try:
        bar.label.setText("AI: working on a loft (10 s)")
        bar.place()
        bar.show()
        bar.raise_()
        h.settle()
        over = QtCore.QRect(view.mapToGlobal(QtCore.QPoint(0, 0)), view.size())
        h.check("the AI's line lies over the 3D view", over.contains(bar.mapToGlobal(bar.rect().center())))
        view.installEventFilter(paints)
        for seconds in range(11, 19):
            bar.ring.update()
            bar.label.setText("AI: working on a loft (%d s)" % seconds)
            QtWidgets.QApplication.processEvents()
        h.check("the 3D view under the AI's line is not drawn again", paints.count <= 1, paints.count)
    finally:
        view.removeEventFilter(paints)
        bar.hide()
        bar.deleteLater()


def switched_off():
    from fission180 import busy, preferences_ui, prefs_core

    option = next(o for o in prefs_core.OPTIONS if o["key"] == "show_working")
    names = (busy.ASK, "FISSION180_SCENARIO_FILE")
    kept = {name: os.environ.pop(name, None) for name in names}
    group = App.ParamGet(busy.GROUP)
    try:
        for on in (False, True, False):
            group.SetBool(busy.KEY, on)
            preferences_ui._apply(option["apply"])
            h.check("the setting %s" % ("on" if on else "off"), busy._state["on"] is on, busy._state["on"])
        h.check("no program any more", busy._state["process"] is None and busy._state["memory"] is None)
    finally:
        shutil.rmtree(os.path.dirname(seen["log"]), ignore_errors=True)
        group.RemBool(busy.KEY)
        os.environ.update({name: value for name, value in kept.items() if value is not None})


if sys.platform.startswith("linux") and QtGui.QGuiApplication.platformName() != "xcb":
    raise RuntimeError("this scenario needs an X screen")

h.run(
    "busy_line",
    [i.new_design("Busy"), start, slow_design, the_order, compute_all, on_the_screen, unannounced, beside, beside_ended,
     with_cancel, kill_it, ends_with_us, in_the_window, the_view_is_not_drawn, hands_off, switched_off],
    paced_by="state",
)
