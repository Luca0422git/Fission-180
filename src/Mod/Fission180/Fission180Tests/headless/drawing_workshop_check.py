# SPDX-License-Identifier: LGPL-2.1-or-later
"""What three real part drawings (a bearing housing, a shaft, a bracket) needed and did not get
(parity round, 2026-12-22): real FreeCAD, no window; run by
Fission180Tests/unit/test_drawing_workshop_freecad.py. Prints "workshop check BAD <what>" for every
failed check and "workshop check done <n>" at the end.

1 The housing: a disc 100 across with a counterbored 6.6 hole patterned 6 times on a circle of 82,
  revolved, 40 high. The note on a COPY says 6x and the counterbore; the hole table has six equal
  rows; Undo of nothing: a pattern of 4 says 4x. In its section the end faces (circles seen
  from the side) take a height: 40, which follows the part. Its isometric view stays within the
  frame though first angle puts it left of the sheet. A detail's size includes its rim.
2 The shaft: M20x2.5 on its first 25 mm (root radius 10 - 1.22687 * 2.5 / 2 = 8.4664), a tapped M8
  16 deep in its other end. Front view: two thin lines at 8.4664 along the thread. Section: the
  same, and two at 4 along 16 mm with a line across at the end. Thread Edges off: none. TechDraw
  draws them solid and centre marks dash-dot (the line numbers in the saved file). Details 3:1 of
  the thread, the tapped hole cut and seen end on have those lines, clipped to their circle.
3 The bracket: plate 80 x 50 with its corner at (80, 50) rounded: the hole table measures from the
  sharp corner, also after the plate got 10 mm longer. A section along a stepped line has its
  hatching in the DXF. A long text placed at the sheet's left edge starts inside the frame.
4 An exploded view of two boxes: a balloon's arrow lies on its part, not on a line drawn over it;
  the parts list placed by itself on an A3 stays within the frame.
5 The plate of drawing_changes_check, 80 made 100 long: the view's middle goes 10 mm to the right,
  so its left edge and its holes go 10 to the left of it, and the texts of their dimensions with
  them; the length's text stays. One text dragged 5, then 50 made 60 wide: 5 down, from where it
  was dragged to. Undo: back.
"""

import json
import math
import os
import re
import tempfile
import zipfile

import FreeCAD as App
import Part

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import (
    drawing,
    drawing_annot,
    drawing_core,
    drawing_cut,
    drawing_holetable,
    drawing_threads,
    drawing_tools,
)

_count = [0]
DIA, DEPTH, CBORE = "\u2300", "\u21a7", "\u2334"
ROOT = 10.0 - 1.22687 * 2.5 / 2.0


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "workshop check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True
    )


class _Ai:
    """The design is made as an AI app makes it (names given as it must)."""

    def __init__(self):
        from fission180.ai import headless

        self.run = headless.call
        self.host = headless.HeadlessHost(allow_overwrite=True)

    def __call__(self, tool, **args):
        answer = self.run(tool, args, self.host)
        for ident in re.findall(r"id (\w+)\)", answer["text"].partition("Required next")[2]):
            self.run("rename", {"target": ident, "name": "Named " + ident}, self.host)
        if answer.get("is_error"):
            print("workshop check: %s: %s" % (tool, answer["text"][:300]))
        return answer["text"]


def _lines(view):
    """The thread lines of a view, each from left / bottom, rounded."""
    out = []
    for x1, y1, x2, y2, style, weight in drawing_threads.side_lines(view):
        a, b = sorted([(round(x1, 2), round(y1, 2)), (round(x2, 2), round(y2, 2))])
        out.append((a, b, style, weight))
    return sorted(out)


def _cut_lines(detail):
    """The lines a detail draws of its view's threads and hatching, thin ones only."""
    rows = json.loads(drawing._get(detail, drawing_cut.KEY, "") or "[]")
    rows = [r for r in rows if abs(r[4] - drawing_cut.core_weight()) > 1e-6]
    ends = [
        ((round(r[0], 2) + 0.0, round(r[1], 2) + 0.0), (round(r[2], 2) + 0.0, round(r[3], 2) + 0.0))
        for r in rows
    ]
    return sorted(tuple(sorted(e)) for e in ends)


