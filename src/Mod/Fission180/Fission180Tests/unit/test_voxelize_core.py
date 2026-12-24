# SPDX-License-Identifier: LGPL-2.1-or-later
"""A body as cubes (fission180/voxelize_core.py); no FreeCAD. What is right is worked out here another way: volumes
and middles by formula, single cubes by counting points inside."""

import math
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy as np

    from fission180 import voxelize_core as vc
    from fission180.voxel_core import Grid, VoxelError
except ImportError:  # pragma: no cover
    np = None


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    p = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)]) * (hi - lo) + lo
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4),
         (1, 5, 7), (1, 7, 3)]
    return p, np.array(f)


def both(*meshes):
    p, f, n = [], [], 0
    for q, g in meshes:
        p.append(q)
        f.append(np.asarray(g) + n)
        n += len(q)
    return np.vstack(p), np.vstack(f)


def ball(r, n=48, middle=(0, 0, 0)):
    """A closed ball of triangles."""
    a, b = np.linspace(0, math.pi, n + 1)[1:-1], np.arange(2 * n) * math.pi / n
    p = [[0, 0, r]] + [[r * math.sin(i) * math.cos(j), r * math.sin(i) * math.sin(j), r * math.cos(i)] for i in a for j in b]
    p.append([0, 0, -r])
    m, f = 2 * n, []
    for j in range(m):
        k = (j + 1) % m
        f.append((0, 1 + j, 1 + k))
        for i in range(n - 2):
            u, v = 1 + i * m, 1 + (i + 1) * m
            f += [(u + j, v + j, v + k), (u + j, v + k, u + k)]
        f.append((len(p) - 1, 1 + (n - 2) * m + k, 1 + (n - 2) * m + j))
    return np.array(p) + np.asarray(middle, float), np.array(f)


def tube(r, height, n=64, holes=0.0):
    """A closed cylinder (or a ring, with a hole of radius `holes`), standing on z = 0."""
    a = np.arange(n) * 2 * math.pi / n
    ring = np.column_stack([np.cos(a), np.sin(a), 0 * a])
    top = np.array([0, 0, height])
    k = (np.arange(n) + 1) % n
    i = np.arange(n)
    if not holes:
        p = np.vstack([ring * r, ring * r + top, [[0, 0, 0]], [top]])
        f = [np.column_stack(c) for c in ((i, k, k + n), (i, k + n, i + n), (k, i, 0 * i + 2 * n), (i + n, k + n, 0 * i + 2 * n + 1))]
        return p, np.vstack(f)
    p = np.vstack([ring * r, ring * r + top, ring * holes, ring * holes + top])
    o, q, s = n, 2 * n, 3 * n
    f = [(i, k, k + o), (i, k + o, i + o), (k + q, i + q, i + s), (k + q, i + s, k + s), (k, i, i + q), (k, i + q, k + q),
         (i + o, k + o, k + s), (i + o, k + s, i + s)]
    return p, np.vstack([np.column_stack(c) for c in f])


