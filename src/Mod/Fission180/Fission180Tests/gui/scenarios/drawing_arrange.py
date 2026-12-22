# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions with real clicks on the sheet.

The filleted block (drawing_fixtures.block: 60 x 40, R5 corners, a 12 mm hole in its middle),
base view Top at 1:1 at (150, 180), so its bottom edge is at y 160. Three level lengths and an
upright one are put on by script: 25 (left corner to the hole) at y 148, 50 (the bottom edge)
at y 120, the same 50 along the top edge at y 136, the height 30 to the left.

A  From the ribbon: a dialog with Type Stack and Spacing 8 mm. A click on paper says what to
   click. The 25 is the base; the two 50s come to y 140 and 132 as they are clicked.
B  The upright one: refused with a reason; the others stay arranged.
C  Spacing 10: y 138 and 128. A second click on one lets it go: back at its own place.
D  OK, one Undo puts everything back, Redo brings it again.
E  Cancel puts everything back and leaves no undo step."""

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

import FreeCAD as App
from PySide import QtCore
from PySide6 import QtTest

BASE = (150.0, 180.0)
state = {}


def new_design():
    s.new_design("Arrange")()
    fx.block(App.ActiveDocument)
    h.fit()


def make():
    from fission180 import drawing, drawing_annot

    view = d.bases()[0]
    at = lambda u, v: drawing.local_to_page(view, (u, v))  # noqa: E731
    corner = drawing_annot.vertex_at(view, (-25.0, -20.0))
    right = drawing_annot.vertex_at(view, (25.0, -20.0))
    top = [drawing_annot.vertex_at(view, (x, 20.0)) for x in (-25.0, 25.0)]
    side = [drawing_annot.vertex_at(view, (-30.0, y)) for y in (-15.0, 15.0)]
    hole = drawing.center_vertex(view, (0.0, 0.0))
    add = drawing.add_dimension
    state["base"] = add(view, [corner, hole], "DistanceX", at(-12, -32)).Name
    state["low"] = add(view, [corner, right], "DistanceX", at(0, -60)).Name
    state["mid"] = add(view, top, "DistanceX", at(0, -44)).Name
    state["up"] = add(view, side, "DistanceY", at(-45, 0)).Name
    App.ActiveDocument.recompute()
    state["undos"] = App.ActiveDocument.UndoCount


def spot(name):
    from fission180 import drawing_annot

    return drawing_annot.dimension_line_offset(App.ActiveDocument.getObject(state[name]))


def heights():
    """(as if the view stood exactly at BASE: a click puts it within a pixel of it)"""
    from fission180 import drawing

    off = drawing.view_position(d.bases()[0])[1] - BASE[1]
    return [round(spot(n)[1] - off, 3) for n in ("base", "low", "mid")]


def click(name):
    d.click_at(*spot(name))


def message():
    p = d.panel_of("ArrangePanel")
    return p.message.text() if p is not None else ""


# -- A ------------------------------------------------------------------------------------------
def a_start():
    h.check("where they stand", heights() == [148.0, 120.0, 136.0], heights())
    d.group_menu("DIMENSIONS", "Arrange Dimensions")


def a_dialog():
    p = d.panel_of("ArrangePanel")
    if h.check("the dialog", p is not None, d.panel()):
        h.check("Stack", p.type.currentText() == "Stack", p.type.currentText())
        h.check("8 mm", abs(p.spacing.mm() - 8.0) < 1e-6, p.spacing.mm())
        d.click_at(380, 240)


def a_paper():
    h.check("says what to click", "length or an angle" in message(), message())
    click("base")


def a_low():
    h.check("asks for the others", "to arrange" in d.panel().hint.text(), d.panel().hint.text())
    click("low")


def a_mid():
    h.check("the first comes to 140", heights() == [148.0, 140.0, 136.0], heights())
    click("mid")


def a_both():
    # (same length: the one that stood nearer the part, 136, stays nearer)
    h.check("both, 8 mm apart", heights() == [148.0, 132.0, 140.0], heights())
    h.shot("drawing_arrange_dialog")
    click("up")


# -- B ------------------------------------------------------------------------------------------
def b_refused():
    h.check("an upright one is refused", "parallel" in message(), message())
    h.check("the others stay", heights() == [148.0, 132.0, 140.0], heights())
    d.type_into(d.panel().spacing, "10")
    QtTest.QTest.keyClick(d.panel().spacing, QtCore.Qt.Key_Tab)  # (leaving the box keeps it)


# -- C ------------------------------------------------------------------------------------------
def c_spacing():
    h.check("10 mm apart", heights() == [148.0, 128.0, 138.0], heights())
    click("mid")


def c_let_go():
    h.check("let go: back where it was", heights() == [148.0, 138.0, 136.0], heights())
    click("mid")


def c_again():
    h.check("clicked again", heights() == [148.0, 128.0, 138.0], heights())
    d.ok()


# -- D ------------------------------------------------------------------------------------------
def d_done():
    h.check("the dialog is gone", d.panel() is None, d.panel())
    h.check("OK keeps them", heights() == [148.0, 128.0, 138.0], heights())
    count = App.ActiveDocument.UndoCount
    h.check("one undo step", count == state["undos"] + 1, (state["undos"], count))
    d.undo()


def d_undone():
    h.check("Undo", heights() == [148.0, 120.0, 136.0], heights())
    d.redo()


def d_redone():
    h.check("Redo", heights() == [148.0, 128.0, 138.0], heights())
    state["undos"] = App.ActiveDocument.UndoCount
    d.group_menu("DIMENSIONS", "Arrange Dimensions")


# -- E ------------------------------------------------------------------------------------------
def e_base():
    click("base")


def e_low():
    click("low")


def e_cancel():
    h.check("arranged at 8 mm", heights() == [148.0, 140.0, 138.0], heights())
    d.cancel()


def e_done():
    h.check("the dialog is gone after Cancel", d.panel() is None, d.panel())
    h.check("Cancel puts them back", heights() == [148.0, 128.0, 138.0], heights())
    count = App.ActiveDocument.UndoCount
    h.check("and leaves no undo step", count == state["undos"], (state["undos"], count))


h.run(
    "drawing_arrange",
    [new_design]
    + d.drawing_steps("sheet", base_at=BASE, scale="1:1", orientation="Top", style="Visible Edges")
    + [
        make,
        a_start,
        a_dialog,
        a_paper,
        a_low,
        a_mid,
        a_both,
        b_refused,
        c_spacing,
        c_let_go,
        c_again,
        d_done,
        d_undone,
        d_redone,
        e_base,
        e_low,
        e_cancel,
        e_done,
    ],
    paced_by="state",
)
