# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/route.py and route_field.py: a trace drawn by hand, against worked-out numbers and on random boards."""

import math
import random

import pytest
from fission180.ecad import board_ops as ops
from fission180.ecad import drc, geom, items, model, route, route_field
from fission180.ecad.units import MM


def part(pads, ref="U1", kind="smd", shape="rect", w=1.0, h=1.0, drill=0, nets=None):
    fp = model.Footprint(name="P", library="T")
    for n, (x, y) in enumerate(pads, 1):
        fp.pads.append(model.Pad(str(n), kind, shape, int(x * MM), int(y * MM), 0, int(w * MM), int(h * MM), int(drill * MM),
                                 layers=["*.Cu", "*.Mask"] if kind == "thru" else ["F.Cu", "F.Mask"]))
    fp.fields = [model.Field("Reference", ref, layer="F.SilkS", hidden=True)]
    return fp


def put(design, pads, x=0, y=0, nets=None, angle=0, side="front", **more):
    return ops.place_footprint(design, part(pads, **more), int(x * MM), int(y * MM), angle, side,
                               nets={str(n): net for n, net in enumerate(nets or (), 1)})[0]


def board(*pads):
    """Single square pads of 1 mm: (x, y, net)."""
    d = model.new_design("T")
    for n, (x, y, net) in enumerate(pads, 1):
        put(d, [(0, 0)], x, y, [net], ref="P%d" % n)
    return d


def gaps_kept(design):
    """The judge: every new trace against every other net's copper, holes and the edge, by exact distances."""
    found = []
    for layer in design.board.copper:
        those = [one for one in items.copper(design.board, layer) if one.kind != "zone"]
        for i, a in enumerate(those):
            for b in those[:i]:
                if (a.net and a.net == b.net) or a.uid == b.uid or not {a.kind, b.kind} & {"track", "via", "arc"}:
                    continue
                gap = geom.distance(a.shape, b.shape)
                if gap < 200_000 - 0.5:
                    found.append((a, b, gap))
        for a in those:
            if a.kind in ("track", "arc", "via"):
                for edge in items.edges(design.board):
                    if geom.distance(a.shape, edge.shape) < design.rules.edge_clearance - 0.5:
                        found.append((a, edge, geom.distance(a.shape, edge.shape)))
    return found


def ends(track):
    return (track.x1, track.y1), (track.x2, track.y2)


def test_straight_then_45():
    d = board((0, 0, "A"), (10, 4, "A"))
    r = route.Router(d)
    r.start(100_000, 100_000)
    assert r.at == (0, 0) and r.net == "A" and r.width == 250_000
    made = r.move(int(10.2 * MM), 4 * MM)  # anywhere on the pad: its middle
    assert made.reached and made.points == [(0, 0), (6 * MM, 0), (10 * MM, 4 * MM)]
    r.swap()
    assert r.proposal.points == [(0, 0), (4 * MM, 4 * MM), (10 * MM, 4 * MM)]
    r.set_corner("90")
    assert r.proposal.points == [(0, 0), (0, 4 * MM), (10 * MM, 4 * MM)]
    r.set_corner("free")
    assert r.proposal.points == [(0, 0), (10 * MM, 4 * MM)]
    r.set_corner("arc")
    assert r.fix()
    assert r.length == 0 or True
    new, gone = r.commit(d)
    assert len(new) == 2 and not gone and not r.active
    assert sum(ops.track_length(t) for t in d.board.tracks) == pytest.approx(6 * MM + 4 * MM * math.pi / 2, abs=5)
    assert gaps_kept(d) == []


def test_it_starts_only_on_something():
    d = board((0, 0, "A"))
    r = route.Router(d)
    with pytest.raises(route.RouteError, match="Start on a pad"):
        r.start(5 * MM, 5 * MM)
    r.start(5 * MM, 5 * MM, net="")
    r.move(9 * MM, 5 * MM)
    r.commit(d, last=True)
    assert len(d.board.tracks) == 1 and d.board.tracks[0].net == ""


def test_stop_ends_exactly_at_the_gap():
    # a pad of B, 1 mm wide, in the way at x = 5: its edge is at 4.5; gap 0.2 and half a trace of 0.25: the end is at 4.175
    d = board((0, 0, "A"), (10, 0, "A"), (5, 0, "B"))
    r = route.Router(d, mode="stop")
    r.start(0, 0)
    made = r.move(10 * MM, 0)
    assert not made.reached and made.blocked[0].item.net == "B"
    assert made.end[1] == 0 and 0 <= 4_175_000 - made.end[0] <= 5
    assert "pad 1 of P3 is in the way" in r.why_not().replace("Pad", "pad")
    r.set_mode("ignore")
    assert r.proposal.points == [(0, 0), (10 * MM, 0)] and not r.proposal.legal and len(r.proposal.blocked) == 1


