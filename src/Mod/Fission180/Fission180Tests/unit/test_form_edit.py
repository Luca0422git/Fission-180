# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_edit: moving, turning, scaling, Soft Modification, Alt + drag. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_edit as fe  # noqa: E402


def values(**given):
    out = dict(fe.NONE)
    for name, value in given.items():
        out[name[:-1], "xyz".index(name[-1])] = value
    return out


class Transform(unittest.TestCase):
    def setUp(self):
        self.cage = fc.box(20, 20, 20, (1, 1, 1))
        self.lid = next(f for f, c in enumerate(self.cage.faces) if (self.cage.points[list(c)][:, 2] == 10).all())
        self.side = next(f for f, c in enumerate(self.cage.faces) if (self.cage.points[list(c)][:, 0] == 10).all())

    def run_(self, picks, space, given, **more):
        frame = fe.frame(self.cage, picks, space)
        return fe.Move(self.cage, picks, frame, space, **more).points(values(**given))

    def test_move_along_the_faces_own_normal(self):
        new = self.run_({"faces": [self.side]}, fe.SELECTION, {"movez": 5})
        corners = list(self.cage.faces[self.side])
        np.testing.assert_allclose(new[corners][:, 0], 15)
        others = [i for i in range(8) if i not in corners]
        np.testing.assert_allclose(new[others], self.cage.points[others])

    def test_turn_and_scale_about_the_middle(self):
        corners = list(self.cage.faces[self.lid])
        new = self.run_({"faces": [self.lid]}, fe.WORLD, {"turnz": 90})
        at = {tuple(p) for p in self.cage.points[corners].round(6).tolist()}
        self.assertEqual({tuple((p + 0.0).tolist()) for p in new[corners].round(6)}, at)
        first = self.cage.points[corners[0]]
        np.testing.assert_allclose(new[corners[0]], (-first[1], first[0], 10), atol=1e-9)
        new = self.run_({"faces": [self.lid]}, fe.WORLD, {"scalex": 0.5, "movez": 2})
        np.testing.assert_allclose(np.abs(new[corners]), [(5, 10, 12)] * 4)

    def test_local_per_entity(self):
        """The two faces each go 3 mm out along their own normal; the edge they share takes the
        middle of both: 1.5 mm each way."""
        picks = {"faces": [self.lid, self.side]}
        new = self.run_(picks, fe.LOCAL, {"movez": 3})
        shared = set(self.cage.faces[self.lid]) & set(self.cage.faces[self.side])
        for p in shared:
            np.testing.assert_allclose(new[p] - self.cage.points[p], (1.5, 0, 1.5), atol=1e-9)
        for p in set(self.cage.faces[self.lid]) - shared:
            np.testing.assert_allclose(new[p] - self.cage.points[p], (0, 0, 3), atol=1e-9)

    def test_frozen_points_stay(self):
        self.cage.frozen = {self.cage.faces[self.lid][0]}
        new = self.run_({"faces": [self.lid]}, fe.WORLD, {"movez": 5})
        self.assertEqual((new[:, 2] == 15).sum(), 3)

    def test_soft(self):
        cage = fc.sheet(60, 10, (6, 1))
        moving = [0, 7]
        line = fe.soft_weights(cage, moving, "Distance", 40, "Linear")[:7]
        np.testing.assert_allclose(line, (1, 0.75, 0.5, 0.25, 0, 0, 0))
        faces = fe.soft_weights(cage, moving, "Face Count", 3, "Linear")[:7]
        np.testing.assert_allclose(faces, (1, 0.75, 0.5, 0.25, 0, 0, 0))
        smooth = fe.soft_weights(cage, moving, "Distance", 40, "Smooth")[:7]
        np.testing.assert_allclose(smooth[:5], (1, 0.84375, 0.5, 0.15625, 0))
        bulge = fe.soft_weights(cage, moving, "Distance", 40, "Bulge")
        self.assertTrue((bulge[1:4] > line[1:4]).all())

    def test_frames(self):
        e = fc.edge(*self.cage.faces[self.lid][:2])
        frame = fe.frame(self.cage, {"edges": [e]}, fe.SELECTION)
        way = self.cage.points[e[1]] - self.cage.points[e[0]]
        np.testing.assert_allclose(np.abs(frame.axes[0] @ way), 20)
        np.testing.assert_allclose(frame.axes @ frame.axes.T, np.eye(3), atol=1e-12)
        self.assertGreater(np.linalg.det(frame.axes), 0.99)
        self.assertIsNone(fe.frame(self.cage, {}, fe.WORLD))


