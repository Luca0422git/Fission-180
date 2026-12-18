# SPDX-License-Identifier: LGPL-2.1-or-later
"""Centre marks, centre lines, text and the title block on a drawing, with real clicks.

The filleted block (drawing_fixtures.block), ISO A3, base view Top at 1:1 at (150, 180),
visible edges only.

A  GEOMETRY > Center Mark: a click on the hole: two dash-dot lines cross at its centre,
   3 mm past the circle; the same hole again says it has one; a straight edge says to
   click a circle; Enter ends. Undo removes the mark; Redo brings it back.
B  GEOMETRY > Centerline: the left and the right edge: a centre line midway (x = 0).
C  TEXT > Text: two corners, the text typed, OK: the note is on the sheet.
D  A double-click on the title block: its dialog; Description and Revision typed; OK: the
   fields hold them and are kept (they no longer follow the design). The design renamed:
   the Title follows, the typed Description stays.
E  The title block again, Description typed, Cancel: the old text is back.
F  A click on the note selects it; Del deletes it.
G  The centre line reaches 3 mm past the edges, like the centre marks (drawings bug hunt 2,
   2026-12-18: it stopped at their ends). The design changes (the block 70 long, its hole
   moved 10 mm right; by script): it stays midway between the left and the right edge.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

BASE = (150.0, 180.0)
state = {}


def new_design():
    s.new_design("Marks")()
    fx.block(App.ActiveDocument)
    h.fit()


def base():
    return d.bases()[0]


def at(u, v):
    from fission180 import drawing

    return drawing.local_to_page(base(), (u, v))


def marks():
    from fission180 import drawing

    return drawing.center_marks(base())


def texts():
    from fission180 import drawing

    page = d.page()
    return [o for o in drawing.annotations(page) if o.TypeId == drawing.ANNOTATION] if page else []


def title():
    from fission180 import drawing

    return drawing.title(d.page())


# -- A ------------------------------------------------------------------------------------------
def a_command():
    h.ribbon("Center Mark")


def a_hole():
    h.check("Center Mark dialog", d.panel_of("CenterMarkPanel") is not None, d.panel())
    d.click_at(*at(0, 6))


def a_marked():
    found = marks()
    if not h.check("one centre mark", len(found) == 1, found):
        return
    mark = found[0]
    h.check("at the hole's centre", abs(mark["c"][0]) < 1e-6 and abs(mark["c"][1]) < 1e-6, mark)
    h.check("radius 6", abs(mark["r"] - 6.0) < 1e-6, mark)
    edges = [base().getCosmeticEdge(t) for t in mark["tags"]]
    lengths = sorted(round((e.End - e.Start).Length, 6) for e in edges)
    h.check("two lines 3 mm past the circle (18 mm)", lengths == [18.0, 18.0], lengths)
    d.click_at(*at(0, 6))


def a_again():
    p = d.panel_of("CenterMarkPanel")
    h.check(
        "the hole has one already",
        p is not None and "already" in p.message.text(),
        p and p.message.text(),
    )
    h.check("still one mark", len(marks()) == 1)
    d.click_at(*at(0, -20))


def a_line():
    p = d.panel_of("CenterMarkPanel")
    h.check(
        "a line: click a circle",
        p is not None and "circle" in p.message.text(),
        p and p.message.text(),
    )
    d.key(QtCore.Qt.Key_Return)


def a_undo():
    h.check("Enter ends", d.panel() is None)
    d.undo()


def a_undone():
    h.check("undo: no mark", not marks(), marks())
    h.check("undo: no cosmetic lines", len(base().CosmeticEdges) == 0, len(base().CosmeticEdges))
    d.redo()


def a_redone():
    h.check("redo: the mark is back", len(marks()) == 1 and len(base().CosmeticEdges) == 2)


# -- B ------------------------------------------------------------------------------------------
def b_command():
    h.ribbon("Centerline")


def b_edges():
    h.check("Centerline dialog", d.panel_of("CenterlinePanel") is not None, d.panel())
    d.click_at(*at(-30, 0))
    d.click_at(*at(30, 0))


def b_made():
    h.check("one centre line", len(base().CenterLines) == 1, len(base().CenterLines))
    d.key(QtCore.Qt.Key_Escape)


def b_done():
    h.check("Esc ends and keeps it", d.panel() is None and len(base().CenterLines) == 1)


# -- C ------------------------------------------------------------------------------------------
def c_command():
    h.ribbon("Text")


def c_corners():
    h.check("Text dialog", d.panel_of("TextPanel") is not None, d.panel())
    d.click_at(40, 80)
    d.move_to(80, 70)
    d.click_at(110, 60)


def c_type():
    p = d.panel_of("TextPanel")
    if h.check("the text box", p is not None):
        p.text.setFocus()
        d.type_into(p.text, "BREAK ALL SHARP EDGES")


def c_ok():
    d.ok()


def c_made():
    found = texts()
    if not h.check("one note", len(found) == 1, found):
        return
    note = found[0]
    h.check("its text", list(note.Text) == ["BREAK ALL SHARP EDGES"], list(note.Text))
    h.check(
        "in the box",
        abs(note.X.Value - 75) < 0.5 and abs(note.Y.Value - 70) < 0.5,
        (note.X, note.Y),
    )
    h.shot("c-text")


# -- D ------------------------------------------------------------------------------------------
def d_open():
    from fission180 import drawing_core as core

    x0, y0, x1, y1 = core.title_block_rect("ISO", "A3")
    d.double_click_at(x0 + 40, y0 + 22)  # the DESCRIPTION cell


def d_type():
    p = d.panel_of("TitleBlockPanel")
    if not h.check("the title block's dialog", p is not None, d.panel()):
        return
    h.check("shows the title", p.fields["Title"].text() == "Marks", p.fields["Title"].text())
    d.type_into(p.fields["Description"], "Test plate")
    d.type_into(p.fields["Revision"], "B")


def d_ok():
    d.ok()


def d_kept():
    values = title()
    h.check("Description typed", values.get("Description") == "Test plate", values)
    h.check("Revision typed", values.get("Revision") == "B", values)
    edits = list(d.page().Fission180TitleEdits)
    h.check("typed fields kept", "Description" in edits and "Revision" in edits, edits)
    App.ActiveDocument.Label = "Marks2"  # (the design renamed; the subject is the title block)
    App.ActiveDocument.recompute()


def d_follows():
    values = title()
    h.check("the Title follows the design's name", values.get("Title") == "Marks2", values)
    h.check("the typed Description stays", values.get("Description") == "Test plate", values)


# -- E ------------------------------------------------------------------------------------------
def e_open():
    d_open()


def e_type():
    p = d.panel_of("TitleBlockPanel")
    if h.check("the title block's dialog", p is not None):
        d.type_into(p.fields["Description"], "Nope")


def e_cancel():
    h.check("live: Nope", title().get("Description") == "Nope", title())
    d.cancel()


def e_back():
    h.check("Cancel: Test plate again", title().get("Description") == "Test plate", title())


# -- F ------------------------------------------------------------------------------------------
def f_select():
    note = texts()[0]
    d.click_at(note.X.Value, note.Y.Value)


def f_delete():
    selected = [o.Name for o in Gui.Selection.getSelection()]
    h.check("the note is selected", texts()[0].Name in selected, selected)
    d.key(QtCore.Qt.Key_Delete)


def f_gone():
    h.check("the note is deleted", not texts(), texts())
    h.check("the view stays", len(d.bases()) == 1)


# -- G ------------------------------------------------------------------------------------------
def centre_lines():
    """[(x1, y1, x2, y2)] of the base view's centre lines (view coordinates, unscaled)."""
    view = base()
    found = []
    i = 0
    while i < 500:
        name = "Edge%d" % i
        try:
            edge = view.getEdgeBySelection(name)
        except Exception:
            break
        if edge is None:
            break
        i += 1
        try:
            if view.getCenterLineBySelection(name) is None:
                continue
        except Exception:
            continue
        p, q = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
        found.append(tuple(round(c, 3) for c in (p.x, min(p.y, q.y), q.x, max(p.y, q.y))))
    return found


