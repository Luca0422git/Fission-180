# SPDX-License-Identifier: LGPL-2.1-or-later
"""TEXT > Hole and Thread Note with real clicks (known issue fixed 2026-12-18: drawings had no
Hole and Thread Note). The plate of the drawing2_* scenarios (drawing2_steps: two 10 mm holes
through it, round cuts), its Top view at 1:1.

A  TEXT > Hole and Thread Note: a click on empty paper and one on the plate's straight edge are
   refused (click a hole's edge); a click on hole 1's edge, then below left of it: a note
   "⌀10.00 THRU" with its arrow on the hole's circle; OK closes the dialog.
B  Ctrl+Z takes the note away (one undo step), Ctrl+Y brings it back.
C  The hole made 12 across in the design (by script, one undo step): the note says ⌀12.00.
D  Two holes noted in one go, then Esc: both notes stay, one Ctrl+Z takes both back; Cancel leaves
   nothing.
"""

from PySide import QtCore

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

DIA = "\u2300"
state = {}


def notes():
    return w.annotations("holenote")


def text(obj):
    from fission180 import drawing_annot

    return drawing_annot.describe(obj).split("\n") if obj is not None else None


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("TEXT", "Hole and Thread Note")


def a_paper():
    p = d.panel_of("HoleNotePanel")
    if h.check("the Hole and Thread Note dialog", p is not None, d.panel()):
        d.click_at(380, 250)


def a_paper_refused():
    p = d.panel_of("HoleNotePanel")
    said = p.message.text() if p is not None else ""
    h.check("empty paper: it asks for a hole's edge", "hole" in said, said)
    w.click(10.0, -25.0)  # the plate's bottom edge (straight)


def a_line_refused():
    p = d.panel_of("HoleNotePanel")
    said = p.message.text() if p is not None else ""
    h.check("a straight edge: it asks for a hole's edge", "hole" in said, said)
    h.check("no note yet", not notes(), notes())
    w.click(*w.hole_top(w.HOLE1))


def a_place():
    w.move(-45.0, -35.0)
    w.click(-50.0, -40.0)


def a_made():
    from fission180 import drawing, drawing_annot

    found = notes()
    if not h.check("a note was made", len(found) == 1, found):
        return
    obj = found[0]
    h.check("it says ⌀10.00 THRU", text(obj) == [DIA + "10.00 THRU"], text(obj))
    p = d.panel_of("HoleNotePanel")
    shown = p.shown.text() if p is not None else ""
    h.check("the dialog shows it", shown == DIA + "10.00 THRU", shown)
    data = drawing_annot.annotation_data(obj)
    tip = drawing_annot.page_point(w.base(), data["anchor"])
    centre = drawing.local_to_page(w.base(), w.HOLE1)
    gap = ((tip[0] - centre[0]) ** 2 + (tip[1] - centre[1]) ** 2) ** 0.5
    h.check("its arrow on the hole's circle", abs(gap - w.HOLE_R) < 1e-3, (tip, centre, gap))
    w.ok()


def a_closed():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    d.undo()


# -- B ------------------------------------------------------------------------------------------
def b_undone():
    h.check("Ctrl+Z: the note is gone", not notes(), notes())
    d.redo()


def b_redone():
    h.check("Ctrl+Y: it is back", len(notes()) == 1, notes())


# -- C ------------------------------------------------------------------------------------------
def c_change():
    import FreeCAD as App

    doc = App.ActiveDocument
    doc.openTransaction("Hole size")
    doc.getObject("Hole1").Radius = 6.0
    doc.commitTransaction()
    doc.recompute()


def c_followed():
    h.wait_for(
        lambda: notes() and text(notes()[0]) == [DIA + "12.00 THRU"], "the note to say ⌀12.00"
    )
    h.check("the note follows the hole: ⌀12.00 THRU", text(notes()[0]) == [DIA + "12.00 THRU"])


# -- D ------------------------------------------------------------------------------------------
def d_place():
    w.move(-45.0, -35.0)
    w.click(-50.0, -40.0)


def d_second():
    p = d.panel_of("HoleNotePanel")
    said = p.message.text() if p is not None else "closed"
    h.check("the command stays for the next hole", p is not None and not said, said)
    w.click(*w.hole_top(w.HOLE2))


def d_place_second():
    w.move(45.0, -35.0)
    w.click(50.0, -40.0)


def d_both():
    h.check("two notes in one go", len(notes()) == 3, notes())
    d.key(QtCore.Qt.Key_Escape)


def d_kept():
    # (Esc took the note just placed away without a word: drawing workflows 2026-12-22)
    h.check("Esc ends the command", d.panel() is None, d.panel())
    h.check("Esc keeps the notes placed", len(notes()) == 3, notes())
    d.undo()


def d_undone():
    h.check("one Ctrl+Z takes the command back", len(notes()) == 1, notes())


def d_cancel():
    w.click(60.0, -45.0)
    h.check("a note before Cancel", len(notes()) == 2, notes())
    d.cancel()


def d_cancelled():
    h.check("Cancel leaves none of them", len(notes()) == 1, notes())


def d_pick():
    w.click(*w.hole_top(w.HOLE1))


h.run(
    "drawing_hole_note",
    [w.new_design("Holes")]
    + w.sheet_steps()
    + [d.wait_geometry(1500)]
    + [a_command, a_paper, a_paper_refused, a_line_refused, a_place, a_made, a_closed]
    + [b_undone, b_redone, c_change, c_followed]
    + [a_command, d_pick, d_place, d_second, d_place_second, d_both, d_kept, d_undone]
    + [a_command, d_pick, d_cancel, d_cancelled],
    paced_by="state",
)
