# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long a hit lasts, read from its force over time (ai/impact_core.py)."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import impact_core as impact  # noqa: E402


def words(seconds):
    return "%g ms" % round(1000 * seconds, 3)


class Hits(unittest.TestCase):
    def test_a_mass_on_a_spring(self):
        """It touches for half a swing, pi sqrt(m / k): 1 kg on 100 N/mm, 9.935 ms."""
        half = math.pi * math.sqrt(1.0 / 100e3)
        rows, start, end = [], 0.001, 0.02
        for k in range(201):
            t = end * k / 200
            push = math.sin(math.pi * (t - start) / half) if start < t < start + half else 0.0
            rows.append([t, 0.0, 0.0, 450.0 * push])
        found = impact.hit(rows)
        self.assertAlmostEqual(found["touching"], half, delta=0.02 * half)
        self.assertAlmostEqual(found["from"], start, delta=end / 200)
        self.assertEqual((found["times"], found["ended"]), (1, True))
        self.assertIn("Floor is touched for", impact.said("Floor", found, words))

    def test_a_bounce(self):
        rows = [[k, 0, 0, f] for k, f in enumerate((0, 10, 0, 0, 5, 0))]
        found = impact.hit(rows)
        self.assertEqual((found["times"], found["ended"]), (2, True))
        self.assertAlmostEqual(found["touching"], (2 - 0.02) + (2 - 0.04), places=6)
        self.assertIn("2 times", impact.said("Floor", found, words))

    def test_an_event_that_is_too_short_says_so(self):
        found = impact.hit([[0, 0, 0, 0], [1, 0, 0, 5], [2, 0, 0, 9]])
        self.assertFalse(found["ended"])
        self.assertIn("event_duration", impact.said("Floor", found, words))

    def test_nothing_was_hit(self):
        self.assertIsNone(impact.hit([]))
        self.assertIsNone(impact.hit([[0, 0, 0, 0], [1, 0, 0, 0]]))

    def test_what_lies_still_after_the_hit_is_not_a_hit(self):
        """The weight of the part (far below 1 % of the hit) is not taken for the hit going on."""
        self.assertTrue(impact.hit([[0, 0, 0, 0], [1, 0, 0, 5000], [2, 0, 0, 0.3]])["ended"])

    def test_a_peak_in_the_first_instant_is_not_to_be_trusted(self):
        found = {"from": 1.0, "to": 41.0, "touching": 40.0, "times": 1, "ended": True}
        self.assertTrue(impact.sharp(found, 3.0))
        self.assertFalse(impact.sharp(found, 21.0))  # (a part that bends: the peak is in the middle)
        self.assertFalse(impact.sharp(found, None))
        self.assertFalse(impact.sharp(None, 3.0))

    def test_fewer_rows_keep_the_highest(self):
        rows = [(k, 1.0) for k in range(200)]
        rows[77] = (77, 50.0)
        kept = impact.fewer(rows, 20)
        self.assertLessEqual(len(kept), 20)
        self.assertIn((77, 50.0), kept)
        self.assertEqual((kept[0], kept[-1]), (rows[0], rows[-1]))


if __name__ == "__main__":
    unittest.main()
