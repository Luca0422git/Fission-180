# SPDX-License-Identifier: LGPL-2.1-or-later
"""Selection in an open sketch: the double-click chain and the box modifiers (no FreeCAD)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch_select_core as core  # noqa: E402


def _quadratic_chain(curves, start, tol=core.TOL):
    """chain() as it was before it looked up neighbours in a grid: every curve tested for
    each curve reached (the reference for the same keys in the same order)."""
    if start not in curves:
        return []
    kind, _ends = curves[start]
    found = [start]
    seen = {start}
    frontier = [start]
    while frontier:
        nxt = []
        for key in frontier:
            ends = curves[key][1]
            if not ends:
                continue
            for other, (other_kind, other_ends) in curves.items():
                if other in seen or other_kind != kind or not other_ends:
                    continue
                if any(core._close(a, b, tol) for a in ends for b in other_ends):
                    seen.add(other)
                    found.append(other)
                    nxt.append(other)
        frontier = nxt
    return found


RECT = {
    0: ("normal", [(0, 0), (40, 0)]),
    1: ("normal", [(40, 0), (40, 30)]),
    2: ("normal", [(40, 30), (0, 30)]),
    3: ("normal", [(0, 30), (0, 0)]),
}


class Chain(unittest.TestCase):
    def test_same_as_testing_every_curve(self):
        """Random sketches (chains, branches, duplicates, curves of other kinds, closed
        curves, end points just inside and just outside the tolerance, odd numbers): the
        same keys in the same order as testing every curve for each one reached."""
        import random

        rng = random.Random(1807)
        tol = core.TOL
        offsets = (0.0, tol * 0.5, tol, -tol, tol * 1.0000001, tol * 0.999, 3 * tol, 2 * tol)
        for case in range(300):
            spread = rng.choice((1.0, 5e-6, 1e4, 1e9, 1e12))
            spots = [
                (rng.randint(-6, 6) * spread, rng.randint(-6, 6) * spread)
                for _ in range(rng.randint(3, 25))
            ]
            curves = {}
            for i in range(rng.randint(1, 60)):
                key = rng.choice((i, -3 - i, "g%d" % i))
                kind = rng.choice(("normal", "normal", "normal", "construction", "projected"))
                if rng.random() < 0.08:
                    curves[key] = (kind, [])  # a closed curve
                    continue
                ends = []
                for _ in range(2):
                    x, y = rng.choice(spots)
                    ends.append((x + rng.choice(offsets), y + rng.choice(offsets)))
                if rng.random() < 0.03:
                    ends[1] = (float("nan"), ends[1][1])
                if rng.random() < 0.03:
                    ends[0] = (float("inf"), ends[0][1])
                curves[key] = (kind, ends)
            for start in list(curves)[:12] + ["missing"]:
                for t in (tol, 0.0, 0.25, 1e-3):
                    self.assertEqual(
                        core.chain(curves, start, t),
                        _quadratic_chain(curves, start, t),
                        (case, start, t),
                    )

    def test_a_long_outline_tests_only_neighbours(self):
        """2,000 curves in a ring (an imported outline): each curve reached is tested against
        its neighbours only (every curve was tested for each one: 1.5 s here)."""
        import math

        n = 2000
        pts = [
            (math.cos(2 * math.pi * i / n) * 100, math.sin(2 * math.pi * i / n) * 100)
            for i in range(n)
        ]
        curves = {i: ("normal", [pts[i], pts[(i + 1) % n]]) for i in range(n)}
        tests = [0]
        close = core._close

        def counted(a, b, tol):
            tests[0] += 1
            return close(a, b, tol)

        core._close = counted
        try:
            got = core.chain(curves, 0)
        finally:
            core._close = close
        self.assertEqual(sorted(got), list(range(n)))
        self.assertLess(tests[0], 10 * n, tests[0])

    def test_rectangle_from_any_edge(self):
        for start in RECT:
            self.assertEqual(sorted(core.chain(RECT, start)), [0, 1, 2, 3])

    def test_start_comes_first(self):
        self.assertEqual(core.chain(RECT, 2)[0], 2)

    def test_separate_chain_stays_out(self):
        curves = dict(RECT)
        curves[4] = ("normal", [(50, 0), (70, 0)])
        curves[5] = ("normal", [(70, 0), (70, 20)])
        self.assertEqual(sorted(core.chain(curves, 4)), [4, 5])
        self.assertEqual(sorted(core.chain(curves, 0)), [0, 1, 2, 3])

    def test_other_kind_is_not_joined(self):
        curves = dict(RECT)
        curves[6] = ("construction", [(40, 30), (50, 40)])
        self.assertEqual(sorted(core.chain(curves, 0)), [0, 1, 2, 3])
        self.assertEqual(core.chain(curves, 6), [6])

    def test_closed_curve_alone(self):
        curves = dict(RECT)
        curves[7] = ("normal", [])
        self.assertEqual(core.chain(curves, 7), [7])
        self.assertNotIn(7, core.chain(curves, 0))

    def test_branches_are_followed(self):
        curves = {
            0: ("normal", [(0, 0), (10, 0)]),
            1: ("normal", [(10, 0), (20, 0)]),
            2: ("normal", [(10, 0), (10, 10)]),
        }
        self.assertEqual(sorted(core.chain(curves, 0)), [0, 1, 2])

    def test_tolerance(self):
        curves = {0: ("normal", [(0, 0), (10, 0)]), 1: ("normal", [(10.0000001, 0), (10, 5)])}
        self.assertEqual(sorted(core.chain(curves, 0)), [0, 1])
        curves[1] = ("normal", [(10.01, 0), (10, 5)])
        self.assertEqual(core.chain(curves, 0), [0])

    def test_projected_curves_chain_among_themselves(self):
        curves = {
            0: ("normal", [(0, 0), (10, 0)]),
            -3: ("projected", [(10, 0), (10, 10)]),
            -4: ("projected", [(10, 10), (0, 10)]),
        }
        self.assertEqual(sorted(core.chain(curves, -3)), [-4, -3])
        self.assertEqual(core.chain(curves, 0), [0])

    def test_unknown_start(self):
        self.assertEqual(core.chain(RECT, 99), [])


class Box(unittest.TestCase):
    def test_plans(self):
        self.assertEqual(core.box_plan(False, False), "replace")
        self.assertEqual(core.box_plan(True, False), "add")
        self.assertEqual(core.box_plan(False, True), "toggle")
        self.assertEqual(core.box_plan(True, True), "toggle")

    def test_toggled(self):
        self.assertEqual(core.toggled(["Edge1", "Edge2"], ["Edge2", "Edge3"]), ["Edge1", "Edge3"])
        self.assertEqual(core.toggled([], ["Edge1"]), ["Edge1"])
        self.assertEqual(core.toggled(["Edge1"], []), ["Edge1"])


if __name__ == "__main__":
    unittest.main()
