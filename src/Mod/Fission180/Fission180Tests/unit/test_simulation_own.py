# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_own.py without FreeCAD: the shared rules asked of a type's own rules."""

import types
import unittest

from fission180 import simulation_own as own
from fission180 import simulation_setup_core as score
from fission180 import simulation_studies_core as rules


class TestAnswers(unittest.TestCase):
    def setUp(self):
        self.found = dict(own._FOUND)

    def tearDown(self):
        own._FOUND.clear()
        own._FOUND.update(self.found)

    def _pretend(self, **functions):
        own._FOUND["cooling_core"] = types.SimpleNamespace(**functions)

    def test_a_types_own_rules_answer(self):
        self._pretend(refuses=lambda command: "no " + command)
        self.assertEqual(rules.refuses("electronics_cooling", "x"), "no x")

    def test_the_shared_rules_answer_the_rest(self):
        self._pretend()
        self.assertEqual(rules.refuses("static_stress", "Fission180_SimLoads"), "")
        self.assertEqual(rules.refuses("thermal", "Fission180_SimLoads"), rules.NO_FORCES)
        self.assertEqual(rules.refuses("electronics_cooling", "Fission180_SimLoads"), "")

    def test_an_item_of_ours_is_refused_elsewhere(self):
        self._pretend(FAMILIES={"cooling": "for the other study"})
        self.assertEqual(
            rules.refused_item("static_stress", "load", "cooling"), "for the other study"
        )
        self.assertEqual(rules.refused_item("electronics_cooling", "load", "cooling"), "")

    def test_stages_with_their_own_words(self):
        rows = score.stage_rows("b", "running", [("a", "First"), ("b", "Second"), ("c", "Third")])
        self.assertEqual(
            rows, [("a", "First", "done"), ("b", "Second", "running"), ("c", "Third", "waiting")]
        )


if __name__ == "__main__":
    unittest.main()
