# SPDX-License-Identifier: LGPL-2.1-or-later
"""Counting the holes of a body, by which a form's cage is chosen (fission180/generative_form.py)."""

import unittest

try:
    import numpy as np

    from fission180 import generative_form
except ImportError:
    generative_form = None


@unittest.skipIf(generative_form is None, "needs numpy and FreeCAD")
class Holes(unittest.TestCase):
    def test_of_cubes(self):
        plate = np.ones((7, 5, 3), dtype=bool)
        self.assertEqual(generative_form.holes(plate), 1)
        plate[2, 2, :] = False
        self.assertEqual(generative_form.holes(plate), 0)
        plate[4, 2, :] = False
        self.assertEqual(generative_form.holes(plate), -1)
        block = np.ones((5, 5, 5), dtype=bool)
        block[2, 2, 2] = False
        self.assertEqual(generative_form.holes(block), 2)  # (a hollow counts the other way)

    def test_of_a_surface(self):
        ball = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
        self.assertEqual(generative_form.holes_of_mesh(ball), 1)
        self.assertEqual(generative_form.holes_of_mesh(np.concatenate([ball, ball + 4])), 2)
        self.assertIsNone(generative_form.holes_of_mesh(ball[:3]))
        n, m = 6, 5  # (a ring)
        at = lambda i, j: (i % n) * m + j % m  # noqa: E731
        ring = [t for i in range(n) for j in range(m) for t in ((at(i, j), at(i + 1, j), at(i, j + 1)), (at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)))]
        self.assertEqual(generative_form.holes_of_mesh(np.array(ring)), 0)


if __name__ == "__main__":
    unittest.main()
