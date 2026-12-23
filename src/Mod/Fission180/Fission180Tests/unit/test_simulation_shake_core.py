# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of a shaking part (fission180/simulation_shake_core.py) without FreeCAD: one mass on a
spring with a damper, circles and ellipses, the words."""

import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_shake_core as shake  # noqa: E402
from fission180 import simulation_studies_core as rules  # noqa: E402


class OneMass(unittest.TestCase):
    """2 t on a spring that swings at 10 Hz, pushed by 1000 N along X."""

    def setUp(self):
        self.w = 2 * math.pi * 10
        self.shape = np.array([[[1 / math.sqrt(2.0), 0.0, 0.0]]])  # (its mass is 1)
        self.push = [1000.0 / math.sqrt(2.0)]
        self.rest = np.array([[1000.0 / (2.0 * self.w**2), 0.0, 0.0]])

    def test_magnification(self):
        for r in (0.0, 0.5, 1.0, 3.0):
            u = shake.swing(self.shape, self.push, self.rest, 10 * r, [10.0], 0.05)
            formula = 1 / math.sqrt((1 - r * r) ** 2 + (0.1 * r) ** 2)
            self.assertAlmostEqual(shake.reach(u)[0] / self.rest[0, 0], formula, places=9)

    def test_what_the_modes_left_out(self):
        # (another spring as soft, whose own vibration is far above, is there at its rest)
        u = shake.swing(self.shape, self.push, 2 * self.rest, 1e-6, [10.0], 0.05)
        self.assertAlmostEqual(shake.reach(u)[0], 2 * self.rest[0, 0], places=9)


class Swings(unittest.TestCase):
    def test_reach(self):
        line = np.array([[3.0, 4.0, 0.0]], dtype=complex)
        circle = np.array([[2.0, 2.0j, 0.0]])
        ellipse = np.array([[2.0, 1.0j, 0.0]]) * np.exp(0.7j)
        self.assertAlmostEqual(shake.reach(line)[0], 5.0)
        self.assertAlmostEqual(shake.reach(circle)[0], 2.0)
        self.assertAlmostEqual(shake.reach(ellipse)[0], 2.0)
        self.assertAlmostEqual(abs(shake.moment_of(ellipse)[0][0]), 2.0)

    def test_stress(self):
        pull = np.array([[10.0, 0, 0, 0, 0, 0]], dtype=complex)
        self.assertAlmostEqual(shake.highest_stress(pull)[0], 10.0)
        # a pull and a shear a quarter of a swing apart are never both at their largest
        apart = np.array([[10.0, 0, 0, 10.0j, 0, 0]])
        self.assertAlmostEqual(shake.highest_stress(apart)[0], 10 * math.sqrt(3), places=6)

    def test_curve_places(self):
        found = shake.curve_places([100.0, 400.0], 50.0, 0.02)
        self.assertEqual(found, sorted(found))
        self.assertEqual((found[0], found[-1]), (0.0, 400.0))
        self.assertTrue({50.0, 100.0} <= set(found))


class Words(unittest.TestCase):
    def done(self, **more):
        return dict(
            {"hz": 50.0, "damping": 0.02, "most": 0.12, "rest": 0.03, "stress": 20.0, "safety": 10.0,
             "nearest": 200.0}, **more)  # fmt: skip

    def test_sentences(self):
        said = " ".join(shake.sentences(self.done()))
        self.assertIn("At 50 Hz the part swings up to 0.12 mm to each side, 4 times as far", said)
        self.assertIn("200 Hz, 75 % away", said)
        self.assertNotIn("TAKE CARE", said)
        self.assertIn("TAKE CARE", " ".join(shake.sentences(self.done(nearest=52.0))))
        self.assertIn("0.00472 in", shake.sentences(self.done(), "in", 1 / 25.4)[0])
        self.assertEqual(shake.state(self.done()), "above")
        self.assertEqual(shake.state(self.done(nearest=52.0)), "meets")
        self.assertEqual(shake.state(self.done(safety=0.5)), "below")

    def test_settings(self):
        found = core.settings({"shake_by": "magic", "damping": 0.0, "shake_direction": [0, 0, 0]})
        self.assertEqual((found["shake_by"], found["damping"]), ("loads", 0.01))
        self.assertEqual(found["shake_direction"], [0.0, 0.0, 1.0])
        self.assertTrue(rules.needs_holding("modal", {"shake": True}))
        self.assertFalse(rules.needs_holding("modal", {}))

    def test_result_sets(self):
        self.assertEqual(rules.set_order(["m1", "s1", "s0", "2:m1", "2:s0"]), ["s0", "s1", "m1", "2:s0", "2:m1"])
        self.assertEqual(rules.shown_kind("modal", "2:s1"), rules.SHAKE)
        self.assertEqual(rules.shown_kind("modal", "m1"), "modal")


if __name__ == "__main__":
    unittest.main()