def _spans(view):
    return [line[:2] for line in _lines(view)]


def housing():
    ai = _Ai()
    ai("new_design", name="Housing")
    outline = [[20, 0], [50, 0], [50, 12], [32, 12], [32, 40], [26, 40], [26, 15], [20, 15]]
    ai("create_sketch", plane="XZ", geometry=[{"polyline": outline}])
    ai("revolve", profile="Sketch1", axis="Z")
    ai("create_sketch", plane="XY", offset=12, geometry=[{"circle": [41, 0, 2]}])
    bore = {"diameter": 11, "depth": 6.5}
    ai("hole", sketch="Sketch2", diameter=6.6, through_all=True, counterbore=bore)
    ai("pattern", kind="circular", features=["Hole1"], axis="Z", count=6)
    ai("create_drawing", base_view="Top", at=[105, 195], scale=1, style="Visible Edges")
    ai("add_drawing_view", kind="section", parent="BaseView", line=[[-60, 0], [60, 0]], side=-1)
    doc = App.ActiveDocument
    copy = {"kind": "circle", "near": [20.5, 41 * math.sin(math.pi / 3)], "radius": 3.3}
    said = ai("add_drawing_annotation", kind="hole_note", view="BaseView", pick=copy)
    want = "6x %s6.60 THRU / %s %s11.00 %s 6.50" % (DIA, CBORE, DIA, DEPTH)
    _print(want in said, "a copy's note: how many, and the counterbore", said)
    ai("add_drawing_annotation", kind="hole_table", view="BaseView")
    page = doc.getObject("Drawing")
    table = drawing_holetable.tables_of(page)[0]
    sizes = {r["Size"] for r in drawing_holetable.rows_of(table)}
    counter = [s for s in sizes if CBORE in s]
    _print(
        len([r for r in drawing_holetable.rows_of(table) if r["Size"] in counter]) >= 6
        and sum("6.60" in s for s in sizes) == 1,
        "the hole table: six equal rows",
        drawing_holetable.rows_of(table),
    )
    doc.getObject("Pattern1").Occurrences = 4
    doc.recompute()
    drawing.refresh(page)
    note = [o for o in drawing.annotations(page) if drawing_annot.is_annotation(o)][0]
    text = drawing_annot.annotation_data(note).get("text")
    _print(text[0] == "4x %s6.60 THRU" % DIA, "a pattern of 4: 4x", text)

    # the section's end faces are circles seen from the side
    section = doc.getObject("Section")
    level = [
        (n, i)
        for n, i in drawing_annot.elements(section)
        if i["kind"] == "line" and abs(i["p1"][1] - i["p2"][1]) < 1e-6
    ]
    top = [n for n, i in level if abs(i["p1"][1] - 20.0) < 1e-3 and i["p2"][0] * i["p1"][0] < 0]
    bottom = [n for n, i in level if abs(i["p1"][1] + 20.0) < 1e-3]
    _print(bool(top) and bool(bottom), "an end face seen from the side is a line", level)
    if top and bottom:
        dim = drawing.add_dimension(section, [top[0], bottom[0]], "DistanceY", (200, 105))
        doc.recompute()
        _print(
            drawing.dimension_text(dim) == "40", "it takes a height", drawing.dimension_text(dim)
        )
        sketch = doc.getObject("Sketch1")
        higher = [App.Vector(x, 45 if y == 40 else y, 0) for x, y in outline]
        sketch.deleteAllGeometry()
        for p, q in zip(higher, higher[1:] + higher[:1]):
            sketch.addGeometry(Part.LineSegment(p, q))
        doc.recompute()
        drawing.refresh(page)
        doc.recompute()
        _print(
            drawing.dimension_text(dim) == "45",
            "and follows the part: 45",
            (drawing.dimension_text(dim), doc.getObject("Body").Shape.BoundBox.ZLength),
        )

    ai("add_drawing_view", kind="projected", parent="BaseView", direction="FrontTopRight")
    rect = drawing.view_rect(doc.getObject("ProjectedView"))
    frame = drawing_core.frame_rect("ISO", "A3")
    _print(
        rect[0] >= frame[0] and rect[1] >= frame[1] and rect[2] <= frame[2] and rect[3] <= frame[3],
        "the isometric view is on the sheet",
        rect,
    )
    ai("add_drawing_view", kind="detail", parent="Section", center=[41, 14], radius=9, scale=3)
    half = drawing.view_extent(doc.getObject("Detail"))
    _print(min(half) >= 27.0 - 1e-6, "a detail is as big as its circle (9 at 3:1)", half)
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)


