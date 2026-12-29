# SPDX-License-Identifier: LGPL-2.1-or-later
"""What two readers who knew nothing of the code tripped over while making drawings through the AI
connector (2026-12-22): real FreeCAD, no window; run by
Fission180Tests/unit/test_ai_drawing_readers_freecad.py. Prints "readers check BAD <what>" for
every failed check and "readers check done <n>" at the end.

The part: 100 x 50 x 25 with a step (from 40 along X down to 12), two holes 8 across through the
lower side at (60, 15) and (85, 30).

1 Its own layout at 1:2 with the base view at (60, 200) of an A3 (first angle): the right view, 25
  wide, stands at 60 - 25 - 20 - 12.5 = 2.5: off the sheet. The answer names it and a place where
  all fit; not "too big even at 1:200".
2 Automatic: the isometric view without hidden edges; MATERIAL empty. A bar 100 x 20 x 20 on an A3
  takes 2:1 (200 + 25 + 40 wide, 40 + 25 + 40 high, the isometric view 170 x 131 beside the title
  block); in a block of four above the title block it was 1:1.
3 Without dimensions every size: 100, 50, 25, the step (40, 12), both holes' X and Y, their size.
  With `dimensions` nothing is left, and the hole at 60 has its 60 (the 40 of the step is not it).
4 The elements: no hidden line under a visible one, none of the isometric view, each view by its
  own side.
5 A number put 2 mm inside the frame at the top: the answer says that it reaches outside.
6 A new style on the base view names the views that changed with it; an AI's views have no tangent
  edges.
7 The PDF without the window: a page of 420 x 297 mm, every number of the sheet as text, in
  osifont, 100 mm of the part 100 mm long on the paper.
8 The picture has small letters: "mm" is not "MM".
9 Twelve parts on an A4: the parts list on empty paper, the balloons inside the frame, off the list
  and off the title block; where there is no room the list is refused with what helps.
10 Slots are said as a workshop does, also two above each other and one upright: the centre line,
  the width, the centres of the ends; on a sheet in inches the width too.
"""

import base64
import json
import os
import re
import tempfile

import FreeCAD as App

from Fission180Tests.headless.drawing_workshop_check import _Ai
from fission180 import drawing, drawing_core, drawing_pdf_core, drawing_tools
from fission180 import drawing_pdf_objects as po

_count = [0]
MM = 72.0 / 25.4
DIA = "\u2300"


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "readers check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True
    )


def _part(ai):
    ai("new_design", name="Stepped")
    outline = [[0, 0], [100, 0], [100, 12], [40, 12], [40, 25], [0, 25]]
    ai("create_sketch", plane="XZ", geometry=[{"polyline": outline}])
    ai("extrude", profile="Sketch1", distance=50)
    holes = [{"circle": [60, 15, 2]}, {"circle": [85, 30, 2]}]
    ai("create_sketch", plane="XY", offset=12, geometry=holes)
    ai("hole", sketch="Sketch2", diameter=8, through_all=True)


def _read(ai, **args):
    return json.loads(ai("get_drawing", **args))["drawings"]


def _doc():
    return App.ActiveDocument or list(App.listDocuments().values())[-1]


def layout(ai):
    said = ai(
        "create_drawing",
        base_view="Front",
        at=[60, 200],
        scale=0.5,
        projected=["Top", "Right", "FrontTopRight"],
    )
    _print(
        "(Right View): it reaches off the sheet" in said and "1:200" not in said, "1 which", said
    )
    place = re.search(r"All of them fit at 1:2 with at \[([\d.]+), ([\d.]+)\]", said)
    _print(place is not None, "1 where they fit", said)
    if place:
        at = [float(v) for v in place.groups()]
        again = ai(
            "create_drawing",
            base_view="Front",
            at=at,
            scale=0.5,
            projected=["Top", "Right", "FrontTopRight"],
        )
        _print("reaches" not in again and "overlap" not in again, "1 and there they do", again)


