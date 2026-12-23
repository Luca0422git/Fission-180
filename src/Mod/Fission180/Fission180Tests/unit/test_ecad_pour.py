# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copper pours. The areas and pieces are what kicad-cli 10.0.9 made of the same small boards (pcb drc --refill-zones
--save-board); that nothing comes too near is measured with geom.distance."""

import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import geom, items, model, poly, pour  # noqa: E402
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


def test_two_zones_of_one_net_join_without_overlapping():
    design = filled(zone(ring=LEFT), zone(ring=RIGHT, uid="a", priority=2), pad(1, 5, w=0.5), pad(9, 5, w=0.5))
    one, two = design.board.zones[0].filled["F.Cu"], design.board.zones[1].filled["F.Cu"]
    assert poly.area(poly.intersection(one, two)) < 1e6 and geom.touches(geom.area(one[0]), geom.area(two[0]))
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
