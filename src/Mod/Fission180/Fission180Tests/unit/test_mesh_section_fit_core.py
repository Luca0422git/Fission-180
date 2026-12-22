# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fit Curves to Mesh Section: the maths, on shapes whose numbers are known."""

import math
import unittest

import numpy as np

from fission180 import mesh_section_fit_core as core


def arc(cx, cy, r, a0, a1, steps):
    t = np.radians(np.linspace(a0, a1, steps + 1))
    return [(cx + r * math.cos(u), cy + r * math.sin(u)) for u in t]


def section(points, closed=True):
    return {"points": np.array(points, dtype=float), "closed": closed, "ids": []}


def rounded(w, h, r, steps=6):
    """A w x h rectangle with corners of radius r, from (0, 0)."""
    return (
        arc(w - r, r, r, -90, 0, steps)
        + arc(w - r, h - r, r, 0, 90, steps)
        + arc(r, h - r, r, 90, 180, steps)
        + arc(r, r, r, 180, 270, steps)
    )


def noisy(points, sigma, spacing, seed=1):
    pts = np.array(points, dtype=float)
    ring = np.vstack([pts, pts[:1]])
    total = np.hypot(*np.diff(ring, axis=0).T).sum()
    even = core.even(pts, int(total / spacing), closed=True)
    return even + np.random.default_rng(seed).normal(0, sigma, even.shape)


class Sections(unittest.TestCase):
    def test_steps_in_any_order_and_direction_become_one_line(self):
        square = [(0, 0), (10, 0), (10, 5), (0, 5)]
        steps = [(3, square[3], square[0]), (0, square[1], square[0])]
        steps += [(2, square[2], square[3]), (1, square[1], square[2]), (9, (20, 0), (30, 0))]
        found = sorted(core.sections(steps), key=lambda s: -len(s["ids"]))
        self.assertEqual(len(found), 2)
        self.assertTrue(found[0]["closed"])
        self.assertEqual(sorted(found[0]["ids"]), [0, 1, 2, 3])
        self.assertAlmostEqual(core.length(found[0]), 30.0)
        self.assertFalse(found[1]["closed"])

    def test_piece_goes_the_short_way_unless_told(self):
        s = section([(0, 0), (10, 0), (10, 5), (0, 5)])
        # spots: 5 = middle of the bottom, 27.5 = middle of the left side
        short = core.piece(s, 5.0, 27.5)
        self.assertEqual([tuple(p) for p in short], [(5.0, 0.0), (0.0, 0.0), (0.0, 2.5)])
        far = core.piece(s, 5.0, 27.5, far=True)
        self.assertEqual(
            [tuple(p) for p in far], [(5.0, 0.0), (10.0, 0.0), (10.0, 5.0), (0.0, 5.0), (0.0, 2.5)]
        )
        self.assertEqual(core.nearest(s, (4.0, -1.0)), (1.0, 4.0))
        self.assertEqual(core.corners(s), [0.0, 10.0, 15.0, 25.0])


class OneCurve(unittest.TestCase):
    def test_circle_of_twelve_sides_has_the_radius_of_its_corners(self):
        c = core.fit_circle(arc(3, -2, 7, 0, 330, 11))
        self.assertAlmostEqual(c["radius"], 7.0, places=9)
        self.assertAlmostEqual(c["center"][0], 3.0, places=9)

    def test_arc_and_line(self):
        a = core.fit_arc(arc(1, 1, 4, 20, 110, 7))
        self.assertAlmostEqual(a["radius"], 4.0, places=8)
        self.assertAlmostEqual(math.dist(a["center"], (1, 1)), 0.0, places=8)
        line = core.fit_line([(0, 0.1), (5, -0.1), (10, 0.1), (15, -0.1), (20, 0.1)])
        self.assertAlmostEqual(line["a"][1], line["b"][1], places=1)
        with self.assertRaises(core.FitError):
            core.fit_arc([(0, 0), (5, 0), (10, 0)])

    def test_ellipse(self):
        t = np.linspace(0, 2 * math.pi, 41)[:-1]
        turn = math.radians(30)
        x, y = 8 * np.cos(t), 3 * np.sin(t)
        pts = np.column_stack(
            [5 + x * math.cos(turn) - y * math.sin(turn), 2 + x * math.sin(turn) + y * math.cos(turn)]
        )
        e = core.fit_ellipse(pts)
        self.assertAlmostEqual(e["major"], 8.0, places=6)
        self.assertAlmostEqual(e["minor"], 3.0, places=6)
        self.assertAlmostEqual(math.degrees(e["angle"]), 30.0, places=4)
        self.assertLess(core.deviation([e], pts, True), 0.1)

    def test_splines_stay_within_the_tolerance_with_few_points(self):
        t = np.linspace(0, 2 * math.pi, 121)[:-1]
        r = 20 + 3 * np.cos(3 * t)
        blob = np.column_stack([r * np.cos(t), r * np.sin(t)])
        s = core.fit_spline(blob, True, 0.05)
        self.assertLessEqual(core.deviation([s], blob, True), 0.05)
        self.assertLess(len(s["poles"]), 35)
        wave = np.column_stack([np.linspace(0, 30, 80), 4 * np.sin(np.linspace(0, 6, 80))])
        s = core.fit_spline(wave, False, 0.05)
        self.assertLessEqual(core.deviation([s], wave), 0.05)
        self.assertEqual(s["poles"][0], tuple(wave[0]))
        self.assertAlmostEqual(math.dist(s["poles"][-1], wave[-1]), 0.0, places=9)


