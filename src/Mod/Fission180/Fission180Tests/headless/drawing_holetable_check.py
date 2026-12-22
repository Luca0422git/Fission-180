# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Hole Table (known issue fixed 2026-12-18: drawings had none): real FreeCAD, no
window; run by Fission180Tests/unit/test_drawing_holetable_freecad.py. Prints "hole table
check BAD <what>" for every failed check and "hole table check done <n>" at the end.

The plate of drawing_holenote_check (holes A 6.6 through at (20, 15), B 6.6 counterbored at
(60, 35), C tapped M6 at (40, 10) and (40, 40), D a round cut 8 mm at (10, 40)), its Top view;
the origin on the plate's corner (0, 0).

1 One row per hole, the same size one letter (read from the top left: D's cut A1, C's tapped
  holes B1 and B2, B's counterbore C1, A's hole D1), X and Y from the corner, each hole's
  words; a tag beside each hole on the view; a view without holes end on is refused.
2 It follows the design: hole A moved to (25, 20) and made 9 mm: its row; Export CSV, the
  DXF (layer TABLE) have the rows; Move takes the table along.
3 Saved and opened again: the rows; deleting the view takes the table and its tags along.
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.headless import drawing_holenote_check as notes
from Fission180Tests.headless.drawing_workshop_check import _Ai
from fission180 import drawing, drawing_annot, drawing_core, drawing_holenote, drawing_holetable, hole

_count = [0]
DIA, DEPTH, CBORE = "\u2300", "\u21a7", "\u2334"


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "hole table check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _rows(table):
    return [(r["Tag"], r["X"], r["Y"], r["Size"]) for r in drawing_holetable.rows_of(table)]


def _corner_anchor(view):
    u, v = drawing.core.to_view(drawing.axes_of(view), drawing.centre_of(view), (0.0, 0.0, 10.0))
    for name, info in drawing_annot.elements(view):
        if info["kind"] == "vertex":
            p = info["point"]
            if abs(p[0] - u) < 1e-3 and abs(p[1] - v) < 1e-3:
                return drawing_annot.make_anchor(view, name, p)
    return None


def _covered():
    """4 A plate 60 x 40 x 10 with a tapped blind hole from its top, made 15 thick over a sketch
    that stays where it is: the Top view shows no hole, so its centre mark, its thread circle, its
    tag, its row and its note go; 10 thick again, all are back (drawing workflows 2026-12-22: they stayed)."""
    call = _Ai()
    call("new_design", name="Covered")
    call("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40]}])
    call("extrude", profile="Sketch1", distance=10)
    call("create_sketch", plane="XY", offset=10, geometry=[{"circle": [15, 20, 2]}])
    call("hole", sketch="Sketch2", tap_type="tapped", designation="M6x1", depth=8, tap_depth=6)
    doc = list(App.listDocuments().values())[-1]
    page = drawing.create_drawing(doc, drawing.design_bodies(doc), label="Covered")
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 150.0, 170.0, "Top", "Visible Edges", 1.0)
    drawing.set_auto_marks(view, {"holes": True, "cuts": True, "extrudes": False})
    notes._refresh(doc)
    table = drawing_holetable.add_hole_table(page, view, None, (40.0, 120.0))
    doc.recompute()
    name, info = [e for e in drawing_annot.elements(view) if e[1]["kind"] == "circle"][0]
    anchor = drawing_annot.make_anchor(view, name, info["center"])
    note = drawing_holenote.add_note(page, view, anchor, (190.0, 200.0))

    def seen():
        prims = drawing_annot.prims_of(drawing_holetable.tags_of(table))
        return (
            len(_rows(table)),
            len([p for p in prims if p[0] == "text"]),
            "A1" in drawing_holetable.tags_of(table).Symbol,
            len(drawing.auto_marks_of(view).get("marks", [])),
            len(drawing_holenote.thread_circles(view)),
            bool(note.Visibility),
        )

    _print(seen() == (1, 1, True, 1, 1, True), "a hole: row, tag, mark and thread", seen())
    pad = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"][0]
    for thick, want in ((15.0, (0, 0, False, 0, 0, False)), (10.0, (1, 1, True, 1, 1, True))):
        pad.Length = thick
        notes._refresh(doc)
        notes._refresh(doc)
        _print(seen() == want, "%g thick" % thick, seen())
    App.closeDocument(doc.Name)