def sizes(ai):
    row = _read(ai)[0]
    want = ["100 along X", "50 along Y", "25 along Z"]
    want += ["40 along X to a flat face", "60 along X to a %s8 hole" % DIA]
    want += ["85 along X to a %s8 hole" % DIA, "15 along Y to a %s8 hole" % DIA]
    want += ["30 along Y to a %s8 hole" % DIA, "12 along Z to a flat face", DIA + "8"]
    got = row.get("sizes_not_given")
    _print(sorted(got or []) == sorted(want), "3 every size nobody gave", got)
    said = ai("create_drawing", automatic=True, dimensions=True, sheet="A3")
    numbers = re.findall(r"(?<![\w.])(\d+)(?=[,;.])", said.partition("Dimensions:")[2])
    _print({"60", "85", "15", "30", "40", "12"} <= set(numbers), "3 the holes are located", said)
    row = _read(ai)[-1]
    _print("sizes_not_given" not in row, "3 nothing left", row.get("sizes_not_given"))
    _print("to_correct" not in row, "3 a clean sheet", row.get("to_correct"))
    return row


def elements(ai, row):
    views = _read(ai, drawing=row["id"], edges=True)[0]["views"]
    _print(
        [v["orientation"] for v in views] == ["Front", "Top", "Right", "Isometric"],
        "4 each view by its own side",
        [v["orientation"] for v in views],
    )
    top = [v for v in views if v["orientation"] == "Top"][0]
    circles = [e for e in top["elements"] if e["kind"] == "circle"]
    _print(len(circles) == 2 and not any(e.get("hidden") for e in circles), "4 once", circles)
    _print("elements" not in views[3] and "elements_note" in views[3], "4 no isometric lines")
    _print(views[3]["style"] == "Visible Edges", "2 the isometric view: visible edges", views[3])
    _print(row["title_block"]["Material"] == "", "2 MATERIAL is empty", row["title_block"])


def automatic(ai):
    ai("new_design", name="Bar")
    ai(
        "primitive", kind="box", plane="XY", x=0, y=0, length=100, width=20, height=20,
        operation="new_body",
    )  # fmt: skip
    said = ai("create_drawing", automatic=True, sheet="A3")
    page = drawing.drawings(_doc())[-1]
    scale = drawing.scale_of(drawing.base_views(page)[0])
    _print(scale == 2.0, "2 the scale that fits", (scale, said))
    _print("to_correct" not in _read(ai)[-1], "2 and nothing on anything else", _read(ai)[-1])


def places(ai, row):
    page = _doc().getObject(row["id"])
    base = drawing.base_views(page)[0]
    x, _y = drawing.view_position(base)
    ends = [{"kind": "line", "near": [-50, 0]}, {"kind": "line", "near": [50, -10]}]
    said = ai("add_drawing_dimension", view=base.Name, picks=ends, at=[x, 293.0])
    _print("outside the sheet's frame" in said, "5 a number off the frame is said", said)
    ai("undo")
    said = ai("edit_drawing_view", view=base.Name, style="Visible Edges")
    named = [v.Name for v in drawing.children_of(base) if not drawing.is_isometric(v)]
    _print(all(n in said for n in named) and "changed with it" in said, "6 who changed", said)
    _print({drawing.tangent_of(v) for v in [base] + drawing.children_of(base)[:2]} == {"Off"}, "6")
    ai("undo")


def pdf(ai, row, folder):
    path = os.path.join(folder, "stepped.pdf")
    said = ai("export_drawing", drawing=row["id"], format="pdf", path=path)
    if not os.path.isfile(path):
        _print(False, "7 a PDF without the window", said)
        return
    with open(path, "rb") as handle:
        data = handle.read()
    doc = po.read(data)
    number = doc.pages()[0]
    box = [float(v) for v in doc.objects[number][b"MediaBox"]]
    size = [round(v / MM, 1) for v in box[2:]]
    _print(size == [420.0, 297.0], "7 as big as the sheet", size)
    runs = "".join(r["text"] for r in drawing_pdf_core.text_runs(doc, number))
    want = ["100", "40", "60", "85", "Stepped", "PART NUMBER", "A3", "1st angle", "mm"]
    _print(all(w in runs for w in want), "7 its texts", [w for w in want if w not in runs])
    _print(b"osifont" in data, "7 osifont is in it")
    text = drawing_pdf_core.page_content(doc, number).decode("latin-1")
    text = text[text.index("/SFvisible BDC") :]
    lines = re.findall(r"([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S", text)
    scale = drawing.scale_of(drawing.base_views(_doc().getObject(row["id"]))[0])
    wide = {
        round((float(c) - float(a)) / MM / scale, 2)
        for a, b, c, d in lines
        if abs(float(b) - float(d)) < 1e-3
    }
    _print(100.0 in wide or -100.0 in wide, "7 100 mm are 100 mm", sorted(wide)[-5:])


