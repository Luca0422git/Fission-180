# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shapes, gaps, the neighbour grid and the board's Items: hand-worked cases."""

import math
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import geom, items, model  # noqa: E402
from fission180.ecad.geom import Shape  # noqa: E402
from fission180.ecad.index import Grid  # noqa: E402

MM = 1_000_000


def test_gaps_worked_by_hand():
    pad = geom.disc(0, 0, MM)
    assert geom.distance(pad, geom.disc(3 * MM, 4 * MM, MM)) == 4 * MM
    assert geom.distance(pad, geom.segment(-9 * MM, 2 * MM, 9 * MM, 2 * MM, 200_000)) == 2 * MM - 500_000 - 100_000
    square = geom.box(2 * MM, -MM, 4 * MM, MM)
    assert geom.distance(pad, square) == 1.5 * MM
    assert geom.nearest(pad, square) == (1_250_000, 0)
    assert geom.nearest_pair(pad, square) == ((500_000, 0), (2 * MM, 0))
    turned = square.placed((0, 1, -1, 0, 0, 0))
    assert geom.distance(pad, turned) == 1.5 * MM and turned.bounds == (-MM, 2 * MM, MM, 4 * MM)


def test_a_gap_of_exactly_the_limit_is_no_finding():
    a, b = geom.disc(0, 0, 200), geom.disc(30_000_001, 40_000_000, 200)
    apart = math.isqrt(30_000_001**2 + 40_000_000**2)  # the true one is a little more than this whole number
    assert geom.closer(a, b, apart - 200) is None and geom.closer(a, b, apart - 199) is not None
    c = geom.disc(30, 40, 20)
    assert geom.closer(geom.disc(0, 0, 20), c, 30) is None and geom.closer(geom.disc(0, 0, 20), c, 31) == 30
    assert geom.touches(geom.disc(0, 0, 20), geom.disc(20, 0, 20)) and not geom.touches(geom.disc(0, 0, 20), geom.disc(21, 0, 20))


def test_inside_a_filled_shape_and_in_its_hole():
    ring = Shape([(0, 0), (100, 0), (100, 100), (0, 100)], 0, True, [[(20, 20), (80, 20), (80, 80), (20, 80)]])
    dot = geom.disc(50, 50, 20)
    assert geom.distance(ring, dot) == 20 and not geom.touches(ring, dot)
    assert geom.touches(ring, geom.disc(10, 10, 2)) and geom.distance(ring, geom.disc(10, 10, 2)) <= 0
    assert ring.contains(20, 50) and ring.contains(0, 0) and not ring.contains(21, 50) and not ring.contains(101, 5)
    assert geom.touches(Shape([(-10, 50), (110, 50)], 1), ring)


def test_a_shape_of_many_edges_gives_the_same_as_its_edges():
    rnd = random.Random(3)
    big = Shape([(round(1000 * (2 + math.sin(7 * t)) * math.cos(t)), round(1000 * (2 + math.sin(7 * t)) * math.sin(t)))
                 for t in (n / 200 * 2 * math.pi for n in range(200))], 0, True)
    for _ in range(300):
        p = Shape([(rnd.randrange(-5000, 5000), rnd.randrange(-5000, 5000))], rnd.randrange(50))
        slow = min(geom._place_on(*p.points[0], e)[0] for e in big.edges) ** 0.5
        if not geom._in_ring(big.points, *p.points[0]):
            assert geom.distance(big, p) == pytest.approx(slow - p.radius, abs=1e-6)
            assert (geom.closer(p, big, 500) is not None) == (slow - p.radius < 500)
        else:
            assert geom.touches(p, big)


def test_arcs():
    r = 10 * MM
    chain = geom.arc_points((r, 0), (0, r), (-r, 0), 1000)
    assert chain[0] == (r, 0) and chain[-1] == (-r, 0) and len(chain) > 60
    off = [r - math.hypot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(chain, chain[1:])]
    assert 0 < max(off) <= 1001 and all(y >= 0 for _, y in chain)
    other = geom.arc_points((r, 0), (0, -r), (-r, 0), 1000)
    assert all(y <= 0 for _, y in other)
    assert geom.arc_length((r, 0), (0, r), (-r, 0)) == pytest.approx(math.pi * r)
    assert geom.arc_points((0, 0), (5, 0), (10, 0)) == [(0, 0), (5, 0), (10, 0)]
    mid, end = geom.arc_from_center((0, 0), (r, 0), 90)  # counter-clockwise on the screen: up, y below zero
    assert end == (0, -r) and mid[0] > 0 > mid[1]
    assert geom.arc_from_bulge((0, 0), (10, 0), 1) == (5, -5)


