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


def swapped(*more):
    """The pads at the end are the other way round, and what is behind them keeps the traces from coming from there."""
    behind = [(22, 0, "X"), (22, 2, "X"), (22, -2, "X"), (20, -2.7, "X"), (20, 2.7, "X")]
    return board((0, -1, "CLK_P"), (0, 1, "CLK_N"), (20, -1, "CLK_N"), (20, 1, "CLK_P"), *behind, *more)


def open_of(d, *nets):
    wires = connect.Connections(d.board)
    return sum(len(wires.airwires(net)) for net in nets)


def broken(d):
    return [one.text for one in drc.check(d) if one.severity == "error" and one.rule != "unconnected_items"]


def test_a_pair_changes_the_layer():
    d = pairs()
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(7 * MM, 0)
    pair.fix()
    pair.move(10 * MM, 0)
    assert pair.change_layer() == "B.Cu"
    one, two = pair.done[0].vias
    assert (one.net, two.net) == ("CLK_P", "CLK_N") and one.x == two.x == 10 * MM
    assert math.dist((one.x, one.y), (two.x, two.y)) == pytest.approx(one.size + 250_000, abs=6)  # the pair's gap between them
    pair.move(16 * MM, 0)
    pair.fix()
    pair.move(18 * MM, 0)
    assert pair.change_layer("F.Cu") == "F.Cu"
    assert pair.move(20 * MM, 1 * MM).reached or pair.back()


def test_a_pair_goes_below_and_comes_back():
    d = pairs()
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(6 * MM, 0)
    pair.change_layer()
    pair.move(13 * MM, 0)
    assert pair.proposal.legal
    pair.change_layer()
    assert pair.move(20 * MM, 1 * MM).reached
    long = pair.lengths()["CLK_P"]
    assert long > 20 * MM and pair.skew < 10
    pair.fix()
    assert len(pair.commit(d)) == len(d.board.tracks) + 4
    assert {one.layer for one in d.board.tracks} == {"F.Cu", "B.Cu"} and len(d.board.vias) == 4
    assert open_of(d, "CLK_P", "CLK_N") == 0 and broken(d) == []


def test_back_over_the_vias():
    d = pairs()
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(6 * MM, 0)
    pair.fix()
    fixed = list(pair.fixed)
    pair.move(9 * MM, 0)
    pair.change_layer()
    assert pair.layer == "B.Cu" and pair.pieces()
    assert pair.back() and pair.layer == "F.Cu" and pair.fixed == fixed and not pair.pieces() and not pair.laid
    while pair.back():
        pass
    assert not pair.commit(d) and not d.board.tracks


def test_vias_keep_away_from_what_is_there():
    d = pairs((10, 0.4, "X"))
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(5 * MM, 0)
    pair.fix()
    pair.change_layer(at=(10 * MM, 0))
    pair.fix()
    pair.commit(d)
    assert len(d.board.vias) == 2 and broken(d) == []


def test_a_pair_crosses_over_its_vias():
    d = swapped()
    pair = route_bundle.pair(d, 0, -1 * MM)
    pair.move(10 * MM, 0)
    pair.change_layer(cross=True)
    one, two = pair.done[0].vias
    assert one.y == two.y  # one behind the other
    made = pair.done[0].made
    assert pair._leads[0].order != made.start.order
    pair.move(15 * MM, 0)
    assert pair.proposal.legal
    pair.commit(d)
    assert broken(d) == []


def test_pads_the_other_way_round_get_a_crossing():
    d = swapped()
    pair = route_bundle.pair(d, 0, -1 * MM)
    assert pair.cross_over(20 * MM, 1 * MM).reached and len(pair.done) == 2
    pair.fix()
    pair.commit(d)
    assert len(d.board.vias) == 4 and open_of(d, "CLK_P", "CLK_N") == 0 and broken(d) == []


def test_no_room_for_a_crossing_is_said():
    d = swapped()
    ops.add_keepout(d, [(-9 * MM, -9 * MM), (30 * MM, -9 * MM), (30 * MM, 9 * MM), (-9 * MM, 9 * MM)], ["B.Cu"])
    pair = route_bundle.pair(d, 0, -1 * MM)
    with pytest.raises(route.RouteError, match="no room for vias to cross"):
        pair.cross_over(20 * MM, 1 * MM)
    assert pair.layer == "F.Cu" and not pair.done and not pair.laid


def test_only_two_can_cross():
    d = board((0, 0, "A"), (0, 2, "B"), (0, 4, "C"))
    bundle = route_bundle.Bundle(d, [(fp, fp.pads[0]) for fp in d.board.footprints], "F.Cu")
    bundle.move(10 * MM, 2 * MM)
    with pytest.raises(route.RouteError, match="Only the two"):
        bundle.change_layer(cross=True)
    bundle.change_layer()
    bundle.fix()
    bundle.commit(d)
    assert len(d.board.vias) == 3 and broken(d) == []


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
