# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a form cross itself (form_check), without FreeCAD."""

import unittest

import numpy as np

from fission180 import form_cage as fc, form_check
from Fission180Tests import form_shapes


class Crossings(unittest.TestCase):
    def test_sound_forms_do_not(self):
        for name, cage in form_shapes.all_shapes().items():
            self.assertEqual(form_check.crossings(cage), [], name)
            self.assertEqual(form_check.note(cage), "", name)

    def _pushed(self, by):
        cage = fc.box(20, 20, 20, (4, 4, 4))
        p = cage.points.copy()
        p[(p[:, 2] > 9.9) & (abs(p[:, 0]) < 6) & (abs(p[:, 1]) < 6)] -= (0, 0, by)
        return cage.copy(p)

    def test_the_top_pushed_through_the_bottom(self):
        # the top is at 10, the bottom at -10: 18 mm stays inside, 35 mm comes out below
        self.assertEqual(form_check.crossings(self._pushed(18)), [])
        found = form_check.crossings(self._pushed(35))
        z = self._pushed(0).points
        cage = self._pushed(0)
        heights = {round(float(z[list(cage.faces[f])][:, 2].mean()), 3) for f in found}
        self.assertEqual(heights, {10.0, -10.0})  # (faces of the top and of the bottom)
        self.assertIn("crosses itself at %d of its faces" % len(found), form_check.note(self._pushed(35)))

    def test_a_fold_beside_a_face(self):
        cage = fc.sheet(40, 40, (4, 4))
        p = cage.points.copy()
        # the last row laid back over the one before, dipping through it
        last = p[:, 0] > 19
        p[last] = np.stack([np.full(5, -8.0), p[last, 1], 3.0 * np.sign(p[last, 1]) + 0.5], axis=1)
        self.assertNotEqual(form_check.crossings(cage.copy(p)), [])

    def test_two_bodies_may_overlap(self):
        one, two = fc.box(20, 20, 20), fc.box(20, 20, 20, centre=(5, 6, 7))
        n = len(one.points)
        both = fc.Cage(np.vstack([one.points, two.points]),
                       one.faces + [tuple(i + n for i in f) for f in two.faces])  # fmt: skip
        self.assertEqual(form_check.crossings(both), [])


if __name__ == "__main__":
    unittest.main()
