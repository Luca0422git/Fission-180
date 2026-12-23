# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board's edge as closed loops (ecad/outline.py). Sizes worked out by hand."""

import math
import random
import unittest

from fission180.ecad import board_ops, model, outline

MM = 1_000_000


def board(*graphics, footprints=()):
    made = model.Board(footprints=list(footprints))
    for one in graphics:
        one.layer = one.layer or "Edge.Cuts"
    made.graphics = list(graphics)
    return made


def draw(pieces):
    return [model.Graphic(p[0], list(p[1:]), 50_000, layer="Edge.Cuts", uid=model.new_uid()) for p in pieces]


def follow_each_other(loop):
    ends = loop.pieces + loop.pieces[:1]
    return all(a[-1] == b[1] for a, b in zip(ends, ends[1:]))


class Loops(unittest.TestCase):
    def test_mixed_up_and_turned_round(self):
        pieces = board_ops.rectangle(0, 0, 50 * MM, 30 * MM, 3 * MM)
        random.Random(5).shuffle(pieces)
        pieces = [(p[0],) + tuple(reversed(p[1:])) if n % 2 else p for n, p in enumerate(pieces)]
        found = outline.loops(board(*draw(pieces)))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].closed and follow_each_other(found[0]))
        self.assertEqual(sorted(p[0] for p in found[0].pieces), ["arc"] * 4 + ["line"] * 4)
        area = abs(board_ops.area(found[0].ring)) / 2 / MM**2
        self.assertAlmostEqual(area, 50 * 30 - (4 - math.pi) * 9, delta=0.2)

    def test_box(self):
        half = [("arc", (0, 0), (5 * MM, -5 * MM), (10 * MM, 0)), ("line", (10 * MM, 0), (0, 0))]
        for pieces in (half, [(p[0],) + tuple(reversed(p[1:])) for p in half]):
            self.assertEqual(outline.box(outline.loops(board(*draw(pieces)))[0]), (0, -5 * MM, 10 * MM, 0))
        round_ = outline.loops(board(*draw(board_ops.circle(7 * MM, 3 * MM, 2 * MM + 1))))[0]
        self.assertEqual(outline.box(round_), (5 * MM - 1, MM - 1, 9 * MM + 1, 5 * MM + 1))

    def test_depths(self):
        shapes = draw(board_ops.rectangle(0, 0, 50 * MM, 30 * MM)) + draw(board_ops.circle(10 * MM, 10 * MM, 5 * MM))
        shapes += draw(board_ops.rectangle(9 * MM, 9 * MM, 11 * MM, 11 * MM)) + draw(board_ops.slot(30 * MM, 10 * MM, 40 * MM, 10 * MM, 2 * MM))
        shapes += draw(board_ops.rectangle(60 * MM, 0, 80 * MM, 30 * MM))
        found = outline.loops(board(*shapes))
        self.assertEqual([one.depth for one in found], [0, 0, 1, 1, 2])

    def test_a_small_gap_is_closed_a_large_one_is_said(self):
        pieces = board_ops.polygon([(0, 0), (10 * MM, 0), (10 * MM, 10 * MM), (0, 10 * MM)])
        pieces[1] = ("line", (10 * MM + 4000, 3000), (10 * MM, 10 * MM))
        found = outline.loops(board(*draw(pieces)))
        self.assertTrue(found[0].closed and follow_each_other(found[0]))
        pieces[1] = ("line", (10 * MM + 40_000, 0), (10 * MM, 10 * MM))
        made = board(*draw(pieces))
        found = outline.loops(made)
        self.assertEqual((len(found), found[0].closed, len(found[0].pieces)), (1, False, 4))
        self.assertIn("open between", outline.problem(made))
        self.assertIn("no outline yet", outline.problem(board()))

    def test_edges_in_a_turned_footprint(self):
        fp = model.BoardFootprint(x=20 * MM, y=10 * MM, angle=90)
        fp.graphics = [model.Graphic("rect", [(-4 * MM, -1 * MM), (4 * MM, 1 * MM)], layer="Edge.Cuts", uid="slot")]
        found = outline.loops(board(*draw(board_ops.rectangle(0, 0, 50 * MM, 30 * MM)), footprints=[fp]))
        self.assertEqual([one.depth for one in found], [0, 1])
        xs = [p[0] for p in found[1].ring]
        ys = [p[1] for p in found[1].ring]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (19 * MM, 21 * MM, 6 * MM, 14 * MM))

    def test_holes(self):
        fp = model.BoardFootprint(x=20 * MM, y=10 * MM, angle=90)
        fp.pads = [model.Pad("1", "thru", x=5 * MM, y=0, drill=MM, drill_height=2 * MM, angle=30), model.Pad("2", "smd"),
                   model.Pad("", "npth", drill=3 * MM)]  # fmt: skip
        made = board(footprints=[fp])
        made.vias = [model.Via(MM, MM), model.Via(MM, MM, kind="micro")]
        found = outline.holes(made)
        self.assertEqual([(h.x, h.y, h.width, h.height, h.angle, h.plated) for h in found],
                         [(20 * MM, 5 * MM, MM, 2 * MM, 120, True), (20 * MM, 10 * MM, 3 * MM, 3 * MM, 90, False),
                          (MM, MM, 300_000, 300_000, 0, True)])  # fmt: skip
        self.assertEqual(len(outline.holes(made, vias=False)), 2)


if __name__ == "__main__":
    unittest.main()
