# SPDX-License-Identifier: LGPL-2.1-or-later
"""Careless keys and values in the first hour (hunt of 2026-12-21, first-hours). Real mouse and
keyboard, a new install's settings.

A  Ctrl+S in the middle of a sketch: the Save window; Save, and the sketch is open again as it was
   looked at (Ctrl+S threw a beginner out of the sketch). Ctrl+S again, Cancel: the same.
B  E, 0, Enter: refused; -5 typed next replaces the 0 (it read "0-5"): 5 down.
C  Edit Extrude: abc, Enter: refused in words; 10 typed next replaces it (it read "abc10").
D  H (Hole) and Esc, F and Esc, Q and Esc: nothing made, nothing open, no undo step more.
E  E with nothing left to extrude: the number typed is not lost and nothing is made. Then a face,
   and "10mm" and Enter typed while the program is busy: made (Enter came before the digits).
   3 and Enter, let go of while the program computes (FreeCAD drops the release): made.
F  The Undo button to the very beginning and past it, then Redo to the end: the same part.
"""

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s


def zoom():
    return round(h.view().getCameraNode().height.getValue(), 4)


def a_sketch():
    from PySide import QtCore

    from Fission180Tests.gui import x_input as x

    b.start("careless")
    b.new_design()
    b.plane("XY")
    b.key("r")
    h.settle()
    b.draw((-30, -10), (30, 10))
    b.end_tool()
    x.wheel(3, QtCore.QPoint(500, 300))
    h.settle()
    s["zoom"] = zoom()
    s["curves"] = h.in_sketch().GeometryCount
    b.save_as_new("careless")


a_sketch.done = lambda: h.in_sketch() is not None
a_sketch.done_what = "the sketch open again after saving"


def a_back():
    h.check("A Ctrl+S: back in the sketch, looked at as before",
            h.in_sketch().GeometryCount == s["curves"] and zoom() == s["zoom"], (zoom(), s["zoom"]))
    b.key("c")
    h.settle()
    b.at(0, 0)
    h.settle()
    b.type_text("8\n")
    h.settle()
    b.end_tool()
    b.key("s", "ctrl")
    h.wait_for(lambda: b.dialog() is not None, "the Version Description")
    b.button("Cancel")


a_back.done = lambda: b.dialog() is None and h.in_sketch() is not None
a_back.done_what = "the sketch open again after Cancel"


def b_zero():
    h.check("A the circle is in the sketch", h.in_sketch().GeometryCount == s["curves"] + 1)
    b.finish()
    b.key("e")
    h.settle()
    b.on_part(-20, 0, 0)
    h.settle()
    b.type_text("0\n")
    h.settle()
    h.check("B 0 is refused in words", "must not be zero" in b.said(), b.said())
    b.finish_with("-5")


def b_down():
    s["volume"] = b.volume()
    box = b.solids()[0][2] if b.solids() else None
    h.check("B -5 typed after the refused 0: 5 down", box is not None and b.near(box.ZMin, -5) and b.near(box.ZMax, 0), box)
    b.step("Extrude 1", twice=True)
    b.field(b.panel().distance.widget, "abc\n")
    h.settle()
    h.check("C abc is refused in words", "abc" in b.said(), b.said())
    b.finish_with("-10")


def c_replaced():
    h.check("C -10 typed after the refused abc: 10 down", b.near(b.volume(), 2 * s["volume"], 0.01),
            (b.volume(), s["volume"]))
    s["volume"] = b.volume()
    s["steps"] = list(App.ActiveDocument.UndoNames)
    for key in "hfq":
        b.key(key)
        h.settle()
        b.close_tool()
    h.check("D three tools opened and left: nothing made", list(App.ActiveDocument.UndoNames) == s["steps"],
            (App.ActiveDocument.UndoNames, s["steps"]))
    b.key("e")
    h.settle()
    b.type_text("7\n")
    h.settle()
    h.check("E the 7 waits for a profile", b.panel() is not None and b.near(b.volume(), s["volume"]),
            (b.panel(), b.volume()))
    b.close_tool()


def e_typed_ahead():
    """E, a face, "10mm" and Enter typed while the program was still busy: Enter was taken
    before the digits (which reach the value box a moment later), and refused the empty 0."""
    b.key("e")
    h.settle()
    b.on_part(-20, 0, 0)
    h.settle()
    b.type_while_busy("10mm\n")
    h.settle()
    h.check("E 10mm and Enter typed ahead: made", b.panel() is None and b.near(b.volume(), 2 * s["volume"], 0.01),
            (b.volume(), s["volume"], b.said()))
    b.close_tool()
    s["volume"] = b.volume()
    b.key("e")
    h.settle()
    b.on_part(-20, 0, b.solids()[0][2].ZMax)
    h.settle()
    b.type_text("3")
    b.lose_release_of("enter")
    h.wait_for(lambda: b.panel() is None, "the dialog to close though Enter's release was lost")
    h.settle()
    h.check("E Enter let go of while the program computes: made", b.volume() > s["volume"], b.volume())
    s["volume"] = b.volume()


def f_to_the_start():
    for _i in range(40):
        if not App.ActiveDocument.UndoNames:
            break
        b.top_button("Undo")
        h.settle()
    b.top_button("Undo")  # (once more than there is)
    h.settle()
    h.check("F Undo to the beginning: an empty design", b.titles() == [] and not b.solids(), (b.titles(), b.solids()))
    for _i in range(40):
        if not App.ActiveDocument.RedoNames:
            break
        b.top_button("Redo")
        h.settle()
    h.check("F Redo to the end: the same part in view", b.near(b.volume(), s["volume"]) and b.in_view() == {"Body1"},
            (b.volume(), s["volume"], b.in_view()))
    b.say_nothing_wrong("F")


h.run(
    "first_hours_careless",
    [a_sketch, a_back, b_zero, b_down, c_replaced, e_typed_ahead, f_to_the_start],
    paced_by="state",
)
