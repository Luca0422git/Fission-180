# SPDX-License-Identifier: LGPL-2.1-or-later
"""mesh_fast_core: the order, the pieces and the check of a big mesh, without FreeCAD."""

import math
import unittest

import numpy as np

from fission180 import mesh_fast_core as core


def ball(rows=30, columns=40, radius=10.0, at=(0.0, 0.0, 0.0), inward=False):
    """A closed ball: (points float32, faces)."""
    points = [(0.0, 0.0, radius)]
    for r in range(1, rows + 1):
        up = np.pi * r / (rows + 1)
        for c in range(columns):
            turn = 2 * np.pi * c / columns
            points.append((radius * np.sin(up) * np.cos(turn), radius * np.sin(up) * np.sin(turn),
                           radius * np.cos(up)))
    points.append((0.0, 0.0, -radius))
    faces = []

    def n(r, c):
        return 1 + r * columns + c % columns

    for c in range(columns):
        faces.append((0, n(0, c), n(0, c + 1)))
        faces.append((len(points) - 1, n(rows - 1, c + 1), n(rows - 1, c)))
        for r in range(rows - 1):
            faces.append((n(r, c), n(r + 1, c), n(r + 1, c + 1)))
            faces.append((n(r, c), n(r + 1, c + 1), n(r, c + 1)))
    faces = np.array(faces, dtype=np.int32)
    if inward:
        faces = faces[:, ::-1]
    return np.array(points, dtype=np.float32) + np.array(at, dtype=np.float32), faces


def join(*meshes):
    points, faces, before = [], [], 0
    for p, f in meshes:
        points.append(p)
        faces.append(f + before)
        before += len(p)
    return np.concatenate(points), np.concatenate(faces)


class Order(unittest.TestCase):
    def test_every_triangle_once(self):
        points, faces = ball()
        order = core.near_order(points, faces)
        self.assertEqual(sorted(order.tolist()), list(range(len(faces))))

    def test_a_line_meets_few_pieces(self):
        """The bound on a pick's work: a line through the ball looks at under a tenth of the
        triangles, however the file listed them."""
        points, faces = ball(150, 150)
        faces = faces[np.random.default_rng(1).permutation(len(faces))]
        order = core.near_order(points, faces)
        corners = points[faces[order]]
        looked = 0
        for group in core.pieces(len(faces)):
            for first, count in group:
                box = corners[first:first + count].reshape(-1, 3)
                low, high = box.min(axis=0), box.max(axis=0)
                if low[0] <= 1.3 <= high[0] and low[1] <= 2.1 <= high[1]:  # (a line along Z)
                    looked += count
        self.assertGreater(looked, 0)
        self.assertLess(looked, len(faces) / 10)

    def test_pieces_cover_everything_once(self):
        for count in (1, 255, 256, 257, 20000, 131073, 4000001):
            spans = [span for group in core.pieces(count) for span in group]
            at = 0
            for first, size in spans:
                self.assertEqual(first, at)
                self.assertTrue(0 < size <= core.LEAF)
                at += size
            self.assertEqual(at, count)
        self.assertLess(sum(len(g) for g in core.pieces(8000000)), 2000)

    def test_odd_places(self):
        """All in one point, in one plane, or not a number at all: still an order."""
        faces = np.array([(0, 1, 2), (2, 1, 0)], dtype=np.int32)
        for points in (np.zeros((3, 3)), np.array([(0, 0, 5), (1, 0, 5), (0, 1, 5)]),
                       np.array([(np.nan, 0, 0), (1, 0, 0), (0, 1, 0)])):
            order = core.near_order(points.astype(np.float32), faces)
            self.assertEqual(sorted(order.tolist()), [0, 1])
        self.assertEqual(len(core.near_order(np.zeros((0, 3)), faces[:0])), 0)


