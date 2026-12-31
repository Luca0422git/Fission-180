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
H  A value typed while that goes on ends it; it begins anew, and all three follow the value.
I  OK while that goes on: all three are cut.
J  Cancel while that goes on: nothing is cut, nothing worked out is kept.
K  The dialog open first, then the click on the face: as in G.
R  Started from a face, and the hole's place typed at the second piece: as when it is typed with nothing waiting.
S  The same with a value that leaves nothing of the plate.
T  The same with the face cleared: the hole goes, the plates are whole.
U  The face cleared after the last piece, while the mouse still moves and the preview waits for it to rest.
L  A value typed once all is there: the hole itself first, then each other plate, then all that hangs on them, a few
   steps at a time; OK then computes nothing and asks nothing again.
M  Typed over between two of those: it begins anew, and all three follow the last value.
N  A value that leaves nothing of the plate says the same, and leaves the same, as where all is done at once;
   the next one is well.
O  With the mouse button down, as while the arrow is dragged, all of it is done at once.
P  OK between two pieces: all three are cut to the value typed.
V  OK in the middle of a cut: that cut is brought to its end, no plate is cut twice; W Cancel there: nothing is left of it.
Q  Edited, a value typed, Cancel between two pieces: as before the edit.
"""

import math
import time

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


def cut(name, *times, wide=6.0):
    got = [o[1] for o in b.solids()]
    want = [PLATE - n * HOLE * (wide / 6.0) ** 2 for n in times]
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
    a piece of the other bodies: the second, the first after a whole CUT, or one IN_A_CUT. `came`: how many there were."""

    CUT, IN_A_CUT = "after the first of the two cuts", "in the middle of it"

    def __init__(self, meanwhile=None, at=2):
        self.meanwhile, self.at, self.came = meanwhile, at, None
        self.pieces, self.cuts, self.whole, self.holes, self.asked = 0, 0, 0, 0, []
        self.before = []  # (holes computed, plates cut) before each piece
        self.steps = []  # (piece, name) of every other step computed

    def slotRecomputedObject(self, obj):
        if obj.TypeId == "PartDesign::Hole":
            self.holes += 1
        else:
            self.steps.append((self.pieces, obj.Name))

    def __enter__(self):
        from fission180 import extrude_bodies, hole_ui, piecewise, proposed_operation

        panel = hole_ui.HolePanel
        self.was = hole_ui.MANY_BODIES, panel._next_piece, panel._other_bodies, extrude_bodies._cut_or_kept
        self.at_once, proposed_operation.AT_ONCE = proposed_operation.AT_ONCE, 0.0  # (each piece in a turn of its own)

        def piece(this):
            self.pieces += 1
            self.before.append((self.holes, self.cuts))
            now = {self.CUT: self.whole == 1, self.IN_A_CUT: self.cuts == 1 and not self.whole}.get(self.at, self.pieces == self.at)
            if now and self.meanwhile is not None and self.came is None:
                self.came = self.pieces
                self.meanwhile(this)
            return self.was[1](this)

        def others(this, *told, **more):
            made = this.target is not None and this.target.isValid() and not this.target.Shape.isNull()
            self.asked.append((bool(Gui.Control.activeDialog()), made))
            return self.was[2](this, *told, **more)

        cut = extrude_bodies._cut_or_kept

        @piecewise.in_pieces
        def one_cut(*args):
            self.cuts += 1
            found = yield from cut.pieces(*args)
            self.whole += 1
            return found

        hole_ui.MANY_BODIES, panel._next_piece, panel._other_bodies = 2, piece, others
        extrude_bodies._cut_or_kept = one_cut
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_):
        from fission180 import extrude_bodies, hole_ui, proposed_operation

        App.removeDocumentObserver(self)
        proposed_operation.AT_ONCE = self.at_once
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
        h.check("G in pieces: which bodies, each of the three, more than one for each cut", seen.pieces >= 9, seen.pieces)
        h.check("G each other plate is cut once, not again by its step", seen.cuts == 2, seen.cuts)
        h.check("G the hole itself is computed once", seen.holes == 1, seen.holes)
        h.check("G the row names three", e.row("Bodies to Cut").text() == "3 bodies", b.said())
        cut("G all three in the preview", 1, 1, 1)
        e.ok()


def g_done():
    cut("G all three are cut", 1, 1, 1)
    b.undo(1)
    cut("G undone", 0, 0, 0)


def typed(panel, text="6.0", field="diameter"):
    widget = getattr(panel, field).widget
    edit = widget.findChild(QtWidgets.QLineEdit) or widget
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, text)