class Symmetry(unittest.TestCase):
    def setUp(self):
        self.cage = fc.box(20, 20, 20)
        self.cage.symmetry = [{"kind": "mirror", "origin": [0, 0, 0], "normal": [1, 0, 0],
                               "on": [[10, 0, 0]]}]  # fmt: skip
        self.at = {tuple(p): i for i, p in enumerate(self.cage.points.round(6).tolist())}

    def test_the_other_side_moves_along(self):
        p, q = self.at[(10, 0, 0)], self.at[(-10, 0, 0)]
        new = fe.Move(self.cage, {"points": [p]}, fe.Frame((10, 0, 0))).points(values(movex=4, movey=1))
        np.testing.assert_allclose(new[p], (14, 1, 0), atol=1e-9)
        np.testing.assert_allclose(new[q], (-14, 1, 0), atol=1e-9)
        more, on = fe.partners(self.cage, {"points": [p]})
        self.assertEqual((more["points"], len(on)), ([q], 8))

    def test_a_body_dragged_past_another_keeps_its_symmetry(self):
        from fission180 import form_symmetry as sy
        from fission180 import form_tools as ft

        other = fc.box(20, 20, 20)
        other.points = other.points + (0, 60, 0)
        two = ft.join(self.cage, other)
        mine, picks = two.bodies()[0], {"bodies": [two.bodies()[0]]}
        self.assertEqual([one.faces for one in sy.clusters(two)], [set(mine)])
        made = fe.Move(two, picks, fe.Frame((0, 0, 0))).cage(values(movey=100))
        self.assertGreater(made.points[list(made.faces[mine[0]])][:, 1].mean(), 80)
        self.assertEqual([one.faces for one in sy.clusters(made)], [set(mine)])
        self.assertEqual(len(ft.part(made, mine)[0].symmetry), 1)
        self.assertEqual(ft.part(made, two.bodies()[1])[0].symmetry, [])

    def test_new_faces_on_both_sides(self):
        side = next(f for f, c in enumerate(self.cage.faces) if (self.cage.points[list(c)][:, 0] == 10).all())
        new, after = fe.pull_out(self.cage, {"faces": [side]})
        self.assertEqual((new.problems(), len(new.faces)), ([], 32))
        self.assertIn(side, after["faces"])


class Pull(unittest.TestCase):
    def test_a_face_out_of_a_box(self):
        cage = fc.box(20, 20, 20, (3, 3, 3))
        lid = [f for f, c in enumerate(cage.faces) if (cage.points[list(c)][:, 2] == 10).all()]
        middle = min(lid, key=lambda f: np.linalg.norm(cage.points[list(cage.faces[f])].mean(0)[:2]))
        new, after = fe.extrude(cage, {"faces": [middle]})
        self.assertEqual((new.problems(), len(new.faces), len(new.points)), ([], 58, 60))
        self.assertTrue(new.is_closed())
        self.assertEqual(after["faces"], [middle])
        # the whole lid: its nine faces go along, twelve new round them
        new, _after = fe.extrude(cage, {"faces": lid})
        self.assertEqual((new.problems(), len(new.faces), len(new.points), new.is_closed()),
                         ([], 66, 68, True))  # fmt: skip
        up = fe.Move(new, {"faces": lid}, fe.Frame((0, 0, 0))).points(values(movez=7))
        self.assertEqual((up[:, 2] == 17).sum(), 16)

    def test_faces_that_meet_at_a_corner_only(self):
        """Two faces of the lid across from each other: each comes away on its own, no four walls share
        an edge (found by form_solid_search: a ball's faces at its pole, with a mirror)."""
        cage = fc.box(20, 20, 20, (2, 2, 2))
        lid = [f for f, c in enumerate(cage.faces) if (cage.points[list(c)][:, 2] == 10).all()]
        two = [f for f in lid if cage.points[list(cage.faces[f])].mean(0)[:2].prod() > 0]
        for keep in (False, True):
            new, after = fe.extrude(cage, {"faces": two}, keep)
            self.assertEqual((new.problems(), len(new.faces), len(new.points)), ([], 32, 34))
            self.assertTrue(new.is_closed())
            self.assertEqual(after["faces"], two)
        # three of the four: they hang together over edges, so it is one block as before
        self.assertEqual(len(fe.extrude(cage, {"faces": lid[:3]})[0].points), 26 + 8)

    def test_creases_go_along_with_ctrl(self):
        cage = fc.box(20, 20, 20, (1, 1, 1))
        lid = next(f for f, c in enumerate(cage.faces) if (cage.points[list(c)][:, 2] == 10).all())
        face = cage.faces[lid]
        cage.creases = {fc.edge(a, b) for a, b in zip(face, face[1:] + face[:1])}
        plain, _ = fe.extrude(cage, {"faces": [lid]})
        kept, _ = fe.extrude(cage, {"faces": [lid]}, True)
        self.assertEqual((len(plain.creases), len(kept.creases)), (4, 12))
        self.assertEqual((plain.problems(), kept.problems()), ([], []))

    def test_a_rim(self):
        cage = fc.sheet(20, 10, (2, 1))
        new, after = fe.extrude(cage, {"edges": [(0, 1), (1, 2)]})
        self.assertEqual((new.problems(), len(new.faces), len(new.points)), ([], 4, 9))
        self.assertTrue(set(after["edges"]) <= set(new.rim()))
        for wrong in ({"edges": [(1, 4)]}, {"points": [1]}, {}):
            with self.assertRaises(fc.FormError):
                fe.extrude(cage, wrong)
        with self.assertRaises(fc.FormError):
            fe.extrude(fc.box(1, 1, 1), {"faces": range(24)})


if __name__ == "__main__":
    unittest.main()
