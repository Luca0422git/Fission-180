# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for Scallop, Pencil, Spiral and Radial (fission180/manufacture_drop.py: how high a
tool stands on a part; manufacture_surface.py: the paths; manufacture_core.py: their options) on
parts whose measures are known: a step, a round dome on a plate, a slope.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_manufacture_surface
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from fission180 import manufacture_core as core  # noqa: E402
from fission180 import manufacture_drop as drop  # noqa: E402
from fission180 import manufacture_surface as surface  # noqa: E402

BALL = {"type": "ball", "diameter": 6.0}
FLAT = {"type": "flat", "diameter": 6.0}
BULL = {"type": "bull", "diameter": 6.0, "corner_radius": 1.0}
SPEC = {
    "tool": BALL,
    "tolerance": 0.01,
    "loops": None,
    "off": 0.0,
    "bottom": -1.0,
    "top": 50.0,
    "radial": 0.0,
    "axial": 0.0,
    "lift": 30.0,
    "feed": 20.0,
    "plunge": 5.0,
    "left": True,
    "order": "outside_in",
    "direction": "climb",
    "both_ways": True,
    "stepover": 1.0,
    "angle": 10.0,
    "bitangency": 20.0,
}


def mesh(faces):
    """(points, triangles) of flat faces given as lists of corners (convex, up or upright)."""
    points, triangles = [], []
    for face in faces:
        n = len(points)
        points += face
        triangles += [(n, n + i, n + i + 1) for i in range(1, len(face) - 1)]
    return np.array(points, dtype=float), np.array(triangles)


def step(x=16.0, high=10.0):
    """40 x 30: a floor at 0, and left of x a block `high` over it."""
    return mesh(
        [
            [(x, 0, 0), (40, 0, 0), (40, 30, 0), (x, 30, 0)],
            [(0, 0, high), (x, 0, high), (x, 30, high), (0, 30, high)],
            [(x, 0, 0), (x, 30, 0), (x, 30, high), (x, 0, high)],
        ]
    )


def foot(x=16.0, high=12.0, radius=4.0, n=48):
    """The step with a round of `radius` at the wall's foot."""
    arc = []
    for k in range(n + 1):
        a = math.pi / 2.0 * k / n
        arc.append((x + radius - radius * math.cos(a), radius - radius * math.sin(a)))
    line = [(0.0, high), (x, high)] + arc + [(40.0, 0.0)]
    return mesh(
        [
            [(x0, 0, z0), (x1, 0, z1), (x1, 30, z1), (x0, 30, z0)]
            for (x0, z0), (x1, z1) in zip(line, line[1:])
        ]
    )


ROUND, DEEP = 12.0, 4.0  # the dome's sphere, and how far under the plate its middle is


def dome(n=180, m=40):
    """A round plate (radius 25) at 0 with a piece of a sphere on it."""
    foot = math.acos(DEEP / ROUND)
    rings = [
        [(ROUND * math.sin(foot * k / m), ROUND * math.cos(foot * k / m) - DEEP)] for k in range(m + 1)
    ]
    rings = [r[0] for r in rings] + [(25.0, 0.0)]
    faces = []
    for (r0, z0), (r1, z1) in zip(rings, rings[1:]):
        for i in range(n):
            a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            face = [(r1 * math.cos(a), r1 * math.sin(a), z1), (r1 * math.cos(b), r1 * math.sin(b), z1)]
            face.append((r0 * math.cos(b), r0 * math.sin(b), z0))
            if r0 > 0:
                face.append((r0 * math.cos(a), r0 * math.sin(a), z0))
            faces.append(face)
    return mesh(faces)


def cuts(text):
    """[(from, to)] of the moves at a feed, and how often it goes up in between."""
    here, out, ups = [0.0, 0.0, 30.0], [], 0
    for line in text.splitlines():
        words = line.split()
        there = list(here)
        for word in words[1:]:
            if word[0] in "XYZ":
                there["XYZ".index(word[0])] = float(word[1:])
        if words[0] in ("G1", "G01"):
            out.append((here, there))
        elif there[2] > here[2] + 1e-6 and out:
            ups += 1
        here = there
    return np.array(out), ups


