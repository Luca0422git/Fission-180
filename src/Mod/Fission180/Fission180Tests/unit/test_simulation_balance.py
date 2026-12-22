# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_balance: what was asked held against what the constraints took (pure Python; the
sums from a design are in headless/sim_depth.py)."""

import unittest

from fission180 import simulation_balance as sb


def row(force, moment=(0, 0, 0), own=0.0):
    return {"label": "L", "force": list(force), "moment": list(moment), "own_moment": own}


def part(force, moment=(0, 0, 0)):
    return {"F": {"force": list(force), "moment": list(moment)}}


class Compare(unittest.TestCase):
    def test_all_of_it_arrived(self):
        # 100 N down at x 50: the wall gives 100 N up and turns it back by 5000 N mm
        found = sb.compare([row((0, 0, -100), (0, 5000, 0))], part((0, 0, 100), (0, -5000, 0)), 50)
        self.assertTrue(found["ok"])
        self.assertEqual(sb.sentence(found), "")
        self.assertEqual(sb.sentence(None), "")

    def test_a_coarse_mesh_is_no_alarm(self):
        found = sb.compare([row((0, 0, -100))], part((0, 0, 99)), 50)
        self.assertTrue(found["ok"])

    def test_part_of_it_is_missing(self):
        found = sb.compare([row((0, 0, -200))], part((0, 0, 160)), 50)
        self.assertFalse(found["ok"])
        self.assertIn("carries 160 N of the 200 N", sb.sentence(found))
        self.assertIn("lbf of the 44.96 lbf", sb.sentence(found, "lbf", 4.4482216))

    def test_only_the_turning_is_missing(self):
        found = sb.compare([row((0, 0, -100), (0, 5000, 0))], part((0, 0, 100)), 50)
        self.assertFalse(found["ok"])
        self.assertIn("turning", sb.sentence(found))

    def test_a_moment_alone(self):
        asked = [row((0, 0, 0), (0, 0, 500), 500.0)]
        self.assertTrue(sb.compare(asked, part((0, 0, 0), (0, 0, -499)), 50)["ok"])
        self.assertFalse(sb.compare(asked, part((0, 0, 0)), 50)["ok"])

    def test_nothing_holds_it(self):
        pulled = [row((-100, 0, 0)), row((100, 0, 0))]
        self.assertTrue(sb.compare(pulled, {}, 50, True)["ok"])
        found = sb.compare(pulled + [row((30, 0, 0))], {}, 50, True)
        self.assertIn("30 N is left over (X 30, Y 0, Z 0)", sb.sentence(found))
        turned = [row((0, -100, 0)), row((0, 100, 0), (0, 0, 5000))]
        self.assertIn("still turn the model", sb.sentence(sb.compare(turned, {}, 50, True)))

    def test_no_loads_at_all(self):
        self.assertTrue(sb.compare([], part((0, 0, 0)), 50)["ok"])


if __name__ == "__main__":
    unittest.main()
