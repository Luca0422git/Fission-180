# SPDX-License-Identifier: LGPL-2.1-or-later
"""Repair Body, Make Uniform and a mesh turned into a form."""

import math
import unittest

import numpy as np

from fission180 import form_cage as fc, form_create as create, form_modify_base as base
from fission180 import form_subdiv as fs, form_symmetry as symmetry, form_utilities as tools


class Look(unittest.TestCase):
    def test_what_is_there(self):
        found = tools.look(create.box(20, 20, 20))
        self.assertEqual(len(found["stars"]), 8)  # (a box's corners: three faces)
        self.assertEqual(
            [len(found[k]) for k in ("tees", "error stars", "free", "crossings")], [0] * 4
        )
        found = tools.look(create.sphere(20))
        self.assertEqual(len(found["stars"]), 2)
        found = tools.look(create.plane(20, 20))
        self.assertEqual((len(found["stars"]), len(found["free"])), (0, 8))

    def test_crossings(self):
        """Two balls 10 wide: 9 apart they cut each other, 11 apart they do not."""
        ball = create.quadball(10)
        for far, cut in ((9, True), (11, False)):
            other = create.place(ball, create.turned_matrix((far, 0, 0), (1, 0, 0), (0, 0, 1)))
            faces = tools.crossing(create.added(ball, other)[0])
            self.assertEqual(bool(faces), cut)
            if cut:  # (only the faces that look at each other: four on each)
                self.assertLessEqual(len(faces), 16)
        self.assertEqual(tools.crossing(create.box(20, 20, 20, (4, 4, 4))), [])
        self.assertEqual(tools.crossing(create.torus(30, 10)), [])


class Repair(unittest.TestCase):
    def test_nothing_to_do(self):
        cage = create.box(20, 20, 20, symmetry={"length": True})
        out, said = tools.repair(cage)
        self.assertEqual(said, ["Nothing had to be repaired."])
        self.assertLess(abs(out.points - cage.points).max(), 1e-12)
        self.assertEqual(len(out.symmetry), 1)

    def test_seams_doubles_and_faces_inside_out(self):
        box = create.box(20, 20, 20)
        points, faces = [], []
        for n, face in enumerate(box.faces):  # (every face on its own, some turned)
            ring = [len(points) + i for i in range(4)]
            points += (box.points[list(face)] + 1e-4 * (n % 3)).tolist()
            faces.append(ring[::-1] if n % 5 == 0 else ring)
        faces.append(faces[3])
        out, said = tools.repair(fc.Cage(points, faces))
        self.assertEqual(base.unsound(out), [])
        self.assertTrue(out.is_closed())
        self.assertEqual((len(out.points), len(out.faces)), (26, 24))
        self.assertIn("1 empty or doubled faces were taken out.", said)

    def test_parts_that_only_touch(self):
        one = create.plane(10, 10, (1, 1))
        two = create.place(one, create.turned_matrix((10, 10, 0), (1, 0, 0), (0, 0, 1)))
        both = create.merged(create.added(one, two)[0], {4: 3})
        self.assertEqual(len(tools.look(both)["error stars"]), 1)
        out, said = tools.repair(both)
        self.assertEqual((len(out.points), len(out.bodies())), (8, 2))
        self.assertIn("taken apart", said[0])

    def test_a_fold_is_smoothed_out(self):
        cage = create.box(40, 40, 10, (6, 6, 2))
        i = int(np.argmin(np.linalg.norm(cage.points - (0, 0, 10), axis=1)))
        cage.points[i] = (0, 0, -30)  # (the top pushed out through the bottom)
        self.assertTrue(tools.crossing(cage))
        out, said = tools.repair(cage)
        self.assertEqual(tools.crossing(out), [])
        self.assertIn("no longer cross", said[-1])


