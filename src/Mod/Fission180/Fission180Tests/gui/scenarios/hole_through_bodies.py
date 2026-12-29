# SPDX-License-Identifier: LGPL-2.1-or-later
"""One Hole through several bodies (Fusion's Objects to Cut), real mouse and keyboard.

Three plates of 40 x 40 x 10: two on each other, one 200 further down.
A  A hole 5 deep meets one plate: no row. Extents All: all three are cut, also the far one (the hole
   was as long as its own body needs).
B  Bodies to Cut: a click on the middle plate leaves it out; the plate the hole starts on stays. OK.
C  Edited: the middle one is still left out; a click takes it back. Undo, redo.
D  Rectangular Pattern: the second hole goes through all three too.
E  The middle plate hidden: a new hole leaves it alone.
F  Undone to before the holes: whole plates, nothing in error.
G  Started from a picked face in a design with many bodies (the limit is lowered): the hole in its own
   plate is there with the dialog, the other plates are looked at once it is open, one after the other between
   what the person does; OK cuts all three.
H  A value typed while that goes on ends it, and all three follow the value.
I  OK while that goes on: all three are cut.
J  Cancel while that goes on: nothing is cut, nothing worked out is kept.
K  The dialog open first, then the click on the face: as in G.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s
PLATE = 16000.0
HOLE = math.pi * 9 * 10


def cut(name, *times):
    got = [o[1] for o in b.solids()]
    want = [PLATE - n * HOLE for n in times]
    h.check(name, len(got) == 3 and all(b.near(g, w, 0.01) for g, w in zip(got, want)), (got, want))
    h.check(name + ": nothing in error", not b.broken(), b.broken())


def plate(start, distance):
    b.key("e")
    h.settle()
    if "1 profile" not in b.said():  # (the only area shown is taken by itself)
        b.on_part(5, 5, 0)
        h.settle()
    if start:
        e.choose("Start", "Offset")
        e.value("Offset", str(start))
    e.value("Distance", str(distance))
    if start != 0 or distance < 0:
        e.choose("Operation", "New Body")
    e.ok()


def a_first():
    b.start("plates")
    b.new_design()
    b.plane("XY")
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("40\t40\n")
    h.settle()
    b.end_tool()
    b.finish()
    e.from_above()
    plate(0, 10)


def a_others():
    for start, distance in ((0, -10), (-200, -10)):
        e.eye("Sketch 1")
        for body in ("Body1", "Body2"):
            if body in b.in_view():
                e.eye(body)
        e.from_above()
        plate(start, distance)
    for body in ("Body1", "Body2"):
        e.eye(body)
    e.from_above()


def a_hole():
    cut("A three plates", 0, 0, 0)
    b.key("h")
    h.settle()
    b.on_part(-10, 0, 10)
    h.settle()
    e.value("X", "-10")
    e.value("Y", "0")
    e.value("Diameter", "6")
    e.value("Depth", "5")
    h.check("A 5 deep: one body, no row", "Bodies to Cut" not in b.said(), b.said())
    e.choose("Extents", "All")
    h.check("A All: the row names three", e.row("Bodies to Cut").text() == "3 bodies", b.said())
    cut("A all three are cut", 1, 1, 1)


def b_leave_out():
    e.pick("Bodies to Cut")
    b.on_part(20, -20, 5)
    h.settle()
    h.check("B its own plate stays", "always cuts it" in b.said(), b.said())
    b.on_part(20, 0, -5)
    h.settle()
    h.check("B two left", e.row("Bodies to Cut").text() == "2 bodies", b.said())
    e.ok()


def c_edit():
    cut("B the middle plate is whole", 1, 0, 1)
    e.edit("Hole 1")
    h.check("C still two", e.row("Bodies to Cut").text() == "2 bodies", b.said())
    e.pick("Bodies to Cut")
    b.on_part(20, 0, -5)
    h.settle()
    e.ok()


def c_back():
    cut("C taken back", 1, 1, 1)
    b.undo(1)
    cut("C undo", 1, 0, 1)
    b.redo(1)
    cut("C redo", 1, 1, 1)


def d_pattern():
    b.ribbon("Rectangular Pattern")
    h.settle()
    b.step("Hole 1")
    h.settle()
    e.pick("Direction")
    b.on_part(5, -20, 10)
    h.settle()
    e.value("Distance", "20")
    e.ok()


def e_hidden():
    cut("D the pattern goes through all three", 2, 2, 2)
    e.eye("Body2")
    b.key("h")
    h.settle()
    b.on_part(0, 10, 10)
    h.settle()
    e.choose("Extents", "All")
    e.value("Diameter", "6")
    e.ok()


def f_undone():
    cut("E a hidden body is left alone", 3, 2, 3)
    e.eye("Body2")
    b.undo(1)
    cut("F back to two", 2, 2, 2)
    b.undo(3)
    cut("F before the holes", 0, 0, 0)
    b.say_nothing_wrong("F")




class Watched:
    """The Hole dialog in a design with "many" bodies (3): what it does, and `meanwhile(panel)` done before
    piece `at` of the other bodies."""

    def __init__(self, meanwhile=None, at=2):
        self.meanwhile, self.at = meanwhile, at
        self.pieces, self.cuts, self.holes, self.asked = 0, 0, 0, []

    def slotRecomputedObject(self, obj):
        self.holes += obj.TypeId == "PartDesign::Hole"

    def __enter__(self):
        from fission180 import extrude_bodies, hole_ui

        panel = hole_ui.HolePanel
        self.was = hole_ui.MANY_BODIES, panel._next_piece, panel._other_bodies, extrude_bodies._cut_or_kept

        def piece(this):
            self.pieces += 1
            if self.pieces == self.at and self.meanwhile is not None:
                self.meanwhile(this)
            return self.was[1](this)

        def others(this, *told):
            made = this.target is not None and this.target.isValid() and not this.target.Shape.isNull()
            self.asked.append((bool(Gui.Control.activeDialog()), made))
            return self.was[2](this, *told)

        def one_cut(*args):
            self.cuts += 1
            return self.was[3](*args)

        hole_ui.MANY_BODIES, panel._next_piece, panel._other_bodies = 2, piece, others
        extrude_bodies._cut_or_kept = one_cut
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_):
        from fission180 import extrude_bodies, hole_ui

        App.removeDocumentObserver(self)
        panel = hole_ui.HolePanel
        hole_ui.MANY_BODIES, panel._next_piece, panel._other_bodies, extrude_bodies._cut_or_kept = self.was


def on_the_top():
    b.on_part(0, 10, 10)
    h.settle()
    b.key("h")
    h.settle()


def g_from_a_face():
    with Watched() as seen:
        on_the_top()
        h.check("G the others once the dialog is open", seen.asked[:1] == [(True, True)], seen.asked)
        h.check("G in pieces: which bodies, each of the three, a cut in each of two", seen.pieces == 7, seen.pieces)
        h.check("G each other plate is cut once, not again by its step", seen.cuts == 2, seen.cuts)
        h.check("G the hole itself is computed once", seen.holes == 1, seen.holes)
        h.check("G the row names three", e.row("Bodies to Cut").text() == "3 bodies", b.said())
        cut("G all three in the preview", 1, 1, 1)
        e.ok()


def g_done():
    cut("G all three are cut", 1, 1, 1)
    b.undo(1)
    cut("G undone", 0, 0, 0)


def h_typed_meanwhile():
    def typed(panel):
        edit = panel.diameter.widget.findChild(QtWidgets.QLineEdit) or panel.diameter.widget
        edit.selectAll()
        QtTest.QTest.keyClicks(edit, "6.0")

    def smaller(panel):
        typed(panel)
        s["left"] = panel

    with Watched(smaller) as seen:
        on_the_top()
        h.check("H a value typed ends the pieces", seen.pieces == 2, seen.pieces)
        h.check("H it was typed into this dialog", s.get("left") is b.panel() is not None)
        cut("H all three with the value typed", 1, 1, 1)
        e.ok()
    b.undo(1)


def i_ok_meanwhile():
    with Watched(lambda panel: h.check("I OK closes it", panel.accept() is True)) as seen:
        on_the_top()
        h.check("I OK ends the pieces", seen.pieces == 2 and b.panel() is None, seen.pieces)
    cut("I all three are cut", 1, 1, 1)
    b.undo(1)
    cut("I undone", 0, 0, 0)


def j_cancelled_meanwhile():
    from fission180 import extrude_bodies

    def cancel(panel):
        s["ahead"] = len(extrude_bodies._AHEAD)
        panel.reject()

    with Watched(cancel, at=6) as seen:  # (after the first of the two cuts)
        on_the_top()
        h.check("J one cut was there already", s.get("ahead") == 1 and seen.cuts == 1, (s.get("ahead"), seen.cuts))
        h.check("J Cancel ends the pieces", seen.pieces == 6 and b.panel() is None, seen.pieces)
        h.check("J and lets go of what was worked out", not extrude_bodies._AHEAD, len(extrude_bodies._AHEAD))
    cut("J nothing is cut", 0, 0, 0)
    b.say_nothing_wrong("J")


def k_clicked_in_the_dialog():
    with Watched() as seen:
        b.key("h")
        h.settle()
        h.check("K the dialog is open and waits for a face", b.panel() is not None and b.panel().target is None)
        b.on_part(0, 10, 10)
        h.settle()
        h.check("K the other plates in pieces, as in G", (seen.pieces, seen.cuts) == (7, 2), (seen.pieces, seen.cuts))
        h.check("K the hole itself is computed once", seen.holes == 1, seen.holes)
        cut("K all three in the preview", 1, 1, 1)
        e.ok()
    cut("K all three are cut", 1, 1, 1)
    b.undo(1)
    cut("K undone", 0, 0, 0)
    b.say_nothing_wrong("K")
    h.shot("end")


h.run(
    "hole_through_bodies",
    [a_first, a_others, a_hole, b_leave_out, c_edit, c_back, d_pattern, e_hidden, f_undone, g_from_a_face, g_done, h_typed_meanwhile,
     i_ok_meanwhile, j_cancelled_meanwhile, k_clicked_in_the_dialog],
    paced_by="state",
)
