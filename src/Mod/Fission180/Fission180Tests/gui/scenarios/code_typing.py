# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > CREATE > Code: the words that fit pop up while one types, all by keyboard; the line of help; the bracket's
partner; a program that looks at a body of the design, which then changes and is deleted.

By hand: the cap is as wide as the Lid (30) and 5 high: 30 x 10 x 5 = 1500 mm3."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from fission180 import bodies, code_step, code_ui, mass_exact, timeline_ops

s = {}
Key = QtCore.Qt


def panel():
    p = code_ui.CodePanel.last
    return p if p is not None and not p._closed else None


def quiet():
    p = panel()
    return p is not None and p.job is None and not p._typed_timer.isActive() and not p.dirty \
        and not p._timer.isActive()


def box():
    return panel().editor


def key(what, how=QtCore.Qt.NoModifier):
    QtTest.QTest.keyClick(box(), what, how)


def write(text):
    QtTest.QTest.keyClicks(box(), text)


def shown():
    return [box().fitting.item(i).text() for i in range(box().fitting.count())] if box().list_open() else []


def volume(step):
    return mass_exact.volume(step.Shape)


def start():
    s["doc"] = App.newDocument("CodeTyping")
    s["doc"].UndoMode = 1
    step = code_step.build(s["doc"], "w = param('w', 30, 'mm')\nmake(box(w, 20, 10))")
    s["lid"] = bodies.body_of(step)
    s["lid"].Label = "Lid"
    s["base"] = step
    timeline_ops.recompute(s["doc"])
    Gui.runCommand("Fission180_Code")


start.done = lambda: quiet() and panel().target is not None


def names_of_the_design():
    box().setFocus()
    key(Key.Key_A, Key.ControlModifier)
    write('lid = body("')
    h.check("the names of the bodies pop up in the quotes", "Lid" in shown(), shown())
    h.check("the list does not take the keyboard", box().hasFocus())
    write("Li")
    h.check("and get fewer", shown() == ["Lid"], shown())
    key(Key.Key_Return)
    h.check("Enter puts the name in", box().toPlainText() == 'lid = body("Lid"', box().toPlainText())
    write(")")
    key(Key.Key_Return)
    h.check("with no list open Enter is a new line", box().blockCount() == 2 and not box().list_open(),
            box().toPlainText())


def after_an_emoji():
    """Qt counts one as two places: the list put its word a letter too late, over what stood there."""
    key(Key.Key_A, Key.ControlModifier)
    write("x")
    box().replace_all("# \U0001f600\U0001f600 (a)\nx = (1)")
    key(Key.Key_End, Key.ControlModifier)
    marks = [m.cursor.selectedText() for m in box().extraSelections() if m.cursor.hasSelection()]
    h.check("after emoji the brackets are marked where they are", sorted(marks) == ["(", ")"], marks)
    write(" + bod")
    key(Key.Key_Return)
    h.check("and a word from the list stands where it was typed", box().toPlainText().endswith(")\nx = (1) + body("),
            box().toPlainText())
    key(Key.Key_A, Key.ControlModifier)
    write("lid = body('Lid')")
    key(Key.Key_Return)


def words_that_fit():
    write("part = b")
    found = shown()
    h.check("words with their values pop up", "box(width, depth, height)" in found and any(
        one.startswith("body(name)") for one in found), found)
    first = box().fitting.currentRow()
    key(Key.Key_Down)
    key(Key.Key_Down)
    h.check("Down goes down in it", box().fitting.currentRow() == first + 2, box().fitting.currentRow())
    h.check("the line below says what the lit word does", box().fitting.row().help[:20] in
            panel().about.text().replace("&nbsp;", ""), panel().about.text())


def seen():
    h.shot("a-list")
    box().fitting.grab().save(h.os.path.join(h.OUT_DIR, "code_typing-list.png"))


seen.ready = lambda: box().list_open()


def take_one():
    key(Key.Key_Up)
    key(Key.Key_Up)
    write("o")
    while not (box().fitting.row() and box().fitting.row().shown.startswith("box")):
        key(Key.Key_Down)
    key(Key.Key_Tab)
    h.check("Tab takes one", box().toPlainText().endswith("part = box("), box().toPlainText())
    h.check("the value that is next is marked", "<u>width</u>" in panel().about.text(), panel().about.text())
    write("lid.si")
    key(Key.Key_Return)
    h.check("after a dot only what goes with a dot", box().toPlainText().endswith("box(lid.size()"),
            box().toPlainText())
    write("[0], ")
    h.check("then the next value", "<u>depth</u>" in panel().about.text(), panel().about.text())
    write("10, 5)")


def brackets():
    marks = [m for m in box().extraSelections() if m.cursor.hasSelection()]
    text = box().toPlainText()
    places = sorted(m.cursor.selectionStart() for m in marks)
    h.check("the bracket and its partner are marked", places == [text.index("box(") + 3, len(text) - 1], places)
    write(")")
    alone = [m for m in box().extraSelections() if m.cursor.hasSelection()
             and m.format.background().color().name() == box().look["alone"]]
    h.check("one without a partner is red", [m.cursor.selectionStart() for m in alone] == [len(text)],
            [m.cursor.selectionStart() for m in alone])
    h.shot("b-brackets")
    key(Key.Key_Backspace)
    key(Key.Key_Return)


def escape():
    write("ma")
    h.check("a list again", bool(shown()), shown())
    key(Key.Key_Escape)
    h.check("Esc closes the list and nothing else", not box().list_open() and box().hasFocus()
            and box().toPlainText().endswith("ma"), box().toPlainText())
    key(Key.Key_Space, Key.ControlModifier)
    h.check("Ctrl+Space brings it back", any(one.startswith("make(") for one in shown()), shown())
    while not box().fitting.row().shown.startswith("make("):
        key(Key.Key_Down)
    key(Key.Key_Return)
    write("part)")
    key(Key.Key_Home)


escape.done = lambda: quiet() and panel().wrong is None and panel().ran[0].endswith("make(part)")


def made():
    h.check("the dialog is still there", panel() is not None)
    h.check("the program that was typed makes the part", abs(volume(panel().target) - 1500) < 1e-6,
            (volume(panel().target), box().toPlainText()))
    h.shot("c-made")
    s["step"] = panel().target
    h.task_button("OK")


made.done = lambda: panel() is None


def follows():
    s["base"].Value_w = 50
    s["doc"].recompute()


follows.done = lambda: abs(volume(s["step"]) - 2500) < 1e-6


def gone():
    h.check("the body changed: the step follows", abs(volume(s["step"]) - 2500) < 1e-6, volume(s["step"]))
    timeline_ops.delete_bodies(s["doc"], [s["lid"].Name])


gone.done = lambda: "Invalid" in s["step"].State


def red():
    said = timeline_ops.problem(s["step"])
    h.check("the body is gone: the step is red and names it", said[0] == "error" and "Lid" in said[1]
            and "line 1" in said[1], said)
    h.shot("d-red")
    Gui.runCommand("Std_Undo")


red.done = lambda: "Invalid" not in s["step"].State and abs(volume(s["step"]) - 2500) < 1e-6


def back():
    h.check("Undo brings both back", abs(volume(s["step"]) - 2500) < 1e-6, volume(s["step"]))


h.run("code_typing", [start, names_of_the_design, after_an_emoji, words_that_fit, seen, take_one, brackets, escape, made, follows, gone, red, back],
      paced_by="state")
