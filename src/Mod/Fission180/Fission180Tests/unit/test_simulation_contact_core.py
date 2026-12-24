# SPDX-License-Identifier: LGPL-2.1-or-later
"""The slow way through time for parts that snap: its time scale, its cards, and what is held against
its results."""

import unittest

from fission180 import simulation_contact_core as slow

# (laid out as CalculiX prints them)
SWINGS = """
     E I G E N V A L U E   O U T P U T

 MODE NO    EIGENVALUE                       FREQUENCY
                                     REAL PART            IMAGINARY PART
                           (RAD/TIME)      (CYCLES/TIME     (RAD/TIME)

      1   %s
      2   0.2667493E+08   0.5164778E+04   0.8220000E+03   0.0000000E+00
"""
ENERGY = """
                        S T E P       1

                                INCREMENT     3

 total force (fx,fy,fz) for set SFPIN1 and time  0.3733333E-03

        5.234950E-01 -5.299522E-06 -1.651766E-03

 total internal energy for set SFBENDS and time  0.3733333E-03

        2.598137E-04

 total kinetic energy for set SFBENDS and time  0.3733333E-03

        2.867496E-03

 total kinetic energy for set EALL and time  0.3733333E-03

        1.000000E+02

 total internal energy for set SFBENDS and time  0.7466667E-03

        1.020000E-01

 total kinetic energy for set SFBENDS and time  0.7466667E-03

        1.800000E-03
"""


class TestTime(unittest.TestCase):
    def test_the_slowest_swing_sets_the_pace(self):
        dat = SWINGS % "0.6766489E+07   0.2601248E+04   0.4140000E+03   0.0000000E+00"
        self.assertAlmostEqual(slow.slowest(dat), 1 / 414.0)
        self.assertAlmostEqual(slow.stretch(slow.slowest(dat)), 20 / 414.0)

    def test_a_free_movement_is_no_swing(self):
        for free in (
            "0.1000000E-04   0.3162278E-02   0.5032921E-03   0.0000000E+00",
            "-.1000000E-04   0.0000000E+00   0.0000000E+00   0.3162278E-02",
        ):
            self.assertAlmostEqual(slow.slowest(SWINGS % free), 1 / 822.0)
        self.assertIsNone(slow.slowest(""))
        self.assertIsNone(slow.slowest(None))

    def test_a_strip_held_at_one_end(self):
        # f1 = 3.516 / (2 pi L2) sqrt(E I / (rho A)), here steel, 100 mm long and 2 mm thick
        found = 1 / slow.beam_period(210000.0, 7850.0, 100.0, 2.0)
        self.assertAlmostEqual(found, 167.1, delta=0.3)

    def test_supports_stand_still_for_the_swings(self):
        lines = ["*BOUNDARY,AMPLITUDE=C1", "12,1,1,5.5", "13,2", "*CLOAD", "4,1,100"]
        self.assertEqual(slow.still(lines), ["*BOUNDARY", "12,1,1", "13,2"])
        text = slow.frequency_step("*BOUNDARY\n12,1,1\n")
        self.assertTrue(text.startswith("*STEP\n*FREQUENCY\n10\n*BOUNDARY\n"))
        self.assertTrue(text.endswith("*END STEP\n"))