def volume(p, f):
    a, b, c = (p[f[:, k]] for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def turned(p, way=(1, 2, 3), angle=0.7):
    w = np.asarray(way, float) / np.linalg.norm(way)
    c, s = math.cos(angle), math.sin(angle)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return p @ (np.eye(3) + s * k + (1 - c) * k @ k).T


@unittest.skipIf(np is None, "needs numpy")
class Filled(unittest.TestCase):
    def same_volume(self, p, f, h, want=None, places=9, **more):
        g, filled = vc.voxelize(p, f, h, **more)
        want = volume(p, f) if want is None else want
        self.assertAlmostEqual(filled.sum() * g.cell_volume / want, 1.0, places=places)
        self.assertTrue(((filled >= 0) & (filled <= 1)).all())
        return g, filled

    def test_box_on_the_grid(self):
        g, filled = self.same_volume(*box((0, 0, 0), (4, 6, 2)), 1.0, 48.0)
        self.assertEqual(g.shape, (4, 6, 2))
        self.assertTrue((filled == 1.0).all())
        g, filled = self.same_volume(*box((0, 0, 0), (4, 6, 2)), 1.0, 48.0, pad=2)
        self.assertEqual(g.shape, (8, 10, 6))
        self.assertEqual(int((filled == 1.0).sum()), 48)
        self.assertEqual(int((filled == 0.0).sum()), 480 - 48)

    def test_part_of_a_cube(self):
        g, filled = vc.voxelize(*box((0.25, 0, 0), (1.5, 1, 1)), 1.0, origin=(0, 0, 0))
        np.testing.assert_allclose(filled[:, 0, 0], [0.75, 0.5], atol=1e-12)

    def test_walls_thinner_than_a_cube(self):
        for axis in range(3):  # a wall of 0.03 mm in cubes of 1 mm, whichever way it stands
            hi = np.array([10.0, 10.0, 10.0])
            lo = np.zeros(3)
            lo[axis], hi[axis] = 4.31, 4.34
            g, filled = self.same_volume(*box(lo, hi), 1.0, 3.0)
            layer = [slice(None)] * 3
            layer[axis] = int(np.argmax(filled.sum(axis=tuple(a for a in range(3) if a != axis))))
            np.testing.assert_allclose(filled[tuple(layer)], 0.03, atol=1e-12)
        p, f = box((0, 0, 0), (12, 9, 0.05))
        self.same_volume(turned(p), f, 1.0, 12 * 9 * 0.05)

    def test_ball_ring_and_two_bodies(self):
        p, f = ball(10.0)
        self.same_volume(p, f, 1.3)
        self.assertAlmostEqual(volume(p, f) / (4 / 3 * math.pi * 1000), 1.0, delta=0.005)
        p, f = tube(10, 8, holes=4)
        n = 64
        want = n / 2 * math.sin(2 * math.pi / n) * (100 - 16) * 8
        self.same_volume(p, f, 0.9, want)
        self.same_volume(turned(p), f, 0.9, want)
        two = both(ball(5.0), ball(3.0, middle=(20, 1, 0)))
        self.same_volume(*two, 0.7)

    def test_hollow_and_inside_out(self):
        p, f = box((0, 0, 0), (10, 10, 10))
        q, g = box((3, 3, 3), (7, 7, 7))
        grid, filled = self.same_volume(*both((p, f), (q, g[:, ::-1])), 1.0, 1000.0 - 64.0)
        self.assertEqual(filled[5, 5, 5], 0.0)
        self.same_volume(p, f[:, ::-1], 1.0, 1000.0)

    def test_overlapping_shells_count_once(self):
        g, filled = vc.voxelize(*both(box((0, 0, 0), (6, 4, 4)), box((4, 0, 0), (10, 4, 4))), 1.0)
        self.assertAlmostEqual(filled.sum(), 160.0)

    def test_each_cube_against_points_inside(self):
        p, f = ball(4.0, n=12)
        p = turned(p) * np.array([1.0, 0.6, 1.3])
        g, filled = vc.voxelize(p, f, 1.0)
        # (a stretched ball of flat faces is hollowed nowhere: inside = behind all of its faces)
        n = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
        some = np.random.default_rng(1).random((4000, 3))
        for cell in ([4, 2, 5], [1, 2, 4], [3, 1, 2], [6, 3, 6]):
            q = g.origin + np.array(cell) + some
            inside = (np.einsum("ij,kj->ik", q, n) - np.einsum("kj,kj->k", p[f[:, 0]], n) <= 0).all(axis=1)
            self.assertAlmostEqual(filled[tuple(cell)], inside.mean(), delta=0.03)

    def test_a_flat_top_that_rounding_made_uneven(self):
        """Corners at 4.000000000000003 and 3.999999999999997 on a plane of the grid: a closed body was refused as one with a
        hole in it (the bracket of the shape study, 2026-12-24)."""
        many, some = 14, np.random.default_rng(3)
        way = np.arange(many) * 20.0 / (many - 1)
        x, y = (w + 0.0 for w in np.meshgrid(way, way, indexing="ij"))
        x[1:-1, 1:-1] += some.uniform(-0.5, 0.5, (many - 2, many - 2))
        y[1:-1, 1:-1] += some.uniform(-0.5, 0.5, (many - 2, many - 2))
        top = np.stack([x, y, 4.0 + some.integers(-4, 5, x.shape) * 8.9e-16], axis=-1).reshape(-1, 3)
        low, n = top * [1, 1, 0], many * many
        at = np.arange(n).reshape(many, many)
        a, b, c, d = (w.reshape(-1) for w in (at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]))
        sheet = np.vstack([np.column_stack([a, b, c]), np.column_stack([a, c, d])])
        rim = np.concatenate([at[:, 0], at[-1, 1:], at[-2::-1, -1], at[0, -2:0:-1]])
        after = np.roll(rim, -1)
        sides = np.vstack([np.column_stack([rim + n, after + n, after]), np.column_stack([rim + n, after, rim])])
        self.same_volume(np.vstack([top, low]), np.vstack([sheet, sheet[:, ::-1] + n, sides]), 1.0, 1600.0)

    def test_mirrored_body_mirrored_grid(self):
        p, f = tube(7, 5, holes=3)
        g, filled = vc.voxelize(p, f, 0.8)
        np.testing.assert_allclose(filled, filled[::-1], atol=1e-9)
        np.testing.assert_allclose(filled, filled[:, :, ::-1], atol=1e-9)

    def test_grid_smaller_than_the_body(self):
        g = Grid((2, 2, 2), 1.0, (3, 3, 3))
        self.assertTrue((vc.fill(g, *box((0, 0, 0), (10, 10, 10))) == 1.0).all())
        self.assertAlmostEqual(vc.fill(g, *box((0, 0, 3.5), (10, 10, 10))).sum(), 9 * 1.5)

    def test_what_cannot_be(self):
        p, f = box((0, 0, 0), (4, 4, 4))
        for bad in (f[:-3], f[:3], f[:0]):
            with self.assertRaises(VoxelError):
                vc.voxelize(p, bad, 1.0)
        for h in (0.0, -1.0, float("nan"), 1e-6):
            with self.assertRaises(VoxelError):
                vc.voxelize(p, f, h)
        with self.assertRaises(VoxelError):
            vc.voxelize(p * np.array([1, 1, np.nan]), f, 1.0)

    def test_an_stl_soup_and_numbers_far_away(self):
        p, f = ball(5.0, n=20)
        self.same_volume(p[f].reshape(-1, 3), np.arange(3 * len(f)).reshape(-1, 3), 1.0)
        self.same_volume(p + np.array([5e4, -3e4, 1e4]), f, 1.0, volume(p, f), places=6)

    def test_step_for(self):
        h = vc.step_for(box((0, 0, 0), (100, 50, 7))[0], 50000)
        self.assertAlmostEqual((7 / h) % 1.0, 0.0)
        self.assertAlmostEqual(35000 / h**3 / 50000, 1.0, delta=0.4)

    def test_quick_at_300000_cubes(self):
        p, f = ball(50.0, n=150)  # 90,000 faces
        began = time.perf_counter()
        g, filled = vc.voxelize(p, f, 100 / 67.0)
        took = time.perf_counter() - began
        self.assertGreater(filled.size, 300000)
        self.assertLess(took, 20.0)  # (about 1 s: the limit is for a busy machine)