def along(moves, by=0.05):
    a, b = moves[:, 0], moves[:, 1]
    n = np.maximum(1, np.ceil(np.sqrt(((b - a) ** 2).sum(axis=1)) / by)).astype(int)
    i = np.repeat(np.arange(len(n)), n)
    f = (np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[i]
    return a[i] + (b - a)[i] * f[:, None]


def level(moves):
    """Without the ways straight down into the material."""
    return moves[np.hypot(*(moves[:, 1] - moves[:, 0]).T[:2]) > 1e-6]


def path(part, kind, **more):
    return cuts(surface.path(part[0], part[1], dict(SPEC, kind=kind, **more)))


class Dropped(unittest.TestCase):
    """How high the tool stands, against looking at every place under it."""

    def reference(self, points, triangles, tool, places):
        """The highest place of the part under each point of the tool's bottom, from a fine net
        of places on the triangles."""
        radius = tool["diameter"] / 2.0
        corner = {"ball": radius, "bull": tool.get("corner_radius")}.get(tool["type"], 0.0)
        grid = np.array([(i / 40.0, j / 40.0) for i in range(41) for j in range(41 - i)])
        a, b, c = (points[triangles[:, k]] for k in range(3))
        on = (
            a[:, None] + (b - a)[:, None] * grid[None, :, :1] + (c - a)[:, None] * grid[None, :, 1:]
        ).reshape(-1, 3)
        out = []
        for x, y in places:
            far = np.hypot(on[:, 0] - x, on[:, 1] - y)
            some = far <= radius
            over = np.maximum(far[some] - (radius - corner), 0.0)
            up = corner - np.sqrt(np.maximum(corner**2 - over**2, 0.0))
            out.append((on[some, 2] - up).max() if some.any() else -1e9)
        return np.array(out)

    def test_never_lower_than_the_part_and_hardly_higher(self):
        rng = np.random.default_rng(7)
        points = np.column_stack([rng.uniform(0, 20, 60), rng.uniform(0, 20, 60), rng.uniform(0, 6, 60)])
        triangles = rng.integers(0, 60, (50, 3))
        triangles = triangles[
            (triangles[:, 0] != triangles[:, 1])
            & (triangles[:, 1] != triangles[:, 2])
            & (triangles[:, 0] != triangles[:, 2])
        ]
        places = rng.uniform(2, 18, (60, 2))
        for tool, over in ((BALL, 0.06), (BULL, 0.35), (FLAT, 0.6)):
            found = drop.Drop(drop.Part(points, triangles), *drop.shape_of(tool)).over(places)
            want = self.reference(points, triangles, tool, places)
            self.assertGreater((found - want).min(), -1e-6, tool["type"])
            self.assertLess((found - want).max(), over, tool["type"])

    def test_beside_a_step(self):
        """The ball's rim touches the step's edge, the flat one stands on it."""
        part = drop.Part(*step())
        places = [(16.0 + 2.0, 15.0), (16.0 + 3.001, 15.0), (10.0, 15.0)]
        ball = drop.Drop(part, *drop.shape_of(BALL)).over(places)
        self.assertAlmostEqual(ball[0], 10.0 - (3.0 - math.sqrt(9.0 - 4.0)), 6)
        self.assertAlmostEqual(ball[1], 0.0, 6)
        self.assertAlmostEqual(ball[2], 10.0, 6)
        flat = drop.Drop(part, *drop.shape_of(FLAT)).over(places)
        np.testing.assert_allclose(flat, [10.0, 0.0, 10.0], atol=1e-6)

    def test_stock_to_leave_makes_the_tool_bigger(self):
        self.assertEqual(drop.shape_of(BALL, 0.0, 0.0), (0.0, 3.0, 0.0))
        flat, corner, lift = drop.shape_of(BALL, 0.5, 0.2)
        self.assertAlmostEqual(flat, 0.3)
        self.assertAlmostEqual(corner, 3.2)
        self.assertAlmostEqual(lift, 0.2)


class Paths(unittest.TestCase):
    def off_dome(self, moves):
        """The least the ball is away from the dome and the plate along the moves (0: touches)."""
        p = along(moves) + (0.0, 0.0, 3.0)
        ball = np.sqrt(p[:, 0] ** 2 + p[:, 1] ** 2 + (p[:, 2] + DEEP) ** 2) - ROUND - 3.0
        return min(ball.min(), (p[:, 2] - 3.0).min())

    def test_no_strategy_cuts_into_the_dome(self):
        part = dome()
        for kind in ("scallop", "spiral", "radial", "pencil"):
            moves, _ups = path(part, kind)
            self.assertGreater(len(moves), 60, kind)
            self.assertGreater(self.off_dome(moves), -0.012, kind)

    def test_a_wall_between_two_places_of_the_net(self):
        """Down a wall that lies anywhere: the way over its rim must not cut the rim off."""
        for x in (16.0, 16.07, 16.13, 16.21):
            for tool in (BALL, BULL, FLAT):
                loops = [[(6, 5), (34, 5), (34, 25), (6, 25)]]
                moves, _ups = path(step(x), "scallop", tool=tool, loops=loops)
                p = along(moves, 0.02)
                low = p[p[:, 2] < 10.0 - 3.0]
                self.assertGreater(low[:, 0].min(), x + 3.0 - 0.012, (x, tool["type"]))

    def test_scallop_lies_as_close_on_a_steep_slope(self):
        """45 degrees: the passes 1 mm apart on the surface are 0.7 mm apart seen from above."""
        part = mesh([[(0, 0, 0), (30, 0, 30), (30, 30, 30), (0, 30, 0)]])
        loops = [[(5, 5), (25, 5), (25, 25), (5, 25)]]
        moves, _ups = path(part, "scallop", loops=loops)
        p = along(moves, 0.02)
        near = p[np.abs(p[:, 1] - 15.0) < 0.05]
        x = np.unique(near[:, 0].round(1))
        x = x[np.append(True, np.diff(x) > 0.3)]
        # (from x = 12 on the passes along the other two sides are nearer)
        flat = np.diff(x[x < 11.5]) * math.sqrt(2.0)
        self.assertGreater(len(flat), 6)
        self.assertLess(flat.max(), 1.15)
        self.assertGreater(flat.min(), 0.8)

    def test_scallop_leaves_no_ridge_over_the_cusp_height(self):
        asked = 0.04
        tool = dict(BALL)
        moves, _ups = path(dome(), "scallop", stepover=core.stepover_of_cusp(tool, asked))
        p = along(moves, 0.1) + (0.0, 0.0, 3.0)
        rng = np.random.default_rng(2)
        foot = math.acos(DEEP / ROUND)
        worst = 0.0
        for a, b in zip(rng.uniform(0, foot * 0.75, 200), rng.uniform(0, 2 * math.pi, 200)):
            n = np.array([math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)])
            at = n * ROUND - (0.0, 0.0, DEEP)
            worst = max(worst, np.sqrt(((p - at) ** 2).sum(axis=1).min()) - 3.0)
        self.assertLess(worst, asked + 0.012)
        self.assertGreater(worst, asked * 0.4)  # (and not many times too fine)

    def test_a_long_spiral_stays_on_the_dome(self):
        """One run of thousands of places (thinning it stopped too early once: 7 mm deep)."""
        moves, _ups = path(dome(), "spiral", stepover=0.25, outer=20.0)
        self.assertGreater(self.off_dome(moves), -0.012)
        r = np.hypot(moves[:, 1, 0], moves[:, 1, 1])
        self.assertLess(r.max(), 20.01)
        turns = np.unwrap(np.arctan2(moves[1:, 1, 1], moves[1:, 1, 0]))
        self.assertAlmostEqual(abs(turns[-1] - turns[0]) / (2 * math.pi), 80.0, delta=1.0)

    def test_radial_turns_by_the_angular_step_between_its_limits(self):
        moves, _ups = path(dome(), "radial", angle=15.0, inner=5.0, outer=18.0, both_ways=False)
        r = np.hypot(moves[:, 1, 0], moves[:, 1, 1])
        self.assertAlmostEqual(r.max(), 18.0, 2)
        angle = np.degrees(np.arctan2(moves[:, 1, 1], moves[:, 1, 0]))[r > 17.9]
        self.assertEqual(len(set(angle.round().astype(int) % 360)), 24)

    def test_pencil_runs_where_the_ball_touches_twice(self):
        moves, _ups = path(step(), "pencil")
        p = along(level(moves))
        self.assertLess(np.abs(p[:, 0] - 19.0).max(), 0.02)
        self.assertLess(p[:, 1].min(), 0.5)
        self.assertGreater(p[:, 1].max(), 29.5)

    def test_pencil_under_a_low_wall(self):
        """A wall no higher than the ball: the ball touches its top edge, and rises steeply but
        with no jump from there (a pocket as deep as the ball's radius had no corner)."""
        for high in (3.0, 2.5, 2.0):
            moves, _ups = path(step(high=high), "pencil")
            p = along(level(moves))
            x = 16.0 + math.sqrt(9.0 - (3.0 - high) ** 2)
            self.assertLess(np.abs(p[:, 0] - x).max(), 0.02, high)
            self.assertGreater(p[:, 1].max() - p[:, 1].min(), 29.0, high)

    def test_scallop_goes_down_into_a_hollow(self):
        """The round at a wall's foot, next to the part's border: a straight way over the
        hollow left 0.09 mm in it."""
        over = core.stepover_of_cusp(BALL, 0.04)
        moves, _ups = path(foot(), "scallop", stepover=over)
        p = along(moves, 0.05) + (0.0, 0.0, 3.0)
        worst = 0.0
        for a in np.radians(np.linspace(5, 85, 17)):
            for y in np.linspace(0.05, 3.0, 25):
                at = (20.0 - 4.0 * math.cos(a), y, 4.0 - 4.0 * math.sin(a))
                worst = max(worst, np.sqrt(((p - at) ** 2).sum(axis=1).min()) - 3.0)
        self.assertLess(worst, 0.04)

    def test_pencil_overthickness_runs_in_the_middle_of_a_rounded_corner(self):
        with self.assertRaises(surface.SurfaceError):
            path(foot(), "pencil")  # (the ball of 3 mm rolls through the round of 4)
        moves, _ups = path(foot(), "pencil", thick=2.0)
        p = along(level(moves))
        self.assertGreater(p[:, 1].max() - p[:, 1].min(), 29.0)
        # the ball's middle 1 mm from the round's, 45 degrees down to the corner
        self.assertLess(np.abs(p[:, 0] - (20.0 - math.sqrt(0.5))).max(), 0.05)
        self.assertLess(np.abs(p[:, 2] - (4.0 - math.sqrt(0.5) - 3.0)).max(), 0.05)

    def test_pencil_says_when_there_is_no_corner(self):
        plate = mesh([[(0, 0, 0), (30, 0, 0), (30, 30, 0), (0, 30, 0)]])
        with self.assertRaises(surface.SurfaceError) as caught:
            path(plate, "pencil")
        self.assertIn("no inner corner", str(caught.exception))

    def test_too_many_passes_are_refused(self):
        with self.assertRaises(surface.SurfaceError) as caught:
            path(step(), "spiral", stepover=0.00001)
        self.assertIn("bigger Stepover", str(caught.exception))


