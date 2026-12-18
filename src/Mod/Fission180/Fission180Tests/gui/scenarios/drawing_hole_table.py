# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Hole Table with real clicks (known issue fixed 2026-12-18: drawings had none). The
plate of the drawing2_* scenarios (two 10 mm holes through it at (20, 15) and (60, 35)), its
Top view at 1:1 (local: outline x -40..40, y -25..25).

A  TABLES > Hole Table: a click on empty paper is refused (click a view); the view, then its
   bottom left corner (the origin), then a place below the view: the table A1 (60, 35) and A2
   (20, 15), both "⌀10.00 THRU", tags A1 / A2 on the view; OK.
B  Ctrl+Z takes it away (with its tags), Ctrl+Y brings it back.
C  Hole 1 made 12 across in the design (by script, one undo step): its row says ⌀12.00 and
   it has a letter of its own.
"""

import FreeCAD as App

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

DIA = "\u2300"


def tables():
    from fission180 import drawing_holetable

    page = d.page()
    return drawing_holetable.tables_of(page) if page is not None else []


def rows():
    from fission180 import drawing_holetable

    found = tables()
    return (
        [(r["Tag"], r["X"], r["Y"], r["Size"]) for r in drawing_holetable.rows_of(found[0])]
        if found
        else []
    )


def a_command():
    w.menu("TABLES", "Hole Table")


def a_paper():
    p = d.panel_of("HoleTablePanel")
    if h.check("the Hole Table dialog", p is not None, d.panel()):
        d.click_at(380, 250)


def a_view():
    p = d.panel_of("HoleTablePanel")
    said = p.message.text() if p is not None else ""
    h.check("empty paper: it asks for a view", "view" in said, said)
    w.click(0.0, 0.0)


def a_origin():
    p = d.panel_of("HoleTablePanel")
    h.check(
        "then it asks for the origin",
        p is not None and "origin" in p.hint.text(),
        p and p.hint.text(),
    )
    w.click(-40.0, -25.0)


def a_place():
    p = d.panel_of("HoleTablePanel")
    h.check(
        "then for the place", p is not None and "top left" in p.hint.text(), p and p.hint.text()
    )
    w.click(-40.0, -40.0)


def a_made():
    want = [
        ("A1", "60.00", "35.00", DIA + "10.00 THRU"),
        ("A2", "20.00", "15.00", DIA + "10.00 THRU"),
    ]
    h.check("two holes, one size: A1 and A2 from the corner", rows() == want, rows())
    from fission180 import drawing_annot, drawing_holetable

    tags = drawing_holetable.tags_of(tables()[0]) if tables() else None
    texts = sorted(p[4] for p in drawing_annot.prims_of(tags) if p[0] == "text") if tags else []
    h.check("their tags on the view", texts == ["A1", "A2"], texts)
    w.ok()


def a_closed():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    d.undo()


def b_undone():
    from fission180 import drawing_annot

    h.check("Ctrl+Z: no hole table", not tables(), tables())
    left = [
        o
        for o in drawing_annot.annotations_of(d.page())
        if drawing_annot.annotation_kind(o) == "holetags"
    ]
    h.check("and no tags", not left, left)
    d.redo()


def b_redone():
    h.check("Ctrl+Y: it is back", len(rows()) == 2, rows())


def c_change():
    doc = App.ActiveDocument
    doc.openTransaction("Hole size")
    doc.getObject("Hole1").Radius = 6.0
    doc.commitTransaction()
    doc.recompute()


def c_followed():
    want = ("20.00", "15.00", DIA + "12.00 THRU")
    h.wait_for(lambda: any(r[1:] == want for r in rows()), "the hole table to follow the hole")
    tags = {r[3]: r[0][0] for r in rows()}
    h.check("hole 1 has a letter of its own", len(set(tags.values())) == 2, rows())


h.run(
    "drawing_hole_table",
    [w.new_design("HoleTable")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_paper, a_view, a_origin, a_place, a_made, a_closed]
    + [b_undone, b_redone, c_change, c_followed],
    paced_by="state",
)
