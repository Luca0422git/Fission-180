# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/shove.py: traces and vias that move aside, against worked-out numbers and on random boards."""

import math
import random

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import connect, model, place, route
from fission180.ecad.units import MM

from .test_ecad_route import board, gaps_kept, put


def wall():
    """B's trace runs straight up at x = 5 between its pads, in front of A's."""
    d = board((0, 0, "A"), (5, -6, "B"), (5, 6, "B"))
    ops.add_track(d, [(5 * MM, -6 * MM), (5 * MM, 6 * MM)], "F.Cu", net="B")
    return d


def at_right(design, net):
    return max(max(t.x1, t.x2) for t in design.board.tracks if t.net == net)


def joined(design):
    """{net: which of its pads hang together}, whatever the pieces are."""
    wires = connect.Connections(design.board)
    return {net: [group for group in ({id(wires.pieces[key].thing) for key in keys if wires.pieces[key].kind == "pad"} for keys in wires.groups(net))
                  if group] for net in wires.nets()}


def still_joined(before, after):
    """Every two pads that hung together still do."""
    return all(any(group <= new for new in after.get(net, ())) for net, groups in before.items() for group in groups)


def test_a_trace_moves_just_far_enough():
    # A's end at 4.9; half of it 0.125, the gap 0.2, half of B 0.125: B's middle is at 5.35, and only there
    d = wall()
    r = route.Router(d, mode="push")
    r.start(0, 0)
    assert r.move(int(4.5 * MM), 0).moves == {}  # 5 - 0.125 - 0.2 - 0.125 = 4.55: not near enough
    made = r.move(int(4.9 * MM), 0)
    assert made.points == [(0, 0), (4_900_000, 0)] and made.legal
    assert max(max(t.x1, t.x2) for t in made.moves.values()) == pytest.approx(5_350_000, abs=5)
    assert r.move(int(4.5 * MM), 0).moves == {}  # it springs back
    r.move(int(4.9 * MM), 0)
    r.commit(d, last=True)
    assert at_right(d, "B") == pytest.approx(5_350_000, abs=5)
    assert gaps_kept(d) == [] and connect.Connections(d.board).open_count == 0
    far = [t for t in d.board.tracks if t.net == "B" and t.x1 == t.x2 == 5 * MM]
    assert sum(ops.track_length(t) for t in far) > 9 * MM  # (the rest of it stays where it was)


def test_one_pushes_the_next():
    d = wall()
    for n in (1, 2):  # 0.45 apart: as near as they may be
        x = round((5 + 0.45 * n) * MM)
        ops.add_track(d, [(x, -4 * MM), (x, 4 * MM)], "F.Cu", net="C%d" % n)
    assert gaps_kept(d) == []
    before = joined(d)
    r = route.Router(d, mode="push")
    r.start(0, 0)
    r.move(int(5.5 * MM), 0)
    r.commit(d, last=True)
    assert at_right(d, "B") == pytest.approx(5.95 * MM, abs=5)
    assert at_right(d, "C1") == pytest.approx(6.4 * MM, abs=10) and at_right(d, "C2") == pytest.approx(6.85 * MM, abs=15)
    assert gaps_kept(d) == [] and still_joined(before, joined(d))


def test_a_via_goes_aside_with_its_traces():
    d = board((0, 0, "A"), (5, -6, "B"))
    ops.add_track(d, [(5 * MM, -6 * MM), (5 * MM, 0)], "F.Cu", net="B")
    ops.add_via(d, 5 * MM, 0, net="B")
    ops.add_track(d, [(5 * MM, 0), (9 * MM, 0)], "B.Cu", net="B")
    r = route.Router(d, mode="push")
    r.start(0, 0)
    r.move(int(4.8 * MM), 0)
    r.commit(d, last=True)
    via = d.board.vias[0]
    assert (via.x, via.y) != (5 * MM, 0)
    for layer in ("F.Cu", "B.Cu"):
        assert any((via.x, via.y) in ((t.x1, t.y1), (t.x2, t.y2)) for t in d.board.tracks if t.layer == layer and t.net == "B")
    assert len(connect.Connections(d.board).groups("B")) == 1
    assert gaps_kept(d) == []


def test_a_via_in_the_middle_of_a_trace():
    """B runs through the via, and a second trace ends inside its ring but not in the middle."""
    d = wall()
    ops.add_via(d, 5 * MM, 0, net="B")
    ops.add_track(d, [(5 * MM + 100_000, 0), (9 * MM, 0)], "B.Cu", net="B")
    r = route.Router(d, mode="push")
    r.start(0, 0)
    assert r.move(int(4.8 * MM), 0).points[-1] == (4_800_000, 0)
    r.commit(d, last=True)
    via = d.board.vias[0]
    there = [t for t in d.board.tracks if t.net == "B" and (via.x, via.y) in ((t.x1, t.y1), (t.x2, t.y2))]
    assert sorted(t.layer for t in there) == ["B.Cu", "F.Cu", "F.Cu"]
    assert len(connect.Connections(d.board).groups("B")) == 1 and gaps_kept(d) == []