def h_typed_meanwhile():
    def smaller(panel):
        typed(panel)
        s["left"] = panel

    with Watched(smaller) as seen:
        on_the_top()
        h.check("H a value typed ends the pieces, its own follow", seen.pieces >= 2 + 9 and seen.cuts == 2, (seen.pieces, seen.cuts))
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

    with Watched(cancel, at=Watched.CUT) as seen:
        on_the_top()
        h.check("J one cut was there already", s.get("ahead") == 1 and seen.cuts == 1, (s.get("ahead"), seen.cuts))
        h.check("J Cancel ends the pieces", seen.pieces == seen.came and b.panel() is None, (seen.pieces, seen.came))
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
        h.check("K the other plates in pieces, as in G", seen.pieces >= 9 and seen.cuts == 2, (seen.pieces, seen.cuts))
        h.check("K the hole itself is computed once", seen.holes == 1, seen.holes)
        cut("K all three in the preview", 1, 1, 1)
        e.ok()
    cut("K all three are cut", 1, 1, 1)
    b.undo(1)
    cut("K undone", 0, 0, 0)
    b.say_nothing_wrong("K")


def what_there_is():
    left = [round(o.Shape.Volume, 3) for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]
    return b.panel().message.text(), left, sorted(map(str, b.broken()))


def done_at_the_start(letter, change, meanwhile=None):
    """`change` at the second piece of a dialog that starts from a face (or when `meanwhile` does it): as when nothing
    waits any more."""
    on_the_top()
    before = what_there_is()
    change(b.panel())
    h.settle()
    at_once = what_there_is()
    h.check(letter + " it changes the plates", at_once[1] != before[1], (before, at_once))
    b.panel().reject()
    h.settle()
    with Watched(meanwhile or change) as seen:
        on_the_top()
        h.settle()
        h.check(letter + " it came at the second piece", seen.pieces >= 2, seen.pieces)
        meanwhile = what_there_is()
        b.panel().reject()
        h.settle()
    h.check(letter + " the same as when nothing waits", meanwhile == at_once, (meanwhile, at_once))
    cut(letter + " cancelled", 0, 0, 0)
    b.say_nothing_wrong(letter)


def r_place_at_the_start():
    done_at_the_start("R", lambda panel: typed(panel, "20", "pos_x"))  # (half of the hole is beside the plates then)


def s_too_wide_at_the_start():
    done_at_the_start("S", lambda panel: typed(panel, "100"))


def t_face_cleared_at_the_start():
    done_at_the_start("T", lambda panel: panel.clear_field("face"))


def u_face_cleared_while_the_mouse_moves():
    put_off = []

    def moves(panel):
        tick = panel._tick

        def ticked():  # (the last piece calls it)
            panel._tick = tick
            panel._waits_rest, panel._last_motion = True, time.perf_counter()
            tick()
            put_off.append(panel._timer.isActive() and panel.target is not None)
            panel.clear_field("face")

        panel._tick = ticked

    done_at_the_start("U", lambda panel: panel.clear_field("face"), moves)
    h.check("U the preview waited for the mouse", put_off == [True], put_off)


def l_typed_later():
    from fission180 import extrude_bodies

    on_the_top()
    cut("L the dialog is open", 1, 1, 1)
    with Watched() as seen:
        typed(b.panel(), "8")
        h.settle()
        h.check("L the hole is there before the others are looked at", seen.before[:1] == [(1, 0)], seen.before)
        h.check("L in pieces: which bodies, each of the three, more than one for each cut", seen.pieces >= 9, seen.pieces)
        h.check("L each other plate is cut once", seen.cuts == 2, seen.cuts)
        h.check("L the hole itself is computed once", seen.holes == 1, seen.holes)
        h.check("L nothing worked out is kept", not extrude_bodies._AHEAD, len(extrude_bodies._AHEAD))
        names = [name for _piece, name in seen.steps]
        h.check("L what hangs on them is computed, each step once", len(names) >= 5 and len(names) == len(set(names)), names)
        h.check("L a few steps at a time", len({piece for piece, _name in seen.steps}) >= 3, seen.steps)
        cut("L all three follow the value", 1, 1, 1, wide=8.0)
    asked, way = [], extrude_bodies.bodies_in_way
    extrude_bodies.bodies_in_way = lambda *args: asked.append(True) or way(*args)
    try:
        with Watched() as seen:
            h.check("L OK closes it", b.panel().accept() is True)
    finally:
        extrude_bodies.bodies_in_way = way
    h.check("L OK computes nothing again", not seen.holes and not seen.steps and not seen.cuts, (seen.holes, seen.steps))
    h.check("L OK does not ask again which bodies the hole meets", not asked, len(asked))
    cut("L all three are cut to it", 1, 1, 1, wide=8.0)
    b.undo(1)
    cut("L undone", 0, 0, 0)
    on_the_top()