def shaft():
    ai = _Ai()
    ai("new_design", name="Shaft")
    outline = [[0, 0], [100, 0], [100, 12.5], [28, 12.5], [28, 8.5], [25, 8.5], [25, 10], [0, 10]]
    ai("create_sketch", plane="XZ", geometry=[{"polyline": outline}])
    ai("revolve", profile="Sketch1", axis="X")
    thread = {"type": "cylinder", "radius": 10, "count": 1}
    ai("thread", faces=thread, designation="M20x2.5")
    end = {"type": "plane", "normal": [1, 0, 0], "at": {"axis": "x", "value": "max"}, "count": 1}
    ai(
        "hole", face=end, at=[100, 0, 0], tap_type="tapped", designation="M8x1.25", depth=20,
        tap_depth=16,
    )  # fmt: skip
    ai("create_drawing", base_view="Front", at=[200, 200], scale=1, style="Visible Edges")
    cut = [[-60, 0], [60, 0]]
    ai("add_drawing_view", kind="section", parent="BaseView", line=cut, at=[200, 110])
    doc = App.ActiveDocument
    page = doc.getObject("Drawing")
    base, section = doc.getObject("BaseView"), doc.getObject("Section")
    r = round(ROOT, 2)
    root = [((-50.0, -r), (-25.0, -r)), ((-50.0, r), (-25.0, r))]
    _print(_spans(base) == sorted(root), "M20 from the side: its root lines", _spans(base))
    tapped = [((34.0, -4.0), (50.0, -4.0)), ((34.0, 4.0), (50.0, 4.0)), ((34.0, -4.0), (34.0, 4.0))]
    _print(_spans(section) == sorted(root + tapped), "cut: M8, 16 of 20 deep too", _spans(section))
    marks = len(base.CosmeticEdges)
    _print(marks == 2, "they are drawn on the view", marks)
    drawing_threads.set_shown(base, False)
    drawing.refresh(page)
    _print(
        len(base.CosmeticEdges) == 0 and not drawing_threads.shown(base), "Thread Edges off: none"
    )
    drawing_threads.set_shown(base, True)
    side = drawing.add_projected(base, "Right", 60.0, 200.0)
    doc.recompute()
    drawing.refresh(page)
    circles = [n for n, i in drawing_annot.elements(side) if i["kind"] == "circle"]
    drawing.add_center_mark(side, circles[0])
    path = os.path.join(tempfile.mkdtemp(), "shaft.FCStd")
    doc.saveAs(path)
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("Document.xml").decode("utf-8")
    pairs = set(re.findall(r'<Style value="(\d+)"/>.*?<LineNumber value="(-?\d+)"/>', xml, re.S))
    _print(
        ("1", "1") in pairs and ("4", "10") in pairs and len(pairs) == 2,
        "thin lines are solid and centre marks dash-dot",
        pairs,
    )
    dxf = os.path.join(os.path.dirname(path), "shaft.dxf")
    drawing.export_dxf(page, dxf)
    with open(dxf) as handle:
        words = [line.strip() for line in handle]
    on = sum(
        1 for a, b, c in zip(words, words[1:], words[2:]) if (a, b, c) == ("LINE", "8", "THREAD")
    )
    _print(on >= 6, "in the DXF on a layer of their own", on)
    # details of them: the thread lines go with their view, clipped to the circle
    details = []
    for k, (parent, centre, radius) in enumerate(
        ((base, (-30.0, ROOT), 5.0), (section, (34.0, 0.0), 6.0), (side, (0.0, 0.0), 6.0))
    ):
        details.append(
            drawing.add_detail(parent, centre, radius, (330.0, 60.0 + 70 * k), scale=3.0)
        )
    drawing.wait_for_detail_cuts()
    doc.recompute()
    drawing.refresh(page)
    found = [_cut_lines(d) for d in details]
    _print(found[0] == [((-5.0, 0.0), (5.0, 0.0))], "a detail of the thread: its root", found[0])
    far = round(math.sqrt(36.0 - 16.0), 2)
    want = [((0.0, -4.0), (0.0, 4.0)), ((0.0, -4.0), (far, -4.0)), ((0.0, 4.0), (far, 4.0))]
    got = [line for line in found[1] if line[0][0] == 0.0 and abs(line[0][1]) == 4.0]
    _print(got == want, "a detail of the tapped hole in the section", (got, want))
    away = {round(math.hypot(*p), 1) for line in found[2] for p in line}
    _print(away == {4.0}, "a detail of the hole seen end on: its thread circle", away)
    drawing_threads.set_shown(base, False)
    drawing.refresh(page)
    _print(not _cut_lines(details[0]), "Thread Edges off: the detail's too", _cut_lines(details[0]))
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)


