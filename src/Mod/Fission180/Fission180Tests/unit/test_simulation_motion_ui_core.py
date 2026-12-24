# SPDX-License-Identifier: LGPL-2.1-or-later
"""The words and field rules of the event studies' windows (simulation_motion_ui_core)."""

import unittest

from fission180 import simulation_core as core
from fission180 import simulation_motion_core as motion
from fission180 import simulation_motion_ui_core as words
from fission180 import simulation_nonlinear_core as nl
from fission180 import simulation_setup_core as score
from fission180 import simulation_steps_core as steps_core
from fission180 import simulation_studies_core as rules

QUASI, EVENT = motion.QUASI, motion.EVENT


class Curves(unittest.TestCase):
    def test_what_happens_without_a_table_is_what_the_solver_does(self):
        self.assertEqual(words.follows(QUASI, "load"), "Evenly over step 1")
        self.assertEqual(words.follows(EVENT, "displacement"), "Evenly to the end")
        self.assertEqual(words.follows(EVENT, "velocity"), "The same from start to end")
        self.assertEqual(motion.default_curve(QUASI, 1.0, "load"), nl.RAMP)
        self.assertEqual(motion.default_curve(EVENT, 0.01, "displacement")[-1], (0.01, 1.0))
        self.assertEqual(motion.default_curve(EVENT, 0.01, "velocity")[0], (0.0, 1.0))

    def test_add_row_is_the_next_step(self):
        add = words.next_row(QUASI, 1.0)
        self.assertEqual(add([]), [0.0, 0.0])
        self.assertEqual(add([[0, 0], [1, 1]]), [2.0, 1])
        self.assertEqual(add([[0, 0], [0.5, 1]]), [1.0, 1])

    def test_add_row_stays_in_the_event(self):
        add = words.next_row(EVENT, 0.01)
        self.assertAlmostEqual(add([[0, 0], [0.005, 1]])[0], 0.0075)
        self.assertGreater(add([[0, 0], [0.01, 1]])[0], 0.01)

    def test_the_form(self):
        form = words.curve_form(QUASI, 1.0, "displacement")
        self.assertEqual([c[0] for c in form["columns"]], ["Step", "Multiplier"])
        self.assertEqual(form["problem"]([[0, 0], [1, 1], [2, 0]]), "")
        self.assertTrue(form["problem"]([[0, 0], [1, 1], [1, 0]]))
        self.assertEqual(form["end"]([[0, 0], [1, 1], [2, 0]]), 2)
        form = words.curve_form(EVENT, 0.01, "displacement")
        self.assertEqual(form["columns"][0][0], "Time (s)")
        self.assertEqual(form["end"]([[0, 0], [0.005, 1]]), 0.01)

    def test_the_nonlinear_form_is_as_it_was(self):
        form = steps_core.curve_form(nl.RAMP, False)
        self.assertEqual((form["title"], form["follows"]), ("Load Curve", "Follows the study"))
        self.assertNotIn("axis", form)


class Axis(unittest.TestCase):
    def test_there_and_back(self):
        for _title, key in words.AXES:
            opts = words.axis_of(key, None)
            self.assertEqual(words.axis_choice(opts), key)
        picked = words.axis_of("pick", ((1, 2, 3), (0, 0, 1)))
        self.assertEqual(picked, {"axis": [0.0, 0.0, 1.0], "point": [1.0, 2.0, 3.0]})
        self.assertEqual(words.axis_choice(picked), "pick")

    def test_both_turns_take_the_middle_of_the_body(self):
        body = [("bodies", None)]
        for category, kind in (("constraint", "prescribed_rotation"), ("load", "angular_velocity")):
            opts = core.options(category, kind, words.axis_of("y", None))
            self.assertEqual(core.check(category, kind, opts, body), [], kind)

    def test_drop_test_in_words(self):
        self.assertIn("4.43 m/s", words.drop_said(1000.0, 9806.65))
        self.assertEqual(words.duration_problem(0.001), "")
        for wrong in (0.0, -1.0, 11.0, float("nan"), None):
            self.assertIn("1 µs to 10 s", words.duration_problem(wrong))

    def test_nothing_clicked_yet(self):
        self.assertIsNone(words.axis_of("pick", None))


class Browser(unittest.TestCase):
    def test_values_in_the_designs_units(self):
        opts = core.options("constraint", "prescribed_translation", {"x": None, "z": -25.4})
        inch, mm = score.UNIT_SETS["in"], score.UNIT_SETS["mm"]
        said = score.describe("constraint", "prescribed_translation", opts, inch)
        self.assertEqual(said, "Prescribed Translation (Z -1 in)")
        said = score.describe("constraint", "prescribed_translation", opts, mm)
        self.assertEqual(said, "Prescribed Translation (Z -25.4 mm)")
        said = score.describe("load", "linear_velocity", {"vector": [0, 0, -254.0]}, inch)
        self.assertIn("10 in/s", said)

    def test_contacts(self):
        self.assertIn("nothing", words.contacts_text(1, 0.1))
        self.assertIn("0.2", words.contacts_text(2, 0.2))
        self.assertEqual(words.pair_text({"type": "no_contact", "friction": 0.0}), ("Suppressed", ""))
        self.assertEqual(words.pair_text({"type": "separation", "friction": 0.3}), ("Separation", "0.3"))

    def test_rigid_bodies_are_listed(self):
        nodes = score._rigid_nodes({"name": "S", "rigid": ["Pin", "Table"]})
        self.assertEqual([c["label"] for c in nodes[0]["children"]], ["Pin", "Table"])
        self.assertEqual(score._rigid_nodes({"name": "S"}), [])


class Commands(unittest.TestCase):
    def test_what_is_greyed(self):
        why = lambda kind, name: rules.refuses(kind, "Fission180_Sim" + name)  # noqa: E731
        for name in ("RigidBodies", "PrescribedTranslation", "PrescribedRotation"):
            self.assertTrue(why("static_stress", name), name)
            self.assertEqual(why(QUASI, name), "", name)
            self.assertEqual(why(EVENT, name), "", name)
        for name in ("LinearVelocity", "AngularVelocity"):
            self.assertTrue(why(QUASI, name), name)
            self.assertEqual(why(EVENT, name), "", name)
        for name in ("RigidConnector", "BoltConnector", "PointMassAuto", "ManualContacts"):
            self.assertTrue(why(QUASI, name), name)
            self.assertEqual(why("static_stress", name), "", name)
            if name != "ManualContacts":
                self.assertTrue(why("thermal", name), name)

    def test_units_of_speed_and_time(self):
        self.assertAlmostEqual(score.parse_quantity("4.4 m/s", "speed"), 4400.0)
        self.assertAlmostEqual(score.parse_quantity("2 ms", "time"), 0.002)
        self.assertAlmostEqual(score.parse_quantity("10", "speed", shown="in/s"), 254.0)


class Reactions(unittest.TestCase):
    def test_one_axis_is_drawn_with_its_sign(self):
        found = [[0, 5, 3], [0, 0, 0], [0, 0, 0], [0, -5, 3]]
        self.assertEqual(steps_core.reaction_lines(found), [("Z", [0, -5, 3])])

    def test_more_axes_are_drawn_with_the_size(self):
        found = [[0, 5], [0, 3], [0, 0], [0, 4]]
        self.assertEqual([n for n, _v in steps_core.reaction_lines(found)], ["Total", "X", "Z"])

    def test_nothing_held(self):
        self.assertEqual(steps_core.reaction_lines([[0, 0]] * 4), [("Total", [0, 0])])


if __name__ == "__main__":
    unittest.main()
