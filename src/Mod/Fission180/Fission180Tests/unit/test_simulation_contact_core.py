# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that meet, slide far and snap: small elements on rounded edges, how far at a time, how stiff a contact."""

import unittest

from fission180 import simulation_contact_core as contact


class TestBends(unittest.TestCase):
    def test_a_rounded_edge_gets_a_third_of_its_radius(self):
        self.assertAlmostEqual(contact.bend_size(0.3, 0.5), 0.1)
        self.assertIsNone(contact.bend_size(1.5, 0.5))  # (the usual elements follow it well enough)
        self.assertIsNone(contact.bend_size(3.0, 0.5))
        self.assertIsNone(contact.bend_size(0.0, 0.5))
        self.assertTrue(contact.coarse_bend(0.3, 0.5))
        self.assertFalse(contact.coarse_bend(0.3, 0.1))


class TestSofter(unittest.TestCase):
    def test_every_contact_gets_softer_and_nothing_else(self):
        text = "\n".join(
            [
                "*ELASTIC",
                "2300,0.35",
                "*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR",
                "19055.4,0.001",
                "*FRICTION",
                "0.3,1905.54",
                "*CONTACT PAIR,INTERACTION=A,TYPE=NODE TO SURFACE",
                "",
            ]
        )
        lines = contact.softer(text, 0.2).split("\n")
        self.assertEqual(lines[3], "3811.08,0.001")
        self.assertEqual(lines[5], "0.3,381.108")
        self.assertEqual([k for k, line in enumerate(lines) if line != text.split("\n")[k]], [3, 5])
        self.assertEqual(contact.softer(text, 1.0), text)

    def test_what_is_too_far_in_each_other(self):
        self.assertFalse(contact.sank(0.002, 6.0, 0.1))  # (little for the way)
        self.assertFalse(contact.sank(0.002, 0.02, 0.5))  # (little for the elements)
        self.assertTrue(contact.sank(0.02, 1.0, 0.5))


class TestLasts(unittest.TestCase):
    def test_the_two_hooks_that_were_measured(self):
        """2734 s for the first one, on one core."""
        self.assertAlmostEqual(contact.lasts(12.0, 0.1, 10012) / 2734.0, 1.0, delta=0.15)

    def test_a_figure_only_for_what_was_measured(self):
        for way, nodes in ((12.0, 10012), (14.8, 12743)):
            self.assertIn("half an hour to 2 hours", contact.lasts_text(contact.lasts(way, 0.1, nodes)))
        for seconds in (400.0, 20000.0):
            self.assertEqual(contact.lasts_text(seconds), "can take hours")


class TestLooks(unittest.TestCase):
    def test_no_gap_is_longer(self):
        self.assertEqual(contact.looks([0.5, 1.0], 0.25), [0.25, 0.5, 0.75, 1.0])
        self.assertEqual(contact.looks([0.5, 1.0], 0.5), [0.5, 1.0])
        self.assertIsNone(contact.looks([1.0], 0.001))


class TestGivesWay(unittest.TestCase):
    def test_an_arm_and_a_block(self):
        self.assertTrue(contact.gives_way(20.0, 40.0, 124.0))  # 20 x 2 x 1, held at one end
        self.assertFalse(contact.gives_way(10.0, 500.0, 400.0))  # 10 x 10 x 5
        self.assertFalse(contact.gives_way(0.0, 0.0, 0.0))


class TestLongest(unittest.TestCase):
    def test_a_part_goes_a_third_of_an_element_at_a_time(self):
        self.assertAlmostEqual(contact.longest(24.0, 3.0), 1.0 / 24.0)
        self.assertAlmostEqual(contact.longest(1000.0, 0.1), 1.0 / contact.MOST_STEPS)
        self.assertIsNone(contact.longest(0.0, 3.0))

    def test_how_fast_a_curve_goes(self):
        self.assertAlmostEqual(contact.steepest([(0, 0), (1, 1), (1.5, 0)]), 2.0)
        self.assertEqual(contact.steepest([(0, 1)]), 0.0)


class TestPressedIn(unittest.TestCase):
    HOLE = ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 5.0, 0.0, 10.0)

    def asked(self, radius, way, centre=(0.0, 0.0, -13.0), axis=(0.0, 0.0, 1.0), ends=(0.0, 12.0)):
        return contact.pressed_in((centre, axis, radius) + ends, self.HOLE, way)

    def test_only_what_is_too_thick_and_goes_in(self):
        still = (0.0, 0.0)
        self.assertTrue(self.asked(5.02, [still, still, (0.0, 14.0)]))
        self.assertFalse(self.asked(5.02, [still, still, (0.0, 0.5)]))  # stops before it
        self.assertFalse(self.asked(5.0, [still, still, (0.0, 14.0)]))
        self.assertFalse(self.asked(4.99, [still, still, (0.0, 14.0)]))

    def test_an_axis_the_other_way_round(self):
        still = (0.0, 0.0)
        self.assertTrue(self.asked(5.02, [still, still, (0.0, 14.0)], (0, 0, -1), (0, 0, -1), (0.0, 12.0)))

    def test_from_the_side(self):
        still = (0.0, 0.0)
        self.assertFalse(self.asked(5.02, [(0.0, 30.0), still, still]))
        self.assertTrue(self.asked(5.02, [(0.0, 30.0), still, (0.0, 14.0)], (-20.0, 0.0, -13.0)))
        self.assertFalse(self.asked(5.02, [still, still, (0.0, 14.0)], (-20.0, 0.0, -13.0)))
        self.assertFalse(self.asked(5.02, [(0.0, 9.0)] * 3, axis=(1.0, 0.0, 0.0)))

    def test_in_its_place(self):
        still, at = (0.0, 0.0), (0.0, 0.0, 0.0)
        self.assertFalse(self.asked(5.02, [still] * 3, at))
        self.assertFalse(self.asked(5.02, None, at))
        self.assertTrue(self.asked(5.02, [still, still, (-14.0, 0.0)], at))

    def test_a_load_may_take_it_in(self):
        self.assertTrue(self.asked(5.02, None))
        self.assertFalse(self.asked(5.02, None, (-20.0, 0.0, -13.0)))


if __name__ == "__main__":
    unittest.main()
