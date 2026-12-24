# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/tidy.py: corners, needless joints and fanout against worked-out numbers."""

import math

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import connect, place, route, tidy
from fission180.ecad.units import MM

from .test_ecad_route import board, gaps_kept


def corner():
    """A's trace goes right to (10, 0) and then down to (10, 8)."""
    d = board((0, 0, "A"), (10, 8, "A"))
    ops.add_track(d, [(0, 0), (10 * MM, 0), (10 * MM, 8 * MM)], "F.Cu", net="A")
    return d


def test_a_corner_is_cut():
    d = corner()
    one, new, two = tidy.miter(d, 9.9 * MM, 0.1 * MM, 2 * MM)
    by = {t.uid: (t.x1, t.y1, t.x2, t.y2) for t in d.board.tracks}
    assert by == {one: (0, 0, 8 * MM, 0), new: (8 * MM, 0, 10 * MM, 2 * MM), two: (10 * MM, 2 * MM, 10 * MM, 8 * MM)}
    assert connect.Connections(d.board).open_count == 0


def test_a_corner_is_rounded():
    # a right angle: the radius is the size, the arc's length a quarter circle
    d = corner()
    _one, new, _two = tidy.miter(d, 10 * MM, 0, 2 * MM, rounded=True)
    arc = next(t for t in d.board.tracks if t.uid == new)
    cx, cy, radius = ops.arc_circle((arc.x1, arc.y1), arc.mid, (arc.x2, arc.y2))[:3]
    assert (cx, cy, radius) == pytest.approx((8 * MM, 2 * MM, 2 * MM), abs=20)
    assert ops.track_length(arc) == pytest.approx(math.pi * MM, abs=20)
    assert connect.Connections(d.board).open_count == 0


def test_corners_that_are_not_cut():
    d = corner()
    with pytest.raises(ops.BoardError, match="only 8 mm"):
        tidy.miter(d, 10 * MM, 0, 8 * MM)
    with pytest.raises(ops.BoardError, match="no corner"):
        tidy.miter(d, 5 * MM, 0, MM)
    ops.add_via(d, 10 * MM, 0, net="A")
    with pytest.raises(ops.BoardError, match="no corner"):
        tidy.miter(d, 10 * MM, 0, MM)
    d = corner()
    ops.add_track(d, [(9 * MM, 1 * MM), (9 * MM, 5 * MM)], "F.Cu", net="B")
    before = d.to_dict()
    with pytest.raises(ops.BoardError, match="too near"):
        tidy.miter(d, 10 * MM, 0, 2 * MM)
    assert d.to_dict() == before
    ops.lock(d, [d.board.tracks[0].uid])
    with pytest.raises(ops.BoardError, match="locked"):
        tidy.miter(d, 10 * MM, 0, 0.1 * MM)


def test_straight_pieces_become_one():
    d = board((0, 0, "A"), (10, 0, "A"))
    ops.add_track(d, [(0, 0), (3 * MM, 0), (6 * MM, 0), (10 * MM, 0)], "F.Cu", net="A")
    assert tidy.optimize(d) == 2
    only, = d.board.tracks
    assert sorted((only.x1, only.x2)) == [0, 10 * MM]
    assert connect.Connections(d.board).open_count == 0
    assert tidy.optimize(d) == 0


@pytest.mark.parametrize("what", ["via", "fork", "width", "locked", "corner", "layer"])
def test_a_joint_that_has_a_reason_stays(what):
    d = board((0, 0, "A"), (10, 0, "A"))
    first, second = ops.add_track(d, [(0, 0), (5 * MM, 0), (10 * MM, 1 if what == "corner" else 0)], "F.Cu", net="A")
    if what == "via":
        ops.add_via(d, 5 * MM, 0, net="A")
    elif what == "fork":
        ops.add_track(d, [(5 * MM, 0), (5 * MM, 3 * MM)], "F.Cu", net="A")
    elif what == "width":
        ops.set_width(d, [second], 500_000)
    elif what == "locked":
        ops.lock(d, [first])
    elif what == "layer":
        d.board.tracks[1].layer = "B.Cu"
    assert tidy.optimize(d) == 0


def test_only_the_chosen_and_the_doubled():
    d = board((0, 0, "A"), (10, 0, "A"))
    pieces = ops.add_track(d, [(0, 0), (3 * MM, 0), (6 * MM, 0), (10 * MM, 0)], "F.Cu", net="A")
    assert tidy.optimize(d, pieces[:2]) == 1
    ops.add_track(d, [(10 * MM, 0), (6 * MM, 0)], "F.Cu", net="A")  # over one that is there
    assert tidy.optimize(d, [t.uid for t in d.board.tracks]) == 2
    assert len(d.board.tracks) == 1