class _Texts:
    """Takes a sheet's texts: [(text, x, y, height, rotation)]."""

    stacks = True

    def __init__(self):
        self.said = []

    def text(self, x, y, height, value, layer="0", align="left", rotation=0.0):
        self.said.append((value, round(x, 2), round(y, 2), round(height, 3), rotation))

    def __getattr__(self, _name):
        return lambda *_args, **_more: None


def lettering(row):
    """A note in a box 40 wide round x = 100 starts at 80 and is wrapped in it. A number 3.5 high
    with +0.015 / -0.002 has them 2.275 high, their feet 0.22 and -0.83 x 3.5 from its middle."""
    from fission180 import drawing_annot

    page = _doc().getObject(row["id"])
    note = drawing.add_text(page, ["GENERAL TOLERANCES ISO 2768-mK"], (100.0, 60.0), size=3.5)
    note.MaxWidth = 40.0
    ink = _Texts()
    drawing.dxf_object(ink, note)
    wide = [drawing.text_width(t[0], 3.5) for t in ink.said]
    _print(
        [t[0] for t in ink.said] == ["GENERAL", "TOLERANCES ISO", "2768-mK"]
        and {t[1] for t in ink.said} == {80.0}
        and max(wide) <= 40.0,
        "7 a note wraps in its box",
        ink.said,
    )
    dims = [d for d in drawing.annotations(page) if d.TypeId == drawing.DIMENSION]
    dim = [d for d in dims if d.Type == "DistanceX"][0]
    data = drawing_annot.dimension_settings(dim)
    data.update(tolerance="Deviation", upper=0.015, lower=-0.002)
    drawing_annot.set_dimension_settings(dim, data)
    ink = _Texts()
    drawing.dxf_object(ink, dim)
    view = dim.References2D[0][0]
    middle = drawing.view_position(view)[1] + dim.Y.Value
    high = ink.said[0][3] if ink.said else 0.0
    feet = [round(t[2] - middle, 2) for t in ink.said]
    want = [round(k * high, 2) for k in (-0.5, 0.22, -0.83)]
    _print(
        [t[0] for t in ink.said][1:] == ["+0.015", "-0.002"]
        and all(abs(a - b) < 0.02 for a, b in zip(feet, want)),  # (both are rounded, one of them twice)
        "7 tolerances over one another",
        (ink.said, feet, want),
    )


def picture(ai, row):
    from fission180 import drawing_pdf_export, drawing_pdf_font
    from fission180.ai import drawing_picture

    font, why = drawing_pdf_font.load(drawing_pdf_export.font_path())
    small = drawing_picture.letters("mm", 0.0, 0.0, 3.5, "left", 0.0, font)
    high = max(y for letter in small for ring in letter for _x, y in ring)
    _print(why is None and 2.0 < high < 3.0, "8 a small m is small", (why, high))
    answer = ai.run("get_drawing", {"drawing": row["id"], "picture": True}, ai.host)
    png = base64.b64decode(answer.get("image_png_base64") or "")
    _print(png[:4] == b"\x89PNG", "8 the picture")


