# SPDX-License-Identifier: LGPL-2.1-or-later
"""The DXF puts things where the sheet has them (drawings in depth, 2026-12-22; measured against
TechDraw's own drawing of the sheet): real FreeCAD, no window; run by
Fission180Tests/unit/test_drawing_out_freecad.py. Prints "out check BAD <what>" for every failed
check and "out check done <n>" at the end.

The plate of drawing_fixtures (80 x 50) in a Top view 1:1 at (120, 200) on an A3: its corner at
(80, 175) .. (160, 225) on the paper.

1 The length, its text in the middle at (120, 160), 3.5 mm: the line 1.02 x 3.5 = 3.57 below it, at
  156.43, 80 long; the text level, its foot at 158.25; extension lines end 2.8 past the line.
2 The height, its text at (65, 200): written upwards (90 degrees), its line at 68.57, 50 long.
3 The hole's diameter at (170, 225), up right of it: the line goes through the hole's middle
  (140, 210) and passes 3.57 under the text, which is turned like the line.
4 A balloon "1" of 5 mm at (50, 150): a circle of 5 x hypot(1.2, 0.5) = 6.5, a level bit of 5 mm,
  then the arrow to (90, 175).
5 The cut line, clicked from x 60 to 180: drawn from 70 to 170 (10 past the part), arrows there.
6 The caption SECTION A-A 5 mm high; two lines of a note 2.25 x 3.5 = 7.875 apart, starting under
  one another; accents and signs readable for every CAD program (\\U+00E9, %%c).
7 The same dimension on a view at 1:2 of a plate twice as far: the numbers stay the design's.
"""

import math
import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.headless.drawing_hunt3_check import line_edge, round_edge
from fission180 import drawing, drawing_sheets, turns

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    line = "out check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail)
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)


def entities(path):
    """[(kind, {code: value})] of a DXF's ENTITIES section."""
    with open(path, encoding="cp1252") as handle:
        rows = [line.strip() for line in handle]
    found, on = [], False
    for code, value in zip(rows[0::2], rows[1::2]):
        if (code, value) == ("2", "ENTITIES"):
            on = True
        elif on and code == "0":
            found.append((value, {}))
        elif on and found:
            found[-1][1].setdefault(code, value)
    return found


def main():
    doc = App.newDocument("Out")
    body = fx.plate(doc)
    page = drawing.create_drawing(doc, [body], label="Out")
    top = drawing.add_base_view(page, [body], 120.0, 200.0, orientation="Top", scale=1.0)
    doc.recompute()
    drawing.add_section(top, (-60.0, -10.0), (60.0, -10.0), (0.0, -60.0), (120.0, 120.0))
    doc.recompute()
    add = drawing.add_dimension
    add(top, [line_edge(top, (-40, -25), (40, -25))], "DistanceX", (120, 160))
    add(top, [line_edge(top, (-40, -25), (-40, 25))], "DistanceY", (65, 200))
    add(top, [round_edge(top, (20, 10))], "Diameter", (170, 225))
    drawing.add_balloon_at(top, (90, 175), (50, 150), "1")
    drawing.add_text(page, ["Größe \u230012 é", "ŁÓDŹ"], (110, 60))
    doc.recompute()
    drawing.refresh(page)
    path = os.path.join(tempfile.mkdtemp(), "out.dxf")
    drawing.export_dxf(page, path)
    found = entities(path)

    def number(values, *codes):
        return tuple(round(float(values[c]), 2) for c in codes)

    lines = [number(v, "10", "20", "11", "21") for k, v in found if k == "LINE"]
    dims = [
        number(v, "10", "20", "11", "21")
        for k, v in found
        if k == "LINE" and v["8"] == "DIMENSIONS"
    ]
    texts = {v["1"]: v for k, v in found if k == "TEXT"}

    def has(a, b, rows=dims):
        want = (a + b, b + a)
        return any(all(abs(p - q) < 0.02 for p, q in zip(r, w)) for r in rows for w in want)

    _print(has((80.0, 156.43), (160.0, 156.43)), "the length's line under its text", dims)
    t = texts.get("80", {})
    _print(t and number(t, "10", "20") == (120.0, 158.25) and "50" not in t, "its text level", t)
    _print(has((80.0, 175.0), (80.0, 153.63)), "extension lines go 2.8 past it", dims)
    _print(has((68.57, 175.0), (68.57, 225.0)), "the height's line beside its text", dims)
    t = texts.get("50", {})
    _print(t and float(t.get("50", 0)) == 90.0, "its text written upwards", t)
    t = texts.get("%%c10", {})
    turn = math.radians(float(t.get("50", 0))) if t else 0.0
    under = -(170.0 - 140.0) * math.sin(turn) + (225.0 - 210.0) * math.cos(turn)
    _print(abs(under - 3.57) < 0.01, "a diameter's line passes under its text", (turn, under))
    through = [
        r
        for r in dims
        if abs((r[0] - 140) * math.sin(turn) - (r[1] - 210) * math.cos(turn)) < 0.02
        and abs((r[2] - 140) * math.sin(turn) - (r[3] - 210) * math.cos(turn)) < 0.02
    ]
    _print(len(through) == 1, "and through the hole's middle", through)
    rings = [
        number(v, "10", "20", "40") for k, v in found if k == "CIRCLE" and v["8"] == "DIMENSIONS"
    ]
    _print(rings == [(50.0, 150.0, 6.5)], "a balloon's circle", rings)
    _print(
        has((56.5, 150.0), (61.5, 150.0)) and has((61.5, 150.0), (90.0, 175.0)), "its arrow", dims
    )
    cut = [
        number(v, "10", "20", "11", "21") for k, v in found if k == "LINE" and v["8"] == "CENTER"
    ]
    _print(has((70.0, 190.0), (170.0, 190.0), cut), "the cut line 10 past the part", cut)
    _print(
        has((70.0, 198.0), (70.0, 190.0)) or has((70.0, 182.0), (70.0, 190.0)), "arrows there", dims
    )
    _print(texts.get("SECTION A-A", {}).get("40") in ("5", "5.0"), "the caption 5 mm high", texts)
    first = texts.get("Gr\\U+00F6\\U+00DFe %%c12 \\U+00E9")
    second = texts.get("\\U+0141\\U+00D3D\\U+0179")
    _print(bool(first and second), "accents and signs", sorted(texts))
    if first and second:
        a, b = number(first, "10", "20"), number(second, "10", "20")
        _print(a[0] == b[0] and abs(a[1] - b[1] - 7.875) < 0.02, "a note's lines", (a, b))
    drawing.set_scale(top, 0.5)
    doc.recompute()
    drawing.refresh(page)
    ran = []
    turns.soon(lambda: ran.append("dxf"), doc=doc.Name)
    drawing.export_dxf(page, path)
    turns.soon(lambda: ran.append("sheets"), doc=doc.Name)
    drawing_sheets.caught_up([page])
    _print(ran == ["dxf", "sheets"], "what follows the last change of the design is done before a sheet goes to a file", ran)
    lines = [number(v, "10", "20", "11", "21") for k, v in entities(path) if k == "LINE"]
    texts = [v["1"] for k, v in entities(path) if k == "TEXT"]
    _print(
        has((100.0, 187.5), (140.0, 187.5), lines) and "80" in texts,
        "at 1:2: 40 on the paper, 80 said",
        texts,
    )
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)
    print("out check done %d" % _count[0], flush=True)
