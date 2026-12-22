# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the drawing reports had left open (2026-12-22): real FreeCAD, no window; run by
Fission180Tests/unit/test_drawing_left_open_freecad.py. Prints "left open check BAD <what>" for
every failed check and "left open check done <n>" at the end.

The part: a plate 100 x 60 x 4.35 with a hole 8 at (70, 30) and a notch 2.35 wide from its left end.

1 A number that has no room in its dimension (4.35, 7.4 mm wide at 1:1) stands beside it, not over
  the extension lines; the DXF's line reaches it, its arrows come from outside. In an ASME drawing
  (level) it stands beside the upright line in the DXF as on the sheet.
2 The plate 100 -> 140: a leader's, a hole note's and a surface symbol's words go as far as the edge
  they point at; a balloon beside the view stays as far from it. All stay inside the frame.
3 Three decimals in the drawing's Document Settings: in its hole notes too.
4 A view whose parts are all hidden is named.
5 A section that finds no place beside a view near the frame: the answer names the move that makes
  one, and there is room after it.
6 The letter of a detail's circle: on the right end of the plate, where the part is to its left, it
  stays at the right; at the left end of the notch it goes where no line of the part is under it.
"""

import re

import FreeCAD as App

from Fission180Tests.headless.drawing_workshop_check import _Ai
from fission180 import drawing, drawing_annot, drawing_check

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "left open check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _part(ai):
    ai("new_design", name="Plate")
    ai("new_component", label="Plate")
    outline = {"polyline": [[2.35, 0], [100, 0], [100, 60], [0, 60], [0, 40], [2.35, 40]]}
    ai("create_sketch", plane="XY", geometry=[outline, {"circle": [70, 30, 4]}])
    ai("extrude", profile="Sketch1", distance=4.35, operation="new_body")


def _page():
    return drawing.drawings(App.ActiveDocument)[-1]


def _dim(page, text):
    for one in drawing.annotations(page):
        if one.TypeId == drawing.DIMENSION and drawing.dimension_text(one) == text:
            return one
    return None


def _ink(obj):
    ink = drawing_check.Ink()
    drawing.dxf_object(ink, obj)
    return ink


def _apart(dim, axis):
    """(the text's box, the two extension lines) along an axis on the sheet."""
    box = _ink(dim).texts[0][1]
    x = drawing.view_position(dim.References2D[0][0])[axis]
    sign = -1.0 if axis else 1.0
    ends = sorted(x + sign * (p.y if axis else p.x) for p in dim.getLinearPoints())
    return (min(p[axis] for p in box), max(p[axis] for p in box)), ends


def short(ai):
    for sheet, name in (("A3", "ISO"), ("B", "ASME")):
        ai("create_drawing", automatic=True, dimensions=True, sheet=sheet, units="mm")
        page = _page()
        dim = _dim(page, "4.35")
        if dim is None:
            _print(False, "1 %s: 4.35 is there" % name)
            continue
        text, ends = _apart(dim, 1)
        lines = [q for line in _ink(dim).lines for q in line]
        if name == "ISO":
            aside = text[0] > ends[1] or text[1] < ends[0]
            far = min(abs(p[1] - e) for p in lines for e in text)
        else:  # (level beside the upright line, a short level line to it)
            text = _apart(dim, 0)[0]
            upright = [p[0] for p, q in _ink(dim).lines if abs(p[0] - q[0]) < 1e-6]
            aside = all(x < text[0] or x > text[1] for x in upright)
            far = min(abs(p[0] - e) for p in lines for e in text)
        _print(aside, "1 %s: beside its line" % name, (text, ends))
        _print(far < 3.0, "1 %s: its line reaches it" % name, far)
        _print(not drawing_check.problems(page), "1 %s: clean" % name, drawing_check.problems(page))


def _tip(view, obj):
    point = drawing_annot.page_point(view, drawing_annot.annotation_data(obj)["anchor"])
    return point[0] - drawing.view_position(view)[0]


def grown(ai):
    ai(
        "create_drawing", base_view="Top", sheet="A3", scale=1, parts_list=True,
    )  # fmt: skip
    page = _page()
    view = drawing.base_views(page)[0]
    edge, hole = {"kind": "line", "near": [50, 0]}, {"kind": "circle", "near": [20, 0]}
    at = list(drawing.local_to_page(view, (62, 12)))
    ai("add_drawing_annotation", kind="leader", text="Deburr", view=view.Name, pick=edge, at=at)
    at = list(drawing.local_to_page(view, (62, -12)))
    ai("add_drawing_symbol", kind="surface_texture", view=view.Name, pick=edge, at=at)
    at = list(drawing.local_to_page(view, (35, 40)))
    ai("add_drawing_annotation", kind="hole_note", view=view.Name, pick=hole, at=at)
    balloon = next(o for o in drawing.annotations(page) if o.TypeId == drawing.BALLOON)
    balloon.X, balloon.Y = -64.0, 5.0
    ai("get_drawing")  # (looked at once: where everything stands is known)
    notes = drawing_annot.annotations_of(page)
    was = [list(drawing_annot.annotation_data(o)["off"]) for o in notes]
    tips = [_tip(view, o) for o in notes]
    _print(len(notes) == 3, "2 three notes", len(notes))
    half = drawing.view_extent(view)[0]
    ai("set_sketch_dimension", sketch="Sketch1", constraint="g0.width", value=140)
    grew = drawing.view_extent(view)[0] - half
    if abs(grew) < 1.0:
        sketch = App.ActiveDocument.getObject("Sketch1")
        _print(False, "2 the plate is longer", [c.Name or c.Type for c in sketch.Constraints])
        return
    ai("get_drawing")
    for obj, old, tip in zip(notes, was, tips):
        data = drawing_annot.annotation_data(obj)
        moved, wanted = data["off"][0] - old[0], _tip(view, obj) - tip
        _print(abs(wanted) > 1.0, "2 %s: its edge moved" % data["kind"], wanted)
        _print(abs(moved - wanted) < 0.01, "2 %s goes along" % data["kind"], (moved, wanted))
    _print(
        abs(balloon.X.Value + 64.0 + grew) < 0.01, "2 the balloon goes out", (balloon.X.Value, grew)
    )


def settings(ai):
    page = _page()
    view = drawing.base_views(page)[0]
    ai("drawing_sheet", action="document_settings", drawing=page.Name, precision="0.123")
    ai("drawing_sheet", action="document_settings", drawing=page.Name, trailing_zeros=True)
    ai("get_drawing")
    note = next(
        o
        for o in drawing_annot.annotations_of(page)
        if drawing_annot.annotation_data(o)["kind"] == "holenote"
    )
    said = drawing_annot.describe(note)
    _print("8.000" in said, "3 the hole note's decimals", said)
    drawing._add(view, "App::PropertyBool", drawing.EMPTIED, True)  # (as when its part is gone)
    found = drawing_check.words(drawing_check.problems(page), 20)
    _print("shows nothing" in found, "4 an empty view is named", found)


def section(ai):
    ai("create_drawing", base_view="Top", sheet="A4", scale=1, at=[230, 150])
    page = _page()
    base = drawing.base_views(page)[0].Name
    said = ai("add_drawing_view", kind="section", parent=base, line=[[-60, 0], [60, 0]])
    moves = re.findall(r"(\w+) (by|to) \[([-\d.]+), ([-\d.]+)\]", said.partition("kind move: ")[2])
    _print("Look at the sheet" in said and moves, "5 the move is named", said)
    for name, how, x, y in moves:
        ai("modify_drawing", kind="move", items=[name], **{how: [float(x), float(y)]})
    found = drawing_check.problems(page)
    _print(len(drawing.all_views(page)) == 2 and not found, "5 there is room after it", found)


def letter(ai):
    from fission180 import drawing_letters as letters

    ai("create_drawing", base_view="Top", sheet="A3", scale=1)
    base = drawing.base_views(_page())[0]
    edges = drawing_check._edges(base)
    # (circles of 8 round a corner and round two places on the upper edge: at the right the letter
    # of the last two would stand on that edge)
    for spot, stays in (([70, 26], True), ([20, 24], False)):
        ai("add_drawing_view", kind="detail", parent=base.Name, center=spot, radius=8)
        details = letters.details_of(base)
        high = drawing._label_size()
        on = []
        for one in details:
            box = drawing_check.text_box(*letters.spot(one, high), high, one.Reference)
            on += [e for e in edges if drawing_check.depth(list(e), box) > 0.25]
        _print(not on, "6 the letters lie on no line", (spot, letters.angle_of(base), on[:2]))
        first = [
            drawing_check.text_box(*letters.spot(one, high, 0.0), high, one.Reference)
            for one in details
        ]
        hit = any(drawing_check.depth(list(e), b) > 0.25 for e in edges for b in first)
        _print(hit != stays, "6 at the right it %s" % ("would not" if stays else "would"), hit)


def main():
    ai = _Ai()
    try:
        _part(ai)
        short(ai)
        grown(ai)
        settings(ai)
        section(ai)
        letter(ai)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "stopped", exc)
    print("left open check done %d" % _count[0], flush=True)
