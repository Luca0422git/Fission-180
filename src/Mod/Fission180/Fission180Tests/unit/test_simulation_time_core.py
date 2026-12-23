# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time's rules (fission180/simulation_time_core.py) without FreeCAD."""

import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_studies_core as rules  # noqa: E402
from fission180 import simulation_time_core as time_core  # noqa: E402


class Times(unittest.TestCase):
    def test_words(self):
        for seconds, said in (
            (0, "0 s"),
            (0.25, "0.25 s"),
            (45, "45 s"),
            (59.99, "1 min"),
            (130, "2 min 10 s"),
            (3600, "1 h"),
            (3900, "1 h 5 min"),
            (86400, "1 day"),
            (3 * 86400 + 4 * 3600, "3 days 4 h"),
        ):
            self.assertEqual(time_core.time_text(seconds), said)

    def test_unit_typed_in(self):
        for seconds, unit in ((600, "min"), (90, "min"), (45, "s"), (7200, "h"), (0.5, "s"), (100, "s")):
            self.assertEqual(time_core.unit_for(seconds)[0], unit, seconds)

    def test_moments(self):
        opts = core.settings({"duration": 10.0, "moments": 4})
        self.assertEqual(time_core.moments(opts), [0, 2.5, 5, 7.5, 10])
        self.assertEqual(core.settings({"moments": 100000})["moments"], 100)
        self.assertEqual(core.settings({"duration": -5.0})["duration"], 0.01)
        self.assertEqual(core.settings({"start_temperature": -400.0})["start_temperature"], -273.15)


class Reaching(unittest.TestCase):
    def setUp(self):
        self.times = np.linspace(0, 10, 21)
        # warming to 100 with time constants of 2 and 5 s, one place already hot
        self.values = np.column_stack(
            [100 - 80 * np.exp(-self.times / 2), 100 - 80 * np.exp(-self.times / 5), 0 * self.times + 100]
        )

    def test_when(self):
        found = time_core.reach_times(self.times, self.values, 60.0)
        self.assertAlmostEqual(found[0], 2 * math.log(2), delta=0.01)
        self.assertAlmostEqual(found[1], 5 * math.log(2), delta=0.01)
        self.assertTrue(np.isnan(time_core.reach_times(self.times, self.values, 99.0)[1]))
        self.assertEqual(time_core.reach_times(self.times, self.values, 20.0)[0], 0.0)

    def test_the_whole_part(self):
        found = time_core.reached(self.times, self.values, 60.0)
        self.assertEqual(found["first"], 0.0)
        self.assertAlmostEqual(found["everywhere"], 5 * math.log(2), delta=0.01)
        said = time_core.reached_sentence(found, 60.0)
        self.assertIn("60 °C at once, all of it after 3.47 s", said)
        self.assertIn("not all of it", time_core.reached_sentence(
            time_core.reached(self.times, self.values, 95.0), 95.0))
        cold = time_core.reached(self.times, self.values[:, :2], 150.0)
        self.assertIn("does not reach 150 °C in 10 s", time_core.reached_sentence(cold, 150.0))
        self.assertIn("°F", time_core.reached_sentence(cold, 150.0, "°F"))

    def test_between_moments(self):
        at = time_core.at_time(self.times, self.values, 1.23)
        self.assertAlmostEqual(at[0], 100 - 80 * math.exp(-0.615), delta=0.05)
        self.assertEqual(at[2], 100.0)
        # never beyond the points it goes through
        step = np.array([[0.0], [0.0], [1.0], [1.0]])
        for t in np.linspace(0, 3, 50):
            self.assertTrue(0 <= time_core.at_time([0, 1, 2, 3], step, t)[0] <= 1)

    def test_cooling_and_two_moments(self):
        found = time_core.reached([0, 1], [[100.0], [0.0]], 50.0)
        self.assertAlmostEqual(found["first"], 0.5, places=6)
        self.assertFalse(found["rising"])


class Settling(unittest.TestCase):
    def test_slowing_down(self):
        times = np.linspace(0, 10, 21)
        found = time_core.settling(times, 80 * np.exp(-times / 5)[:, None])
        self.assertFalse(found["settled"])
        self.assertAlmostEqual(found["after"], 5 * math.log(100), delta=0.5)
        self.assertLess(found["rate"], 0)
        found = time_core.settling(times, 80 * np.exp(-times)[:, None])
        self.assertTrue(found["settled"])
        self.assertAlmostEqual(found["after"], math.log(100), delta=0.51)

    def test_never(self):
        times = np.linspace(0, 10, 11)
        found = time_core.settling(times, (3 * times)[:, None])
        self.assertEqual((found["settled"], found["after"]), (False, None))
        self.assertTrue(time_core.settling(times, 0 * times[:, None])["settled"])

    def test_beyond_what_can_be(self):
        fields = [np.array([20.0, 100.0]), np.array([15.0, 100.0]), np.array([19.9, 100.0])]
        off, until = time_core.outside(fields, 20.0, 100.0, [0, 1, 2])
        self.assertEqual((off, until), (5.0, 1))
        self.assertEqual(time_core.inside(fields[2], 20.0, 100.0).tolist(), [20.0, 100.0])
        self.assertEqual(time_core.inside(fields[1], 20.0, 100.0).tolist(), [15.0, 100.0])


class ResultSets(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(rules.mode_id(3), "m3")
        self.assertEqual(rules.moment_id(3, "2"), "2:t3")
        self.assertEqual(rules.set_parts("2:t3"), ("2", "t", 3))
        self.assertEqual(rules.set_parts("m12"), ("1", "m", 12))
        self.assertEqual(rules.set_parts("2"), ("2", "", 0))
        self.assertFalse(rules.is_set("1"))
        order = rules.set_order(["m10", "2:m1", "m2", "10:m1", "m1"])
        self.assertEqual(order, ["m1", "m2", "m10", "2:m1", "10:m1"])

    def test_materials(self):
        props = {"conductivity": 1.0, "density": 1000.0}
        self.assertEqual(rules.material_problems("thermal", "X", props), [])
        said = rules.material_problems("thermal", "X", dict(props, specific_heat=None))
        self.assertEqual(len(said), 1)
        self.assertIn("specific heat", said[0])

    def test_totals_at_every_moment(self):
        text = "".join(
            " total heat generation for set SHT1 and time  0.%d\n\n        %d.5E+00\n" % (k, k)
            for k in (1, 2)
        )
        self.assertEqual(rules.heat_totals_over(text), {"SHT1": [1.5, 2.5]})
        self.assertEqual(rules.heat_totals(text), {"SHT1": 2.5})


if __name__ == "__main__":
    unittest.main()
