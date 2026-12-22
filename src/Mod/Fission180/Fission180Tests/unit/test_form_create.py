# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes a form starts as: sizes read off the smooth surface, numbers worked out by hand."""

import math
import unittest

import numpy as np

from fission180 import form_cage as fc, form_create as create, form_pipe, form_subdiv as fs
from fission180 import form_symmetry as symmetry


def circle(radius, z=0.0, centre=(0.0, 0.0), steps=720):
    a = 2 * math.pi * np.arange(steps) / steps
    return create.Line(np.column_stack([centre[0] + radius * np.cos(a), centre[1] + radius * np.sin(a),
                                        np.full(steps, float(z))]), closed=True)  # fmt: skip


def rectangle(x, y, z=0.0):
    return create.polyline([[0, 0, z], [x, 0, z], [x, y, z], [0, y, z]], closed=True)


class Shapes(unittest.TestCase):
    def sound(self, cage, closed, low=None, high=None, places=6):
        self.assertEqual(cage.problems(), [])
        self.assertEqual(cage.is_closed(), closed)
        self.assertEqual(len(cage.bodies()), 1)
        if closed:
            self.assertGreater(fs.Refined(cage, 2).volume(), 0)
        if low is not None:
            a, b = create.size_of(cage)
            for got, want in zip([*a, *b], [*low, *high]):
                self.assertAlmostEqual(got, want, places=places)
        if cage.symmetry:
            symmetry.check(cage)
        return cage


class Primitives(Shapes):
    def test_box(self):
        every = {"length": True, "width": True, "height": True}
        cage = self.sound(create.box(20, 10, 6, symmetry=every), True, (-10, -5, 0), (10, 5, 6))
        self.assertEqual((len(cage.faces), len(cage.symmetry)), (24, 3))
        # one face along a side: the cage is larger, the body is still what was typed
        cage = self.sound(
            create.box(20, 10, 6, (1, 3, 1), symmetry=every), True, (-10, -5, 0), (10, 5, 6)
        )
        self.assertGreater(np.ptp(cage.points[:, 0]), 21)
        self.sound(create.box(20, 10, 6, direction="symmetric"), True, (-10, -5, -3), (10, 5, 3))
        self.sound(create.box(20, 10, -6), True, (-10, -5, -6), (10, 5, 0))

    def test_plane(self):
        cage = self.sound(
            create.plane(30, 20, (3, 2), {"length": True}), False, (-15, -10, 0), (15, 10, 0)
        )
        self.assertEqual(len(cage.faces), 6)

    def test_cylinder(self):
        cage = self.sound(create.cylinder(20, 30, (8, 3), symmetry={"circular": 4}), False,
                          (-10, -10, 0), (10, 10, 30))  # fmt: skip
        self.assertEqual(len(cage.faces), 24)
        # the cage's corners lie at 10 * 6 / (4 + 2 cos 45)
        far = np.linalg.norm(cage.points[:, :2], axis=1)
        self.assertLess(abs(far - 60 / (4 + math.sqrt(2))).max(), 1e-7)
        # nowhere is the smooth tube more than 0.12 % from round
        far = np.linalg.norm(fs.Refined(cage, 3).points[:, :2], axis=1)
        self.assertTrue(9.988 < far.min() and far.max() < 10 + 1e-7, (far.min(), far.max()))
        self.sound(create.cylinder(20, -30), False, (-10, -10, -30), (10, 10, 0))
        capped = create.cylinder(20, 30, ends="capped", symmetry={"length": 1, "height": 1})
        self.sound(capped, True, (-10, -10, 0), (10, 10, 30))
        for n in (3, 5, 6, 12, 16):
            self.sound(create.cylinder(20, 30, (n, 2), ends="capped"), True)

    def test_sphere(self):
        every = {"length": True, "width": True, "height": True}
        cage = self.sound(create.sphere(20, (8, 8), every), True, (-10,) * 3, (10,) * 3)
        self.assertEqual((len(cage.points), len(cage.faces)), (8 * 7 + 2, 64))
        far = np.linalg.norm(fs.Refined(cage, 3).points, axis=1)
        self.assertTrue(9.95 < far.min() and far.max() < 10.05, (far.min(), far.max()))
        self.sound(create.sphere(20, (6, 5), {"circular": 3}), True)

    def test_torus(self):
        cage = self.sound(create.torus(40, 10, (12, 8), {"circular": 6}), True,
                          (-25, -25, -5), (25, 25, 5))  # fmt: skip
        self.assertEqual(len(cage.faces), 96)
        # Pappus: 2 pi 20 * pi 25 = 9869.6
        self.assertAlmostEqual(fs.Refined(cage, 4).volume(), 9869.6, delta=30)
        with self.assertRaisesRegex(fc.FormError, "close up"):
            create.torus(10, 10)

    def test_quadball(self):
        every = {"length": True, "width": True, "height": True}
        for n in (1, 2, 3, 4):
            cage = self.sound(create.quadball(20, n, every), True, (-10,) * 3, (10,) * 3)
            self.assertEqual(len(cage.faces), 6 * n * n)
            self.assertEqual({len(f) for f in cage.faces}, {4})
        far = np.linalg.norm(fs.Refined(create.quadball(20, 2), 3).points, axis=1)
        self.assertTrue(9.97 < far.min() and far.max() < 10.001)

    def test_what_cannot_be(self):
        for make, words in (
            (lambda: create.box(0, 1, 1), "Length must be more than 0"),
            (lambda: create.box(1, float("nan"), 1), "Width must be more than 0"),
            (lambda: create.box(5, 5, 5, (0, 1, 1)), "at least 1"),
            (lambda: create.sphere(5, (9000, 8)), "at most 200"),
            (lambda: create.cylinder(5, 5, (8, 2), symmetry={"circular": 3}), "8 faces around"),
            (lambda: create.box(5, 5, 5, symmetry={"circular": 2}), "no circular symmetry"),
        ):
            with self.assertRaisesRegex(fc.FormError, words):
                make()

    def test_placed_on_a_plane_and_mirrored(self):
        cage = create.box(20, 10, 6, symmetry={"length": True})
        front = create.turned_matrix((1, 2, 3), (1, 0, 0), (0, -1, 0))  # (up is -Y there)
        self.sound(create.place(cage, front), True, (-9, -4, -2), (11, 2, 8))
        self.sound(create.place(cage, symmetry.mirror((0, 0, 0), (0, 0, 1))), True,
                   (-10, -5, -6), (10, 5, 0))  # fmt: skip