def bracket():
    doc = App.newDocument("Bracket")
    body = fx.plate(doc)
    page = drawing.create_drawing(doc, [body], label="Bracket")
    view = drawing.add_base_view(page, [body], 150, 200, orientation="Top", scale=1.0)
    doc.recompute()
    origin = drawing_holetable.corner_anchor(view, (39.0, 24.0), 3.0)
    _print(origin is not None and origin["kind"] == "corner", "the sharp corner of a rounded one")
    far = drawing_holetable.corner_anchor(view, (20.0, 10.0), 3.0)
    _print(far is None, "a click elsewhere is no corner", far)
    sharp = drawing_holetable.corner_anchor(view, (-39.0, -24.0), 3.0)
    _print(sharp is not None and sharp["kind"] == "vertex", "a sharp corner is its point", sharp)
    table = drawing_holetable.add_hole_table(page, view, origin, (300.0, 280.0))

    def places():
        return sorted((r["X"], r["Y"]) for r in drawing_holetable.rows_of(table))

    want = [("-20.00", "-15.00"), ("-60.00", "-35.00")]
    _print(places() == want, "X and Y from the sharp corner", places())
    doc.getObject("Box").Length = 90.0
    doc.recompute()
    drawing.refresh(page)
    want = [("-30.00", "-15.00"), ("-70.00", "-35.00")]
    _print(places() == want, "the plate 10 longer: the corner moved along", places())
    points = [(-25.0, -33.0), (-25.0, 0.0), (15.0, 0.0), (15.0, 33.0)]
    drawing.add_section(view, points[0], points[-1], (110.0, 0.0), (260.0, 200.0), points=points)
    doc.recompute()
    drawing.refresh(page)
    path = os.path.join(tempfile.mkdtemp(), "bracket.dxf")
    drawing.export_dxf(page, path)
    with open(path) as handle:
        words = [line.strip() for line in handle]
    hatch = sum(
        1 for a, b, c in zip(words, words[1:], words[2:]) if (a, b, c) == ("LINE", "8", "HATCH")
    )
    _print(hatch >= 6, "a stepped section is hatched in the DXF", hatch)
    ai = _Ai()
    long = "GENERAL TOLERANCES ISO 2768-mK UNLESS STATED"
    ai("add_drawing_annotation", kind="text", text=long, at=[25, 30])
    x = drawing._value(doc.getObject("Text").X)
    _print(20.0 + 40.0 < x < 120.0, "a long note starts inside the frame", x)
    App.closeDocument(doc.Name)


