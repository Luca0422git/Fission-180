# SPDX-License-Identifier: LGPL-2.1-or-later
"""The cage of a form and its smooth surface: numbers worked out by hand."""

import time
import unittest

import numpy as np

from fission180 import form_cage as fc, form_subdiv as fs


class Cage(unittest.TestCase):
    def test_box(self):
        cage = fc.box(20, 10, 6, (2, 3, 1))
        self.assertEqual((len(cage.points), len(cage.faces)), (24, 22))  # (Euler: 24 - 44 + 22 = 2)
        self.assertEqual(len(cage.edges()), 44)
        self.assertEqual(cage.problems(), [])
        self.assertTrue(cage.is_closed())
        self.assertEqual(len(cage.bodies()), 1)

    def test_sheet_has_a_rim(self):
        cage = fc.sheet(30, 20, (3, 2))
        self.assertEqual(cage.problems(), [])
        self.assertFalse(cage.is_closed())
        self.assertEqual(len(cage.rim()), 10)

    def test_saved_and_read_again(self):
        cage = fc.box(20, 10, 6)
        cage.creases.add(sorted(cage.edges())[0])
        cage.corners.add(3)
        cage.frozen.add(4)
        cage.points[2] = (1 / 3.0, 2e-7, -4.0)
        again = fc.Cage.from_text(cage.to_text())
        self.assertTrue((again.points == cage.points).all())
        for name in ("faces", "creases", "corners", "tees", "frozen", "symmetry"):
            self.assertEqual(getattr(again, name), getattr(cage, name), name)
        with self.assertRaisesRegex(fc.FormError, "newer Fission"):
            fc.Cage.from_text(cage.to_text().replace('"format":1', '"format":99'))

    def test_problems_are_found(self):
        cage = fc.box(20, 10, 6)
        cage.faces[0] = cage.faces[0][::-1]
        self.assertIn("inside out", cage.copy().problems()[0])
        cage = fc.Cage([[0, 0, 0], [1, 0, 0], [1, 1, 0], [5, 5, 5]], [(0, 1, 2)])
        self.assertEqual(cage.problems(), ["1 points belong to no face."])
        self.assertEqual(len(fc.compact(cage)[0].points), 3)


class Surface(unittest.TestCase):
    def test_flat_stays_flat_and_keeps_its_size(self):
        made = fs.Refined(fc.sheet(30, 20, (3, 2)), 3)
        self.assertLess(abs(made.points[:, 2]).max(), 1e-12)
        a, b, c, d = (made.points[made.quads[:, i]] for i in range(4))
        area = 0.5 * np.linalg.norm(np.cross(c - a, d - b), axis=1).sum()
        self.assertAlmostEqual(area, 600.0, places=9)  # (its corners are held, its sides straight)

    def test_a_box_of_one_face_a_side(self):
        """A cube of 2 mm: over the middle of a side lie, after one step, the side's own point F = 1,
        four edge points E = (1 + 1 + 1 + 0) / 4 = 0.75 and four corners (F + 2 R) / 3 with F = 1/3
        and R = 2/3 (the means of three sides and three edges): 5/9. The surface's place there is
        (16 F + 4 * 4 E + 4 * 5/9) / 36."""
        cage = fc.box(2, 2, 2, (1, 1, 1))
        corner = (
            5.0 / 9.0
        )  # a corner of the cube after one step: (F + 2 R + 0) / 3 = (1/3 + 4/3) / 3
        middle = (16 * 1.0 + 4 * (4 * 0.75) + 4 * corner) / 36.0
        made = fs.Refined(cage, 1)
        self.assertAlmostEqual(made.points[:, 2].max(), middle, places=12)

    def test_the_volume_settles(self):
        """Four times nearer with each step: the points lie on the surface."""
        cage = fc.box(20, 20, 20)
        v = [fs.Refined(cage, n).volume() for n in (1, 2, 3, 4)]
        steps = [b - a for a, b in zip(v, v[1:])]
        for one, two in zip(steps, steps[1:]):
            self.assertAlmostEqual(one / two, 4.0, delta=0.3)
        self.assertTrue(3000 < v[-1] < 8000)

    def test_all_creased_is_the_box_itself(self):
        cage = fc.box(20, 10, 6)
        cage.creases.update(cage.edges())
        self.assertAlmostEqual(fs.Refined(cage, 2).volume(), 1200.0, places=6)

    def test_a_drag_only_needs_the_new_places(self):
        cage = fc.box(20, 20, 20, (10, 10, 10))
        made = fs.Refined(cage, 2)
        moved = cage.points.copy()
        moved[7] += (0, 0, 5)
        began = time.perf_counter()
        quick = made.places(moved)
        took = time.perf_counter() - began
        self.assertLess(abs(quick - fs.Refined(cage.copy(moved), 2).points).max(), 1e-12)
        self.assertLess(took, 0.25)  # (600 faces; about 2 ms on a free machine)

    def test_lines_follow_the_surface(self):
        cage = fc.box(20, 20, 20)
        made = fs.Refined(cage, 3)
        self.assertEqual(set(made.lines), set(cage.edges()))
        for e, chain in made.lines.items():
            self.assertEqual((chain[0], chain[-1], len(chain)), (e[0], e[1], 9))


if __name__ == "__main__":
    unittest.main()