class FromSketches(Shapes):
    def test_extrude(self):
        cage = self.sound(
            create.extrude(circle(10), [(20, 0, 3)]), False, (-10, -10, 0), (10, 10, 20)
        )
        self.assertEqual(len(cage.faces), 24)
        self.sound(
            create.extrude(circle(10), [(20, 0, 1), (5, 0, 1)]), False, (-10, -10, -5), (10, 10, 20)
        )
        wide = 10 + 20 * math.tan(math.radians(10))
        self.sound(
            create.extrude(circle(10), [(20, 10, 2)]), False, (-wide, -wide, 0), (wide, wide, 20), 4
        )
        # which way round the sketch was drawn makes no difference: the outside is outside
        back = create.Line(circle(10).points[::-1], closed=True)
        for line in (circle(10), back):
            cage = create.extrude(line, [(20, 0, 2)], (0, 0, 1))
            for face in cage.faces:
                a, b, c, _d = (cage.points[i] for i in face)
                self.assertGreater(float(np.cross(b - a, c - b) @ ((a + c) / 2 * (1, 1, 0))), 0)
        with self.assertRaisesRegex(fc.FormError, "closes up"):
            create.extrude(circle(10), [(80, -10, 2)])
        with self.assertRaisesRegex(fc.FormError, "not be 0"):
            create.extrude(circle(10), [(0, 0, 2)])

    def test_extrude_corners(self):
        """A rectangle keeps its corners with Keep Creases, and rounds them without."""
        cage = self.sound(create.extrude(rectangle(20, 10), [(20, 0, 2)], keep_creases=True), False,
                          (0, 0, 0), (20, 10, 20))  # fmt: skip
        self.assertEqual(len(cage.creases), 8)
        made = fs.Refined(cage, 2).points
        self.assertLess(np.linalg.norm(made[:, :2] - (20, 10), axis=1).min(), 1e-9)
        cage = self.sound(create.extrude(rectangle(20, 10), [(20, 0, 2)]), False)
        self.assertEqual(cage.creases, set())
        low, high = create.size_of(cage)
        self.assertTrue((low >= -1e-9).all() and (high <= np.array([20, 10, 20]) + 1e-9).all())

    def test_extrude_an_open_line(self):
        line = create.polyline([[0, 0, 0], [30, 0, 0]])
        with self.assertRaisesRegex(fc.FormError, "straight"):
            create.extrude(line, [(10, 0, 1)])
        self.sound(create.extrude(line, [(10, 0, 1)], (0, 0, 1), 3), False, (0, 0, 0), (30, 0, 10))

    def test_revolve(self):
        half = create.Line(
            [[10 * math.sin(a), 0, -10 * math.cos(a)] for a in np.linspace(0, math.pi, 361)]
        )
        cage = self.sound(create.revolve(half, (0, 0, 0), (0, 0, 1), symmetry={"circular": 4}), True,
                          (-10,) * 3, (10,) * 3)  # fmt: skip
        self.assertEqual(len(cage.faces), 32)
        cage = create.revolve(
            create.polyline([[5, 0, 0], [5, 0, 10]]), (0, 0, 0), (0, 0, 1), 90, 4, 1
        )
        self.sound(cage, False, (0, 0, 0), (5, 5, 10))
        cage = create.revolve(create.polyline([[5, 0, 0], [5, 0, 10]]), (0, 0, 0), (0, 0, 1), 90, 4, 1,
                              symmetric=True)  # fmt: skip
        r = 5 * math.sqrt(0.5)
        self.sound(cage, False, (r, -r, 0), (5, r, 10))
        ring = create.Line(circle(3).points[:, [0, 2, 1]] + (20, 0, 0), closed=True)
        cage = self.sound(create.revolve(ring, (0, 0, 0), (0, 0, 1), revolve_faces=12, faces=8), True,
                          (-23, -23, -3), (23, 23, 3))  # fmt: skip
        with self.assertRaisesRegex(fc.FormError, "crosses the axis"):
            create.revolve(create.polyline([[-5, 0, 0], [5, 0, 10]]), (0, 0, 0), (0, 0, 1))
        with self.assertRaisesRegex(fc.FormError, "lies on the axis"):
            create.revolve(create.polyline([[0, 0, 0], [0, 0, 10]]), (0, 0, 0), (0, 0, 1))

    def test_sweep(self):
        straight = create.polyline([[0, 0, 0], [0, 0, 40]])
        self.sound(create.sweep(circle(3), straight), False, (-3, -3, 0), (3, 3, 40))
        self.sound(create.sweep(circle(3), straight, distance=0.25), False, (-3, -3, 0), (3, 3, 10))
        # begun at the path's other end when the profile is there
        self.sound(
            create.sweep(circle(3, 40), straight, distance=0.25), False, (-3, -3, 30), (3, 3, 40)
        )
        bent = create.polyline([[0, 0, 0], [0, 0, 40], [30, 0, 40]])
        cage = self.sound(create.sweep(circle(3), bent), False)
        low, high = create.size_of(cage)
        self.assertAlmostEqual(low[1], -3, places=6)
        self.assertAlmostEqual(high[0], 30, places=6)
        end = fs.Refined(cage, 2).points
        end = end[end[:, 0] > 30 - 1e-6]
        self.assertTrue(37 - 1e-6 < end[:, 2].min() and end[:, 2].max() < 43 + 1e-6)
        # Parallel: the profile never turns, so its far end is flat
        slanted = create.polyline([[0, 0, 0], [20, 0, 20]])
        cage = self.sound(create.sweep(circle(3), slanted, orientation="parallel"), False,
                          (-3, -3, 0), (23, 3, 20))  # fmt: skip
        ring = create.Line(circle(3).points[:, [0, 2, 1]] + (40, 0, 0), closed=True)
        self.sound(
            create.sweep(ring, circle(40), path_faces=12), True, (-43, -43, -3), (43, 43, 3), 4
        )

    def test_loft(self):
        rings = [circle(10), circle(5, 20), circle(10, 40)]
        cage = self.sound(create.loft(rings), False, (-10, -10, 0), (10, 10, 40))
        waist = fs.Refined(cage, 2).points
        waist = waist[abs(waist[:, 2] - 20) < 1e-6]
        self.assertAlmostEqual(np.linalg.norm(waist[:, :2], axis=1).max(), 5, places=6)
        self.sound(create.loft([rectangle(20, 10), circle(5, 20, (10, 5))]), False)
        self.sound(create.loft([rectangle(20, 10), rectangle(10, 5, 9)], keep_creases=True), False,
                   (0, 0, 0), (20, 10, 9))  # fmt: skip
        # leaves the first circle straight up, though the second is smaller
        cage = create.loft([circle(10), circle(5, 20)], loft_faces=8, ends=(((0, 0, 1), 1.0), None))
        near = fs.Refined(cage, 3).points
        near = near[(near[:, 2] > 1) & (near[:, 2] < 1.5)]
        self.assertGreater(
            np.linalg.norm(near[:, :2], axis=1).min(), 9.85
        )  # (9.7 when it leaves freely)
        with self.assertRaisesRegex(fc.FormError, "two profiles"):
            create.loft([circle(10)])
        with self.assertRaisesRegex(fc.FormError, "all be closed"):
            create.loft([circle(10), create.polyline([[0, 0, 5], [3, 0, 5]])])

    def test_loft_along_a_rail(self):
        rail = create.Line(
            [[10 + 4 * math.sin(t * math.pi), 0, 20 * t] for t in np.linspace(0, 1, 200)]
        )
        cage = self.sound(
            create.loft([circle(10), circle(10, 20)], loft_faces=4, rails=[rail]), False
        )
        self.assertAlmostEqual(create.size_of(cage)[1][0], 14, places=3)
        self.assertAlmostEqual(create.size_of(cage)[0][0], -10, places=2)
        with self.assertRaisesRegex(fc.FormError, "rail does not touch"):
            create.loft([circle(10), circle(10, 20)],
                        rails=[create.polyline([[50, 0, 0], [50, 0, 20]])])  # fmt: skip

    def test_closed_loft(self):
        rings = [create.Line((circle(3).points[:, [0, 2, 1]] + (20, 0, 0)) @ create.turn_about(
            (0, 0, 1), a).T, closed=True) for a in np.radians((0, 120, 240))]  # fmt: skip
        self.sound(create.loft(rings, closed=True, loft_faces=9), True)

    def test_spacing_by_curvature(self):
        """A long straight with a tight bend: closer together in the bend."""
        a = np.linspace(-math.pi / 2, 0, 200)
        bend = np.column_stack([50 + 5 * np.cos(a), 5 + 5 * np.sin(a), 0 * a])
        line = create.Line(np.vstack([[[0, 0, 0]], bend]))
        even, _ = line.spread(6)
        self.assertLess(abs(np.diff(even) - line.length / 6).max(), 1e-9)
        tight, _ = line.spread(6, "curvature")
        self.assertGreaterEqual((tight > 50).sum(), 4)
        self.assertEqual((tight[0], round(tight[-1], 9)), (0.0, round(line.length, 9)))


