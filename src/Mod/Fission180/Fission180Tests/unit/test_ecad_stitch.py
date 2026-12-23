# SPDX-License-Identifier: LGPL-2.1-or-later
"""Stitching vias (ecad/stitch.py): numbers worked out by hand."""

import pytest

from fission180.ecad import board_ops, drc, model, stitch

MM = 1_000_000


def board(second=True):
    """20 x 10 mm, GND poured on both sides by hand (a rectangle 1 mm inside the edge), a trace of another net across."""
    design = model.new_design("Stitch")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 20 * MM, 10 * MM))
    square = [(MM, MM), (19 * MM, MM), (19 * MM, 9 * MM), (MM, 9 * MM)]
    for layer in ["F.Cu", "B.Cu"][: 2 if second else 1]:
        uid = board_ops.add_zone(design, square, [layer], "GND")[0]
        zone = board_ops.named(design, [uid])[0][1]
        zone.filled, zone.fresh = {layer: [[square]]}, True
    return design


def test_a_grid_of_vias():
    design = board()
    # vias 0.6 mm: middles 1.3 ... 18.7 and 1.3 ... 8.7; multiples of 5 mm there: x 5, 10, 15 and y 5
    assert stitch.spots(design, "GND", 5 * MM, 600_000, 300_000) == [(5 * MM, 5 * MM), (10 * MM, 5 * MM), (15 * MM, 5 * MM)]
    made = stitch.stitch(design, "GND", 5 * MM, 600_000, 300_000)
    assert [(one.x, one.net, one.uid) for one in design.board.vias] == [(5 * MM, "GND", made[0]), (10 * MM, "GND", made[1]), (15 * MM, "GND", made[2])]
    assert not any(zone.fresh for zone in design.board.zones)
    with pytest.raises(board_ops.BoardError, match="no free place"):  # they are there already
        stitch.stitch(design, "GND", 5 * MM, 600_000, 300_000)


def test_it_keeps_away_from_others():
    design = board()
    board_ops.add_track(design, [(10 * MM, 2 * MM), (10 * MM, 8 * MM)], "F.Cu", 250_000, "VCC")
    assert [x for x, _y in stitch.spots(design, "GND", 5 * MM, 600_000, 300_000)] == [5 * MM, 15 * MM]
    stitch.stitch(design, "GND", 2 * MM, 600_000, 300_000)
    assert not [one for one in drc.check(design) if one.rule in ("shorting_items", "clearance", "hole_clearance", "hole_to_hole") and
                not any(zone.uid in one.items for zone in design.board.zones)]


def test_it_says_why_not():
    with pytest.raises(board_ops.BoardError, match="one layer only"):
        stitch.spots(board(second=False), "GND")
    with pytest.raises(board_ops.BoardError, match="touch each other"):
        stitch.spots(board(), "GND", 500_000, 600_000, 300_000)
    with pytest.raises(board_ops.BoardError, match="more than"):
        stitch.spots(board(), "GND", 80_000, 70_000, 50_000)