class TestCards(unittest.TestCase):
    def test_step(self):
        lines = slow.slow_step(2.0, 0.03, "*CONTROLS\n").splitlines()
        self.assertEqual(lines[1], "*DYNAMIC,ALPHA=-0.3")
        first, end, least, most = (float(w) for w in lines[2].split(","))
        self.assertAlmostEqual(end, 0.06)
        self.assertEqual(first, most)
        self.assertAlmostEqual(least * slow.SMALLEST, most)
        self.assertNotAlmostEqual(0.03 / most, round(0.03 / most), places=3)
        self.assertEqual(lines[3], "*CONTROLS")

    def test_equal_steps(self):
        self.assertEqual(slow.even_steps([0.0, 0.1, 0.2, 1.0]), (300.0, 30))
        per, between = slow.even_steps([k / 60 for k in range(121)])
        self.assertAlmostEqual(per, 300.0)
        self.assertEqual(between, 5)
        per, between = slow.even_steps([k / 7 for k in range(1, 8)])
        self.assertAlmostEqual(per, 301.0)
        self.assertEqual(between, 43)
        self.assertIsNone(slow.even_steps([0.1, 0.25]))
        self.assertIsNone(slow.even_steps([0.0]))
        lines = slow.slow_step(2.0, 0.03, "", 300.0).splitlines()
        self.assertEqual(lines[1], "*DYNAMIC,DIRECT,ALPHA=-0.3")
        self.assertEqual(lines[2], "0.0001,0.06,0.0001,0.0001")

    def test_ballast_has_the_energy_asked_for_and_is_out_of_the_way(self):
        box = (0.0, 0.0, 0.0, 30.0, 10.0, 5.0)
        lines = slow.ballast_cards(101, 7, box, 50.0)
        at = lines.index("*NODE,NSET=SFBALLASTN")
        rows = [[float(w) for w in line.split(",")] for line in lines[at + 1 : at + 11]]
        self.assertEqual([int(r[0]) for r in rows], list(range(101, 111)))
        for k in (1, 2, 3):
            self.assertLess(max(r[k] for r in rows), box[k - 1])
        self.assertIn("7," + ",".join(str(n) for n in range(101, 111)), lines)
        edge = rows[1][1] - rows[0][1]
        density = float(lines[lines.index("*DENSITY") + 1])
        speed = float(lines[-1].split(",")[2])
        self.assertAlmostEqual(0.5 * density * edge**3 / 6 * speed**2, 50.0)
        # its middles lie between their corners, in the solver's order
        for k, (i, j) in enumerate(((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3))):
            for c in (1, 2, 3):
                self.assertAlmostEqual(rows[4 + k][c], (rows[i][c] + rows[j][c]) / 2)

    def test_ballast_grows_with_what_bends(self):
        self.assertAlmostEqual(slow.ballast_energy([(2000.0, 100.0)]), 250.0)
        self.assertEqual(slow.ballast_energy([]), 1.0)


class TestJudge(unittest.TestCase):
    def test_energies_of_the_parts_alone(self):
        rows = slow.energies(ENERGY, "SFBENDS")
        self.assertEqual(
            rows, [(3.733333e-04, 2.867496e-03, 2.598137e-04), (7.466667e-04, 1.8e-03, 0.102)]
        )
        self.assertEqual(slow.at_moments(rows, [7.4667e-04]), ([1.8e-03], [0.102]))
        self.assertEqual(slow.energies("", "SFBENDS"), [])
        self.assertEqual(slow.at_moments([], [1.0]), ([], []))

    def test_too_quick(self):
        strain = [0.0, 0.0001, 0.05, 0.1, 0.001]
        # (before it touches there is nothing to hold the movement against)
        self.assertEqual(slow.judge([0.002, 0.002, 0.002, 0.002, 0.004], strain)["quick"], [])
        self.assertEqual(slow.judge([0.002, 0.002, 0.004, 0.004, 0.006], strain)["quick"], [2, 4])

    def test_a_force_that_stands_alone(self):
        def peaks(*row):
            return slow.judge((), (), [row])["peaks"]

        self.assertEqual(peaks(1.0, 1.1, 43.0, 1.2, 1.0), [2])
        self.assertEqual(peaks(1.0, 1.1, -43.0, 1.2, 1.0), [2])
        self.assertEqual(peaks(0.0, 10.0, 20.0, 30.0, 0.0), [])
        self.assertEqual(peaks(100.0, 0.0, 1.0, 0.0, 100.0), [])  # small beside the rest
        self.assertEqual(peaks(1.0), [])
        self.assertEqual(slow.judge((), (), [(1, 9, 1, 1), (1, 1, 9, 1)])["peaks"], [1, 2])


class TestMesh(unittest.TestCase):
    def test_too_few_elements_on_a_slope(self):
        rows = [("Hook", 1.33, 0.5), ("Hook", 0.77, 0.5), ("Catch", 5.0, 1.0)]
        ((label, count, size),) = slow.coarse(rows)
        self.assertEqual(label, "Hook")
        self.assertAlmostEqual(count, 1.54)
        self.assertAlmostEqual(size, 0.1925)
        self.assertEqual(slow.coarse([("Hook", 2.0, 0.5), ("Hook", 0.0, 0.5)]), [])

    def test_a_size_to_type(self):
        self.assertEqual(slow.two_digits(0.1925), 0.19)
        self.assertEqual(slow.two_digits(0.33), 0.33)
        self.assertEqual(slow.two_digits(12.96), 12.0)