class Faces(Shapes):
    def test_one_after_the_other(self):
        cage, picks = create.face(None, [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)])
        self.assertEqual(picks, {"faces": [0]})
        cage, picks = create.edge_face(cage, (1, 2), (20, 10, 0), (20, 0, 0))
        self.sound(cage, False, (0, 0, 0), (20, 10, 0))
        self.assertEqual((len(cage.points), picks), (6, {"faces": [1]}))
        with self.assertRaisesRegex(fc.FormError, "already meet"):
            create.edge_face(cage, (1, 2), (20, 10, 5), (20, 0, 5))
        with self.assertRaisesRegex(fc.FormError, "different corners"):
            create.face(cage, [0, 1, 1])

    def test_a_chain(self):
        cage = create.plane(30, 20, (3, 2))
        out, picks = create.chain_faces(cage, [0, 1, 2, 3], [(-15, -20, 0), (-5, -20, 0), (5, -20, 0),
                                                             (15, -20, 0)])  # fmt: skip
        self.sound(out, False, (-15, -20, 0), (15, 10, 0))
        self.assertEqual((len(out.points), picks), (16, {"faces": [6, 7, 8]}))

    def test_join(self):
        """Two sheets side by side become one; a shape far off stays its own piece."""
        one = create.plane(20, 20)
        two = create.place(one, create.turned_matrix((20, 0, 0), (1, 0, 0), (0, 0, 1)))
        both = create.joined(one, two)
        self.sound(both, False, (-10, -10, 0), (30, 10, 0))
        self.assertEqual(len(both.points), 15)
        upside_down = create.place(two, np.diag([1.0, 1.0, -1.0, 1.0]))
        self.sound(create.joined(one, upside_down), False)
        far = create.joined(
            one, create.place(two, create.turned_matrix((50, 0, 0), (1, 0, 0), (0, 0, 1)))
        )
        self.assertEqual((far.problems(), len(far.bodies())), ([], 2))


