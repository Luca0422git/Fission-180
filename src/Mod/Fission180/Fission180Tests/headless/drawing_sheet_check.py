# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing sheet's standard and size changed after the drawing was made (known issue fixed
2026-12-18: they were fixed at Create Drawing): real FreeCAD, no window; run by
Fission180Tests/unit/test_drawing_sheet_freecad.py. Prints "sheet check BAD <what>" for every
failed check and "sheet check done <n>" at the end.

A block 60 x 40 x 20 drawn on an ISO A3 sheet: a base view and a projected view to its right,
the title block's Title typed. A2: the template is A2 (594 x 420), Size says A2, the typed
Title is kept. ASME without a size: C (the size that stands where A2 does), third angle, its
template ASME's, the projected view on the other side of the base view. A4 with a view placed far right:
that view is named as off the sheet. A revision table in the frame's corner goes to the new
corner; one moved beyond the sheet's edge is named. Undo of the A2 puts the A3 sheet back, Redo A2. Saved and
opened: kept.
"""

import os
import re
import tempfile

import FreeCAD as App

from fission180 import drawing, drawing_sheets

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("sheet check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _template_size(page):
    with open(page.Template.PageResult, encoding="utf-8") as handle:
        text = handle.read()
    found = re.search(r'width="([\d.]+)mm"\s+height="([\d.]+)mm"', text)
    return (float(found.group(1)), float(found.group(2))) if found else None


def main():
    doc = App.newDocument("Sheets")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 60, 40, 20
    doc.recompute()
    page = drawing.create_drawing(doc, [box], standard="ISO", sheet="A3", label="Block")
    base = drawing.add_base_view(page, [box], 120.0, 180.0, orientation="Front", scale=1.0)
    doc.recompute()
    right = drawing.add_projected(base, "Right", 220.0, 180.0)
    doc.recompute()
    drawing.set_title(page, {"Title": "BRACKET"}, by_hand=True)
    _print(_template_size(page) == (420.0, 297.0), "an A3 sheet", _template_size(page))

    from fission180 import drawing_core, drawing_revisions

    revisions = drawing_revisions.add_revision_table(page)
    doc.openTransaction("Sheet Settings")
    off = drawing_sheets.set_sheet_settings(page, sheet="A2")
    doc.commitTransaction()
    doc.recompute()
    _print(drawing.sheet_of(page) == "A2" and not off, "A2", (drawing.sheet_of(page), off))
    corner = drawing_revisions.rect_of(revisions)[2:]
    frame = drawing_core.frame_rect("ISO", "A2")[2:]
    _print(
        abs(corner[0] - frame[0]) < 1e-6 and abs(corner[1] - frame[1]) < 1e-6,
        "the revision table hangs from the A2 frame's corner (it stayed at A3's)",
        (corner, frame),
    )
    _print(
        _template_size(page) == (594.0, 420.0), "its template is 594 x 420", _template_size(page)
    )
    texts = drawing.title(page)
    _print(texts.get("Size") == "A2", "the title block says A2", texts.get("Size"))
    _print(texts.get("Title") == "BRACKET", "the typed Title is kept", texts.get("Title"))

    doc.undo()
    doc.recompute()
    _print(
        drawing.sheet_of(page) == "A3" and _template_size(page) == (420.0, 297.0),
        "Undo: A3 again (one step)",
        (drawing.sheet_of(page), _template_size(page)),
    )
    doc.redo()
    doc.recompute()
    _print(drawing.sheet_of(page) == "A2", "Redo: A2", drawing.sheet_of(page))

    side = drawing.view_position(right)[0] - drawing.view_position(base)[0]
    off = drawing_sheets.set_sheet_settings(page, standard="ASME")
    doc.recompute()
    _print(
        (drawing.standard_of(page), drawing.sheet_of(page)) == ("ASME", "C"),
        "ASME without a size: C (where A2 stands)",
        (drawing.standard_of(page), drawing.sheet_of(page)),
    )
    _print(page.ProjectionType == "Third angle", "third angle", page.ProjectionType)
    _print(
        "Fission180_ASME_C" in page.Template.Template,
        "the sheet is ASME's C (its title block and projection symbol)",
        page.Template.Template,
    )
    now = drawing.view_position(right)[0] - drawing.view_position(base)[0]
    _print(now * side < 0, "the Right view goes to the other side", (side, now))

    drawing.set_place(base, 260.0, 120.0)
    drawing.keep_aligned(page)
    doc.recompute()
    off = drawing_sheets.set_sheet_settings(page, standard="ISO", sheet="A4")
    doc.recompute()
    _print(right.Label in off, "A4: the view beyond its edge is named", off)
    _print(revisions.Label not in off, "the revision table went to A4's corner", off)
    from fission180 import drawing_tools

    drawing_tools.move_to(doc, drawing_tools.places_of([revisions]), 200.0, 0.0)
    off = drawing_sheets.set_sheet_settings(page, standard="ISO", sheet="A3")
    off = drawing_sheets.set_sheet_settings(page, standard="ISO", sheet="A4")
    _print(revisions.Label in off, "a table moved beyond the edge is named too", off)
    try:
        drawing_sheets.set_sheet_settings(page, standard="ISO", sheet="B")
        refused = ""
    except drawing_sheets.SheetError as exc:
        refused = str(exc)
    _print("no B sheet" in refused, "ISO has no B sheet: refused with the reason", refused)

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_sheets_"), "sheets.FCStd")
    name = page.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    page = doc.getObject(name)
    _print(
        (drawing.standard_of(page), drawing.sheet_of(page)) == ("ISO", "A4")
        and _template_size(page) == (297.0, 210.0),
        "reopened: ISO A4",
        (drawing.standard_of(page), drawing.sheet_of(page), _template_size(page)),
    )
    App.closeDocument(doc.Name)
    print("sheet check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