class Buffers(unittest.TestCase):
    def test_corners_and_flat_normals(self):
        points, faces = ball()
        order = core.near_order(points, faces)
        for threads in (1, 3):
            corners = np.empty((len(faces), 3, 3), np.float32)
            normals = np.empty_like(corners)
            core.fill_corners(points, faces, order, corners, normals, threads)
            self.assertTrue(np.array_equal(corners, points[faces[order]]))
            self.assertTrue(np.allclose(np.linalg.norm(normals, axis=2), 1.0, atol=1e-5))
            self.assertTrue(np.array_equal(normals[:, 0], normals[:, 2]))
            self.assertTrue((np.einsum("ij,ij->i", normals[:, 0], corners.mean(axis=1)) > 0).all())

    def test_blocks_are_all_done(self):
        was, core.BLOCK = core.BLOCK, 100
        try:
            points, faces = ball()
            corners = np.full((len(faces), 3, 3), 99.0, np.float32)
            core.fill_corners(points, faces, np.arange(len(faces)), corners, corners.copy())
            self.assertTrue(np.array_equal(corners, points[faces]))
        finally:
            core.BLOCK = was

    def test_a_triangle_without_area(self):
        points = np.array([(0, 0, 0), (1, 0, 0), (2, 0, 0)], np.float32)
        corners = np.empty((1, 3, 3), np.float32)
        normals = np.empty_like(corners)
        core.fill_corners(points, np.array([(0, 1, 2)]), np.array([0]), corners, normals)
        self.assertTrue(np.array_equal(normals, np.zeros((1, 3, 3))))

    def test_colours(self):
        packed = core.packed_colours([(1, 0, 0), (0, 1, 0), (0, 0, 1)], 0.5)
        self.assertEqual([hex(int(c)) for c in packed], ["0xff000080", "0xff0080", "0xff80"])
        faces = np.array([(0, 1, 2), (2, 1, 0)])
        out = np.empty(6, np.uint32)
        core.fill_colours(packed[:2], faces, np.array([1, 0]), out)
        self.assertEqual(out.tolist(), [int(packed[1])] * 3 + [int(packed[0])] * 3)
        core.fill_colours(packed, faces, np.array([1, 0]), out, by_corner=True)
        self.assertEqual(out.tolist(), [int(packed[k]) for k in (2, 1, 0, 0, 1, 2)])


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class Box(unittest.TestCase):
    """A selection box over the ball seen from above (its rim a circle of 10 round (50, 50))."""

    def setUp(self):
        points, self.faces = ball(60, 60)
        self.screen = points[:, :2].astype(float) + 50.0

    def takes(self, poly, crossing, faces=None):
        return core.boxed(self.screen, self.faces if faces is None else faces, poly, crossing)

    def test_window(self):
        self.assertTrue(self.takes(square(39, 39, 61, 61), False))
        self.assertFalse(self.takes(square(39, 39, 59, 61), False))
        self.assertFalse(self.takes(square(70, 70, 90, 90), False))

    def test_crossing(self):
        self.assertTrue(self.takes(square(39, 39, 61, 61), True))
        self.assertTrue(self.takes(square(58, 49, 80, 51), True))  # over its side
        self.assertTrue(self.takes(square(53.01, 53.01, 53.02, 53.02), True))  # in a triangle
        self.assertFalse(self.takes(square(57.5, 57.5, 80, 80), True))  # off its round corner
        self.assertFalse(self.takes(square(70, 70, 90, 90), True))

    def test_a_box_in_a_hole_takes_nothing(self):
        far = np.linalg.norm(self.screen[self.faces].mean(axis=1) - 50.0, axis=1) > 4.0
        ring = self.faces[far]
        self.screen[np.linalg.norm(self.screen - 50.0, axis=1) < 3.0] = (50.0, 42.0)
        self.assertFalse(self.takes(square(49, 49, 51, 51), True, ring))
        self.assertTrue(self.takes(square(49, 49, 51, 57), True, ring))

    def test_the_rim_of_many_points(self):
        spots = np.random.default_rng(3).normal(size=(50000, 2))
        spots /= np.maximum(1.0, np.linalg.norm(spots, axis=1))[:, None]
        spots *= np.random.default_rng(4).random((50000, 1)) ** 0.5
        self.assertLess(len(core._outer(spots)), 5000)  # (the slow part looks at these only)
        rim = np.array(core.rim(spots))
        along = np.roll(rim, -1, axis=0) - rim
        for corner, side in zip(rim, along):  # no point lies outside any side
            off = spots - corner
            self.assertGreater((side[0] * off[:, 1] - side[1] * off[:, 0]).min(), -1e-9)

    def test_a_plain_box_does_no_rim_and_no_triangle(self):
        """(Written first with a rim for every box: 54 s round 4 million triangles.)"""
        slow = []
        was, core.rim = core.rim, lambda p: slow.append(len(p)) or was(p)
        try:
            self.assertTrue(self.takes(square(39, 39, 61, 61), False))
            self.assertFalse(self.takes(square(39, 39, 59, 61), False))
            self.assertTrue(self.takes(square(58, 49, 80, 51), True))
        finally:
            core.rim = was
        self.assertEqual(slow, [])

    def test_a_lasso(self):
        ring = [(50 + 12 * math.cos(t / 10), 50 + 12 * math.sin(t / 10)) for t in range(63)]
        self.assertTrue(self.takes(ring, False))
        self.assertTrue(self.takes(ring, True))
        self.assertFalse(self.takes([(x - 5, y) for x, y in ring], False))
        self.assertTrue(self.takes([(x - 5, y) for x, y in ring], True))
        self.assertFalse(self.takes([(x - 40, y) for x, y in ring], True))

    def test_the_box_round_the_body_tells_first(self):
        points = np.concatenate((self.screen, self.screen[:, :1]), axis=1)
        eight = core.corners(points)[:, :2]
        self.assertIs(core.boxed_early(eight, square(39, 39, 61, 61)), True)
        self.assertIs(core.boxed_early(eight, square(70, 70, 90, 90)), False)
        self.assertIsNone(core.boxed_early(eight, square(39, 39, 59, 61)))
        self.assertIsNone(core.boxed_early(eight * np.nan, square(39, 39, 61, 61)))

    def test_behind_the_eye(self):
        eye = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 1], [0, 0, 0, 0]]  # (depth: z itself)
        spots = core.on_screen([(0, 0, 5), (0, 0, -5)], eye, 100, 100)
        self.assertEqual(spots[0].tolist(), [50, 50])
        self.assertTrue(np.isnan(spots[1]).all())
        faces = np.array([[0, 1, 1]])
        self.assertFalse(core.boxed(spots, faces, square(0, 0, 100, 100), False))

    def test_a_camera(self):
        shift = [[0.1, 0, 0, 0], [0, 0.2, 0, 0], [0, 0, 1, 0], [0.5, 0, 0, 1]]
        self.assertTrue(np.allclose(core.on_screen([(0, 0, 0), (5, 5, 9)], shift, 200, 100),
                                    [(150, 50), (200, 100)]))