@unittest.skipIf(np is None, "needs numpy")
class Faces(unittest.TestCase):
    def right(self, grid, p, f, solid=None, places=9):
        """The shares' total and middle are the face's own (worked out from its triangles)."""
        nodes, shares = vc.face_nodes(grid, p, f, solid)
        t = p[f]
        area = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        middle = (area[:, None] * t.mean(axis=1)).sum(axis=0) / area.sum()
        self.assertAlmostEqual(shares.sum() / area.sum(), 1.0, places=places)
        np.testing.assert_allclose(shares @ grid.nodes()[nodes] / area.sum(), middle, atol=1e-7)
        self.assertEqual(len(nodes), len(set(nodes.tolist())))
        return nodes, shares

    def test_a_side_on_the_grid(self):
        g = Grid((0, 0, 0), 1.0, (4, 3, 2))
        p, f = box((0, 0, 0), (4, 3, 2))
        nodes, shares = self.right(g, p, f[2:4])  # the side x = 4
        at = g.nodes()[nodes]
        self.assertTrue((at[:, 0] == 4).all())
        self.assertEqual(len(nodes), 12)
        # (a corner of the side is the corner of one square, an edge of two, the middle of four)
        for q, s in zip(at, shares):
            sides = (0.5 if q[1] in (0, 3) else 1.0) * (0.5 if q[2] in (0, 2) else 1.0)
            self.assertAlmostEqual(s, sides, delta=0.2)

    def test_faces_that_run_anyhow(self):
        g = Grid((-8, -8, -8), 0.9, (18, 18, 18))
        for p, f in (ball(6.0), tube(3, 5), box((-1, -2, -3), (3, 3, 3))):
            p = turned(p)
            self.right(g, p, f)
            self.right(g, p, f[: len(f) // 3])
        self.right(g, np.array([[0, 0, 0], [0.1, 0, 0], [0, 0.1, 0.1]]), np.array([[0, 1, 2]]))  # a tiny one

    def test_a_turning_pull(self):
        """A pressure on a slanted plate: the same force and the same moment as by hand."""
        g = Grid((0, 0, 0), 1.0, (12, 12, 12))
        p = np.array([[1.3, 1.1, 2.0], [10.2, 1.1, 5.0], [10.2, 9.7, 5.0], [1.3, 9.7, 2.0]])
        nodes, shares = vc.face_nodes(g, p, np.array([[0, 1, 2], [0, 2, 3]]))
        force = np.array([3.0, -20.0, 100.0])
        each = np.outer(shares / shares.sum(), force)
        np.testing.assert_allclose(each.sum(axis=0), force, atol=1e-9)
        np.testing.assert_allclose(np.cross(g.nodes()[nodes], each).sum(axis=0), np.cross(p.mean(axis=0), force), atol=1e-6)

    def test_only_nodes_of_solid_cubes(self):
        p, f = tube(5, 6, holes=2.2)
        g, filled = vc.voxelize(p, f, 0.8, pad=1)
        solid = filled >= 0.5
        hole = np.arange(2 * 64, 4 * 64)  # the hole's side
        self.assertTrue((np.hypot(p[f[hole]][:, :, 0], p[f[hole]][:, :, 1]) < 2.3).all())
        nodes, shares = self.right(g, p, f[hole], solid)
        self.assertTrue(g.touched(solid).reshape(-1)[nodes].all())
        with self.assertRaises(VoxelError):
            vc.face_nodes(g, p, f[hole], np.zeros(g.shape, bool))
        with self.assertRaises(VoxelError):
            vc.face_nodes(g, p + 100.0, f[hole])

    def test_near(self):
        g = Grid((0, 0, 0), 1.0, (10, 10, 10))
        floor = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0.0]]), np.array([[0, 1, 2], [0, 2, 3]])
        for distance, layers in ((0.0, 1), (1.0, 1), (1.5, 2), (2.6, 3)):
            cells = vc.near(g, *floor, distance)
            self.assertTrue(cells[:, :, :layers].all())
            self.assertFalse(cells[:, :, layers:].any())
        # (a slanted face: every cube within reach of the plane, and none other)
        p = np.array([[-20, -20, -7], [30, -20, 18], [30, 30, 18], [-20, 30, -7.0]])
        cells = vc.near(g, p, floor[1], 2.0)
        way = np.array([-0.5, 0, 1]) / math.sqrt(1.25)
        far = np.abs((g.centers() - p[0]) @ way)
        np.testing.assert_array_equal(cells, far <= 2.0)
        cells = vc.near(g, p, floor[1], 0.0)
        self.assertTrue(cells.any(axis=2).sum() >= 90)
        self.assertFalse(vc.near(g, p + 100.0, floor[1], 2.0).any())
        middle = np.array([[4.5, 4.5, 4.5], [4.6, 4.5, 4.5], [4.5, 4.6, 4.5]])
        self.assertTrue(vc.near(g, middle, np.array([[0, 1, 2]]), 0.0)[4, 4, 4])


if __name__ == "__main__":
    unittest.main()