def test_a_via_beside_each_pad():
    d = board((0, 0, "A"), (1.5, 0, "B"), (3, 0, "A"), (4.5, 0, "C"), (0, 20, "B"), (4, 20, "C"))
    ops.add_via(d, 4.5 * MM, 3 * MM, net="C")
    ops.add_track(d, [(4.5 * MM, 0), (4.5 * MM, 3 * MM)], "F.Cu", net="C")
    made = tidy.fanout(d, tidy.pads_of(d)[:4])
    assert len(made.done) == 3 and len(made.joined) == 1 and not made.left
    assert len(d.board.vias) == 4 and len(made.uids) == 6
    assert gaps_kept(d) == []
    pads = [place.pad_position(fp, pad) for fp in d.board.footprints for pad in fp.pads]
    for via in d.board.vias:  # beside the pads, not in them
        assert all(math.dist((via.x, via.y), p) > via.size / 2 for p in pads)
    again = tidy.fanout(d, tidy.pads_of(d)[:4])
    assert not again.uids and len(again.joined) == 4
    assert "had one already" in again.words()


def test_a_pad_with_no_room_is_told():
    d = board((0, 0, "A"), (20, 0, "A"))
    ops.add_keepout(d, [(-9 * MM, -9 * MM), (9 * MM, -9 * MM), (9 * MM, 9 * MM), (-9 * MM, 9 * MM)], ["F.Cu", "B.Cu"])
    made = tidy.fanout(d, tidy.pads_of(d)[:1])
    assert made.left and not made.uids and "No room for 1 pad" in made.words()
    assert not route.track_blocks(d, d.board.tracks)


def fanned(*more):
    """Pads of A at (0, 0) and (10, 0), and the via that a fanout gave the first."""
    d = board((0, 0, "A"), (10, 0, "A"), *more)
    made = tidy.fanout(d, tidy.pads_of(d)[:1])
    assert len(made.done) == 1
    return d, d.board.vias[0], d.board.tracks[0]


def test_a_via_of_a_fanout_that_nothing_uses_goes():
    d, _via, _stub = fanned()
    ops.add_track(d, [(0, 0), (0, 4 * MM), (10 * MM, 4 * MM), (10 * MM, 0)], "F.Cu", net="A")
    spare = tidy.spare_fanouts(d, ["A"])
    assert len(spare.vias) == 1 and list(spare.tracks.values()) == [None]
    assert not d.board.vias and len(d.board.tracks) == 3 and connect.Connections(d.board).open_count == 0


def test_a_via_of_a_fanout_stays_while_it_is_of_use():
    d, _via, _stub = fanned()
    assert not tidy.spare_fanouts(d, ["A"]).vias  # (the pad is open: from there it can go on)
    d, via, _stub = fanned()
    ops.add_track(d, [(0, 0), (0, 4 * MM), (10 * MM, 4 * MM), (10 * MM, 0)], "F.Cu", net="A")
    ops.add_track(d, [(via.x, via.y), (via.x, 6 * MM)], "B.Cu", net="A")
    assert not tidy.spare_fanouts(d, ["A"]).vias and d.board.vias
    d, via, stub = fanned()
    ops.add_track(d, [(0, 0), (0, 4 * MM), (10 * MM, 4 * MM), (10 * MM, 0)], "F.Cu", net="A")
    via.locked = True
    assert not tidy.spare_fanouts(d, ["A"]).vias


def test_the_trace_of_a_fanout_stays_as_far_as_it_is_used():
    d, via, stub = fanned()
    ops.add_track(d, [(via.x, via.y), (via.x, 4 * MM), (10 * MM, 4 * MM), (10 * MM, 0)], "F.Cu", net="A")
    assert len(tidy.spare_fanouts(d, ["A"]).vias) == 1
    assert not d.board.vias and len(d.board.tracks) == 4 and connect.Connections(d.board).open_count == 0
    d, via, stub = fanned()
    x, y = via.x * 3 // 4, via.y * 3 // 4
    ops.add_track(d, [(x, y), (x, 4 * MM), (10 * MM, 4 * MM), (10 * MM, 0)], "F.Cu", net="A")
    assert list(tidy.spare_fanouts(d, ["A"]).tracks.values()) == [(0, 0, x, y)]
    assert not d.board.vias and connect.Connections(d.board).open_count == 0


def test_no_via_for_a_pad_that_is_alone():
    d = board((0, 0, "A"), (10, 0, "A"), (0, 6, "NC"))
    made = tidy.fanout(d, tidy.pads_of(d))
    assert len(made.done) == 2 and len(made.alone) == 1
    assert "1 pad is joined to nothing else" in made.words()


