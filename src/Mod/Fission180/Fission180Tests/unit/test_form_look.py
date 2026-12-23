# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_look: what the FORM workspace draws. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_look as fl  # noqa: E402


class Looks(unittest.TestCase):
    def check(self, look):
        self.assertEqual(len(look.index), len(look.normal_index))
        self.assertLess(look.normal_index.max(), len(look.normals()))
        np.testing.assert_allclose(np.linalg.norm(look.normals(), axis=1), 1.0)
        self.assertEqual((look.index < 0).sum(), look.count)

    def test_the_three_modes(self):
        cage = fc.box(20, 20, 20)
        for mode, count in ((fl.BOX, 24), (fl.FRAME, 24 * 64), (fl.SMOOTH, 24 * 64)):
            look = fl.Look(cage, mode)
            self.check(look)
            self.assertEqual(look.count, count)
        frame = fl.Look(cage, fl.FRAME)
        np.testing.assert_allclose(frame.points[frame.verts], cage.points)
        self.assertEqual(len(frame.chains[0]), 2)

    def test_normals_of_a_box_point_out(self):
        look = fl.Look(fc.box(20, 20, 20), fl.BOX)
        for face, n in zip(look.cage.faces, look.normals()):
            middle = look.points[list(face)].mean(0)
            self.assertAlmostEqual(float(middle @ n), 10.0)

    def test_a_crease_has_two_normals(self):
        cage = fc.box(20, 20, 20)
        plain = fl.Look(cage)
        top = [e for e in cage.edges() if all(cage.points[p][2] == 10 for p in e)
               and all(max(abs(cage.points[p][:2])) == 10 for p in e)]  # fmt: skip
        self.assertEqual(len(top), 8)
        cage = cage.copy()
        cage.creases = set(top)
        look = fl.Look(cage)
        self.check(look)
        # 8 edges of 8 small pieces each: 64 points on the crease get a second normal
        self.assertEqual(look.groups - plain.groups, 64)
        # the lid is flat there: its side of the crease looks straight up
        up = np.unique(look.group[np.isin(look.source[look.poly],
             [f for f, c in enumerate(cage.faces) if all(cage.points[p][2] == 10 for p in c)])])  # fmt: skip
        np.testing.assert_allclose(look.normals()[up][:, 2], 1.0, atol=1e-9)

    def test_moving_is_the_same_as_new(self):
        cage = fc.box(20, 20, 20)
        cage.creases = {next(iter(cage.edges()))}
        moved = cage.points * (1, 2, 1) + 3
        for mode in fl.MODES:
            look = fl.Look(cage, mode)
            look.picture()
            look.move(moved)
            new = fl.Look(cage.copy(moved), mode)
            np.testing.assert_allclose(look.points, new.points, atol=1e-9)
            np.testing.assert_allclose(look.normals(), new.normals(), atol=1e-9)
            self.assertIs(look.picture().points, look.points)

    def test_hidden_and_picked_faces(self):
        look = fl.Look(fc.box(20, 20, 20), hidden=range(12))
        self.check(look)
        self.assertEqual(look.count, 12 * 64)
        for mode in fl.MODES:
            index, normal = fl.Look(fc.box(20, 20, 20), mode).faces_index([3])
            self.assertEqual(((index < 0).sum(), len(normal)), (1 if mode == fl.BOX else 64, len(index)))
        three = fc.Cage([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 0, 0]], [(0, 1, 2, 3), (1, 4, 2)])
        index, _normal = fl.Look(three, fl.BOX).faces_index([1])
        self.assertEqual(index.tolist(), [1, 4, 2, -1])


if __name__ == "__main__":
    unittest.main()