def assembly():
    from fission180 import drawing_tools

    ai = _Ai()
    ai("new_design", name="Pair")
    for label, z in (("Lower", 0), ("Upper", 10)):
        ai("new_component", label=label)
        ai(
            "primitive", kind="box", plane="XY", x=-30, y=-20, length=60, width=40, height=10,
            operation="new_body",
        )  # fmt: skip
    ai("anim_explode", at=2, scale=1.0, trails=True)
    ai("create_drawing", contents="full_assembly", storyboard="Storyboard1", base_view="Home")
    doc = App.ActiveDocument
    page = doc.getObject("Drawing")
    drawing.refresh(page)
    doc.recompute()
    ai("add_drawing_annotation", kind="parts_list", view="BaseView", at=[20, 280])
    view = doc.getObject("BaseView")
    _print(len(view.CosmeticEdges) >= 1, "the exploded view has trail lines")
    # a long line drawn across the lower part (a trail line is one): not a place for its balloon
    top = drawing.add_base_view(page, drawing._view_sources(view), 120, 90, orientation="Top")
    drawing.set_scale(top, 1.0)
    doc.recompute()
    drawing.cosmetic_line(top, App.Vector(-95, 7, 0), App.Vector(95, 7, 0), 2, 0.18)
    x, y = drawing.view_position(top)
    for body in drawing._view_sources(top):
        spot = drawing.component_anchor(top, [body.Name])
        if spot is not None:
            _print(abs(spot[1] - y - 7.0) > 1.0, "a balloon's arrow is not on it", spot)
    # (a balloon beside a view with a dimension stands clear of its number)
    box = drawing.view_rect(top)
    name = [n for n, i in drawing_annot.elements(top) if i["kind"] == "line"][0]
    dim = drawing.add_dimension(top, [name], "Distance", (box[0] - 12.0, y))
    doc.recompute()
    grown = drawing.balloon_box(top)
    _print(abs(grown[0] - (box[0] - 17.0)) < 1e-6 and grown[1:] == box[1:], "its box", (box, grown))
    drawing.delete_objects(doc, [dim])
    table = drawing.parts_list_of(page)
    drawing.delete_objects(doc, [table])
    ai("add_drawing_annotation", kind="parts_list", view="BaseView", balloons=False)
    rect = drawing_tools.table_rect(drawing.parts_list_of(page))
    frame = drawing_core.frame_rect("ISO", "A3")
    _print(rect[2] <= frame[2], "a parts list without a place stays within the frame", rect)
    App.closeDocument(doc.Name)


def texts():
    from Fission180Tests.headless.drawing_changes_check import Sheet

    sheet = Sheet("Texts")
    sheet.settle()
    doc, box = sheet.doc, sheet.doc.getObject("Box")
    keys = ("length", "height", "hole 1", "hole 2")

    def places():
        found = {k: sheet.dims[k] for k in keys}
        return {k: (drawing._value(d.X), drawing._value(d.Y)) for k, d in found.items()}

    def change(prop, value):
        doc.openTransaction("Change")
        setattr(box, prop, value)
        doc.recompute()
        doc.commitTransaction()
        sheet.settle()

    def went(before, after):
        return {
            k: tuple(round(b - a, 2) + 0.0 for a, b in zip(before[k], after[k])) for k in keys
        }

    first = places()
    change("Length", 100.0)
    second = places()
    left = (-10.0, 0.0)
    want = {"length": (0.0, 0.0), "height": left, "hole 1": left, "hole 2": left}
    _print(went(first, second) == want, "80 to 100: the texts", went(first, second))
    sheet.dims["hole 1"].X = drawing._value(sheet.dims["hole 1"].X) + 5.0
    sheet.settle()
    third = places()
    _print(went(second, third)["hole 1"] == (5.0, 0.0), "a dragged text stays", third)
    change("Width", 60.0)
    fourth = places()
    down = (0.0, -5.0)
    want = {"length": down, "height": (0.0, 0.0), "hole 1": down, "hole 2": down}
    _print(went(third, fourth) == want, "50 to 60: the texts", went(third, fourth))
    doc.undo()
    sheet.settle()
    _print(went(third, places()) == dict.fromkeys(keys, (0.0, 0.0)), "Undo", went(third, places()))
    # (the view's middle is 120 from the sheet's left edge, the frame 20: 10 more to the left
    # would be on the frame; it stops 6 inside, and comes back whole)
    sheet.dims["height"].X = -90.0
    sheet.settle()
    change("Length", 120.0)
    _print(places()["height"][0] == -94.0, "a text stops at the frame", places()["height"])
    change("Length", 100.0)
    _print(places()["height"][0] == -90.0, "and comes back", places()["height"])
    App.closeDocument(doc.Name)