class TestBends(unittest.TestCase):
    def test_a_rounded_edge_gets_a_third_of_its_radius(self):
        self.assertAlmostEqual(slow.bend_size(0.3, 0.5), 0.1)
        self.assertIsNone(slow.bend_size(1.5, 0.5))  # (the usual elements follow it well enough)
        self.assertIsNone(slow.bend_size(3.0, 0.5))
        self.assertIsNone(slow.bend_size(0.0, 0.5))
        self.assertTrue(slow.coarse_bend(0.3, 0.5))
        self.assertFalse(slow.coarse_bend(0.3, 0.1))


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
        lines = slow.softer(text, 0.2).split("\n")
        self.assertEqual(lines[3], "3811.08,0.001")
        self.assertEqual(lines[5], "0.3,381.108")
        self.assertEqual([k for k, line in enumerate(lines) if line != text.split("\n")[k]], [3, 5])
        self.assertEqual(slow.softer(text, 1.0), text)

    def test_what_is_too_far_in_each_other(self):
        self.assertFalse(slow.sank(0.002, 6.0, 0.1))  # (little for the way)
        self.assertFalse(slow.sank(0.002, 0.02, 0.5))  # (little for the elements)
        self.assertTrue(slow.sank(0.02, 1.0, 0.5))


class TestLasts(unittest.TestCase):
    def test_the_two_hooks_that_were_measured(self):
        """2734 s for the first one, on one core."""
        self.assertAlmostEqual(slow.lasts(12.0, 0.1, 10012) / 2734.0, 1.0, delta=0.15)

    def test_a_figure_only_for_what_was_measured(self):
        for way, nodes in ((12.0, 10012), (14.8, 12743)):
            self.assertIn("1 to 3 hours", slow.lasts_text(slow.lasts(way, 0.1, nodes)))
        for seconds in (400.0, 20000.0):
            self.assertEqual(slow.lasts_text(seconds), "can take hours")


class TestLooks(unittest.TestCase):
    def test_no_gap_is_longer(self):
        self.assertEqual(slow.looks([0.5, 1.0], 0.25), [0.25, 0.5, 0.75, 1.0])
        self.assertEqual(slow.looks([0.5, 1.0], 0.5), [0.5, 1.0])
        self.assertIsNone(slow.looks([1.0], 0.001))


class TestGivesWay(unittest.TestCase):
    def test_an_arm_and_a_block(self):
        self.assertTrue(slow.gives_way(20.0, 40.0, 124.0))  # 20 x 2 x 1, held at one end
        self.assertFalse(slow.gives_way(10.0, 500.0, 400.0))  # 10 x 10 x 5
        self.assertFalse(slow.gives_way(0.0, 0.0, 0.0))


class TestLongest(unittest.TestCase):
    def test_a_part_goes_a_third_of_an_element_at_a_time(self):
        self.assertAlmostEqual(slow.longest(24.0, 3.0), 1.0 / 24.0)
        self.assertAlmostEqual(slow.longest(1000.0, 0.1), 1.0 / slow.MOST_STEPS)
        self.assertIsNone(slow.longest(0.0, 3.0))

    def test_how_fast_a_curve_goes(self):
        self.assertAlmostEqual(slow.steepest([(0, 0), (1, 1), (1.5, 0)]), 2.0)
        self.assertEqual(slow.steepest([(0, 1)]), 0.0)


class TestWhy(unittest.TestCase):
    def test_from_the_last_rounds(self):
        def table(*touching):
            rows = [
                "   1    4    1   %2d   %5d   0.1E+01 0.0E+00 0.1E+00 0.0E+00" % (k, n)
                for k, n in enumerate(touching, 1)
            ]
            return "\n".join(["SUMMARY OF CONVERGENCE INFORMATION", "  STEP INC ATT ITER"] + rows)

        self.assertEqual(slow.why(table(3, 9, 4, 8, 3, 7)), slow.TOUCH)
        self.assertEqual(slow.why(table(3, 5, 6, 6, 6, 6)), slow.SLIP)
        self.assertEqual(slow.why(table(0, 0, 0)), slow.BALANCE)
        self.assertEqual(slow.why(""), slow.BALANCE)
        self.assertEqual(slow.why("", timed_out=True), slow.TIME)
        for key in (slow.TOUCH, slow.SLIP, slow.BALANCE, slow.TIME):
            self.assertTrue(slow.WHY[key].endswith("."))


if __name__ == "__main__":
    unittest.main()