class Outline(unittest.TestCase):
    def kinds(self, curves):
        return sorted(c["kind"] for c in curves)

    def test_a_rectangle_is_four_lines_with_its_own_corners(self):
        curves, joints = core.outline(section([(0, 0), (40, 0), (40, 25), (0, 25)]), 0.05)
        self.assertEqual(self.kinds(curves), ["line"] * 4)
        self.assertEqual(joints, ["corner"] * 4)
        got = sorted((round(c["a"][0], 6), round(c["a"][1], 6)) for c in curves)
        self.assertEqual(got, [(0, 0), (0, 25), (40, 0), (40, 25)])

    def test_rounded_rectangle_is_four_lines_and_four_arcs_of_its_radius(self):
        s = section(rounded(60, 40, 8))
        for shift in (0, 3, 11):  # wherever the section happens to start
            s2 = section(np.roll(s["points"], shift, axis=0))
            curves, joints = core.outline(s2, 0.06)
            self.assertEqual(self.kinds(curves), ["arc"] * 4 + ["line"] * 4)
            self.assertEqual(set(joints), {"smooth"})
            for c in curves:
                if c["kind"] == "arc":
                    self.assertAlmostEqual(c["radius"], 8.0, places=3)

    def test_a_hexagon_stays_a_hexagon_and_a_ring_is_one_circle(self):
        self.assertEqual(
            self.kinds(core.outline(section(arc(0, 0, 10, 0, 300, 5)), 0.02)[0]), ["line"] * 6
        )
        curves, _j = core.outline(section(arc(4, 5, 10, 0, 345, 23)), 0.02)
        self.assertEqual(self.kinds(curves), ["circle"])
        self.assertAlmostEqual(curves[0]["radius"], 10.0, places=6)

    def test_a_small_notch_in_a_long_side_is_not_passed_over(self):
        pts = [(0, 0), (100, 0), (100, 30), (51, 30), (51, 29), (50, 29), (50, 30), (0, 30)]
        curves, _j = core.outline(section(pts), 0.2)
        self.assertEqual(len(curves), 8)

    def test_a_noisy_scan_gives_the_same_eight_curves(self):
        s = section(noisy(rounded(60, 40, 8, 24), 0.05, 0.4))
        self.assertAlmostEqual(core.noise(s), 0.05, delta=0.015)
        tol = core.usual_tolerance(s)
        self.assertTrue(0.15 <= tol <= 0.35, tol)
        curves, _j = core.outline(s, tol)
        self.assertEqual(self.kinds(curves), ["arc"] * 4 + ["line"] * 4)
        for c in curves:
            if c["kind"] == "arc":
                self.assertAlmostEqual(c["radius"], 8.0, delta=0.5)

    def test_a_soft_outline_keeps_to_the_tolerance_when_joined(self):
        t = np.linspace(0, 2 * math.pi, 900)[:-1]
        r = 80 + 12 * np.cos(2 * t) + 4 * np.sin(5 * t)
        s = section(np.column_stack([1.2 * r * np.cos(t), 0.7 * r * np.sin(t)]))
        for tol in (0.2, 0.3, 0.6):
            curves, _j = core.outline(s, tol)
            self.assertLessEqual(core.deviation(curves, s["points"], True), 1.06 * tol)
            self.assertLess(len(curves), 40)

    def test_neighbours_meet_in_one_point(self):
        for s in (section(rounded(60, 40, 8)), section(noisy(rounded(30, 20, 5, 20), 0.03, 0.3))):
            curves, _j = core.outline(s, core.usual_tolerance(s))
            for one, two in zip(curves, curves[1:] + curves[:1]):
                self.assertLess(math.dist(one["b"], two["a"]), 1e-9)

    def test_pieces_picked_one_by_one_are_joined_where_they_end_together(self):
        side = {"points": [(8, 0), (52, 0)], "kind": core.LINE, "first": 1, "last": 2}
        bend = {"points": arc(52, 8, 8, -90, 0, 6), "kind": core.ARC, "first": 2, "last": 3}
        curve = {"points": [(60, 8), (61, 15), (60, 32)], "kind": core.SPLINE, "first": 3, "last": 4}
        curves, joints = core.connect([side, bend, curve], 0.05)
        self.assertEqual([(i, a, j, b) for i, a, j, b, _s in joints], [(0, "b", 1, "a"), (1, "b", 2, "a")])
        self.assertTrue(joints[0][4])
        self.assertLess(math.dist(curves[0]["b"], curves[1]["a"]), 1e-9)
        self.assertLess(math.dist(curves[1]["b"], curves[2]["poles"][0]), 1e-9)
        self.assertAlmostEqual(curves[1]["radius"], 8.0, places=4)

    def test_open_section(self):
        s = section([(0, 0), (20, 0)] + arc(20, 5, 5, -90, 0, 6)[1:] + [(25, 30)], closed=False)
        curves, joints = core.outline(s, 0.03)
        self.assertEqual([c["kind"] for c in curves], ["line", "arc", "line"])
        self.assertEqual(joints, ["smooth", "smooth", None])


if __name__ == "__main__":
    unittest.main()