def test_a_line_cuts_traces():
    d = board((0, 0, "A"), (20, 0, "A"), (0, 5, "B"), (20, 5, "B"))
    for y, net in ((0, "A"), (5 * MM, "B")):
        ops.add_track(d, [(0, y), (20 * MM, y)], "F.Cu", net=net)
    first = [t.uid for t in d.board.tracks]
    uids = tidy.cut(d, (8 * MM, -MM), (8 * MM, 6 * MM))
    assert len(uids) == 4 and set(first) < set(uids)
    assert [(t.uid, t.x1, t.x2, t.net) for t in d.board.tracks] == [
        (uids[0], 0, 8 * MM, "A"), (uids[1], 8 * MM, 20 * MM, "A"), (uids[2], 0, 8 * MM, "B"), (uids[3], 8 * MM, 20 * MM, "B")]
    assert connect.Connections(d.board).open_count == 0  # no gap: still joined
    with pytest.raises(ops.BoardError, match="crosses no trace"):
        tidy.cut(d, (8 * MM, -MM), (8 * MM, 6 * MM))  # there is a joint already
    tidy.cut(d, (14 * MM, 4 * MM), (14 * MM, 6 * MM), gap=2 * MM)
    assert [(t.x1, t.x2) for t in d.board.tracks if t.net == "B"] == [(0, 8 * MM), (8 * MM, 13 * MM), (15 * MM, 20 * MM)]
    assert connect.Connections(d.board).open_count == 1


def test_what_a_line_does_not_cut():
    d = board((0, 0, "A"), (20, 0, "A"))
    ops.add_track(d, [(0, 0), (20 * MM, 0)], "F.Cu", net="A")
    across = (8 * MM, -MM), (8 * MM, MM)
    for a, b, layers in ((*across, ["B.Cu"]), ((8 * MM, MM), (8 * MM, 2 * MM), None), ((0, MM), (20 * MM, MM), None)):
        with pytest.raises(ops.BoardError, match="crosses no trace"):
            tidy.cut(d, a, b, layers=layers)
    ops.lock(d, [d.board.tracks[0].uid])
    with pytest.raises(ops.BoardError, match="locked"):
        tidy.cut(d, *across)
    ops.lock(d, [d.board.tracks[0].uid], False)
    tidy.cut(d, *across, gap=50 * MM)  # wider than the trace is long
    assert not d.board.tracks


def test_an_arc_is_cut_twice():
    # half a circle of 5 mm about (5, 0) from (0, 0) over (5, 5) to (10, 0); y = 3 crosses it at x = 1 and x = 9
    d = board((0, 0, "A"), (10, 0, "A"))
    ops.add_track(d, [(0, 0), (5 * MM, 5 * MM, 10 * MM, 0)], "F.Cu", net="A")
    long = ops.track_length(d.board.tracks[0])
    tidy.cut(d, (-MM, 3 * MM), (11 * MM, 3 * MM))
    ends = [value for t in d.board.tracks for value in (t.x1, t.y1, t.x2, t.y2)]
    assert ends == pytest.approx([0, 0, 1 * MM, 3 * MM, 1 * MM, 3 * MM, 9 * MM, 3 * MM, 9 * MM, 3 * MM, 10 * MM, 0], abs=3)
    assert sum(map(ops.track_length, d.board.tracks)) == pytest.approx(long, abs=50)
    for t in d.board.tracks:
        assert ops.arc_circle((t.x1, t.y1), t.mid, (t.x2, t.y2)) == pytest.approx((5 * MM, 0, 5 * MM), abs=200)
    assert connect.Connections(d.board).open_count == 0


def test_good_news_is_a_fact():
    """What the line under the picture shows in orange is what is left, refused or found (model.Fact)."""
    from fission180.ecad import autoroute, model

    def fact(words):
        return isinstance(words, model.Fact)

    assert fact(tidy.Fanned(done=["U1.1"]).words()) and fact(tidy.Fanned(done=["U1.1"], joined=["U1.2"]).words())
    assert not fact(tidy.Fanned(done=["U1.1"], left=["U1.2"]).words()) and not fact(tidy.Fanned().words())
    one, two = model.Fact("R1 is 330 now."), model.Fact("R2 is 470 now.")
    assert model.told([one, two]) == "R1 is 330 now. R2 is 470 now." and fact(model.told([one, two]))
    assert not fact(model.told([one, "This joined net A and net B."]))
    made = autoroute.Made(asked=2)
    assert fact(made.words())
    made.left = [("A", "J1.1", "J2.1")]
    assert not fact(made.words())
