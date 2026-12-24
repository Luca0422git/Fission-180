# SPDX-License-Identifier: LGPL-2.1-or-later
"""The curve of fission180/ai/spline_fit.py: centripetal spacing, not-a-knot ends, periodic closed ones.
The halfway places were worked out with SciPy's CubicSpline (bc_type "not-a-knot" and "periodic") over the
same parameters, 2026-12-23. Pure Python."""

import unittest

from fission180.ai import spline_fit

WAVE = [[0, 0], [7, 5], [16, 4], [22, -3], [30, 1.5], [31, 9]]
WAVE_HALFWAY = [
    [2.775536014, 2.884700843],
    [11.797744859, 5.644035172],
    [19.008960633, 0.053332025],
    [26.065260418, -2.179928739],
    [31.959100697, 5.641608859],
]
FOUR_HALFWAY = [[2.99240535, 3.254883914], [11.571398133, 5.257674758], [19.700130764, 1.233118374]]
RING = [[12, 0], [9, 8], [-2, 10], [-11, 1], [-4, -7], [6, -6]]
RING_HALFWAY = [
    [11.625312742, 4.199831018],
    [4.044705177, 10.387994652],
    [-8.124801855, 6.386634584],
    [-8.866900914, -3.813356423],
    [1.136025022, -7.515752833],
    [9.826922143, -3.472240025],
]


def value(made, t):
    """The curve at t (de Boor), a periodic one written out over two turns more."""
    p = made["degree"]
    poles, knots = made["control_points"], []
    if made["periodic"]:
        u = made["knots"]
        turn, n = u[-1] - u[0], len(u) - 1
        knots = [u[i % n] + turn * (i // n) for i in range(-3 * n, 4 * n + 1)]
        # OpenCASCADE's order: the first pole reaches from the knot 3 before the first one
        first = 3 * n - p
        knots = knots[first : first + 2 * n + 2 * p + 1]
        poles = [poles[i % n] for i in range(2 * n + p)]
    else:
        for knot, times in zip(made["knots"], made["multiplicities"]):
            knots += [knot] * times
    k = max(i for i in range(p, len(poles)) if knots[i] <= t + 1e-12)
    d = [list(poles[j + k - p]) for j in range(p + 1)]
    for r in range(1, p + 1):
        for j in range(p, r - 1, -1):
            low, high = knots[j + k - p], knots[j + 1 + k - r]
            a = (t - low) / (high - low)
            d[j] = [(1 - a) * x + a * y for x, y in zip(d[j - 1], d[j])]
    return d[p]


class TheCurve(unittest.TestCase):
    def near(self, got, wanted, places=8):
        for g, w in zip(got, wanted):
            self.assertAlmostEqual(g, w, places)

    def check(self, points, halfway, closed=False):
        made = spline_fit.through(points, closed)
        knots = made["knots"]
        for knot, point in zip(knots, points):
            self.near(value(made, knot), point)
        for a, b, wanted in zip(knots, knots[1:], halfway):
            self.near(value(made, (a + b) / 2.0), wanted)
        return made

    def test_open(self):
        made = self.check(WAVE, WAVE_HALFWAY)
        self.assertEqual(made["multiplicities"], [4, 1, 1, 1, 1, 4])
        self.check(WAVE[:4], FOUR_HALFWAY)

    def test_three_points_are_one_parabola(self):
        made = spline_fit.through(WAVE[:3])
        a, b, c = made["knots"]
        for t in (a + 0.3, b + 0.4, c - 0.2):  # (Lagrange's parabola through the three)
            shares = ((t - b) * (t - c) / ((a - b) * (a - c)), (t - a) * (t - c) / ((b - a) * (b - c)),
                      (t - a) * (t - b) / ((c - a) * (c - b)))  # fmt: skip
            wanted = [sum(s * p[k] for s, p in zip(shares, WAVE)) for k in (0, 1)]
            self.near(value(made, t), wanted)

    def test_two_points_are_a_line(self):
        made = spline_fit.through(WAVE[:2])
        self.assertEqual((made["degree"], made["control_points"]), (1, [[0, 0], [7, 5]]))

    def test_closed(self):
        made = self.check(RING, RING_HALFWAY, closed=True)
        self.assertTrue(made["periodic"])
        self.assertEqual(len(made["control_points"]), len(RING))
        again = spline_fit.through(RING + RING[:1], closed=True)  # (the first point given again)
        self.assertEqual(made, again)

    def test_backwards_is_the_same_curve(self):
        one, other = spline_fit.through(WAVE), spline_fit.through(WAVE[::-1])
        end = one["knots"][-1]
        for k in range(1, 20):
            self.near(value(one, end * k / 20.0), value(other, end * (20 - k) / 20.0))

    def test_what_makes_no_curve(self):
        for points, closed in (([[1, 1]], False), ([[0, 0], [1, 0]], True), ([[0, 0], [0, 0], [2, 1]], False)):
            with self.assertRaises(spline_fit.FitError):
                spline_fit.through(points, closed)


if __name__ == "__main__":
    unittest.main()