def test_shapes_as_polygons_hold_the_shape_or_are_in_it():
    from fission180.ecad import poly

    for shape in (geom.disc(5, 7, MM), geom.segment(0, 0, MM, 300_000, 200_000), geom.box(0, 0, MM, 2 * MM, 250_000),
                  Shape([(0, 0), (MM, 0), (MM, MM)], 100_000), Shape([(0, 0), (MM, 0), (0, MM), (300_000, 300_000)], 50_000, True)):
        big, small = geom.polygon(shape, 5000), geom.polygon(shape, 5000, outside=False)
        assert poly.area([small]) < poly.area([big]) < poly.area([small]) * 1.05
        for x, y in big[0]:
            assert -3 <= geom.distance(shape, Shape([(x, y)])) <= 6000
        for x, y in small[0]:
            assert -6000 <= geom.distance(shape, Shape([(x, y)])) <= 2


def test_grid():
    grid = Grid(100)
    for n in range(50):
        grid.add(n, (n * 40, 0, n * 40 + 30, 10))
    grid.add("wide", (-10_000, 5, 90_000, 6))
    assert grid.near((85, 0, 121, 3)) == {2, 3} and grid.near((85, 0, 121, 5)) == {2, 3, "wide"}
    grid.remove(2)
    grid.add(3, (5000, 0, 5010, 10))
    assert grid.near((0, 0, 200, 4)) == {0, 1, 4, 5} and 2 not in grid and len(grid) == 50
    assert grid.near((-(10**9), -(10**9), 10**9, 10**9)) == set(grid)


# ------------------------------------------------------------------------------------------------- the board
def pad(**more):
    return model.Pad(**{**dict(number="1", kind="smd", shape="rect", width=2 * MM, height=MM, layers=["F.Cu", "F.Mask"], net="A"), **more})


def one_pad_board(one, **place):
    where = {**dict(x=10 * MM, y=10 * MM, uid="fp"), **place}
    return model.Board(layers=model.default_layers(2), footprints=[model.BoardFootprint(pads=[one], **where)])


def test_pads_of_every_shape():
    for one, wanted in (
        (pad(), (9 * MM, 9_500_000, 11 * MM, 10_500_000)),
        (pad(shape="oval"), (9 * MM, 9_500_000, 11 * MM, 10_500_000)),
        (pad(shape="roundrect"), (9 * MM, 9_500_000, 11 * MM, 10_500_000)),
        (pad(shape="circle", height=2 * MM), (9 * MM, 9 * MM, 11 * MM, 11 * MM)),
        (pad(offset_x=MM), (10 * MM, 9_500_000, 12 * MM, 10_500_000)),
    ):
        (item,) = items.copper(one_pad_board(one), "F.Cu")
        assert item.shape.bounds == wanted and item.net == "A" and item.uid == "fp/0"
        assert not items.copper(one_pad_board(one), "B.Cu")
    # turned with the footprint and by itself: 2 mm wide becomes 2 mm high
    (item,) = items.copper(one_pad_board(pad(offset_x=MM), angle=90), "F.Cu")
    assert item.shape.bounds == (9_500_000, 8 * MM, 10_500_000, 10 * MM)
    (item,) = items.copper(one_pad_board(pad(angle=90), angle=90), "F.Cu")
    assert item.shape.bounds == (9 * MM, 9_500_000, 11 * MM, 10_500_000)


def test_holes_slots_and_pads_without_copper():
    board = one_pad_board(pad(kind="thru", shape="circle", width=2 * MM, height=2 * MM, drill=MM, layers=["*.Cu", "*.Mask"]))
    assert len(items.copper(board, "F.Cu")) == len(items.copper(board, "B.Cu")) == 1
    (hole,) = items.holes(board)
    assert hole.kind == "hole" and hole.shape == geom.disc(10 * MM, 10 * MM, MM)
    board = one_pad_board(pad(kind="npth", shape="circle", width=MM, height=MM, drill=MM, layers=["*.Cu", "*.Mask"], net=""))
    assert not items.copper(board, "F.Cu") and items.holes(board)[0].kind == "npth" and len(items.on(board, "F.Mask")) == 1
    board = one_pad_board(pad(kind="thru", drill=600_000, drill_height=1_600_000, layers=["*.Cu"], height=2 * MM))
    assert items.holes(board)[0].shape.bounds == (9_700_000, 9_200_000, 10_300_000, 10_800_000)


def test_mask_margin_of_pad_footprint_and_board():
    board = one_pad_board(pad())
    board.mask_margin = 50_000
    assert items.on(board, "F.Mask")[0].shape.bounds == (8_950_000, 9_450_000, 11_050_000, 10_550_000)
    board.footprints[0].margins["mask"] = -100_000
    assert items.on(board, "F.Mask")[0].shape.bounds == (9_100_000, 9_600_000, 10_900_000, 10_400_000)
    board.footprints[0].pads[0].mask_margin = 0
    assert items.on(board, "F.Mask")[0].shape.bounds == (9 * MM, 9_500_000, 11 * MM, 10_500_000)


