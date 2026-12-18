# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's revision table (known issue fixed 2026-12-18: drawings had none): real
FreeCAD, no window; run by Fission180Tests/unit/test_drawing_revisions_freecad.py. Prints
"revision check BAD <what>" for every failed check and "revision check done <n>" at the end.

A block on an ISO A3 sheet. A revision table: in the frame's top right corner, row A "First
release", the title block's REV says A; a second sheet refuses a second table on the same
sheet only. Add Revision twice: B and C, REV says C; rows typed (C's description changed) and
a row deleted; one undo step each (Undo / Redo). Export CSV, the DXF (layer TABLE) and the PDF's
searchable text carry the rows; Move takes the table along. Saved and opened: the rows.
"""

import csv
import io
import os
import tempfile

import FreeCAD as App

from fission180 import drawing, drawing_core, drawing_export, drawing_revisions, drawing_tools

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "revision check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _revs(table):
    return [(r["Rev"], r["Description"]) for r in drawing_revisions.rows_of(table)]


def main():
    doc = App.newDocument("Revisions")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Block")
    doc.recompute()
    page = drawing.create_drawing(doc, [box], standard="ISO", sheet="A3", label="Block")
    drawing.add_base_view(page, [box], 150.0, 150.0, scale=1.0)
    doc.recompute()

    doc.openTransaction("Revision Table")
    table = drawing_revisions.add_revision_table(page)
    doc.commitTransaction()
    doc.recompute()
    _print(_revs(table) == [("A", "First release")], "row A, First release", _revs(table))
    x0, y0, x1, y1 = drawing_revisions.rect_of(table)
    fx0, fy0, fx1, fy1 = drawing_core.frame_rect("ISO", "A3")
    _print(
        abs(x1 - fx1) < 1e-6 and abs(y1 - fy1) < 1e-6,
        "it hangs from the frame's top right corner",
        ((x0, y0, x1, y1), (fx1, fy1)),
    )
    _print(drawing.title(page).get("Revision") == "A", "the title block's REV says A")
    try:
        drawing_revisions.add_revision_table(page)
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("already has a revision table" in refused, "a second one is refused", refused)

    for text in ("Holes moved 5 mm", "Fillet R3 added"):
        doc.openTransaction("Revision Table")
        drawing_revisions.add_revision(table, text, by="LS", date="2026-12-18")
        doc.commitTransaction()
    doc.recompute()
    want = [("A", "First release"), ("B", "Holes moved 5 mm"), ("C", "Fillet R3 added")]
    _print(_revs(table) == want, "Add Revision twice: B and C", _revs(table))
    _print(drawing.title(page).get("Revision") == "C", "REV says C", drawing.title(page))
    doc.undo()
    doc.recompute()
    _print(len(_revs(table)) == 2, "Undo: C is gone", _revs(table))
    _print(drawing.title(page).get("Revision") == "B", "and REV says B again")
    doc.redo()
    doc.recompute()
    _print(len(_revs(table)) == 3, "Redo: C is back", _revs(table))

    rows = drawing_revisions.rows_of(table)
    rows[2]["Description"] = "Fillet R3 on the top edges"
    del rows[1]
    drawing_revisions.set_rows(table, rows)
    doc.recompute()
    want = [("A", "First release"), ("C", "Fillet R3 on the top edges")]
    _print(_revs(table) == want, "rows typed and one deleted", _revs(table))
    _print(drawing_core.next_revision(["A", "C"]) == "D", "the next one is D")

    folder = tempfile.mkdtemp(prefix="fission180_revisions_")
    path = drawing_export.export_csv(table, os.path.join(folder, "revisions.csv"))
    with open(path, encoding="utf-8-sig") as handle:
        cells = list(csv.reader(io.StringIO(handle.read())))
    _print(
        cells[0] == ["REV", "DESCRIPTION", "DATE", "BY"] and cells[2][1].startswith("Fillet R3"),
        "Export CSV",
        cells,
    )
    dxf = os.path.join(folder, "revisions.dxf")
    drawing.export_dxf(page, dxf)
    with open(dxf, encoding="utf-8", errors="replace") as handle:
        ents = drawing_core.read_dxf_entities(handle.read())
    words = [e[1].get(1, [""])[0] for e in ents if e[0] == "TEXT"]
    layers = {e[1].get(8, [""])[0] for e in ents if e[0] == "TEXT"}
    _print(
        "Fillet R3 on the top edges" in words and "REV" in words and "TABLE" in layers,
        "the DXF has the table (layer TABLE)",
        [w for w in words if w][:20],
    )
    from fission180 import drawing_pdf_export

    def no_font():  # (the text widths need Qt's fonts: not without a window)
        raise RuntimeError("no window")

    drawing_pdf_export._metrics = no_font
    texts = [t["text"] for t in drawing_pdf_export.outline_texts(page)]
    _print("Fillet R3 on the top edges" in texts, "the PDF's searchable text", texts[:12])

    start = drawing_tools.places_of([table])
    drawing_tools.move_to(doc, start, -20.0, -30.0)
    doc.recompute()
    nx0, ny0, nx1, ny1 = drawing_revisions.rect_of(table)
    _print(
        abs(nx1 - (x1 - 20.0)) < 1e-6 and abs(ny1 - (y1 - 30.0)) < 1e-6,
        "Move takes the table along",
        ((x1, y1), (nx1, ny1)),
    )

    path = os.path.join(folder, "revisions.FCStd")
    name = table.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    table = doc.getObject(name)
    _print(_revs(table) == want, "saved and opened again: the rows", _revs(table))
    App.closeDocument(doc.Name)
    print("revision check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