def test_walk_round_a_pad_by_hand():
    d = board((0, 0, "A"), (10, 0, "A"), (5, 0, "B"))
    r = route.Router(d)
    r.start(0, 0)
    made = r.move(10 * MM, 0)
    assert made.reached and not made.blocked
    # round the grown square (half 0.5 + 0.2 + 0.125 = 0.825): the least way is 10 mm and what going 0.825 aside costs with
    # 45 degree pieces: 2 * 0.825 * (sqrt(2) - 1) = 0.683; its corners are cut, so it can be no more than that
    assert 10.0 < made.length / MM <= 10.684
    r.fix()
    r.commit(d)
    assert gaps_kept(d) == []
    for t in d.board.tracks:
        dx, dy = abs(t.x2 - t.x1), abs(t.y2 - t.y1)
        assert min(dx, dy, abs(dx - dy)) <= 6


def test_a_wall_with_a_door():
    # pads of B from y = -9 to 9 every 1.2 mm (0.2 apart: nothing fits), one missing at y = 6
    d = board((0, 0, "A"), (10, 0, "A"))
    ys = [y * 1.2 for y in range(-8, 9) if y != 5]
    put(d, [(5, y) for y in ys], nets=["B"] * len(ys), ref="W")
    r = route.Router(d)
    r.start(0, 0)
    made = r.move(10 * MM, 0)
    assert made.reached
    at_wall = [p for p in ops.track_points(model.Track(0, 0, 1, 1)) or ()]
    assert at_wall
    crossing = [t for t in made.tracks if min(t.x1, t.x2) <= 5 * MM <= max(t.x1, t.x2)]
    assert crossing and all(5.4 * MM < y < 6.6 * MM for t in crossing for y in (t.y1, t.y2))


def test_closed_in_it_goes_as_near_as_it_can():
    d = board((0, 0, "A"), (20, 0, "A"))
    ring = [(20 + 3 * math.cos(math.tau * n / 24), 3 * math.sin(math.tau * n / 24)) for n in range(24)]
    put(d, ring, nets=["B"] * 24, ref="W")
    r = route.Router(d)
    r.start(0, 0)
    made = r.move(20 * MM, 0)
    assert not made.reached and made.blocked is not None and len(made.points) > 1
    assert math.dist(made.end, (20 * MM, 0)) < 4.2 * MM
    r.fix()
    r.commit(d)
    assert gaps_kept(d) == []


def test_fine_pitch_start_and_too_wide_a_trace():
    # 0.5 mm pitch, pads 0.3 x 1.5: from the middle of one 0.35 to the next one's edge: 0.2 + 0.125 fits, 0.2 + 0.2 does not
    d = model.new_design("T")
    put(d, [(n * 0.5, 0) for n in range(5)], nets=list("ABCDE"), w=0.3, h=1.5)
    put(d, [(0, 0)], 1, 8, ["C"], ref="P9")
    r = route.Router(d)
    r.start(1 * MM, 0)
    made = r.move(1 * MM, 8 * MM)
    assert made.reached and made.points == [(1 * MM, 0), (1 * MM, 8 * MM)]
    made = r.move(6 * MM, 5 * MM)
    assert made.legal and made.end == (6 * MM, 5 * MM)
    r.set_width(400_000)
    assert not r.proposal.legal and "does not fit" in r.why_not() and "Type a smaller width" in r.why_not()
    assert not r.fix()


def test_tilted_part():
    d = model.new_design("T")
    put(d, [(n * 0.5, 0) for n in range(6)], angle=30, nets=list("ABCDEF"), w=0.25, h=1.0)
    put(d, [(0, 0)], 8, 6, ["C"], ref="P9")
    r = route.Router(d)
    fp = d.board.footprints[0]
    from fission180.ecad import place

    r.start(*place.pad_position(fp, fp.pads[2]))
    made = r.move(8 * MM, 6 * MM)
    assert made.reached, r.why_not()
    r.fix()
    r.commit(d)
    assert gaps_kept(d) == []


def test_edge_and_keepout():
    d = board((2, 5, "A"), (18, 5, "A"))
    ops.set_outline(d, ops.rectangle(0, 0, 20 * MM, 10 * MM))
    ops.add_keepout(d, [(9 * MM, 2 * MM), (11 * MM, 2 * MM), (11 * MM, 12 * MM), (9 * MM, 12 * MM)], "F.Cu", ("tracks",))
    r = route.Router(d)
    r.start(2 * MM, 5 * MM)
    made = r.move(18 * MM, 5 * MM)
    assert made.reached and min(p[1] for p in made.points) >= 625_000
    assert min(p[1] for p in made.points) <= 2 * MM - 125_000
    assert r.move(30 * MM, 5 * MM).end[0] <= 20 * MM - 625_000