def options(kind, tool="ball", **more):
    given = {"tool": core.make_tool(tool, 6.0)}
    given.update(more)
    return core.op_options(kind, given)


def plan(kind, given, **env):
    h = {"clearance": 15.0, "retract": 10.0, "feed": 5.0, "top": 0.0, "bottom": -20.0}
    env = dict({"heights": h, "parts": [{"base": {}}], "stock": [0, 0, -20, 60, 50, 1.0]}, **env)
    return core.engine_plan(kind, given, env)


class Options(unittest.TestCase):
    def test_what_the_path_is_made_from(self):
        given = options("spiral", passes={"stepover": 0.6}, feeds={"cutting_feed": 1200})
        part = plan("spiral", given, center=[3.0, 4.0])[0]
        spec = part["surface"]
        self.assertEqual(spec["center"], [3.0, 4.0])
        self.assertAlmostEqual(spec["feed"], 20.0)
        self.assertAlmostEqual(spec["stepover"], 0.6)
        self.assertEqual((spec["bottom"], spec["top"], spec["lift"]), (-20.0, 0.0, 5.0))
        self.assertTrue(spec["left"])  # (climb outwards: against the clock)
        self.assertIsNone(part.get("limits"))
        self.assertEqual((spec["radial"], spec["axial"]), (0.0, 0.0))  # (Stock to Leave is off)

    def test_the_cusp_height_and_the_stepover(self):
        ball = core.make_tool("ball", 6.0)
        over = core.stepover_of_cusp(ball, 0.01)
        self.assertAlmostEqual(over, 0.83 * 2 * math.sqrt(2 * 3 * 0.01 - 0.0001), 9)
        self.assertAlmostEqual(core.cusp_of(ball, over), 0.01, 9)
        given = options("scallop", passes={"cusp_height": 0.01})
        self.assertAlmostEqual(given["passes"]["stepover"], over, 9)
        self.assertIsNone(given["passes"]["cusp_height"])
        for tool, height, said in (("flat", 0.01, "ball or bull"), ("ball", 4.0, "corner radius")):
            with self.assertRaises(core.CamError) as caught:
                options("scallop", tool, passes={"cusp_height": height})
            self.assertIn(said, str(caught.exception))

    def test_values_that_cannot_be(self):
        for kind, passes, said in (
            ("scallop", {"stepover": 0.0}, "Stepover"),
            ("scallop", {"stepover": 7.0}, "Stepover"),
            ("radial", {"angular_step": 0.0}, "Angular Step"),
            ("spiral", {"inner_limit": 5.0, "outer_limit": 4.0}, "Outer Limit"),
            ("radial", {"inner_limit": -1.0}, "Inner"),
            ("pencil", {"bitangency": 0.0}, "Bitangency"),
            ("pencil", {"overthickness": -1.0}, "Overthickness"),
        ):
            found = " ".join(core.op_problems(kind, options(kind, passes=passes), {}))
            self.assertIn(said, found, (kind, passes))
        for kind in core.SURFACE_KINDS:
            self.assertEqual(core.op_problems(kind, options(kind), {}), [], kind)

    def test_the_center_is_one_point(self):
        for value in ([1, 2, 3], [[1, 2, 3]], [1, 2]):
            kept = options("radial", geometry={"center": value})["geometry"]["center"]
            self.assertEqual((len(kept), kept[0][:2]), (1, [1.0, 2.0]))
        self.assertEqual(options("radial")["geometry"]["center"], [])
        for value in ([[1, 2, 3], [4, 5, 6]], ["a", "b"], "here"):
            with self.assertRaises(core.CamError):
                options("radial", geometry={"center": value})

    def test_rest_machining_takes_from_the_finished_path(self):
        rest = {"rest": True, "rest_diameter": 12.0, "rest_corner": 6.0}
        made = plan("scallop", options("scallop", geometry=rest))[0]["limits"]
        self.assertEqual(made["rest"]["diameter"], 12.0)
        self.assertTrue(made["link"])
        self.assertIsNone(made["loops"])


if __name__ == "__main__":
    unittest.main()
