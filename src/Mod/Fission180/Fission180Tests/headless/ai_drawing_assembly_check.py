# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawing of a small winch a fresh reader made through the AI connector (2026-12-22): real
FreeCAD, no window; run by Fission180Tests/unit/test_ai_drawing_finish_freecad.py. Prints
"winch check BAD <what>" for every failed check and "winch check done <n>" at the end.

Six parts on an A4: a base plate 100 x 70 x 8, two uprights, a shaft, a drum, a crank.

1 Automatic with the parts list: 1:2 (it was 1:4 in a corner), nothing over anything else, the six
  balloons on the isometric view with leaders that do not cross.
2 Views asked for at 1:2, the list later: refused, and the moves it names make room for it.
3 A scale too big for the sheet: drawn at the one that fits, and said; never past the frame or on the
  title block.
4 A balloon on the title block and two leaders that cross are told.
"""

import re

import FreeCAD as App

from Fission180Tests.headless.drawing_workshop_check import _Ai
from fission180 import drawing, drawing_check, drawing_core, drawing_tools

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("winch check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _winch(ai):
    def bore(r):
        return {"circle": [50, 45, r]}

    upright = [{"rect": [30, 8, 70, 62]}, bore(5)]
    corners = [{"circle": [x, y, 3]} for x in (8, 92) for y in (8, 62)]
    parts = [
        ("Base plate", "XY", 0, [{"rect": [0, 0, 100, 70]}] + corners, 8),
        ("Upright left", "XZ", 16, upright, -8),
        ("Upright right", "XZ", 60, upright, -8),
        ("Shaft", "XZ", -6, [bore(5)], 80),
        ("Drum", "XZ", 18, [bore(14), bore(5)], 32),
        ("Crank", "XZ", -8, [{"rect": [43, 38, 57, 84]}, bore(5)], 6),
    ]
    ai("new_design", name="Winch")
    for i, (name, plane, offset, geometry, far) in enumerate(parts):
        ai("new_component", label=name)
        ai("create_sketch", plane=plane, offset=offset, geometry=geometry)
        ai("extrude", profile="Sketch%d" % (i + 1), distance=far, operation="new_body")


def _page():
    return drawing.drawings(App.ActiveDocument)[-1]


def _within(page):
    """The views past the frame or on the title block."""
    frame = drawing_core.frame_rect("ISO", "A4")
    block = drawing_core.title_block_rect("ISO", "A4")
    bad = []
    for view in drawing.all_views(page):
        r = drawing.view_rect(view)
        inside = frame[0] <= r[0] and frame[1] <= r[1] and r[2] <= frame[2] and r[3] <= frame[3]
        if not inside or drawing_core.rects_overlap(r, block):
            bad.append((view.Label, r))
    return bad


def _balloons(page, what):
    made = drawing_tools.balloons_of(page)
    on = {b.SourceView.Label for b in made}
    _print(len(made) == 6, what + ": six balloons", len(made))
    _print(all("Isometric" in label for label in on), what + ": on the isometric view", on)
    _print(not drawing_check.problems(page), what + ": clean", drawing_check.problems(page))


def automatic(ai):
    said = ai("create_drawing", automatic=True, sheet="A4", parts_list=True)
    page = _page()
    _print("scale 1:2;" in said, "1 at 1:2", said)
    _print(len(drawing.all_views(page)) == 4 and not _within(page), "1 four views", _within(page))
    _print(drawing.parts_list_of(page) is not None, "1 the list", said)
    _balloons(page, "1")
    return page


def told(page):
    one, two = drawing_tools.balloons_of(page)[:2]
    was = (one.X.Value, one.Y.Value), (two.X.Value, two.Y.Value)
    one.X, one.Y = was[1]
    two.X, two.Y = was[0]
    found = drawing_check.words(drawing_check.problems(page), 20)
    _print("leaders of" in found and "cross" in found, "4 crossing leaders", found)
    (one.X, one.Y), (two.X, two.Y) = was
    view, block = one.SourceView, drawing_core.title_block_rect("ISO", "A4")
    s, y = drawing.scale_of(view), drawing.view_position(view)[1]
    one.Y = (block[3] + 4.0 - y) / s
    found = drawing_check.words(drawing_check.problems(page), 20)
    _print("over the title block" in found, "4 a balloon on the title block", found)
    one.Y = was[0][1]


def later(ai):
    four = dict(base_view="Front", projected=["Top", "Right", "FrontTopRight"], sheet="A4")
    ai("create_drawing", scale=0.5, **four)
    page = _page()
    _print(not _within(page), "2 the views on the sheet", _within(page))
    said = ai("add_drawing_annotation", kind="parts_list")
    moves = re.findall(r"(\w+) to \[([\d.]+), ([\d.]+)\]", said)
    _print("There is no free place" in said and len(moves) == 4, "2 the moves are named", said)
    for name, x, y in moves:
        ai("modify_drawing", kind="move", items=[name], to=[float(x), float(y)])
    corner = re.search(r"the list at \[([\d.]+), ([\d.]+)\]", said)
    at = {"at": [float(v) for v in corner.groups()]} if corner else {}
    said = ai("add_drawing_annotation", kind="parts_list", **at)
    _print(drawing.parts_list_of(page) is not None, "2 there is room then", said)
    _print(abs(drawing.scale_of(drawing.base_views(page)[0]) - 0.5) < 1e-9, "2 still at 1:2")
    _balloons(page, "2")
    said = ai("create_drawing", scale=1, **four)
    page = _page()
    _print("1:1 is too big for these views on this A4 sheet: drawn at 1:2" in said, "3 said", said)
    _print(not _within(page), "3 the views on the sheet", _within(page))


def main():
    ai = _Ai()
    try:
        _winch(ai)
        told(automatic(ai))
        later(ai)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "stopped", exc)
    print("winch check done %d" % _count[0], flush=True)
