# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Revision Table with real input (known issue fixed 2026-12-18: drawings had no
revision table). The plate of the drawing2_* scenarios on an ISO A3 sheet.

A  TABLES > Revision Table: the table appears in the frame's top right corner with row A
   (First release, today), the dialog shows it; Add Revision: row B; its description typed
   into the row: the sheet's table shows it; OK: one undo step (Ctrl+Z: no table; Ctrl+Y:
   back with A and B), the title block's REV says B.
B  Double-click the table: its dialog again; Add Revision (C), Cancel: the table has A and B.
"""

from PySide import QtCore

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi


def table():
    from fission180 import drawing_revisions

    page = d.page()
    return drawing_revisions.revision_table_of(page) if page is not None else None


def revs():
    from fission180 import drawing_revisions

    t = table()
    return [(r["Rev"], r["Description"]) for r in drawing_revisions.rows_of(t)] if t else []


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("TABLES", "Revision Table")


def a_shown():
    from fission180 import drawing, drawing_core, drawing_revisions

    p = d.panel_of("RevisionTablePanel")
    if not h.check("the Revision Table dialog", p is not None, d.panel()):
        return
    h.check("row A, First release", revs() == [("A", "First release")], revs())
    x0, y0, x1, y1 = drawing_revisions.rect_of(table())
    frame = drawing_core.frame_rect("ISO", drawing.sheet_of(d.page()))
    h.check("in the frame's top right corner", abs(x1 - frame[2]) < 1e-6, (x1, frame))
    h.check("the dialog lists it", p.grid.rowCount() == 1, p.grid.rowCount())
    wi.click(p.add_button)


def a_added():
    p = d.panel_of("RevisionTablePanel")
    h.check("Add Revision: row B", [r for r, _t in revs()] == ["A", "B"], revs())
    h.check("the dialog has two rows", p.grid.rowCount() == 2, p.grid.rowCount())
    rect = p.grid.visualItemRect(p.grid.item(1, 1))
    wi.double_click(p.grid.viewport(), rect.center())


def a_typed():
    p = d.panel_of("RevisionTablePanel")
    editor = p.grid.focusWidget() if p is not None else None
    if h.check("the cell takes typing", editor is not None, editor):
        editor.selectAll()
        wi.type_text(editor, "Holes moved 5 mm")
        wi.key(editor, QtCore.Qt.Key_Return)


def a_ok():
    h.check("the sheet's table says it", revs()[-1] == ("B", "Holes moved 5 mm"), revs())
    w.ok()


def a_done():
    from fission180 import drawing

    h.check("OK closes the dialog", d.panel() is None, d.panel())
    h.check("the title block's REV says B", drawing.title(d.page()).get("Revision") == "B")
    d.undo()


def a_undone():
    h.check("Ctrl+Z: no revision table", table() is None, revs())
    d.redo()


def a_redone():
    h.check("Ctrl+Y: A and B", [r for r, _t in revs()] == ["A", "B"], revs())


# -- B ------------------------------------------------------------------------------------------
def b_double_click():
    from fission180 import drawing_revisions

    x0, y0, x1, y1 = drawing_revisions.rect_of(table())
    d.double_click_at((x0 + x1) / 2.0, (y0 + y1) / 2.0)


def b_shown():
    p = d.panel_of("RevisionTablePanel")
    if h.check("double-click: the dialog again", p is not None, d.panel()):
        h.check("with two rows", p.grid.rowCount() == 2, p.grid.rowCount())
        wi.click(p.add_button)


def b_cancel():
    h.check("Add Revision: C on the sheet", [r for r, _t in revs()] == ["A", "B", "C"], revs())
    w.cancel()


def b_cancelled():
    h.check("Cancel: A and B again", [r for r, _t in revs()] == ["A", "B"], revs())


h.run(
    "drawing_revision_table",
    [w.new_design("Revisions")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_shown, a_added, a_typed, a_ok, a_done]
    + [a_undone, a_redone, b_double_click, b_shown, b_cancel, b_cancelled],
    paced_by="state",
)
