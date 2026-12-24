# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/route_bundle.py: a differential pair and a bundle against worked-out numbers and the DRC."""

import math

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import connect, drc, geom, route, route_bundle
from fission180.ecad.geom import Shape
from fission180.ecad.units import MM

from .test_ecad_route import board as bare


def board(*pads):
    d = bare(*pads)
    ops.set_outline(d, ops.rectangle(-10 * MM, -10 * MM, 40 * MM, 30 * MM))
    return d


def pairs(*more):
    """CLK_P and CLK_N at x = 0 and, 20 to the right, again: 2 mm apart."""
    d = board((0, -1, "CLK_P"), (0, 1, "CLK_N"), (20, -1, "CLK_P"), (20, 1, "CLK_N"), *more)
    ops.set_class(d, "Default", pair_width=200_000, pair_gap=250_000)
    return d


def wrong(design):
    return [one.text for one in drc.check(design) if one.severity == "error"]


def test_a_pair_runs_side_by_side():
    d = pairs()
    pair = route_bundle.pair(d, 0, -1 * MM)
    assert (pair.nets, pair.width, pair.gap) == (["CLK_P", "CLK_N"], 200_000, 250_000)
    made = pair.move(20 * MM, -1 * MM)
    assert made.legal and made.reached
    long = [t for t in made.tracks if abs(t.x2 - t.x1) > 10 * MM]
    assert sorted(t.y1 for t in long) == pytest.approx([-225_000, 225_000], abs=3)  # half of 0.2 + 0.25
    assert pair.skew < 10
    # from 1 mm aside to 0.225 at 45 degrees, twice: 20 + 2 * 0.775 * (sqrt(2) - 1)
    assert pair.lengths()["CLK_P"] == pytest.approx(20 * MM + 2 * 775_000 * (math.sqrt(2) - 1), abs=20)
    assert pair.fix()
    pair.commit(d)
    assert connect.Connections(d.board).open_count == 0 and wrong(d) == []


def test_a_pair_goes_round_together():
    d = pairs((10, 0, "X"))
    pair = route_bundle.pair(d, 0, 1 * MM)  # from the other one
    made = pair.move(20 * MM, 1 * MM)
    assert made.reached
    pair.fix()
    pair.commit(d)
    assert connect.Connections(d.board).open_count == 0 and wrong(d) == []
    lines = [Shape(line, 100_000) for line in made.lines]
    assert geom.distance(*lines) == pytest.approx(250_000, abs=6)
    assert all(route_bundle.beside(made.middle, by) is not None for by in (-225_000, 225_000))


def test_corners_that_are_clicked():
    d = pairs()
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(8 * MM, 0)
    assert not pair.fix()
    pair.move(12 * MM, 4 * MM)
    assert not pair.fix()
    assert len(pair.kept().lines) == 2
    count = len(pair.fixed)
    assert pair.back() and len(pair.fixed) == count - 1
    pair.move(20 * MM, 1 * MM)
    assert pair.fix()
    pair.commit(d)
    assert connect.Connections(d.board).open_count == 0 and wrong(d) == []


def test_pads_that_are_swapped():
    """N above P at the end: from the front the traces would cross, so they come from behind."""
    d = board((0, -1, "CLK_P"), (0, 1, "CLK_N"), (20, -1, "CLK_N"), (20, 1, "CLK_P"))
    pair = route_bundle.pair(d, 0, -1 * MM)
    made = pair.move(20 * MM, 1 * MM)
    if made.reached:
        assert made.middle[-2][0] > 20 * MM
        pair.fix()
        pair.commit(d)
        assert connect.Connections(d.board).open_count == 0 and wrong(d) == []
    else:
        assert "other order" in made.why


def test_what_is_no_pair():
    d = board((0, 0, "GND"), (0, 3, "A_P"))
    with pytest.raises(route.RouteError, match="not one of a pair"):
        route_bundle.pair(d, 0, 0)
    with pytest.raises(route.RouteError, match="no pad of A_N"):
        route_bundle.pair(d, 0, 3 * MM)
    with pytest.raises(route.RouteError, match="Start on a pad"):
        route_bundle.pair(d, 9 * MM, 9 * MM)


@pytest.mark.parametrize("pitch", [1.3, 2.0, 2.54])
def test_four_signals_as_a_bundle(pitch):
    pads = [(0, n * pitch, "D%d" % n) for n in range(4)] + [(25, 10 + n * pitch, "D%d" % n) for n in range(4)] + [(12, 5, "X")]
    d = board(*pads)
    those = [(fp, fp.pads[0]) for fp in d.board.footprints[:4]]
    bundle = route_bundle.Bundle(d, those, "F.Cu")
    made = bundle.move(25 * MM, int((10 + pitch) * MM))
    assert made.reached, made.why
    assert bundle.fix()
    assert len(set(t.net for t in made.tracks)) == 4
    bundle.commit(d)
    assert connect.Connections(d.board).open_count == 0 and wrong(d) == []