class Pipe(Shapes):
    def test_straight(self):
        line = [[0, 0, 0], [50, 0, 0]]
        self.sound(form_pipe.pipe([line], 10), False, (0, -5, -5), (50, 5, 5))
        cage = self.sound(form_pipe.pipe([line], 10, end="square"), True, (0, -5, -5), (50, 5, 5))
        self.assertEqual(len(cage.creases), 8)
        cage = self.sound(form_pipe.pipe([line], 10, end="spike"), True)
        self.assertGreater(create.size_of(cage)[1][0], 54)
        cage = form_pipe.pipe([line], 10, one_by_one={(50, 0, 0): "square"})
        self.assertEqual(len(cage.rim()), 4)
        cage = form_pipe.pipe([line], 10, sections=[((0, 0, 0), 10), ((50, 0, 0), 20)])
        self.sound(cage, False, (0, -10, -10), (50, 10, 10))

    def test_lines_that_meet(self):
        def star(*ways):
            return [[[0, 0, 0], [30 * x for x in w]] for w in ways]

        half = math.sqrt(0.75)
        for name, lines, ends in (
            ("corner", star((1, 0, 0), (0, 1, 0)), 2),
            ("tee", [[[-30, 0, 0], [30, 0, 0]], [[0, 0, 0], [0, 30, 0]]], 3),
            ("three alike", star((1, 0, 0), (-0.5, half, 0), (-0.5, -half, 0)), 3),
            ("cross", star((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)), 4),
            ("five", star(*[(math.cos(a), math.sin(a), 0) for a in np.arange(5) * 1.2566]), 5),
            ("tripod", star((1, 0, 0), (0, 1, 0), (0, 0, 1)), 3),
            ("six", star((1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1)), 6),
            ("slanted", star((1, 0.2, 0), (0.1, 1, 0.3), (-0.4, -0.5, 1), (-1, 0.3, -0.6)), 4),
        ):
            with self.subTest(name):
                self.sound(form_pipe.pipe(lines, 6, end="square"), True)
                cage = self.sound(form_pipe.pipe(lines, 6), False)
                self.assertEqual(len(cage.rim()), 4 * ends)
                # a tube this thin has the volume of its lines: between 0.8 and 1.3 pi r^2 L
                length = sum(np.linalg.norm(np.subtract(b, a)) for a, b in lines)
                volume = fs.Refined(form_pipe.pipe(lines, 6, end="square"), 2).volume()
                self.assertTrue(0.8 < volume / (math.pi * 9 * length) < 1.3, volume)

    def test_closed_paths(self):
        square = create.polyline([[0, 0, 0], [40, 0, 0], [40, 40, 0], [0, 40, 0]], closed=True)
        self.sound(form_pipe.pipe([square], 6), True, (-3, -3, -3), (43, 43, 3))
        self.sound(form_pipe.pipe([circle(20)], 6), True, (-23, -23, -3), (23, 23, 3), 5)
        cage = self.sound(form_pipe.pipe([circle(20), [[-20, 0, 0], [20, 0, 0]]], 6), True)
        self.assertEqual(
            len(cage.points) - len(cage.edges()) + len(cage.faces), 2 - 2 * 2
        )  # two holes
        cube = [[np.array(p) * 30.0, (np.array(p) + step) * 30.0] for p in np.ndindex(2, 2, 2)
                for step in np.eye(3) if (np.array(p) + step).max() < 2]  # fmt: skip
        cage = self.sound(form_pipe.pipe(cube, 6), True, (-3,) * 3, (33,) * 3, 1)
        self.assertEqual(len(cage.points) - len(cage.edges()) + len(cage.faces), 2 - 2 * 5)

    def test_in_space(self):
        helix = create.Line(
            [[20 * math.cos(a), 20 * math.sin(a), 3 * a] for a in np.linspace(0, 12, 2000)]
        )
        cage = self.sound(form_pipe.pipe([helix], 6, end="square"), True)
        length = 12 * math.hypot(20, 3)
        # its section is 2 % larger than the circle, and read off as a ring of 16 flats 2.6 % smaller
        self.assertAlmostEqual(
            fs.Refined(cage, 2).volume() / (math.pi * 9 * length), 0.994, delta=0.01
        )

    def test_what_cannot_be(self):
        with self.assertRaisesRegex(fc.FormError, "too short"):
            form_pipe.pipe(
                [[[0, 0, 0], [4, 0, 0]], [[0, 0, 0], [-30, 0, 0]], [[0, 0, 0], [0, 30, 0]]], 10
            )
        with self.assertRaisesRegex(fc.FormError, "almost the same way"):
            form_pipe.pipe(
                [[[0, 0, 0], [40, 0, 0]], [[0, 0, 0], [40, 2, 0]], [[0, 0, 0], [0, 30, 0]]], 5
            )


if __name__ == "__main__":
    unittest.main()