def twelve(ai):
    ai("new_design", name="Twelve")
    for i in range(12):
        ai("new_component", label="Part number %d long name" % i)
        ai(
            "primitive", kind="box", plane="XY", x=20 * i, y=0, length=15, width=30,
            height=10 + 3 * i, operation="new_body",
        )  # fmt: skip
    shared = dict(sheet="A4", contents="full_assembly")
    said = ai("create_drawing", base_view="Front", parts_list=True, **shared)
    page = drawing.drawings(_doc())[-1]
    table = drawing.parts_list_of(page)
    if table is None:
        _print(False, "9 a parts list", said)
        return
    rect, view = drawing_tools.table_rect(table), drawing.view_rect(drawing.base_views(page)[0])
    frame = drawing_core.frame_rect("ISO", "A4")
    block = drawing_core.title_block_rect("ISO", "A4")
    _print(len(drawing.table_rows(table)) == 12, "9 twelve rows")
    _print(not drawing_core.rects_overlap(rect, view), "9 the list off the view", (rect, view))
    bad = []
    for balloon in drawing_tools.balloons_of(page):
        x, y = drawing.balloon_page_points(balloon)[1]
        round_it = (x - 6.7, y - 6.7, x + 6.7, y + 6.7)
        inside = frame[0] < round_it[0] and frame[1] < round_it[1]
        inside = inside and round_it[2] < frame[2] and round_it[3] < frame[3]
        on = [r for r in (rect, view, block) if drawing_core.rects_overlap(round_it, r)]
        if on or not inside:
            bad.append((balloon.Text, round(x, 1), round(y, 1)))
    _print(len(drawing_tools.balloons_of(page)) == 12 and not bad, "9 the balloons", bad)
    ai("create_drawing", base_view="Home", **shared)
    page = drawing.drawings(_doc())[-1]
    base = drawing.base_views(page)[0]
    said = ai("add_drawing_annotation", kind="parts_list", view=base.Name)
    refused = "There is no free place" in said and drawing.parts_list_of(page) is None
    _print(refused, "9 no room: refused", said)
    scale = re.search(r"at scale (1:\d+)", said)
    place = re.search(r"moved to \[([\d.]+), ([\d.]+)\]", said)
    if scale and place:
        ai("edit_drawing_view", view=base.Name, scale=1.0 / float(scale.group(1)[2:]))
        to = [float(v) for v in place.groups()]
        ai("modify_drawing", kind="move", items=[base.Name], to=to)
    said = ai("add_drawing_annotation", kind="parts_list", view=base.Name)
    _print(drawing.parts_list_of(page) is not None, "9 as it said, there is room then", said)


def slots(ai):
    ai("new_design", name="Slotted")
    cuts = [{"slot": [20, 15, 50, 15, 10]}, {"slot": [20, 45, 50, 45, 10]}]
    cuts += [{"slot": [80, 22, 80, 37, 8]}]
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 100, 60]}] + cuts)
    ai("extrude", profile="Sketch1", distance=5)
    ai("create_drawing", base_view="Top", sheet="A3", scale=1)
    line, end = "the centre line of a slot %s wide", "the centre of an end of a slot %s wide"
    want = ["100 along X", "60 along Y", "5 along Z", "R4", "R5"]
    want += ["15 along Y to " + line % 10, "45 along Y to " + line % 10]
    want += ["20 along X to " + end % 10, "50 along X to " + end % 10]
    want += ["80 along X to " + line % 8, "22 along Y to " + end % 8, "37 along Y to " + end % 8]
    got = _read(ai)[-1].get("sizes_not_given")
    _print(sorted(got or []) == sorted(want), "10 slots in a workshop's words", got)
    from fission180 import drawing_check

    page = drawing.all_pages(_doc())[-1]
    page.Fission180Units = "in"
    got = drawing_check.missing_sizes([page])
    wide = drawing_core.format_value(10, "in")
    _print(any(g.endswith(line % wide) for g in got), "10 the width in the sheet's inches", got)


def main():
    ai = _Ai()
    folder = tempfile.mkdtemp(prefix="fission180_readers_")
    try:
        _part(ai)
        layout(ai)
        row = sizes(ai)
        elements(ai, row)
        places(ai, row)
        pdf(ai, row, folder)
        picture(ai, row)
        lettering(row)
        automatic(ai)
        twelve(ai)
        slots(ai)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "stopped", exc)
    print("readers check done %d" % _count[0], flush=True)