class Check(unittest.TestCase):
    def said(self, mesh):
        return core.note(core.check(*mesh))

    def test_closed(self):
        self.assertIsNone(self.said(ball()))

    def test_inside_out(self):
        self.assertIn("Inside out", self.said(ball(inward=True)))
        far = ball(at=(5000.0, 0.0, 0.0))
        self.assertIsNone(self.said(far))

    def test_holes_are_counted(self):
        points, faces = ball()
        self.assertIn("(1 hole)", self.said((points, np.delete(faces, 100, axis=0))))
        self.assertIn("(2 holes)", self.said((points, np.delete(faces, [0, 1], axis=0))))
        found = core.check(points, np.delete(faces, [0, 1], axis=0))
        self.assertEqual((found["open_edges"], found["crowded"]), (6, 0))

    def test_flipped(self):
        points, faces = ball()
        faces[7] = faces[7][::-1]
        self.assertIn("(flipped faces)", self.said((points, faces)))

    def test_three_triangles_on_an_edge(self):
        points, faces = ball()
        points = np.concatenate((points, [(50, 50, 50)])).astype(np.float32)
        faces = np.concatenate((faces, [(faces[0][0], faces[0][1], len(points) - 1)]))
        self.assertIn("edges with more than two faces", self.said((points, faces)))

    def test_parts(self):
        big, small = ball(), ball(radius=4)
        self.assertIsNone(self.said(join(big, ball(radius=4, at=(40, 0, 0)))))
        self.assertIsNone(self.said(join(big, ball(radius=4, inward=True))))  # a hollow ball
        self.assertIn("1 of its separate parts is inside out",
                      self.said(join(big, ball(radius=4, at=(40, 0, 0), inward=True))))
        self.assertIn("Inside out", self.said(join(ball(inward=True), small)))

    def test_groups(self):
        lab = core.labels(7, [5, 1, 3, 6], [4, 0, 1, 5])
        self.assertEqual(lab.tolist(), [0, 0, 2, 0, 4, 4, 4])
        chain = np.arange(9999)
        self.assertFalse(core.labels(10000, chain, chain + 1).any())
        mixed = np.random.default_rng(2).permutation(9999)
        self.assertFalse(core.labels(10000, mixed + 1, mixed).any())


class BlockByBlock(unittest.TestCase):
    """What is worked out in blocks is what working it out in one go gives, to the last digit."""

    def test_parts(self):
        whole = core.BLOCK
        self.addCleanup(setattr, core, "BLOCK", whole)
        for seed in range(60):
            r = np.random.RandomState(seed)
            core.BLOCK = int(r.choice([40, 200, whole]))
            count, many, near = r.randint(3, 1500), r.randint(1, 2000), r.choice([3, 20, 1500])
            first = np.sort(r.randint(0, count, many)) if seed % 3 else r.randint(0, count, many)
            f = np.stack([first] + [first + r.randint(-near, near + 1, many) for _ in "bc"], axis=1)
            f = np.clip(f, 0, count - 1)
            lab = core.labels(count, np.concatenate((f[:, 0], f[:, 1])), np.concatenate((f[:, 1], f[:, 2])))
            names, of = np.unique(lab[f[:, 0]], return_inverse=True)
            got, parts = core.parts(count, f)
            self.assertEqual(parts, len(names))
            self.assertTrue(np.array_equal(got, of.reshape(-1)), seed)
        self.assertEqual(core.parts(5, np.zeros((0, 3), dtype=int))[1], 0)

    def test_six_volumes(self):
        r = np.random.RandomState(1)
        points = r.normal(size=(9000, 3)).astype(np.float32) * 30
        faces = r.randint(0, 9000, (20001, 3)).astype(np.int32)
        middle = points.mean(axis=0)
        a, b, c = (points[faces[:, k]].astype(float) - middle for k in range(3))
        self.assertTrue(np.array_equal(
            core.six_volumes(points, faces, middle), np.einsum("ij,ij->i", a, np.cross(b, c))))


if __name__ == "__main__":
    unittest.main()