def m_typed_over():
    with Watched(lambda panel: typed(panel, "7"), at=Watched.CUT) as seen:
        typed(b.panel(), "5")
        h.settle()
        h.check("M it begins anew", seen.pieces >= seen.came + 9 and seen.cuts == 1 + 2, (seen.came, seen.pieces, seen.cuts))
        h.check("M the hole is computed once for each value", seen.holes == 2, seen.holes)
        cut("M all three follow the last value", 1, 1, 1, wide=7.0)


def n_too_wide():
    def tried():
        typed(b.panel(), "100")
        h.settle()
        found = what_there_is()
        typed(b.panel(), "6.0")
        h.settle()
        return found

    at_once = tried()
    cut("N well again", 1, 1, 1)
    with Watched() as seen:
        in_pieces = tried()
        h.check("N the value after it goes in pieces", seen.pieces >= 7, seen.pieces)
        cut("N well again, in pieces", 1, 1, 1)
    h.check("N the same is said and left of the plates", in_pieces == at_once, (in_pieces, at_once))
    h.check("N something is said about it", bool(at_once[0].strip()), at_once)


def o_button_down():
    from fission180 import taskui

    was, panel = taskui.button_held, b.panel()
    with Watched() as seen:
        taskui.button_held, panel._slow = lambda: True, lambda: False  # (a preview that keeps up with the drag)
        try:
            typed(panel, "8")
            h.settle()
        finally:
            taskui.button_held = was
            del panel._slow
        h.check("O all at once", seen.pieces == 0 and seen.holes == 1, (seen.pieces, seen.holes))
        cut("O all three follow", 1, 1, 1, wide=8.0)


def p_ok_meanwhile():
    with Watched(lambda panel: h.check("P OK closes it", panel.accept() is True)) as seen:
        typed(b.panel(), "6.0")
        h.settle()
        h.check("P OK ends the pieces", seen.pieces == 2 and b.panel() is None, seen.pieces)
        h.check("P each other plate is cut once", seen.cuts == 2, seen.cuts)
    cut("P all three are cut to it", 1, 1, 1)
    b.say_nothing_wrong("P")


def v_ok_in_a_cut():
    """OK in the middle of a cut: that cut is brought to its end, not made a second time by the plate's step."""
    e.edit("Hole 1")
    with Watched(lambda panel: h.check("V OK closes it", panel.accept() is True), at=Watched.IN_A_CUT) as seen:
        typed(b.panel(), "7")
        h.settle()
        h.check("V it was in the middle of the first cut", seen.came is not None and seen.pieces == seen.came, seen.came)
        h.check("V each other plate is cut once", seen.cuts == 2, seen.cuts)
        h.check("V the hole itself is computed once", seen.holes == 1, seen.holes)
    cut("V all three are cut to it", 1, 1, 1, wide=7.0)
    b.undo(1)
    cut("V undone", 1, 1, 1)
    b.say_nothing_wrong("V")


def w_cancelled_in_a_cut():
    from fission180 import extrude_bodies

    e.edit("Hole 1")
    with Watched(lambda panel: panel.reject(), at=Watched.IN_A_CUT) as seen:
        typed(b.panel(), "8")
        h.settle()
        h.check("W Cancel ends the pieces", seen.pieces == seen.came and b.panel() is None, (seen.pieces, seen.came))
        h.check("W nothing worked out is kept", not extrude_bodies._AHEAD, len(extrude_bodies._AHEAD))
    cut("W as before the edit", 1, 1, 1)
    b.say_nothing_wrong("W")


def q_cancelled_edit():
    e.edit("Hole 1")
    with Watched(lambda panel: panel.reject(), at=Watched.CUT) as seen:
        typed(b.panel(), "8")
        h.settle()
        h.check("Q Cancel ends the pieces", seen.pieces == seen.came and b.panel() is None, (seen.pieces, seen.came))
    cut("Q as before the edit", 1, 1, 1)
    b.undo(1)
    cut("Q undone", 0, 0, 0)
    b.say_nothing_wrong("Q")
    h.shot("end")


h.run(
    "hole_through_bodies",
    [a_first, a_others, a_hole, b_leave_out, c_edit, c_back, d_pattern, e_hidden, f_undone, g_from_a_face, g_done, h_typed_meanwhile,
     i_ok_meanwhile, j_cancelled_meanwhile, k_clicked_in_the_dialog, r_place_at_the_start, s_too_wide_at_the_start,
     t_face_cleared_at_the_start, u_face_cleared_while_the_mouse_moves, l_typed_later, m_typed_over, n_too_wide, o_button_down, p_ok_meanwhile, v_ok_in_a_cut,
     w_cancelled_in_a_cut, q_cancelled_edit],
    paced_by="state",
)