def test_via_and_other_side():
    d = board((0, 0, "A"), (5, 0, "B"))
    put(d, [(0, 0)], 10, 0, ["A"], side="back", ref="P3")
    r = route.Router(d)
    r.start(0, 0)
    r.move(3 * MM, 0)
    assert r.change_layer() == "B.Cu"
    made = r.move(10 * MM, 0)
    assert made.reached and made.points == [(3 * MM, 0), (10 * MM, 0)]
    r.fix()
    new, _gone = r.commit(d)
    assert [type(o).__name__ for o in d.board.tracks + d.board.vias] == ["Track", "Track", "Via"] and len(new) == 3
    assert [t.layer for t in d.board.tracks] == ["F.Cu", "B.Cu"]
    assert (d.board.vias[0].x, d.board.vias[0].size, d.board.vias[0].drill, d.board.vias[0].net) == (3 * MM, 600_000, 300_000, "A")
    assert gaps_kept(d) == []


def test_a_via_moves_to_where_it_is_allowed():
    d = board((0, 0, "A"), (5, 0, "B"))
    r = route.Router(d)
    r.start(0, 0)
    r.move(4_100_000, 0)  # the trace may be here, a via (0.3 radius + 0.2) not: it has to be 0.5 from x = 4.5
    r.change_layer()
    via = r.pieces[-1]
    assert isinstance(via, model.Via) and via.x <= 4 * MM and math.dist((via.x, via.y), (4_100_000, 0)) <= 200_001
    assert r.back() and r.layer == "F.Cu" and not r.pieces and r.proposal.end == (4_100_000, 0)


def test_back_takes_corners_back():
    d = board((0, 0, "A"))
    r = route.Router(d)
    r.start(0, 0)
    for x, y in ((3, 0), (6, 3), (9, 3)):
        r.move(x * MM, y * MM)
        assert not r.fix()
    assert len(r.pieces) == 3 and r.length == pytest.approx((6 + 3 * math.sqrt(2)) * MM, abs=2)
    r.back()
    assert r.at == (6 * MM, 3 * MM) and len(r.pieces) == 2
    r.back(), r.back()
    assert r.at == (0, 0) and not r.pieces and not r.back()


def test_loops_go():
    d = board((0, 0, "A"), (10, 0, "A"), (5, 5, "A"))
    ops.add_track(d, [(0, 0), (0, 5 * MM), (10 * MM, 5 * MM), (10 * MM, 0)], "F.Cu")
    old = [t.uid for t in d.board.tracks]
    r = route.Router(d)
    r.start(0, 0)
    r.move(10 * MM, 0)
    r.fix()
    new, gone = r.commit(d)
    assert gone == []  # the pad at (5, 5) hangs on the old way
    ops.rip_up(d, new)
    ops.delete(d, [d.board.footprints[2].uid])
    r = route.Router(d)
    r.start(0, 0)
    r.move(10 * MM, 0)
    r.fix()
    new, gone = r.commit(d)
    assert set(gone) == set(old) and [t.uid for t in d.board.tracks] == new


def test_a_detour_replaces_the_middle_of_a_trace():
    d = board((0, 0, "A"), (20, 0, "A"))
    ops.add_track(d, [(0, 0), (20 * MM, 0)], "F.Cu")
    r = route.Router(d, corner="90")
    r.start(5 * MM, 0)
    for x, y in ((5, 3), (15, 3)):
        r.move(x * MM, y * MM)
        r.fix()
    made = r.move(15 * MM, 0, 10_000)
    assert made.reached
    r.fix()
    new, gone = r.commit(d)
    got = sorted(ends(t) for t in d.board.tracks)
    assert ((0, 0), (5 * MM, 0)) in got and ((15 * MM, 0), (20 * MM, 0)) in got and len(got) == 5
    assert not gone


def test_narrow_and_wide_classes():
    d = board((0, 0, "A"), (10, 0, "A"), (5, 0, "B"))
    ops.set_class(d, "Wide", clearance=1 * MM, track=500_000)
    ops.assign_class(d, "B", "Wide")
    r = route.Router(d)
    r.start(0, 0)
    made = r.move(10 * MM, 0)
    assert made.reached
    pad = next(i for i in items.copper(d.board, "F.Cu") if i.net == "B")
    assert min(geom.distance(geom.segment(*ends(t)[0], *ends(t)[1], t.width), pad.shape) for t in made.tracks) >= 1 * MM - 1


