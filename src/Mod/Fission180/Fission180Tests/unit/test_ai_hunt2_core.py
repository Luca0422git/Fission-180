# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI bug hunt's second round, its pure parts (no FreeCAD): the sentence for a joint driven
past its limit (Drive Joints' note and drive_joint's answer), a symmetric tolerance given with
a minus, the answer's words for an operation chosen by itself, step rules 3 (a given
operation acts on the body it goes into), one reason once for many elements. The calls
themselves: Fission180Tests/headless/ai_hunt2_check.py."""

import os
import sys
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, MODULE)

from fission180 import drawing_dims_core as dc  # noqa: E402
from fission180 import joints_core  # noqa: E402
from fission180.ai.ops import selectors, step_rules  # noqa: E402


class PastLimit(unittest.TestCase):
    def test_past_the_maximum_says_where_it_stops(self):
        said = joints_core.past_limit(120, {"min": None, "max": 45}, "degrees")
        self.assertEqual(said, "120 degrees is past the joint's Maximum limit (45 degrees): it stops there.")

    def test_past_the_minimum(self):
        said = joints_core.past_limit(-12.5, {"min": -10, "max": 10}, "mm")
        self.assertIn("Minimum limit (-10 mm)", said)

    def test_inside_or_no_limits_says_nothing(self):
        self.assertEqual(joints_core.past_limit(30, {"min": -90, "max": 45}, "degrees"), "")
        self.assertEqual(joints_core.past_limit(45, {"min": -90, "max": 45}, "degrees"), "")
        # (no limits: whole turns are kept, a linked gear follows; nothing to say)
        self.assertEqual(joints_core.past_limit(99999, {"min": None, "max": None}, "degrees"), "")
        self.assertEqual(joints_core.past_limit(None, {"min": 0, "max": 1}, "mm"), "")

    def test_swapped_limits_are_taken_in_order_as_clamp_does(self):
        self.assertIn("Maximum limit (45", joints_core.past_limit(50, {"min": 45, "max": -90}, "degrees"))
        self.assertEqual(joints_core.clamp(50, 45, -90), 45.0)


class SymmetricTolerance(unittest.TestCase):
    def test_a_minus_is_refused_with_the_fix(self):
        said = dc.validate({"tolerance": "Symmetric", "upper": -0.1})
        self.assertIn("same size both ways", said)
        self.assertIn("0.1 gives ±0.1", said)

    def test_a_plus_is_fine(self):
        self.assertEqual(dc.validate({"tolerance": "Symmetric", "upper": 0.1}), "")
        self.assertIn("±", dc.texts(40.0, data={"tolerance": "Symmetric", "upper": 0.1})["main"])


class OperationChosen(unittest.TestCase):
    def test_the_answer_names_the_operation_and_the_body(self):
        self.assertEqual(
            step_rules.chosen("cut", ["Base"]),
            "Operation chosen by itself: Cut from Base (most of it is inside Base; give "
            "operation to choose another).",
        )
        self.assertIn("Join to Base and Lid", step_rules.chosen("join", ["Base", "Lid"]))
        self.assertIn("New Body (it touches no body", step_rules.chosen("new_body", []))

    def test_rules_3_a_given_operation_acts_on_the_body_it_goes_into(self):
        self.assertGreaterEqual(step_rules.RULES, step_rules.PICKED_INTO)
        for operation in ("join", "cut", "intersect"):
            self.assertTrue(step_rules.picked_into({"rules": 3, "operation": operation}))
            self.assertFalse(step_rules.picked_into({"rules": 2, "operation": operation}))
        for operation in ("auto", "new_body", "new_component"):
            self.assertFalse(step_rules.picked_into({"rules": 3, "operation": operation}))
        self.assertFalse(step_rules.picked_into({"operation": "cut"}))  # (rules 1)


class OneReasonOnce(unittest.TestCase):
    def test_many_elements_one_reason(self):
        said = selectors.grouped_reasons([("Edge%d" % i, "it uses the sketch") for i in range(1, 7)])
        self.assertEqual(said, "Edge1, Edge2, Edge3 and 3 more: it uses the sketch")

    def test_reasons_in_the_order_met(self):
        said = selectors.grouped_reasons([("Edge1", "a"), ("Edge2", "b"), ("Edge3", "a")])
        self.assertEqual(said, "Edge1, Edge3: a; Edge2: b")

    def test_at_most_four_reasons(self):
        said = selectors.grouped_reasons([("Edge%d" % i, "r%d" % i) for i in range(6)])
        self.assertTrue(said.endswith("2 more with other reasons"), said)


if __name__ == "__main__":
    unittest.main()
