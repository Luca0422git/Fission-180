# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copper pours. The areas and pieces are what kicad-cli 10.0.9 made of the same small boards (pcb drc --refill-zones
--save-board); that nothing comes too near is measured with geom.distance."""

import math
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import geom, items, model, poly, pour, stroke_font  # noqa: E402
from fission180.ecad.units import nm  # noqa: E402


def square(x1=0, y1=0, x2=10, y2=10):
    return [(nm(x), nm(y)) for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]


def zone(net="GND", ring=None, layer="F.Cu", **more):
    where = {**dict(clearance=nm(0.3), min_width=nm(0.25), uid="z"), **more}
    return model.Zone(net=net, layers=[layer], outline=[[ring or square()]], **where)


def pad(x=5, y=5, shape="rect", w=2, h=1, net="GND", turn=0, **more):
    where = {**dict(kind="smd", layers=["F.Cu"]), **more}
    one = model.Pad(number="1", shape=shape, width=nm(w), height=nm(h), net=net, angle=turn, **where)
    return model.BoardFootprint(x=nm(x), y=nm(y), pads=[one])


def track(x1, y1, x2, y2, net="X", w=0.25):
    return model.Track(nm(x1), nm(y1), nm(x2), nm(y2), nm(w), "F.Cu", net)


def board(*things, edge=(-20, -20, 40, 40)):
    made = model.Board(layers=model.default_layers(2))
    for one in things:
        {model.Zone: made.zones, model.BoardFootprint: made.footprints, model.Track: made.tracks, model.Via: made.vias,
         model.Graphic: made.graphics}[type(one)].append(one)  # fmt: skip
    if edge:
        made.graphics.append(model.Graphic(kind="rect", points=[square(*edge)[0], square(*edge)[2]], layer="Edge.Cuts"))
    return model.Design(board=made)


def areas(design, uid="z", layer="F.Cu"):
    (one,) = [z for z in design.board.zones if z.uid == uid]
    return sorted(poly.area([p]) / 1e12 for p in one.filled[layer])


def filled(*things, **more):
    design = board(*things, **more)
    report = pour.fill(design)
    assert not report.stopped and all(z.fresh for z in design.board.zones if not z.keepout)
    return design


# KiCad's areas
@pytest.mark.parametrize("things, wanted", [
    ([], [99.9845]),
    ([track(5, 3, 5, 7)], [95.9995]),
    ([pad(net="X")], [95.8943]),
    ([model.Via(nm(5), nm(5), nm(0.6), nm(0.3), net="X")], [98.8467]),
    ([model.Via(nm(5), nm(5), nm(0.6), nm(0.3), net="GND")], [99.9845]),
    ([pad(net="X", clearance=nm(0.1))], [97.3495]),  # the pad's own takes the zone's place
    ([pad(net="X", clearance=nm(0.6))], [93.2430]),
    ([pad(net="", shape="circle", w=1, h=1, kind="npth", drill=nm(1), layers=["*.Cu"])], [98.2093]),
    ([pad()], [96.4434]),  # four spokes
    ([pad(thermal_angle=45)], [96.7327]),
    ([pad(shape="oval")], [97.0737]),
    ([pad(shape="roundrect")], [96.7094]),
    ([pad(shape="circle", w=1.5, h=1.5)], [97.3011]),
    ([pad(turn=45)], [96.4434]),
    ([pad(w=0.3), pad(2, 5, "circle", 0.4, 0.4)], [97.8954]),  # no wider than the pad
    ([pad(thermal_width=nm(0.8), thermal_gap=nm(0.2)), pad(5, 8, zone_connect=2)], [99.0575]),
    ([track(-1, 5, 11, 5), pad(5, 2)], [42.1884]),  # the other half hangs on nothing
    ([track(-1, 5, 11, 5), pad(5, 2), model.Via(nm(5), nm(8), net="GND")], [42.1884]),  # a via to nowhere does not help
    ([track(-1, 5, 11, 5), pad(5, 2), track(3, 8, 6, 8, "GND")], [42.1884]),
    ([track(-1, 5, 11, 5)], [45.7295, 45.7295]),  # where nothing hangs on a pad all of it stays
])  # fmt: skip
def test_as_kicad_fills_it(things, wanted):
    assert areas(filled(zone(), *things)) == pytest.approx(wanted, abs=0.025)


def test_solid_none_and_through_only():
    assert areas(filled(zone(connect="solid"), pad())) == pytest.approx([99.9845], abs=0.01)
    assert areas(filled(zone(connect="none"), pad())) == pytest.approx([95.8983], abs=0.02)
    small = pad(3, 5, w=1)
    round_one = pad(7, 5, "circle", 1.6, 1.6, kind="thru", drill=nm(0.8), layers=["*.Cu"])
    assert areas(filled(zone(connect="thru_thermal"), small, round_one)) == pytest.approx([96.5035], abs=0.07)  # (all of it inside the pad)
    one, both = areas(filled(zone(connect="thru_thermal"), small, round_one)), areas(filled(zone(), small, round_one))
    assert one[0] > both[0] and one == pytest.approx(areas(filled(zone(), round_one)), abs=0.001)


def test_islands_kept_or_kept_when_big():
    cuts = [track(-1, 5, 11, 5), track(3, 3, 3, 11), track(1, 3, 1, 11), pad(8, 2)]
    assert len(areas(filled(zone(islands="below", island_area=1), *cuts))) == 4
    assert len(areas(filled(zone(islands="below", island_area=5), *cuts))) == 3
    assert len(areas(filled(zone(islands="keep"), *cuts))) == 4 and len(areas(filled(zone(), *cuts))) == 1


def test_a_via_and_the_other_side_hold_a_piece():
    back = pad(2, 8, layers=["B.Cu"])
    design = filled(zone(), zone(layer="B.Cu", uid="b"), track(-1, 5, 11, 5), back, model.Via(nm(5), nm(8), net="GND"))
    assert areas(design) == pytest.approx([45.7295], abs=0.01) and areas(design, "b", "B.Cu") == pytest.approx([96.4434], abs=0.02)


def test_minimum_width():
    def bridge(half):
        ring = [(0, 0), (3, 0), (3, 5 - half), (6, 5 - half), (6, 0), (10, 0), (10, 10), (6, 10), (6, 5 + half), (3, 5 + half), (3, 10), (0, 10)]
        return zone(ring=[(nm(x), nm(y)) for x, y in ring], islands="keep")

    assert areas(filled(bridge(0.13), pad(1, 5, w=1), pad(8, 5, w=1))) == pytest.approx([66.2462], abs=0.02)
    assert areas(filled(bridge(0.12), pad(1, 5, w=1), pad(8, 5, w=1))) == pytest.approx([27.5333, 37.9552], abs=0.02)


LEFT, RIGHT = square(0, 0, 6, 10), square(4, 2, 10, 8)


def test_priority():
    pads = [pad(1, 5, w=0.5), pad(9, 5, w=0.5, net="X")]
    design = filled(zone(ring=LEFT), zone("X", RIGHT, uid="a", priority=2, clearance=nm(0.4)), *pads)
    assert areas(design) == pytest.approx([42.4258], abs=0.06) and areas(design, "a") == pytest.approx([34.6934], abs=0.04)
    # the same priority: the bigger uid, whatever the order
    for zones in ([zone(ring=LEFT), zone("X", RIGHT, uid="a")], [zone("X", RIGHT, uid="a"), zone(ring=LEFT)]):
        design = filled(*zones, *pads)
        assert areas(design) == pytest.approx([58.6934], abs=0.02) and areas(design, "a") == pytest.approx([20.8591], abs=0.04)
    # where the first one's island is taken away, the second one flows in
    design = filled(zone("X", LEFT), zone(ring=RIGHT, uid="a", priority=1), track(3, 5, 11, 5), pad(8, 4, w=0.5), pad(1, 5, w=0.5, net="X"))
    assert areas(design) == pytest.approx([51.4228], abs=0.06) and areas(design, "a") == pytest.approx([14.2915], abs=0.04)


def test_two_zones_of_one_net_join():
    design = filled(zone(ring=LEFT), zone(ring=RIGHT, uid="a", priority=2), pad(1, 5, w=0.5), pad(9, 5, w=0.5))
    one, two = design.board.zones[0].filled["F.Cu"], design.board.zones[1].filled["F.Cu"]
    assert 0 < poly.area(poly.intersection(one, two)) < 2.1e3 * nm(12) and geom.touches(geom.area(one[0]), geom.area(two[0]))
    assert len(poly.union(one, two)) == 1


def test_keepouts_and_the_boards_edge():
    keep = model.Zone(layers=["F.Cu"], outline=[[square(2, 2, 6, 5)]], keepout={"pour": True})
    assert areas(filled(zone(), pad(5, 8), keep)) == pytest.approx([84.4434], abs=0.02)
    keep.keepout = {"tracks": True}
    assert areas(filled(zone(), pad(5, 8), keep)) == pytest.approx([96.4434], abs=0.02)
    design = filled(zone(ring=square(-50, -50, 50, 50)), edge=(0, 0, 10, 10))
    assert areas(design) == pytest.approx([81.0], abs=0.05)
    assert poly.bounds(design.board.zones[0].filled["F.Cu"]) == pytest.approx((500_500, 500_500, 9_499_500, 9_499_500), abs=3)
    report = pour.fill(board(zone(), edge=None))
    assert "edge" in report.notes[0]


def test_corners():
    assert areas(filled(zone(corners="chamfer", corner_radius=nm(1)), pad())) == pytest.approx([94.4543], abs=0.02)
    assert areas(filled(zone(corners="fillet", corner_radius=nm(1)), pad())) == pytest.approx([95.5799], abs=0.02)


def test_hatch():
    grid = zone(fill="hatch", hatch={"thickness": nm(0.5), "gap": nm(1), "orientation": 0, "min_hole_area": 0.1})
    assert areas(filled(grid)) == pytest.approx([64.03], abs=0.1)
    turned = zone(fill="hatch", hatch={"thickness": nm(0.5), "gap": nm(1), "orientation": 30})
    assert 60 < areas(filled(turned, pad()))[0] < 75


def test_only_the_asked_ones_and_those_that_give_way():
    design = board(zone(ring=LEFT), zone("X", RIGHT, uid="a", priority=2), zone(ring=square(20, 0, 30, 10), uid="far"),
                   pad(1, 5, w=0.5), pad(9, 5, w=0.5, net="X"))
    assert pour.fill(design, "a").zones == ["a", "z"] and not design.board.zones[2].fresh
    assert pour.fill(design, design.board.zones[0]).zones == ["z"]


def test_progress_and_cancel():
    design = board(zone(), pad())
    said = []
    assert pour.fill(design, cancel=lambda: True).stopped and not design.board.zones[0].filled
    pour.fill(design, progress=lambda *what: said.append(what))
    assert said[0] == (0, 1, "GND on F.Cu") and said[-1][:2] == (1, 1)


def test_nothing_is_ever_too_near():
    rnd = random.Random(4)
    things = [zone(ring=square(0, 0, 20, 20), islands="keep")]
    for number in range(45):
        x, y, net = rnd.uniform(0, 20), rnd.uniform(0, 20), rnd.choice(["GND", "X", "Y", ""])
        kind = rnd.randrange(4)
        if kind == 0:
            things.append(track(x, y, x + rnd.uniform(-5, 5), y + rnd.uniform(-5, 5), net))
        elif kind == 1:
            things.append(model.Via(nm(x), nm(y), net=net))
        elif kind == 2:
            things.append(pad(x, y, rnd.choice(["rect", "oval", "roundrect"]), rnd.uniform(0.3, 2), 0.5, net, rnd.uniform(0, 360)))
        else:
            things.append(pad(x, y, "circle", 1.6, 1.6, net, kind="thru", drill=nm(0.8), layers=["*.Cu"]))
    design = filled(*things, edge=(1, 1, 19, 19))
    pieces = [geom.area(p) for p in design.board.zones[0].filled["F.Cu"]]
    assert pieces
    for one in items.copper(design.board, "F.Cu"):
        if one.kind != "zone" and (one.net != "GND"):
            assert all(geom.closer(one.shape, piece, nm(0.3)) is None for piece in pieces), one
    for one in items.holes(design.board):
        if one.net != "GND":
            assert all(geom.closer(one.shape, piece, nm(0.25)) is None for piece in pieces)
    for one in items.edges(design.board):
        assert all(geom.closer(one.shape, piece, nm(0.5)) is None for piece in pieces)


def test_a_footprints_zone_lies_in_the_footprints_frame():
    part = pad(5, 5, net="X")
    part.x, part.y, part.angle = nm(30), nm(10), 90
    part.pads = []
    part.zones = [zone(ring=square(1, 0, 11, 4))]
    design = board(part)
    pour.fill(design)
    (piece,) = part.zones[0].filled["F.Cu"]
    x1, y1, x2, y2 = poly.bounds([piece])
    assert abs(x1 - nm(1)) < 2000 and abs(y1) < 2000 and abs(x2 - nm(11)) < 2000 and abs(y2 - nm(4)) < 2000
    on_board = [one.shape.bounds for one in items.Items(design.board).on("F.Cu") if one.kind == "zone"]
    assert [round(v / 1e6, 1) for v in on_board[0]] == [30, -1, 34, 9]
    # a track on the board makes room in it, where it is on the board
    design.board.tracks.append(track(32, 0, 32, 5, w=1))
    pour.fill(design)
    shape = [one.shape for one in items.Items(design.board).on("F.Cu") if one.kind == "zone"]
    assert min(geom.distance(one, geom.segment(nm(32), 0, nm(32), nm(5), nm(1))) for one in shape) >= nm(0.3)


def test_a_custom_rule_says_how_far_the_pour_keeps_away():
    design = board(zone(), track(5, 2, 5, 8))
    design.rules.custom = '(version 1)\n(rule far (condition "A.NetName == \'X\' || B.NetName == \'X\'") (constraint clearance (min 1mm)))'
    pour.fill(design)
    gap = min(geom.distance(geom.area(p), geom.segment(nm(5), nm(2), nm(5), nm(8), nm(0.25)))
              for p in design.board.zones[0].filled["F.Cu"])
    assert nm(1) <= gap < nm(1.02)


def test_pieces_without_a_pad_are_marked_when_they_stay():
    things = (pad(2, 5), track(5, -1, 5, 11, w=1))
    kept = board(zone(islands="keep"), *things).board.zones[0]
    kept.island_marks = {"F.Cu": [7]}
    design = board(kept, *things)
    pour.fill(design)
    (alone,) = kept.island_marks["F.Cu"]
    assert len(kept.filled["F.Cu"]) == 2 and poly.bounds([kept.filled["F.Cu"][alone]])[0] > nm(5)
    kept.islands = "remove"
    pour.fill(design)
    assert len(kept.filled["F.Cu"]) == 1 and not kept.island_marks


def test_a_pad_that_is_smaller_inside():
    part = pad(5, 5, "circle", 3, 3, "X", kind="thru", drill=nm(1), layers=["*.Cu"])
    part.pads[0].stack_mode = "front_inner_back"
    part.pads[0].stack = [model.PadLayer(layer="Inner", shape="circle", width=nm(1.5), height=nm(1.5)),
                          model.PadLayer(layer="B.Cu", shape="circle", width=nm(2), height=nm(2))]
    one = zone()
    design = board(one, part)
    design.board.layers = model.default_layers(4)
    one.layers = ["F.Cu", "In1.Cu", "B.Cu"]
    pour.fill(design)
    holes = [100 - poly.area(one.filled[layer]) / 1e12 for layer in one.layers]
    assert [round(math.sqrt(h / math.pi) - 0.3, 1) for h in holes] == [1.5, 0.8, 1.0]


def test_a_text_cut_out_of_copper_is_a_box_with_letters_missing():
    said = model.Graphic(kind="text", text="HI", points=[(nm(5), nm(5))], layer="F.Cu", style=model.TextStyle())
    plain = poly.area(poly.union(*[[geom.polygon(one.shape)] for one in items.of_graphic(said, ["F.Cu", "B.Cu"])]))
    said.knockout = True
    cut = items.of_graphic(said, ["F.Cu", "B.Cu"])
    assert sum(poly.area([geom.polygon(one.shape)]) for one in cut) > plain
    assert not any(geom.contains(one.shape, *chain[0]) for one in cut
                   for chain in stroke_font.strokes("HI", said.style, nm(5), nm(5), 0))


# KiCad's numbers again
@pytest.mark.parametrize("part, wanted", [
    (dict(w=1.8, h=1.8, net="", drill=nm(1.8)), 93.8099),  # a plated hole without a ring keeps the pad's clearance
    (dict(w=2.2, h=2.2, net="X", drill=nm(1.4), unused_layers="none"), 95.4475),
])
def test_a_plated_hole_without_copper(part, wanted):
    design = filled(zone(clearance=nm(0.5)), pad(5, 5, "circle", kind="thru", layers=["*.Cu"], **part), pad(9.5, 0.5, w=0.2, h=0.2, zone_connect=2))
    assert areas(design)[0] == pytest.approx(wanted, abs=0.05)


def test_texts_stand_in_a_free_block():
    said = model.Graphic(kind="text", text="HILLO", points=[(nm(5), nm(5))], layer="F.Cu", style=model.TextStyle(height=nm(1), width=nm(1), thickness=nm(0.15)))
    for angle in (0, 30, 90):
        said.angle = angle
        (area,) = areas(filled(zone(), said))
        assert area == pytest.approx(92.01, abs=0.5)
    (hole,) = filled(zone(), said).board.zones[0].filled["F.Cu"][0][1:]
    assert len(hole) == 4


def test_a_text_boxs_inside_stays_free():
    box = model.Graphic(kind="textbox", text="AB", points=[(nm(2), nm(3)), (nm(8), nm(7))], layer="F.Cu", border=False,
                        style=model.TextStyle(height=nm(1), width=nm(1), thickness=nm(0.15), justify="left", vertical="top"))
    assert areas(filled(zone(), box)) == [pytest.approx(75.9845, abs=0.02)]


def test_neighbouring_pads_of_the_net_are_joined_across_their_gap():
    """KiCad joins them though nothing is poured between them."""
    part = pad(5, 4.1, "oval", 2.4, 1.6, kind="thru", drill=nm(0.8), layers=["*.Cu"])
    part.pads.append(pad(0, 0, "oval", 2.4, 1.6, kind="thru", drill=nm(0.8), layers=["*.Cu"]).pads[0])
    part.pads[1].y = nm(1.8 + 0.74)
    design = filled(zone(clearance=nm(0.508), min_width=nm(0.3), thermal_gap=nm(0.508), thermal_width=nm(0.635)), part)
    assert any(geom.contains(geom.area(p), nm(5), nm(5.37)) for p in design.board.zones[0].filled["F.Cu"])


@pytest.mark.parametrize("odd", [
    zone(min_width=0, clearance=0), zone(ring=[(0, 0), (nm(9), nm(9))]), zone(ring=[(0, 0)] * 5), zone(layer="In7.Cu"),
    zone(ring=square(0, 0, 0.1, 0.1)), zone(ring=square(100, 100, 110, 110)), zone(fill="hatch", hatch={"thickness": 0, "gap": 0}),
    zone(ring=[(0, 0), (nm(9), nm(9)), (nm(9), 0), (0, nm(9))], corners="fillet", corner_radius=nm(50)), zone(thermal_gap=nm(20)),
])
def test_odd_zones_do_no_harm(odd):
    pour.fill(board(odd, pad(), pad(3, 3, w=0, h=0), track(1, 1, 9, 2), track(2, 2, 2, 2, w=0)))


@pytest.mark.parametrize("turn", [0, 30, 45])
def test_a_hatch_begins_at_the_boards_origin(turn):
    """As KiCad's: whole holes begin half the smallest width after a multiple of line + gap, seen in the pattern's direction."""
    grid = zone(ring=square(0.7, 1.9, 13.1, 12.3), fill="hatch", hatch={"thickness": nm(0.5), "gap": nm(1), "orientation": turn})
    (piece,) = filled(grid).board.zones[0].filled["F.Cu"]
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    whole = [ring for ring in piece[1:] if len(ring) == 4 and abs(poly.area([[ring]]) / 1e12 - 1) < 0.001]
    assert len(whole) > 15
    for ring in whole:
        for first in (min(x * c - y * s for x, y in ring), min(x * s + y * c for x, y in ring)):
            assert (first - nm(0.125) + 5) % nm(1.5) < 10


def custom_pad():
    """An oval stroke as a custom pad that asks pours to keep away from the hull round it."""
    part = pad(5, 5, "custom", 0.5, 0.5, "X", zone_shape="convexhull")
    part.pads[0].primitives = [model.Graphic(kind="line", points=[(nm(-2), 0), (nm(2), nm(1))], width=nm(1)),
                               model.Graphic(kind="line", points=[(nm(-2), 0), (nm(2), nm(-1))], width=nm(1))]
    return part


def test_the_hull_round_a_custom_pad_has_its_round_ends():
    design = filled(zone(), custom_pad())
    pieces = [geom.area(p) for p in design.board.zones[0].filled["F.Cu"]]
    for one in items.copper(design.board, "F.Cu"):
        if one.kind == "pad":
            assert all(geom.closer(one.shape, piece, nm(0.3)) is None for piece in pieces)
    assert not any(geom.contains(piece, nm(6.9), nm(5)) for piece in pieces)  # (between the two strokes)


def test_a_bare_hole_with_a_clearance_of_its_own():
    design = filled(zone(), pad(5, 5, "circle", 2, 2, "", kind="npth", drill=nm(2), layers=["*.Cu"], clearance=nm(1.85)))
    hole = geom.disc(nm(5), nm(5), nm(2))
    assert min(geom.distance(geom.area(p), hole) for p in design.board.zones[0].filled["F.Cu"]) >= nm(1.85)


def test_a_blind_vias_hole_is_not_on_the_other_layers():
    via = model.Via(nm(5), nm(5), net="X", kind="micro", layers=["F.Cu", "In1.Cu"])
    one = zone()
    one.layers = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    design = board(one, via)
    design.board.layers = model.default_layers(4)
    pour.fill(design)
    assert [len(one.filled[layer][0]) for layer in one.layers] == [2, 2, 1, 1]


def test_a_corner_inside_the_nets_next_pour_stays_sharp():
    first = zone(ring=square(0, 0, 6, 10), corners="fillet", corner_radius=nm(2), uid="a")
    alone = areas(filled(first), "a")[0]
    beside = zone(ring=square(5, -1, 12, 11), uid="b")
    assert areas(filled(first, beside), "a")[0] > 0 and alone < 58
    both = filled(first, beside)
    assert any(geom.contains(geom.area(p), nm(5.9), nm(0.1)) for z in both.board.zones for p in z.filled["F.Cu"])
    assert poly.area(poly.union(*[z.filled["F.Cu"] for z in both.board.zones])) / 1e12 == pytest.approx(84 + 50 - 0.8584 * 2, abs=0.3)


@pytest.mark.parametrize("x, y, wanted", [  # KiCad's areas; a hair nearer and it leaves the spoke out
    (7.0, 5.35, 92.4792), (7.0, 5.4, 93.1257), (7.05, 5.3, 92.4593), (7.05, 5.35, 93.1108),
    (7.1, 5.25, 92.4460), (7.1, 5.3, 93.1043), (7.15, 5.2, 92.4467), (7.15, 5.25, 93.1090)])  # fmt: skip
def test_a_spoke_that_just_gets_past_something(x, y, wanted):
    design = filled(zone(), pad(5, 5, "rect", 2, 2), pad(x, y, "circle", 0.4, 0.4, "X"))
    assert sum(areas(design)) == pytest.approx(wanted, abs=0.006)


@pytest.mark.parametrize("apart, joined", [(0.195, True), (0.2425, True), (0.3, True)])
def test_the_spokes_of_two_pads_meet_across_a_narrow_place(apart, joined):
    """As KiCad: the strip between the two gaps is narrower than the smallest width, the spokes go through all the same."""
    design = filled(zone(thermal_gap=nm(0.5), thermal_width=nm(0.5)), pad(4 - apart / 2, 5, "rect", 1, 1),
                    pad(6 + apart / 2, 5, "rect", 1, 1))
    assert any(geom.contains(geom.area(p), nm(5), nm(5)) for p in design.board.zones[0].filled["F.Cu"]) == joined


def test_two_zones_of_one_net_that_share_a_line_are_one_copper():
    first = zone(ring=[(0, 0), (nm(7), 0), (nm(6.3), nm(10)), (0, nm(10))])
    second = zone(ring=[(nm(7), 0), (nm(12), 0), (nm(12), nm(10)), (nm(6.3), nm(10))], uid="b", priority=1)
    design = filled(first, second, pad(2, 5), pad(10, 5))
    one, two = (z.filled["F.Cu"] for z in design.board.zones)
    assert geom.touches(geom.area(one[0]), geom.area(two[0])) and len(poly.union(one, two)) == 1


@pytest.mark.parametrize("ties, wanted", [(["1, 2"], True), ([], False)])
def test_a_net_ties_copper_is_no_obstacle_for_its_nets(ties, wanted):
    tie = pad(5, 4, "circle", 0.5, 0.5)
    tie.pads.append(model.Pad(number="2", shape="circle", y=nm(1), width=nm(0.5), height=nm(0.5), net="GNDA", kind="smd", layers=["F.Cu"]))
    tie.graphics = [model.Graphic(kind="poly", points=[(nm(-0.25), 0), (nm(0.25), 0), (nm(0.25), nm(1)), (nm(-0.25), nm(1))],
                                  layer="F.Cu", fill="solid")]
    tie.net_ties = ties
    ring = square(0, 0, 10, 4.4)
    design = filled(zone(ring=ring, connect="solid"), tie)
    pieces = [geom.area(p) for p in design.board.zones[0].filled["F.Cu"]]
    assert any(geom.contains(p, nm(5.4), nm(4)) for p in pieces) == wanted
    other = zone(net="X", ring=ring, connect="solid")  # another net keeps away
    assert not any(geom.contains(geom.area(p), nm(5.4), nm(4)) for p in filled(other, tie).board.zones[0].filled["F.Cu"])


def test_round_things_get_their_whole_clearance():
    """An arc is measured as straight pieces, which lie a little inside it: against the true circle nothing is too near."""
    middle, radius = nm(5), nm(3)
    arc = model.Track(middle - radius, middle, middle + radius, middle, nm(0.25), "F.Cu", "X", mid=(middle, middle - radius))
    near = []
    for p in filled(zone(), arc).board.zones[0].filled["F.Cu"]:
        for ring in p:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                for n in range(8):
                    x, y = x1 + (x2 - x1) * n / 8, y1 + (y2 - y1) * n / 8
                    if y < middle - nm(0.5) and abs(x - middle) < nm(2.9):
                        near.append(abs(math.dist((x, y), (middle, middle)) - radius))
    assert min(near) >= nm(0.125) + nm(0.3)


def test_a_pad_that_the_pour_cannot_reach_is_told():
    walls = [track(3.6, 3.6, 6.4, 3.6), track(3.6, 6.4, 6.4, 6.4), track(3.6, 3.6, 3.6, 6.4), track(6.4, 3.6, 6.4, 6.4)]
    design = board(zone(), pad(5, 5, w=1.4), pad(1.5, 1.5, w=1), *walls)
    for footprint, name in zip(design.board.footprints, ("R4", "R5")):
        model.set_field(footprint, "Reference", name)
    (note,) = pour.fill(design).notes
    assert "R4 pad 1" in note and "R5" not in note and "GND" in note and "no room for a spoke" in note
    design = board(zone(), pad(5, 5, w=1.4), pad(1.5, 1.5, w=1), track(5, 5, 1.5, 1.5, "GND"), *walls)
    assert not pour.fill(design).notes  # (joined another way)


def test_pads_on_a_piece_that_is_cut_off_are_told_as_that():
    """(They do have their spokes: what is missing is a connection between the two pieces.)"""
    design = board(zone(), pad(1.5, 5, w=1), pad(8, 5, w=1), pad(8, 2, w=1), track(4, -1, 4, 11))
    for footprint, name in zip(design.board.footprints, ("R4", "R5", "R6")):
        model.set_field(footprint, "Reference", name)
    (note,) = pour.fill(design).notes
    assert "R4 pad 1" in note and "R5" not in note and "cut into pieces" in note and "spoke" not in note


def test_a_spoke_must_meet_the_next_pads_spoke_not_only_the_pad():
    """As KiCad (feeder-mobo-ott, U8): a corner pad's spoke that ends inside the next pad of the net is no connection."""
    corner, big = pad(3, 3, "rect", 1, 1), pad(5.2, 5.2, "rect", 3, 3)
    corner.pads[0].thermal_angle = 45
    design = filled(zone(thermal_gap=nm(0.5), thermal_width=nm(0.5)), corner, big)
    assert not any(geom.contains(geom.area(p), nm(3.6), nm(3.6)) for p in design.board.zones[0].filled["F.Cu"])


@pytest.mark.parametrize("more", [{}, dict(kind="thru_hole", drill=nm(0.35), layers=["*.Cu"])])
def test_a_pads_spokes_are_one_copper(more):
    """As KiCad (feeder-mobo-ott, U3): what lies on the two sides of a pad hangs together through it, so it is no island;
    also when a track makes one of the two spokes narrower."""
    design = filled(zone(ring=square(0, 4.4, 10, 5.6), thermal_gap=nm(0.4), thermal_width=nm(0.4)),
                    pad(5, 5, "circle", 1, 1, **{**more, "thermal_angle": 90}), track(6, 5.5, 6.6, 5.5))  # fmt: skip
    assert len(design.board.zones[0].filled["F.Cu"]) == 1
