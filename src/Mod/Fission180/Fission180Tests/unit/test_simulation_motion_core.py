# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the event studies: what drives parts, their curves, which can meet."""

import math
import unittest

from fission180 import simulation_core as core
from fission180 import simulation_motion_core as motion
from fission180 import simulation_nonlinear_core as nl
from fission180 import simulation_studies_core as rules


class TestItems(unittest.TestCase):
    def test_what_belongs_where(self):
        def no(kind, category, item):
            return rules.refused_item(kind, category, core.kind_info(category, item).get("family"), item)

        self.assertIn("event studies", no("static_stress", "constraint", "prescribed_translation"))
        self.assertIn("event studies", no("nonlinear_static", "constraint", "prescribed_rotation"))
        self.assertIn("Event Simulation", no("quasi_static", "load", "linear_velocity"))
        self.assertIn("Prescribed Translation", no("event", "constraint", "displacement"))
        self.assertIn("bolt", no("event", "constraint", "bolt_connector"))
        for kind in motion.MOVING:
            self.assertEqual(no(kind, "constraint", "prescribed_translation"), "")
            self.assertEqual(no(kind, "constraint", "fixed"), "")
            self.assertEqual(no(kind, "load", "pressure"), "")
        self.assertEqual(no("event", "load", "angular_velocity"), "")
        self.assertEqual(no("static_stress", "constraint", "displacement"), "")

    def test_values_are_checked_and_named(self):
        def wrong(category, kind, **opts):
            return core.check(category, kind, opts, [("bodies", None)])

        self.assertTrue(wrong("constraint", "prescribed_translation", x=None))
        self.assertTrue(wrong("constraint", "prescribed_translation", x=float("nan")))
        self.assertTrue(wrong("constraint", "prescribed_translation", x=1.0, by="magic"))
        self.assertEqual(wrong("constraint", "prescribed_translation", x=0.0), [])
        self.assertTrue(wrong("constraint", "prescribed_rotation", axis=[0, 0, 0]))
        self.assertTrue(wrong("constraint", "prescribed_rotation", point=[1, 2]))
        self.assertTrue(wrong("load", "linear_velocity", vector=[0, 0, 0]))
        self.assertTrue(wrong("load", "angular_velocity", velocity=0.0))
        text = core.describe("constraint", "prescribed_translation", {"x": None, "z": -10.0})
        self.assertEqual(text, "Prescribed Translation (Z -10 mm)")


class TestCurves(unittest.TestCase):
    def test_steps_come_from_the_curves(self):
        self.assertEqual(motion.last_step([]), 1.0)
        self.assertEqual(motion.last_step([[[0, 0], [1, 1], [2, 0.5]]]), 2.0)
        self.assertEqual(motion.last_step([[[0, 0], [2.4, 1]]]), 3.0)
        self.assertEqual(motion.last_step([[[0, 0], [500, 1]]]), motion.MOST_STEPS)

    def test_what_has_no_curve(self):
        self.assertEqual(motion.default_curve(motion.QUASI, 3.0, "load"), nl.RAMP)
        self.assertEqual(motion.default_curve(motion.EVENT, 0.002, "load")[0], (0.0, 1.0))
        self.assertEqual(motion.default_curve(motion.EVENT, 0.002, "angle"), ((0.0, 0.0), (0.002, 1.0)))

    def test_the_way_of_a_speed(self):
        # full speed for half a millisecond, then down to nothing: 0.75 ms x the speed
        way = motion.way(((0.0, 1.0), (0.0005, 1.0), (0.001, 0.0)), 0.001)
        self.assertAlmostEqual(way[-1][1], 0.00075, 12)
        self.assertAlmostEqual(nl.share_at(way, 0.0005), 0.0005, 12)
        # (half way down the slope: 0.5 ms + 0.25 ms - the 1/8 that is missing)
        self.assertAlmostEqual(nl.share_at(way, 0.00075), 0.0006875, 9)
        level = motion.way(((0.0, 1.0), (1.0, 1.0)), 1.0)
        self.assertEqual(level, ((0.0, 0.0), (1.0, 1.0)))

    def test_wrong_curves(self):
        self.assertEqual(motion.curve_problem(motion.QUASI, [[0, 0], [3, 1]], 1.0), "")
        self.assertIn("steps", motion.curve_problem(motion.QUASI, [[0, 0], [30, 1]], 1.0))
        self.assertIn("after the study ends", motion.curve_problem(motion.EVENT, [[2, 0], [3, 1]], 1.0))


class TestMeeting(unittest.TestCase):
    def test_pairs(self):
        made = motion.pair_type(None, 0.3, True)
        self.assertEqual(made, {"type": "separation", "friction": 0.3})
        self.assertEqual(motion.pair_type({"type": "bonded"}, 0.3, True)["type"], "bonded")
        # (bodies apart cannot be glued: they meet)
        self.assertEqual(motion.pair_type({"type": "bonded"}, 0.3, False)["type"], "separation")
        self.assertEqual(motion.pair_type({"type": "no_contact"}, 0.3, True)["type"], "no_contact")
        own = motion.pair_type({"type": "separation", "friction": 0.0}, 0.3, True)
        self.assertEqual(own["friction"], 0.0)

    def test_the_rigid_side_is_never_kept_out(self):
        text = "\n".join(
            motion.contact_cards(
                1, ([(1, 1)], [(2, 2)]), [1000.0], [1.0, 2.0], 0.2, (True, False), motion.QUASI
            )
        )
        self.assertIn("SFS1,SFM1", text)
        self.assertIn("*SURFACE,NAME=SFS1,TYPE=ELEMENT\n2,S2", text)
        self.assertIn("2500,%g" % motion.PULL[motion.QUASI], text)

    def test_nodes_are_kept_out_of_what_is_named(self):
        # (bodies that lie on each other: the nodes of all their faces, the rims are no target)
        sides, targets = ([(1, 1), (1, 2)], [(2, 2), (2, 3)]), ([(1, 1)], [(2, 2)])
        lines = motion.contact_cards(1, sides, [1e3, 1e3], [1.0, 2.0], 0.0, (False, False), motion.QUASI, targets)
        text = "\n".join(lines)
        self.assertIn("\nSFS1,SFMT1\n", text)
        self.assertIn("\nSFM1,SFST1", text)
        self.assertIn("*SURFACE,NAME=SFMT1,TYPE=ELEMENT\n2,S2\n*SURFACE,NAME=SFST1,TYPE=ELEMENT\n1,S1\n*SURFACE I", text)

    def test_what_comes_near(self):
        box = motion.swept((0, 0, 0, 1, 1, 1), [(0, 5), (0, 0), (0, 0)], 0.1)
        self.assertTrue(motion.boxes_meet(box, (5.5, 0, 0, 6.05, 1, 1)))
        self.assertFalse(motion.boxes_meet(box, (6.2, 0, 0, 7, 1, 1)))

    def test_a_drop(self):
        self.assertAlmostEqual(motion.drop(1000.0), 4428.7, 1)
        self.assertEqual(motion.drop(0.0), 0.0)
        self.assertTrue(math.isfinite(motion.drop(1e9)))


if __name__ == "__main__":
    unittest.main()
