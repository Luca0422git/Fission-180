# SPDX-License-Identifier: LGPL-2.1-or-later
"""The thread Simulate shows (fission180.manufacture_sim_thread), by hand: an 8.5 mm hole
through 20 mm, M10 x 1.5's groove 0.85 mm deep, a 6 mm thread mill going up round it."""

import math
import unittest

import numpy as np
from fission180 import manufacture_sim as sim
from fission180 import manufacture_sim_thread as thread

BOX = (-20.0, -20.0, 0.0, 20.0, 20.0, 20.0)
TOOL = {"type": "thread", "diameter": 6.0, "flute_length": 2.0}


def helix(radius, bottom, top, lead, start=0.0, hand=1.0, per_turn=72):
    turns = (top - bottom) / lead
    count = int(turns * per_turn)
    return [
        (
            radius * math.cos(start + hand * 2.0 * math.pi * turns * i / count),
            radius * math.sin(start + hand * 2.0 * math.pi * turns * i / count),
            bottom + (top - bottom) * i / count,
        )
        for i in range(count + 1)
    ]


def spec(**over):
    return dict(
        {
            "center": (0.0, 0.0),
            "radius": 4.25,
            "internal": True,
            "bottom": 0.0,
            "top": 20.0,
            "depth": 0.85,
            "pitch": 1.5,
            "diameter": 6.0,
        },
        **over
    )


def cut_along(wall, points):
    for a, b in zip(points, points[1:]):
        wall.cut(a, b)


def grooves(wall, angle):
    """The heights of the deepest places up the wall at `angle`."""
    column = wall.cut_[:, int(round(angle / (2 * math.pi) * len(wall.angles))) % len(wall.angles)]
    return [
        float(wall.heights[i])
        for i in range(1, len(column) - 1)
        if column[i] > 0.6 and column[i] >= column[i - 1] and column[i] > column[i + 1]
    ]


class TestWall(unittest.TestCase):
    def test_depth_and_pitch(self):
        wall = thread.Wall(**spec())
        self.assertFalse(wall.started())
        cut_along(wall, helix(4.25 + 0.85 - 3.0, 0.0, 20.0, 1.5))
        self.assertAlmostEqual(wall.deepest(), 0.85, delta=0.06)
        found = grooves(wall, 1.0)
        steps = [b - a for a, b in zip(found, found[1:])]
        self.assertGreater(len(found), 11)
        for step in steps:
            self.assertAlmostEqual(step, 1.5, delta=0.14)

    def test_right_hand_rises_counterclockwise(self):
        for hand in (1.0, -1.0):
            wall = thread.Wall(**spec())
            cut_along(wall, helix(2.1, 0.0, 20.0, 1.5, hand=hand))
            low = grooves(wall, 0.5)[3]
            nearest = min(grooves(wall, 1.5), key=lambda z: abs(z - low))
            self.assertGreater(hand * (nearest - low), 0.1)

    def test_two_threads_lie_between_each_other(self):
        wall = thread.Wall(**spec())
        cut_along(wall, helix(2.1, 0.0, 20.0, 3.0))
        self.assertAlmostEqual(np.diff(grooves(wall, 1.0)).mean(), 3.0, delta=0.05)
        cut_along(wall, helix(2.1, 0.0, 20.0, 3.0, start=math.pi))
        self.assertAlmostEqual(np.diff(grooves(wall, 1.0)).mean(), 1.5, delta=0.05)

    def test_boss(self):
        wall = thread.Wall(**spec(radius=5.0, internal=False, depth=1.08))
        cut_along(wall, helix(5.0 - 1.08 + 3.0, 0.0, 20.0, 1.5))
        self.assertAlmostEqual(wall.deepest(), 1.08, delta=0.07)
        self.assertGreater(wall.volume(), 0.0)

    def test_a_tool_beside_the_wall_cuts_nothing(self):
        wall = thread.Wall(**spec())
        cut_along(wall, helix(1.2, 0.0, 20.0, 1.5))
        self.assertFalse(wall.started())
        self.assertEqual(wall.volume(), 0.0)

    def test_volume(self):
        """A 60 degree V as deep as d is d^2 / sqrt(3) in section; round its own centre line
        (R + d / 3) for the 13.33 turns: 13.33 x 2 pi x 4.533 x 0.417 = 158.4 mm3."""
        wall = thread.Wall(**spec())
        cut_along(wall, helix(2.1, 0.0, 20.0, 1.5))
        self.assertAlmostEqual(wall.volume(), 158.4, delta=12.0)


