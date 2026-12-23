# SPDX-License-Identifier: LGPL-2.1-or-later
"""How stiff a lattice is as a whole (fission180/lattice_stiffness.py), without FreeCAD: the calculation
of one cell against things that have a formula (a solid, layers, square holes that carry nothing), and
the numbers that are kept against that calculation and against the bounds no lattice can pass."""

import math
import unittest

import numpy as np

from fission180 import lattice_core
from fission180 import lattice_stiffness as ls
from fission180.lattice_stiffness_data import TABLE


def made_of(numbers):
    return ls.constants(numbers)


class OneCell(unittest.TestCase):
    """`endless`: a cell that repeats without end."""

    def test_a_solid_cell_is_the_solid(self):
        stiff = ls.solid(1.0, 0.3)
        found = ls.endless(np.ones((6, 6, 6)), stiff)
        np.testing.assert_allclose(found, stiff, atol=1e-9)

    def test_walls_with_nothing_between(self):
        """Flat walls across z that fill half: along them half the stiffness of a sheet, across nothing."""
        filled = np.zeros((8, 8, 8))
        filled[:4] = 1.0
        found = ls.endless(filled, ls.solid(1.0, 0.3), cases=(0, 5), close=1e-6)
        self.assertAlmostEqual(found[0, 0], 0.5 / (1 - 0.3**2), places=5)
        self.assertAlmostEqual(found[1, 0], 0.5 * 0.3 / (1 - 0.3**2), places=5)
        self.assertAlmostEqual(found[5, 5], 0.5 / 2 / 1.3, places=5)
        self.assertAlmostEqual(found[2, 0], 0.0, places=5)

    def test_square_bars_along_z(self):
        """Bars a quarter of the cell: along them E times what they fill, whatever is beside them."""
        filled = np.zeros((8, 8, 8))
        filled[:, :4, :4] = 1.0
        found = ls.endless(filled, ls.solid(1.0, 0.3), cases=(2,), close=1e-6)
        self.assertAlmostEqual(found[2, 2], 0.25, places=5)

    def test_every_shape_is_filled_as_asked(self):
        for shape in lattice_core.SHAPES:
            for share in (0.1, 0.12, 0.2, 0.5, 0.8):
                filled = ls.cell(shape, share, 16)
                self.assertAlmostEqual(filled.mean(), share, places=12, msg="%s %s" % (shape, share))
                self.assertGreaterEqual(filled.min(), 0.0)
                self.assertLessEqual(filled.max(), 1.0 + 1e-9)


class KeptNumbers(unittest.TestCase):
    def every(self):
        for shape in lattice_core.SHAPES:
            for poisson in (0.0, 0.2, 0.25, 0.3, 0.33, 0.4, 0.45, 0.49):
                for share in (0.1, 0.12, 0.17, 0.25, 0.3, 0.45, 0.6, 0.75, 0.9, 0.99):
                    yield shape, share, poisson, ls.moduli(shape, share, poisson)

    def test_every_shape_has_its_rows(self):
        self.assertEqual(sorted(TABLE), sorted(lattice_core.SHAPES))
        for rows in TABLE.values():
            self.assertEqual([len(r) for r in rows], [len(ls.SHARES)] * len(ls.POISSONS))

    def test_all_filled_is_the_solid(self):
        for shape in lattice_core.SHAPES:
            for poisson in (0.0, 0.29, 0.4, 0.49):
                np.testing.assert_allclose(
                    ls.stiffness(ls.moduli(shape, 1.0, poisson), 7.0), ls.solid(7.0, poisson), rtol=1e-9, atol=1e-9)

    def test_always_the_stiffness_of_a_real_thing(self):
        """Pushed any way it pushes back, and it is never stiffer than as much solid side by side (to 1 %:
        at a ratio of 0, far from the rows, the numbers read come within that of the limit)."""
        for shape, share, poisson, numbers in self.every():
            stiff = ls.stiffness(numbers)
            least = np.linalg.eigvalsh(stiff)[0]
            self.assertGreater(least, 0.0, (shape, share, poisson))
            most = np.linalg.eigvalsh(1.01 * share * ls.solid(1.0, poisson) - stiff)[0]
            self.assertGreater(most, 0.0, (shape, share, poisson, most))

    def test_more_of_it_is_stiffer(self):
        for shape in lattice_core.SHAPES:
            for poisson in (0.2, 0.3, 0.45):
                rows = [made_of(ls.moduli(shape, s / 100.0, poisson)) for s in range(10, 101, 2)]
                for name in ("E", "G"):
                    for way in range(3):
                        values = [r[name][way] for r in rows]
                        self.assertEqual(values, sorted(values), (shape, poisson, name, way))

    def test_the_same_along_x_y_and_z(self):
        for shape, share, poisson, numbers in self.every():
            if ls.is_cubic(shape):
                found = made_of(numbers)
                for name in ("E", "G", "nu"):
                    np.testing.assert_allclose(found[name], [found[name][0]] * 3, rtol=1e-9, err_msg=shape)

    def test_standing_walls_carry_what_they_fill(self):
        """The 2.5D X-Cell is the same at every height: along z its stiffness is what it fills."""
        for share in (0.1, 0.15, 0.2, 0.3, 0.5, 0.65, 0.8):
            for poisson in (0.25, 0.35, 0.45):
                along = made_of(ls.moduli("2.5D X-Cell", share, poisson))["E"][2]
                self.assertAlmostEqual(along / share, 1.0, delta=0.003, msg=(share, poisson, along))

    def test_one_worked_out_again(self):
        """Between the rows (another share, another ratio): the calculation itself, on a coarser grid."""
        for shape, share, poisson in (("Gyroid", 0.35, 0.3), ("Octet", 0.45, 0.4), ("Cross", 0.35, 0.3)):
            wanted = made_of(ls.worked_out(shape, share, poisson, (16, 24)))
            found = made_of(ls.moduli(shape, share, poisson))
            for name in ("E", "G"):
                self.assertAlmostEqual(found[name][0] / wanted[name][0], 1.0, delta=0.05, msg=(shape, name))
            self.assertAlmostEqual(found["nu"][0], wanted["nu"][0], delta=0.02, msg=shape)

    def test_too_light_is_refused(self):
        for shape in lattice_core.SHAPES:
            with self.assertRaises(lattice_core.LatticeError) as caught:
                ls.moduli(shape, 0.09, 0.3)
            self.assertIn("buckle", str(caught.exception))
        with self.assertRaises(lattice_core.LatticeError):
            ls.moduli("No Such Shape", 0.3, 0.3)

    def test_turned_halfway_as_the_textbook_says(self):
        """The formula the headless check uses for cells turned 45 degrees, against the stiffness turned."""
        numbers = ls.moduli("Cross", 0.4, 0.3)
        found = made_of(numbers)
        e, g, nu = found["E"][0], found["G"][0], found["nu"][0]
        give = np.linalg.inv(ls.stiffness(numbers))
        way = np.array([1.0, 0.0, 1.0]) / math.sqrt(2.0)
        pull = np.outer(way, way)
        stress = np.array([pull[0, 0], pull[1, 1], pull[2, 2], pull[1, 2], pull[2, 0], pull[0, 1]])
        self.assertAlmostEqual(1.0 / float(stress @ give @ stress), 4.0 / (2.0 / e + 1.0 / g - 2.0 * nu / e), places=12)


if __name__ == "__main__":
    unittest.main()
