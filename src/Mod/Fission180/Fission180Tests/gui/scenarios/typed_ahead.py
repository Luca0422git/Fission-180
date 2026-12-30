# SPDX-License-Identifier: LGPL-2.1-or-later
"""Keys typed while the window of a long job is up work when the job is done (typed_ahead.py). Real keys only, sent to
the window that has the keyboard: the small one while it is up, then the main window.

A sketch with a rectangle. A: during a job E is typed, and 7 and Enter when its window has just closed: nothing happens
in the job, which goes on to its end, and then the rectangle is extruded by 7 mm. B: Enter and Space do not press
Cancel; Ctrl+Z after them takes the extrude back. C: a job stopped by its button: the E typed in it does nothing.
D: a question comes up after the job: neither. E: keys with Ctrl, and one without a letter: Ctrl+S and Delete run Save
and Delete (written down here, not run), and F9 the action of a bar that has it, as FreeCAD's own commands do."""

import FreeCAD as App
import FreeCADGui as Gui
from Fission180Tests.gui import harness as h
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

s = {}
K = QtCore.Qt
CTRL = K.KeyboardModifier.ControlModifier


def panel():
    from fission180 import extrude_ui

    found = extrude_ui.ExtrudePanel.last
    return found if found is not None and not found._closed else None


def key(window, name, modifiers=K.KeyboardModifier.NoModifier):
    QtTest.QTest.keyClick(window.windowHandle(), name, modifiers)


def quiet():
    """The keys are given, and what they began is done."""
    from fission180 import busy, turns, typed_ahead

    return not typed_ahead.waiting() and not busy.jobs() and not turns.waiting()


def drawn():
    doc = App.newDocument("TypedAhead")
    sketch = doc.addObject("PartDesign::Body", "Body").newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    doc.recompute()
    h.fit()


def job(name, during, afterwards=(), stop=False, asks=False):
    def step():
        from fission180 import busy, progress_window, typed_ahead

        main, rounds, command = Gui.getMainWindow(), 0, busy.begin("A command")
        s.update(undo=list(App.ActiveDocument.UndoNames), kept=[])
        window = progress_window.ProgressWindow("Working...")
        todo = list(during)
        try:
            for rounds in range(1, 21):
                window.pump()
                if rounds > 5 and todo:
                    key(window.dialog, *todo.pop(0))
                elif rounds > 5 and stop:
                    button = window.dialog.findChild(QtWidgets.QPushButton)
                    QtTest.QTest.mouseClick(button, K.MouseButton.LeftButton)
                if window.cancelled():
                    break
            s.update(rounds=rounds, stopped=window.cancelled(), opened=panel() is not None)
            s["same"] = list(App.ActiveDocument.UndoNames) == s["undo"]
        finally:
            window.close()
        for typed in afterwards:
            key(main, *typed)
        s["opened"] = s["opened"] or panel() is not None
        s["kept"] = typed_ahead.waiting()
        if asks:
            box = QtWidgets.QMessageBox(main)
            box.setText("A question of the job")
            h.when(lambda: box.isVisible() and not typed_ahead.waiting(), box.close, "the keys to be dropped")
            box.exec()
        busy.end(command)

    step.__name__, step.done, step.done_what = name, quiet, "the keys to be given"
    step.native_dialogs = asks  # (the job's question)
    return step


def went(path, kept, stopped=False):
    h.check("%s: nothing happened in the job" % path, s["same"] and not s["opened"], s)
    h.check("%s: the job %s" % (path, "was stopped" if stopped else "went on to its end"),
            s["stopped"] == stopped and (s["rounds"] == 20) != stopped, s)  # fmt: skip
    typed = [text.lower() if isinstance(text, str) else "" for text in s["kept"]]
    h.check("%s: the keys kept for after it" % path, typed == kept, s["kept"])


def extruded():
    went("A", ["e", "7", "\r"])
    h.check("A: the rectangle is extruded by 7 mm", abs(h.solid_volume() - 40 * 30 * 7) < 1e-3, h.solid_volume())
    h.check("A: the dialog is closed by its Enter", panel() is None)


extrude = job("a_job", [(K.Key.Key_E,)], [(K.Key.Key_7,), (K.Key.Key_Return,)])
extrude.done = lambda: quiet() and panel() is None and len(App.ActiveDocument.UndoNames) > len(s["undo"])


def undone():
    went("B", ["\r", " ", "z"])
    h.check("B: the extrude is taken back", len(App.ActiveDocument.UndoNames) == len(s["undo"]) - 1, s["undo"])


undo = job("a_job_with_enter", [(K.Key.Key_Return,), (K.Key.Key_Space,), (K.Key.Key_Z, CTRL)])
undo.done = lambda: quiet() and len(App.ActiveDocument.UndoNames) < len(s["undo"])


def written_down():
    from fission180 import shortcuts

    s.update(ran=[], run=shortcuts._run, bars=[])
    shortcuts._run = lambda name: s["ran"].append(name)
    main = Gui.getMainWindow()
    for name, visible in (("a bar", True), ("a hidden bar", False)):  # (the key of a hidden one does nothing)
        bar = QtWidgets.QToolBar(name, main)
        action = QtGui.QAction(name, main)
        action.setShortcut(QtGui.QKeySequence("F9"))
        action.triggered.connect(lambda _on=False, n=name: s["ran"].append(n))
        bar.addAction(action)
        main.addToolBar(bar)
        bar.setVisible(visible)
        s["bars"] += [bar, action]


def ran():
    from fission180 import shortcuts

    shortcuts._run = s["run"]
    for made in s["bars"]:
        made.deleteLater()
    went("E", ["s", "", ""])
    h.check("E: each ran once", s["ran"] == ["Fission180_Save", "Fission180_Delete", "a bar"], s["ran"])


def nothing(path, **how):
    def step():
        from fission180 import typed_ahead

        went(path, **how)
        h.check("%s: no Extrude opened" % path, panel() is None and not Gui.Control.activeDialog())
        h.check("%s: nothing listens to the keys any more" % path, typed_ahead._state["filter"] is None)

    step.__name__ = "nothing_%s" % path[0]
    return step


h.run(
    "typed_ahead",
    [drawn, extrude, extruded, undo, undone,
     job("a_stopped_job", [(K.Key.Key_E,)], stop=True), nothing("C", kept=[], stopped=True),
     job("a_job_that_asks", [(K.Key.Key_E,)], asks=True), nothing("D", kept=["e"]),
     written_down, job("a_job_with_commands", [(K.Key.Key_S, CTRL), (K.Key.Key_Delete,), (K.Key.Key_F9,)]), ran],
    paced_by="state",
)  # fmt: skip
