# SPDX-License-Identifier: LGPL-2.1-or-later
"""Polygons in whole numbers: areas worked by hand, and the cases that break others. (Against shapely:
tools/fission180/ecad/poly_check.py.)"""

import math
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import poly  # noqa: E402


def box(x1, y1, x2, y2):
    return [[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]]


def test_two_squares():
    a, b = [box(0, 0, 10, 10)], [box(5, 5, 15, 15)]
    assert poly.area(poly.union(a, b)) == 175 and len(poly.union(a, b)[0][0]) == 8
    assert poly.area(poly.intersection(a, b)) == 25 and poly.area(poly.difference(a, b)) == 75
    assert poly.area(poly.exclusive(a, b)) == 150


def test_side_by_side_on_top_and_doubled():
    row = [box(10 * n, 0, 10 * n + 10, 10) for n in range(5)]
    (one,) = poly.union(row, row, list(reversed(row)))
    assert one == [[(0, 0), (50, 0), (50, 10), (0, 10)]]
    assert poly.difference(row, row) == [] and poly.exclusive(row, [box(0, 0, 50, 10)]) == []
    assert poly.union([[[(0, 0), (0, 10), (10, 10), (10, 0)]]]) == [[[(0, 0), (10, 0), (10, 10), (0, 10)]]]  # (turns the other way)


def test_holes_and_islands_in_them():
    ring = poly.difference([box(0, 0, 100, 100)], [box(20, 20, 80, 80)])
    assert len(ring) == 1 and len(ring[0]) == 2 and poly.area(ring) == 6400
    both = poly.union(ring, [box(40, 40, 60, 60)])
    assert sorted(len(p) for p in both) == [1, 2] and poly.area(both) == 6800
    again = poly.difference(both, [box(45, 45, 55, 55)])
    assert sorted(len(p) for p in again) == [2, 2] and poly.area(again) == 6700
    assert poly.contains(again, 42, 42) and not poly.contains(again, 50, 50) and not poly.contains(again, 30, 30)


def test_corners_that_touch():
    # two squares corner to corner are two polygons; a hole that touches the edge stays a hole
    two = poly.union([box(0, 0, 10, 10), box(10, 10, 20, 20)])
    assert len(two) == 2 and all(len(p[0]) == 4 for p in two)
    diamond = [[(0, 50), (50, 20), (90, 50), (50, 80)]]
    one = poly.difference([box(0, 0, 100, 100)], [diamond])
    assert len(one) == 1 and [len(ring) for ring in one[0]] == [4, 4]
    # one that touches both sides parts it in two
    diamond = [[(0, 50), (50, 20), (100, 50), (50, 80)]]
    assert len(poly.difference([box(0, 0, 100, 100)], [diamond])) == 2


def test_a_crossing_is_rounded_and_nothing_crosses_after_it():
    rnd = random.Random(1)
    for _ in range(60):
        room = rnd.choice([7, 30, 1000])
        shapes = [[[(rnd.randrange(room), rnd.randrange(room)) for _ in range(3)]] for _ in range(12)]
        made = poly.union(shapes)
        assert not poly.crossings([ring for p in made for ring in p])
        assert poly.union(made) == made or poly.area(poly.exclusive(poly.union(made), made)) == 0
        out = poly.difference([box(-5, -5, room + 5, room + 5)], shapes)
        assert poly.area(out) + poly.area(made) == pytest.approx((room + 10) ** 2, abs=1e-6)


def test_loose_rings():
    bow = [(0, 0), (10, 10), (10, 0), (0, 10)]
    assert len(poly.clean([bow])) == 2 and poly.area(poly.clean([bow])) == 50
    assert poly.crossings([bow]) == [(0, 0, (5, 5))]
    rings = [box(0, 0, 9, 9)[0], box(3, 3, 6, 6)[0]]
    assert poly.area(poly.clean(rings)) == 72 and poly.area(poly.clean(rings, "nonzero")) == 81


def test_bigger_and_smaller():
    side = 1_000_000
    square = [box(0, 0, side, side)]
    grown = poly.offset(square, 100_000, 100)
    exact = side**2 + 4 * side * 100_000 + math.pi * 100_000**2
    assert exact < poly.area(grown) < exact * 1.0001
    assert poly.area(poly.offset(square, 100_000, 100, outside=False)) < exact
    (small,) = poly.offset(square, -100_000)
    assert len(small[0]) == 4 and poly.area([small]) == pytest.approx((800_000 - 2) ** 2)
    assert poly.offset(square, -500_001) == []
    # a hole gets smaller and closes
    ring = poly.difference(square, [box(400_000, 400_000, 600_000, 600_000)])
    assert len(poly.offset(ring, 50_000)[0]) == 2 and len(poly.offset(ring, 101_000)[0]) == 1
    (sharp,) = poly.offset(square, 100_000, join="miter")
    assert len(sharp[0]) == 4 and poly.bounds([sharp]) == (-100_001, -100_001, 1_100_001, 1_100_001)


def test_opened_takes_the_thin_parts_away():
    dumbbell = poly.union([box(0, 0, 1000, 1000), box(1000, 480, 3000, 520), box(3000, 0, 4000, 1000)])
    made = poly.opened(dumbbell, 50, 1)
    assert len(made) == 2 and not poly.area(poly.difference(made, dumbbell))
    assert poly.area(made) == pytest.approx(2e6, rel=0.015)
    assert len(poly.opened(dumbbell, 15, 1)) == 1


def test_many_at_once():
    rnd = random.Random(2)
    shapes = []
    for _ in range(400):
        x, y = rnd.randrange(20_000_000), rnd.randrange(20_000_000)
        shapes.append([[(x + round(5e5 * math.cos(t * math.pi / 8)), y + round(5e5 * math.sin(t * math.pi / 8))) for t in range(16)]])
    made = poly.union(shapes)
    halves = poly.union(poly.union(shapes[::2]), poly.union(shapes[1::2]))
    assert poly.area(made) == pytest.approx(poly.area(halves), rel=1e-9)
    assert not poly.crossings([ring for p in made for ring in p])