@pytest.mark.parametrize("what", ["locked", "pad", "arc"])
def test_what_does_not_move_is_gone_round(what):
    d = wall()
    if what == "locked":
        d.board.tracks[0].locked = True
    elif what == "pad":
        d = board((0, 0, "A"), (5, 0, "B"))
    else:
        d.board.tracks = []
        d.board.tracks.append(model.Track(5 * MM, -6 * MM, 5 * MM, 6 * MM, 250_000, "F.Cu", "B", [int(4.9 * MM), 0]))
    was = [t.to_dict() for t in d.board.tracks]
    r = route.Router(d, mode="push")
    r.start(0, 0)
    made = r.move(8 * MM, 0)
    assert made.moves == {}
    r.commit(d, last=True)
    assert [t.to_dict() for t in d.board.tracks][: len(was)] == was
    assert gaps_kept(d) == []


def test_back_and_undoing_a_click():
    d = wall()
    r = route.Router(d, mode="push")
    r.start(0, 0)
    r.move(int(4.9 * MM), 0)
    r.fix()
    assert r.moved
    r.move(int(4.9 * MM), 2 * MM)
    r.fix()
    r.back()
    r.back()
    assert r.moved == {}
    r.move(3 * MM, 0)
    r.commit(d, last=True)
    assert at_right(d, "B") == 5 * MM


def test_a_via_of_the_new_trace_pushes_too():
    d = wall()
    before = joined(d)
    r = route.Router(d, mode="push")
    r.start(0, 0)
    r.move(int(4.5 * MM), 0)
    r.change_layer("B.Cu")
    r.move(9 * MM, 0)
    r.commit(d, last=True)
    # the via's middle at 4.5: half of it 0.3, the gap, half of B: 5.125
    assert (d.board.vias[0].x, d.board.vias[0].y) == (4_500_000, 0)
    assert at_right(d, "B") == pytest.approx(5_125_000, abs=5)
    assert gaps_kept(d) == [] and still_joined(before, joined(d))


@pytest.mark.parametrize("seed", range(2))
def test_random_boards_keep_rules_and_connections(seed):
    """A crowded board, routed walking round; then traces of other nets are pushed through it. Nothing comes too near,
    and all that hung together still does."""
    rnd = random.Random(seed)
    d = model.new_design("T")
    size = 26
    ops.set_outline(d, ops.rectangle(0, 0, size * MM, size * MM))
    taken = []
    for n in range(15):
        spot = next((p for p in ((rnd.uniform(3, size - 3), rnd.uniform(3, size - 3)) for _try in range(200))
                     if all(math.dist(p, q) > 4.4 for q in taken)), None)
        if spot is None:
            continue
        taken.append(spot)
        kind = rnd.choice(["smd", "thru"])
        put(d, [(-1.0, 0), (1.0, 0)], *spot, ["N%d" % rnd.randrange(8), "N%d" % rnd.randrange(8)], angle=rnd.choice([0, 90, 45, 30]),
            ref="R%d" % n, kind=kind, shape=rnd.choice(["rect", "circle"]), w=0.8, h=0.8, drill=0.4 if kind == "thru" else 0)
    nets = {}
    for fp in d.board.footprints:
        for pad in fp.pads:
            nets.setdefault(pad.net, []).append(place.pad_position(fp, pad))
    for net, spots in sorted(nets.items()):
        for a, b in zip(spots, spots[1:]):
            r = route.Router(d)
            r.start(*a, "F.Cu")
            r.move(*b)
            if rnd.random() < 0.5:
                try:
                    r.change_layer()
                    r.move(*b)
                except route.RouteError:
                    pass
            r.commit(d, last=True)
    assert gaps_kept(d) == []
    pushed = 0
    for _n in range(16):
        net = rnd.choice(sorted(nets))
        before = joined(d)
        r = route.Router(d, mode="push", loops=False)
        r.start(*rnd.choice(nets[net]), rnd.choice(["F.Cu", "B.Cu"]))
        made = r.move(round(rnd.uniform(1, size - 1) * MM), round(rnd.uniform(1, size - 1) * MM))
        if rnd.random() < 0.4:
            r.fix()
            try:
                r.change_layer()
            except route.RouteError:
                pass
            made = r.move(round(rnd.uniform(1, size - 1) * MM), round(rnd.uniform(1, size - 1) * MM))
        pushed += bool(made.moves or r.moved)
        r.commit(d, last=True)
        assert not route.track_blocks(d, d.board.tracks)
        assert still_joined(before, joined(d))
    assert gaps_kept(d) == []
    assert pushed >= 3
