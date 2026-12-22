# SPDX-License-Identifier: LGPL-2.1-or-later
"""Section Depth on cut lines with bends (gap G-43, 2026-12-22): real FreeCAD, no window; run
by Fission180Tests/unit/test_drawing_bent_depth_freecad.py. Prints "bent depth check BAD
<what>" for every failed check and "bent depth check done <n>" at the end.

A plate 80 x 50 x 10 round the origin with 10 mm holes at (-20, -10) and (20, 10), and pins
2 mm across standing 5 mm on it, each at a known distance behind one run of the cut line. A
pin shows as two lines 1 mm to each side of its middle, above the plate.

1 Offset, line (-20, -33) (-20, 0) (20, 0) (20, 33), seen from -X. Pins at (-12, -18): 8 behind
  the first run; (28, 21): 8 behind the second (48 behind the first); (10, -8): 30 behind the
  first. Full: all three; Distance 10: the first two; Slice: none. In every mode the line at the
  jog and the two along the holes' middles are off. A 3 mm step in the plate at the jog is an
  edge of the part: its line stays.
2 Half, line (0, 33) (0, 0) (50, 0), seen from +X: the half towards -Y is not cut. Pins at (-8, 12): 8
  behind; (-30, 20): 30 behind; (10, -16.5): in front of the line, on the uncut half; (-30, -23.5):
  30 behind. Distance 10: the first and the third.
3 Aligned, line (-48, -10) (-20, -10) (20, 10), seen from -Y: laid flat, the runs are 20 and 44.72
  wide, so the fold stands 12.36 left of the middle. Pins 8 mm behind each run, 10 mm on and 10 mm
  before the middle of it, and 25 and 20 mm behind: Distance 10 keeps the first two.
4 The design changes: the pin 30 mm behind the first run moves to 8 mm behind it: it shows. The
  section turned by 90 degrees keeps its depth. The DXF leaves out what is off. Saved and opened
  again: the same.
5 Refused with a reason, before anything is made: Distance 0.
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import drawing, drawing_depth

_count = [0]
V = App.Vector
OFFSET = [(-20, -33), (-20, 0), (20, 0), (20, 33)]
HALF = [(0, 33), (0, 0), (50, 0)]
ALIGNED = [(-48, -10), (-20, -10), (20, 10)]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "bent depth check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _shape(pins, step=0.0):
    shape = Part.makeBox(80, 50, 10, V(-40, -25, 0))
    if step:
        shape = shape.cut(Part.makeBox(80, 25, step, V(-40, 0, 10 - step)))
    for x, y in ((-20, -10), (20, 10)):
        shape = shape.cut(Part.makeCylinder(5, 30, V(x, y, -5)))
    for x, y in pins:
        shape = shape.fuse(Part.makeCylinder(1, 6, V(x, y, 9)))
    return shape


def _design(name, pins, step=0.0):
    doc = App.newDocument(name)
    plate = doc.addObject("Part::Feature", "Plate")
    plate.Shape = _shape(pins, step)
    page = drawing.create_drawing(doc, [plate], label="Sections")
    view = drawing.add_base_view(page, [plate], 150.0, 150.0, orientation="Top", scale=1.0)
    doc.recompute()
    return doc, plate, page, view


def _section(view, points, side, place, depth=None):
    points = [(float(a), float(b)) for a, b in points]
    section = drawing.add_section(
        view, points[0], points[-1], side, place, points=points, depth=depth
    )
    view.Document.recompute()
    drawing.refresh(drawing.page_of(view))
    return section


def _along(section, height):
    """Where the shown lines stand that run up the pins (their middle `height` above the
    middle of the plate's underside), along the cut line: rounded to 0.01."""
    off = {item[0] for item in drawing_depth.stored(section)}
    upright = abs(section.XDirection.z) > 0.5  # (the plate's thickness runs across the sheet)
    found = set()
    for i, edge in drawing_depth.section_lines(section):
        box = edge.BoundBox
        long, wide = (box.XLength, box.YLength) if upright else (box.YLength, box.XLength)
        if i in off or wide > 0.01 or long < 0.5:
            continue
        found.add(round(box.Center.y if upright else box.Center.x, 2))
    return found


def _pin(shown, middle):
    return all(any(abs(abs(s) - abs(middle + e)) < 0.03 for s in shown) for e in (-1.0, 1.0))


def _has(shown, at):
    return any(abs(abs(s) - abs(at)) < 0.03 for s in shown)


def _pins(section, middles):
    shown = _along(section, 0)
    return [_pin(shown, m) for m in middles]


def _pin_sides(path, middle, at):
    """How many of the 5 mm long level lines at `at` from the view's middle a DXF has."""
    with open(path) as handle:
        words = [line.strip() for line in handle]
    found = 0
    for k in range(0, len(words) - 1, 2):
        if (words[k], words[k + 1]) != ("0", "LINE"):
            continue
        data = {}
        for j in range(k + 2, len(words) - 1, 2):
            if words[j] == "0":
                break
            data[words[j]] = words[j + 1]
        x0, y0, x1, y1 = (float(data[c]) for c in ("10", "20", "11", "21"))
        if abs(y0 - y1) < 0.01 and abs(abs(x0 - x1) - 5.0) < 0.05:
            found += any(abs(y0 - middle - a) < 0.05 for a in at)
    return found


def offset():
    pins = [(-12, -18), (28, 21), (10, -8)]
    doc, plate, page, view = _design("BentOffset", pins)
    section = _section(view, OFFSET, (110.0, 0.0), (260.0, 150.0))
    middles = (-18, 21, -8)
    _print(section.TypeId == drawing.COMPLEX, "a complex section", section.TypeId)
    _print(_pins(section, middles) == [True] * 3, "offset, Full: every pin", _along(section, 0))
    shown = _along(section, 0)
    _print(not _has(shown, 0.0), "no line at the jog", shown)
    _print(not _has(shown, 10.0), "no line along the holes' middles", shown)
    _print(_has(shown, 5.0) and _has(shown, 15.0), "the holes' sides stay", shown)
    drawing.set_section_depth(section, "Distance", 10.0)
    _print(
        _pins(section, middles) == [True, True, False],
        "Distance 10: measured from each run",
        _along(section, 0),
    )
    drawing.set_section_depth(section, "Slice")
    shown = _along(section, 0)
    _print(_pins(section, middles) == [False] * 3, "Slice: no pin", shown)
    _print(_has(shown, 5.0) and _has(shown, 15.0), "Slice: the cut faces stay", shown)
    drawing.set_section_depth(section, "Distance", 40.0)
    _print(_pins(section, middles) == [True] * 3, "Distance 40: every pin", _along(section, 0))
    try:
        drawing.set_section_depth(section, "Distance", 0.0)
        _print(False, "Distance 0 is refused")
    except drawing.DrawingError as exc:
        _print("more than 0" in str(exc), "Distance 0 is refused with a reason", exc)

    # 4: it follows the design, a turn, the DXF, a save
    drawing.set_section_depth(section, "Distance", 10.0)
    plate.Shape = _shape([(-12, -18), (28, 21), (-12, -8)])
    doc.recompute()
    drawing.refresh(page)
    _print(_pins(section, middles) == [True] * 3, "a pin moved nearer shows", _along(section, 0))
    plate.Shape = _shape(pins)
    doc.recompute()
    drawing.refresh(page)
    _print(_pins(section, middles) == [True, True, False], "moved back: off", _along(section, 0))
    section.Rotation = 90.0
    doc.recompute()
    drawing.refresh(page)
    _print(
        _pins(section, middles) == [True, True, False],
        "a turned section keeps its depth",
        _along(section, 0),
    )
    section.Rotation = 0.0
    doc.recompute()
    drawing.refresh(page)
    folder = tempfile.mkdtemp()
    counts = []
    for mode in ("Full", "Distance"):
        drawing.set_section_depth(section, mode, 10.0)
        path = os.path.join(folder, mode + ".dxf")
        drawing.export_dxf(page, path)
        counts.append(_pin_sides(path, drawing.view_position(section)[1], (-7.0, -9.0)))
    _print(counts == [2, 0], "the DXF leaves the deep pin out", counts)
    path = os.path.join(folder, "bent.FCStd")
    name = section.Name
    before = drawing_depth.stored(section)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    section = doc.getObject(name)
    page = drawing.page_of(section)
    doc.recompute()
    drawing.refresh(page)
    _print(drawing.section_depth(section) == ("Distance", 10.0), "opened again: its depth")
    _print(drawing_depth.stored(section) == before and before, "opened again: the same lines")
    App.closeDocument(doc.Name)

    doc, _plate, _page, view = _design("BentStep", [], step=3.0)
    section = _section(view, OFFSET, (110.0, 0.0), (260.0, 150.0))
    lengths = []
    off = {item[0] for item in drawing_depth.stored(section)}
    for i, edge in drawing_depth.section_lines(section):
        box = edge.BoundBox
        if i not in off and box.YLength < 0.01 and abs(box.Center.y) < 0.01:
            lengths.append(round(box.XLength, 2))
    _print(3.0 in lengths, "a step of the part at the jog keeps its line", lengths)
    App.closeDocument(doc.Name)


def half():
    pins = [(-8, 12), (-30, 20), (10, -16.5), (-30, -23.5)]
    doc, _plate, _page, view = _design("BentHalf", pins)
    section = _section(view, HALF, (-90.0, 0.0), (60.0, 150.0))
    middles = [y for _x, y in pins]
    _print(_pins(section, middles) == [True] * 4, "half, Full: every pin", _along(section, 0))
    drawing.set_section_depth(section, "Distance", 10.0)
    _print(
        _pins(section, middles) == [True, False, True, False],
        "half, Distance 10: what lies deeper is off, what stands in front stays",
        _along(section, 0),
    )
    App.closeDocument(doc.Name)


def aligned():
    root = math.sqrt(5.0)
    t, b = (2 / root, 1 / root), (-1 / root, 2 / root)

    def second(along, behind):
        return (t[0] * along + b[0] * behind, t[1] * along + b[1] * behind)

    pins = [(-30, -2), second(10, 8), (-34, 15), second(-5, 20)]
    doc, _plate, page, view = _design("BentAligned", pins)
    section = _section(view, ALIGNED, (0.0, 80.0), (150.0, 230.0))
    fold = -(20 + 20 * root) / 2.0 + 20.0  # -12.36
    middles = [fold - 10, fold + 10 * root + 10, fold - 14, fold + 10 * root - 5]
    _print(section.ProjectionStrategy == "Aligned", "an aligned section")
    _print(
        len(drawing_depth.section_lines(section)) > 10,
        "TechDraw draws it without a window",
        len(drawing_depth.section_lines(section)),
    )
    _print(_pins(section, middles) == [True] * 4, "aligned, Full: every pin", _along(section, 0))
    shown = _along(section, 0)
    _print(not _has(shown, fold), "no line at the fold in the hole's middle", shown)
    drawing.set_section_depth(section, "Distance", 10.0)
    _print(
        _pins(section, middles) == [True, True, False, False],
        "aligned, Distance 10: measured from each run",
        _along(section, 0),
    )
    drawing.set_section_depth(section, "Slice")
    _print(_pins(section, middles) == [False] * 4, "aligned, Slice: no pin", _along(section, 0))
    other = _section(
        view,
        [(-20, -33), (-20, -10), (20, 10)],
        (110.0, 0.0),
        (260.0, 150.0),
        depth=("Slice", 0.0),
    )
    lines = drawing_depth.section_lines(other)
    off = drawing_depth.stored(other)
    _print(0 < len(off) < len(lines), "aligned up the sheet, Slice", (len(off), len(lines)))
    before = len(drawing.all_views(page))
    try:
        points = [(float(a), float(b)) for a, b in OFFSET]
        drawing.add_section(
            view, points[0], points[-1], (110.0, 0.0), (300.0, 150.0), points=points,
            depth=("Distance", 0.0),
        )  # fmt: skip
        _print(False, "a new section 0 mm deep is refused")
    except drawing.DrawingError:
        _print(len(drawing.all_views(page)) == before, "a new section 0 mm deep: nothing made")
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)


def main():
    for part in (offset, half, aligned):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, part.__name__, exc)
    drawing.wait_for_detail_cuts()
    print("bent depth check done %d" % _count[0], flush=True)