def test_rings_left_out_where_nothing_joins():
    board = model.Board(layers=model.default_layers(4))
    via = model.Via(x=0, y=0, net="A", unused_layers="keep_ends", uid="v")
    board.vias.append(via)
    board.tracks.append(model.Track(x1=0, y1=0, x2=MM, y2=0, layer="In2.Cu", net="A"))
    found = {layer: [i for i in items.copper(board, layer) if i.kind == "via"] for layer in board.copper}
    assert [len(found[layer]) for layer in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")] == [1, 0, 1, 1]
    via.unused_layers = "remove"
    assert not [i for i in items.copper(board, "F.Cu") if i.kind == "via"]


def test_items_follow_a_change():
    board = one_pad_board(pad())
    track = model.Track(x1=0, y1=0, x2=5 * MM, y2=0, net="A")
    board.tracks.append(track)
    state = items.Items(board)
    assert [i.kind for i in state.at("F.Cu", 2 * MM, 50_000)] == ["track"] and state.at("F.Cu", 10 * MM, 10 * MM)[0].kind == "pad"
    track.y1 = track.y2 = 3 * MM
    state.update(track)
    assert not state.at("F.Cu", 2 * MM, 0) and state.at("F.Cu", 2 * MM, 3 * MM)
    state.remove(track.uid)
    assert not state.at("F.Cu", 2 * MM, 3 * MM) and len(state.on("F.Cu")) == 1


# ------------------------------------------------------------------------------------------------ the outline
def edge(kind, *points, **more):
    return model.Graphic(kind=kind, points=list(points), width=50_000, layer="Edge.Cuts", uid=more.pop("uid", str(points)), **more)


def test_outline_of_lines_and_arcs_with_a_cut_out():
    from fission180.ecad import poly

    m = MM
    board = model.Board(graphics=[
        edge("line", (m, 0), (9 * m, 0)), edge("line", (10 * m, 5 * m), (10 * m, m)),  # (drawn the other way)
        edge("arc", (9 * m, 0), (9 * m + 707_107, m - 707_107), (10 * m, m)),
        edge("line", (10 * m, 5 * m), (0, 5 * m)), edge("line", (0, 5 * m), (0, m + 3000)),  # 3 um short
        edge("arc", (0, m), (m - 707_107, m - 707_107), (m, 0)), edge("circle", (5 * m, 3 * m), (6 * m, 3 * m)),
    ])  # fmt: skip
    polygons, problems = items.outline(board)
    assert not problems and len(polygons) == 1 and len(polygons[0]) == 2
    wanted = 50 - 2 * (1 - math.pi / 4) - math.pi
    assert poly.area(polygons) / 1e12 == pytest.approx(wanted, abs=0.01)


def test_outline_problems_are_named_with_their_place():
    m = MM
    assert items.outline(model.Board())[1][0].text.startswith("The board has no edge")
    board = model.Board(graphics=[edge("line", (0, 0), (m, 0)), edge("line", (m, 0), (m, m)), edge("line", (m, m), (0, m))])
    polygons, problems = items.outline(board)
    assert not polygons and {p.place for p in problems} == {(0, 0), (0, m)} and "1.000 mm" in problems[0].text
    board.graphics.append(edge("line", (0, m), (0, 0)))
    assert not items.outline(board)[1]
    board.graphics.append(edge("rect", (m // 2, m // 2), (2 * m, 2 * m)))
    assert any("cross" in p.text for p in items.outline(board)[1])


def test_edge_and_courtyard_of_a_footprint():
    part = model.BoardFootprint(x=5 * MM, y=0, angle=90, uid="f", graphics=[
        edge("rect", (0, 0), (2 * MM, MM), uid=""), model.Graphic(kind="circle", points=[(0, 0), (MM, 0)], layer="F.CrtYd"),
    ])  # fmt: skip
    board = model.Board(footprints=[part])
    polygons, problems = items.outline(board)
    assert not problems and sorted(polygons[0][0]) == [(5 * MM, -2 * MM), (5 * MM, 0), (6 * MM, -2 * MM), (6 * MM, 0)]
    yards, problems = items.courtyards(board)
    assert not problems and [y.uid for y in yards] == ["f"] and yards[0].layer == "F.CrtYd"
    x1, y1, x2, y2 = yards[0].shape.bounds
    assert (x1, y1, x2, y2) == (4 * MM, -MM, 6 * MM, MM)
