# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/dimension.py: dimensions on the board, with KiCad's numbers for where the text stands."""

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import dimension, items, model
from fission180.ecad.kicad import pcb, sexpr
from fission180.ecad.units import MM

A, B = (10 * MM, 10 * MM), (40 * MM, 30 * MM)


def said(one):
    drawn = dimension.prims(one)
    text, _style, x, y, angle = drawn.texts[0]
    return text, round(x / MM, 3), round(y / MM, 3), angle


def test_the_three_ways():
    assert said(dimension.make(A, B, (0, 5 * MM), "horizontal")) == ("30.00 mm", 25, 5 - 1.15, 0)
    assert said(dimension.make(A, B, (45 * MM, 0), "vertical")) == ("20.00 mm", 45 - 1.15, 20, 90)
    assert said(dimension.make(A, (10 * MM + 3 * MM, 14 * MM), A))[0] == "5.00 mm"
    assert said(dimension.make((0, 0), (10 * MM, 0), (3 * MM, -2 * MM))) == ("10.00 mm", 5, -3.15, 0)
    # (as a file of KiCad's has it: 223.52, 25.4 to 25.4, 25.4, height 7.62: "7.8000 in" at 124.46, 16.63)
    one = dimension.make((223_520_000, 25_400_000), (25_400_000, 25_400_000), (0, 17_780_000), unit="in")
    assert said(one) == ("7.8000 in", 124.46, 16.63, 0)
    assert sexpr.value(sexpr.parse(one.extra[0]), "height") == "7.62"


def test_what_cannot_be_measured():
    for a, b, way in ((A, A, "parallel"), (A, (A[0], 0), "horizontal"), (A, (0, A[1]), "vertical")):
        with pytest.raises(dimension.DimensionError):
            dimension.make(a, b, B, way)


@pytest.mark.parametrize("way", dimension.WAYS)
@pytest.mark.parametrize("side", [(5 * MM, 2 * MM), (60 * MM, 50 * MM)])
def test_moved_turned_and_flipped(way, side):
    d = model.new_design("T")
    uid = ops.add_dimension(d, A, B, side, way)[0]
    one = d.board.graphics[0]
    first, box = said(one), dimension.box(one)
    ops.move(d, [uid], 7 * MM, -3 * MM)
    assert dimension.box(one) == (box[0] + 7 * MM, box[1] - 3 * MM, box[2] + 7 * MM, box[3] - 3 * MM)
    ops.move(d, [uid], -7 * MM, 3 * MM)
    ends = dimension.prims(one).lines
    for quarter in range(4):
        ops.turn(d, [uid], 90, about=(0, 0))
        assert said(one)[0] == first[0] and said(one)[3] in (0, 90, first[3], -56.31, 33.69, -33.69, 56.31)
        if quarter == 0:  # the first line begins at the first place, turned: (x, y) -> (y, -x)
            (x, y) = ends[0][1][1]
            assert dimension.prims(one).lines[0][1][1] == pytest.approx((y, -x), abs=2)
    assert said(one) == first and dimension.box(one) == pytest.approx(box, abs=2)
    ops.flip(d, [uid], about=(0, 0))
    assert said(one)[0] == first[0] and one.layer == "Dwgs.User"
    assert dimension.prims(one).lines[0][1][1] == pytest.approx((-ends[0][1][1][0], ends[0][1][1][1]), abs=2)


def test_only_quarter_turns_for_a_horizontal_one():
    d = model.new_design("T")
    uid = ops.add_dimension(d, A, B, (0, 0), "horizontal")[0]
    with pytest.raises(ValueError, match="90 degrees"):
        ops.turn(d, [uid], 45)


def test_it_is_on_the_silkscreen_of_the_back_after_a_flip():
    d = model.new_design("T")
    uid = ops.add_dimension(d, A, B, (0, 0), layer="F.SilkS")[0]
    ops.flip(d, [uid])
    one = d.board.graphics[0]
    assert one.layer == "B.SilkS" and dimension.prims(one).texts[0][1].mirror


def test_through_a_file_and_the_copper_is_refused():
    d = model.new_design("T")
    ops.add_dimension(d, A, B, (0, 0), "vertical")
    text = sexpr.one_line(pcb.write(d.board)) if not isinstance(pcb.write(d.board), str) else pcb.write(d.board)
    assert text.count("(dimension") == 1 and '"20.00 mm"' in text
    with pytest.raises(ValueError):
        ops.add_dimension(d, A, B, (0, 0), layer="F.Cu")
    assert not [one for one in items.Items(d.board).on("F.Cu")]


def test_a_table_of_kicads_is_moved_and_copied_but_not_turned():
    d = model.new_design("T")
    cells = '(table_cell "A" (start 0 0) (end 9 4) (uuid "00000000-0000-4000-8000-000000000001") (effects (font (size 1 1))))'
    table = '(table (column_count 1) (layer "F.SilkS") (border (external yes) (header no) (stroke (width 0.2) (type solid))) (cells %s))'
    d.board.graphics.append(model.Graphic("other", layer="F.SilkS", text="table", uid="t", extra=[table % cells]))
    one = d.board.graphics[0]
    assert dimension.box(one) == (-MM // 10, -MM // 10, 9 * MM + MM // 10, 4 * MM + MM // 10)
    ops.move(d, ["t"], 5 * MM, MM)
    assert dimension.box(one)[:2] == (5 * MM - MM // 10, MM - MM // 10)
    with pytest.raises(ValueError, match="not turned"):
        dimension.put(one, (0, -1, 1, 0, 0, 0), 90)
    (uid,) = ops.paste(d, ops.copies(d, ["t"]), 0, 10 * MM)
    copy = next(each for each in d.board.graphics if each.uid == uid)
    assert dimension.box(copy)[1] == 11 * MM - MM // 10 and "000000000001" not in copy.extra[0] and "000000000001" in one.extra[0]
