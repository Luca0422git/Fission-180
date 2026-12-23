# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a form cross itself (form_check), without FreeCAD."""

import unittest

import numpy as np

from fission180 import form_cage as fc, form_check, form_script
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

    def test_a_face_folded_through_itself(self):
        """By 0.2 mm in a form of 47, beside the bend of a pipe (found by the random search)."""
        pipe = {"do": "pipe", "curves": [[30.6, 2.3, 19.2], [35.7, 19.7, 43.7], [39.7, 28.0, 14.9]],
                "diameter": 8.4, "end_type": "Spike"}  # fmt: skip
        places = [[35.674, 9.439, 35.825], [41.659, 24.237, 14.088], [32.896, 20.935, 45.107]]
        cage = form_script.run(fc.Cage([], []), [pipe])[0]
        self.assertEqual(form_check.note(cage), "")
        edits = [{"do": "move", "pick": {"points": places}, "by": [-3.88, 1.11, 8.08]},
                 {"do": "pull_out", "pick": {"faces": [[36.247, 24.076, 44.353]]}, "out": -2.94, "scale": 1.0}]  # fmt: skip
        cage = form_script.run(cage, edits)[0]
        self.assertEqual(len(form_check.crossings(cage)), 1)
        self.assertIn("crosses itself at 1 of its faces", form_check.note(cage))

    def test_a_thin_wall_does_not(self):
        """0.05 mm between top and bottom of a plate 40 wide: thin, and right."""
        cage = fc.box(40, 40, 0.05, (4, 4, 1))
        self.assertEqual(form_check.crossings(cage), [])
        self.assertEqual(form_check.note(cage), "")
        p = cage.points.copy()  # (and bent like a saddle: coarse triangles of it do cross)
        p[:, 2] += 0.02 * (p[:, 0] ** 2 - p[:, 1] ** 2)
        self.assertEqual(form_check.note(cage.copy(p)), "")

    def test_touching_is_said_too(self):
        """The top pushed down until it lies on the bottom: a wall of no thickness is no solid."""
        cage = fc.box(20, 20, 20, (6, 6, 1))
        p = cage.points.copy()
        p[(p[:, 2] > 9.9) & (abs(p[:, 0]) < 9) & (abs(p[:, 1]) < 9), 2] = -10.0
        flat = cage.copy(p)
        self.assertEqual(form_check.crossings(flat), [])
        self.assertGreater(len(form_check.touches(flat)), 1)
        self.assertIn("touches itself at", form_check.note(flat))
        p[p[:, 2] > -9.9, 2] += 1.0  # (the rim alone moved: they still lie on each other)
        self.assertIn("itself at", form_check.note(cage.copy(p)))


if __name__ == "__main__":
    unittest.main()