def flat():
    """6 A box 60 x 40 with edges folded up 20 on all four sides, its flat pattern and bend table:
    the table on empty paper, four identifiers 18 or more apart, outside the flat. Edges 30 high:
    each identifier 10 further out; the table's place stays."""
    from fission180 import flatpattern_drawing as fpd

    ai = _Ai()
    ai("new_design", name="Box")
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40]}])
    ai("flange", kind="base", profile="Sketch1")
    top = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
    ai("flange", kind="edge", edges=top, height=20)
    low = {"type": "plane", "normal": [0, 0, -1], "at": {"axis": "z", "value": "min"}, "count": 1}
    ai("flat_pattern", face=low)
    doc = App.ActiveDocument or list(App.listDocuments().values())[-1]
    fp = [o for o in doc.Objects if drawing.kind(o) == "FlatPattern"][0]
    page = drawing.create_drawing(doc, [fp], label="Flat")
    view = drawing.add_base_view(page, [fp], 150.0, 180.0, orientation="Top", scale=1.0)
    doc.recompute()
    table, balloons = fpd.add_bend_table(page, view, None)
    doc.recompute()
    drawing.refresh(page)
    rect, box = drawing_tools.table_rect(table), drawing.view_rect(view)
    _print(not drawing_core.rects_overlap(rect, box), "the bend table beside the flat", (rect, box))

    def spots():
        return [drawing.balloon_page_points(b)[1] for b in balloons]

    def outside():
        x0, y0, x1, y1 = drawing.view_rect(view)
        return [round(max(x0 - x, x - x1, y0 - y, y - y1), 2) for x, y in spots()]

    first = spots()
    apart = [math.dist(a, b) for i, a in enumerate(first) for b in first[i + 1 :]]
    _print(len(first) == 4 and min(apart) >= 18.0 - 1e-6, "identifiers apart", first)
    before = outside()
    _print(min(before) > 7.0, "identifiers outside the flat", before)
    [o for o in doc.Objects if "Flange2" in o.Name][0].Height = 30.0
    doc.recompute()
    drawing.refresh(page)
    drawing.refresh(page)
    moved = [round(math.dist(a, b), 2) for a, b in zip(first, spots())]
    _print(moved == [10.0] * 4 and outside() == before, "flanges 10 higher", (moved, outside()))
    _print(drawing_tools.table_rect(table) == rect, "the table stays", rect)
    flange = [o for o in doc.Objects if "Flange2" in o.Name][0]
    for height in (75.0, 20.0):  # (higher than the sheet has room for, and back)
        flange.Height = height
        doc.recompute()
        drawing.refresh(page)
        drawing.refresh(page)
        frame = drawing_core.frame_rect("ISO", "A3")
        inside = all(frame[0] < x < frame[2] and frame[1] < y < frame[3] for x, y in spots())
        _print(inside, "flanges %g high: identifiers on the sheet" % height, spots())
    back = max(math.dist(a, b) for a, b in zip(first, spots()))
    _print(back < 1e-2, "flanges 20 high again: identifiers where they were", spots())
    App.closeDocument(doc.Name)


def main():
    for part in (housing, shaft, bracket, assembly, texts, flat):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, part.__name__, exc)
    drawing.wait_for_detail_cuts()
    print("workshop check done %d" % _count[0], flush=True)