class TestPlayback(unittest.TestCase):
    def play(self, seconds=None):
        points = [(0.0, 0.0, 25.0), (0.0, 0.0, 0.0)] + helix(2.1, 0.0, 20.0, 1.5)
        segments = [
            {"kind": "rapid", "points": points[:2], "feed": None, "line": 1},
            {"kind": "cut", "points": points[1:], "feed": 600.0, "line": 2},
        ]
        op = {"label": "Thread", "tool": dict(TOOL, diameter=4.3), "segments": segments}
        play = sim.Playback(BOX, [dict(op, threads=[spec()])], cell=0.5)
        cells = play.stock
        x = (np.arange(cells.nx) + 0.5) * cells.cell + BOX[0]
        y = (np.arange(cells.ny) + 0.5) * cells.cell + BOX[1]
        hole = np.hypot(x[None, :], y[:, None]) < 4.25
        cells.heights[hole] = 0.0  # (drilled before)
        play.advance(play.total / 2.0) if seconds else play.finish()
        return play

    def test_only_as_far_as_the_simulation_has_come(self):
        half = self.play(seconds=True).walls[0]
        rows = half.heights[half.cut_.max(axis=1) > 0.3]
        self.assertAlmostEqual(rows.max(), 10.5, delta=1.0)
        play = self.play()
        rows = play.walls[0].heights[play.walls[0].cut_.max(axis=1) > 0.3]
        self.assertAlmostEqual(rows.max(), 20.0, delta=0.5)
        self.assertEqual(play.statistics()["threads"], 1)
        play.seek(0.0)
        self.assertFalse(play.walls[0].started())

    def test_the_drawn_wall(self):
        play = self.play()
        wall, stock = play.walls[0], play.stock
        grid = stock.heights.copy()
        wall.hide(stock, grid, 1, 1)
        x = (np.arange(stock.nx) + 0.5) * stock.cell + BOX[0]
        y = (np.arange(stock.ny) + 0.5) * stock.cell + BOX[1]
        away = np.hypot(x[None, :], y[:, None])
        self.assertEqual(grid[away < 5.2].max(), 0.0)  # the groove can be seen
        self.assertEqual(grid[away > 6.0].min(), 20.0)  # the part round it stays
        rows, cols, points = wall.surface(stock, stock.cell)
        self.assertEqual(len(points), rows * cols)
        r = [math.hypot(p[0], p[1]) for p in points]
        self.assertAlmostEqual(min(r), 4.25, delta=1e-6)
        self.assertGreater(max(r), 5.8)  # over the edge of what was taken off the heights
        self.assertAlmostEqual(max(p[2] for p in points), 20.01, places=6)
        self.assertAlmostEqual(min(p[2] for p in points), 0.0, places=6)

    def test_not_over_the_parts_edge(self):
        points = [(-14.5, 0.0, 0.0), (-13.0, 0.0, 0.0)]
        op = {
            "label": "Thread",
            "tool": TOOL,
            "segments": [{"kind": "cut", "points": points, "feed": 600.0, "line": 1}],
            "threads": [spec(center=(-14.5, 0.0))],
        }
        play = sim.Playback(BOX, [op], cell=0.5)
        rows, cols, drawn = play.walls[0].surface(play.stock, 2.0)
        self.assertGreaterEqual(min(p[0] for p in drawn), -20.3)


if __name__ == "__main__":
    unittest.main()