def main():
    doc = App.newDocument("HoleTable")
    _plate, body, (a, _b, _c, _pocket, _points) = notes._design(doc)
    page = drawing.create_drawing(doc, [body], label="Holes")
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    side = drawing.add_base_view(page, [body], 300.0, 170.0, orientation="Front", scale=1.0)
    notes._refresh(doc)
    origin = _corner_anchor(view)
    _print(origin is not None, "the plate's corner is a vertex of the view")
    table = drawing_holetable.add_hole_table(page, view, origin, (40.0, 120.0))
    doc.recompute()
    thru = DIA + "6.60 THRU"
    tapped = "M6x1 - 6H " + DEPTH + " 8.00  " + DIA + "5.00 " + DEPTH + " 12.00"
    want = [
        ("A1", "10.00", "40.00", DIA + "8.00 " + DEPTH + " 5.00"),
        ("B1", "40.00", "40.00", tapped),
        ("C1", "60.00", "35.00", thru + "  " + CBORE + " " + DIA + "11.00 " + DEPTH + " 6.50"),
        ("D1", "20.00", "15.00", thru),
        ("B2", "40.00", "10.00", tapped),
    ]
    _print(_rows(table) == want, "one row per hole, tagged by size", _rows(table))
    tags = drawing_holetable.tags_of(table)
    texts = []
    if tags is not None:
        texts = [p[4] for p in drawing_annot.prims_of(tags) if p[0] == "text"]
    _print(sorted(texts) == ["A1", "B1", "B2", "C1", "D1"], "a tag beside each hole", texts)
    near = []
    for prim in drawing_annot.prims_of(tags) if tags is not None else []:
        if prim[4] == "D1":
            centre = drawing.local_to_page(
                view,
                drawing.core.to_view(
                    drawing.axes_of(view), drawing.centre_of(view), (20.0, 15.0, 10.0)
                ),
            )
            near.append(((prim[1] - centre[0]) ** 2 + (prim[2] - centre[1]) ** 2) ** 0.5)
    _print(near and near[0] < 6.0, "D1 stands beside its hole", near)
    try:
        drawing_holetable.add_hole_table(page, side, None, (40.0, 60.0))
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("no hole end on" in refused, "the Front view (no hole end on) is refused", refused)

    # 2 following the design
    a.Diameter = 9.0
    hole.move_to(a, (25.0, 20.0))
    notes._refresh(doc)
    row = [r for r in _rows(table) if r[3].startswith(DIA + "9.00")]
    _print(
        row == [("D1", "25.00", "20.00", DIA + "9.00 THRU")], "A moved and made 9 mm", _rows(table)
    )
    folder = tempfile.mkdtemp(prefix="fission180_holetable_")
    from fission180 import drawing_export

    path = drawing_export.export_csv(table, os.path.join(folder, "holes.csv"))
    with open(path, encoding="utf-8-sig") as handle:
        text = handle.read()
    _print("TAG,X,Y,SIZE" in text and "B2,40.00,10.00" in text, "Export CSV", text[:200])
    dxf = os.path.join(folder, "holes.dxf")
    drawing.export_dxf(page, dxf)
    with open(dxf, encoding="utf-8", errors="replace") as handle:
        ents = drawing_core.read_dxf_entities(handle.read())
    found = [(e[1].get(1, [""])[0], e[1].get(8, [""])[0]) for e in ents if e[0] == "TEXT"]
    _print(
        ("B2", "TABLE") in found and ("B2", "TEXT") in found, "the DXF: table and tags", found[:12]
    )
    from fission180 import drawing_tools

    x0, y0, x1, y1 = drawing_holetable.rect_of(table)
    drawing_tools.move_to(doc, drawing_tools.places_of([table]), 10.0, -5.0)
    nx0, ny0, _nx1, _ny1 = drawing_holetable.rect_of(table)
    _print(abs(nx0 - x0 - 10.0) < 1e-6 and abs(ny0 - y0 + 5.0) < 1e-6, "Move takes it along")

    # 3 saved and opened again; deleted with its view
    path = os.path.join(folder, "holes.FCStd")
    names = (table.Name, view.Name)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    notes._refresh(doc)
    table, view = (doc.getObject(n) for n in names)
    _print(len(_rows(table)) == 5, "reopened: the rows", _rows(table))
    tags = drawing_holetable.tags_of(table)
    gone = [o.Name for o in drawing.dependents(view)]
    _print(
        table.Name in gone and tags is not None and tags.Name in gone,
        "the view takes it along",
        gone,
    )
    App.closeDocument(doc.Name)
    _covered()
    print("hole table check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