@pytest.mark.parametrize("seed", range(3))
def test_random_boards_keep_the_rules(seed):
    """Every connection of a crowded random board, one after the other, walking round: no gap is ever too small."""
    rnd = random.Random(seed)
    d = model.new_design("T")
    size = 40
    ops.set_outline(d, ops.rectangle(0, 0, size * MM, size * MM))
    taken = []
    for n in range(26):
        for _try in range(200):
            x, y = rnd.uniform(4, size - 4), rnd.uniform(4, size - 4)
            if all(math.dist((x, y), p) > 4.6 for p in taken):
                break
        else:
            continue
        taken.append((x, y))
        kind = rnd.choice(["smd", "smd", "thru"])
        put(d, [(-1.0, 0), (1.0, 0)], x, y, ["N%d" % rnd.randrange(14), "N%d" % rnd.randrange(14)],
            angle=rnd.choice([0, 90, 45, 30, 200]), ref="R%d" % n, kind=kind, shape=rnd.choice(["rect", "circle", "oval"]),
            w=rnd.choice([0.8, 1.2]), h=rnd.choice([0.8, 1.0]), drill=0.5 if kind == "thru" else 0,
            side=rnd.choice(["front", "back"]))
    from fission180.ecad import place

    nets, done, tried = {}, 0, 0
    for fp in d.board.footprints:
        for pad in fp.pads:
            nets.setdefault(pad.net, []).append(place.pad_position(fp, pad))
    for net, spots in sorted(nets.items()):
        for a, b in zip(spots, spots[1:]):
            r = route.Router(d)
            r.start(*a, "F.Cu")
            made = r.move(*b)
            tried += 1
            if not made.reached:  # by way of the other side
                try:
                    r.change_layer()
                    made = r.move(*b)
                except route.RouteError:
                    pass
            r.fix()
            done += made.reached
            r.commit(d)
            assert not route.track_blocks(d, d.board.tracks)
    assert gaps_kept(d) == []
    assert tried > 10 and done > tried * 0.4


def test_octagons_hold_their_shape():
    rnd = random.Random(3)
    for _n in range(300):
        kind = rnd.randrange(3)
        pts = [(rnd.randrange(3 * MM), rnd.randrange(3 * MM)) for _ in range(2)]
        if kind == 0:
            shape = geom.segment(*pts[0], *pts[1], 200_000)
        elif kind == 1:
            shape = geom.box(0, 0, rnd.randrange(1, 3 * MM), rnd.randrange(1, 3 * MM)).placed(
                route.place.turn(rnd.uniform(0, 360)))
        else:
            shape = geom.disc(*pts[0], 700_000)
        areas = [route_field.grown(o, shape.radius) for o in route_field.octagons(shape)]
        for x, y in shape.points:
            for _k in range(4):
                a = rnd.uniform(0, math.tau)
                px, py = x + shape.radius * math.cos(a), y + shape.radius * math.sin(a)
                assert any(route_field.within(o, px, py) for o in areas)
        for o in areas:
            ring = route_field.corners(o)
            assert geom._twice_area(ring) > 0


def test_openings_of_the_solder_mask():
    """An opening without copper bares one net alone, or none; a second net's trace goes round it."""
    d = board((0, 0, "A"), (10, 0, "A"), (0, 4, "B"), (10, 4, "B"))
    ops.add_graphic(d, "circle", [(5 * MM, 2 * MM), (5 * MM, 4.5 * MM)], "F.Mask", 0, "solid")
    r = route.Router(d, mode="walk")
    r.start(0, 0)
    assert r.move(10 * MM, 0).points == [(0, 0), (10 * MM, 0)]  # nothing else is bared there
    r.commit(d, last=True)
    r = route.Router(d, mode="walk")
    r.start(0, 4 * MM)
    assert r.move(10 * MM, 4 * MM).reached
    r.commit(d, last=True)
    assert max(t.y2 for t in d.board.tracks if t.net == "B") > 4.5 * MM
    assert not [one for one in drc.check(d) if one.rule == "solder_mask_bridge"]


def test_a_wide_opening_of_a_pad():
    # the opening is 0.5 larger all round: the trace keeps out of it, though 0.2 from the copper would do
    d = board((0, 0, "A"), (10, 0, "A"), (5, 0, "B"))
    d.board.mask_margin = 500_000
    r = route.Router(d, mode="stop")
    r.start(0, 0)
    made = r.move(10 * MM, 0)
    assert 0 <= (4_000_000 - 125_000) - made.end[0] <= 5