def g_reach():
    h.check(
        "the centre line runs 3 mm past the edges (y -18 .. 18)",
        centre_lines() == [(0.0, -18.0, 0.0, 18.0)],
        centre_lines(),
    )


def g_change():
    doc = App.ActiveDocument
    doc.getObject("Box").Length = 70.0
    doc.getObject("Hole").Placement.Base = App.Vector(45.0, 20.0, 0)
    doc.recompute()


def g_followed():
    lines = centre_lines()
    h.check(
        "the design changed: still midway between the left and right edges",
        lines == [(0.0, -18.0, 0.0, 18.0)],
        lines,
    )
    h.shot("g-followed")


def _redrawn():
    from fission180 import drawing_annot

    return any(
        info["kind"] == "line" and abs(info["p1"][0] + 35.0) < 1e-6 and abs(info["p2"][0] + 35.0) < 1e-6
        for _name, info in drawing_annot.elements(base())
    )


g_followed.ready = _redrawn
g_followed.ready_what = "the view drawn again, 70 long"


h.run(
    "drawing_annotations",
    [new_design]
    + d.drawing_steps("sheet", base_at=BASE, scale="1:1", orientation="Top", style="Visible Edges")
    + [
        a_command,
        a_hole,
        a_marked,
        a_again,
        a_line,
        a_undo,
        a_undone,
        a_redone,
        b_command,
        b_edges,
        b_made,
        b_done,
        c_command,
        c_corners,
        c_type,
        c_ok,
        c_made,
        d_open,
        d_type,
        d_ok,
        d_kept,
        d_follows,
        e_open,
        e_type,
        e_cancel,
        e_back,
        f_select,
        f_delete,
        f_gone,
        g_reach,
        g_change,
        g_followed,
    ],
    paced_by="state",
)
