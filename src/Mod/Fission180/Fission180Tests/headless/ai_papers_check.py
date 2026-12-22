# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person asks an AI for once the part exists (docs/fission180/dev/hunt-reports/ai-papers.md):
a shop drawing, a parts list, files for a printer, a laser cutter and a supplier, a drawing after a
change. Real FreeCAD, no window; run by Fission180Tests/unit/test_ai_papers_freecad.py. Prints
"ai papers BAD <what>" for a failed check and "ai papers done <n>" at the end.

The numbers are worked out by hand from the designs below:
  plate   90 x 60 x 3, holes 6 at (15, 15) and (75, 45), a slot 30 + 10 long, 10 wide
  box     60 x 40 x 20 with a 3 mm lid on it (z 20 to 23), two M3 x 10 screws of two inserts
  tray    120 x 80, 1.5 mm, two 25 mm walls: two level bends one above the other
"""

import json
import os
import tempfile

import FreeCAD as App

_count = [0]
TOP = {"normal": [0, 0, 1], "count": 1}


def _print(ok, what, detail=""):
    _count[0] += 1
    print("ai papers %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _plate(call):
    call("new_design", name="Cover plate")
    call(
        "create_sketch",
        plane="XY",
        name="Outline",
        geometry=[
            {"rect": [0, 0, 90, 60]},
            {"circle": [15, 15, 3]},
            {"circle": [75, 45, 3]},
            {"slot": [30, 30, 60, 30, 10]},
        ],
    )
    call("extrude", profile="Outline", distance=3, name="Cover plate")


def _check_plate(call, folder):
    from fission180 import drawing, drawing_check

    _plate(call)
    path = os.path.join(folder, "plate.dxf")
    said = call("export", path=path, face=TOP)
    _print(os.path.isfile(path), "the format is taken from the file's ending", said)
    words = "90 x 60 mm, its outline and 3 openings, 1:1 in mm"
    _print(words in said, "a face's DXF is described", said)
    call("create_drawing", base_view="Top", sheet="A4", label="Cover", scale=1)
    page = drawing.all_pages(App.ActiveDocument)[-1]
    missing = drawing_check.missing_sizes([page])
    # (since 2026-12-22 the places too: holes at (15, 15) and (75, 45), a slot from (30, 30) to
    # (60, 30))
    hole, slot = " to a \u23006 hole", " to the centre of an end of a slot 10 wide"
    spots = ["15 along X" + hole, "75 along X" + hole, "15 along Y" + hole, "45 along Y" + hole]
    spots += ["30 along X" + slot, "60 along X" + slot, "30 along Y to the centre line of a slot 10 wide"]
    want = ["90 along X", "60 along Y", "3 along Z", "R5", "\u23006"] + spots
    _print(sorted(missing) == sorted(want), "sizes nobody gave are listed", missing)
    left, right = {"kind": "line", "near": [-45, 0]}, {"kind": "line", "near": [45, 0]}
    call("add_drawing_dimension", view="BaseView", picks=[left, right])
    hole = {"kind": "circle", "near": [-30, -15], "radius": 3}
    call("add_drawing_dimension", view="BaseView", picks=[hole], type="diameter")
    missing = drawing_check.missing_sizes([page])
    want = ["60 along Y", "3 along Z", "R5"] + spots
    _print(sorted(missing) == sorted(want), "given ones are not", missing)
    # a datum on the dimensioned edge: placed by itself its leader keeps off the value
    said = call(
        "add_drawing_symbol",
        kind="datum_identifier",
        view="BaseView",
        pick={"kind": "line", "near": [0, -30]},
    )
    _print("Look at the sheet" not in said, "a datum placed by itself crosses nothing", said)
    _print(not drawing_check.problems(page), "nothing on the sheet to correct",
           drawing_check.problems(page))  # fmt: skip
    # one put on another's text by hand is told
    dim = next(o for o in drawing.annotations(page) if o.TypeId == drawing.DIMENSION)
    x, y = drawing.view_position(dim.References2D[0][0])
    at = [x + dim.X.Value, y + dim.Y.Value]
    said = call("add_drawing_annotation", kind="text", text="Break edges", at=at)
    _print("are written over each other" in said, "a note over a dimension is told", said)
    said = call("add_drawing_annotation", kind="text", text="Off", at=[150.0, 209.0])
    _print("outside the sheet's frame" in said, "one outside the frame is told", said)
    found = json.loads(call("get_drawing"))["drawings"][0]
    _print(len(found.get("to_correct", [])) >= 2, "get_drawing lists them", found.get("to_correct"))
    said = call("export_drawing", format="dxf", path=os.path.join(folder, "cover.dxf"))
    _print("Before you send it" in said and "60 along Y" in said, "so does the export", said)
    # the part changes: the drawing's dimension with it
    call("set_sketch_dimension", sketch="Outline", constraint="g0.width", value=100)
    found = json.loads(call("get_drawing"))["drawings"][0]
    texts = [a.get("text") for a in found["annotations"]]
    _print("100" in texts and "90" not in texts, "the dimension follows the part", texts)


def _check_box(call, folder):
    from fission180 import drawing, drawing_check, drawing_tools

    call("new_design", name="Box with lid")
    call("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40]}], name="Base")
    call("extrude", profile="Base", distance=20, name="Box")
    call("new_component", label="Lid")
    call("create_sketch", plane="XY", offset=20, geometry=[{"rect": [0, 0, 60, 40]}], name="Top")
    call("extrude", profile="Top", distance=3, name="Lid")
    said = call("print_part", path=os.path.join(folder, "all.3mf"))
    _print("Lid starts 20 mm above the bed" in said, "a lid up on its box is told", said)
    said = call("print_part", path=os.path.join(folder, "one.stl"), format="STL (ASCII)",
                one_file_per_body=True)  # fmt: skip
    rows = json.loads(said[said.index("{") :])["files"]
    feet = []
    for row in rows:
        with open(row["file"], encoding="utf-8") as handle:
            zs = [float(line.split()[3]) for line in handle if "vertex" in line]
        feet.append((row["body"], min(zs), max(zs)))
    _print(feet == [("Box", 0.0, 20.0), ("Lid", 0.0, 3.0)], "each on z = 0 in its file", feet)
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 23}, "count": 1}
    for at in ([10, 10, 23], [50, 30, 23]):
        said = call("insert_hardware", standard="iso4762", size="M3", length=10, at=at, face=face,
                    make_hole=True)  # fmt: skip
        _print("Required next" not in said, "a standard part is named by itself", said)
    call("create_drawing", automatic=True, sheet="A3", label="Assembly")
    page = drawing.all_pages(App.ActiveDocument)[-1]
    view = drawing.all_views(page)[-1]
    said = call("add_drawing_annotation", kind="parts_list", view=view.Name)
    table = drawing.parts_list_of(page)
    rows = [(r["PartNumber"], r["Qty"]) for r in drawing.table_rows(table)]
    want = [("Box", 1), ("Lid", 1), ("M3 x 10 Socket Head Cap Screw", 2)]
    _print(rows == want, "two inserts of one screw are one row of two", rows)
    rect = drawing_check.rect_box(drawing_tools.table_rect(table))
    over = [
        v.Name
        for v in drawing.all_views(page)
        if drawing_check.depth(rect, drawing_check.rect_box(drawing.view_rect(v))) > 0
    ]
    _print(not over, "the parts list stands on empty paper", over)
    _print("only the default material" in said and "Box, Lid (" in said,
           "a material nobody chose is told", said)  # fmt: skip


def _check_tray(call, _folder):
    from fission180 import drawing, drawing_check

    call("new_design", name="Tray")
    call("sheet_metal_rule", rule="Thin", **{"from": "Aluminum (mm)"},
         set={"thickness": 1.5, "bend_radius": 1.5}, active=True)  # fmt: skip
    call("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 120, 80]}], name="Floor")
    call("flange", kind="base", profile="Floor", name="Tray")
    call("flange", kind="edge", edges=[[60, 0, 1.5], [60, 80, 1.5]], height=25)
    call("flat_pattern", face={"normal": [0, 0, 1], "at": {"axis": "z", "value": 1.5}, "count": 1})
    call("create_drawing", flat_pattern="Tray", sheet="A3", label="Flat")
    said = call("add_drawing_annotation", kind="bend_table")
    page = drawing.all_pages(App.ActiveDocument)[-1]
    rings = [o for o in drawing.annotations(page) if o.TypeId == drawing.BALLOON]
    spots = sorted(drawing.balloon_page_points(b)[1][1] for b in rings)
    # the bends are 102.5894 - 25.1965 = 77.3929 mm apart: one identifier goes above the flat, the
    # other below it, each on its bend's side
    _print(len(spots) == 2 and spots[1] - spots[0] > 77.3929,
           "each bend's identifier stands beside its bend", spots)  # fmt: skip
    _print(not drawing_check.problems(page), "nothing lies on anything", said)


def main():
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=False)

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        if answer.get("is_error"):
            _print(False, "%s is done" % tool, answer["text"][:400])
        return answer["text"]

    folder = tempfile.mkdtemp(prefix="fission180-papers-")
    for check in (_check_plate, _check_box, _check_tray):
        try:
            check(call, folder)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, check.__name__, repr(exc))
    print("ai papers done %d" % _count[0], flush=True)
