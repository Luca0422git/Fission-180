# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI connector makes the notes, tables, symbols and sheet settings the DRAWING tab had and
its tools did not (parity round, 2026-12-22): Hole and Thread Note, Hole Table, Revision Table,
Marker and Cloud, Welding Symbol, a sheet's own size. Real FreeCAD, no window; run by
Fission180Tests/unit/test_drawing_ai_notes_freecad.py. Prints "ai notes check BAD <what>" for every
failed check and "ai notes check done <n>" at the end.

The plate of drawing_holenote_check (80 x 50 x 10 from the origin; holes 6.6 through at (20, 15),
6.6 counterbored at (60, 35), two M6 at (40, 10) and (40, 40), a round cut 8 at (10, 40)), its Top
view at 1:1, whose middle is the plate's (40, 25).
"""

import math
import tempfile

import FreeCAD as App

from Fission180Tests.headless import drawing_holenote_check as notes
from Fission180Tests.headless.sheetmetal_plastic_tools import json_of
from fission180 import drawing, drawing_annot, drawing_holetable, drawing_revisions

_count = [0]
DIA, DEPTH, CBORE = "\u2300", "\u21a7", "\u2334"


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "ai notes check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True
    )


def _circle(u, v, radius=None):
    pick = {"kind": "circle", "near": [u, v]}
    if radius:
        pick["radius"] = radius
    return pick


def _where_a_note_goes(doc, page, view, call):
    """Blind round 1: a leader across its hole and through its own text, a text over the frame
    without a word, "to" that meant another point than `at`, "root" as DRAWN BY."""
    from fission180 import drawing, drawing_annot

    x, y = drawing.view_position(view)
    before = {o.Name for o in drawing.annotations(page)}
    for where in ((-60.0, 30.0), (60.0, 30.0), (0.0, -60.0)):
        at = [x - 20 + where[0], y - 10 + where[1]]
        call(
            "add_drawing_annotation",
            kind="hole_note",
            view=view.Name,
            pick=_circle(-20, -10),
            at=at,
        )
        note = [o for o in drawing.annotations(page) if o.Name not in before][-1]
        before.add(note.Name)
        tip = drawing_annot.page_point(view, drawing_annot.annotation_data(note)["anchor"])
        way = (tip[0] - (x - 20)) * where[0] + (tip[1] - (y - 10)) * where[1]
        size = math.hypot(tip[0] - x + 20, tip[1] - y + 10) * math.hypot(*where)
        _print(way > 0.999 * size, "the arrow is on the text's side of the hole", (at, tip))
    said = call("modify_drawing", kind="move", items=[note.Name], to=[x + 10, y - 60])
    off = drawing_annot.annotation_data(note)["off"]
    _print(
        abs(off[0] - 10) < 1e-6 and abs(off[1] + 60) < 1e-6 and "[%g, %g]" % (x + 10, y - 60) in said[1],
        "to is the text's place, as at was", (said[1], off),
    )  # fmt: skip
    said = call("add_drawing_annotation", kind="leader", view=view.Name, pick=_circle(20, 10),
                text="A long word about this hole", at=[x + 400, y + 30])  # fmt: skip
    note = [o for o in drawing.annotations(page) if o.Name not in before][-1]
    frame = drawing.core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    box = drawing_annot.ac.bbox(drawing_annot.prims_of(note, drawing_annot.annotation_data(note)))
    _print(
        "Moved in" in said[1] and box[2] < frame[2],
        "a text over the frame is moved in",
        (said[1], box),
    )
    kept = drawing.getpass.getuser
    try:
        drawing.getpass.getuser = lambda: "root"
        first = drawing._author()
        drawing.getpass.getuser = lambda: "maria"
        _print((first, drawing._author()) == ("", "maria"), "DRAWN BY: a person or nobody", first)
    finally:
        drawing.getpass.getuser = kept


def main():
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=False)

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return bool(answer.get("is_error")), answer["text"], answer

    doc = App.newDocument("AiNotes")
    _plate, body, (hole_a, _b, _c, _pocket, _points) = notes._design(doc)
    page = drawing.create_drawing(doc, [body], label="Notes")
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    notes._refresh(doc)
    doc.UndoMode = 1

    def one(what, said, *words):
        bad, words_said, _answer = said
        _print(
            not bad and all(w in words_said for w in words) and doc.UndoNames[:1] != before[:1],
            what,
            (words_said, doc.UndoNames[:2]),
        )

    # -- Hole and Thread Notes
    before = list(doc.UndoNames)
    one(
        "a note on a hole",
        call("add_drawing_annotation", kind="hole_note", view=view.Name, pick=_circle(-20, -10)),
        DIA + "6.6 THRU",
    )
    said = call("add_drawing_annotation", kind="hole_note", view=view.Name, pick=_circle(20, 10))
    _print(CBORE + " " + DIA + "11 " + DEPTH + " 6.5" in said[1], "a counterbore", said[1])
    said = call("add_drawing_annotation", kind="hole_note", view=view.Name, pick=_circle(0, 15))
    _print("2x M6x1 - 6H" in said[1], "a thread, twice", said[1])
    said = call(
        "add_drawing_annotation",
        kind="hole_note",
        view=view.Name,
        pick={"kind": "line", "near": [0, -25]},
    )
    _print(said[0] and "hole" in said[1], "a straight edge is refused", said[1])

    # -- Hole Table
    said = call("add_drawing_annotation", kind="hole_table", view=view.Name)
    want = "D1 X 20 Y 15 " + DIA + "6.6 THRU"
    _print(not said[0] and want in said[1], "a hole table from the bottom left corner", said[1])
    table = drawing_holetable.tables_of(page)[0]
    _print(len(drawing_holetable.rows_of(table)) == 5, "five holes")
    doc.undo()
    doc.recompute()
    _print(not drawing_holetable.tables_of(page), "one Undo takes the table and its tags away")
    said = call(
        "add_drawing_annotation",
        kind="hole_table",
        view=view.Name,
        origin={"kind": "vertex", "near": [40, 25]},
        at=[40, 120],
    )
    _print("X -60 Y -35" in said[1], "measured from the top right corner", said[1])
    table = drawing_holetable.tables_of(page)[0]

    # -- Revision Table, Marker, Cloud
    said = call(
        "add_drawing_annotation",
        kind="revision_table",
        revisions=[
            {"description": "Released", "by": "LS", "date": "2026-01-05"},
            {"description": "Hole D1 was 6", "by": "LS", "date": "2026-02-01"},
        ],
    )
    words = "A Released 2026-01-05 LS; B Hole D1 was 6 2026-02-01 LS"
    _print(words in said[1], "a revision table with two revisions", said[1])
    _print(drawing.title(page).get("Revision") == "B", "the title block says B")
    said = call("add_drawing_annotation", kind="revision_table")
    _print(said[0] and "already" in said[1], "a second one is refused", said[1])
    call("add_drawing_annotation", kind="revision_table", revisions=[{"description": "Lighter"}])
    rows = drawing_revisions.rows_of(drawing_revisions.revision_table_of(page))
    _print([r["Rev"] for r in rows] == ["A", "B", "C"], "a third revision added", rows)
    said = call("add_drawing_symbol", kind="revision_marker", view=view.Name, at=[135, 165])
    _print("revision C" in said[1], "a marker takes the newest letter", said[1])
    said = call(
        "add_drawing_symbol", kind="revision_cloud", at=[120, 150], size=[30, 20], revision="b"
    )
    _print("revision B" in said[1], "a cloud", said[1])

    # -- Welding Symbol
    said = call(
        "add_drawing_symbol",
        kind="welding_symbol",
        view=view.Name,
        pick={"kind": "line", "near": [0, -25]},
        weld="fillet",
        side="both",
        weld_size="5",
        length="50",
        all_around=True,
        tail="TIG",
    )
    _print(
        not said[0] and all(w in said[1] for w in ("Fillet", "Both", "size 5", "50", "TIG")),
        "a welding symbol",
        said[1],
    )

    # -- what get_drawing says
    got = json_of(call("get_drawing")[2])["drawings"][0]
    kinds = sorted(a["kind"] for a in got["annotations"])
    _print(
        kinds.count("holenote") == 3
        and {"hole_table", "revision_table", "weld", "revmark", "revcloud"} <= set(kinds)
        and "parts_list" not in kinds,
        "get_drawing names each",
        kinds,
    )

    # -- they follow the design
    hole_a.Diameter = 9.0
    notes._refresh(doc)
    texts = [
        drawing_annot.annotation_data(o).get("text")
        for o in drawing.annotations(page)
        if drawing_annot.is_annotation(o) and drawing_annot.annotation_kind(o) == "holenote"
    ]
    _print([DIA + "9 THRU"] in texts, "the note follows its hole", texts)
    sizes = [r["Size"] for r in drawing_holetable.rows_of(table)]
    _print(DIA + "9 THRU" in sizes, "the table too", sizes)

    # -- a sheet's own size
    said = call("drawing_sheet", action="add")
    second = [p for p in doc.Objects if p.TypeId == "TechDraw::DrawPage" and p.Name != page.Name][0]
    said = call("drawing_sheet", action="settings", drawing=second.Name, sheet="A4")
    _print("ISO A4, 297 x 210 mm" in said[1], "the second sheet is an A4", said[1])
    _print(
        drawing.sheet_size_of(page) == (420.0, 297.0), "the first stays A3", drawing.sheet_of(page)
    )
    said = call("drawing_sheet", action="settings", drawing=second.Name, sheet="C")
    _print(said[0] and "ISO has no C sheet" in said[1], "an ASME size on ISO is refused", said[1])
    said = call("drawing_sheet", action="settings", drawing=second.Name)
    _print(said[0] and "standard and / or sheet" in said[1], "nothing to set is refused", said[1])
    path = tempfile.mkdtemp() + "/holes.csv"
    said = call("export_drawing", format="csv", path=path, table=table.Name)
    with open(path, encoding="utf-8-sig") as handle:
        _print("TAG" in handle.readline().upper(), "the hole table as CSV", said[1])
    _where_a_note_goes(doc, page, view, call)
    App.closeDocument(doc.Name)
    print("ai notes check done %d" % _count[0], flush=True)