class Uniform(unittest.TestCase):
    def test_uneven_faces_become_even(self):
        """A ball whose points were pushed together: its faces even out, the ball stays the ball."""
        ball = create.quadball(20, 4)
        places = create.on_surface(ball) + (0, 0, 4)  # (crowded round the upper end)
        places *= 10 / np.linalg.norm(places, axis=1)[:, None]
        uneven = create.through(ball, places)

        def areas(cage):
            made = fs.Refined(cage, 2)
            a, b, c, d = (made.points[made.quads[:, i]] for i in range(4))
            small = np.linalg.norm(np.cross(c - a, d - b), axis=1) / 2
            whole = np.bincount(made.source, small)
            return whole.std() / whole.mean()

        out = tools.uniform(uneven)
        self.assertEqual(out.problems(), [])
        self.assertTrue(areas(uneven) > 0.4 and areas(out) < 0.2, (areas(uneven), areas(out)))
        far = np.linalg.norm(fs.Refined(out, 3).points, axis=1)
        self.assertTrue(9.75 < far.min() and far.max() < 10.25, (far.min(), far.max()))

    def test_symmetry_frozen_and_flat(self):
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        cage.points[:] = symmetry.apply(
            lambda c, p, n: c.copy(c.points + np.outer(np.arange(len(c.points)) == 40, (0.5, 1, 0))),
            cage, {"points": [40]})[0].points  # fmt: skip
        cage.frozen.add(12)
        out = tools.uniform(cage)
        symmetry.check(out)
        self.assertLess(abs(out.points[12] - cage.points[12]).max(), 1e-9)
        flat = create.plane(20, 20, (4, 4))
        flat.points[12] += (1.5, 1, 0)
        out = tools.uniform(flat, rounds=80)
        self.assertLess(abs(out.points[12]).max(), 0.05)
        self.assertLess(abs(out.points[:, 2]).max(), 1e-9)

    def test_t_points_drawn_on(self):
        """A sheet of 3 x 2 whose first face is cut in two: the line goes on to the far side."""
        cage = create.plane(30, 20, (3, 2))
        points = np.vstack([cage.points, [[-15, -5, 0], [-5, -5, 0]]])
        faces = list(cage.faces)
        a, b, c, d = faces[0]
        faces[0] = (a, b, 13, 12)
        faces.append((12, 13, c, d))
        cage = fc.Cage(points, faces, tees={13: (b, c)})
        self.assertEqual((cage.problems(), base.unsound(cage)), ([], []))
        self.assertEqual(tools.look(cage)["tees"], [13])
        out = tools.without_tees(cage)
        self.assertEqual(
            (base.unsound(out), out.tees, len(out.faces), len(out.points)), ([], {}, 9, 16)
        )
        self.assertEqual({len(f) for f in out.faces}, {4})
        self.assertEqual(tools.uniform(cage, convert_tees=True).tees, {})


class FromMesh(unittest.TestCase):
    def test_quads(self):
        ball = create.quadball(20, 3)
        places = create.on_surface(ball)
        cage, odd = tools.from_mesh(places, ball.faces)
        self.assertEqual((cage.problems(), odd, len(cage.faces)), ([], 0, 54))
        self.assertLess(abs(create.on_surface(cage) - places).max(), 1e-6)

    def test_triangles_in_pairs(self):
        """A cylinder's triangles, as an STL has them: each its own three corners, two to a flat."""
        a = 2 * math.pi * np.arange(13) / 12
        ring = np.column_stack([10 * np.cos(a), 10 * np.sin(a)])
        triangles = []
        for k in range(12):
            for z in range(4):
                p, q = [*ring[k], z * 5.0], [*ring[k + 1], z * 5.0]
                r, s = [*ring[k + 1], z * 5.0 + 5], [*ring[k], z * 5.0 + 5]
                triangles += [[p, q, r], [p, r, s]]
        points = np.array(triangles).reshape(-1, 3)
        cage, odd = tools.from_mesh(points, np.arange(len(points)).reshape(-1, 3))
        self.assertEqual((cage.problems(), odd, len(cage.faces)), ([], 0, 48))
        far = np.linalg.norm(fs.Refined(cage, 3).points[:, :2], axis=1)
        self.assertTrue(9.97 < far.min() and far.max() < 10.001)

    def test_sharp_edges_stay(self):
        box = fc.box(20, 10, 6, (2, 2, 2))
        cage, _odd = tools.from_mesh(box.points, box.faces, crease_angle=40)
        self.assertEqual(len(cage.creases), 24)
        self.assertAlmostEqual(fs.Refined(cage, 2).volume(), 1200, places=5)

    def test_what_cannot_be(self):
        with self.assertRaisesRegex(fc.FormError, "no faces"):
            tools.from_mesh([[0, 0, 0]], [])
        with self.assertRaisesRegex(fc.FormError, "Reduce the mesh"):
            tools.from_mesh(np.zeros((3, 3)), np.zeros((30000, 3), dtype=int))
        three = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, -1]]
        with self.assertRaisesRegex(fc.FormError, "More than two faces"):
            tools.from_mesh(three, [(0, 1, 2), (0, 1, 3), (0, 1, 4)])


if __name__ == "__main__":
    unittest.main()
